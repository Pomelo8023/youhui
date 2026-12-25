# -*- coding: utf-8 -*-
"""
ComfyUI WebSocket管理器
实时监听ComfyUI的采样进度，提供真实进度数据
"""

import json
import threading
import time
import logging
from typing import Dict, Any, Optional, Callable

logger = logging.getLogger(__name__)

try:
    import websocket
    HAS_WEBSOCKET = True
except ImportError:
    HAS_WEBSOCKET = False
    logger.warning("websocket-client未安装，将使用轮询方式获取进度")


class ComfyUIWebSocketManager:
    """
    ComfyUI WebSocket管理器
    
    负责：
    1. 连接到ComfyUI的WebSocket接口
    2. 监听progress消息，获取真实采样进度
    3. 存储任务进度，供poll_status查询
    4. 自动重连机制
    """
    
    _instance = None
    _lock = threading.Lock()
    
    def __new__(cls, *args, **kwargs):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._initialized = False
        return cls._instance
    
    def __init__(self, comfyui_url: Optional[str] = None):
        if self._initialized:
            return
        self._initialized = True

        self.comfyui_url = comfyui_url or self._default_ws_url()
        self.ws = None
        self.connected = False
        self.reconnect_count = 0
        # 0 表示无限重连（ComfyUI 重启期间也要持续尝试恢复，否则之后所有任务都没有实时进度）
        self.max_reconnect = 0
        
        # 任务进度存储: {prompt_id: {"progress": 0-100, "value": int, "max": int, "node": str, "updated_at": float}}
        self.task_progress: Dict[str, Dict[str, Any]] = {}
        
        # 进度回调函数
        self.progress_callbacks: Dict[str, Callable[[str, float], None]] = {}
        
        # 运行状态
        self.running = False
        self.thread = None
        
        # 客户端ID
        self.client_id = f"pomelo_backend_{int(time.time())}"
        
        logger.info(f"ComfyUIWebSocketManager初始化完成，client_id={self.client_id}")
    
    @staticmethod
    def _default_ws_url() -> str:
        """按当前配置（自动发现后的地址）拼 ws，别写死 8188"""
        base = "http://127.0.0.1:8188"
        try:
            from utils import get_config

            configured = (getattr(get_config(), "comfyui_url", "") or "").strip()
            if configured:
                base = configured.rstrip("/")
        except Exception:  # noqa: BLE001
            pass
        if base.startswith("https://"):
            base = "wss://" + base[len("https://"):]
        elif base.startswith("http://"):
            base = "ws://" + base[len("http://"):]
        return f"{base}/ws"

    def start(self):
        """启动WebSocket连接"""
        if not HAS_WEBSOCKET:
            logger.warning("websocket-client未安装，无法启动WebSocket")
            return False
        
        if self.running:
            logger.info("WebSocket已在运行中")
            return True
        
        self.running = True
        self.thread = threading.Thread(target=self._connect_loop, daemon=True)
        self.thread.start()
        logger.info("WebSocket连接线程已启动")
        return True
    
    def stop(self):
        """停止WebSocket连接"""
        self.running = False
        if self.ws:
            try:
                self.ws.close()
            except Exception:
                pass
        logger.info("WebSocket已停止")
    
    def _connect_loop(self):
        """连接循环，自动重连"""
        while self.running:
            try:
                self._connect()
            except Exception as e:
                logger.error(f"WebSocket连接异常: {e}")
            
            if not self.running:
                break
            
            # 重连等待
            self.reconnect_count += 1
            if self.max_reconnect and self.reconnect_count > self.max_reconnect:
                logger.warning("超过最大重连次数，重置计数后继续重连")
                self.reconnect_count = 1

            wait_time = min(5 * self.reconnect_count, 30)
            logger.info(f"等待 {wait_time} 秒后重连...")
            time.sleep(wait_time)
    
    def _connect(self):
        """连接到ComfyUI WebSocket"""
        url = f"{self.comfyui_url}?clientId={self.client_id}"
        logger.info(f"正在连接到ComfyUI WebSocket: {url}")
        
        self.ws = websocket.WebSocketApp(
            url,
            on_open=self._on_open,
            on_message=self._on_message,
            on_error=self._on_error,
            on_close=self._on_close
        )
        
        self.ws.run_forever(ping_interval=30, ping_timeout=10)
    
    def _on_open(self, ws):
        """连接打开"""
        self.connected = True
        self.reconnect_count = 0
        logger.info("ComfyUI WebSocket连接成功")
    
    def _on_message(self, ws, message):
        """接收消息"""
        try:
            data = json.loads(message)
            msg_type = data.get("type", "")
            
            if msg_type == "progress":
                self._handle_progress(data)
            elif msg_type == "executing":
                self._handle_executing(data)
            elif msg_type == "executed":
                self._handle_executed(data)
            elif msg_type == "execution_start":
                self._handle_execution_start(data)
            elif msg_type == "execution_success":
                self._handle_execution_success(data)
            elif msg_type == "execution_error":
                self._handle_execution_error(data)
            elif msg_type == "status":
                pass  # 队列状态，暂时忽略
                
        except Exception as e:
            logger.error(f"处理WebSocket消息失败: {e}, message={message[:200]}")
    
    @staticmethod
    def _payload(data: Dict[str, Any]) -> Dict[str, Any]:
        """ComfyUI 新版 WS 消息把字段放在 data['data'] 里（如 {"type":"progress","data":{...}}），
        兼容已解包的旧格式和整条消息。"""
        if not isinstance(data, dict):
            return {}
        inner = data.get("data")
        if isinstance(inner, dict):
            return inner
        return data

    def _handle_progress(self, data):
        """处理进度消息"""
        payload = self._payload(data)
        value = payload.get("value", 0)
        max_val = payload.get("max", payload.get("max_steps", 1))
        prompt_id = payload.get("prompt_id", "")
        node = payload.get("node", "")

        if not prompt_id:
            return

        try:
            value_f = float(value)
            max_f = float(max_val)
        except (TypeError, ValueError):
            value_f, max_f = 0.0, 1.0
        progress = min(100, int(value_f / max_f * 100)) if max_f > 0 else 0

        # 更新任务进度（保留已有的 node/stage）
        entry = dict(self.task_progress.get(prompt_id) or {})
        entry.update({
            "progress": progress,
            "value": value,
            "max": max_val,
            "updated_at": time.time(),
        })
        if node:
            entry["node"] = node
        self.task_progress[prompt_id] = entry
        
        # 调用回调函数
        if prompt_id in self.progress_callbacks:
            try:
                self.progress_callbacks[prompt_id](prompt_id, progress)
            except Exception as e:
                logger.error(f"进度回调失败: {e}")
        
        logger.debug(f"任务 {prompt_id[:8]}... 进度: {value}/{max_val} = {progress}%")
    
    def _handle_executing(self, data):
        """处理节点执行消息"""
        payload = self._payload(data)
        node = payload.get("node", "")
        prompt_id = payload.get("prompt_id", "")
        
        if prompt_id and prompt_id in self.task_progress:
            self.task_progress[prompt_id]["node"] = node
            self.task_progress[prompt_id]["updated_at"] = time.time()
    
    def _handle_executed(self, data):
        """处理节点执行完成消息"""
        pass  # 节点执行完成，暂时忽略
    
    def _handle_execution_start(self, data):
        """处理执行开始消息"""
        prompt_id = self._payload(data).get("prompt_id", "")
        if prompt_id:
            self.task_progress[prompt_id] = {
                "progress": 0,
                "value": 0,
                "max": 1,
                "stage": "执行开始",
                "updated_at": time.time()
            }
            logger.info(f"任务 {prompt_id[:8]}... 开始执行")
    
    def _handle_execution_success(self, data):
        """处理执行成功消息"""
        prompt_id = self._payload(data).get("prompt_id", "")
        if prompt_id:
            self.task_progress[prompt_id] = {
                "progress": 100,
                "value": 1,
                "max": 1,
                "stage": "执行完成",
                "updated_at": time.time()
            }
            logger.info(f"任务 {prompt_id[:8]}... 执行成功")
    
    def _handle_execution_error(self, data):
        """处理执行错误消息"""
        prompt_id = self._payload(data).get("prompt_id", "")
        if prompt_id:
            self.task_progress[prompt_id] = {
                "progress": 0,
                "value": 0,
                "max": 1,
                "stage": "执行错误",
                "updated_at": time.time()
            }
            logger.error(f"任务 {prompt_id[:8]}... 执行错误")
    
    def _on_error(self, ws, error):
        """连接错误"""
        logger.error(f"WebSocket错误: {error}")
        self.connected = False
    
    def _on_close(self, ws, close_status_code, close_msg):
        """连接关闭"""
        self.connected = False
        logger.info(f"WebSocket连接关闭: {close_status_code} - {close_msg}")
    
    def get_progress(self, prompt_id: str) -> Optional[Dict[str, Any]]:
        """获取任务进度"""
        # 顺便清理：超过 1 小时没更新的进度条目，避免 dict 只进不出
        now = time.time()
        stale = [pid for pid, p in self.task_progress.items()
                 if now - p.get("updated_at", now) > 3600]
        for pid in stale:
            self.task_progress.pop(pid, None)
        return self.task_progress.get(prompt_id)
    
    def get_progress_percent(self, prompt_id: str) -> int:
        """获取任务进度百分比"""
        progress = self.task_progress.get(prompt_id)
        if progress:
            return progress.get("progress", 0)
        return 0
    
    def register_progress_callback(self, prompt_id: str, callback: Callable[[str, float], None]):
        """注册进度回调函数"""
        self.progress_callbacks[prompt_id] = callback
    
    def unregister_progress_callback(self, prompt_id: str):
        """注销进度回调函数"""
        if prompt_id in self.progress_callbacks:
            del self.progress_callbacks[prompt_id]
    
    def clear_task_progress(self, prompt_id: str):
        """清除任务进度"""
        if prompt_id in self.task_progress:
            del self.task_progress[prompt_id]


# 全局单例
_ws_manager = None
_ws_manager_lock = threading.Lock()

def get_websocket_manager(comfyui_url: str = "") -> ComfyUIWebSocketManager:
    """获取全局WebSocket管理器单例（默认读取当前配置的 ComfyUI 地址）"""
    global _ws_manager
    if _ws_manager is None:
        with _ws_manager_lock:
            if _ws_manager is None:
                _ws_manager = ComfyUIWebSocketManager(comfyui_url or None)
                _ws_manager.start()
    if _ws_manager and not _ws_manager.running:
        _ws_manager.running = True
        _ws_manager.thread = threading.Thread(target=_ws_manager._connect_loop, daemon=True)
        _ws_manager.thread.start()
    return _ws_manager
