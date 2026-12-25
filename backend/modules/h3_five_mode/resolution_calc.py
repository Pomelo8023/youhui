# -*- coding: utf-8 -*-
"""
P2-1: 分辨率计算器 + 神经放大/RTX放大设计

面积保持的分辨率计算，自动对齐8/16/32倍数。
"""

import math
from typing import Optional, Tuple, Dict


# 宽高比预设
ASPECT_RATIOS = {
    "source": None,
    "1:1": (1, 1),
    "2:3": (2, 3),
    "3:2": (3, 2),
    "4:3": (4, 3),
    "3:4": (3, 4),
    "16:9": (16, 9),
    "9:16": (9, 16),
    "21:9": (21, 9),
    "9:21": (9, 21),
}

# H3原生分辨率
H3_NATIVE_RESOLUTIONS = {
    "480p": {"width": 832, "height": 480, "label": "480p 原生"},
    "720p": {"width": 1280, "height": 720, "label": "720p"},
    "1080p": {"width": 1920, "height": 1080, "label": "1080p"},
    "square": {"width": 768, "height": 768, "label": "方形 768"},
    "portrait": {"width": 480, "height": 832, "label": "竖屏 480x832"},
}


def calculate_resolution(
    source_width: int,
    source_height: int,
    target_megapixels: float = 0.4,  # 0.4MP ≈ 832x480
    divisor: int = 16,
    aspect: str = "source",
    custom_width: int = 16,
    custom_height: int = 9,
) -> Tuple[int, int]:
    """
    面积保持的分辨率计算器（借鉴JR resolution_scale_calculator）

    Args:
        source_width: 源宽度
        source_height: 源高度
        target_megapixels: 目标百万像素
        divisor: 对齐倍数（8/16/32）
        aspect: 宽高比（source/1:1/16:9/.../custom）
        custom_width: 自定义宽高比宽
        custom_height: 自定义宽高比高

    Returns: (width, height) 已对齐到divisor倍数
    """
    if source_width <= 0 or source_height <= 0:
        raise ValueError("源宽高必须为正数")
    if not 0.001 <= target_megapixels <= 256:
        raise ValueError("目标像素必须在0.001-256MP之间")
    if divisor not in (8, 16, 32):
        raise ValueError("divisor必须是8/16/32")

    # 计算宽高比
    if aspect == "source":
        ratio = source_width / source_height
    elif aspect == "custom":
        if custom_width <= 0 or custom_height <= 0:
            raise ValueError("自定义宽高比必须为正数")
        ratio = custom_width / custom_height
    else:
        pair = ASPECT_RATIOS.get(aspect)
        if pair is None:
            raise ValueError(f"未知宽高比: {aspect}")
        ratio = pair[0] / pair[1]

    # 面积保持计算
    target_pixels = target_megapixels * 1_000_000
    width = math.sqrt(target_pixels * ratio)
    height = target_pixels / width

    # 对齐到divisor倍数
    width = int(round(width / divisor) * divisor)
    height = int(round(height / divisor) * divisor)

    return max(divisor, width), max(divisor, height)


def get_h3_native_resolution(resolution_id: str) -> Optional[Dict]:
    """获取H3原生分辨率"""
    return H3_NATIVE_RESOLUTIONS.get(resolution_id)


def list_native_resolutions() -> list:
    """列出所有原生分辨率"""
    return [{"id": k, **v} for k, v in H3_NATIVE_RESOLUTIONS.items()]


def suggest_upscale_method(
    source_resolution: str,
    target_resolution: str,
    has_rtx: bool = False,
) -> Dict:
    """
    推荐放大方法

    Returns: {method, description, quality, speed}
    """
    methods = {
        "neural_latent": {
            "method": "神经潜空间放大",
            "description": "H3专属潜空间超分，质量最好，需要H3模型",
            "quality": "best",
            "speed": "medium",
        },
        "rtx_video": {
            "method": "RTX视频超分",
            "description": "NVIDIA RTX Video Effects，需要RTX显卡",
            "quality": "good",
            "speed": "fast",
        },
        "ffmpeg_lanczos": {
            "method": "FFmpeg Lanczos",
            "description": "传统插值放大，通用但质量一般",
            "quality": "fair",
            "speed": "fastest",
        },
    }

    # 决策逻辑
    if target_resolution in ("1080p",) and source_resolution in ("480p", "720p"):
        if has_rtx:
            return methods["rtx_video"]
        return methods["neural_latent"]
    elif source_resolution == "480p" and target_resolution == "720p":
        return methods["neural_latent"]
    else:
        return methods["ffmpeg_lanczos"]


def estimate_upscale_time(
    source_frames: int,
    source_resolution: str,
    target_resolution: str,
    method: str = "neural_latent",
) -> float:
    """估算放大耗时（秒）"""
    base_times = {
        "neural_latent": 0.5,  # 每帧0.5秒（480p基准）
        "rtx_video": 0.1,
        "ffmpeg_lanczos": 0.02,
    }
    res_factor = {"480p": 1, "720p": 2.25, "1080p": 5.06}
    base = base_times.get(method, 0.5)
    factor = res_factor.get(target_resolution, 1) / res_factor.get(source_resolution, 1)
    return source_frames * base * factor
