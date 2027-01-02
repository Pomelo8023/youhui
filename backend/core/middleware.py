# -*- coding: utf-8 -*-
"""
柚绘 - 中间件模块
纯 ASGI 管线：局域网配对闸门 + CSRF Origin 校验、CORS、Gzip、API Key/限流、指标与缓存头
（不再叠加多层 BaseHTTPMiddleware，避免流式/SSE 响应被额外缓冲与任务组开销拖慢）
"""

import os
import time
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from starlette.responses import JSONResponse

from utils import get_logger, SecurityMiddleware
from utils.security import (
    ALLOWED_ORIGINS,  # noqa: F401 - 保留从 core.middleware 导入 ALLOWED_ORIGINS 的兼容出口
    get_client_ip_from_headers,
    is_allowed_host_header,
    is_loopback_host,
    is_origin_allowed,
    resolve_request_client_ip,
)

logger = get_logger("middleware")

STATIC_EXTENSIONS = {
    '.js', '.css', '.svg', '.png', '.jpg', '.jpeg',
    '.gif', '.webp', '.ico', '.woff', '.woff2', '.ttf',
}

# 局域网未配对也可访问的开放路径（/auth/regenerate 仅本机可用，不再放进开放白名单）
OPEN_PATHS = {
    "/", "/index.html", "/favicon.ico", "/logo.svg", "/sw.js",
    "/health", "/connect-info", "/connect-qr",
    "/auth/session",
}
OPEN_PREFIXES = ("/assets/", "/static/")

_UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


def _client_is_local(request: Request) -> bool:
    return is_loopback_host(resolve_request_client_ip(request))


class AccessTokenGate:
    """HTTP 访问闸门：跨站写请求拦截 + 未配对局域网设备拦截"""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return

        request = Request(scope, receive)
        path = request.url.path
        method = request.method.upper()
        client_host = request.client.host if request.client else ""
        host_header = request.headers.get("host", "")
        origin = request.headers.get("origin")

        # 防 DNS 重绑定：Host 必须是本机/局域网 IP 或 localhost，拒绝陌生域名 Host
        if not is_allowed_host_header(host_header, client_host):
            response = JSONResponse(
                {"success": False, "detail": "非法的 Host 请求头"},
                status_code=403,
            )
            await response(scope, receive, send)
            return

        sec_fetch_site = (request.headers.get("sec-fetch-site") or "").lower()
        sec_fetch_dest = (request.headers.get("sec-fetch-dest") or "").lower()
        sec_fetch_mode = (request.headers.get("sec-fetch-mode") or "").lower()
        origin_trusted = (not origin) or is_origin_allowed(origin, host_header)

        # CSRF 防护：本机直通不豁免跨站写请求；Fetch Metadata 补齐无 Origin 的跨站请求
        if method in _UNSAFE_METHODS:
            if not origin_trusted or (not origin and sec_fetch_site == "cross-site"):
                response = JSONResponse(
                    {"success": False, "detail": "跨站写请求已被拦截"},
                    status_code=403,
                )
                await response(scope, receive, send)
                return
        elif method in ("GET", "HEAD"):
            # 拦截跨站 <img>/script/fetch 触发的副作用 GET，放行用户点击链接打开的 document 导航
            is_cross_site_subresource = (
                sec_fetch_site == "cross-site"
                and sec_fetch_dest != "document"
                and sec_fetch_mode != "navigate"
            )
            if is_cross_site_subresource or not origin_trusted:
                response = JSONResponse(
                    {"success": False, "detail": "跨站资源请求已被拦截"},
                    status_code=403,
                )
                await response(scope, receive, send)
                return

        if method == "OPTIONS" or _client_is_local(request):
            await self.app(scope, receive, send)
            return

        # 仅公开白名单与前端 /assets/ 资源免令牌；/data/ 等媒体数据一律走配对校验（浏览器自动带 cookie）
        if (
            path in OPEN_PATHS
            or any(path.startswith(p) for p in OPEN_PREFIXES)
        ):
            await self.app(scope, receive, send)
            return

        # 携带有效 API Key 的外部脚本/自动化客户端可通过（SecurityMiddleware 已校验）
        from utils.security import is_valid_api_key
        if is_valid_api_key(request.headers):
            await self.app(scope, receive, send)
            return

        from core.access_token import COOKIE_NAME, verify_access_token
        token = (
            request.query_params.get("t")
            or request.headers.get("x-youhui-token")
            or request.cookies.get(COOKIE_NAME)
        )
        if verify_access_token(token):
            await self.app(scope, receive, send)
            return

        response = JSONResponse(
            {
                "success": False,
                "detail": "这台设备还没有配对：请用电脑「设置 → 手机访问」里的二维码重新扫一次",
                "need_pair": True,
            },
            status_code=401,
        )
        await response(scope, receive, send)


def _cache_headers_for(path: str) -> list:
    ext = os.path.splitext(path)[1].lower()
    if path.startswith('/assets/') and ext in ('.js', '.css', '.woff2', '.woff'):
        return [(b'cache-control', b'public, max-age=31536000, immutable')]
    if path == '/sw.js' or path in ('/', '/index.html'):
        return [
            (b'cache-control', b'no-cache, no-store, must-revalidate'),
            (b'pragma', b'no-cache'),
            (b'expires', b'0'),
        ]
    if ext in STATIC_EXTENSIONS:
        return [(b'cache-control', b'public, max-age=3600')]
    return [
        (b'cache-control', b'no-cache, no-store, must-revalidate'),
        (b'pragma', b'no-cache'),
        (b'expires', b'0'),
    ]


class RequestMetricsMiddleware:
    """合并原请求日志 + 性能监控 + 缓存控制三个 HTTP 中间件为单个纯 ASGI 中间件。

    常规 200 轮询只写 debug 日志，慢请求（>1s）与 5xx 写 warning，避免高频轮询刷爆日志文件。
    """

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return

        start = time.perf_counter()
        method = scope.get("method", "GET")
        path = scope.get("path", "")
        cache_headers = _cache_headers_for(path)
        client = scope.get("client")
        client_ip = client[0] if client else "unknown"
        if scope.get("type") == "http":
            header_map = {
                k.lower().decode("latin-1"): v.decode("latin-1")
                for k, v in (scope.get("headers") or [])
            }
            client_ip = get_client_ip_from_headers(client_ip, header_map)
        status_holder = {"status": 0}

        async def wrapped_send(message):
            if message["type"] == "http.response.start":
                status_holder["status"] = message.get("status", 0)
                replace_keys = {
                    b"cache-control", b"pragma", b"expires",
                    b"x-process-time", b"x-cache-hit",
                }
                headers = [
                    (k, v) for k, v in message.get("headers", [])
                    if k.lower() not in replace_keys
                ]
                elapsed = time.perf_counter() - start
                headers.extend(cache_headers)
                headers.append((b"x-process-time", f"{elapsed:.4f}".encode()))
                message = dict(message, headers=headers)
            await send(message)

        try:
            await self.app(scope, receive, wrapped_send)
        except Exception as exc:
            elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
            logger.error(
                f"请求异常: {method} {path} ({elapsed_ms}ms) {exc}",
                exc_info=True,
            )
            raise

        elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
        status = status_holder["status"]
        if elapsed_ms > 1000 or status >= 500:
            logger.warning(f"慢请求或异常: {method} {path} status={status} duration={elapsed_ms}ms client={client_ip}")
        else:
            logger.debug(f"请求完成: {method} {path} status={status} duration={elapsed_ms}ms")


def setup_middleware(app: FastAPI) -> None:
    """统一注册中间件（Starlette 后注册的最外层先执行）"""
    app.add_middleware(AccessTokenGate)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=ALLOWED_ORIGINS,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=[
            "Content-Type", "Authorization", "X-API-Key",
            "X-Youhui-Token", "X-Yuhui-Client", "X-Youhui-Admin-Confirm", "Accept",
        ],
        expose_headers=["X-Process-Time", "Content-Disposition"],
    )
    app.add_middleware(GZipMiddleware, minimum_size=1024)
    app.add_middleware(SecurityMiddleware)
    app.add_middleware(RequestMetricsMiddleware)

    logger.info("中间件注册完成（纯 ASGI）: AccessGate/CSRF / CORS / Gzip / API Key / 限流 / 指标与缓存")
