# -*- coding: utf-8 -*-
"""
柚绘 - 工作流自动适配器
核心方法论：先看环境有什么，再选能跑的工作流
不是代码写什么就装什么，而是环境有什么就用什么
"""
import logging
import requests
from typing import Dict, List, Optional

logger = logging.getLogger(__name__)

COMFYUI_URL = "http://127.0.0.1:8188"


def _base_url() -> str:
    """ComfyUI 地址以自动发现的结果为准，常量只当兜底"""
    try:
        from utils import get_config

        url = (getattr(get_config(), "comfyui_url", "") or "").strip()
        if url:
            return url.rstrip("/")
    except Exception:  # noqa: BLE001 - 配置读不到就用默认
        pass
    return COMFYUI_URL

# 模板优先级（从最快到最基础）
TEMPLATE_PRIORITY = [
    "minimax-h3/t2va/minimax_h3_t2va_turbo_v4",      # 最快：4步+Turbo LoRA
    "minimax-h3/t2va/minimax_h3_t2va_zhuju_v3",      # 加速：SageAttention
    "minimax-h3/t2va/minimax_h3_t2va_standard",      # 基础：什么插件都不用
]

# 每个模板需要的额外节点（非必需的标准节点）
TEMPLATE_REQUIRED_NODES = {
    "minimax-h3/t2va/minimax_h3_t2va_turbo_v4": ["PatchSageAttentionKj"],
    "minimax-h3/t2va/minimax_h3_t2va_zhuju_v3": ["PatchSageAttentionKj", "easy clearCacheAll"],
    "minimax-h3/t2va/minimax_h3_t2va_standard": [],
}


def get_available_nodes() -> set:
    """获取 ComfyUI 所有可用节点"""
    try:
        r = requests.get(f"{_base_url()}/object_info", timeout=5)
        if r.status_code == 200:
            data = r.json()
            if isinstance(data, dict):
                return set(data.keys())
    except Exception as exc:  # noqa: BLE001 - 连不上就按"没有额外节点"处理
        logger.debug("读取 ComfyUI 节点列表失败: %s", exc)
    return set()


def get_vram_gb() -> float:
    """获取显存大小（GB）"""
    try:
        r = requests.get(f"{_base_url()}/system_stats", timeout=3)
        if r.status_code == 200:
            data = r.json()
            devices = data.get("devices", []) if isinstance(data, dict) else []
            if devices:
                vram = devices[0].get("vram_total", 0) or 0
                return vram / (1024 ** 3)
    except Exception as exc:  # noqa: BLE001
        logger.debug("读取显存信息失败: %s", exc)
    return 0.0


def is_low_vram() -> bool:
    """是否是低显存（< 10GB）"""
    vram = get_vram_gb()
    return 0 < vram < 10


def check_template_compatible(template_path: str, available_nodes: set) -> bool:
    """检查模板是否能在当前环境跑"""
    required = TEMPLATE_REQUIRED_NODES.get(template_path, [])
    for node in required:
        if node not in available_nodes:
            return False
    return True


def auto_select_template() -> str:
    """
    自动选择能跑的工作流
    优先级从高到低，选第一个能跑的
    低显存自动降级
    """
    available = get_available_nodes()

    if not available:
        logger.warning("ComfyUI 不在线，返回基础模板")
        return TEMPLATE_PRIORITY[-1]

    # 低显存检测：< 10GB 跳过 turbo_v4（Turbo LoRA 吃显存）
    low_vram = is_low_vram()
    if low_vram:
        logger.info("低显存检测：跳过 turbo_v4，使用基础模板")
        priority = [t for t in TEMPLATE_PRIORITY if "turbo_v4" not in t]
    else:
        priority = TEMPLATE_PRIORITY

    for template in priority:
        if check_template_compatible(template, available):
            logger.info(f"自动选择模板: {template}")
            return template

    logger.warning("所有模板都缺节点，返回最基础的 standard")
    return TEMPLATE_PRIORITY[-1]


if __name__ == "__main__":
    print("自动选择模板:", auto_select_template())
