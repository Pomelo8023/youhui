# -*- coding: utf-8 -*-
"""
柚绘 - API响应缓存模块
提供简单的LRU缓存和缓存装饰器，用于API响应缓存
"""

from utils.logger import get_logger
logger = get_logger("utils.api_cache")


import time
from functools import wraps
from typing import Dict, Any, Optional


class APICache:
    """API响应缓存（简单LRU实现）"""
    
    def __init__(self, max_size: int = 100, default_ttl: int = 60):
        self.cache: Dict[str, Dict[str, Any]] = {}
        self.max_size = max_size
        self.default_ttl = default_ttl
    
    def get(self, key: str) -> Optional[Any]:
        """获取缓存"""
        if key not in self.cache:
            return None
        
        entry = self.cache[key]
        # 检查是否过期
        if time.time() - entry["timestamp"] > entry["ttl"]:
            del self.cache[key]
            return None
        
        # 更新访问时间
        entry["last_access"] = time.time()
        return entry["value"]
    
    def set(self, key: str, value: Any, ttl: Optional[int] = None):
        """设置缓存"""
        # 如果缓存已满，删除最久未访问的
        if len(self.cache) >= self.max_size:
            oldest_key = min(self.cache.keys(), 
                           key=lambda k: self.cache[k].get("last_access", 0))
            del self.cache[oldest_key]
        
        self.cache[key] = {
            "value": value,
            "timestamp": time.time(),
            "ttl": ttl or self.default_ttl,
            "last_access": time.time()
        }
    
    def clear(self):
        """清空缓存"""
        self.cache.clear()
    
    def invalidate(self, key_prefix: str):
        """使指定前缀的缓存失效"""
        keys_to_delete = [k for k in self.cache.keys() if k.startswith(key_prefix)]
        for key in keys_to_delete:
            del self.cache[key]


# 全局缓存实例
api_cache = APICache(max_size=200, default_ttl=60)


def cache_response(ttl: int = 60, key_prefix: str = ""):
    """
    API响应缓存装饰器
    
    Args:
        ttl: 缓存时间（秒）
        key_prefix: 缓存键前缀
    """
    def decorator(func):
        @wraps(func)
        async def async_wrapper(*args, **kwargs):
            # 生成缓存键
            cache_key = f"{key_prefix}:{func.__name__}:{str(args)}:{str(sorted(kwargs.items()))}"
            
            # 尝试从缓存获取
            cached = api_cache.get(cache_key)
            if cached is not None:
                return cached
            
            # 执行函数
            result = await func(*args, **kwargs)
            
            # 存入缓存
            api_cache.set(cache_key, result, ttl)
            
            return result
        
        @wraps(func)
        def sync_wrapper(*args, **kwargs):
            cache_key = f"{key_prefix}:{func.__name__}:{str(args)}:{str(sorted(kwargs.items()))}"
            
            cached = api_cache.get(cache_key)
            if cached is not None:
                return cached
            
            result = func(*args, **kwargs)
            api_cache.set(cache_key, result, ttl)
            
            return result
        
        # 判断是异步还是同步函数
        import asyncio
        if asyncio.iscoroutinefunction(func):
            return async_wrapper
        else:
            return sync_wrapper
    
    return decorator
