# -*- coding: utf-8 -*-
"""
柚绘 - 文件上传安全工具
提供文件类型校验、大小限制、文件名安全、Zip Slip防护等功能
"""

import os
import re
from pathlib import Path
from typing import Optional, Tuple


# 文件名安全模式：只允许字母、数字、中文、下划线、短横线、点
SAFE_FILENAME_PATTERN = re.compile(r'^[\w\u4e00-\u9fff\-.]+$', re.UNICODE)

# 危险文件名模式
DANGEROUS_PATTERNS = ['..', '/', '\\', '\x00', '<', '>', '|', '?', '*', '"', "'", ':']


def is_safe_filename(filename: str) -> Tuple[bool, str]:
    """
    检查文件名是否安全（防止路径穿越、注入等攻击）
    
    Returns:
        (is_safe, reason)
    """
    if not filename or not filename.strip():
        return False, "文件名为空"
    
    name = filename.strip()
    
    # 检查长度
    if len(name) > 255:
        return False, "文件名过长（超过255字符）"
    
    # 检查危险模式
    for pattern in DANGEROUS_PATTERNS:
        if pattern in name:
            return False, f"文件名包含危险字符: {pattern}"
    
    # 检查是否以点开头（隐藏文件）
    if name.startswith('.'):
        return False, "不允许隐藏文件"
    
    # 检查保留名称（Windows）
    reserved = {'CON', 'PRN', 'AUX', 'NUL', 'COM1', 'COM2', 'COM3', 'COM4', 
                'COM5', 'COM6', 'COM7', 'COM8', 'COM9', 'LPT1', 'LPT2', 
                'LPT3', 'LPT4', 'LPT5', 'LPT6', 'LPT7', 'LPT8', 'LPT9'}
    if name.upper().split('.')[0] in reserved:
        return False, "文件名是系统保留名称"
    
    return True, ""


def sanitize_filename(filename: str) -> str:
    """
    清理文件名，移除危险字符
    
    Args:
        filename: 原始文件名
    
    Returns:
        安全的文件名
    """
    name = os.path.basename(filename.strip())
    # 替换危险字符为下划线
    for pattern in DANGEROUS_PATTERNS:
        name = name.replace(pattern, '_')
    # 移除控制字符
    name = re.sub(r'[\x00-\x1f\x7f]', '', name)
    # 限制长度
    if len(name) > 255:
        stem, ext = os.path.splitext(name)
        name = stem[:255-len(ext)] + ext
    return name


def validate_file_size(size: int, max_size: int, file_type: str = "文件") -> Tuple[bool, str]:
    """
    验证文件大小
    
    Args:
        size: 文件大小（字节）
        max_size: 最大允许大小（字节）
        file_type: 文件类型描述（用于错误消息）
    
    Returns:
        (is_valid, message)
    """
    if size <= 0:
        return False, f"{file_type}为空"
    if size > max_size:
        size_mb = size / (1024 * 1024)
        max_mb = max_size / (1024 * 1024)
        return False, f"{file_type}过大（{size_mb:.1f}MB），最大允许 {max_mb:.1f}MB"
    return True, ""


def is_safe_zip_member(member_name: str, extract_dir: Path) -> bool:
    """
    检查ZIP成员路径是否安全（防止Zip Slip漏洞）

    Windows 与 POSIX 分隔符统一处理，同时拒绝绝对路径、盘符、UNC 与 .. 路径段，
    避免在 Linux 上放行 `..\\evil` 或在 Windows 上被盘符/ADS 绕过。
    """
    if not member_name or "\x00" in member_name:
        return False
    normalized = member_name.replace("\\", "/")
    if normalized.startswith("/") or re.match(r"^[A-Za-z]:", normalized):
        return False
    if any(part == ".." for part in normalized.split("/")):
        return False
    # 解析成员的绝对路径
    member_path = (extract_dir / member_name).resolve()
    try:
        member_path.relative_to(extract_dir.resolve())
        return True
    except ValueError:
        return False


def validate_zip_archive(
    zf,
    max_total_uncompressed: int,
    max_files: int = 2000,
    max_single_file: Optional[int] = None,
) -> Tuple[bool, str]:
    """防 Zip Slip / Zip Bomb：校验成员链接类型、文件数量、解压后总大小与压缩比"""
    infos = zf.infolist()
    if len(infos) > max_files:
        return False, f"ZIP 内文件数量过多（最多 {max_files} 个）"
    total = 0
    for info in infos:
        mode = (info.external_attr >> 16) & 0o170000
        if mode == 0o120000:
            return False, f"ZIP 不允许包含符号链接: {info.filename}"
        size = int(info.file_size or 0)
        if max_single_file and size > max_single_file:
            return False, f"ZIP 内单个文件过大: {info.filename}"
        total += size
        if total > max_total_uncompressed:
            limit_mb = max_total_uncompressed // (1024 * 1024)
            return False, f"ZIP 解压后总大小超过 {limit_mb}MB 上限"
        # 极高压缩比且体积不小，判定为疑似 Zip Bomb
        if size > 10 * 1024 * 1024 and info.compress_size > 0 and size / info.compress_size > 200:
            return False, f"ZIP 压缩比异常，疑似压缩炸弹: {info.filename}"
    return True, ""


def validate_json_workflow(data: dict) -> Tuple[bool, str]:
    """
    验证工作流JSON的基本结构
    
    Args:
        data: 解析后的JSON数据
    
    Returns:
        (is_valid, message)
    """
    if not isinstance(data, dict):
        return False, "工作流必须是JSON对象"
    
    # 检查是否包含workflow字段（ComfyUI格式）或本身就是workflow
    workflow = data.get('workflow', data)
    
    if not isinstance(workflow, dict):
        return False, "workflow字段必须是对象"
    
    # ComfyUI工作流应该包含节点（数字键或nodes数组）
    has_nodes = any(k.isdigit() for k in workflow.keys()) or 'nodes' in workflow
    if not has_nodes and not data.get('param_mapping'):
        return False, "工作流格式不正确，缺少节点定义"
    
    return True, ""
