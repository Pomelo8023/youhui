# -*- coding: utf-8 -*-
"""
柚绘 - 模型加载缓存管理器
使用LRU缓存策略，避免重复加载模型，提升生成速度
"""

import time
import threading
from typing import Optional, Dict, Any, Callable
from collections import OrderedDict
import logging

log = logging.getLogger(__name__)


class ModelCache:
    """
    模型LRU缓存
    - 最多缓存max_size个模型
    - 最近最少使用的模型会被自动卸载
    - 线程安全
    """
    
    def __init__(self, max_size: int = 3, ttl: int = 3600):
        """
        初始化模型缓存
        
        Args:
            max_size: 最大缓存模型数量（默认3个）
            ttl: 缓存过期时间（秒，默认3600秒=1小时）
        """
        self.max_size = max_size
        self.ttl = ttl
        self._cache: OrderedDict[str, Dict[str, Any]] = OrderedDict()
        self._lock = threading.Lock()
        self._load_callbacks: Dict[str, Callable] = {}
        self._unload_callbacks: Dict[str, Callable] = {}
    
    def get(self, model_id: str) -> Optional[Any]:
        """
        获取缓存的模型
        
        Args:
            model_id: 模型ID
            
        Returns:
            模型对象，如果未缓存或已过期返回None
        """
        with self._lock:
            if model_id not in self._cache:
                return None
            
            entry = self._cache[model_id]
            
            # 检查是否过期
            if time.time() - entry["loaded_at"] > self.ttl:
                log.info(f"模型 {model_id} 缓存已过期，将重新加载")
                self._remove(model_id)
                return None
            
            # 移动到末尾（最近使用）
            self._cache.move_to_end(model_id)
            entry["last_used_at"] = time.time()
            entry["use_count"] += 1
            
            log.debug(f"从缓存获取模型 {model_id}（第{entry['use_count']}次使用）")
            return entry["model"]
    
    def put(self, model_id: str, model: Any, metadata: Optional[Dict[str, Any]] = None) -> None:
        """
        将模型放入缓存
        
        Args:
            model_id: 模型ID
            model: 模型对象
            metadata: 额外元数据
        """
        with self._lock:
            # 如果已存在，先移除
            if model_id in self._cache:
                self._remove(model_id)
            
            # 如果缓存已满，移除最久未使用的
            while len(self._cache) >= self.max_size:
                oldest_model_id = next(iter(self._cache))
                log.info(f"缓存已满，自动卸载最久未使用的模型: {oldest_model_id}")
                self._remove(oldest_model_id)
            
            # 添加新模型
            self._cache[model_id] = {
                "model": model,
                "loaded_at": time.time(),
                "last_used_at": time.time(),
                "use_count": 1,
                "metadata": metadata or {}
            }
            
            log.info(f"模型 {model_id} 已加入缓存（当前缓存数: {len(self._cache)}/{self.max_size}）")
    
    def _remove(self, model_id: str) -> None:
        """
        移除模型（内部方法，调用时必须持有锁）
        
        Args:
            model_id: 模型ID
        """
        if model_id not in self._cache:
            return
        
        entry = self._cache.pop(model_id)
        
        # 调用卸载回调
        if model_id in self._unload_callbacks:
            try:
                self._unload_callbacks[model_id](entry["model"])
                log.info(f"模型 {model_id} 卸载回调已执行")
            except Exception as e:
                log.error(f"模型 {model_id} 卸载回调执行失败: {e}")
        
        log.info(f"模型 {model_id} 已从缓存移除（总使用次数: {entry['use_count']}）")
    
    def remove(self, model_id: str) -> bool:
        """
        主动移除模型
        
        Args:
            model_id: 模型ID
            
        Returns:
            是否成功移除
        """
        with self._lock:
            if model_id not in self._cache:
                return False
            self._remove(model_id)
            return True
    
    def clear(self) -> None:
        """清空所有缓存"""
        with self._lock:
            model_ids = list(self._cache.keys())
            for model_id in model_ids:
                self._remove(model_id)
            log.info("模型缓存已清空")
    
    def has(self, model_id: str) -> bool:
        """检查模型是否在缓存中（且未过期）"""
        return self.get(model_id) is not None
    
    def get_or_load(self, model_id: str, load_func: Callable[[], Any], 
                     metadata: Optional[Dict[str, Any]] = None) -> Any:
        """
        获取模型，如果未缓存则加载并缓存
        
        Args:
            model_id: 模型ID
            load_func: 加载模型的函数
            metadata: 额外元数据
            
        Returns:
            模型对象
        """
        # 先尝试从缓存获取
        cached = self.get(model_id)
        if cached is not None:
            return cached
        
        # 缓存未命中，加载模型
        log.info(f"模型 {model_id} 缓存未命中，开始加载...")
        start_time = time.time()
        
        model = load_func()
        
        load_time = time.time() - start_time
        log.info(f"模型 {model_id} 加载完成，耗时: {load_time:.2f}秒")
        
        # 放入缓存
        if metadata is None:
            metadata = {}
        metadata["load_time"] = load_time
        self.put(model_id, model, metadata)
        
        return model
    
    def register_callbacks(self, model_id: str, 
                           load_callback: Optional[Callable] = None,
                           unload_callback: Optional[Callable] = None) -> None:
        """
        注册模型加载/卸载回调
        
        Args:
            model_id: 模型ID
            load_callback: 加载回调（加载后调用）
            unload_callback: 卸载回调（卸载前调用）
        """
        if load_callback:
            self._load_callbacks[model_id] = load_callback
        if unload_callback:
            self._unload_callbacks[model_id] = unload_callback
    
    def get_stats(self) -> Dict[str, Any]:
        """
        获取缓存统计信息
        
        Returns:
            统计信息字典
        """
        with self._lock:
            cached_models = []
            for model_id, entry in self._cache.items():
                cached_models.append({
                    "model_id": model_id,
                    "loaded_at": time.strftime("%Y-%m-%d %H:%M:%S", 
                                               time.localtime(entry["loaded_at"])),
                    "last_used_at": time.strftime("%Y-%m-%d %H:%M:%S", 
                                                   time.localtime(entry["last_used_at"])),
                    "use_count": entry["use_count"],
                    "cached_for_seconds": int(time.time() - entry["loaded_at"]),
                    "metadata": entry.get("metadata", {})
                })
            
            return {
                "max_size": self.max_size,
                "current_size": len(self._cache),
                "ttl": self.ttl,
                "cached_models": cached_models
            }


# 全局模型缓存实例
_model_cache: Optional[ModelCache] = None


def get_model_cache(max_size: int = 3, ttl: int = 3600) -> ModelCache:
    """
    获取全局模型缓存实例（单例）
    
    Args:
        max_size: 最大缓存模型数量（仅首次调用时生效）
        ttl: 缓存过期时间（仅首次调用时生效）
        
    Returns:
        模型缓存实例
    """
    global _model_cache
    if _model_cache is None:
        _model_cache = ModelCache(max_size=max_size, ttl=ttl)
        log.info(f"全局模型缓存已初始化（max_size={max_size}, ttl={ttl}秒）")
    return _model_cache
