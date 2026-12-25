# -*- coding: utf-8 -*-
"""
柚绘 - 局域网访问令牌

设计目标：手机（非本机）必须"配对过"才能调接口，本机壳/本机浏览器不打扰。

- 令牌保存在 config.json 的 access_token 字段，首次启动自动生成，重启不丢
- 手机扫码 -> URL 带 ?t=<token> -> 前端调 /auth/session 换 cookie -> 之后所有请求自动带 cookie
- cookie 拿不到的场景（<video src>、图片、WebSocket）也都能用，因为 cookie 同源自动发送
"""
import hmac
import json
import secrets
from typing import Optional

from core.runtime_paths import config_path

COOKIE_NAME = "yh_token"
TOKEN_BYTES = 24


def _read_config() -> dict:
    path = config_path()
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


import os
import uuid

# 内存缓存：避免每个局域网请求都打开并解析 config.json
_cached_token: Optional[str] = None
_cached_mtime: Optional[float] = None


def _config_mtime() -> Optional[float]:
    try:
        return os.stat(config_path()).st_mtime_ns
    except OSError:
        return None


def _write_token(token: str) -> None:
    global _cached_token, _cached_mtime
    _cached_token = token  # 即便落盘失败，本次进程内新令牌也必须立即生效
    path = config_path()
    data = _read_config()
    data["access_token"] = token
    tmp = path.with_name(f"{path.name}.{uuid.uuid4().hex[:8]}.tmp")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(tmp, path)
        _cached_mtime = _config_mtime()
    except Exception:
        # 写不进配置也不要让服务起不来，内存里这份本次会话有效
        pass
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass


def get_access_token() -> str:
    """取令牌，没有就生成一个并落盘（带 mtime 缓存，避免每请求重复读盘解析 JSON）"""
    global _cached_token, _cached_mtime
    mtime = _config_mtime()
    if _cached_token and _cached_mtime is not None and mtime == _cached_mtime:
        return _cached_token
    token = str(_read_config().get("access_token") or "").strip()
    if token:
        _cached_token = token
        _cached_mtime = mtime
        return token
    token = secrets.token_urlsafe(TOKEN_BYTES)
    _write_token(token)
    return token


def regenerate_access_token() -> str:
    token = secrets.token_urlsafe(TOKEN_BYTES)
    _write_token(token)
    return token


def verify_access_token(token: Optional[str]) -> bool:
    if not token:
        return False
    try:
        return hmac.compare_digest(str(token), get_access_token())
    except Exception:
        return False
