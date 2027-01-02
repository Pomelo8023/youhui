# -*- coding: utf-8 -*-
"""
柚绘 - 本机高危操作门禁

插件安装、自定义适配器上传、模型写入等操作会修改本机 ComfyUI 运行环境，
不能仅凭局域网配对令牌放行。默认只允许本机请求，并额外要求
`X-Youhui-Admin-Confirm: 1`，用于防止浏览器跨站请求或误触。
"""

from fastapi import HTTPException, Request

from utils.security import is_loopback_host, resolve_request_client_ip

ADMIN_CONFIRM_HEADER = "X-Youhui-Admin-Confirm"
_CONFIRM_VALUES = {"1", "true", "yes", "confirm"}


def is_local_request(request: Request) -> bool:
    return is_loopback_host(resolve_request_client_ip(request))


def is_local_admin_request(request: Request) -> bool:
    if not is_local_request(request):
        return False
    confirm = (request.headers.get(ADMIN_CONFIRM_HEADER) or "").strip().lower()
    return confirm in _CONFIRM_VALUES


def require_local_admin(request: Request) -> None:
    """FastAPI 依赖：非本机或未显式确认的高危管理操作直接拒绝。"""
    if not is_local_admin_request(request):
        raise HTTPException(
            status_code=403,
            detail="该操作会修改本机插件/适配器/模型环境，仅允许在本机界面确认后执行",
        )