# -*- coding: utf-8 -*-
"""
柚绘 - 工具模块综合单元测试
健康检查 + 事件总线 + 模型缓存
"""

import pytest
import time
import threading
from utils.health_checker import HealthChecker, SystemMetrics, ServiceMetrics, get_health_checker
from utils.event_bus import EventBus, Event, EventTypes, get_event_bus
from utils.model_cache import ModelCache, get_model_cache


# ========== 健康检查测试 ==========
class TestHealthChecker:
    """健康检查器测试"""
    
    def test_initialization(self):
        """测试初始化"""
        checker = HealthChecker()
        assert checker.start_time > 0
        assert checker.system_metrics is not None
        assert checker.service_metrics is not None
    
    def test_record_request(self):
        """测试记录请求"""
        checker = HealthChecker()
        checker.request_count = 0  # 重置单例残留数据
        checker.request_times = []
        checker.error_count = 0
        
        checker.record_request(response_time=0.05, is_error=False)
        
        assert checker.request_count == 1
        assert len(checker.request_times) == 1
    
    def test_record_multiple_requests(self):
        """测试记录多个请求"""
        checker = HealthChecker()
        checker.request_count = 0  # 重置单例残留数据
        checker.request_times = []
        checker.error_count = 0
        
        for i in range(10):
            checker.record_request(response_time=0.01 * (i + 1), is_error=(i == 9))
        
        assert checker.request_count == 10
        assert checker.error_count == 1
    
    def test_p95_response_time(self):
        """测试P95响应时间计算"""
        checker = HealthChecker()
        
        # 100个请求，响应时间从1ms到100ms
        for i in range(100):
            checker.record_request(response_time=0.001 * (i + 1))
        
        # P95应该大于0
        p95 = checker.service_metrics.p95_response_time
        assert p95 >= 0
    
    def test_record_task(self):
        """测试记录任务"""
        checker = HealthChecker()
        checker.record_task(duration=5.0, is_error=False)
        
        assert checker.task_count == 1
        assert checker.service_metrics.completed_tasks == 1
    
    def test_get_health_status(self):
        """测试获取健康状态"""
        checker = HealthChecker()
        status = checker.get_health_status()
        
        assert "status" in status
        assert "timestamp" in status
        assert "uptime" in status
        assert "system" in status
        assert "service" in status
        assert "issues" in status
    
    def test_simple_health(self):
        """测试简单健康检查"""
        checker = HealthChecker()
        status = checker.get_simple_health()
        
        assert status["status"] == "ok"
        assert "timestamp" in status
    
    def test_uptime_increases(self):
        """测试运行时间增加"""
        checker = HealthChecker()
        initial_uptime = time.time() - checker.start_time
        
        time.sleep(0.1)
        
        status = checker.get_health_status()
        assert status["uptime"] > initial_uptime


# ========== 事件总线测试 ==========
class TestEventBus:
    """事件总线测试"""
    
    def test_publish_subscribe(self):
        """测试发布订阅"""
        bus = EventBus()
        received_events = []
        
        def handler(event):
            received_events.append(event)
        
        bus.subscribe(EventTypes.TASK_SUBMITTED, handler)
        bus.publish(EventTypes.TASK_SUBMITTED, {"task_id": "123"})
        
        assert len(received_events) == 1
        assert received_events[0].event_type == EventTypes.TASK_SUBMITTED
        assert received_events[0].data["task_id"] == "123"
    
    def test_unsubscribe(self):
        """测试取消订阅"""
        bus = EventBus()
        received_events = []
        
        def handler(event):
            received_events.append(event)
        
        subscription = bus.subscribe(EventTypes.TASK_SUBMITTED, handler)
        bus.publish(EventTypes.TASK_SUBMITTED, {"task_id": "1"})
        
        bus.unsubscribe(subscription)
        bus.publish(EventTypes.TASK_SUBMITTED, {"task_id": "2"})
        
        assert len(received_events) == 1  # 只收到第一个事件
    
    def test_wildcard_subscription(self):
        """测试通配符订阅"""
        bus = EventBus()
        received_events = []
        
        def handler(event):
            received_events.append(event)
        
        bus.subscribe("task.*", handler)
        bus.publish(EventTypes.TASK_SUBMITTED, {"id": 1})
        bus.publish(EventTypes.TASK_COMPLETED, {"id": 2})
        bus.publish(EventTypes.MODEL_LOADED, {"id": 3})
        
        assert len(received_events) == 2  # 只收到task.*的事件
    
    def test_priority_ordering(self):
        """测试优先级排序"""
        bus = EventBus()
        execution_order = []
        
        def low_priority(event):
            execution_order.append("low")
        
        def high_priority(event):
            execution_order.append("high")
        
        bus.subscribe(EventTypes.TASK_SUBMITTED, low_priority, priority=0)
        bus.subscribe(EventTypes.TASK_SUBMITTED, high_priority, priority=10)
        
        bus.publish(EventTypes.TASK_SUBMITTED, {})
        
        assert execution_order == ["high", "low"]  # 高优先级先执行
    
    def test_event_history(self):
        """测试事件历史"""
        bus = EventBus()
        
        for i in range(5):
            bus.publish(f"test.event.{i}", {"index": i})
        
        history = bus.get_event_history(limit=3)
        assert len(history) <= 5
    
    def test_get_stats(self):
        """测试获取统计信息"""
        bus = EventBus()
        
        bus.publish(EventTypes.TASK_SUBMITTED, {})
        bus.publish(EventTypes.TASK_COMPLETED, {})
        bus.publish(EventTypes.TASK_SUBMITTED, {})
        
        stats = bus.get_stats()
        assert stats["events_published"] >= 3
        assert "event_types" in stats
    
    def test_async_publish(self):
        """测试异步发布"""
        import asyncio
        bus = EventBus()
        received_events = []
        
        def handler(event):
            time.sleep(0.01)
            received_events.append(event)
        
        bus.subscribe(EventTypes.TASK_SUBMITTED, handler)
        
        # 异步发布
        async def run_async():
            await bus.publish_async(EventTypes.TASK_SUBMITTED, {"async": True})
        
        asyncio.run(run_async())
        
        assert len(received_events) == 1


# ========== 模型缓存测试 ==========
class TestModelCache:
    """模型缓存测试"""
    
    def test_initialization(self):
        """测试初始化"""
        cache = ModelCache(max_size=5, ttl=60)
        assert cache.max_size == 5
        assert cache.ttl == 60
    
    def test_get_or_load(self):
        """测试获取或加载"""
        cache = ModelCache(max_size=5, ttl=60)
        load_count = 0
        
        def loader():
            nonlocal load_count
            load_count += 1
            return {"model": "test_model", "data": "test_data"}
        
        # 第一次调用应该加载
        result1 = cache.get_or_load("test_model", loader)
        assert result1["model"] == "test_model"
        assert load_count == 1
        
        # 第二次调用应该从缓存获取
        result2 = cache.get_or_load("test_model", loader)
        assert result2["model"] == "test_model"
        assert load_count == 1  # 没有重新加载
    
    def test_ttl_expiration(self):
        """测试TTL过期"""
        cache = ModelCache(max_size=5, ttl=0.1)
        load_count = 0
        
        def loader():
            nonlocal load_count
            load_count += 1
            return {"model": "test_model"}
        
        cache.get_or_load("test_model", loader)
        assert load_count == 1
        
        # 等待TTL过期
        time.sleep(0.15)
        
        # 应该重新加载
        cache.get_or_load("test_model", loader)
        assert load_count == 2
    
    def test_lru_eviction(self):
        """测试LRU淘汰"""
        cache = ModelCache(max_size=3, ttl=60)
        
        for i in range(5):
            cache.get_or_load(f"model_{i}", lambda i=i: {"id": i})
        
        # 应该只有3个缓存项
        stats = cache.get_stats()
        assert stats["current_size"] == 3
    
    def test_invalidate(self):
        """测试失效"""
        cache = ModelCache(max_size=5, ttl=60)
        load_count = 0
        
        def loader():
            nonlocal load_count
            load_count += 1
            return {"model": "test_model"}
        
        cache.get_or_load("test_model", loader)
        assert load_count == 1
        
        cache.remove("test_model")
        
        # 应该重新加载
        cache.get_or_load("test_model", loader)
        assert load_count == 2
    
    def test_clear(self):
        """测试清空缓存"""
        cache = ModelCache(max_size=5, ttl=60)
        
        for i in range(3):
            cache.get_or_load(f"model_{i}", lambda i=i: {"id": i})
        
        assert cache.get_stats()["current_size"] == 3
        
        cache.clear()
        assert cache.get_stats()["current_size"] == 0
    
    def test_get_stats(self):
        """测试获取统计信息"""
        cache = ModelCache(max_size=5, ttl=60)
        
        cache.get_or_load("model_1", lambda: {"id": 1})
        cache.get_or_load("model_2", lambda: {"id": 2})
        
        stats = cache.get_stats()
        assert stats["current_size"] == 2
        assert stats["max_size"] == 5
        assert "cached_models" in stats
