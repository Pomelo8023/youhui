# -*- coding: utf-8 -*-
"""
柚绘 - WebSocket实时推送模块
提供任务进度、状态变化、系统消息的实时推送，替代轮询
"""

from utils.logger import get_logger
logger = get_logger("utils.websocket")


import asyncio
import json
from typing import Optional, Dict, Any, Set
from fastapi import WebSocket, WebSocketDisconnect
from datetime import datetime


class WSMessageType:
    """WebSocket消息类型"""
    TASK_PROGRESS = "task_progress"           # 任务进度更新
    TASK_STATUS_CHANGE = "task_status_change" # 任务状态变化
    TASK_COMPLETED = "task_completed"         # 任务完成
    TASK_FAILED = "task_failed"               # 任务失败
    MODEL_LOADED = "model_loaded"             # 模型加载完成
    GPU_STATUS = "gpu_status"                 # GPU状态更新
    SYSTEM_MESSAGE = "system_message"         # 系统消息
    HEARTBEAT = "heartbeat"                   # 心跳检测
    ERROR = "error"                           # 错误消息


class ConnectionManager:
    """WebSocket连接管理器"""
    
    def __init__(self):
        self.active_connections: Set[WebSocket] = set()
        self.connection_info: Dict[WebSocket, Dict[str, Any]] = {}
        self.total_connections: int = 0
        self._heartbeat_task: Optional[asyncio.Task] = None
    
    async def connect(self, websocket: WebSocket, client_id: str = "anonymous"):
        """客户端连接"""
        await websocket.accept()
        self.active_connections.add(websocket)
        self.total_connections += 1
        self.connection_info[websocket] = {
            "client_id": client_id,
            "connected_at": datetime.now().isoformat(),
            "last_heartbeat": datetime.now().isoformat()
        }
        
        # 发送连接成功消息
        await self.send_personal_message(
            websocket,
            WSMessageType.SYSTEM_MESSAGE,
            {
                "message": "连接成功",
                "client_id": client_id,
                "server_time": datetime.now().isoformat()
            }
        )
        
        # 启动心跳检测（如果还没启动）
        if self._heartbeat_task is None:
            self._heartbeat_task = asyncio.create_task(self._heartbeat_loop())
    
    async def disconnect(self, websocket: WebSocket):
        """客户端断开连接"""
        self.active_connections.discard(websocket)
        self.connection_info.pop(websocket, None)
        
        # 如果没有连接了，停止心跳
        if len(self.active_connections) == 0 and self._heartbeat_task:
            self._heartbeat_task.cancel()
            self._heartbeat_task = None
    
    async def send_personal_message(self, websocket: WebSocket, message_type: str, data: Dict[str, Any]):
        """发送个人消息"""
        if websocket in self.active_connections:
            try:
                message = {
                    "type": message_type,
                    "timestamp": datetime.now().isoformat(),
                    "data": data
                }
                await websocket.send_text(json.dumps(message, ensure_ascii=False))
            except Exception as e:
                logger.error(f"[WebSocket] 发送消息失败: {e}")
                await self.disconnect(websocket)
    
    async def broadcast(self, message_type: str, data: Dict[str, Any]):
        """广播消息给所有连接的客户端"""
        if not self.active_connections:
            return
        
        message = {
            "type": message_type,
            "timestamp": datetime.now().isoformat(),
            "data": data
        }
        message_text = json.dumps(message, ensure_ascii=False)
        
        disconnected = []
        for websocket in self.active_connections:
            try:
                await websocket.send_text(message_text)
            except Exception as e:
                logger.error(f"[WebSocket] 广播失败: {e}")
                disconnected.append(websocket)
        
        # 清理断开的连接
        for websocket in disconnected:
            await self.disconnect(websocket)
    
    async def _heartbeat_loop(self):
        """心跳检测循环"""
        while self.active_connections:
            try:
                await self.broadcast(WSMessageType.HEARTBEAT, {"status": "alive"})
                await asyncio.sleep(30)  # 每30秒发送一次心跳
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"[WebSocket] 心跳检测错误: {e}")
                await asyncio.sleep(5)
    
    def get_connection_count(self) -> int:
        """获取当前连接数"""
        return len(self.active_connections)
    
    def get_connection_info(self) -> list:
        """获取所有连接信息"""
        return list(self.connection_info.values())

    def get_stats(self) -> Dict[str, Any]:
        """获取连接统计（/ws/stats 接口使用）"""
        return {
            "active_connections": len(self.active_connections),
            "total_connections": self.total_connections,
            "connections": list(self.connection_info.values()),
        }


# 全局连接管理器实例
_manager: Optional[ConnectionManager] = None


def get_connection_manager() -> ConnectionManager:
    """获取全局连接管理器实例"""
    global _manager
    if _manager is None:
        _manager = ConnectionManager()
    return _manager


# 便捷函数
async def broadcast_task_progress(job_id: str, progress: int, message: str = ""):
    """广播任务进度更新"""
    await get_connection_manager().broadcast(
        WSMessageType.TASK_PROGRESS,
        {"job_id": job_id, "progress": progress, "message": message}
    )


async def broadcast_task_status_change(job_id: str, from_status: str, to_status: str, message: str = ""):
    """广播任务状态变化"""
    await get_connection_manager().broadcast(
        WSMessageType.TASK_STATUS_CHANGE,
        {"job_id": job_id, "from": from_status, "to": to_status, "message": message}
    )


async def broadcast_task_completed(job_id: str, result: Dict[str, Any]):
    """广播任务完成"""
    await get_connection_manager().broadcast(
        WSMessageType.TASK_COMPLETED,
        {"job_id": job_id, "result": result}
    )


async def broadcast_task_failed(job_id: str, error: str):
    """广播任务失败"""
    await get_connection_manager().broadcast(
        WSMessageType.TASK_FAILED,
        {"job_id": job_id, "error": error}
    )


async def broadcast_system_message(message: str, level: str = "info"):
    """广播系统消息"""
    await get_connection_manager().broadcast(
        WSMessageType.SYSTEM_MESSAGE,
        {"message": message, "level": level}
    )
