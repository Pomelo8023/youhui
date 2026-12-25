# -*- coding: utf-8 -*-
"""
统一API错误处理中间件

为所有API端点提供统一的异常处理和响应格式：
- 业务异常 → 400 + 错误码
- 未找到 → 404
- 权限错误 → 403
- 服务器错误 → 500 + 错误详情（开发环境）
- 所有响应统一格式：{success, code, message, data, timestamp}
"""

import time
import logging
import traceback
from functools import wraps
from typing import Any, Dict, Optional, Callable
from fastapi import Request
from fastapi.responses import JSONResponse

logger = logging.getLogger(__name__)


# ============================================================
# 统一响应格式
# ============================================================

def success_response(data: Any = None, message: str = "success", code: int = 0) -> Dict:
    """成功响应"""
    return {
        "success": True,
        "code": code,
        "message": message,
        "data": data,
        "timestamp": int(time.time()),
    }


def error_response(
    message: str,
    code: int = -1,
    http_status: int = 400,
    details: Optional[Dict] = None,
) -> JSONResponse:
    """错误响应"""
    body = {
        "success": False,
        "code": code,
        "message": message,
        "data": None,
        "timestamp": int(time.time()),
    }
    if details:
        body["details"] = details
    return JSONResponse(status_code=http_status, content=body)


# ============================================================
# 业务异常类
# ============================================================

class ApiError(Exception):
    """API业务异常基类"""
    def __init__(self, message: str, code: int = 40001, http_status: int = 400, details: Optional[Dict] = None):
        self.message = message
        self.code = code
        self.http_status = http_status
        self.details = details
        super().__init__(message)


class NotFoundError(ApiError):
    """资源未找到"""
    def __init__(self, message: str = "资源未找到", details: Optional[Dict] = None):
        super().__init__(message, code=40401, http_status=404, details=details)


class ValidationError(ApiError):
    """参数校验失败"""
    def __init__(self, message: str = "参数校验失败", details: Optional[Dict] = None):
        super().__init__(message, code=40001, http_status=400, details=details)


class PermissionError(ApiError):
    """权限不足"""
    def __init__(self, message: str = "权限不足", details: Optional[Dict] = None):
        super().__init__(message, code=40301, http_status=403, details=details)


class GenerationError(ApiError):
    """生成失败"""
    def __init__(self, message: str = "生成失败", details: Optional[Dict] = None):
        super().__init__(message, code=50001, http_status=500, details=details)


# ============================================================
# 错误码定义
# ============================================================

ERROR_CODES = {
    0: "成功",
    40001: "参数校验失败",
    40002: "请求格式错误",
    40101: "未授权",
    40301: "权限不足",
    40401: "资源未找到",
    40402: "工作流未找到",
    40403: "模型未找到",
    40901: "资源冲突",
    42901: "请求过于频繁",
    50001: "服务器内部错误",
    50002: "生成失败",
    50003: "模型加载失败",
    50004: "工作流执行失败",
    50301: "服务不可用",
}


# ============================================================
# 装饰器：统一异常处理
# ============================================================

def api_endpoint(func: Callable) -> Callable:
    """
    API端点装饰器，统一异常处理和响应格式

    用法：
        @router.get("/items")
        @api_endpoint
        async def get_items():
            return {"items": [...]}
    """
    @wraps(func)
    async def wrapper(*args, **kwargs):
        try:
            result = await func(*args, **kwargs)
            # 如果已经是JSONResponse，直接返回
            if isinstance(result, JSONResponse):
                return result
            # 统一包装成功响应
            return success_response(data=result)
        except ApiError as e:
            logger.warning(f"API业务异常: {e.code} - {e.message}")
            return error_response(
                message=e.message,
                code=e.code,
                http_status=e.http_status,
                details=e.details,
            )
        except ValueError as e:
            logger.warning(f"参数错误: {e}")
            return error_response(message=str(e), code=40001, http_status=400)
        except KeyError as e:
            logger.warning(f"键不存在: {e}")
            return error_response(message=f"缺少字段: {e}", code=40001, http_status=400)
        except FileNotFoundError as e:
            logger.warning(f"文件未找到: {e}")
            return error_response(message=str(e), code=40401, http_status=404)
        except Exception as e:
            logger.error(f"API未处理异常: {type(e).__name__}: {e}")
            logger.error(traceback.format_exc())
            return error_response(
                message="服务器内部错误",
                code=50001,
                http_status=500,
                details={"error_type": type(e).__name__, "error": str(e)},
            )
    return wrapper


# ============================================================
# FastAPI全局异常处理器
# ============================================================

def register_exception_handlers(app):
    """
    注册全局异常处理器到FastAPI应用

    用法：
        app = FastAPI()
        register_exception_handlers(app)
    """

    @app.exception_handler(ApiError)
    async def api_error_handler(request: Request, exc: ApiError):
        return error_response(
            message=exc.message,
            code=exc.code,
            http_status=exc.http_status,
            details=exc.details,
        )

    @app.exception_handler(ValueError)
    async def value_error_handler(request: Request, exc: ValueError):
        return error_response(message=str(exc), code=40001, http_status=400)

    @app.exception_handler(404)
    async def not_found_handler(request: Request, exc):
        return error_response(message="接口不存在", code=40401, http_status=404)

    @app.exception_handler(500)
    async def server_error_handler(request: Request, exc):
        return error_response(message="服务器内部错误", code=50001, http_status=500)

    logger.info("统一异常处理器已注册")


# ============================================================
# 便捷函数
# ============================================================

def require_params(data: Dict, required: list) -> None:
    """
    校验必需参数

    Raises:
        ValidationError: 缺少必需参数时
    """
    missing = [k for k in required if k not in data or data[k] is None]
    if missing:
        raise ValidationError(
            message=f"缺少必需参数: {', '.join(missing)}",
            details={"missing": missing},
        )


def get_error_message(code: int) -> str:
    """获取错误码对应的消息"""
    return ERROR_CODES.get(code, "未知错误")
