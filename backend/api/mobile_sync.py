# -*- coding: utf-8 -*-
"""
柚绘 - 手机端与多端同步支撑接口

提供：
- 手机/电脑共享的媒体上传与“下载到手机”附件响应
- 跨端同步事件（项目、素材、设置、会话上下文）
- 轻量 KV 存储（素材库/设置等原本只存在浏览器 localStorage 的共享数据）
"""
import json
import os
import re
import time
import uuid
from typing import Any, Dict, Optional

from fastapi import APIRouter, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse

from core.runtime_paths import writable_dir
from utils import get_logger, get_connection_manager

router = APIRouter(tags=["多端同步"])
logger = get_logger("api.mobile_sync")

DATA_DIR = str(writable_dir("data"))
UPLOAD_DIR = os.path.join(DATA_DIR, "uploads")
SYNC_DIR = os.path.join(DATA_DIR, "sync")
os.makedirs(UPLOAD_DIR, exist_ok=True)
os.makedirs(SYNC_DIR, exist_ok=True)

MAX_UPLOAD_BYTES = 200 * 1024 * 1024
ALLOWED_UPLOAD_EXT = {
    ".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".svg",
    ".mp4", ".mov", ".webm", ".mkv", ".mp3", ".wav", ".m4a", ".aac", ".ogg",
    ".json", ".txt",
}
_SAFE_KEY = re.compile(r"^[A-Za-z0-9_-]{1,64}$")

_state: Dict[str, Any] = {
    "revision": int(time.time()),
    "context": {},
    "clients": {},
}


def bump_revision() -> int:
    _state["revision"] += 1
    return _state["revision"]


def get_revision() -> int:
    return int(_state["revision"])


def get_context() -> Dict[str, Any]:
    return dict(_state["context"] or {})


def set_context(context: Dict[str, Any]) -> Dict[str, Any]:
    if not isinstance(context, dict):
        return get_context()
    merged = dict(_state.get("context") or {})
    merged.update(context)
    _state["context"] = merged
    return dict(merged)


async def broadcast_sync(kind: str, data: Optional[Dict[str, Any]] = None) -> None:
    """广播一个同步事件：{event:'sync', kind, data, revision, ts}"""
    payload = {
        "kind": kind,
        "revision": bump_revision(),
        "ts": time.time(),
        **(data or {}),
    }
    try:
        await get_connection_manager().broadcast("sync", payload)
    except Exception as e:  # 广播失败不能影响业务写接口
        logger.warning(f"广播同步事件失败: {e}")


def client_id_from_request(request) -> str:
    try:
        return str(request.headers.get("x-yuhui-client") or "")
    except Exception:
        return ""


async def broadcast_project_change(request, project_id: str, action: str) -> None:
    await broadcast_sync(
        "project_changed",
        {
            "action": action,
            "project_id": project_id,
            "origin": client_id_from_request(request),
        },
    )


# ============================================================
# 媒体上传 / 下载
# ============================================================

@router.post("/upload/media")
async def upload_media(file: UploadFile = File(...)):
    """手机/电脑上传图片、视频、音频到共享 data/uploads，返回 /data/uploads/... 地址"""
    filename = os.path.basename(file.filename or "upload.bin")
    ext = os.path.splitext(filename)[1].lower()
    if ext not in ALLOWED_UPLOAD_EXT:
        raise HTTPException(status_code=400, detail=f"不支持的文件类型: {ext or '未知'}")
    stored = f"{int(time.time())}_{uuid.uuid4().hex[:12]}{ext}"
    target = os.path.join(UPLOAD_DIR, stored)
    size = 0
    try:
        with open(target, "wb") as out:
            while True:
                chunk = await file.read(1024 * 1024)
                if not chunk:
                    break
                size += len(chunk)
                if size > MAX_UPLOAD_BYTES:
                    out.close()
                    try:
                        os.remove(target)
                    except OSError:
                        pass
                    raise HTTPException(status_code=413, detail="文件过大（上限 200MB）")
                out.write(chunk)
    finally:
        try:
            await file.close()
        except Exception:
            pass
    url = f"/data/uploads/{stored}"
    await broadcast_sync("media_uploaded", {"url": url, "name": filename, "size": size})
    return {"success": True, "url": url, "name": filename, "size": size}


def _attachment_disposition(filename: str) -> str:
    """RFC 5987 附件头：中文等非 Latin-1 文件名不会再触发 UnicodeEncodeError"""
    from urllib.parse import quote
    name = os.path.basename(filename) or "download.bin"
    ascii_fallback = re.sub(r"[^A-Za-z0-9._-]", "_", name) or "download.bin"
    return f"attachment; filename=\"{ascii_fallback}\"; filename*=UTF-8''{quote(name, safe='')}"


@router.get("/media/download")
async def download_media(path: str = Query(..., description="媒体地址或相对路径，例如 /data/a.mp4 或 /generate/file?filename=x.mp4")):
    """以附件形式返回媒体文件，让手机浏览器直接保存到本地/下载目录"""
    raw = (path or "").strip()
    if not raw:
        raise HTTPException(status_code=400, detail="缺少 path")

    # 生成结果走 /generate/file?filename=...&subfolder=...&type=output，手机下载成片也要支持
    if "/generate/file" in raw:
        from urllib.parse import urlparse, parse_qs
        from api.generation import serve_generated_file
        parsed = urlparse(raw)
        qs = parse_qs(parsed.query)
        filename = (qs.get("filename") or [""])[0]
        if not filename:
            raise HTTPException(status_code=400, detail="缺少 filename")
        resp = await serve_generated_file(
            filename=filename,
            subfolder=(qs.get("subfolder") or [""])[0],
            type=(qs.get("type") or ["output"])[0],
            base=(qs.get("base") or [None])[0],
        )
        resp.headers["Content-Disposition"] = _attachment_disposition(filename)
        return resp

    # 只允许下载 data 目录下的文件，避免任意路径读取
    rel = raw
    for prefix in ("/data/", "data/"):
        if rel.startswith(prefix):
            rel = rel[len(prefix):]
            break
    rel = rel.split("?", 1)[0].replace("\\", "/").lstrip("/")
    base = os.path.realpath(DATA_DIR)
    target = os.path.realpath(os.path.join(base, rel))
    try:
        inside = os.path.normcase(os.path.commonpath([target, base])) == os.path.normcase(base)
    except ValueError:
        inside = False
    if not inside or target == base:
        raise HTTPException(status_code=403, detail="非法文件路径")
    if not os.path.isfile(target):
        raise HTTPException(status_code=404, detail="文件不存在")
    filename = os.path.basename(target)
    return FileResponse(
        path=target,
        filename=filename,
        media_type="application/octet-stream",
        headers={"Content-Disposition": _attachment_disposition(filename)},
    )


# ============================================================
# 跨端同步状态 / 会话上下文
# ============================================================

@router.get("/sync/state")
async def sync_state():
    return {
        "success": True,
        "revision": get_revision(),
        "context": get_context(),
        "server_time": time.time(),
    }


@router.post("/sync/context")
async def sync_context(body: Dict[str, Any]):
    ctx = set_context(body or {})
    await broadcast_sync("context_changed", {"context": ctx, "origin": str((body or {}).get("client_id") or "")})
    return {"success": True, "context": ctx, "revision": get_revision()}


# ============================================================
# 轻量 KV 共享（素材库 / 设置 / 其他 JSON）
# ============================================================

def _kv_path(key: str) -> str:
    if not _SAFE_KEY.match(key or ""):
        raise HTTPException(status_code=400, detail="非法 key")
    return os.path.join(SYNC_DIR, f"{key}.json")


def _read_kv_file(path: str):
    """读取 KV 文件，兼容旧版直接存裸值的格式。返回 (value, updatedAt, origin)。"""
    with open(path, "r", encoding="utf-8") as f:
        raw = json.load(f)
    if isinstance(raw, dict) and "value" in raw and "updatedAt" in raw:
        try:
            updated_at = int(raw.get("updatedAt") or 0)
        except Exception:
            updated_at = 0
        return raw.get("value"), updated_at, str(raw.get("origin") or "")
    # 旧格式：没有信封，用文件修改时间作为版本时间
    try:
        updated_at = int(os.path.getmtime(path) * 1000)
    except Exception:
        updated_at = 0
    return raw, updated_at, ""


@router.get("/sync/kv/{key}")
async def get_kv(key: str):
    path = _kv_path(key)
    if not os.path.isfile(path):
        return {"success": True, "exists": False, "value": None, "updatedAt": 0}
    try:
        value, updated_at, origin = _read_kv_file(path)
        return {
            "success": True,
            "exists": True,
            "value": {"value": value, "updatedAt": updated_at, "origin": origin},
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"读取失败: {e}")


@router.put("/sync/kv/{key}")
async def put_kv(key: str, body: Dict[str, Any]):
    path = _kv_path(key)
    now_ms = int(time.time() * 1000)
    origin = str((body or {}).get("origin") or "") if isinstance(body, dict) else ""
    if isinstance(body, dict) and "value" in body:
        value = body.get("value")
        try:
            incoming_at = int(body.get("updatedAt") or now_ms)
        except Exception:
            incoming_at = now_ms
    else:
        # 兼容旧客户端：直接 PUT 裸值
        value = body
        incoming_at = now_ms
    # 时间戳比较：旧设备离线重连时不能用过期数据覆盖更新的版本
    if os.path.isfile(path):
        try:
            _, existing_at, _ = _read_kv_file(path)
            if existing_at > incoming_at:
                return {
                    "success": True,
                    "stale": True,
                    "key": key,
                    "updatedAt": existing_at,
                    "revision": get_revision(),
                }
        except Exception:
            pass
    payload = {"value": value, "updatedAt": incoming_at, "origin": origin}
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False)
    os.replace(tmp, path)
    await broadcast_sync("kv_changed", {"key": key, "origin": origin})
    return {"success": True, "key": key, "updatedAt": incoming_at, "revision": get_revision()}