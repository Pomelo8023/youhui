# -*- coding: utf-8 -*-
"""
模型注册表 - 统一管理所有模型适配器（内置 / 配置 / 模板自动发现 / 用户配置）
"""

import os
import sys
from typing import Dict, Any

from utils.logger import get_logger

logger = get_logger("adapters.model_registry")

# 添加父目录到路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from adapters.model_adapters import (
    ModelRegistry,
    register_default_models,
    MODEL_CAPABILITIES,
    is_local_model,
)
from configs.model_configs import (
    MODEL_CONFIGS,
    list_all_models,
    get_all_capabilities,
)

# 全局模型注册表实例（单例）
_registry = None

_MODEL_ID_ALIASES = {
    "minimax-h3": "minimax-h3-local",
}


def get_model_registry() -> ModelRegistry:
    """获取全局模型注册表实例（单例）"""
    global _registry
    if _registry is None:
        _registry = ModelRegistry()
        # 注册内置默认模型（含 agnes wrapper、模板自动发现、用户模型配置）
        try:
            register_default_models()
        except Exception as re:  # noqa: BLE001
            logger.warning(f"[registry] register_default_models 失败: {re}")
        # 动态添加get_adapter方法（兼容main.py的调用）
        if not hasattr(_registry, "get_adapter"):
            _registry.get_adapter = lambda model_id: _get_adapter(model_id)
    return _registry


def resolve_model_id(model_id: str) -> str:
    """解析常用模型别名（minimax-h3 -> minimax-h3-local）"""
    mid = str(model_id or "").strip()
    return _MODEL_ID_ALIASES.get(mid, mid)


def _get_adapter(model_id: str):
    """获取模型适配器实例（兼容方法）"""
    mid = resolve_model_id(model_id)
    adapter = ModelRegistry.get(mid)
    if adapter:
        return adapter
    registry = get_model_registry()
    adapter = ModelRegistry.get(mid)
    if adapter:
        return adapter
    if mid in registry._adapters:
        adapter_info = registry._adapters[mid]
        if isinstance(adapter_info, dict) and "class" in adapter_info:
            target = adapter_info["class"]
            if isinstance(target, type):
                return target(adapter_info.get("config", {}))
            return target
        return adapter_info
    return None


def refresh_model_registry(reload_templates: bool = False, refresh_service: bool = True):
    """配置变更 / 工作流上传后刷新：模板库 -> 注册表 -> ModelService 一条链路同步。

    - reload_templates=True 时先让 WorkflowTemplateManager 重新扫描模板目录
    - 失败不抛出，保留旧注册表，避免把可用模型弄没
    """
    global _registry
    if _registry is None:
        _registry = ModelRegistry()
        if not hasattr(_registry, "get_adapter"):
            _registry.get_adapter = lambda model_id: _get_adapter(model_id)
    if reload_templates:
        try:
            from workflow_engine.workflow_manager import get_workflow_manager

            get_workflow_manager().reload()
        except Exception as exc:  # noqa: BLE001
            logger.warning("[registry] 模板库重新加载失败（保留旧缓存）: %s", exc)
    try:
        register_default_models()
    except Exception as exc:  # noqa: BLE001
        logger.warning("[registry] 刷新注册表失败（保留旧状态）: %s", exc)
    if refresh_service:
        try:
            from services.model_service import get_model_service

            get_model_service().refresh()
        except Exception as exc:  # noqa: BLE001
            logger.warning("[registry] 刷新 ModelService 失败: %s", exc)
    return _registry


def list_models() -> list:
    """获取所有已注册模型列表（兼容旧接口）"""
    config_models = list_all_models()
    if config_models:
        return config_models

    registry = get_model_registry()
    models = []
    for model_id, info in list(registry._adapters.items()):
        config = (info or {}).get("config") or MODEL_CONFIGS.get(model_id, {})
        models.append({
            "id": model_id,
            "name": config.get("name", model_id),
            "type": config.get("type", "unknown"),
            "description": config.get("description", ""),
            "status": config.get("status", "stable"),
        })
    return models


def get_model_capabilities() -> Dict[str, Any]:
    """获取所有模型的能力声明（兼容旧接口，静态声明）"""
    return get_all_capabilities()


__all__ = [
    "get_model_registry",
    "refresh_model_registry",
    "resolve_model_id",
    "is_local_model",
    "list_models",
    "get_model_capabilities",
]
