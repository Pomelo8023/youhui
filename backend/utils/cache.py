# -*- coding: utf-8 -*-
"""
柚绘 - 缓存优化模块
提供模型加载缓存、中间结果缓存、LRU缓存策略
提升生成速度，减少重复计算
"""

from utils.logger import get_logger
logger = get_logger("utils.cache")


import time
import hashlib
import json
from typing import Optional, Dict, Any, Callable, Tuple
from collections import OrderedDict
from threading import Lock
import os


class LRUCache:
    """LRU缓存（最近最少使用）"""
    
    def __init__(self, max_size: int = 100, ttl: int = 3600):
        """
        初始化LRU缓存
        :param max_size: 最大缓存条目数
        :param ttl: 缓存存活时间（秒）
        """
        self.max_size = max_size
        self.ttl = ttl
        self._cache: OrderedDict[str, Tuple[Any, float]] = OrderedDict()
        self._lock = Lock()
        self._hits = 0
        self._misses = 0
    
    def get(self, key: str) -> Optional[Any]:
        """获取缓存"""
        with self._lock:
            if key not in self._cache:
                self._misses += 1
                return None
            
            value, timestamp = self._cache[key]
            
            # 检查是否过期
            if time.time() - timestamp > self.ttl:
                del self._cache[key]
                self._misses += 1
                return None
            
            # 移动到末尾（最近使用）
            self._cache.move_to_end(key)
            self._hits += 1
            return value
    
    def set(self, key: str, value: Any) -> None:
        """设置缓存"""
        with self._lock:
            # 如果已存在，更新并移动到末尾
            if key in self._cache:
                self._cache.move_to_end(key)
            
            self._cache[key] = (value, time.time())
            
            # 超过最大大小，删除最旧的
            while len(self._cache) > self.max_size:
                self._cache.popitem(last=False)
    
    def delete(self, key: str) -> bool:
        """删除缓存"""
        with self._lock:
            if key in self._cache:
                del self._cache[key]
                return True
            return False
    
    def clear(self) -> None:
        """清空缓存"""
        with self._lock:
            self._cache.clear()
            self._hits = 0
            self._misses = 0
    
    def stats(self) -> Dict[str, Any]:
        """获取缓存统计"""
        with self._lock:
            total = self._hits + self._misses
            hit_rate = (self._hits / total * 100) if total > 0 else 0
            return {
                'size': len(self._cache),
                'max_size': self.max_size,
                'hits': self._hits,
                'misses': self._misses,
                'hit_rate': round(hit_rate, 2),
            }
    
    def keys(self) -> list:
        """获取所有缓存键"""
        with self._lock:
            return list(self._cache.keys())


class ModelCache:
    """模型加载缓存"""
    
    def __init__(self, cache_dir: Optional[str] = None):
        if cache_dir is None:
            # 打包后 __file__ 在临时目录，模型缓存必须落 exe 同级
            from core.runtime_paths import writable_dir
            cache_dir = str(writable_dir("data/model_cache"))
        self.cache_dir = cache_dir
        os.makedirs(cache_dir, exist_ok=True)
        self._memory_cache: Dict[str, Any] = {}
        self._lock = Lock()
    
    def _get_cache_path(self, model_id: str) -> str:
        """获取模型缓存文件路径"""
        safe_name = hashlib.md5(model_id.encode()).hexdigest()
        return os.path.join(self.cache_dir, f'{safe_name}.json')
    
    def get(self, model_id: str) -> Optional[Dict[str, Any]]:
        """获取模型缓存"""
        # 先查内存
        with self._lock:
            if model_id in self._memory_cache:
                return self._memory_cache[model_id]
        
        # 再查磁盘
        cache_path = self._get_cache_path(model_id)
        if os.path.exists(cache_path):
            try:
                with open(cache_path, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    # 检查是否过期（7天）
                    if time.time() - data.get('cached_at', 0) < 7 * 24 * 3600:
                        with self._lock:
                            self._memory_cache[model_id] = data
                        return data
            except Exception:
                pass
        return None
    
    def set(self, model_id: str, model_info: Dict[str, Any]) -> None:
        """设置模型缓存"""
        model_info['cached_at'] = time.time()
        
        # 写入内存
        with self._lock:
            self._memory_cache[model_id] = model_info
        
        # 写入磁盘
        try:
            cache_path = self._get_cache_path(model_id)
            with open(cache_path, 'w', encoding='utf-8') as f:
                json.dump(model_info, f, ensure_ascii=False, indent=2)
        except Exception:
            pass
    
    def clear(self) -> None:
        """清空模型缓存"""
        with self._lock:
            self._memory_cache.clear()
        
        # 清空磁盘缓存
        try:
            for f in os.listdir(self.cache_dir):
                if f.endswith('.json'):
                    os.remove(os.path.join(self.cache_dir, f))
        except Exception:
            pass


class ResultCache:
    """生成结果缓存（相同参数直接返回结果）"""
    
    def __init__(self, max_size: int = 50, ttl: int = 86400):
        self.cache = LRUCache(max_size=max_size, ttl=ttl)
    
    def _make_key(self, model_id: str, params: Dict[str, Any]) -> str:
        """生成缓存键"""
        # 排除不影响结果的参数
        cache_params = {k: v for k, v in params.items() if k not in ['seed', 'callback_url']}
        key_str = f'{model_id}:{json.dumps(cache_params, sort_keys=True, ensure_ascii=False)}'
        return hashlib.md5(key_str.encode()).hexdigest()
    
    def get(self, model_id: str, params: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """获取缓存结果"""
        key = self._make_key(model_id, params)
        return self.cache.get(key)
    
    def set(self, model_id: str, params: Dict[str, Any], result: Dict[str, Any]) -> None:
        """设置缓存结果"""
        key = self._make_key(model_id, params)
        self.cache.set(key, result)
    
    def clear(self) -> None:
        """清空结果缓存"""
        self.cache.clear()
    
    def stats(self) -> Dict[str, Any]:
        """获取缓存统计"""
        return self.cache.stats()


class CacheManager:
    """缓存管理器（统一管理所有缓存）"""
    
    _instance = None
    _lock = Lock()
    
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
        
        # 初始化各类缓存
        self.model_cache = ModelCache()
        self.result_cache = ResultCache(max_size=50, ttl=86400)
        self.workflow_cache = LRUCache(max_size=20, ttl=3600)
        self.prompt_cache = LRUCache(max_size=100, ttl=1800)
        
        logger.info('[CacheManager] 缓存系统初始化完成')
    
    def get_stats(self) -> Dict[str, Any]:
        """获取所有缓存统计"""
        return {
            'model_cache': {
                'type': 'model',
                'description': '模型信息缓存',
            },
            'result_cache': self.result_cache.stats(),
            'workflow_cache': self.workflow_cache.stats(),
            'prompt_cache': self.prompt_cache.stats(),
            'total_cached': (
                len(self.model_cache._memory_cache) +
                self.result_cache.cache._cache.__len__() +
                self.workflow_cache._cache.__len__() +
                self.prompt_cache._cache.__len__()
            ),
        }
    
    def clear_all(self) -> None:
        """清空所有缓存"""
        self.model_cache.clear()
        self.result_cache.clear()
        self.workflow_cache.clear()
        self.prompt_cache.clear()
        logger.info('[CacheManager] 所有缓存已清空')


# 全局缓存管理器实例
def get_cache_manager() -> CacheManager:
    """获取全局缓存管理器"""
    return CacheManager()
