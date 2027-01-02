# -*- coding: utf-8 -*-
"""
柚绘 - 环境诊断与工作流体检

把「提交任务之后才失败」提前到「打开软件就告诉用户哪里没配好」：
- ComfyUI 是否在线 / 版本 / 队列是否堆积
- FFmpeg 是否存在 / 编码器与字幕滤镜是否可用
- 工作流 JSON 结构是否合法、节点是否被 ComfyUI 支持、依赖模型是否齐全
- 目录是否可写、磁盘是否够用、密钥池是否配置
- Python / 依赖版本是否满足 requirements

所有函数只做只读探测，不修改任何文件，可安全被前端反复调用。
"""

from __future__ import annotations

import json
import os
import platform
import re
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from utils.logger import get_logger
from utils.ffmpeg_runner import FFmpegRunner, check_disk_space

logger = get_logger("core.diagnostics")

BACKEND_DIR = Path(__file__).resolve().parent.parent

# ComfyUI 里模型加载节点常见的输入名 -> 模型类别
MODEL_INPUT_KEYS = {
    "ckpt_name": "checkpoints",
    "unet_name": "diffusion_models",
    "lora_name": "loras",
    "vae_name": "vae",
    "control_net_name": "controlnet",
    "clip_name": "text_encoders",
    "clip_name1": "text_encoders",
    "clip_name2": "text_encoders",
    "clip_vision_name": "clip_vision",
    "style_model_name": "style_models",
    "upscale_model_name": "upscale_models",
    "model_name": "checkpoints",
}

# 这些节点类型属于 ComfyUI 内置，缺失说明工作流来自更新的版本
_CORE_NODE_HINTS = ("Loader", "Sampler", "VAEDecode", "VAEEncode", "SaveImage", "PreviewImage")


def _ok(status: str, message: str, **extra) -> Dict[str, Any]:
    return {"status": status, "ok": status in ("ok", "warn"), "message": message, **extra}


def _http_json(url: str, timeout: float = 5.0) -> Tuple[bool, Any, str]:
    try:
        req = urllib.request.Request(url, headers={"Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return True, json.loads(resp.read().decode("utf-8", "replace") or "{}"), ""
    except urllib.error.HTTPError as e:
        return False, None, f"HTTP {e.code}"
    except urllib.error.URLError as e:
        return False, None, f"无法连接：{e.reason}"
    except Exception as e:  # noqa: BLE001
        return False, None, str(e)


# ==================== ComfyUI ====================

def check_comfyui(base_url: str, timeout: float = 3.0) -> Dict[str, Any]:
    """探测 ComfyUI 服务状态"""
    base = (base_url or "").rstrip("/")
    if not base:
        return _ok("error", "未配置 ComfyUI 地址")

    ok, data, err = _http_json(f"{base}/system_stats", timeout)
    if not ok:
        return _ok(
            "error",
            f"ComfyUI 未响应（{err}）",
            hint="请先启动 ComfyUI，或在设置里改成实际端口（默认 8188）",
            url=base,
        )

    system = (data or {}).get("system") or {}
    devices = (data or {}).get("devices") or []
    version = system.get("comfyui_version") or system.get("version") or "unknown"

    # 队列状态：看是否已有任务在跑
    queue_info: Dict[str, Any] = {}
    ok_q, q, _ = _http_json(f"{base}/queue", timeout=3)
    if ok_q and isinstance(q, dict):
        running = len(q.get("queue_running") or [])
        pending = len(q.get("queue_pending") or [])
        queue_info = {"running": running, "pending": pending}
        if running > 0:
            queue_info["message"] = f"当前有 {running} 个任务在生成"

    vram = None
    for dev in devices:
        if isinstance(dev, dict) and dev.get("vram_total"):
            vram = {
                "name": dev.get("name"),
                "vram_total_mb": round(dev["vram_total"] / (1024 * 1024)),
                "vram_free_mb": round((dev.get("vram_free") or 0) / (1024 * 1024)),
            }
            break

    warnings: List[str] = []
    running_now = int(queue_info.get("running") or 0)
    pending_now = int(queue_info.get("pending") or 0)
    if running_now > 0:
        warnings.append(f"当前有 {running_now} 个任务运行中，新任务会排队")
    if pending_now >= 3:
        warnings.append(f"队列已有 {pending_now} 个等待任务，建议减少批量数量")
    if vram and int(vram.get("vram_free_mb") or 0) < 1500:
        warnings.append(f"可用显存只剩 {vram.get('vram_free_mb')} MB，可能影响生成")

    return _ok(
        "warn" if warnings else "ok",
        f"ComfyUI 在线（版本 {version}）",
        version=version,
        url=base,
        queue=queue_info,
        device=vram,
        warnings=warnings,
        hint=warnings[0] if warnings else "",
    )


_OBJECT_INFO_CACHE: Dict[str, Any] = {"data": None, "at": 0.0, "url": "", "ttl": 60.0}


def fetch_object_info(base_url: str, timeout: float = 3.0) -> Optional[Dict[str, Any]]:
    """拉取 ComfyUI 节点定义（用于校验工作流）

    批量体检时会被调用上百次，这里做 60 秒缓存（失败也缓存，避免
    ComfyUI 离线时每个工作流都等一次超时）。
    """
    base = (base_url or "").rstrip("/")
    now = time.time()
    if (_OBJECT_INFO_CACHE["url"] == base
            and now - _OBJECT_INFO_CACHE["at"] < _OBJECT_INFO_CACHE["ttl"]):
        return _OBJECT_INFO_CACHE["data"]

    ok, data, err = _http_json(f"{base}/object_info", timeout)
    result = data if (ok and isinstance(data, dict)) else None
    if result is None:
        logger.warning(f"[diagnostics] 获取 object_info 失败: {err}")

    _OBJECT_INFO_CACHE.update({"data": result, "at": now, "url": base})
    return result


# ==================== FFmpeg ====================

def check_ffmpeg(ffmpeg_path: str = "ffmpeg") -> Dict[str, Any]:
    """探测 FFmpeg：可执行、版本、h264/aac 编码器、字幕滤镜"""
    runner = FFmpegRunner(ffmpeg_path)
    version = runner.version()
    if not version:
        return _ok(
            "error",
            "未检测到 FFmpeg",
            hint="把 ffmpeg.exe 放进 PATH，或在设置里填写完整路径",
            path=ffmpeg_path,
        )

    encoders = runner.encoders()
    filters = runner.filters()
    has_h264 = any(e in encoders for e in ("libx264", "h264", "h264_nvenc", "h264_qsv"))
    has_aac = "aac" in encoders
    has_drawtext = "drawtext" in filters
    has_subtitles = "subtitles" in filters

    warnings: List[str] = []
    if not has_h264:
        warnings.append("缺少 H.264 编码器，无法输出通用 mp4")
    if not has_aac:
        warnings.append("缺少 AAC 编码器，音轨可能无法写入")
    if not has_drawtext:
        warnings.append("缺少 drawtext 滤镜，字幕烧录会被跳过")
    if not has_subtitles:
        warnings.append("缺少 subtitles 滤镜，ASS/SRT 字幕烧录不可用")

    return _ok(
        "warn" if warnings else "ok",
        "FFmpeg 可用" + ("（部分能力受限）" if warnings else ""),
        version=version,
        path=ffmpeg_path,
        encoders={"h264": has_h264, "aac": has_aac},
        filters={"drawtext": has_drawtext, "subtitles": has_subtitles},
        warnings=warnings,
        ffprobe=runner.ffprobe_path,
    )


# ==================== 工作流体检 ====================

def _iter_api_nodes(workflow: Dict[str, Any]):
    """遍历 API 格式工作流 {node_id: {class_type, inputs}}"""
    for node_id, node in (workflow or {}).items():
        if isinstance(node, dict) and "class_type" in node:
            yield str(node_id), node


def _iter_ui_nodes(workflow: Dict[str, Any]):
    """遍历 UI 格式工作流 {nodes: [...]}"""
    for idx, node in enumerate((workflow or {}).get("nodes") or []):
        if isinstance(node, dict):
            yield str(node.get("id", idx)), node


def _unwrap_workflow(workflow: Any) -> Any:
    """
    剥掉模板包装层。
    柚绘的工作流模板普遍是 {"id","name","workflow": {...}}，
    也兼容 {"prompt": {...}} / {"workflow_json": {...}} 这类导出格式。
    """
    if not isinstance(workflow, dict):
        return workflow
    for key in ("workflow", "workflow_json", "prompt", "api_workflow"):
        inner = workflow.get(key)
        if isinstance(inner, dict) and inner:
            # 内层必须是节点表，而不是另一层元数据
            if any(isinstance(v, dict) and "class_type" in v for v in inner.values()):
                return inner
            if isinstance(inner.get("nodes"), list):
                return inner
    return workflow


def _collect_models(nodes) -> Dict[str, List[str]]:
    """从工作流节点里收集依赖的模型文件名"""
    found: Dict[str, set] = {}
    for _nid, node in nodes:
        raw_inputs = node.get("inputs")
        if isinstance(raw_inputs, dict):
            node_class = str(node.get("class_type") or "")
            for key, value in raw_inputs.items():
                if key in MODEL_INPUT_KEYS and isinstance(value, str) and value:
                    category = MODEL_INPUT_KEYS[key]
                    # AnimateDiff 的 model_name 是运动模型，不是 checkpoint
                    if key == "model_name" and "AnimateDiff" in node_class:
                        category = "animatediff_models"
                    found.setdefault(category, set()).add(value)
        elif isinstance(raw_inputs, list):
            # 数组型输入：按扩展名兜底识别模型文件名
            for value in raw_inputs:
                if isinstance(value, str) and "." in value:
                    ext = value.rsplit(".", 1)[-1].lower()
                    if ext in ("safetensors", "ckpt"):
                        found.setdefault("checkpoints", set()).add(value)
                    elif ext in ("pt", "pth"):
                        found.setdefault("loras", set()).add(value)

        # UI 格式没有 key 名，只能靠扩展名兜底
        widgets = node.get("widgets_values")
        if isinstance(widgets, list):
            for value in widgets:
                if not isinstance(value, str) or "." not in value:
                    continue
                ext = value.rsplit(".", 1)[-1].lower()
                category = {
                    "safetensors": "checkpoints", "ckpt": "checkpoints",
                    "pt": "loras", "pth": "loras", "onnx": "upscale_models",
                    "gguf": "diffusion_models",
                }.get(ext)
                if category:
                    found.setdefault(category, set()).add(value)
    return {k: sorted(v) for k, v in found.items()}


def _spec_options(spec: Any) -> Optional[List[str]]:
    """读取 ComfyUI object_info 的选项清单（兼容旧 list 和新 COMBO 结构）"""
    if not isinstance(spec, list) or not spec:
        return None
    if isinstance(spec[0], list):
        return [str(x) for x in spec[0]]
    if spec[0] == "COMBO" and len(spec) > 1 and isinstance(spec[1], dict):
        options = spec[1].get("options")
        if isinstance(options, list):
            return [str(x) for x in options]
    return None


def _available_models_from_object_info(
    object_info: Dict[str, Any], category: str
) -> Optional[List[str]]:
    """从 ComfyUI 节点定义里读出某类模型的可用清单"""
    loader_map = {
        "checkpoints": ["CheckpointLoaderSimple", "CheckpointLoader"],
        "loras": ["LoraLoader", "LoraLoaderModelOnly"],
        "vae": ["VAELoader"],
        "controlnet": ["ControlNetLoader"],
        "diffusion_models": ["UNETLoader"],
        "text_encoders": ["CLIPLoader", "DualCLIPLoader"],
        "upscale_models": ["UpscaleModelLoader"],
        "clip_vision": ["CLIPVisionLoader"],
        "style_models": ["StyleModelLoader"],
        "animatediff_models": ["ADE_AnimateDiffLoaderGen1", "ADE_LoadAnimateDiffModel"],
    }
    for node_name in loader_map.get(category, []):
        node_def = object_info.get(node_name)
        if not node_def:
            continue
        required = (node_def.get("input") or {}).get("required") or {}
        for key in MODEL_INPUT_KEYS:
            if key in required:
                options = _spec_options(required[key])
                if options is not None:
                    return options
    return None


def validate_workflow(
    workflow: Dict[str, Any],
    comfyui_url: Optional[str] = None,
    comfyui_base_dir: Optional[str] = None,
) -> Dict[str, Any]:
    """
    工作流体检：结构 + 节点 + 模型。
    返回 {ok, issues:[{level, code, message, hint}], nodes, models}
    """
    issues: List[Dict[str, str]] = []

    def add(level: str, code: str, message: str, hint: str = "") -> None:
        issues.append({"level": level, "code": code, "message": message, "hint": hint})

    if not isinstance(workflow, dict) or not workflow:
        add("error", "empty", "工作流为空或不是合法 JSON")
        return {"ok": False, "issues": issues, "nodes": 0, "models": {}}

    workflow = _unwrap_workflow(workflow)
    api_nodes = list(_iter_api_nodes(workflow))
    ui_nodes = list(_iter_ui_nodes(workflow))
    nodes = api_nodes or ui_nodes
    if not nodes:
        add("error", "no_nodes", "工作流里没有任何节点（既不是 API 格式也不是 UI 格式）")
        return {"ok": False, "issues": issues, "nodes": 0, "models": {}}

    if not api_nodes:
        add("warn", "ui_format",
            "这是 ComfyUI 界面导出的 UI 格式工作流，柚绘提交需要 API 格式",
            "在 ComfyUI 里用「Save (API Format)」重新导出")

    object_info = fetch_object_info(comfyui_url) if comfyui_url else None
    if comfyui_url and object_info is None:
        add("warn", "comfyui_offline",
            "ComfyUI 未连接，无法校验节点与模型是否存在",
            "启动 ComfyUI 后重新体检")

    # 节点校验
    if object_info:
        known = set(object_info.keys())
        unknown = sorted({n.get("class_type") for _i, n in nodes
                          if n.get("class_type") and n["class_type"] not in known})
        for name in unknown:
            add("error", "unknown_node",
                f"ComfyUI 不认识节点「{name}」",
                "缺少对应的自定义节点包，请先在 ComfyUI Manager 里安装")

    # 必填输入校验（仅 API 格式 + 字典型输入能可靠判断）
    for nid, node in api_nodes:
        raw_inputs = node.get("inputs")
        if isinstance(raw_inputs, list):
            # 数组型 inputs 是按位置传参的旧格式，无法按名字校验必填项
            continue
        inputs = raw_inputs or {}
        # Reroute/Note 这类节点本来就没有输入，不应算问题
        if not inputs and node.get("class_type") not in ("Reroute", "Note", "PrimitiveNode"):
            add("warn", "empty_inputs",
                f"节点 {nid}（{node.get('class_type')}）没有任何输入参数")
        if object_info:
            node_def = object_info.get(node.get("class_type") or "")
            if node_def:
                required = (node_def.get("input") or {}).get("required") or {}
                missing = [k for k in required if k not in inputs]
                if missing:
                    add("error", "missing_input",
                        f"节点 {nid}（{node.get('class_type')}）缺少必填参数：{', '.join(missing)}")

    # 模型校验
    models = _collect_models(nodes)
    missing_models: Dict[str, List[str]] = {}
    for category, names in models.items():
        available: Optional[List[str]] = None
        if object_info:
            available = _available_models_from_object_info(object_info, category)
        if available is None and comfyui_base_dir:
            # comfyui_path 有的机器填的是 ComfyUI 本体目录，有的填它上一层（如 backend/comfyui），
            # 两种都要能定位到 models/；否则离线体检会把已装好的模型误报成缺失
            base = Path(comfyui_base_dir)
            models_root = next(
                (p for p in (base / "models", base / "ComfyUI" / "models") if p.is_dir()),
                None,
            )
            folder = (models_root / category) if models_root else None
            if folder and folder.is_dir():
                available = [p.name for p in folder.rglob("*") if p.is_file()]
        if available is None:
            continue
        missing = [n for n in names if n not in available]
        if missing:
            missing_models[category] = missing
            add("error", "missing_model",
                f"{category} 缺少模型：{', '.join(missing)}",
                f"把模型放到 ComfyUI/models/{category}/ 下")

    errors = [i for i in issues if i["level"] == "error"]
    return {
        "ok": not errors,
        "issues": issues,
        "nodes": len(nodes),
        "models": models,
        "missing_models": missing_models,
        "format": "api" if api_nodes else "ui",
    }


def validate_workflow_file(path: str, comfyui_url: Optional[str] = None, comfyui_base_dir: Optional[str] = None) -> Dict[str, Any]:
    """按路径校验工作流文件（限制在项目目录内）"""
    target = Path(path).resolve()
    backend_root = BACKEND_DIR.resolve()
    if target != backend_root and not target.is_relative_to(backend_root):
        return {"ok": False, "issues": [{
            "level": "error", "code": "outside_project",
            "message": "只允许校验项目目录内的工作流文件", "hint": "",
        }], "nodes": 0, "models": {}}
    if not target.is_file():
        return {"ok": False, "issues": [{
            "level": "error", "code": "not_found", "message": "文件不存在", "hint": "",
        }], "nodes": 0, "models": {}}
    try:
        workflow = json.loads(target.read_text(encoding="utf-8"))
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "issues": [{
            "level": "error", "code": "invalid_json",
            "message": f"JSON 解析失败：{e}", "hint": "",
        }], "nodes": 0, "models": {}}
    result = validate_workflow(workflow, comfyui_url, comfyui_base_dir)
    result["file"] = str(target)
    return result


# ==================== 运行环境 ====================

def check_directories() -> Dict[str, Any]:
    """检查关键目录是否可写"""
    from core.runtime_paths import app_root
    base = app_root()
    dirs = {
        "data": base / "data",
        "output": base / "output",
        "temp": base / "temp",
        "storage": base / "storage",
    }
    detail = {}
    bad = []
    for name, path in dirs.items():
        try:
            path.mkdir(parents=True, exist_ok=True)
            probe = path / ".write_probe"
            probe.write_text("ok", encoding="utf-8")
            probe.unlink()
            detail[name] = {"path": str(path), "writable": True}
        except Exception as e:  # noqa: BLE001
            detail[name] = {"path": str(path), "writable": False, "error": str(e)}
            bad.append(name)
    if bad:
        return _ok("error", f"目录不可写：{', '.join(bad)}", dirs=detail)
    return _ok("ok", "目录读写正常", dirs=detail)


def check_dependency_versions() -> Dict[str, Any]:
    """核心依赖版本自检（不联网）"""
    problems: List[str] = []
    versions: Dict[str, str] = {"python": platform.python_version()}

    if sys.version_info < (3, 10):
        problems.append(f"Python {platform.python_version()} 过低，需要 3.10+")

    for pkg in ("fastapi", "pydantic", "uvicorn"):
        try:
            module = __import__(pkg)
            versions[pkg] = getattr(module, "__version__", "unknown")
        except Exception:  # noqa: BLE001
            problems.append(f"缺少依赖 {pkg}")

    if versions.get("pydantic", "").startswith("1."):
        problems.append("pydantic 是 1.x，本项目需要 2.x")

    return _ok("warn" if problems else "ok",
               "依赖正常" if not problems else "；".join(problems),
               versions=versions, problems=problems)


def check_api_keys() -> Dict[str, Any]:
    """检查云端密钥池（只判断是否配置，不返回密钥内容）"""
    pool_path = BACKEND_DIR / "agnes_key_pool.json"
    if not pool_path.is_file():
        return _ok("warn", "未配置 Agnes 密钥池（本地模式可忽略）")
    try:
        data = json.loads(pool_path.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return _ok("error", "密钥池文件格式损坏")
    keys = data.get("keys") if isinstance(data, dict) else data
    count = len(keys) if isinstance(keys, list) else 0
    if count == 0:
        return _ok("warn", "密钥池为空（本地模式可忽略）")
    return _ok("ok", f"已配置 {count} 个云端密钥（内容不展示）", count=count)


def check_system_resources() -> Dict[str, Any]:
    """系统内存 / CPU 体检（不联网，缺少 psutil 时降级为提示）"""
    psutil = None
    try:
        import psutil as _psutil  # type: ignore
        psutil = _psutil
    except Exception:  # noqa: BLE001
        psutil = None

    if psutil is not None:
        try:
            mem = psutil.virtual_memory()
            total_mb = int(mem.total // (1024 * 1024))
            avail_mb = int(mem.available // (1024 * 1024))
            cpu_logical = psutil.cpu_count(logical=True) or os.cpu_count() or 0
            cpu_physical = psutil.cpu_count(logical=False) or 0
            source = "psutil"
        except Exception:  # noqa: BLE001
            total_mb = avail_mb = 0
            cpu_logical = os.cpu_count() or 0
            cpu_physical = 0
            source = "winapi"
    else:
        # 打包环境可能没装 psutil，Windows 用系统 API 兜底
        total_mb = avail_mb = 0
        cpu_logical = os.cpu_count() or 0
        cpu_physical = 0
        source = "winapi"

    if source == "winapi" and total_mb <= 0 and sys.platform == "win32":
        try:
            import ctypes

            class _MemoryStatusEx(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]

            stat = _MemoryStatusEx()
            stat.dwLength = ctypes.sizeof(_MemoryStatusEx)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)):
                total_mb = int(stat.ullTotalPhys // (1024 * 1024))
                avail_mb = int(stat.ullAvailPhys // (1024 * 1024))
        except Exception:  # noqa: BLE001
            pass
    if total_mb <= 0:
        return _ok("warn", "未安装 psutil，跳过内存检测", hint="在运行环境安装 psutil 后可查看可用内存")

    warnings: List[str] = []
    if avail_mb < 2048:
        warnings.append("可用内存不足 2GB，生成可能被系统拖慢或中断")
    elif avail_mb < 4096:
        warnings.append("可用内存低于 4GB，建议先关闭占用内存的程序")
    message = f"内存可用 {avail_mb} MB / {total_mb} MB · CPU {cpu_logical} 线程"
    return _ok(
        "warn" if warnings else "ok",
        message,
        memory_total_mb=total_mb,
        memory_available_mb=avail_mb,
        cpu_logical=cpu_logical,
        cpu_physical=cpu_physical,
        warnings=warnings,
        hint=warnings[0] if warnings else "",
    )


_MODEL_DIRS = {
    "checkpoints": "主模型",
    "diffusion_models": "扩散模型",
    "unet": "扩散模型",
    "loras": "LoRA",
    "vae": "VAE",
    "controlnet": "ControlNet",
    "upscale_models": "放大模型",
    "text_encoders": "文本编码器",
    "clip": "文本编码器",
    "clip_vision": "视觉编码器",
}
_MODEL_EXTS = {".safetensors", ".ckpt", ".pt", ".pth", ".bin", ".gguf", ".onnx"}


def _find_comfyui_dir(explicit: str = "") -> Optional[Path]:
    candidates: List[Path] = []
    if explicit:
        candidates.append(Path(explicit))
    try:
        from utils.comfyui_discovery import load_memory
        remembered = (load_memory() or {}).get("path")
        if remembered:
            candidates.append(Path(remembered))
    except Exception:  # noqa: BLE001
        pass
    # 项目内置 / 常见便携版位置兜底
    candidates.extend([
        BACKEND_DIR / "comfyui" / "ComfyUI",
        BACKEND_DIR.parent / "ComfyUI",
    ])
    for candidate in candidates:
        try:
            if candidate.is_dir() and (candidate / "models").is_dir():
                return candidate
        except OSError:
            continue
    return None


def check_models(comfyui_path: str = "") -> Dict[str, Any]:
    """盘点 ComfyUI 模型目录：主模型 / LoRA / VAE 等数量。

    只统计文件数量，不读取大权重内容；云端模式没有本地目录时只给提示不报错。
    """
    base = _find_comfyui_dir(comfyui_path)
    if base is None:
        return _ok(
            "warn",
            "未找到 ComfyUI 模型目录（云端模式可忽略）",
            hint="在 config.json 填 comfyui_path，或把 ComfyUI 放到项目 backend/comfyui/ComfyUI",
        )

    counts: Dict[str, int] = {}
    details: Dict[str, List[str]] = {}
    model_root = base / "models"
    for folder_name, label in _MODEL_DIRS.items():
        folder = model_root / folder_name
        if not folder.is_dir():
            continue
        found: List[str] = []
        try:
            for item in folder.rglob("*"):
                if item.is_file() and item.suffix.lower() in _MODEL_EXTS:
                    found.append(item.name)
                    if len(found) >= 999:  # 防御超大目录：页面只需要知道数量级
                        break
        except OSError:
            continue
        if found:
            counts[label] = counts.get(label, 0) + len(found)
            details.setdefault(label, []).extend(found[:8])

    main_count = counts.get("主模型", 0) + counts.get("扩散模型", 0)
    total = sum(counts.values())
    summary = "、".join(f"{k} {v}" for k, v in counts.items()) or "未发现模型文件"
    warnings: List[str] = []
    if main_count == 0:
        warnings.append("没有发现主模型或扩散模型，本地生成前需要先放权重")
    return _ok(
        "warn" if warnings else "ok",
        f"模型盘点：{summary}" + (f"（共 {total} 个）" if total else ""),
        path=str(model_root),
        counts=counts,
        samples=details,
        warnings=warnings,
        hint=(warnings[0] + "；把模型放到 ComfyUI/models/ 对应目录") if warnings else "",
    )


def check_disk(output_dir: Optional[str] = None) -> Dict[str, Any]:
    """磁盘空间检查，合成成片至少留 5GB"""
    path = output_dir or str(BACKEND_DIR / "output")
    info = check_disk_space(path, need_mb=5000)
    extra = {k: v for k, v in info.items() if k not in ("ok", "message")}
    return _ok("ok" if info["ok"] else "warn", info["message"], **extra)


def cleanup_stale_temp(max_age_hours: float = 24.0) -> Dict[str, int]:
    """
    清理上次异常退出残留的临时产物：
    - output 目录下未完成的 *.part.mp4
    - temp 目录下的 concat 列表文件
    只清理超过 max_age_hours 的文件，避免误删正在跑的任务。
    """
    cutoff = time.time() - max_age_hours * 3600
    removed = {"part_files": 0, "temp_lists": 0, "bytes": 0}

    def _sweep(root: Path, pattern: str, key: str, recursive: bool = True) -> None:
        if not root.is_dir():
            return
        # 系统临时目录里文件成千上万且可能有深层大目录，递归扫描会拖慢启动几十秒；
        # 本应用写入的临时列表（NamedTemporaryFile / mkstemp）都在 temp 根目录。
        iterator = root.rglob(pattern) if recursive else root.glob(pattern)
        for path in iterator:
            try:
                if path.is_file() and path.stat().st_mtime < cutoff:
                    size = path.stat().st_size
                    path.unlink()
                    removed[key] += 1
                    removed["bytes"] += size
            except OSError:
                continue

    _sweep(BACKEND_DIR / "output", "*.part.mp4", "part_files")
    _sweep(Path(tempfile.gettempdir()), "tmp*.txt", "temp_lists", recursive=False)
    if removed["part_files"] or removed["temp_lists"]:
        logger.info(f"[cleanup] 清理临时文件 {removed}")
    return removed


def run_full_diagnostics(
    comfyui_url: str,
    ffmpeg_path: str = "ffmpeg",
    comfyui_path: str = "",
) -> Dict[str, Any]:
    """一次性跑完全部体检，给前端一个总览"""
    checks = {
        "comfyui": check_comfyui(comfyui_url),
        "ffmpeg": check_ffmpeg(ffmpeg_path),
        "system": check_system_resources(),
        "models": check_models(comfyui_path),
        "directories": check_directories(),
        "disk": check_disk(),
        "dependencies": check_dependency_versions(),
        "api_keys": check_api_keys(),
    }
    errors = [k for k, v in checks.items() if v["status"] == "error"]
    warns = [k for k, v in checks.items() if v["status"] == "warn"]
    ok_count = len([v for v in checks.values() if v.get("status") == "ok"])
    ready = "comfyui" not in errors and "ffmpeg" not in errors
    summary = ("环境就绪，可以开始生成" if ready and not errors
               else "环境有问题，请按提示修复")
    if warns or errors:
        summary += f"（{ok_count}/{len(checks)} 项正常，{len(warns)} 项注意，{len(errors)} 项异常）"
    return {
        "ready": ready,
        "summary": summary,
        "errors": errors,
        "warnings": warns,
        "checks": checks,
    }


def format_report(result: Dict[str, Any]) -> str:
    """把体检结果转成可复制/可保存的纯文本报告，便于用户发给别人排查"""
    lines = [
        "柚绘环境体检报告",
        f"生成时间：{time.strftime('%Y-%m-%d %H:%M:%S')}",
        f"结论：{result.get('summary') or ''}",
        "",
    ]
    labels = {
        "comfyui": "ComfyUI 服务",
        "ffmpeg": "FFmpeg",
        "system": "系统资源",
        "models": "模型盘点",
        "directories": "数据目录",
        "disk": "磁盘空间",
        "dependencies": "Python 依赖",
        "api_keys": "云端密钥",
    }
    for key, item in (result.get("checks") or {}).items():
        status = {"ok": "正常", "warn": "注意", "error": "异常"}.get(item.get("status"), "未知")
        lines.append(f"[{status}] {labels.get(key, key)}：{item.get('message', '')}")
        hint = item.get("hint")
        if hint:
            lines.append(f"      提示：{hint}")
    return "\n".join(lines)
