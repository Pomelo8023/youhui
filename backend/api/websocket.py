# -*- coding: utf-8 -*-
"""
柚绘 - WebSocket实时推送API
"""

from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Query
from typing import Optional

from utils import (
    get_logger,
    get_config,
    get_connection_manager,
)

router = APIRouter(tags=["WebSocket"])

config = get_config()
logger = get_logger("api-websocket", config.log_level)


@router.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket, client_id: Optional[str] = Query(None), t: Optional[str] = Query(None)):
    """WebSocket连接端点（非本机必须带配对令牌）"""
    manager = get_connection_manager()

    # Origin 校验：防恶意网页跨站连接本机 WebSocket 劫持同步上下文
    try:
        from utils.security import (
            get_client_ip_from_headers,
            is_allowed_host_header,
            is_loopback_host,
            is_origin_allowed,
            is_valid_api_key,
        )
        host_hdr = websocket.headers.get("host", "")
        peer_host = websocket.client.host if websocket.client else ""
        client_ip = get_client_ip_from_headers(peer_host, websocket.headers)
        if not is_allowed_host_header(host_hdr, peer_host):
            await websocket.close(code=1008, reason="Host 不受信任")
            return
        origin = websocket.headers.get("origin")
        if origin and not is_origin_allowed(origin, host_hdr):
            await websocket.close(code=1008, reason="Origin 不受信任")
            return

        is_local = is_loopback_host(client_ip)
        if not is_local:
            # API Key 或配对令牌二选一，和 HTTP 接口的认证边界保持一致
            if is_valid_api_key(websocket.headers):
                pass
            else:
                from core.access_token import COOKIE_NAME, verify_access_token
                token = t or websocket.query_params.get("t") or websocket.cookies.get(COOKIE_NAME)
                if not verify_access_token(token):
                    await websocket.close(code=1008, reason="未配对")
                    return
    except Exception as e:
        logger.warning(f"WebSocket 配对校验异常，拒绝连接: {e}")
        await websocket.close(code=1008, reason="配对校验失败")
        return

    # 接受连接
    await manager.connect(websocket, client_id)
    logger.info(f"WebSocket连接建立: client_id={client_id}")

    try:
        # 发送连接成功消息 + 当前同步状态（便于手机/电脑断线重连后补齐上下文）
        await websocket.send_json({
            "type": "connected",
            "client_id": client_id,
            "message": "WebSocket连接成功"
        })
        try:
            from api.mobile_sync import get_revision, get_context
            await websocket.send_json({
                "type": "sync",
                "data": {
                    "kind": "snapshot",
                    "revision": get_revision(),
                    "context": get_context(),
                },
            })
        except Exception:
            pass

        # 监听消息
        while True:
            data = await websocket.receive_text()
            logger.debug(f"收到WebSocket消息: client_id={client_id}, data={data[:100]}")

            # 处理心跳（纯文本或 JSON 均可）
            if data == "ping":
                await websocket.send_text("pong")
                continue

            parsed = None
            try:
                import json as _json
                parsed = _json.loads(data)
            except Exception:
                parsed = None

            if isinstance(parsed, dict):
                mtype = parsed.get("type")
                payload = parsed.get("data") if isinstance(parsed.get("data"), dict) else {}
                if mtype == "ping":
                    await websocket.send_json({"type": "pong"})
                    continue
                if mtype == "sync_context":
                    from api.mobile_sync import set_context, broadcast_sync
                    ctx = set_context(payload)
                    await broadcast_sync("context_changed", {"context": ctx, "origin": str(payload.get("client_id") or client_id or "")})
                    continue
                if mtype == "sync_hello":
                    from api.mobile_sync import get_revision, get_context
                    await websocket.send_json({
                        "type": "sync",
                        "data": {"kind": "snapshot", "revision": get_revision(), "context": get_context()},
                    })
                    continue

            # 兼容旧客户端：未知消息回显
            await websocket.send_json({
                "type": "echo",
                "data": data
            })

    except WebSocketDisconnect:
        await manager.disconnect(websocket)
        logger.info(f"WebSocket连接断开: client_id={client_id}")
    except Exception as e:
        logger.error(f"WebSocket连接异常: client_id={client_id}, error={e}", exc_info=True)
        await manager.disconnect(websocket)


@router.get("/ws/stats")
async def get_websocket_stats():
    """获取WebSocket连接统计信息"""
    try:
        manager = get_connection_manager()
        stats = manager.get_stats()
        return {
            "success": True,
            "stats": stats
        }
    except Exception as e:
        logger.error(f"获取WebSocket统计失败: {e}", exc_info=True)
        return {
            "success": False,
            "error": str(e),
            "stats": {
                "active_connections": 0,
                "total_connections": 0
            }
        }
