# -*- coding: utf-8 -*-
"""
柚绘 - SSE实时进度推送模块
支持：任务进度实时推送、状态变更通知、GPU状态监控
"""

import asyncio
import json
import time
import logging
from typing import Dict, Any, List, Optional, Set
from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse

logger = logging.getLogger(__name__)

router = APIRouter(tags=["SSE实时推送"])


class SSEManager:
    """SSE连接管理器"""

    def __init__(self):
        self.connections: Dict[str, asyncio.Queue] = {}
        self._task_progress: Dict[str, Dict[str, Any]] = {}

    async def connect(self, client_id: str) -> asyncio.Queue:
        """客户端连接"""
        queue: asyncio.Queue = asyncio.Queue()
        self.connections[client_id] = queue
        logger.info(f"SSE客户端连接: {client_id}，当前连接数: {len(self.connections)}")
        return queue

    def disconnect(self, client_id: str):
        """客户端断开"""
        if client_id in self.connections:
            del self.connections[client_id]
            logger.info(f"SSE客户端断开: {client_id}，当前连接数: {len(self.connections)}")

    async def send_to_client(self, client_id: str, event_type: str, data: Dict[str, Any]):
        """发送消息给指定客户端"""
        if client_id in self.connections:
            message = {
                "event": event_type,
                "data": data,
                "timestamp": time.time(),
            }
            await self.connections[client_id].put(message)

    async def broadcast(self, event_type: str, data: Dict[str, Any]):
        """广播消息给所有客户端"""
        message = {
            "event": event_type,
            "data": data,
            "timestamp": time.time(),
        }
        disconnected = []
        for client_id, queue in self.connections.items():
            try:
                await queue.put(message)
            except Exception as e:
                logger.error(f"发送消息给客户端{client_id}失败: {e}")
                disconnected.append(client_id)

        for client_id in disconnected:
            self.disconnect(client_id)

    def update_task_progress(self, task_id: str, progress: float, status: str, extra: Optional[Dict[str, Any]] = None):
        """更新任务进度"""
        self._task_progress[task_id] = {
            "task_id": task_id,
            "progress": progress,
            "status": status,
            "extra": extra or {},
            "updated_at": time.time(),
        }

    def get_task_progress(self, task_id: str) -> Optional[Dict[str, Any]]:
        """获取任务进度"""
        return self._task_progress.get(task_id)

    def get_all_progress(self) -> List[Dict[str, Any]]:
        """获取所有任务进度"""
        return list(self._task_progress.values())

    def clear_task_progress(self, task_id: str):
        """清除任务进度"""
        if task_id in self._task_progress:
            del self._task_progress[task_id]


# 全局SSE管理器
sse_manager = SSEManager()


@router.get("/sse/progress")
async def sse_progress(request: Request, client_id: str = "default"):
    """
    SSE实时进度推送接口

    事件类型:
    - task_progress: 任务进度更新
    - task_status_change: 任务状态变更
    - gpu_status: GPU状态更新
    - system_notification: 系统通知
    - heartbeat: 心跳
    """
    queue = await sse_manager.connect(client_id)

    async def event_generator():
        try:
            # 发送连接成功消息
            yield f"event: connected\ndata: {json.dumps({'client_id': client_id, 'message': '连接成功'})}\n\n"

            # 心跳任务
            async def heartbeat():
                while True:
                    await asyncio.sleep(30)
                    yield f"event: heartbeat\ndata: {json.dumps({'timestamp': time.time()})}\n\n"

            # 主循环
            while True:
                if await request.is_disconnected():
                    break

                try:
                    message = await asyncio.wait_for(queue.get(), timeout=1.0)
                    event_type = message.get("event", "message")
                    data = message.get("data", {})
                    yield f"event: {event_type}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"
                except asyncio.TimeoutError:
                    continue
                except Exception as e:
                    logger.error(f"SSE事件生成错误: {e}")
                    break

        finally:
            sse_manager.disconnect(client_id)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/sse/send")
async def sse_send(request: Request):
    """
    发送SSE消息（内部接口）

    请求体:
    {
        "client_id": "可选，指定客户端",
        "event": "事件类型",
        "data": {}
    }
    """
    try:
        body = await request.json()
    except Exception:
        body = {}
    if not isinstance(body, dict):
        body = {}
    client_id = body.get("client_id")
    event_type = body.get("event", "message")
    data = body.get("data", {})

    if client_id:
        await sse_manager.send_to_client(client_id, event_type, data)
    else:
        await sse_manager.broadcast(event_type, data)

    return {"success": True, "message": "消息已发送"}


@router.get("/sse/tasks/{task_id}/progress")
async def get_task_progress(task_id: str):
    """获取指定任务的进度"""
    progress = sse_manager.get_task_progress(task_id)
    if progress:
        return {"success": True, "progress": progress}
    return {"success": False, "message": "任务进度不存在"}


@router.get("/sse/tasks/progress")
async def get_all_task_progress():
    """获取所有任务的进度"""
    return {
        "success": True,
        "tasks": sse_manager.get_all_progress(),
        "total": len(sse_manager.get_all_progress()),
    }


# 便捷函数
async def notify_task_progress(task_id: str, progress: float, status: str, extra: Optional[Dict[str, Any]] = None):
    """通知任务进度更新"""
    sse_manager.update_task_progress(task_id, progress, status, extra)
    await sse_manager.broadcast("task_progress", {
        "task_id": task_id,
        "progress": progress,
        "status": status,
        "extra": extra or {},
    })


async def notify_task_status_change(task_id: str, old_status: str, new_status: str, extra: Optional[Dict[str, Any]] = None):
    """通知任务状态变更"""
    await sse_manager.broadcast("task_status_change", {
        "task_id": task_id,
        "old_status": old_status,
        "new_status": new_status,
        "extra": extra or {},
    })


async def notify_system_notification(title: str, message: str, level: str = "info", extra: Optional[Dict[str, Any]] = None):
    """通知系统消息"""
    await sse_manager.broadcast("system_notification", {
        "title": title,
        "message": message,
        "level": level,
        "extra": extra or {},
    })
