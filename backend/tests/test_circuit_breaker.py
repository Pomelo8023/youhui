# -*- coding: utf-8 -*-
"""
柚绘 - 熔断机制单元测试
"""

import pytest
import time
import threading
from utils.circuit_breaker import (
    CircuitBreaker,
    CircuitState,
    CircuitBreakerOpenError,
    RateLimiter,
    retry,
    async_retry,
    get_circuit_registry
)


class TestCircuitBreaker:
    """熔断器测试"""
    
    def test_initial_state_is_closed(self):
        """测试初始状态为关闭"""
        cb = CircuitBreaker(name="test", failure_threshold=3)
        assert cb.state == CircuitState.CLOSED
    
    def test_successful_call(self):
        """测试成功调用"""
        cb = CircuitBreaker(name="test", failure_threshold=3)
        result = cb.call(lambda: 42)
        assert result == 42
        assert cb.metrics.success_count == 1
        assert cb.metrics.consecutive_failures == 0
    
    def test_failure_increments_count(self):
        """测试失败增加计数"""
        cb = CircuitBreaker(name="test", failure_threshold=3)
        
        def failing_func():
            raise ValueError("test error")
        
        with pytest.raises(ValueError):
            cb.call(failing_func)
        
        assert cb.metrics.failure_count == 1
        assert cb.metrics.consecutive_failures == 1
    
    def test_circuit_opens_after_threshold(self):
        """测试达到阈值后熔断器打开"""
        cb = CircuitBreaker(name="test", failure_threshold=3)
        
        def failing_func():
            raise ValueError("test error")
        
        # 失败3次
        for _ in range(3):
            with pytest.raises(ValueError):
                cb.call(failing_func)
        
        assert cb.state == CircuitState.OPEN
    
    def test_open_circuit_rejects_calls(self):
        """测试打开状态拒绝调用"""
        cb = CircuitBreaker(name="test", failure_threshold=2, recovery_timeout=10)
        
        def failing_func():
            raise ValueError("test error")
        
        # 失败2次，打开熔断器
        for _ in range(2):
            with pytest.raises(ValueError):
                cb.call(failing_func)
        
        # 再次调用应该被拒绝
        with pytest.raises(CircuitBreakerOpenError):
            cb.call(lambda: 42)
    
    def test_half_open_after_timeout(self):
        """测试超时后进入半开状态"""
        cb = CircuitBreaker(name="test", failure_threshold=2, recovery_timeout=0.1)
        
        def failing_func():
            raise ValueError("test error")
        
        # 失败2次，打开熔断器
        for _ in range(2):
            with pytest.raises(ValueError):
                cb.call(failing_func)
        
        assert cb.state == CircuitState.OPEN
        
        # 等待超时
        time.sleep(0.15)
        
        # 调用应该进入半开状态
        result = cb.call(lambda: 42)
        assert result == 42
        assert cb.state == CircuitState.CLOSED  # 半开成功后关闭
    
    def test_half_open_failure_reopens(self):
        """测试半开状态失败重新打开"""
        cb = CircuitBreaker(name="test", failure_threshold=2, recovery_timeout=0.1)
        
        def failing_func():
            raise ValueError("test error")
        
        # 失败2次，打开熔断器
        for _ in range(2):
            with pytest.raises(ValueError):
                cb.call(failing_func)
        
        # 等待超时
        time.sleep(0.15)
        
        # 半开状态再次失败
        with pytest.raises(ValueError):
            cb.call(failing_func)
        
        assert cb.state == CircuitState.OPEN
    
    def test_reset(self):
        """测试重置熔断器"""
        cb = CircuitBreaker(name="test", failure_threshold=2)
        
        def failing_func():
            raise ValueError("test error")
        
        for _ in range(2):
            with pytest.raises(ValueError):
                cb.call(failing_func)
        
        assert cb.state == CircuitState.OPEN
        
        cb.reset()
        assert cb.state == CircuitState.CLOSED
        assert cb.metrics.failure_count == 0
    
    def test_get_state(self):
        """测试获取状态信息"""
        cb = CircuitBreaker(name="test", failure_threshold=3)
        state = cb.get_state()
        
        assert state["name"] == "test"
        assert state["state"] == "closed"
        assert "metrics" in state


class TestRateLimiter:
    """限流器测试"""
    
    def test_initial_tokens(self):
        """测试初始令牌数"""
        limiter = RateLimiter(rate=10, capacity=10)
        assert limiter.get_tokens() == 10
    
    def test_acquire_reduces_tokens(self):
        """测试获取令牌减少令牌数"""
        limiter = RateLimiter(rate=0, capacity=10)  # rate=0，不补充
        assert limiter.try_acquire(5) is True
        assert limiter.get_tokens() == 5
    
    def test_acquire_insufficient_tokens(self):
        """测试令牌不足时获取失败"""
        limiter = RateLimiter(rate=1, capacity=5)
        assert limiter.try_acquire(10) is False
    
    def test_tokens_refill_over_time(self):
        """测试令牌随时间补充"""
        limiter = RateLimiter(rate=100, capacity=10)
        limiter.try_acquire(10)  # 消耗所有令牌
        assert limiter.get_tokens() < 1  # 应该接近0
        
        time.sleep(0.05)  # 等待50ms，应该补充约5个令牌
        
        tokens = limiter.get_tokens()
        assert tokens > 1  # 应该有补充


class TestRetryDecorator:
    """重试装饰器测试"""
    
    def test_successful_no_retry(self):
        """测试成功不重试"""
        call_count = 0
        
        @retry(max_attempts=3, delay=0.01)
        def func():
            nonlocal call_count
            call_count += 1
            return "success"
        
        result = func()
        assert result == "success"
        assert call_count == 1
    
    def test_retry_on_failure(self):
        """测试失败后重试"""
        call_count = 0
        
        @retry(max_attempts=3, delay=0.01)
        def func():
            nonlocal call_count
            call_count += 1
            if call_count < 3:
                raise ValueError("fail")
            return "success"
        
        result = func()
        assert result == "success"
        assert call_count == 3
    
    def test_max_attempts_exceeded(self):
        """测试超过最大重试次数"""
        call_count = 0
        
        @retry(max_attempts=2, delay=0.01)
        def func():
            nonlocal call_count
            call_count += 1
            raise ValueError("always fail")
        
        with pytest.raises(ValueError):
            func()
        
        assert call_count == 2
    
    def test_exponential_backoff(self):
        """测试指数退避"""
        timestamps = []
        
        @retry(max_attempts=3, delay=0.01, backoff=2.0)
        def func():
            timestamps.append(time.time())
            raise ValueError("fail")
        
        with pytest.raises(ValueError):
            func()
        
        # 检查退避时间递增
        assert len(timestamps) == 3
        delay1 = timestamps[1] - timestamps[0]
        delay2 = timestamps[2] - timestamps[1]
        assert delay2 > delay1


class TestCircuitBreakerRegistry:
    """熔断器注册表测试"""
    
    def test_get_or_create(self):
        """测试获取或创建熔断器"""
        registry = get_circuit_registry()
        cb = registry.get("test_registry", failure_threshold=5)
        assert cb.name == "test_registry"
        assert cb.failure_threshold == 5
    
    def test_same_instance(self):
        """测试同一名称返回同一实例"""
        registry = get_circuit_registry()
        cb1 = registry.get("same_test")
        cb2 = registry.get("same_test")
        assert cb1 is cb2
    
    def test_get_all_states(self):
        """测试获取所有熔断器状态"""
        registry = get_circuit_registry()
        registry.get("state_test_1")
        registry.get("state_test_2")
        
        states = registry.get_all_states()
        assert "state_test_1" in states
        assert "state_test_2" in states
