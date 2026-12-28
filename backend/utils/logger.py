# -*- coding: utf-8 -*-
"""
柚绘 - 结构化日志模块
提供统一的日志配置、请求日志、性能日志
"""

import os
import sys
import time
import logging
from logging.handlers import RotatingFileHandler
from datetime import datetime
from typing import Optional
from fastapi import Request


class PomeloLogger:
    """柚绘统一日志类"""
    
    def __init__(self, name: str = "pomelo", log_level: str = "INFO"):
        self.logger = logging.getLogger(name)
        self.logger.setLevel(getattr(logging, log_level.upper(), logging.INFO))
        
        # 避免重复添加handler
        if not self.logger.handlers:
            self._setup_handlers()
    
    def _setup_handlers(self):
        """配置日志处理器"""
        # 控制台输出格式
        console_format = logging.Formatter(
            '%(asctime)s [%(levelname)s] %(name)s: %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S'
        )
        
        # Windows 控制台/重定向管道默认可能是 GBK，遇到 ✓/⚠/中文会抛 UnicodeEncodeError
        # 导致每次日志都打印 "--- Logging error ---"（甚至污染启动日志），这里统一按 UTF-8 输出
        for stream in (sys.stdout, sys.stderr):
            try:
                if stream is not None and hasattr(stream, "reconfigure"):
                    stream.reconfigure(encoding="utf-8", errors="replace")
            except (OSError, ValueError, AttributeError):
                pass

        # 控制台处理器
        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setFormatter(console_format)
        self.logger.addHandler(console_handler)
        
        # 文件处理器（如果日志目录存在）
        try:
            from core.runtime_paths import writable_dir
            log_dir = str(writable_dir("logs"))
        except Exception:
            log_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'logs')
        if not os.path.exists(log_dir):
            try:
                os.makedirs(log_dir)
            except OSError:
                pass
        
        if os.path.exists(log_dir):
            log_file = os.path.join(log_dir, f'pomelo_{datetime.now().strftime("%Y%m%d")}.log')
            # 按大小轮转：单文件 5MB，最多保留 5 份，避免日志无限膨胀
            file_handler = RotatingFileHandler(
                log_file,
                maxBytes=5 * 1024 * 1024,
                backupCount=5,
                encoding='utf-8'
            )
            file_format = logging.Formatter(
                '%(asctime)s [%(levelname)s] %(name)s [%(filename)s:%(lineno)d]: %(message)s',
                datefmt='%Y-%m-%d %H:%M:%S'
            )
            file_handler.setFormatter(file_format)
            self.logger.addHandler(file_handler)
    
    def info(self, message: str, **kwargs):
        """信息日志"""
        extra = ' | '.join([f'{k}={v}' for k, v in kwargs.items()])
        self.logger.info(f'{message} {extra}' if extra else message)
    
    def warning(self, message: str, **kwargs):
        """警告日志"""
        extra = ' | '.join([f'{k}={v}' for k, v in kwargs.items()])
        self.logger.warning(f'{message} {extra}' if extra else message)
    
    def error(self, message: str, exc_info: bool = False, **kwargs):
        """错误日志"""
        extra = ' | '.join([f'{k}={v}' for k, v in kwargs.items()])
        self.logger.error(f'{message} {extra}' if extra else message, exc_info=exc_info)
    
    def debug(self, message: str, **kwargs):
        """调试日志"""
        extra = ' | '.join([f'{k}={v}' for k, v in kwargs.items()])
        self.logger.debug(f'{message} {extra}' if extra else message)


# 全局日志实例
_logger: Optional[PomeloLogger] = None


def get_logger(name: str = "pomelo", log_level: str = "INFO") -> PomeloLogger:
    """获取全局日志实例"""
    global _logger
    if _logger is None:
        _logger = PomeloLogger(name, log_level)
    return _logger


class RequestLogger:
    """请求日志中间件"""
    
    def __init__(self, logger: PomeloLogger):
        self.logger = logger
    
    async def log_request(self, request: Request, call_next):
        """记录请求日志"""
        start_time = time.time()
        
        # 记录请求开始
        self.logger.info(
            f'请求开始: {request.method} {request.url.path}',
            client=request.client.host if request.client else 'unknown'
        )
        
        try:
            response = await call_next(request)
            
            # 记录请求完成
            duration = round((time.time() - start_time) * 1000, 2)
            self.logger.info(
                f'请求完成: {request.method} {request.url.path}',
                status=response.status_code,
                duration=f'{duration}ms'
            )
            
            return response
            
        except Exception as e:
            # 记录请求错误
            duration = round((time.time() - start_time) * 1000, 2)
            self.logger.error(
                f'请求错误: {request.method} {request.url.path}',
                error=str(e),
                duration=f'{duration}ms',
                exc_info=True
            )
            raise
