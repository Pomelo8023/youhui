# -*- coding: utf-8 -*-
"""
自定义适配器管理API
用户可以上传自己的适配器代码，系统会自动加载并注册
"""

from utils.logger import get_logger
logger = get_logger("api.custom_adapters")


import os
import re
import sys
import json
import time
import shutil
import importlib
import importlib.util
from typing import Optional
from fastapi import APIRouter, UploadFile, File, HTTPException, Form, Depends
from pathlib import Path

from core.local_admin import require_local_admin
from utils.upload_security import is_safe_zip_member, validate_zip_archive

MAX_ADAPTER_UPLOAD_BYTES = 20 * 1024 * 1024
MAX_ADAPTER_UNCOMPRESSED_BYTES = 50 * 1024 * 1024

# 配置
BACKEND_DIR = Path(__file__).parent.parent
CUSTOM_ADAPTERS_DIR = BACKEND_DIR / "custom_adapters"
CUSTOM_ADAPTERS_DIR.mkdir(exist_ok=True)

# 初始化__init__.py
init_file = CUSTOM_ADAPTERS_DIR / "__init__.py"
if not init_file.exists():
    init_file.write_text("# 自定义适配器目录\n", encoding="utf-8")

router = APIRouter(prefix="/custom-adapters", tags=["自定义适配器"])


def _resolve_adapter_dir(adapter_id: str) -> Path:
    """严格校验适配器 ID 并确保目录在 CUSTOM_ADAPTERS_DIR 正下方（防 ../ 与反斜杠穿越）"""
    if not adapter_id or not re.fullmatch(r"[a-zA-Z0-9_-]+", adapter_id):
        raise HTTPException(status_code=400, detail="非法的适配器ID")
    base = CUSTOM_ADAPTERS_DIR.resolve()
    target = (base / adapter_id).resolve()
    if target.parent != base:
        raise HTTPException(status_code=400, detail="非法的适配器目录")
    return target


def get_adapter_list():
    """获取已安装的自定义适配器列表"""
    adapters = []
    if not CUSTOM_ADAPTERS_DIR.exists():
        return adapters
    
    for item in CUSTOM_ADAPTERS_DIR.iterdir():
        if item.is_dir() and not item.name.startswith("_"):
            # 检查是否有适配器文件
            adapter_file = item / "adapter.py"
            config_file = item / "config.json"
            if adapter_file.exists():
                config = {}
                if config_file.exists():
                    try:
                        config = json.loads(config_file.read_text(encoding="utf-8"))
                    except (json.JSONDecodeError, ValueError, TypeError):
                        pass
                adapters.append({
                    "id": item.name,
                    "name": config.get("name", item.name),
                    "description": config.get("description", ""),
                    "version": config.get("version", "1.0.0"),
                    "author": config.get("author", ""),
                    "installed_at": time.ctime(item.stat().st_mtime),
                    "has_config": config_file.exists(),
                })
    return adapters


@router.get("/list")
async def list_adapters():
    """获取自定义适配器列表"""
    try:
        adapters = get_adapter_list()
        return {
            "success": True,
            "message": "获取适配器列表成功",
            "data": {
                "adapters": adapters,
                "total": len(adapters)
            }
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取适配器列表失败: {e}")


@router.post("/upload", dependencies=[Depends(require_local_admin)])
async def upload_adapter(
    file: UploadFile = File(...),
    adapter_id: str = Form(...)
):
    """
    上传自定义适配器
    
    支持两种格式：
    1. 单个adapter.py文件
    2. ZIP压缩包（包含adapter.py和config.json）
    """
    try:
        # 安全检查：适配器ID只能包含字母、数字、下划线、连字符
        adapter_dir = _resolve_adapter_dir(adapter_id or "")
        adapter_dir.mkdir(exist_ok=True)
        
        # 分块读取并限制上传体积，避免大文件整块读进内存
        chunks = []
        total = 0
        while True:
            chunk = await file.read(1024 * 1024)
            if not chunk:
                break
            total += len(chunk)
            if total > MAX_ADAPTER_UPLOAD_BYTES:
                raise HTTPException(status_code=413, detail="适配器文件过大（上限 20MB）")
            chunks.append(chunk)
        content = b"".join(chunks)
        
        # 判断文件类型
        filename = file.filename.lower()
        
        if filename.endswith('.zip'):
            # ZIP文件：解压
            import zipfile
            import io
            try:
                with zipfile.ZipFile(io.BytesIO(content)) as zf:
                    zip_ok, zip_msg = validate_zip_archive(zf, MAX_ADAPTER_UNCOMPRESSED_BYTES, max_files=500)
                    if not zip_ok:
                        raise HTTPException(status_code=400, detail=zip_msg)
                    # 安全检查：防止 Zip Slip（含反斜杠、盘符、符号链接解析）
                    for name in zf.namelist():
                        if not is_safe_zip_member(name, adapter_dir):
                            raise HTTPException(status_code=400, detail=f"ZIP文件包含非法路径: {name}")
                    zf.extractall(adapter_dir)
            except zipfile.BadZipFile:
                raise HTTPException(status_code=400, detail="无效的ZIP文件")
        elif filename.endswith('.py'):
            # Python文件：保存为adapter.py
            adapter_file = adapter_dir / "adapter.py"
            adapter_file.write_bytes(content)
            
            # 创建默认config.json
            config = {
                "name": adapter_id,
                "description": f"自定义适配器: {adapter_id}",
                "version": "1.0.0",
                "author": "user"
            }
            config_file = adapter_dir / "config.json"
            config_file.write_text(json.dumps(config, indent=2, ensure_ascii=False), encoding="utf-8")
        else:
            raise HTTPException(status_code=400, detail="不支持的文件格式，请上传.py或.zip文件")
        
        # 验证适配器文件是否存在
        adapter_file = adapter_dir / "adapter.py"
        if not adapter_file.exists():
            raise HTTPException(status_code=400, detail="适配器文件adapter.py不存在")
        
        # 只做语法检查，绝不执行上传的代码；实际加载由调用方决定
        try:
            source = adapter_file.read_text(encoding="utf-8")
            compile(source, str(adapter_file), "exec")
        except UnicodeDecodeError:
            raise HTTPException(status_code=400, detail="适配器文件必须为 UTF-8 编码的 Python 源码")
        except SyntaxError as e:
            raise HTTPException(status_code=400, detail=f"适配器语法错误: {e}")
        
        return {
            "success": True,
            "message": f"适配器 {adapter_id} 上传成功",
            "data": {
                "adapter_id": adapter_id,
                "path": str(adapter_dir),
                "files": [f.name for f in adapter_dir.iterdir()]
            }
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"上传适配器失败: {e}")


@router.delete("/{adapter_id}", dependencies=[Depends(require_local_admin)])
async def delete_adapter(adapter_id: str):
    """删除自定义适配器"""
    adapter_dir = _resolve_adapter_dir(adapter_id)
    try:
        if not adapter_dir.exists():
            raise HTTPException(status_code=404, detail=f"适配器不存在: {adapter_id}")
        
        # 删除目录
        shutil.rmtree(adapter_dir)
        
        return {
            "success": True,
            "message": f"适配器 {adapter_id} 删除成功"
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"删除适配器失败: {e}")


@router.get("/{adapter_id}/config")
async def get_adapter_config(adapter_id: str):
    """获取适配器配置"""
    adapter_dir = _resolve_adapter_dir(adapter_id)
    try:
        if not adapter_dir.exists():
            raise HTTPException(status_code=404, detail=f"适配器不存在: {adapter_id}")
        
        config_file = adapter_dir / "config.json"
        if not config_file.exists():
            return {
                "success": True,
                "data": {}
            }
        
        config = json.loads(config_file.read_text(encoding="utf-8"))
        return {
            "success": True,
            "data": config
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取适配器配置失败: {e}")


@router.get("/template")
async def get_adapter_template():
    """获取适配器模板代码（供用户参考）"""
    template = '''"""
自定义适配器模板
继承BaseModelAdapter，实现以下方法：
- generate(params): 提交生成任务
- getStatus(jobId): 获取任务状态
- getResult(jobId): 获取生成结果
- getCapabilities(): 获取模型能力声明
- cancel(jobId): 取消任务
"""

from adapters.base_adapter import BaseModelAdapter, GenerateParams, JobStatus, ModelResult, ModelCapabilities


class MyCustomAdapter(BaseModelAdapter):
    """我的自定义适配器"""
    
    model_id = "my-custom-model"
    model_name = "我的自定义模型"
    model_type = "local"  # 或 "cloud"
    
    async def generate(self, params: GenerateParams) -> dict:
        """提交生成任务"""
        # TODO: 实现你的生成逻辑
        job_id = f"custom_{int(time.time())}"
        return {
            "job_id": job_id,
            "status": "waiting"
        }
    
    async def getStatus(self, jobId: str) -> JobStatus:
        """获取任务状态"""
        # TODO: 实现你的状态查询逻辑
        return {
            "job_id": jobId,
            "status": "generating",
            "progress": 50,
            "message": "正在生成..."
        }
    
    async def getResult(self, jobId: str) -> ModelResult:
        """获取生成结果"""
        # TODO: 实现你的结果获取逻辑
        return {
            "type": "video",
            "url": "/outputs/result.mp4",
            "local_path": "C:/outputs/result.mp4",
            "metadata": {}
        }
    
    async def getCapabilities(self) -> ModelCapabilities:
        """获取模型能力声明"""
        return {
            "name": self.model_name,
            "type": self.model_type,
            "description": "我的自定义模型",
            "params": {
                "prompt": {
                    "type": "string",
                    "required": True,
                    "label": "画面描述"
                },
                "steps": {
                    "type": "int",
                    "required": False,
                    "label": "采样步数",
                    "default": 12,
                    "min": 4,
                    "max": 30
                }
            },
            "output": {
                "type": "video",
                "format": "mp4",
                "has_audio": True
            }
        }
    
    async def cancel(self, jobId: str) -> bool:
        """取消任务"""
        # TODO: 实现你的取消逻辑
        return True


# 导出适配器实例
adapter = MyCustomAdapter()
'''
    
    return {
        "success": True,
        "message": "获取适配器模板成功",
        "data": {
            "template": template,
            "filename": "adapter.py"
        }
    }
