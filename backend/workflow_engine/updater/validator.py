# -*- coding: utf-8 -*-
"""工作流更新器校验层

- 清单结构与 SHA256 校验
- 模板归一化结果 / 合同可执行性校验
- 本机 ComfyUI 节点与模型依赖预检
- 应用版本兼容性（SemVer 宽松比较）
"""

from __future__ import annotations

import hashlib
import os
import re
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

from core.workflow_contract import analyze

from .adapter import is_safe_template_path


MAX_MANIFEST_BYTES = 1024 * 1024  # 1 MB
MAX_TEMPLATE_BYTES = 2 * 1024 * 1024  # 2 MB
MAX_MANIFEST_ENTRIES = 500
SUPPORTED_SCHEMA_VERSION = 1
SUPPORTED_FORMATS = ("youhui-template", "comfyui-workflow")
_HEX64_RE = re.compile(r"^[0-9a-f]{64}$")


class ManifestError(ValueError):
    """清单不合法。"""


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def version_key(value: Any) -> Tuple[int, ...]:
    """把 1.2.3 / v2.1.0 / 2026.12.29 转成可比较整数元组；无法解析按 0。"""
    parts = re.findall(r"\d+", str(value or ""))
    if not parts:
        return (0,)
    return tuple(int(p) for p in parts[:6])


def compare_versions(a: Any, b: Any) -> int:
    """a > b 返回 1，相等 0，小于 -1。"""
    ka, kb = version_key(a), version_key(b)
    # 补零对齐，避免 1.0 与 1.0.0 被判成不等
    n = max(len(ka), len(kb))
    ka = ka + (0,) * (n - len(ka))
    kb = kb + (0,) * (n - len(kb))
    return (ka > kb) - (ka < kb)


def is_version_newer(candidate: Any, current: Any) -> bool:
    return compare_versions(candidate, current) > 0


def validate_manifest_schema(manifest: Any) -> Dict[str, Any]:
    if not isinstance(manifest, dict):
        raise ManifestError("manifest 不是 JSON 对象")
    schema_version = manifest.get("schema_version")
    if schema_version != SUPPORTED_SCHEMA_VERSION:
        raise ManifestError(f"不支持的 manifest schema_version: {schema_version!r}")
    templates = manifest.get("templates")
    if not isinstance(templates, list):
        raise ManifestError("manifest.templates 必须是数组")
    if len(templates) > MAX_MANIFEST_ENTRIES:
        raise ManifestError(f"manifest 条目过多（{len(templates)} > {MAX_MANIFEST_ENTRIES}）")
    seen: Set[str] = set()
    valid_entries: List[Dict[str, Any]] = []
    for idx, entry in enumerate(templates):
        if not isinstance(entry, dict):
            raise ManifestError(f"templates[{idx}] 不是对象")
        tid = str(entry.get("id") or "").strip()
        if not is_safe_template_path(tid):
            raise ManifestError(f"templates[{idx}].id 不合法: {tid!r}")
        if tid in seen:
            raise ManifestError(f"templates 中 id 重复: {tid}")
        seen.add(tid)
        # 清单结构错误直接拒绝整份清单；单条文件校验失败留给更新器逐条记录
        valid_entries.append(entry)
    return manifest


def validate_entry_basic(entry: Dict[str, Any], *, manifest: Optional[Dict[str, Any]] = None) -> List[str]:
    """校验单条清单项的基础字段，返回错误列表（不抛异常）。"""
    errors: List[str] = []
    tid = str(entry.get("id") or "")
    if not is_safe_template_path(tid):
        errors.append("id 不安全")
    repo_path = str(entry.get("repo_path") or "").strip().replace("\\", "/")
    if not repo_path or repo_path.startswith("/") or ":" in repo_path or ".." in repo_path.split("/"):
        errors.append("repo_path 不安全或为空")
    sha = str(entry.get("sha256") or "").lower()
    if not _HEX64_RE.match(sha):
        errors.append("sha256 格式不合法")
    fmt = str(entry.get("format") or "").strip()
    if fmt not in SUPPORTED_FORMATS:
        errors.append(f"不支持的 format: {fmt!r}")
    if not str(entry.get("version") or "").strip():
        errors.append("缺少 version")
    size = entry.get("size")
    if size is not None:
        try:
            if int(size) < 0 or int(size) > MAX_TEMPLATE_BYTES:
                errors.append("size 超出限制")
        except (TypeError, ValueError):
            errors.append("size 不是整数")
    min_app = entry.get("min_app_version") or (manifest or {}).get("app_min_version")
    if min_app and compare_versions(min_app, (manifest or {}).get("_current_app_version") or "999.0.0") > 0:
        # 单条兼容性由更新器判断，这里只做格式粗检
        if not re.match(r"^\d+(\.\d+)*$", str(min_app)):
            errors.append("min_app_version 格式不合法")
    return errors


def validate_normalized_template(template: Any, entry: Dict[str, Any]) -> Dict[str, Any]:
    """校验嫁接后的模板；返回 {ok, error, contract, workflow}。"""
    if not isinstance(template, dict):
        return {"ok": False, "error": "模板不是 JSON 对象"}
    if not isinstance(template.get("workflow"), dict) or not template["workflow"]:
        return {"ok": False, "error": "缺少有效的 workflow"}
    tid = str(template.get("id") or entry.get("id") or "")
    if tid != str(entry.get("id") or ""):
        return {"ok": False, "error": f"嫁接后模板 ID 不一致: {tid} != {entry.get('id')}"}
    if not is_safe_template_path(tid):
        return {"ok": False, "error": "模板 ID 不安全"}
    if not isinstance(template.get("param_mapping", {}), dict) or not isinstance(template.get("output_mapping", {}), dict):
        return {"ok": False, "error": "param_mapping / output_mapping 必须是对象"}
    try:
        contract = analyze(template["workflow"], template)
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": f"契约分析失败: {exc}"}
    if not contract.get("ok"):
        return {"ok": False, "error": "契约分析未通过: " + "; ".join(contract.get("warnings") or [])[:3], "contract": contract}
    if not contract.get("executable"):
        reasons = contract.get("blocked_reason") or []
        return {"ok": False, "error": "工作流不可执行: " + "; ".join(reasons[:3]), "contract": contract}
    # 防止 subgraph / 新型 UI 工作流转换时把加载器参数弄成索引或空值
    bad_nodes = []
    for node in (template.get("workflow") or {}).values():
        if not isinstance(node, dict):
            continue
        class_type = str(node.get("class_type") or "")
        inputs = node.get("inputs") or {}
        if class_type.endswith("Loader") or class_type.endswith("LoaderGGUF"):
            for key, value in inputs.items():
                if key.endswith("_name") and not isinstance(value, str):
                    bad_nodes.append(f"{class_type}.{key}")
    if bad_nodes:
        return {
            "ok": False,
            "error": "工作流转换后加载器参数异常（可能包含 subgraph）: " + ", ".join(bad_nodes[:3]),
            "contract": contract,
        }
    return {"ok": True, "error": "", "contract": contract}


def required_models_normalized(items: Any) -> List[Dict[str, Any]]:
    """把模板里的 required_models（str / dict 混用）统一成 dict 列表。"""
    out: List[Dict[str, Any]] = []
    seen: Set[str] = set()
    for item in items or []:
        if isinstance(item, str):
            name = item.strip()
            entry = {"name": name, "filename": name, "comfyui_dir": "", "directory": "models"}
        elif isinstance(item, dict):
            name = str(item.get("name") or item.get("filename") or "").strip()
            entry = dict(item)
            entry["name"] = name
            entry["filename"] = str(item.get("filename") or name)
            entry.setdefault("comfyui_dir", item.get("directory", "").replace("models/", "", 1) if item.get("directory") else "")
        else:
            continue
        if not name or name.lower() in seen:
            continue
        seen.add(name.lower())
        out.append(entry)
    return out


def find_comfyui_models_root(comfyui_base_dir: Optional[str]) -> Optional[Path]:
    roots = find_comfyui_models_roots(comfyui_base_dir)
    return roots[0] if roots else None


def find_comfyui_models_roots(comfyui_base_dir: Optional[str]) -> List[Path]:
    """返回所有可能的 models 根目录。

    有些机器 comfyui_path 指向 ComfyUI 本体（models 直接在下），
    有些指向上一级 portable 目录（真正模型在 ComfyUI/models），
    还有的在外层误建了一个空的 models 目录。全部收集后合并扫描，
    避免因为先命中空目录而把所有模型误报成缺失。
    """
    if not comfyui_base_dir:
        return []
    try:
        base = Path(comfyui_base_dir).expanduser()
    except Exception:  # noqa: BLE001
        return []
    roots: List[Path] = []
    for candidate in (base / "models", base / "ComfyUI" / "models"):
        try:
            if candidate.is_dir() and candidate not in roots:
                roots.append(candidate)
        except OSError:
            continue
    return roots


def scan_installed_models(comfyui_base_dir: Optional[str]) -> Optional[Set[str]]:
    """扫描 ComfyUI/models 下所有模型文件名（小写）；目录不可用返回 None 表示未知。"""
    roots = find_comfyui_models_roots(comfyui_base_dir)
    if not roots:
        return None
    names: Set[str] = set()
    try:
        for root in roots:
            for _dirpath, _dirnames, filenames in os.walk(root):
                for filename in filenames:
                    names.add(filename.lower())
    except OSError:
        return None
    return names


def normalize_model_lookup_name(name: str) -> str:
    """兼容 Windows 反斜杠路径 / 子目录写法，取最后一段文件名。"""
    return str(name or "").replace("\\", "/").split("/")[-1].strip().lower()


def check_dependencies(
    template: Dict[str, Any],
    *,
    installed_models: Optional[Set[str]],
    object_info: Optional[Dict[str, Any]],
) -> Dict[str, Any]:
    """检查本机依赖。inventory 为 None 表示该维度无法确认（跳过，不算缺）。"""
    contract = template.get("contract") or {}
    workflow = template.get("workflow") or {}
    if not contract:
        try:
            contract = analyze(workflow, template)
        except Exception:  # noqa: BLE001
            contract = {}

    models_checked = installed_models is not None
    missing_models: List[str] = []
    if models_checked:
        required = required_models_normalized(template.get("required_models"))
        for dep in required:
            fname = normalize_model_lookup_name(dep.get("filename") or dep.get("name") or "")
            if fname and fname not in installed_models:  # type: ignore[operator]
                missing_models.append(dep.get("filename") or dep.get("name") or fname)
    # 也核对合同里抠出来的模型文件名（防止旧模板 required_models 漏写）
    if models_checked:
        for raw_name in ((contract.get("requirements") or {}).get("models") or []):
            fname = normalize_model_lookup_name(str(raw_name))
            if fname and fname not in installed_models and raw_name not in missing_models:  # type: ignore[operator]
                missing_models.append(str(raw_name))

    nodes_checked = object_info is not None
    missing_nodes: List[str] = []
    if nodes_checked:
        needed = set((contract.get("requirements") or {}).get("nodes") or [])
        for node in workflow.values():
            if isinstance(node, dict) and node.get("class_type"):
                needed.add(str(node["class_type"]))
        available = set(object_info.keys())  # type: ignore[union-attr]
        missing_nodes = sorted(n for n in needed if n and n not in available)

    return {
        "models_checked": models_checked,
        "nodes_checked": nodes_checked,
        "missing_models": sorted(set(missing_models)),
        "missing_nodes": missing_nodes,
        "dependencies_ok": not missing_models and not missing_nodes,
        "verified": bool(models_checked or nodes_checked),
    }


def entry_min_app_version(entry: Dict[str, Any], manifest: Optional[Dict[str, Any]] = None) -> str:
    return str(entry.get("min_app_version") or (manifest or {}).get("app_min_version") or "").strip()


def is_entry_compatible(entry: Dict[str, Any], manifest: Optional[Dict[str, Any]], current_app_version: str) -> bool:
    required = entry_min_app_version(entry, manifest)
    if not required:
        return True
    return compare_versions(required, current_app_version) <= 0