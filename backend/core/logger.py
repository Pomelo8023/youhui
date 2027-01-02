# -*- coding: utf-8 -*-
"""
柚绘 - 统一日志模块
提供统一的日志配置、请求日志、性能日志、日志轮转

所有后端模块（含历史 core.logger 与 utils.logger 引用）共用这一份实现，
避免两套 logger 各自挂 handler 导致日志重复输出或 Windows 控制台编码报错。
"""

import logging
import os
import sys
import threading
import time
from datetime import datetime
from logging.handlers import RotatingFileHandler
from typing import Any, Dict, Optional

from fastapi import Request


class PomeloLogger:
    """柚绘统一日志类"""

    def __init__(
        self,
        name: str = "pomelo",
        log_level: str = "INFO",
        log_dir: Optional[str] = None,
        enable_file: bool = True,
        enable_console: bool = True,
        max_file_size: int = 10 * 1024 * 1024,
        backup_count: int = 5,
    ):
        self.logger = logging.getLogger(name)
        self.logger.setLevel(getattr(logging, str(log_level).upper(), logging.INFO))
        self.logger.propagate = False

        # 避免重复添加 handler
        if not self.logger.handlers:
            self._setup_handlers(
                log_dir=log_dir,
                enable_file=enable_file,
                enable_console=enable_console,
                max_file_size=max_file_size,
                backup_count=backup_count,
            )

    @staticmethod
    def _normalize_streams() -> None:
        """Windows 控制台/重定向管道默认可能是 GBK，统一按 UTF-8 输出，避免中文/符号日志报错。"""
        for stream in (sys.stdout, sys.stderr):
            try:
                if stream is not None and hasattr(stream, "reconfigure"):
                    stream.reconfigure(encoding="utf-8", errors="replace")
            except (OSError, ValueError, AttributeError):
                pass

    @staticmethod
    def _default_log_dir() -> str:
        try:
            from core.runtime_paths import writable_dir

            return str(writable_dir("logs"))
        except Exception:  # noqa: BLE001 - 路径模块异常时退回 backend/logs
            return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "logs")

    def _setup_handlers(
        self,
        log_dir: Optional[str],
        enable_file: bool,
        enable_console: bool,
        max_file_size: int,
        backup_count: int,
    ):
        """配置日志处理器"""
        console_format = logging.Formatter(
            "%(asctime)s [%(levelname)s] %(name)s: %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
        file_format = logging.Formatter(
            "%(asctime)s [%(levelname)s] %(name)s [%(filename)s:%(lineno)d]: %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )

        if enable_console:
            self._normalize_streams()
            console_handler = logging.StreamHandler(sys.stdout)
            console_handler.setFormatter(console_format)
            self.logger.addHandler(console_handler)

        if enable_file:
            try:
                target_dir = log_dir or self._default_log_dir()
                os.makedirs(target_dir, exist_ok=True)
                log_file = os.path.join(target_dir, f"pomelo_{datetime.now().strftime('%Y%m%d')}.log")
                file_handler = RotatingFileHandler(
                    log_file,
                    maxBytes=max_file_size,
                    backupCount=backup_count,
                    encoding="utf-8",
                )
                file_handler.setFormatter(file_format)
                self.logger.addHandler(file_handler)
            except Exception as exc:  # noqa: BLE001 - 日志初始化失败不能影响主流程
                # 只输出到 stderr，避免在 handler 尚未就绪时再次调用 self.logger 造成递归/异常
                try:
                    sys.stderr.write(f"[Logger] 文件日志初始化失败: {exc}\n")
                except Exception:
                    pass

    @staticmethod
    def _format_extra(kwargs: Dict[str, Any]) -> str:
        if not kwargs:
            return ""
        return " | " + " | ".join(f"{k}={v}" for k, v in kwargs.items())

    def info(self, message: str, **kwargs):
        self.logger.info(message + self._format_extra(kwargs))

    def warning(self, message: str, **kwargs):
        self.logger.warning(message + self._format_extra(kwargs))

    def error(self, message: str, exc_info: Optional[Any] = False, **kwargs):
        self.logger.error(message + self._format_extra(kwargs), exc_info=exc_info)

    def debug(self, message: str, **kwargs):
        self.logger.debug(message + self._format_extra(kwargs))

    def critical(self, message: str, exc_info: Optional[Any] = True, **kwargs):
        self.logger.critical(message + self._format_extra(kwargs), exc_info=exc_info)

    def exception(self, message: str, **kwargs):
        self.logger.exception(message + self._format_extra(kwargs))

    def performance(self, operation: str, duration: float, **kwargs):
        self.info(
            f"[PERF] {operation} 耗时: {duration:.3f}s",
            operation=operation,
            duration=duration,
            **kwargs,
        )


class RequestLogger:
    """请求日志中间件（只记录路径，不记录含配对令牌的查询串）"""

    def __init__(self, logger: PomeloLogger):
        self.logger = logger

    async def log_request(self, request: Request, call_next):
        start_time = time.time()
        self.logger.info(
            f"请求开始: {request.method} {request.url.path}",
            client=request.client.host if request.client else "unknown",
        )
        try:
            response = await call_next(request)
            duration = time.time() - start_time
            self.logger.info(
                f"请求完成: {request.method} {request.url.path} - {response.status_code} - {duration:.3f}s",
                status_code=response.status_code,
                duration=duration,
            )
            if duration > 1.0:
                self.logger.warning(
                    f"慢请求警告: {request.method} {request.url.path} - {duration:.3f}s",
                    duration=duration,
                )
            return response
        except Exception as exc:
            duration = time.time() - start_time
            self.logger.error(
                f"请求异常: {request.method} {request.url.path} - {exc} - {duration:.3f}s",
                error=str(exc),
                duration=duration,
                exc_info=True,
            )
            raise


# 全局日志实例缓存（同名同级别复用）
_loggers: Dict[str, PomeloLogger] = {}
_loggers_lock = threading.Lock()


def get_logger(name: str = "pomelo", log_level: str = "INFO", log_dir: Optional[str] = None) -> PomeloLogger:
    """获取日志实例（同名同级别单例）"""
    cache_key = f"{name}_{str(log_level).upper()}_{log_dir or ''}"
    logger = _loggers.get(cache_key)
    if logger is None:
        with _loggers_lock:
            logger = _loggers.get(cache_key)
            if logger is None:
                logger = PomeloLogger(name=name, log_level=log_level, log_dir=log_dir)
                _loggers[cache_key] = logger
    return logger
