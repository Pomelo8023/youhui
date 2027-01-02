# -*- coding: utf-8 -*-
"""
柚绘 - 系统诊断与设置 API

/health 只回答"服务活着吗"，这里回答"能不能真的跑起来"：
- /system/diagnostics        一次性体检：ComfyUI、FFmpeg、目录、磁盘、依赖、密钥
- /system/comfyui/check      单独探测 ComfyUI
- /system/ffmpeg/check       单独探测 FFmpeg 编码器/滤镜
- /system/workflow/validate  校验一个工作流（结构 + 节点 + 模型）
- /system/workflows/validate-all  批量体检内置工作流
- /system/settings           读取/保存可视化设置（ComfyUI 地址、FFmpeg 路径、并发、超时…）
"""

import asyncio
import ipaddress
import json
import logging
import os
import re
import socket
from urllib.parse import urlsplit
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from core import diagnostics
from core.config import get_config, reload_config, save_config
from core.runtime_paths import config_path, workflow_templates_dir

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/system", tags=["系统诊断"])

BACKEND_DIR = Path(__file__).resolve().parent.parent
SETTINGS_PATH = config_path()

# 允许前端修改的配置项（白名单，避免任意写配置）
EDITABLE_FIELDS = {
    "comfyui_url": str,
    "comfyui_port": int,
    "comfyui_timeout": int,
    "max_concurrent_local": int,
    "max_concurrent_cloud": int,
    "max_concurrent_tasks": int,
    "max_queue_size": int,
    "task_timeout": int,
    "log_level": str,
    "output_dir": str,
    "temp_dir": str,
    "ffmpeg_path": str,
    "default_model": str,
}


def _settings_payload() -> Dict[str, Any]:
    cfg = get_config()
    data = {k: getattr(cfg, k, None) for k in EDITABLE_FIELDS}
    data.setdefault("ffmpeg_path", "ffmpeg")
    return data


class WorkflowValidateRequest(BaseModel):
    workflow: Optional[Dict[str, Any]] = Field(None, description="工作流 JSON 内容")
    path: Optional[str] = Field(None, description="工作流文件路径（项目内）")
    comfyui_url: Optional[str] = None
    comfyui_base_dir: Optional[str] = None


_FORBIDDEN_DIR_ENV = ("SystemRoot", "ProgramFiles", "ProgramFiles(x86)", "ProgramW6432")


def _allowed_comfyui_host(host: str, port) -> bool:
    """ComfyUI 只应部署在本机或局域网：拒绝公网域名/IP 与云元数据地址"""
    host = (host or "").strip().lower().strip("[]")
    if host == "localhost":
        return True
    try:
        ip = ipaddress.ip_address(host)
        return bool(
            (ip.is_loopback or ip.is_private)
            and not ip.is_link_local
            and not ip.is_unspecified
            and not ip.is_multicast
            and not ip.is_reserved
        )
    except ValueError:
        pass
    # 域名：解析出的所有地址都必须落在本机/私网，避免 DNS 指向内网元数据或公网
    try:
        infos = socket.getaddrinfo(host, port or 80, type=socket.SOCK_STREAM)
    except OSError:
        # 未运行的 Docker 服务名（如 comfyui）暂时无法解析：单标签内网主机名放行
        return bool(re.fullmatch(r"[a-z0-9-]+", host))
    addrs = {info[4][0] for info in infos if info and info[4]}
    if not addrs:
        return False
    for addr in addrs:
        try:
            ip = ipaddress.ip_address(addr)
        except ValueError:
            return False
        if not ((ip.is_loopback or ip.is_private) and not ip.is_link_local and not ip.is_unspecified):
            return False
    return True


def _validate_comfyui_url(value: str) -> str:
    raw = str(value or "").strip()
    parsed = urlsplit(raw)
    if parsed.scheme.lower() not in ("http", "https") or not parsed.hostname:
        raise HTTPException(status_code=400, detail="ComfyUI 地址必须是合法的 http/https 地址")
    if parsed.username or parsed.password:
        raise HTTPException(status_code=400, detail="ComfyUI 地址不能包含认证信息")
    try:
        port = parsed.port
    except ValueError:
        raise HTTPException(status_code=400, detail="ComfyUI 端口非法")
    if not _allowed_comfyui_host(parsed.hostname, port or (443 if parsed.scheme.lower() == "https" else 80)):
        raise HTTPException(status_code=400, detail="ComfyUI 地址只允许本机或局域网内网地址")
    return raw


def _validate_output_dir(value: str, field: str) -> None:
    """输出/临时目录校验：允许相对路径（历史默认值是 output/temp），
    但要挡住 .. 与系统目录，避免把产物写到 Windows/Program Files。
    """
    raw = str(value or "").strip()
    if not raw:
        raise HTTPException(status_code=400, detail=f"{field} 不能为空")
    p = Path(raw)
    if ".." in p.parts:
        raise HTTPException(status_code=400, detail=f"{field} 不能包含 ..")
    if not p.is_absolute():
        return
    resolved = p.resolve()
    if len(resolved.parts) <= 1:
        raise HTTPException(status_code=400, detail=f"{field} 不能直接指向磁盘根目录")
    lowered = str(resolved).lower()
    for env_name in _FORBIDDEN_DIR_ENV:
        base = os.environ.get(env_name)
        if base and (lowered == base.lower() or lowered.startswith(base.lower() + os.sep)):
            raise HTTPException(status_code=400, detail=f"{field} 不能指向系统目录")


class SettingsUpdateRequest(BaseModel):
    comfyui_url: Optional[str] = None
    comfyui_port: Optional[int] = None
    comfyui_timeout: Optional[int] = None
    max_concurrent_local: Optional[int] = None
    max_concurrent_cloud: Optional[int] = None
    max_concurrent_tasks: Optional[int] = None
    max_queue_size: Optional[int] = None
    task_timeout: Optional[int] = None
    log_level: Optional[str] = None
    output_dir: Optional[str] = None
    temp_dir: Optional[str] = None
    ffmpeg_path: Optional[str] = None
    default_model: Optional[str] = None


@router.get("/diagnostics")
async def get_diagnostics(comfyui_url: Optional[str] = None, ffmpeg_path: Optional[str] = None):
    """一键环境体检"""
    cfg = get_config()
    target_url = _validate_comfyui_url(comfyui_url or cfg.comfyui_url)
    result = await asyncio.to_thread(
        diagnostics.run_full_diagnostics,
        target_url,
        ffmpeg_path or getattr(cfg, "ffmpeg_path", "") or "ffmpeg",
        getattr(cfg, "comfyui_path", "") or "",
    )
    result["report"] = diagnostics.format_report(result)
    return {"success": True, "data": result}


@router.get("/mcp-info")
async def mcp_info():
    """本地 MCP 入口地址与客户端配置（仅本机/已配对设备可读）"""
    from core.access_token import get_access_token
    from api.mcp import TOOLS

    cfg = get_config()
    token = get_access_token()
    url = f"http://127.0.0.1:{cfg.port}/mcp"
    config = {
        "mcpServers": {
            "youhui": {
                "type": "http",
                "url": url,
                "headers": {"Authorization": f"Bearer {token}"},
            }
        }
    }
    return {
        "success": True,
        "data": {
            "url": url,
            "token": token,
            "tools": [t["name"] for t in TOOLS],
            "config": config,
        },
    }


@router.get("/preflight")
async def generation_preflight(
    resolution: str = "480p",
    duration: int = 5,
    model_id: str = "",
):
    """生成前预检：本地模型检查 ComfyUI 连通、队列、显存；云端直接通过"""
    from core.preflight import generation_preflight
    cfg = get_config()
    data = await asyncio.to_thread(
        generation_preflight, cfg.comfyui_url, resolution, duration, model_id
    )
    return {"success": True, "data": data}


@router.get("/comfyui/check")
async def check_comfyui(url: Optional[str] = None):
    cfg = get_config()
    target = _validate_comfyui_url(url or cfg.comfyui_url or "")
    return {"success": True, "data": await asyncio.to_thread(diagnostics.check_comfyui, target)}


@router.get("/ffmpeg/check")
async def check_ffmpeg(path: Optional[str] = None):
    cfg = get_config()
    target = (path or getattr(cfg, "ffmpeg_path", "") or "ffmpeg").strip()
    # 只允许 ffmpeg 可执行文件本身（防通过 ?path= 启动任意 exe），放线程池避免阻塞事件循环
    exe_name = target.replace("/", "\\").rsplit("\\", 1)[-1].lower()
    if "\x00" in target or exe_name not in ("ffmpeg", "ffmpeg.exe"):
        raise HTTPException(status_code=400, detail="只能检测 ffmpeg 可执行文件（文件名为 ffmpeg 或 ffmpeg.exe）")
    # 自定义绝对路径只允许使用设置里已配置的 ffmpeg_path，避免通过查询参数执行任意目录的同名程序
    configured = str(getattr(cfg, "ffmpeg_path", "") or "").strip()
    is_plain_name = target.strip().lower() in ("ffmpeg", "ffmpeg.exe")
    if not is_plain_name and (not configured or os.path.normcase(target.strip()) != os.path.normcase(configured)):
        raise HTTPException(status_code=400, detail="只能检测 PATH 中的 ffmpeg 或设置里已配置的 ffmpeg 路径")
    return {
        "success": True,
        "data": await asyncio.to_thread(diagnostics.check_ffmpeg, target),
    }


@router.get("/capacity")
async def capacity(resolution: str = "720p", duration: int = 5):
    """显存容量体检：给出档位建议，并判断某组参数跑不跑得动"""
    from core import preflight
    cfg = get_config()

    def _probe():
        return (
            preflight.comfyui_capacity(cfg.comfyui_url),
            preflight.check_vram_for_request(cfg.comfyui_url, resolution, duration),
        )

    cap, check = await asyncio.to_thread(_probe)
    return {"success": True, "data": {"capacity": cap, "check": check}}


@router.post("/workflow/validate")
async def validate_workflow(request: WorkflowValidateRequest):
    """校验工作流；传 workflow 内容或项目内路径二选一"""
    cfg = get_config()
    url = _validate_comfyui_url(request.comfyui_url or cfg.comfyui_url)
    if request.workflow is not None:
        data = await asyncio.to_thread(
            diagnostics.validate_workflow, request.workflow, url, request.comfyui_base_dir
        )
        return {"success": True, "data": data}
    if request.path:
        data = await asyncio.to_thread(
            diagnostics.validate_workflow_file, request.path, url, request.comfyui_base_dir
        )
        return {"success": True, "data": data}
    raise HTTPException(status_code=400, detail="需要提供 workflow 内容或 path")


@router.get("/workflows/validate-all")
async def validate_all_workflows(
    limit: int = 50,
    only_invalid: bool = True,
    comfyui_base_dir: Optional[str] = None,
):
    """批量体检内置工作流（默认只返回有问题的）"""
    cfg = get_config()
    url = cfg.comfyui_url
    templates_dir = workflow_templates_dir()
    if not templates_dir.is_dir():
        return {"success": True, "data": {"checked": 0, "invalid": 0, "items": []}}

    def _validate_batch():
        files = sorted(templates_dir.rglob("*.json"))[: max(1, min(limit, 200))]
        items: List[Dict[str, Any]] = []
        invalid = 0
        for file in files:
            try:
                workflow = json.loads(file.read_text(encoding="utf-8"))
            except Exception as e:  # noqa: BLE001
                invalid += 1
                items.append({
                    "file": str(file.relative_to(BACKEND_DIR)),
                    "ok": False,
                    "issues": [{"level": "error", "code": "invalid_json",
                                "message": f"JSON 解析失败：{e}", "hint": ""}],
                })
                continue
            result = diagnostics.validate_workflow(workflow, url, comfyui_base_dir)
            if not result["ok"]:
                invalid += 1
                if only_invalid:
                    items.append({
                        "file": str(file.relative_to(BACKEND_DIR)),
                        "ok": False,
                        "issues": result["issues"][:8],
                        "models": result["models"],
                    })
        return {"checked": len(files), "invalid": invalid, "items": items}

    data = await asyncio.to_thread(_validate_batch)
    return {"success": True, "data": data}


@router.get("/settings")
async def get_settings():
    return {"success": True, "data": _settings_payload()}


@router.put("/settings")
async def update_settings(request: SettingsUpdateRequest):
    """保存设置到 backend/config.json 并热更新内存配置"""
    updates = {k: v for k, v in request.model_dump(exclude_none=True).items()
               if k in EDITABLE_FIELDS}
    if not updates:
        raise HTTPException(status_code=400, detail="没有可更新的字段")

    # 校验取值
    if "comfyui_url" in updates:
        updates["comfyui_url"] = _validate_comfyui_url(updates["comfyui_url"])
    for key in ("max_concurrent_local", "max_concurrent_cloud", "max_concurrent_tasks",
                "max_queue_size", "task_timeout", "comfyui_port", "comfyui_timeout"):
        if key in updates and int(updates[key]) <= 0:
            raise HTTPException(status_code=400, detail=f"{key} 必须是正整数")
    for key in ("output_dir", "temp_dir"):
        if key in updates:
            _validate_output_dir(updates[key], key)

    try:
        existing: Dict[str, Any] = {}
        if SETTINGS_PATH.is_file():
            existing = json.loads(SETTINGS_PATH.read_text(encoding="utf-8") or "{}")
        existing.update(updates)

        cfg = get_config()
        merged = cfg.model_dump()
        merged.update(updates)
        new_cfg = type(cfg)(**merged)
        new_cfg.ensure_dirs()
        if not save_config(new_cfg, str(SETTINGS_PATH)):
            raise HTTPException(status_code=500, detail="写入配置文件失败")

        reload_config()
        # FFmpeg 路径可能变了，重置执行器单例
        try:
            from utils.ffmpeg_runner import reset_ffmpeg_runner
            reset_ffmpeg_runner()
        except Exception:  # noqa: BLE001
            pass
        logger.info(f"[settings] 已更新配置: {list(updates.keys())}")
        return {"success": True, "data": _settings_payload(), "message": "设置已保存并生效"}
    except HTTPException:
        raise
    except Exception as e:  # noqa: BLE001
        logger.error(f"[settings] 保存失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))
