# -*- coding: utf-8 -*-
"""
柚绘 - 核心异常处理模块
提供结构化错误响应、错误分类、错误码定义、统一异常处理

参考printfilm的exception目录设计，支持错误分类和可重试判断
"""

from utils.logger import get_logger
logger = get_logger("core.exceptions")


from enum import Enum
from typing import Optional, Dict, Any, Callable
from fastapi import Request
from fastapi.responses import JSONResponse


class ErrorCategory(str, Enum):
    """错误分类"""
    RETRYABLE = "retryable"           # 可重试（网络超时、队列满）
    NON_RETRYABLE = "non_retryable"   # 不可重试（参数错误、API Key无效）
    MANUAL_REVIEW = "manual_review"   # 需人工介入（空结果、格式损坏）


class ErrorCode(str, Enum):
    """错误码定义"""

    # 通用错误 (1000-1999)
    UNKNOWN_ERROR = "UNKNOWN_ERROR"
    INVALID_PARAMS = "INVALID_PARAMS"
    SERVICE_UNAVAILABLE = "SERVICE_UNAVAILABLE"
    INTERNAL_ERROR = "INTERNAL_ERROR"
    NOT_IMPLEMENTED = "NOT_IMPLEMENTED"

    # 模型相关 (2000-2999)
    MODEL_NOT_FOUND = "MODEL_NOT_FOUND"
    MODEL_NOT_LOADED = "MODEL_NOT_LOADED"
    MODEL_GENERATION_FAILED = "MODEL_GENERATION_FAILED"
    MODEL_TIMEOUT = "MODEL_TIMEOUT"
    MODEL_UNSUPPORTED = "MODEL_UNSUPPORTED"
    MODEL_CONFIG_ERROR = "MODEL_CONFIG_ERROR"

    # 任务相关 (3000-3999)
    TASK_NOT_FOUND = "TASK_NOT_FOUND"
    TASK_ALREADY_COMPLETED = "TASK_ALREADY_COMPLETED"
    TASK_CANCELLED = "TASK_CANCELLED"
    TASK_QUEUE_FULL = "TASK_QUEUE_FULL"
    TASK_PRIORITY_INVALID = "TASK_PRIORITY_INVALID"
    TASK_DEPENDENCY_FAILED = "TASK_DEPENDENCY_FAILED"

    # GPU相关 (4000-4999)
    GPU_OUT_OF_MEMORY = "GPU_OUT_OF_MEMORY"
    GPU_NOT_AVAILABLE = "GPU_NOT_AVAILABLE"
    GPU_BUSY = "GPU_BUSY"

    # ComfyUI相关 (5000-5999)
    COMFYUI_NOT_CONNECTED = "COMFYUI_NOT_CONNECTED"
    COMFYUI_WORKFLOW_ERROR = "COMFYUI_WORKFLOW_ERROR"
    COMFYUI_NODE_ERROR = "COMFYUI_NODE_ERROR"
    COMFYUI_QUEUE_ERROR = "COMFYUI_QUEUE_ERROR"

    # API相关 (6000-6999)
    API_KEY_INVALID = "API_KEY_INVALID"
    API_KEY_MISSING = "API_KEY_MISSING"
    API_RATE_LIMIT = "API_RATE_LIMIT"
    API_NETWORK_ERROR = "API_NETWORK_ERROR"
    API_RESPONSE_ERROR = "API_RESPONSE_ERROR"
    API_AUTHENTICATION_FAILED = "API_AUTHENTICATION_FAILED"

    # 工作流相关 (7000-7999)
    WORKFLOW_NOT_FOUND = "WORKFLOW_NOT_FOUND"
    WORKFLOW_INVALID = "WORKFLOW_INVALID"
    WORKFLOW_TEST_FAILED = "WORKFLOW_TEST_FAILED"
    WORKFLOW_IMPORT_ERROR = "WORKFLOW_IMPORT_ERROR"

    # 视频合成相关 (8000-8999)
    VIDEO_COMPOSE_FAILED = "VIDEO_COMPOSE_FAILED"
    VIDEO_FORMAT_UNSUPPORTED = "VIDEO_FORMAT_UNSUPPORTED"
    FFMPEG_NOT_AVAILABLE = "FFMPEG_NOT_AVAILABLE"

    # 文件相关 (9000-9999)
    FILE_NOT_FOUND = "FILE_NOT_FOUND"
    FILE_UPLOAD_ERROR = "FILE_UPLOAD_ERROR"
    FILE_FORMAT_ERROR = "FILE_FORMAT_ERROR"
    FILE_TOO_LARGE = "FILE_TOO_LARGE"

    # 安全相关 (A000-A999)
    SECURITY_UNAUTHORIZED = "SECURITY_UNAUTHORIZED"
    SECURITY_FORBIDDEN = "SECURITY_FORBIDDEN"
    SECURITY_RATE_LIMIT = "SECURITY_RATE_LIMIT"


# 错误码到HTTP状态码的映射
ERROR_HTTP_STATUS_MAP: Dict[ErrorCode, int] = {
    # 通用
    ErrorCode.UNKNOWN_ERROR: 500,
    ErrorCode.INVALID_PARAMS: 400,
    ErrorCode.SERVICE_UNAVAILABLE: 503,
    ErrorCode.INTERNAL_ERROR: 500,
    ErrorCode.NOT_IMPLEMENTED: 501,

    # 模型
    ErrorCode.MODEL_NOT_FOUND: 404,
    ErrorCode.MODEL_NOT_LOADED: 503,
    ErrorCode.MODEL_GENERATION_FAILED: 500,
    ErrorCode.MODEL_TIMEOUT: 408,
    ErrorCode.MODEL_UNSUPPORTED: 400,
    ErrorCode.MODEL_CONFIG_ERROR: 400,

    # 任务
    ErrorCode.TASK_NOT_FOUND: 404,
    ErrorCode.TASK_ALREADY_COMPLETED: 409,
    ErrorCode.TASK_CANCELLED: 409,
    ErrorCode.TASK_QUEUE_FULL: 429,
    ErrorCode.TASK_PRIORITY_INVALID: 400,
    ErrorCode.TASK_DEPENDENCY_FAILED: 500,

    # GPU
    ErrorCode.GPU_OUT_OF_MEMORY: 500,
    ErrorCode.GPU_NOT_AVAILABLE: 503,
    ErrorCode.GPU_BUSY: 503,

    # ComfyUI
    ErrorCode.COMFYUI_NOT_CONNECTED: 503,
    ErrorCode.COMFYUI_WORKFLOW_ERROR: 400,
    ErrorCode.COMFYUI_NODE_ERROR: 400,
    ErrorCode.COMFYUI_QUEUE_ERROR: 500,

    # API
    ErrorCode.API_KEY_INVALID: 401,
    ErrorCode.API_KEY_MISSING: 401,
    ErrorCode.API_RATE_LIMIT: 429,
    ErrorCode.API_NETWORK_ERROR: 502,
    ErrorCode.API_RESPONSE_ERROR: 502,
    ErrorCode.API_AUTHENTICATION_FAILED: 401,

    # 工作流
    ErrorCode.WORKFLOW_NOT_FOUND: 404,
    ErrorCode.WORKFLOW_INVALID: 400,
    ErrorCode.WORKFLOW_TEST_FAILED: 400,
    ErrorCode.WORKFLOW_IMPORT_ERROR: 400,

    # 视频合成
    ErrorCode.VIDEO_COMPOSE_FAILED: 500,
    ErrorCode.VIDEO_FORMAT_UNSUPPORTED: 400,
    ErrorCode.FFMPEG_NOT_AVAILABLE: 503,

    # 文件
    ErrorCode.FILE_NOT_FOUND: 404,
    ErrorCode.FILE_UPLOAD_ERROR: 500,
    ErrorCode.FILE_FORMAT_ERROR: 400,
    ErrorCode.FILE_TOO_LARGE: 413,

    # 安全
    ErrorCode.SECURITY_UNAUTHORIZED: 401,
    ErrorCode.SECURITY_FORBIDDEN: 403,
    ErrorCode.SECURITY_RATE_LIMIT: 429,
}


class PomeloError(Exception):
    """柚绘统一错误类（领域异常）"""

    def __init__(
        self,
        code: ErrorCode,
        message: str,
        category: ErrorCategory = ErrorCategory.NON_RETRYABLE,
        details: Optional[Dict[str, Any]] = None,
        status_code: Optional[int] = None,
    ):
        self.code = code
        self.message = message
        self.category = category
        self.details = details or {}
        self.status_code = status_code or ERROR_HTTP_STATUS_MAP.get(code, 400)
        super().__init__(message)

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典（用于API响应）"""
        return {
            "success": False,
            "error": {
                "code": self.code.value,
                "message": self.message,
                "category": self.category.value,
                "details": self.details,
            },
        }

    def is_retryable(self) -> bool:
        """是否可重试"""
        return self.category == ErrorCategory.RETRYABLE

    def needs_manual_review(self) -> bool:
        """是否需要人工介入"""
        return self.category == ErrorCategory.MANUAL_REVIEW


def create_error_from_http_status(status_code: int, message: str = "") -> PomeloError:
    """根据HTTP状态码创建错误"""
    status_to_error = {
        400: (ErrorCode.INVALID_PARAMS, ErrorCategory.NON_RETRYABLE),
        401: (ErrorCode.API_KEY_INVALID, ErrorCategory.NON_RETRYABLE),
        403: (ErrorCode.SECURITY_FORBIDDEN, ErrorCategory.NON_RETRYABLE),
        404: (ErrorCode.MODEL_NOT_FOUND, ErrorCategory.NON_RETRYABLE),
        408: (ErrorCode.MODEL_TIMEOUT, ErrorCategory.RETRYABLE),
        409: (ErrorCode.TASK_ALREADY_COMPLETED, ErrorCategory.NON_RETRYABLE),
        413: (ErrorCode.FILE_TOO_LARGE, ErrorCategory.NON_RETRYABLE),
        429: (ErrorCode.API_RATE_LIMIT, ErrorCategory.RETRYABLE),
        500: (ErrorCode.INTERNAL_ERROR, ErrorCategory.NON_RETRYABLE),
        502: (ErrorCode.API_NETWORK_ERROR, ErrorCategory.RETRYABLE),
        503: (ErrorCode.SERVICE_UNAVAILABLE, ErrorCategory.RETRYABLE),
        504: (ErrorCode.MODEL_TIMEOUT, ErrorCategory.RETRYABLE),
    }

    code, category = status_to_error.get(status_code, (ErrorCode.UNKNOWN_ERROR, ErrorCategory.NON_RETRYABLE))
    return PomeloError(
        code=code,
        message=message or f"HTTP {status_code} Error",
        category=category,
        status_code=status_code,
    )


def calculate_backoff_delay(
    retry_count: int,
    base_delay: float = 1.0,
    max_delay: float = 60.0,
    multiplier: float = 2.0,
) -> float:
    """计算指数退避延迟"""
    delay = min(base_delay * (multiplier ** retry_count), max_delay)
    return delay


async def handle_exception(request: Request, exc: Exception) -> JSONResponse:
    """统一异常处理函数（FastAPI exception_handler用）"""

    # PomeloError类型的异常
    if isinstance(exc, PomeloError):
        return JSONResponse(
            status_code=exc.status_code,
            content=exc.to_dict(),
        )

    # HTTPException类型的异常
    from fastapi import HTTPException
    if isinstance(exc, HTTPException):
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "success": False,
                "error": {
                    "code": "HTTP_ERROR",
                    "message": exc.detail,
                    "category": "non_retryable",
                    "details": {},
                },
            },
        )

    # 其他未知异常
    return JSONResponse(
        status_code=500,
        content={
            "success": False,
            "error": {
                "code": ErrorCode.INTERNAL_ERROR.value,
                "message": f"服务器内部错误: {str(exc)}",
                "category": ErrorCategory.NON_RETRYABLE.value,
                "details": {
                    "exception_type": type(exc).__name__,
                },
            },
        },
    )


class ErrorHandler:
    """错误处理器（支持自定义错误处理策略）"""

    def __init__(self):
        self._handlers: Dict[type, Callable] = {}

    def register(self, exception_type: type, handler: Callable):
        """注册自定义错误处理器"""
        self._handlers[exception_type] = handler

    def handle(self, exc: Exception) -> Optional[JSONResponse]:
        """处理异常"""
        for exc_type, handler in self._handlers.items():
            if isinstance(exc, exc_type):
                return handler(exc)
        return None


# 全局错误处理器实例
_global_error_handler = ErrorHandler()


def get_error_handler() -> ErrorHandler:
    """获取全局错误处理器"""
    return _global_error_handler
