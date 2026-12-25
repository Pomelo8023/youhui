# -*- coding: utf-8 -*-
"""
柚绘 - 轻量本地 MCP 入口（/mcp）

定位：让 Claude Desktop / Cursor / 本机 Agent 通过 MCP 工具调用柚绘的
项目、分镜、生成任务和体检能力。只面向本机使用，安全策略：

- Host 白名单（127.0.0.1 / localhost / ::1）
- 不接收浏览器跨站请求（带 Origin 头直接拒绝）
- Authorization: Bearer <access_token>
- 请求体上限 1MB，单个 prompt 上限 8000 字
- 所有写操作都通过本机现有 API 执行，不额外开后门

只实现 MCP 基础方法：initialize / notifications/initialized / ping /
tools/list / tools/call，HTTP POST 返回 JSON（非 SSE）。
"""

from __future__ import annotations

import asyncio
import hmac
import json
import time
import urllib.error
import urllib.request
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, Response

from core.access_token import get_access_token
from core.config import get_config

router = APIRouter(tags=["MCP"])

SERVER_NAME = "youhui-workstation"
SERVER_VERSION = "1.0.0"
MAX_BODY_BYTES = 1024 * 1024
ALLOWED_HOSTS = {"127.0.0.1", "localhost", "::1", "testserver"}


class ToolError(Exception):
    """给 MCP 客户端看的工具执行错误（isError=true，而不是协议错误）"""


def _host_allowed(request: Request) -> bool:
    host = (request.headers.get("host") or "").strip().lower()
    if not host:
        return False
    if host.startswith("["):
        host = host[1:].split("]", 1)[0]
    else:
        host = host.split(":", 1)[0]
    return host in ALLOWED_HOSTS


def _authorized(request: Request) -> bool:
    auth = (request.headers.get("authorization") or "").strip()
    if not auth.lower().startswith("bearer "):
        return False
    token = auth[7:].strip()
    if not token:
        return False
    try:
        return hmac.compare_digest(token, get_access_token())
    except Exception:  # noqa: BLE001
        return False


def _local_http(method: str, path: str, payload: Optional[Dict[str, Any]] = None, timeout: float = 30.0) -> Any:
    """调用本机 8001 服务上的已有 API，保证所有校验/存储/队列逻辑只有一份"""
    cfg = get_config()
    url = f"http://127.0.0.1:{cfg.port}{path}"
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
    headers = {
        "Accept": "application/json",
        "x-youhui-token": get_access_token(),
    }
    if data is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, method=method.upper(), headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", "replace")
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", "replace")
        detail: Any = raw[:500]
        try:
            parsed = json.loads(raw)
            detail = parsed.get("detail") or parsed.get("message") or parsed
        except Exception:  # noqa: BLE001
            pass
        raise ToolError(f"接口 {method} {path} 失败（HTTP {e.code}）：{detail}") from e
    except urllib.error.URLError as e:
        raise ToolError(f"无法连接本机柚绘服务（{cfg.port}）：{e.reason}") from e


# ==================== 工具定义 ====================

TOOLS: List[Dict[str, Any]] = [
    {
        "name": "get_health",
        "description": "检查柚绘后端服务是否在线。",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "diagnose_environment",
        "description": "执行一次环境体检：ComfyUI、FFmpeg、系统资源、模型盘点、目录、磁盘、依赖、云端密钥。",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "list_projects",
        "description": "列出柚绘里保存的短剧/漫剧项目（按更新时间倒序）。",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "get_project",
        "description": "读取一个项目的完整信息，包括剧本和分镜。",
        "inputSchema": {
            "type": "object",
            "properties": {"project_id": {"type": "string", "description": "项目 ID"}},
            "required": ["project_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "create_project",
        "description": "创建一个新项目（可同时带剧本，之后可用 split_project 拆成分镜）。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "项目名称"},
                "script": {"type": "string", "description": "剧本或剧情描述，可留空"},
            },
            "required": ["name"],
            "additionalProperties": False,
        },
    },
    {
        "name": "split_project",
        "description": "把项目里的剧本拆成分镜（写入项目的 shots）。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_id": {"type": "string", "description": "项目 ID"},
                "max_shots": {"type": "integer", "minimum": 1, "maximum": 60, "description": "最多拆几个镜头，默认 12"},
            },
            "required": ["project_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "submit_generation",
        "description": "提交一次视频生成任务。返回 job_id，之后用 get_task 查询进度和结果。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "model_id": {"type": "string", "description": "模型 ID，如 minimax-h3-local / minimax-h3-cloud"},
                "prompt": {"type": "string", "description": "画面提示词"},
                "resolution": {"type": "string", "description": "分辨率，默认 768原生"},
                "duration": {"type": "integer", "minimum": 1, "maximum": 30, "description": "时长（秒），默认 5"},
                "steps": {"type": "integer", "minimum": 1, "maximum": 80, "description": "步数，默认 12"},
                "seed": {"type": "integer", "description": "随机种子，-1 表示自动"},
                "first_frame": {"type": "string", "description": "首帧图片路径/URL，可留空"},
                "last_frame": {"type": "string", "description": "尾帧图片路径/URL，可留空"},
                "ref_images": {"type": "array", "items": {"type": "string"}, "description": "参考图列表，可留空"},
            },
            "required": ["model_id", "prompt"],
            "additionalProperties": False,
        },
    },
    {
        "name": "list_tasks",
        "description": "列出最近的生成任务及其状态、结果地址。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "limit": {"type": "integer", "minimum": 1, "maximum": 100, "description": "最多返回多少条，默认 20"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "get_task",
        "description": "查询单个生成任务的最新状态、进度、错误和成片地址。",
        "inputSchema": {
            "type": "object",
            "properties": {"job_id": {"type": "string", "description": "任务 job_id"}},
            "required": ["job_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "cancel_task",
        "description": "取消一个排队中或运行中的生成任务。",
        "inputSchema": {
            "type": "object",
            "properties": {"job_id": {"type": "string", "description": "任务 job_id"}},
            "required": ["job_id"],
            "additionalProperties": False,
        },
    },
]


# ==================== 工具实现 ====================

async def _call_tool(name: str, args: Dict[str, Any]) -> Any:
    if name == "get_health":
        return await asyncio.to_thread(_local_http, "GET", "/health", None, 5)

    if name == "diagnose_environment":
        from core.diagnostics import format_report, run_full_diagnostics

        cfg = get_config()
        result = await asyncio.to_thread(
            run_full_diagnostics,
            cfg.comfyui_url,
            getattr(cfg, "ffmpeg_path", "") or "ffmpeg",
            getattr(cfg, "comfyui_path", "") or "",
        )
        result["report"] = format_report(result)
        return result

    if name == "list_projects":
        return await asyncio.to_thread(_local_http, "GET", "/creative/projects", None, 10)

    if name == "get_project":
        pid = str(args.get("project_id") or "").strip()
        if not pid or "/" in pid or ".." in pid:
            raise ToolError("project_id 不合法")
        return await asyncio.to_thread(
            _local_http, "GET", f"/creative/projects/{pid}", None, 15
        )

    if name == "create_project":
        title = str(args.get("name") or "").strip()
        if not title:
            raise ToolError("name 不能为空")
        script = str(args.get("script") or "")[:50000]
        created = await asyncio.to_thread(
            _local_http,
            "POST",
            "/creative/projects/create",
            {"name": title[:120], "type": "drama", "description": ""},
            15,
        )
        data = created.get("data") if isinstance(created, dict) else None
        pid = str((data or {}).get("id") or "")
        if script and pid:
            now_ms = int(time.time() * 1000)
            settings = {
                "script": script,
                "__mobileState": {
                    "title": title[:120],
                    "description": "",
                    "script": script,
                    "shots": [],
                    "episodes": [{"index": 1, "title": "第 1 集", "summary": "", "updatedAt": now_ms}],
                    "currentEpisode": 1,
                    "status": "draft",
                    "createdAt": now_ms,
                },
            }
            await asyncio.to_thread(
                _local_http,
                "POST",
                "/creative/projects/save",
                {"id": pid, "settings": settings},
                15,
            )
        return {
            "success": True,
            "project": {
                "id": pid,
                "name": title[:120],
                "type": "drama",
                "has_script": bool(script),
            },
        }

    if name == "split_project":
        pid = str(args.get("project_id") or "").strip()
        if not pid or "/" in pid or ".." in pid:
            raise ToolError("project_id 不合法")
        try:
            max_shots = int(args.get("max_shots") or 12)
        except (TypeError, ValueError):
            max_shots = 12
        max_shots = min(60, max(1, max_shots))

        detail_resp = await asyncio.to_thread(
            _local_http, "GET", f"/creative/projects/{pid}", None, 15
        )
        detail = detail_resp.get("data") if isinstance(detail_resp, dict) else None
        if not isinstance(detail, dict):
            raise ToolError("项目不存在")
        settings = detail.get("settings") if isinstance(detail.get("settings"), dict) else {}
        mobile_state = (
            settings.get("__mobileState") if isinstance(settings.get("__mobileState"), dict) else {}
        )
        script = str(
            mobile_state.get("script") or settings.get("script") or detail.get("description") or ""
        ).strip()
        if not script:
            raise ToolError("项目里还没有剧本，先在创作页填写剧本")

        gen = await asyncio.to_thread(
            _local_http,
            "POST",
            "/creative/storyboard/generate",
            {
                "script": script,
                "style": "cinematic",
                "shot_count": max_shots,
                "duration_per_shot": 5.0,
                "use_llm": False,
            },
            60,
        )
        raw_shots = ((gen.get("data") or {}).get("shots") or []) if isinstance(gen, dict) else []
        now_ms = int(time.time() * 1000)
        shots: List[Dict[str, Any]] = []
        for idx, s in enumerate(raw_shots[:max_shots]):
            if not isinstance(s, dict):
                continue
            chars = s.get("characters")
            shots.append({
                "id": f"shot_{now_ms}_{idx}",
                "index": idx,
                "title": f"镜头 {idx + 1}",
                "type": "normal",
                "prompt": str(s.get("prompt") or ""),
                "negativePrompt": "",
                "resolution": "768原生",
                "duration": int(float(s.get("duration") or 5)),
                "steps": 12,
                "seed": -1,
                "mode": "T2VA",
                "shotSize": str(s.get("shot_type") or "未指定"),
                "cameraAngle": str(s.get("camera_angle") or "未指定"),
                "cameraMovement": str(s.get("camera_movement") or "无"),
                "dialogue": str(s.get("dialogue") or ""),
                "action": "",
                "scene": str(s.get("scene") or ""),
                "characterIds": [str(c) for c in chars] if isinstance(chars, list) else [],
                "status": "idle",
                "progress": 0,
                "episode": 1,
                "createdAt": now_ms,
                "updatedAt": now_ms,
            })
        if not shots:
            raise ToolError("没有拆出可用分镜，请检查剧本内容")

        next_state = dict(mobile_state)
        next_state.update({
            "title": detail.get("name") or next_state.get("title") or "",
            "description": detail.get("description") or next_state.get("description") or "",
            "script": script,
            "shots": shots,
            "episodes": next_state.get("episodes")
            or [{"index": 1, "title": "第 1 集", "summary": "", "updatedAt": now_ms}],
            "currentEpisode": int(next_state.get("currentEpisode") or 1),
        })
        next_settings = dict(settings)
        next_settings["script"] = script
        next_settings["__mobileState"] = next_state
        await asyncio.to_thread(
            _local_http,
            "POST",
            "/creative/projects/save",
            {"id": pid, "shots": shots, "settings": next_settings},
            30,
        )
        return {"success": True, "project_id": pid, "count": len(shots), "shots": shots}

    if name == "submit_generation":
        model_id = str(args.get("model_id") or "").strip()
        prompt = str(args.get("prompt") or "").strip()
        if not model_id:
            raise ToolError("model_id 不能为空")
        if not prompt:
            raise ToolError("prompt 不能为空")
        if len(prompt) > 8000:
            raise ToolError("prompt 太长（超过 8000 字）")
        body: Dict[str, Any] = {
            "model_id": model_id,
            "prompt": prompt,
            "resolution": str(args.get("resolution") or "768原生"),
            "duration": int(args.get("duration") or 5),
            "steps": int(args.get("steps") or 12),
            "seed": int(args.get("seed") if args.get("seed") is not None else -1),
        }
        if args.get("first_frame"):
            body["first_frame"] = str(args["first_frame"])
        if args.get("last_frame"):
            body["last_frame"] = str(args["last_frame"])
        refs = args.get("ref_images")
        if isinstance(refs, list):
            body["ref_images"] = [str(x) for x in refs[:9]]
        return await asyncio.to_thread(_local_http, "POST", "/generate", body, 60)

    if name == "list_tasks":
        try:
            limit = int(args.get("limit") or 20)
        except (TypeError, ValueError):
            limit = 20
        limit = min(100, max(1, limit))
        return await asyncio.to_thread(_local_http, "GET", f"/tasks/list?limit={limit}", None, 10)

    if name == "get_task":
        job_id = str(args.get("job_id") or "").strip()
        if not job_id or "/" in job_id or ".." in job_id:
            raise ToolError("job_id 不合法")
        return await asyncio.to_thread(_local_http, "GET", f"/tasks/{job_id}", None, 10)

    if name == "cancel_task":
        job_id = str(args.get("job_id") or "").strip()
        if not job_id or "/" in job_id or ".." in job_id:
            raise ToolError("job_id 不合法")
        return await asyncio.to_thread(_local_http, "POST", f"/queue/{job_id}/cancel", {}, 10)

    raise ToolError(f"未知工具：{name}")


async def _handle_rpc(message: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    if not isinstance(message, dict):
        return {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Invalid Request"}}
    msg_id = message.get("id")
    method = message.get("method")
    params = message.get("params") or {}

    # 通知不需要响应
    if msg_id is None:
        return None

    if method == "initialize":
        requested = params.get("protocolVersion") if isinstance(params, dict) else None
        return {
            "jsonrpc": "2.0",
            "id": msg_id,
            "result": {
                "protocolVersion": requested or "2025-03-26",
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
                "instructions": "柚绘工作台本地 MCP：可查询项目、拆镜、提交生成任务并查看成片结果。",
            },
        }

    if method == "ping":
        return {"jsonrpc": "2.0", "id": msg_id, "result": {}}

    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": msg_id, "result": {"tools": TOOLS}}

    if method == "tools/call":
        if not isinstance(params, dict):
            return {
                "jsonrpc": "2.0", "id": msg_id,
                "error": {"code": -32602, "message": "params 必须是对象"},
            }
        name = str(params.get("name") or "")
        args = params.get("arguments") or {}
        if not isinstance(args, dict):
            args = {}
        try:
            data = await _call_tool(name, args)
            text = json.dumps(data, ensure_ascii=False, indent=2)
            result: Dict[str, Any] = {
                "content": [{"type": "text", "text": text}],
                "isError": False,
            }
            if isinstance(data, dict):
                result["structuredContent"] = data
            return {"jsonrpc": "2.0", "id": msg_id, "result": result}
        except ToolError as e:
            return {
                "jsonrpc": "2.0", "id": msg_id,
                "result": {
                    "content": [{"type": "text", "text": str(e)}],
                    "isError": True,
                },
            }
        except Exception as e:  # noqa: BLE001
            return {
                "jsonrpc": "2.0", "id": msg_id,
                "result": {
                    "content": [{"type": "text", "text": f"工具执行异常：{e}"}],
                    "isError": True,
                },
            }

    return {
        "jsonrpc": "2.0",
        "id": msg_id,
        "error": {"code": -32601, "message": f"Method not found: {method}"},
    }


@router.post("/mcp")
async def mcp_endpoint(request: Request):
    if not _host_allowed(request):
        return JSONResponse(
            {"jsonrpc": "2.0", "id": None, "error": {"code": -32000, "message": "仅允许本机访问 MCP"}},
            status_code=403,
        )
    if request.headers.get("origin"):
        return JSONResponse(
            {"jsonrpc": "2.0", "id": None, "error": {"code": -32000, "message": "不接受浏览器跨站请求"}},
            status_code=403,
        )
    if not _authorized(request):
        return JSONResponse(
            {"jsonrpc": "2.0", "id": None, "error": {"code": -32001, "message": "Unauthorized"}},
            status_code=401,
        )
    try:
        length = int(request.headers.get("content-length") or 0)
    except ValueError:
        length = 0
    if length > MAX_BODY_BYTES:
        return JSONResponse(
            {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "请求体过大"}},
            status_code=413,
        )
    raw = await request.body()
    if len(raw) > MAX_BODY_BYTES:
        return JSONResponse(
            {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "请求体过大"}},
            status_code=413,
        )
    try:
        payload = json.loads(raw.decode("utf-8"))
    except Exception:
        return JSONResponse(
            {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}},
            status_code=400,
        )

    if isinstance(payload, list):
        responses = []
        for item in payload:
            resp = await _handle_rpc(item)
            if resp is not None:
                responses.append(resp)
        if not responses:
            return Response(status_code=202)
        return JSONResponse(responses)

    resp = await _handle_rpc(payload)
    if resp is None:
        return Response(status_code=202)
    return JSONResponse(resp)