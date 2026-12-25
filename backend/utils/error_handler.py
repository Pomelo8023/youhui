# -*- coding: utf-8 -*-
"""
柚绘 - 统一错误处理模块
提供结构化错误响应、错误分类、错误码定义
"""

from utils.logger import get_logger
logger = get_logger("utils.error_handler")


from enum import Enum
from typing import Optional, Dict, Any
from fastapi import HTTPException
from fastapi.responses import JSONResponse

# 统一使用 core.exceptions 中的领域异常，避免双类并存导致全局处理器漏接
from core.exceptions import (
    PomeloError as _CorePomeloError,
    ErrorCode as _CoreErrorCode,
    ErrorCategory as _CoreErrorCategory,
)


# 向后兼容：别名指向 core 版本
ErrorCode = _CoreErrorCode
ErrorCategory = _CoreErrorCategory
PomeloError = _CorePomeloError


def create_error_response(error: PomeloError) -> JSONResponse:
    """创建统一错误响应"""
    return JSONResponse(
        status_code=error.status_code,
        content=error.to_dict()
    )


def handle_exception(exc: Exception) -> JSONResponse:
    """统一异常处理"""
    if isinstance(exc, PomeloError):
        return create_error_response(exc)
    
    if isinstance(exc, HTTPException):
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "success": False,
                "error": {
                    "code": ErrorCode.UNKNOWN_ERROR.value,
                    "message": exc.detail,
                    "category": ErrorCategory.NON_RETRYABLE.value,
                    "details": {}
                }
            }
        )
    
    # 未知错误
    return JSONResponse(
        status_code=500,
        content={
            "success": False,
            "error": {
                "code": ErrorCode.UNKNOWN_ERROR.value,
                "message": f"服务器内部错误: {str(exc)}",
                "category": ErrorCategory.NON_RETRYABLE.value,
                "details": {}
            }
        }
    )


def is_retryable(error: Exception) -> bool:
    """判断错误是否可重试"""
    if isinstance(error, PomeloError):
        return error.category == ErrorCategory.RETRYABLE
    return False
