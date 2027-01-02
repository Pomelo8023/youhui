# -*- coding: utf-8 -*-
"""
柚绘 - 模型管理API
第二阶段：API路由层调用服务层（解耦）
"""

from fastapi import APIRouter, HTTPException
from typing import Optional
from services.model_service import get_model_service, ModelType
from core.exceptions import PomeloError, ErrorCode, ErrorCategory
from core.logger import get_logger
from core.config import get_config

router = APIRouter(prefix="/models", tags=["模型管理"])

config = get_config()
logger = get_logger("api-models", config.log_level)
model_service = get_model_service()


@router.get("")
async def list_all_models(model_type: Optional[str] = None, only_enabled: bool = True):
    """列出所有可用模型（第二阶段：调用服务层）"""
    try:
        # 转换模型类型
        model_type_enum = None
        if model_type:
            try:
                model_type_enum = ModelType(model_type)
            except ValueError:
                pass

        models = model_service.list_models(model_type=model_type_enum, only_enabled=only_enabled)

        # 转换为字典格式
        models_data = []
        custom_ids = getattr(model_service, "_custom_ids", set())
        for model in models:
            models_data.append({
                "id": model.id,
                "name": model.name,
                "type": model.type.value,
                "description": model.description,
                "is_enabled": model.is_enabled,
                "is_available": model.is_available,
                "use_count": model.use_count,
                "source": "custom" if model.id in custom_ids else "builtin",
                "capability": {
                    "name": model.capability.name,
                    "type": model.capability.type.value,
                    "description": model.capability.description,
                    "output_type": model.capability.output_type,
                    "output_format": model.capability.output_format,
                    "has_audio": model.capability.has_audio,
                    "supported_modes": model.capability.supported_modes,
                    "requirements": model.capability.requirements,
                    "output": {
                        "type": model.capability.output_type,
                        "format": model.capability.output_format,
                        "has_audio": model.capability.has_audio,
                    },
                    "params": {k: v.model_dump() for k, v in model.capability.params.items()},
                }
            })

        return {
            "success": True,
            "models": models_data,
            "total": len(models_data)
        }

    except Exception as e:
        logger.error(f"列出模型失败: {e}", exc_info=True)
        raise PomeloError(
            code=ErrorCode.UNKNOWN_ERROR,
            message=f"列出模型失败: {str(e)}",
            category=ErrorCategory.NON_RETRYABLE,
            status_code=500
        )


@router.get("/list")
async def list_models_with_capabilities(model_type: Optional[str] = None, only_enabled: bool = True):
    """前端 modelsApi.list() 用的兼容结构：模型数组 + id 到能力声明的映射"""
    payload = await list_all_models(model_type=model_type, only_enabled=only_enabled)
    models = payload.get("models", [])
    return {
        "success": True,
        "models": models,
        "capabilities": {m["id"]: m.get("capability", {}) for m in models},
        "total": len(models),
    }


@router.get("/{model_id}")
async def get_model_info(model_id: str):
    """获取指定模型的详细信息（第二阶段：调用服务层）"""
    try:
        model = model_service.get_model(model_id)
        if not model:
            raise PomeloError(
                code=ErrorCode.MODEL_NOT_FOUND,
                message=f"模型不存在: {model_id}",
                category=ErrorCategory.NON_RETRYABLE,
                status_code=404
            )

        return {
            "success": True,
            "model_id": model_id,
            "model": {
                "id": model.id,
                "name": model.name,
                "type": model.type.value,
                "description": model.description,
                "is_enabled": model.is_enabled,
                "is_available": model.is_available,
                "use_count": model.use_count,
            }
        }

    except PomeloError:
        raise
    except Exception as e:
        logger.error(f"获取模型信息失败: {e}", exc_info=True)
        raise PomeloError(
            code=ErrorCode.UNKNOWN_ERROR,
            message=f"获取模型信息失败: {str(e)}",
            category=ErrorCategory.NON_RETRYABLE,
            status_code=500
        )


@router.get("/{model_id}/capabilities")
async def get_model_capabilities_api(model_id: str):
    """获取指定模型的能力声明（第二阶段：调用服务层）"""
    try:
        capability = model_service.get_model_capability(model_id)
        if not capability:
            raise PomeloError(
                code=ErrorCode.MODEL_NOT_FOUND,
                message=f"模型不存在: {model_id}",
                category=ErrorCategory.NON_RETRYABLE,
                status_code=404
            )

        return {
            "success": True,
            "model_id": model_id,
            "capabilities": {
                "name": capability.name,
                "type": capability.type.value,
                "description": capability.description,
                "output_type": capability.output_type,
                "output_format": capability.output_format,
                "has_audio": capability.has_audio,
                "supported_modes": capability.supported_modes,
                "requirements": capability.requirements,
                "params": {k: v.model_dump() for k, v in capability.params.items()},
            }
        }

    except PomeloError:
        raise
    except Exception as e:
        logger.error(f"获取模型能力失败: {e}", exc_info=True)
        raise PomeloError(
            code=ErrorCode.UNKNOWN_ERROR,
            message=f"获取模型能力失败: {str(e)}",
            category=ErrorCategory.NON_RETRYABLE,
            status_code=500
        )


@router.post("/{model_id}/enable")
async def enable_model(model_id: str):
    """启用模型（第二阶段：调用服务层）"""
    try:
        result = model_service.enable_model(model_id)
        if not result:
            raise PomeloError(
                code=ErrorCode.MODEL_NOT_FOUND,
                message=f"模型不存在: {model_id}",
                category=ErrorCategory.NON_RETRYABLE,
                status_code=404
            )
        return {"success": True, "message": f"模型已启用: {model_id}"}
    except PomeloError:
        raise
    except Exception as e:
        logger.error(f"启用模型失败: {e}", exc_info=True)
        raise PomeloError(
            code=ErrorCode.UNKNOWN_ERROR,
            message=f"启用模型失败: {str(e)}",
            category=ErrorCategory.NON_RETRYABLE,
            status_code=500
        )


@router.post("/{model_id}/disable")
async def disable_model(model_id: str):
    """禁用模型（第二阶段：调用服务层）"""
    try:
        result = model_service.disable_model(model_id)
        if not result:
            raise PomeloError(
                code=ErrorCode.MODEL_NOT_FOUND,
                message=f"模型不存在: {model_id}",
                category=ErrorCategory.NON_RETRYABLE,
                status_code=404
            )
        return {"success": True, "message": f"模型已禁用: {model_id}"}
    except PomeloError:
        raise
    except Exception as e:
        logger.error(f"禁用模型失败: {e}", exc_info=True)
        raise PomeloError(
            code=ErrorCode.UNKNOWN_ERROR,
            message=f"禁用模型失败: {str(e)}",
            category=ErrorCategory.NON_RETRYABLE,
            status_code=500
        )


@router.get("/stats/summary")
async def get_model_stats():
    """获取模型统计信息（第二阶段：调用服务层）"""
    try:
        stats = model_service.get_stats()
        return {"success": True, "stats": stats}
    except Exception as e:
        logger.error(f"获取模型统计失败: {e}", exc_info=True)
        raise PomeloError(
            code=ErrorCode.UNKNOWN_ERROR,
            message=f"获取模型统计失败: {str(e)}",
            category=ErrorCategory.NON_RETRYABLE,
            status_code=500
        )
