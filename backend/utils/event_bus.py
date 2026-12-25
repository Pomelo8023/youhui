# -*- coding: utf-8 -*-
"""
柚绘 - 事件总线（Event Bus）
事件驱动架构核心，实现模块间解耦
- 支持同步/异步事件订阅
- 支持事件优先级
- 支持通配符订阅
- 线程安全
"""

import asyncio
import threading
import time
import logging
from typing import Callable, Dict, List, Any, Optional, Union
from collections import defaultdict

log = logging.getLogger(__name__)


# 事件类型常量
class EventTypes:
    """系统事件类型常量"""
    
    # 任务相关事件
    TASK_SUBMITTED = "task.submitted"
    TASK_STARTED = "task.started"
    TASK_PROGRESS = "task.progress"
    TASK_COMPLETED = "task.completed"
    TASK_FAILED = "task.failed"
    TASK_CANCELLED = "task.cancelled"
    TASK_QUEUED = "task.queued"
    
    # 模型相关事件
    MODEL_LOADED = "model.loaded"
    MODEL_UNLOADED = "model.unloaded"
    MODEL_LOAD_FAILED = "model.load_failed"
    
    # 工作流相关事件
    WORKFLOW_LOADED = "workflow.loaded"
    WORKFLOW_EXECUTED = "workflow.executed"
    WORKFLOW_FAILED = "workflow.failed"
    
    # 项目相关事件
    PROJECT_CREATED = "project.created"
    PROJECT_SAVED = "project.saved"
    PROJECT_LOADED = "project.loaded"
    PROJECT_EXPORTED = "project.exported"
    
    # 镜头相关事件
    SHOT_ADDED = "shot.added"
    SHOT_UPDATED = "shot.updated"
    SHOT_DELETED = "shot.deleted"
    SHOT_GENERATED = "shot.generated"
    
    # 系统相关事件
    SYSTEM_STARTUP = "system.startup"
    SYSTEM_SHUTDOWN = "system.shutdown"
    SYSTEM_ERROR = "system.error"
    CONFIG_CHANGED = "config.changed"
    
    # 通知相关事件
    NOTIFICATION_INFO = "notification.info"
    NOTIFICATION_WARNING = "notification.warning"
    NOTIFICATION_ERROR = "notification.error"
    NOTIFICATION_SUCCESS = "notification.success"


class Event:
    """事件对象"""
    
    def __init__(self, event_type: str, data: Optional[Dict[str, Any]] = None,
                 source: Optional[str] = None, priority: int = 0):
        """
        初始化事件
        
        Args:
            event_type: 事件类型
            data: 事件数据
            source: 事件来源
            priority: 优先级（数字越大越先处理，默认0）
        """
        self.event_type = event_type
        self.data = data or {}
        self.source = source
        self.priority = priority
        self.timestamp = time.time()
        self.event_id = f"evt_{int(self.timestamp * 1000)}_{id(self)}"
    
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            "event_id": self.event_id,
            "event_type": self.event_type,
            "data": self.data,
            "source": self.source,
            "priority": self.priority,
            "timestamp": self.timestamp
        }
    
    def __repr__(self) -> str:
        return f"Event(type={self.event_type}, source={self.source}, priority={self.priority})"


class EventSubscription:
    """事件订阅"""
    
    def __init__(self, event_type: str, handler: Callable, 
                 priority: int = 0, is_async: bool = False):
        """
        初始化订阅
        
        Args:
            event_type: 订阅的事件类型（支持通配符*）
            handler: 事件处理函数
            priority: 优先级（数字越大越先处理）
            is_async: 是否异步处理
        """
        self.event_type = event_type
        self.handler = handler
        self.priority = priority
        self.is_async = is_async
        self.subscription_id = f"sub_{id(self)}"
        self.active = True
    
    def matches(self, event_type: str) -> bool:
        """检查是否匹配事件类型（支持通配符）"""
        if self.event_type == "*":
            return True
        if "*" in self.event_type:
            # 简单通配符匹配，如 "task.*" 匹配 "task.submitted"
            pattern = self.event_type.replace(".", r"\.").replace("*", ".*")
            import re
            return bool(re.match(f"^{pattern}$", event_type))
        return self.event_type == event_type
    
    def unsubscribe(self):
        """取消订阅"""
        self.active = False


class EventBus:
    """事件总线（单例模式）"""
    
    _instance = None
    _lock = threading.Lock()
    
    def __new__(cls):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._initialized = False
        return cls._instance
    
    def __init__(self):
        if self._initialized:
            return
        self._initialized = True
        
        self._subscriptions: Dict[str, List[EventSubscription]] = defaultdict(list)
        self._lock = threading.RLock()
        self._event_history: List[Event] = []
        self._max_history = 1000
        self._stats = {
            "events_published": 0,
            "events_handled": 0,
            "subscriptions_created": 0,
            "handler_errors": 0
        }
        
        log.info("事件总线已初始化")
    
    def subscribe(self, event_type: str, handler: Callable, 
                  priority: int = 0, is_async: bool = False) -> EventSubscription:
        """
        订阅事件
        
        Args:
            event_type: 事件类型（支持通配符*，如 "task.*"）
            handler: 事件处理函数
            priority: 优先级（数字越大越先处理）
            is_async: 是否异步处理
            
        Returns:
            订阅对象，可用于取消订阅
        """
        subscription = EventSubscription(event_type, handler, priority, is_async)
        
        with self._lock:
            self._subscriptions[event_type].append(subscription)
            # 按优先级排序（降序）
            self._subscriptions[event_type].sort(key=lambda s: s.priority, reverse=True)
            self._stats["subscriptions_created"] += 1
        
        log.debug(f"已订阅事件: {event_type} (priority={priority}, async={is_async})")
        return subscription
    
    def unsubscribe(self, subscription: EventSubscription) -> bool:
        """
        取消订阅
        
        Args:
            subscription: 订阅对象
            
        Returns:
            是否成功取消
        """
        with self._lock:
            if subscription.event_type in self._subscriptions:
                try:
                    self._subscriptions[subscription.event_type].remove(subscription)
                    subscription.unsubscribe()
                    return True
                except ValueError:
                    pass
        return False
    
    def publish(self, event: Union[Event, str], data: Optional[Dict[str, Any]] = None,
                source: Optional[str] = None, priority: int = 0) -> Event:
        """
        发布事件（同步）
        
        Args:
            event: 事件对象或事件类型字符串
            data: 事件数据（当event是字符串时使用）
            source: 事件来源
            priority: 优先级
            
        Returns:
            发布的事件对象
        """
        if isinstance(event, str):
            event = Event(event, data, source, priority)
        
        # 记录事件历史
        with self._lock:
            self._event_history.append(event)
            if len(self._event_history) > self._max_history:
                self._event_history.pop(0)
            self._stats["events_published"] += 1
        
        # 查找匹配的订阅者
        matching_subscriptions = []
        with self._lock:
            for subscriptions in self._subscriptions.values():
                for sub in subscriptions:
                    if sub.active and sub.matches(event.event_type):
                        matching_subscriptions.append(sub)
        
        # 按优先级排序
        matching_subscriptions.sort(key=lambda s: s.priority, reverse=True)
        
        # 同步调用处理函数
        for sub in matching_subscriptions:
            if sub.is_async:
                # 异步处理（在新线程中执行）
                threading.Thread(target=self._call_handler, args=(sub, event), daemon=True).start()
            else:
                # 同步处理
                self._call_handler(sub, event)
        
        log.debug(f"事件已发布: {event.event_type} (匹配 {len(matching_subscriptions)} 个订阅者)")
        return event
    
    async def publish_async(self, event: Union[Event, str], 
                             data: Optional[Dict[str, Any]] = None,
                             source: Optional[str] = None, 
                             priority: int = 0) -> Event:
        """
        发布事件（异步）
        
        Args:
            event: 事件对象或事件类型字符串
            data: 事件数据
            source: 事件来源
            priority: 优先级
            
        Returns:
            发布的事件对象
        """
        if isinstance(event, str):
            event = Event(event, data, source, priority)
        
        # 记录事件历史
        with self._lock:
            self._event_history.append(event)
            if len(self._event_history) > self._max_history:
                self._event_history.pop(0)
            self._stats["events_published"] += 1
        
        # 查找匹配的订阅者
        matching_subscriptions = []
        with self._lock:
            for subscriptions in self._subscriptions.values():
                for sub in subscriptions:
                    if sub.active and sub.matches(event.event_type):
                        matching_subscriptions.append(sub)
        
        matching_subscriptions.sort(key=lambda s: s.priority, reverse=True)
        
        # 异步调用所有处理函数
        tasks = []
        for sub in matching_subscriptions:
            if asyncio.iscoroutinefunction(sub.handler):
                tasks.append(self._call_async_handler(sub, event))
            else:
                # 同步函数在线程池中执行
                loop = asyncio.get_event_loop()
                tasks.append(loop.run_in_executor(None, self._call_handler, sub, event))
        
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        
        return event
    
    def _call_handler(self, subscription: EventSubscription, event: Event):
        """调用事件处理函数（内部方法）"""
        try:
            result = subscription.handler(event)
            if asyncio.iscoroutine(result):
                # 如果是协程，在新线程中运行
                loop = asyncio.new_event_loop()
                try:
                    loop.run_until_complete(result)
                finally:
                    loop.close()
            self._stats["events_handled"] += 1
        except Exception as e:
            self._stats["handler_errors"] += 1
            log.error(f"事件处理函数执行失败: {subscription.event_type}, error: {e}", exc_info=True)
    
    async def _call_async_handler(self, subscription: EventSubscription, event: Event):
        """调用异步事件处理函数"""
        try:
            await subscription.handler(event)
            self._stats["events_handled"] += 1
        except Exception as e:
            self._stats["handler_errors"] += 1
            log.error(f"异步事件处理函数执行失败: {subscription.event_type}, error: {e}", exc_info=True)
    
    def get_event_history(self, event_type: Optional[str] = None, 
                          limit: int = 100) -> List[Event]:
        """
        获取事件历史
        
        Args:
            event_type: 事件类型过滤（None表示全部）
            limit: 返回数量限制
            
        Returns:
            事件列表
        """
        with self._lock:
            history = list(reversed(self._event_history))
            if event_type:
                history = [e for e in history if e.event_type == event_type]
            return history[:limit]
    
    def get_stats(self) -> Dict[str, Any]:
        """获取事件总线统计信息"""
        with self._lock:
            total_subscriptions = sum(len(subs) for subs in self._subscriptions.values())
            return {
                **self._stats,
                "active_subscriptions": total_subscriptions,
                "event_types": len(self._subscriptions),
                "history_size": len(self._event_history)
            }
    
    def clear_history(self):
        """清空事件历史"""
        with self._lock:
            self._event_history.clear()
    
    def reset(self):
        """重置事件总线（清空所有订阅和历史）"""
        with self._lock:
            self._subscriptions.clear()
            self._event_history.clear()
            self._stats = {
                "events_published": 0,
                "events_handled": 0,
                "subscriptions_created": 0,
                "handler_errors": 0
            }
        log.info("事件总线已重置")


# 全局事件总线实例
_event_bus: Optional[EventBus] = None


def get_event_bus() -> EventBus:
    """获取全局事件总线实例（单例）"""
    global _event_bus
    if _event_bus is None:
        _event_bus = EventBus()
    return _event_bus


# 便捷函数
def publish_event(event_type: str, data: Optional[Dict[str, Any]] = None, 
                  source: Optional[str] = None) -> Event:
    """发布事件（便捷函数）"""
    return get_event_bus().publish(event_type, data, source)


def subscribe_event(event_type: str, handler: Callable, 
                    priority: int = 0) -> EventSubscription:
    """订阅事件（便捷函数）"""
    return get_event_bus().subscribe(event_type, handler, priority)
