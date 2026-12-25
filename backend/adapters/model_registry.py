# -*- coding: utf-8 -*-
"""
模型注册表 - 统一管理所有模型适配器
"""

from utils.logger import get_logger
logger = get_logger("adapters.model_registry")


import os
import sys

# 添加父目录到路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from adapters.model_adapters import (
    ModelRegistry,
    register_default_models,
    MODEL_CAPABILITIES,
)
from configs.model_configs import (
    MODEL_CONFIGS,
    list_all_models,
    get_all_capabilities,
)

# 全局模型注册表实例（单例）
_registry = None

def get_model_registry() -> ModelRegistry:
    """获取全局模型注册表实例（单例）"""
    global _registry
    if _registry is None:
        _registry = ModelRegistry()
        # 先注册内置默认模型（含 agnes-video-cloud wrapper）
        try:
            register_default_models()
        except Exception as re:
            logger.warning(f"[registry] register_default_models 失败: {re}")
        for model_id, config in MODEL_CONFIGS.items():
            if model_id not in _registry._adapters:
                # 确保config中包含model_id
                adapter_config = dict(config)
                adapter_config["model_id"] = model_id
                
                # 根据配置创建适配器（只传一个config参数，适配器从config中获取model_id）
                try:
                    if config.get("adapter") == "GenericLocalAdapter":
                        from adapters.model_adapters import GenericLocalAdapter
                        adapter = GenericLocalAdapter(adapter_config)
                        _registry.register(model_id, adapter)
                    elif config.get("adapter") == "GenericCloudAdapter":
                        from adapters.model_adapters import GenericCloudAdapter
                        adapter = GenericCloudAdapter(adapter_config)
                        _registry.register(model_id, adapter)
                except ImportError as ie:
                    logger.warning(f"[registry] 跳过 {model_id}: {ie}")
        
        # 动态添加get_adapter方法（兼容main.py的调用）
        if not hasattr(_registry, 'get_adapter'):
            _registry.get_adapter = lambda model_id: _get_adapter(model_id)
    return _registry


def _get_adapter(model_id: str):
    """获取模型适配器实例（兼容方法）"""
    # 优先从ModelRegistry类方法获取
    adapter = ModelRegistry.get(model_id)
    if adapter:
        return adapter
    
    # 如果类方法没有，从实例的_adapters字典获取
    registry = get_model_registry()
    if model_id in registry._adapters:
        adapter_info = registry._adapters[model_id]
        # 如果是已经实例化的适配器，直接返回
        if isinstance(adapter_info, dict) and "class" in adapter_info:
            return adapter_info["class"](adapter_info.get("config", {}))
        # 如果已经是适配器实例，直接返回
        return adapter_info
    
    return None

def list_models() -> list:
    """获取所有已注册模型列表"""
    # 优先从配置文件获取模型列表
    config_models = list_all_models()
    if config_models:
        return config_models
    
    # 如果配置文件没有，从注册表获取
    registry = get_model_registry()
    models = []
    for model_id, adapter in registry._adapters.items():
        config = MODEL_CONFIGS.get(model_id, {})
        models.append({
            "id": model_id,
            "name": config.get("name", model_id),
            "type": config.get("type", "unknown"),
            "description": config.get("description", ""),
            "status": config.get("status", "stable"),
        })
    return models

def get_model_capabilities() -> dict:
    """获取所有模型的能力声明"""
    return get_all_capabilities()

__all__ = [
    "get_model_registry",
    "list_models",
    "get_model_capabilities",
]
