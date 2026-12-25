# -*- coding: utf-8 -*-
"""
柚绘 - 安全模块
包含：来源策略（CORS/CSRF/WebSocket 共用）、API Key 验证、请求限流、安全响应头、路径与输入验证
"""

import hmac
import ipaddress
import os
import socket
import re
import time
from collections import defaultdict
from typing import Dict, Optional, List, Tuple
from urllib.parse import urlsplit

from fastapi import HTTPException, Header
from starlette.responses import JSONResponse

from utils.logger import get_logger
from .config import get_config

logger = get_logger("utils.security")


# CORS 白名单唯一来源（core.middleware 与 _cors_headers 都从这里取）
ALLOWED_ORIGINS = [
    "http://localhost:1420",
    "http://127.0.0.1:1420",
    "http://localhost:8000",
    "http://127.0.0.1:8000",
    "http://localhost:8001",
    "http://127.0.0.1:8001",
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "tauri://localhost",
    "http://tauri.localhost",
]

_ALLOWED_ORIGIN_SET = frozenset(ALLOWED_ORIGINS)
_ALLOWED_METHODS = "GET, POST, PUT, PATCH, DELETE, OPTIONS"
_ALLOWED_HEADERS = "Content-Type, Authorization, X-API-Key, X-Youhui-Token, X-Yuhui-Client, Accept"


def is_loopback_host(host: Optional[str]) -> bool:
    """本机回环地址判定（中间件 / auth 接口 / WebSocket 共用）"""
    h = (host or "").strip().lower()
    return h in ("127.0.0.1", "::1", "localhost", "testclient") or h.startswith("127.")


def _host_name_only(host_header: str) -> str:
    """从 Host 头取出主机名部分（去掉端口，兼容 [IPv6] 形式）"""
    raw = (host_header or "").strip().lower()
    if raw.startswith("["):
        end = raw.find("]")
        return raw[1:end] if end > 0 else raw
    if raw.count(":") == 1:
        return raw.split(":", 1)[0]
    return raw


def _machine_ip_literals() -> frozenset:
    """枚举本机网卡 IP 字面量（公网直连 IP 场景兜底；带 60s 缓存避免频繁系统调用）"""
    now = time.time()
    cached = getattr(_machine_ip_literals, "_cache", None)
    cached_at = getattr(_machine_ip_literals, "_cache_at", 0.0)
    if cached is not None and now - cached_at < 60:
        return cached
    ips = set()
    try:
        for item in socket.gethostbyname_ex(socket.gethostname())[2]:
            ipaddress.ip_address(item)
            ips.add(item)
    except Exception:
        pass
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.settimeout(0.5)
            s.connect(("192.0.2.1", 9))  # UDP connect 不发送数据，仅获取本机出口 IP
            ip = s.getsockname()[0]
            ipaddress.ip_address(ip)
            ips.add(ip)
    except Exception:
        pass
    out = frozenset(ips)
    _machine_ip_literals._cache = out  # type: ignore[attr-defined]
    _machine_ip_literals._cache_at = now  # type: ignore[attr-defined]
    return out


def is_allowed_host_header(host_header: Optional[str], client_host: str = "") -> bool:
    """防 DNS 重绑定：Host 头必须是 localhost 或本机/回环/私有 IP 字面量，拒绝陌生域名。

    攻击者无法让浏览器向攻击者控制的域名发出 IP 字面量的 Host 头，而浏览器禁止 JS 自定义 Host，
    因此 Host 校验配合 is_origin_allowed 的 IP 同源限制可彻底阻断 DNS 重绑定。
    """
    h = _host_name_only(host_header or "")
    if not h:
        return False
    if h in ("localhost", "0.0.0.0"):
        return True
    if h == "testserver":  # FastAPI/Starlette TestClient 的默认合成 Host（非真实浏览器 DNS 域名）
        return True
    try:
        ip = ipaddress.ip_address(h)
        return bool(ip.is_loopback or ip.is_private or ip.is_link_local or ip.is_unspecified)
    except ValueError:
        return h in _machine_ip_literals()


def is_origin_allowed(origin: Optional[str], host_header: str = "") -> bool:
    """校验浏览器 Origin 是否可信（HTTP 与 WebSocket 共用）。

    - 无 Origin（非浏览器客户端 / 普通用户导航）视为可信；跨站请求由 Sec-Fetch-Site 规则兜底
    - 内置白名单（Tauri 壳、本地开发端口）可信
    - 同源 Origin 仅允许 IP 字面量或 localhost 主机名且与请求 Host 完全一致，
      杜绝 evil.example Origin 配 Host: evil.example 的 DNS 重绑定绕过
    """
    if not origin:
        return True
    if origin in _ALLOWED_ORIGIN_SET:
        return True
    try:
        parsed = urlsplit(origin)
        if parsed.scheme.lower() not in ("http", "https") or not parsed.netloc:
            return False
        origin_host = (parsed.hostname or "").lower()
        if not origin_host:
            return False
        if origin_host != "localhost":
            ipaddress.ip_address(origin_host)  # 非 IP 字面量（陌生域名）一律不作为可信同源 Origin
        req_host = _host_name_only(host_header)
        if req_host != "localhost":
            ipaddress.ip_address(req_host)
        return bool(host_header) and parsed.netloc.lower() == host_header.strip().lower()
    except Exception:
        return False


def _cors_headers_for(origin: Optional[str]) -> Dict[str, str]:
    if origin and origin in _ALLOWED_ORIGIN_SET:
        return {
            "Access-Control-Allow-Origin": origin,
            "Access-Control-Allow-Credentials": "true",
            "Vary": "Origin",
            "Access-Control-Allow-Methods": _ALLOWED_METHODS,
            "Access-Control-Allow-Headers": _ALLOWED_HEADERS,
        }
    return {}


def _secrets_equal(a: str, b: str) -> bool:
    return hmac.compare_digest(str(a).encode("utf-8"), str(b).encode("utf-8"))


# ============================================================
# API Key 验证、请求限流、安全中间件（纯 ASGI）
# ============================================================

class RateLimiter:
    """滑动窗口限流器，并定期清理过期 IP 防止字典无限膨胀"""

    def __init__(self, max_requests: int = 600, window_seconds: int = 60):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self.requests: Dict[str, list] = defaultdict(list)
        self._last_prune = time.time()

    def _prune(self, now: float, window_start: float) -> None:
        if len(self.requests) > 512 or now - self._last_prune > self.window_seconds:
            stale = [
                key for key, times in self.requests.items()
                if not times or times[-1] <= window_start
            ]
            for key in stale:
                self.requests.pop(key, None)
            self._last_prune = now

    def is_allowed(self, client_id: str) -> bool:
        now = time.time()
        window_start = now - self.window_seconds
        self._prune(now, window_start)

        times = [t for t in self.requests.get(client_id, []) if t > window_start]
        if len(times) >= self.max_requests:
            self.requests[client_id] = times
            return False
        times.append(now)
        self.requests[client_id] = times
        return True

    def get_remaining(self, client_id: str) -> int:
        return max(0, self.max_requests - len(self.requests.get(client_id, [])))


_rate_limiter: Optional[RateLimiter] = None


def get_rate_limiter() -> RateLimiter:
    global _rate_limiter
    if _rate_limiter is None:
        config = get_config()
        _rate_limiter = RateLimiter(
            max_requests=config.rate_limit_per_minute,
            window_seconds=60,
        )
    return _rate_limiter


_SECURITY_HEADERS = (
    (b"x-content-type-options", b"nosniff"),
    (b"x-frame-options", b"DENY"),
    (b"referrer-policy", b"strict-origin-when-cross-origin"),
)


def _with_security_headers(message: dict) -> dict:
    headers = [
        (k, v) for k, v in message.get("headers", [])
        if k.lower() not in {h[0] for h in _SECURITY_HEADERS} and k.lower() != b"x-xss-protection"
    ]
    headers.extend(_SECURITY_HEADERS)
    out = dict(message)
    out["headers"] = headers
    return out


class SecurityMiddleware:
    """纯 ASGI 安全中间件：API Key 校验 + 非本机限流 + 安全响应头（不缓冲流式响应）"""

    _LOOPBACK = {"127.0.0.1", "::1", "localhost", "testclient"}

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return

        config = get_config()
        client = scope.get("client")
        client_ip = (client[0] if client else "") or "unknown"
        path = scope.get("path", "")
        method = scope.get("method", "GET").upper()

        headers = {}
        raw_headers = scope.get("headers") or []
        for k, v in raw_headers:
            headers[k.lower().decode("latin-1")] = v.decode("latin-1")
        origin = headers.get("origin")

        async def send_with_headers(message, rate_headers: dict | None = None):
            if message["type"] == "http.response.start":
                message = _with_security_headers(message)
                if rate_headers:
                    keys = set(rate_headers)
                    hdrs = [(k, v) for k, v in message.get("headers", []) if k.lower() not in keys]
                    hdrs.extend(rate_headers.items())
                    message = dict(message, headers=hdrs)
            await send(message)

        if path != "/health":
            if config.api_key:
                bearer = headers.get("authorization", "")
                api_key = headers.get("x-api-key") or (
                    bearer[7:] if bearer.startswith("Bearer ") else ""
                )
                if not api_key or not _secrets_equal(api_key, config.api_key):
                    response = JSONResponse(
                        status_code=401,
                        content={
                            "success": False,
                            "error": {
                                "code": "API_KEY_INVALID",
                                "message": "无效的API密钥",
                                "category": "non_retryable",
                                "details": {},
                            },
                        },
                        headers=_cors_headers_for(origin),
                    )
                    await response(scope, receive, send_with_headers)
                    return

            if client_ip not in self._LOOPBACK:
                limiter = get_rate_limiter()
                if not limiter.is_allowed(client_ip):
                    remaining = limiter.get_remaining(client_ip)
                    response = JSONResponse(
                        status_code=429,
                        content={
                            "success": False,
                            "error": {
                                "code": "RATE_LIMIT_EXCEEDED",
                                "message": "请求过于频繁，请稍后再试",
                                "category": "retryable",
                                "details": {
                                    "limit": config.rate_limit_per_minute,
                                    "remaining": remaining,
                                    "retry_after": 60,
                                },
                            },
                        },
                        headers={
                            "Retry-After": "60",
                            **_cors_headers_for(origin),
                        },
                    )
                    await response(scope, receive, send_with_headers)
                    return

                rate_headers = {
                    b"x-ratelimit-limit": str(config.rate_limit_per_minute).encode(),
                    b"x-ratelimit-remaining": str(limiter.get_remaining(client_ip)).encode(),
                }

                async def send_rl(message):
                    await send_with_headers(message, rate_headers)

                await self.app(scope, receive, send_rl)
                return

        await self.app(scope, receive, send_with_headers)


async def verify_api_key(
    x_api_key: Optional[str] = Header(None),
    authorization: Optional[str] = Header(None),
):
    """API Key 校验依赖（与中间件一致支持 X-API-Key 或 Bearer）"""
    config = get_config()
    if config.api_key:
        token = x_api_key or (
            authorization[7:] if authorization and authorization.startswith("Bearer ") else None
        )
        if not token or not _secrets_equal(token, config.api_key):
            raise HTTPException(status_code=401, detail="无效的API密钥")
    return x_api_key


# ============================================================
# 路径与输入验证（供 creative 视频剪辑等接口使用）
# ============================================================

ALLOWED_VIDEO_EXTENSIONS = {'.mp4', '.avi', '.mov', '.mkv', '.webm', '.flv'}
ALLOWED_BASE_DIRS: List[str] = []


def is_path_safe(path: str, allowed_extensions: Optional[set] = None) -> Tuple[bool, str]:
    """校验文件路径：拦截路径分隔级 '..'、NUL 与非法扩展名"""
    if not path or not isinstance(path, str):
        return False, "路径为空"

    parts = path.replace('\\', '/').split('/')
    if '..' in parts:
        return False, "路径包含非法目录段 '..'"

    if os.path.isabs(path) and ALLOWED_BASE_DIRS:
        norm_path = os.path.normcase(os.path.realpath(path))
        in_allowed = False
        for allowed_dir in ALLOWED_BASE_DIRS:
            base = os.path.normcase(os.path.realpath(allowed_dir))
            try:
                if os.path.commonpath([norm_path, base]) == base:
                    in_allowed = True
                    break
            except ValueError:
                continue
        if not in_allowed:
            return False, "路径不在允许的目录内"

    if allowed_extensions:
        ext = os.path.splitext(path)[1].lower()
        if ext not in allowed_extensions:
            return False, f"不允许的文件扩展名: {ext}"

    for char in ('<', '>', '"', '|', '?', '*', '\x00'):
        if char in path:
            return False, f"路径包含非法字符: {char}"

    return True, "安全"


def validate_video_path(path: str) -> Tuple[bool, str]:
    return is_path_safe(path, ALLOWED_VIDEO_EXTENSIONS)


def validate_output_path(path: str) -> Tuple[bool, str]:
    return is_path_safe(path, None)


def ensure_file_exists(path: str) -> Tuple[bool, str]:
    safe, msg = is_path_safe(path)
    if not safe:
        return False, msg
    if not os.path.exists(path):
        return False, f"文件不存在: {path}"
    if not os.path.isfile(path):
        return False, f"不是文件: {path}"
    return True, "文件存在"


def validate_text_input(text: str, max_length: int = 10000, min_length: int = 0) -> Tuple[bool, str]:
    if text is None:
        return False, "文本为空"
    if not isinstance(text, str):
        return False, "文本类型错误"
    if len(text) < min_length:
        return False, f"文本长度不足: {len(text)} < {min_length}"
    if len(text) > max_length:
        return False, f"文本长度超限: {len(text)} > {max_length}"
    if re.search(r'[\x00-\x08\x0b\x0c\x0e-\x1f]', text):
        return False, "文本包含非法控制字符"
    return True, "有效"
