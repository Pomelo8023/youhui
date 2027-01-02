# -*- coding: utf-8 -*-
"""
柚绘 - 健康检查和配置API
"""

from utils.logger import get_logger
logger = get_logger("api.health")


import os
from fastapi import APIRouter
from utils import get_config, get_health_checker

router = APIRouter(tags=["健康检查"])

config = get_config()


@router.get("/health")
async def health_check():
    """健康检查接口"""
    checker = get_health_checker()
    health = checker.get_full_health()
    return {
        "success": True,
        "status": "healthy",
        "version": config.version,
        "timestamp": health["timestamp"],
        "checks": health
    }


@router.get("/config")
async def get_app_config():
    """获取应用配置"""
    return {
        "success": True,
        "config": {
            "app_name": config.app_name,
            "version": config.version,
            "comfyui_url": config.comfyui_url,
            "comfyui_port": config.comfyui_port,
            "output_dir": config.output_dir,
            "temp_dir": config.temp_dir,
            "max_concurrent_tasks": config.max_concurrent_tasks,
            "task_timeout": config.task_timeout,
            "enable_gpu_concurrency": config.enable_gpu_concurrency,
            "log_level": config.log_level,
        }
    }
