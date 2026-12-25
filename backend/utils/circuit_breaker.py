# -*- coding: utf-8 -*-
"""
柚绘 - 后端稳定性保障
熔断机制 + 限流降级 + 重试机制 + 优雅关闭
"""

import time
import threading
import functools
from typing import Callable, Any, Optional, Dict, List
from enum import Enum
from dataclasses import dataclass, field

import logging

log = logging.getLogger(__name__)


# ========== 熔断状态 ==========
class CircuitState(Enum):
    """熔断状态"""
    CLOSED = "closed"           # 关闭：正常调用
    OPEN = "open"               # 打开：拒绝调用
    HALF_OPEN = "half_open"     # 半开：尝试少量调用


@dataclass
class CircuitMetrics:
    """熔断指标"""
    success_count: int = 0
    failure_count: int = 0
    total_count: int = 0
    last_failure_time: float = 0.0
    last_success_time: float = 0.0
    consecutive_failures: int = 0


class CircuitBreaker:
    """熔断器"""
    
    def __init__(
        self,
        name: str = "default",
        failure_threshold: int = 5,
        recovery_timeout: float = 30.0,
        half_open_max_calls: int = 3,
        failure_rate_threshold: float = 0.5
    ):
        self.name = name
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self.half_open_max_calls = half_open_max_calls
        self.failure_rate_threshold = failure_rate_threshold
        
        self.state = CircuitState.CLOSED
        self.metrics = CircuitMetrics()
        self.half_open_calls = 0
        self._lock = threading.RLock()
    
    def call(self, func: Callable, *args, **kwargs) -> Any:
        """调用函数，带熔断保护"""
        with self._lock:
            # 检查状态
            if self.state == CircuitState.OPEN:
                # 检查是否可以进入半开状态
                if time.time() - self.metrics.last_failure_time > self.recovery_timeout:
                    self.state = CircuitState.HALF_OPEN
                    self.half_open_calls = 0
                    log.info(f"熔断器[{self.name}] 进入半开状态")
                else:
                    raise CircuitBreakerOpenError(f"熔断器[{self.name}] 已打开，拒绝调用")
            
            if self.state == CircuitState.HALF_OPEN:
                if self.half_open_calls >= self.half_open_max_calls:
                    raise CircuitBreakerOpenError(f"熔断器[{self.name}] 半开状态调用超限")
                self.half_open_calls += 1
        
        # 执行调用
        try:
            result = func(*args, **kwargs)
            self._on_success()
            return result
        except Exception as e:
            self._on_failure()
            raise
    
    def _on_success(self):
        """调用成功"""
        with self._lock:
            self.metrics.success_count += 1
            self.metrics.total_count += 1
            self.metrics.last_success_time = time.time()
            self.metrics.consecutive_failures = 0
            
            if self.state == CircuitState.HALF_OPEN:
                # 半开状态成功，关闭熔断器
                self.state = CircuitState.CLOSED
                self.half_open_calls = 0
                self.metrics.failure_count = 0
                log.info(f"熔断器[{self.name}] 恢复关闭状态")
    
    def _on_failure(self):
        """调用失败"""
        with self._lock:
            self.metrics.failure_count += 1
            self.metrics.total_count += 1
            self.metrics.last_failure_time = time.time()
            self.metrics.consecutive_failures += 1
            
            # 计算失败率
            failure_rate = (self.metrics.failure_count / self.metrics.total_count 
                          if self.metrics.total_count > 0 else 0)
            
            # 判断是否打开熔断器
            should_open = (
                self.metrics.consecutive_failures >= self.failure_threshold or
                (self.metrics.total_count >= 10 and failure_rate >= self.failure_rate_threshold)
            )
            
            if should_open and self.state != CircuitState.OPEN:
                self.state = CircuitState.OPEN
                log.warning(f"熔断器[{self.name}] 打开！连续失败{self.metrics.consecutive_failures}次，失败率{failure_rate:.1%}")
    
    def get_state(self) -> Dict[str, Any]:
        """获取熔断器状态"""
        with self._lock:
            return {
                "name": self.name,
                "state": self.state.value,
                "metrics": {
                    "success_count": self.metrics.success_count,
                    "failure_count": self.metrics.failure_count,
                    "total_count": self.metrics.total_count,
                    "consecutive_failures": self.metrics.consecutive_failures,
                    "last_failure_time": self.metrics.last_failure_time,
                    "last_success_time": self.metrics.last_success_time
                },
                "half_open_calls": self.half_open_calls
            }
    
    def reset(self):
        """重置熔断器"""
        with self._lock:
            self.state = CircuitState.CLOSED
            self.metrics = CircuitMetrics()
            self.half_open_calls = 0


class CircuitBreakerOpenError(Exception):
    """熔断器打开错误"""
    pass


# ========== 重试机制 ==========
def retry(
    max_attempts: int = 3,
    delay: float = 1.0,
    backoff: float = 2.0,
    max_delay: float = 30.0,
    retry_exceptions: tuple = (Exception,)
):
    """
    重试装饰器
    
    Args:
        max_attempts: 最大重试次数
        delay: 初始延迟（秒）
        backoff: 退避倍数
        max_delay: 最大延迟（秒）
        retry_exceptions: 需要重试的异常类型
    """
    def decorator(func):
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            current_delay = delay
            last_exception = None
            
            for attempt in range(1, max_attempts + 1):
                try:
                    return func(*args, **kwargs)
                except retry_exceptions as e:
                    last_exception = e
                    if attempt < max_attempts:
                        log.warning(f"重试 {func.__name__} 第{attempt}次失败: {e}，{current_delay:.1f}秒后重试")
                        time.sleep(current_delay)
                        current_delay = min(current_delay * backoff, max_delay)
                    else:
                        log.error(f"重试 {func.__name__} 达到最大次数{max_attempts}，最后错误: {e}")
            
            raise last_exception
        
        return wrapper
    return decorator


def async_retry(
    max_attempts: int = 3,
    delay: float = 1.0,
    backoff: float = 2.0,
    max_delay: float = 30.0,
    retry_exceptions: tuple = (Exception,)
):
    """异步重试装饰器"""
    import asyncio
    
    def decorator(func):
        @functools.wraps(func)
        async def wrapper(*args, **kwargs):
            current_delay = delay
            last_exception = None
            
            for attempt in range(1, max_attempts + 1):
                try:
                    return await func(*args, **kwargs)
                except retry_exceptions as e:
                    last_exception = e
                    if attempt < max_attempts:
                        log.warning(f"异步重试 {func.__name__} 第{attempt}次失败: {e}，{current_delay:.1f}秒后重试")
                        await asyncio.sleep(current_delay)
                        current_delay = min(current_delay * backoff, max_delay)
                    else:
                        log.error(f"异步重试 {func.__name__} 达到最大次数{max_attempts}，最后错误: {e}")
            
            raise last_exception
        
        return wrapper
    return decorator


# ========== 限流降级 ==========
class RateLimiter:
    """限流器（令牌桶算法）"""
    
    def __init__(self, rate: float = 10.0, capacity: int = 10):
        """
        Args:
            rate: 每秒生成令牌数
            capacity: 桶容量
        """
        self.rate = rate
        self.capacity = capacity
        self.tokens = float(capacity)
        self.last_refill_time = time.time()
        self._lock = threading.Lock()
    
    def acquire(self, tokens: int = 1, timeout: Optional[float] = None) -> bool:
        """
        获取令牌
        
        Args:
            tokens: 需要的令牌数
            timeout: 超时时间（秒），None表示不等待
            
        Returns:
            是否获取成功
        """
        start_time = time.time()
        
        while True:
            with self._lock:
                # 补充令牌
                now = time.time()
                elapsed = now - self.last_refill_time
                self.tokens = min(self.capacity, self.tokens + elapsed * self.rate)
                self.last_refill_time = now
                
                # 检查是否有足够令牌
                if self.tokens >= tokens:
                    self.tokens -= tokens
                    return True
                
                # 计算需要等待的时间
                needed = tokens - self.tokens
                wait_time = needed / self.rate
                
                if timeout is None or (time.time() - start_time + wait_time) > timeout:
                    return False
            
            # 等待后重试
            time.sleep(min(wait_time, 0.1))
    
    def try_acquire(self, tokens: int = 1) -> bool:
        """尝试获取令牌，不等待"""
        return self.acquire(tokens, timeout=0)
    
    def get_tokens(self) -> float:
        """获取当前令牌数"""
        with self._lock:
            now = time.time()
            elapsed = now - self.last_refill_time
            self.tokens = min(self.capacity, self.tokens + elapsed * self.rate)
            self.last_refill_time = now
            return self.tokens


# ========== 全局熔断器注册表 ==========
class CircuitBreakerRegistry:
    """熔断器注册表"""
    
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
        self.breakers: Dict[str, CircuitBreaker] = {}
        self._lock = threading.RLock()
    
    def get(self, name: str, **kwargs) -> CircuitBreaker:
        """获取或创建熔断器"""
        with self._lock:
            if name not in self.breakers:
                self.breakers[name] = CircuitBreaker(name=name, **kwargs)
            return self.breakers[name]
    
    def get_all_states(self) -> Dict[str, Any]:
        """获取所有熔断器状态"""
        with self._lock:
            return {name: breaker.get_state() for name, breaker in self.breakers.items()}
    
    def reset_all(self):
        """重置所有熔断器"""
        with self._lock:
            for breaker in self.breakers.values():
                breaker.reset()


# 全局单例
_circuit_registry = None


def get_circuit_registry() -> CircuitBreakerRegistry:
    """获取全局熔断器注册表"""
    global _circuit_registry
    if _circuit_registry is None:
        _circuit_registry = CircuitBreakerRegistry()
    return _circuit_registry
