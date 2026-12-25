# -*- coding: utf-8 -*-
"""
把前端传来的素材（data URL / http 地址 / 本地路径）落到 ComfyUI 的 input 目录。

为什么必须有这一层：
- 本地工作流的 LoadImage / JZL 素材加载器只认 ComfyUI input 目录下的文件名；
- 前端角色参考图是 data URL，直接塞进工作流 ComfyUI 读不到；
- 每次生成都重新上传会撑爆磁盘，这里按内容哈希去重。
"""

from __future__ import annotations

import base64
import hashlib
import mimetypes
import os
import re
from pathlib import Path
from typing import Any, Dict, Iterable, List
from urllib.parse import unquote, urlparse

from core.runtime_paths import app_root, writable_dir

BACKEND_ROOT = Path(__file__).resolve().parents[1]
# 打包后静帧/上传图写在 exe 同级 data，这里必须跟着走，否则读 _internal 里永远找不到
DATA_DIR = app_root() / "data"
CACHE_DIR = writable_dir("data/comfy_input_cache")
SUBFOLDER = "youhui"

_DATA_URL_RE = re.compile(r"^data:(?P<mime>[^;]+);base64,(?P<data>.+)$", re.S)


class MediaError(RuntimeError):
    """素材读取/上传失败，消息直接给用户看"""


def _read_data_url(value: str) -> tuple[bytes, str]:
    match = _DATA_URL_RE.match(value)
    if not match:
        raise MediaError("data URL 解析失败")
    mime = match.group("mime") or "image/png"
    raw = match.group("data")
    try:
        return base64.b64decode(raw), mimetypes.guess_extension(mime) or ".png"
    except (ValueError, TypeError) as exc:
        raise MediaError(f"data URL 解码失败: {exc}") from exc


def _guess_ext(name: str, default: str = ".png") -> str:
    suffix = Path(unquote(urlparse(name).path)).suffix.lower()
    if suffix in {".png", ".jpg", ".jpeg", ".webp", ".bmp"}:
        return suffix
    return default


def _read_local(path: str) -> tuple[bytes, str]:
    candidates = [Path(path)]
    if path.startswith("/"):
        rel = path.lstrip("/").split("?", 1)[0]
        # exe 同级的可写目录在前，_internal 兜底（开发时两者是同一个）
        candidates.append(app_root() / rel)
        candidates.append(BACKEND_ROOT / rel)
    for candidate in candidates:
        if candidate.is_file():
            return candidate.read_bytes(), _guess_ext(candidate.name)
    raise MediaError(f"找不到素材文件: {path}")


def load_media_bytes(value: str) -> tuple[bytes, str]:
    """把各种形态的素材统一读成 (字节, 扩展名)"""
    if not isinstance(value, str) or not value.strip():
        raise MediaError("素材为空")
    value = value.strip()
    if value.startswith("data:"):
        return _read_data_url(value)
    if value.startswith(("http://", "https://")):
        import httpx

        try:
            with httpx.stream("GET", value, timeout=60, follow_redirects=True) as resp:
                resp.raise_for_status()
                data = b"".join(resp.iter_bytes(64 * 1024))
        except Exception as exc:  # noqa: BLE001
            raise MediaError(f"下载素材失败: {value}") from exc
        if not data:
            raise MediaError(f"素材内容为空: {value}")
        return data, _guess_ext(value)
    return _read_local(value)


def _cache_path(data: bytes, ext: str) -> Path:
    digest = hashlib.sha1(data).hexdigest()[:16]
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    return CACHE_DIR / f"{digest}{ext}"


def upload_image(comfyui_url: str, value: str, filename: str = "") -> str:
    """
    上传一张图到 ComfyUI 的 input/youhui 目录，返回工作流里可直接用的相对路径。
    同一个文件内容只上传一次（本地缓存 + ComfyUI 覆盖写）。
    """
    data, ext = load_media_bytes(value)
    if not data:
        raise MediaError("素材内容为空")

    cache = _cache_path(data, ext)
    if not cache.exists():
        cache.write_bytes(data)

    if not comfyui_url:
        raise MediaError("未配置 ComfyUI 地址，无法上传素材")

    import httpx

    name = f"{cache.stem}{ext}"
    mime = mimetypes.guess_type(name)[0] or "application/octet-stream"
    url = comfyui_url.rstrip("/") + "/upload/image"
    try:
        resp = httpx.post(
            url,
            files={"image": (name, data, mime)},
            data={"subfolder": SUBFOLDER, "type": "input", "overwrite": "true"},
            timeout=60,
        )
        resp.raise_for_status()
        payload = resp.json()
    except Exception as exc:  # noqa: BLE001
        raise MediaError(f"上传素材到 ComfyUI 失败: {exc}") from exc

    uploaded = payload.get("name") or name
    subfolder = payload.get("subfolder") or ""
    return f"{subfolder}/{uploaded}".lstrip("/") if subfolder else uploaded


def upload_images(comfyui_url: str, values: Iterable[Any], limit: int = 9) -> List[str]:
    names: List[str] = []
    for value in list(values)[:limit]:
        if not isinstance(value, str) or not value.strip():
            continue
        names.append(upload_image(comfyui_url, value))
    return names


def build_media_settings(
    image_paths: List[str],
    audio_paths: List[str] | None = None,
    video_paths: List[str] | None = None,
    images_slot: int = 9,
    audios_slot: int = 3,
    videos_slot: int = 3,
    audio_duration: float = 0.0,
) -> str:
    """拼 JZL_MiniMaxH3MediaLoader 认的素材总线 JSON"""
    import json

    images = [{"path": p, "enabled": bool(p)} for p in image_paths][:images_slot]
    images += [{"path": "", "enabled": False} for _ in range(images_slot - len(images))]

    audios = [
        {"path": p, "enabled": bool(p), "start": 0, "duration": audio_duration}
        for p in (audio_paths or [])
    ][:audios_slot]
    audios += [{"path": "", "enabled": False, "start": 0, "duration": 0} for _ in range(audios_slot - len(audios))]

    videos = [
        {"path": p, "enabled": bool(p), "force_rate": 16, "skip": 0, "width": 0, "height": 0, "cap": 16}
        for p in (video_paths or [])
    ][:videos_slot]
    videos += [
        {"path": "", "enabled": False, "force_rate": 16, "skip": 0, "width": 0, "height": 0, "cap": 16}
        for _ in range(videos_slot - len(videos))
    ]

    return json.dumps(
        {
            "version": 1,
            "auto_save": True,
            "align_mode": "text",
            "images": images,
            "audios": audios,
            "videos": videos,
        },
        ensure_ascii=False,
    )


_SIZE_TABLE = {
    "480": (544, 960),
    "540": (608, 1088),
    "720": (768, 1344),
    "768": (768, 1344),
    "1080": (1088, 1920),
}


def resolution_to_size(resolution: str | None, portrait: bool = True) -> tuple[int, int]:
    """把分辨率写法换算成宽/高（32 的倍数）。

    前端实际会送 "768原生" / "720P" / "1080P高质" / "1024x1024" / "9:16" 这些写法，
    以前只认精确的 "1080p"，选 1080P高质 会被静默降成 720p。
    这里统一：先认 WxH，再取开头的数字定档，认不出才回落到 720p。
    """
    text = str(resolution or "720p").strip().lower().replace("＊", "x")

    # 直接给了宽x高（图生图/文生图常用）
    match = re.match(r"^(\d{3,4})\s*[x×*]\s*(\d{3,4})$", text)
    if match:
        width, height = int(match.group(1)), int(match.group(2))
        return (_round32(width), _round32(height))

    head = re.match(r"^(\d{3,4})", text)
    if head:
        key = head.group(1)
        # 1440/2160 这类没登记的档，按最接近的 1080 处理
        short, long = _SIZE_TABLE.get(key) or (
            (1088, 1920) if int(key) >= 1080 else _SIZE_TABLE["720"])
    else:
        short, long = _SIZE_TABLE["720"]
    return (short, long) if portrait else (long, short)


def _round32(value: int) -> int:
    """ComfyUI 的 latent 尺寸要能被 32 整除"""
    return max(32, int(round(value / 32.0)) * 32)


def duration_to_frames(duration: Any, fps: int = 24) -> int:
    """秒 → 帧数，按 H3 习惯补 4 帧并取 4 的倍数"""
    try:
        seconds = float(duration)
    except (TypeError, ValueError):
        seconds = 5.0
    frames = int(round(seconds * fps)) + 4
    frames = max(32, frames)
    return frames - (frames % 4)


def normalize_media_settings(raw: str) -> Dict[str, Any]:
    """调试用：把素材总线 JSON 解析回字典"""
    import json

    try:
        return json.loads(raw)
    except (TypeError, ValueError) as exc:
        raise MediaError(f"素材配置不是合法 JSON: {exc}") from exc


__all__ = [
    "MediaError",
    "build_media_settings",
    "duration_to_frames",
    "load_media_bytes",
    "normalize_media_settings",
    "resolution_to_size",
    "upload_image",
    "upload_images",
]
