# -*- coding: utf-8 -*-
"""ComfyUI 启停（保留旧接口，实现交给 comfyui_discovery）

以前这个模块在 import 时就把 comfyui_url / comfyui_path 定格成模块常量，
用户在设置里改了地址，这里还在用旧的；get_comfyui_status 里还有一处
对 requests 响应调 model_dump_json() 的错，异常被吞掉、状态永远是空的。
现在统一从 discovery 现取现用。
"""

from typing import Dict, Tuple

from utils import comfyui_discovery as discovery
from utils.logger import get_logger

logger = get_logger("comfyui-manager")


def is_comfyui_running(timeout: float = 3.0) -> bool:
    """ComfyUI 是否在线（以 /system_stats 为准）"""
    return bool(discovery.get_status().get("online"))


def get_comfyui_status() -> Dict:
    """状态汇总（url / path / 版本 / 显存 / 队列）"""
    return discovery.get_status()


def start_comfyui() -> Tuple[bool, str]:
    """启动 ComfyUI 并等它就绪（最多 180 秒）"""
    result = discovery.start_comfyui()
    return bool(result.get("success")), result.get("message", "")


def stop_comfyui() -> bool:
    """停止由本服务拉起来的 ComfyUI（外部启动的不管，避免误杀）"""
    proc = getattr(discovery, "_PROCESS", None)
    if proc is None:
        logger.info("ComfyUI 不是由柚绘启动的，跳过停止")
        return True
    try:
        proc.terminate()
        return True
    except Exception as e:  # noqa: BLE001
        logger.error(f"停止 ComfyUI 失败: {e}")
        return False


def ensure_comfyui_running() -> Tuple[bool, str]:
    """确保 ComfyUI 在跑：先自动找，找不到再尝试启动"""
    status = discovery.get_status()
    if status.get("online"):
        return True, f"ComfyUI 已在线（{status.get('url')}）"

    found = discovery.discover(deep=True)
    if found.get("found"):
        return True, f"已自动连接 ComfyUI（{found.get('url')}）"

    if found.get("path"):
        logger.info(f"找到 ComfyUI 目录但未启动，尝试拉起: {found['path']}")
        result = discovery.start_comfyui(found["path"])
        if result.get("success"):
            return True, result.get("message", "ComfyUI 已启动")
        return False, result.get("message", "启动失败")

    return False, found.get("hint") or "没找到 ComfyUI"


def start_in_background(install_path: str = "") -> None:
    """不阻塞事件循环的启动入口"""
    discovery.start_in_background(install_path)
