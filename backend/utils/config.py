# -*- coding: utf-8 -*-
"""
柚绘 - 配置兼容层

历史上的坑：项目里同时存在 `utils.config.AppConfig`（早期精简版）和
`core.config.AppConfig`（完整版）。设置页写的是 core 的 config.json，
而生成链路读的是 utils 的配置，导致「改了 ComfyUI 地址不生效」。

现在统一到 core.config 单实例，这里只保留兼容入口，不再自己维护一份。
"""

from typing import Any


def load_config():
    """加载配置（委托 core.config，读取 backend/config.json）"""
    from core.config import load_config as _core_load
    return _core_load()


def get_config():
    """获取全局配置单例（委托 core.config）"""
    from core.config import get_config as _core_get
    return _core_get()


def reload_config():
    """重新加载配置（委托 core.config）"""
    from core.config import reload_config as _core_reload
    return _core_reload()


class AppConfig:
    """兼容旧代码的类型引用，实际构造的是 core.config.AppConfig"""

    def __new__(cls, *args: Any, **kwargs: Any):
        from core.config import AppConfig as CoreAppConfig
        return CoreAppConfig(*args, **kwargs)
