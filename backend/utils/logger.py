# -*- coding: utf-8 -*-
"""
柚绘 - 结构化日志模块（兼容出口）

统一实现位于 core.logger，这里只做重导出，避免 utils.logger 与 core.logger
两套实现分别初始化 handler、重复写日志。
"""

from core.logger import PomeloLogger, RequestLogger, get_logger

__all__ = ["PomeloLogger", "RequestLogger", "get_logger"]
