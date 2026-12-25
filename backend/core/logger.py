# -*- coding: utf-8 -*-
"""
柚绘 - 核心日志模块
提供统一的日志配置、请求日志、性能日志、日志轮转

参考printfilm的日志设计，支持结构化日志和日志轮转
"""

import os
import sys
import time
import json
import logging
from datetime import datetime
from typing import Optional, Dict, Any
from logging.handlers import RotatingFileHandler, TimedRotatingFileHandler
from fastapi import Request


class PomeloLogger:
    """柚绘统一日志类（增强版）"""

    def __init__(
        self,
        name: str = "pomelo",
        log_level: str = "INFO",
        log_dir: Optional[str] = None,
        enable_file: bool = True,
        enable_console: bool = True,
        max_file_size: int = 10 * 1024 * 1024,  # 10MB
        backup_count: int = 5,
    ):
        self.logger = logging.getLogger(name)
        self.logger.setLevel(getattr(logging, log_level.upper(), logging.INFO))
        self.logger.propagate = False

        # 避免重复添加handler
        if not self.logger.handlers:
            self._setup_handlers(
                log_dir=log_dir,
                enable_file=enable_file,
                enable_console=enable_console,
                max_file_size=max_file_size,
                backup_count=backup_count,
            )

    def _setup_handlers(
        self,
        log_dir: Optional[str],
        enable_file: bool,
        enable_console: bool,
        max_file_size: int,
        backup_count: int,
    ):
        """配置日志处理器"""

        # 控制台输出格式
        console_format = logging.Formatter(
            "%(asctime)s [%(levelname)s] %(name)s: %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )

        # 文件输出格式（包含文件名和行号）
        file_format = logging.Formatter(
            "%(asctime)s [%(levelname)s] %(name)s [%(filename)s:%(lineno)d]: %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )

        # 控制台处理器
        if enable_console:
            console_handler = logging.StreamHandler(sys.stdout)
            console_handler.setFormatter(console_format)
            self.logger.addHandler(console_handler)

        # 文件处理器（带轮转）
        if enable_file and log_dir:
            try:
                os.makedirs(log_dir, exist_ok=True)
                log_file = os.path.join(log_dir, f"pomelo_{datetime.now().strftime('%Y%m%d')}.log")

                # 使用RotatingFileHandler，按大小轮转
                file_handler = RotatingFileHandler(
                    log_file,
                    maxBytes=max_file_size,
                    backupCount=backup_count,
                    encoding="utf-8",
                )
                file_handler.setFormatter(file_format)
                self.logger.addHandler(file_handler)

            except Exception as e:
                logger.error(f"[Logger] 文件日志初始化失败: {e}")

    def _format_extra(self, **kwargs) -> str:
        """格式化额外参数"""
        if not kwargs:
            return ""
        return " | " + " | ".join([f"{k}={v}" for k, v in kwargs.items()])

    def info(self, message: str, **kwargs):
        """信息日志"""
        self.logger.info(message + self._format_extra(**kwargs))

    def warning(self, message: str, **kwargs):
        """警告日志"""
        self.logger.warning(message + self._format_extra(**kwargs))

    def error(self, message: str, **kwargs):
        """错误日志"""
        self.logger.error(message + self._format_extra(**kwargs), exc_info=kwargs.get("exc_info", False))

    def debug(self, message: str, **kwargs):
        """调试日志"""
        self.logger.debug(message + self._format_extra(**kwargs))

    def critical(self, message: str, **kwargs):
        """严重错误日志"""
        self.logger.critical(message + self._format_extra(**kwargs), exc_info=True)

    def exception(self, message: str, **kwargs):
        """异常日志（自动包含堆栈）"""
        self.logger.exception(message + self._format_extra(**kwargs))

    def performance(self, operation: str, duration: float, **kwargs):
        """性能日志"""
        self.info(
            f"[PERF] {operation} 耗时: {duration:.3f}s",
            operation=operation,
            duration=duration,
            **kwargs,
        )


class RequestLogger:
    """请求日志中间件"""

    def __init__(self, logger: PomeloLogger):
        self.logger = logger

    async def log_request(self, request: Request, call_next):
        """记录请求日志"""
        start_time = time.time()

        # 记录请求开始
        self.logger.info(
            f"请求开始: {request.method} {request.url.path}",
            method=request.method,
            path=request.url.path,
            client=request.client.host if request.client else "unknown",
        )

        try:
            response = await call_next(request)

            # 计算耗时
            duration = time.time() - start_time

            # 记录请求完成
            self.logger.info(
                f"请求完成: {request.method} {request.url.path} - {response.status_code} - {duration:.3f}s",
                method=request.method,
                path=request.url.path,
                status_code=response.status_code,
                duration=duration,
            )

            # 慢请求警告（超过1秒）
            if duration > 1.0:
                self.logger.warning(
                    f"慢请求警告: {request.method} {request.url.path} - {duration:.3f}s",
                    method=request.method,
                    path=request.url.path,
                    duration=duration,
                )

            return response

        except Exception as e:
            duration = time.time() - start_time
            self.logger.error(
                f"请求异常: {request.method} {request.url.path} - {str(e)} - {duration:.3f}s",
                method=request.method,
                path=request.url.path,
                error=str(e),
                duration=duration,
                exc_info=True,
            )
            raise


# 全局日志实例缓存
_loggers: Dict[str, PomeloLogger] = {}


def get_logger(name: str = "pomelo", log_level: str = "INFO", log_dir: Optional[str] = None) -> PomeloLogger:
    """获取日志实例（单例模式）"""
    cache_key = f"{name}_{log_level}"
    if cache_key not in _loggers:
        _loggers[cache_key] = PomeloLogger(
            name=name,
            log_level=log_level,
            log_dir=log_dir,
        )
    return _loggers[cache_key]
