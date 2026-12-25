# -*- coding: utf-8 -*-
"""
P1-3: H3神经潜空间放大

在latent空间做超分，比传统像素级放大质量好、速度快。
核心逻辑：放大因子计算、潜空间维度转换、放大参数配置。
实际放大需要ComfyUI节点执行，这里提供参数计算和配置生成。
"""

import math
import logging
from dataclasses import dataclass, field
from typing import Dict, Optional, Tuple, List

logger = logging.getLogger(__name__)


# ============================================================
# H3潜空间参数
# ============================================================

# H3 VAE压缩比
H3_VAE_SPATIAL_COMPRESSION = 8  # 空间压缩比 8x
H3_VAE_TEMPORAL_COMPRESSION = 4  # 时间压缩比 4x（帧）

# 潜空间通道数
H3_LATENT_CHANNELS = 16

# 支持的放大因子
UPSCALE_FACTORS = (1.5, 2.0, 3.0, 4.0)


@dataclass
class LatentUpscaleConfig:
    """潜空间放大配置"""
    source_width: int
    source_height: int
    source_frames: int
    scale_factor: float = 2.0
    method: str = "neural"  # neural / bicubic / nearest
    denoise_strength: float = 0.3  # 重采样去噪强度 0-1
    steps: int = 12  # 放大采样步数
    cfg: float = 1.0  # 放大CFG
    preserve_details: bool = True
    target_width: int = 0
    target_height: int = 0
    target_frames: int = 0


@dataclass
class UpscaleResult:
    """放大结果参数"""
    source_resolution: Tuple[int, int]
    target_resolution: Tuple[int, int]
    source_latent_shape: Tuple[int, int, int]  # (frames, height, width) in latent
    target_latent_shape: Tuple[int, int, int]
    scale_factor: float
    estimated_vram_gb: float
    estimated_time_seconds: float
    method: str
    config: Dict


# ============================================================
# 核心计算
# ============================================================

def calculate_latent_shape(width: int, height: int, frames: int) -> Tuple[int, int, int]:
    """
    计算像素空间对应的潜空间维度

    Returns: (latent_frames, latent_height, latent_width)
    """
    latent_w = math.ceil(width / H3_VAE_SPATIAL_COMPRESSION)
    latent_h = math.ceil(height / H3_VAE_SPATIAL_COMPRESSION)
    latent_f = math.ceil(frames / H3_VAE_TEMPORAL_COMPRESSION)
    return (latent_f, latent_h, latent_w)


def calculate_upscale(config: LatentUpscaleConfig) -> UpscaleResult:
    """
    计算潜空间放大参数

    Args:
        config: 放大配置

    Returns:
        UpscaleResult 包含所有计算结果
    """
    # 目标分辨率
    if config.target_width == 0 or config.target_height == 0:
        config.target_width = int(config.source_width * config.scale_factor)
        config.target_height = int(config.source_height * config.scale_factor)

    # 对齐到8的倍数（VAE要求）
    config.target_width = _align_to(config.target_width, 8)
    config.target_height = _align_to(config.target_height, 8)
    config.target_frames = config.source_frames  # 帧数不变（空间放大）

    # 潜空间维度
    src_latent = calculate_latent_shape(
        config.source_width, config.source_height, config.source_frames
    )
    tgt_latent = calculate_latent_shape(
        config.target_width, config.target_height, config.target_frames
    )

    # 实际放大因子
    actual_factor = config.target_width / config.source_width

    # 显存估算（基于潜空间大小）
    latent_pixels = tgt_latent[0] * tgt_latent[1] * tgt_latent[2] * H3_LATENT_CHANNELS
    # 粗略估算：每百万潜空间元素约0.8GB（FP16）
    estimated_vram = round(latent_pixels / 1_000_000 * 0.8 + 4.0, 1)  # +4GB基础

    # 时间估算（基于步数和潜空间大小）
    base_time_per_step = 0.3  # 秒/步（480p基准）
    size_factor = (tgt_latent[1] * tgt_latent[2]) / (60 * 832 / 64)  # 相对480p
    estimated_time = round(config.steps * base_time_per_step * size_factor, 1)

    return UpscaleResult(
        source_resolution=(config.source_width, config.source_height),
        target_resolution=(config.target_width, config.target_height),
        source_latent_shape=src_latent,
        target_latent_shape=tgt_latent,
        scale_factor=round(actual_factor, 2),
        estimated_vram_gb=estimated_vram,
        estimated_time_seconds=estimated_time,
        method=config.method,
        config={
            "denoise_strength": config.denoise_strength,
            "steps": config.steps,
            "cfg": config.cfg,
            "preserve_details": config.preserve_details,
            "method": config.method,
        },
    )


def suggest_upscale_config(
    source_width: int,
    source_height: int,
    source_frames: int,
    target_resolution: str = "720p",
    vram_gb: float = 12.0,
) -> LatentUpscaleConfig:
    """
    根据源分辨率和显存，推荐最优放大配置

    Args:
        source_width: 源宽度
        source_height: 源高度
        source_frames: 源帧数
        target_resolution: 目标分辨率（720p/1080p/custom）
        vram_gb: 可用显存
    """
    targets = {
        "720p": (1280, 720),
        "1080p": (1920, 1080),
        "480p": (832, 480),
    }

    target_w, target_h = targets.get(target_resolution, (1280, 720))
    scale_factor = target_w / source_width

    # 根据显存调整参数
    if vram_gb < 8:
        steps = 8
        denoise = 0.2
        method = "bicubic"  # 低显存用传统放大
    elif vram_gb < 16:
        steps = 12
        denoise = 0.3
        method = "neural"
    else:
        steps = 20
        denoise = 0.35
        method = "neural"

    return LatentUpscaleConfig(
        source_width=source_width,
        source_height=source_height,
        source_frames=source_frames,
        scale_factor=scale_factor,
        method=method,
        denoise_strength=denoise,
        steps=steps,
        target_width=target_w,
        target_height=target_h,
    )


def build_upscale_workflow_params(result: UpscaleResult) -> Dict:
    """
    构建ComfyUI工作流节点参数

    Returns:
        可以直接传入工作流节点的参数字典
    """
    return {
        "upscale_method": result.method,
        "scale_by": result.scale_factor,
        "width": result.target_resolution[0],
        "height": result.target_resolution[1],
        "denoise": result.config["denoise_strength"],
        "steps": result.config["steps"],
        "cfg": result.config["cfg"],
        "preserve_details": result.config["preserve_details"],
        "latent_channels": H3_LATENT_CHANNELS,
        "vae_compression": {
            "spatial": H3_VAE_SPATIAL_COMPRESSION,
            "temporal": H3_VAE_TEMPORAL_COMPRESSION,
        },
        "source_latent_shape": {
            "frames": result.source_latent_shape[0],
            "height": result.source_latent_shape[1],
            "width": result.source_latent_shape[2],
        },
        "target_latent_shape": {
            "frames": result.target_latent_shape[0],
            "height": result.target_latent_shape[1],
            "width": result.target_latent_shape[2],
        },
    }


# ============================================================
# 放大方案对比
# ============================================================

def compare_upscale_methods(
    source_width: int,
    source_height: int,
    source_frames: int,
    target_width: int,
    target_height: int,
) -> List[Dict]:
    """
    对比三种放大方法

    Returns:
        [{"method": "neural", "vram": x, "time": y, "quality": "best"}, ...]
    """
    results = []
    for method in ("neural", "bicubic", "nearest"):
        config = LatentUpscaleConfig(
            source_width=source_width,
            source_height=source_height,
            source_frames=source_frames,
            method=method,
            target_width=target_width,
            target_height=target_height,
            steps=12 if method == "neural" else 0,
        )
        result = calculate_upscale(config)
        quality = {"neural": "best", "bicubic": "good", "nearest": "fast"}[method]
        results.append({
            "method": method,
            "method_label": {"neural": "神经潜空间", "bicubic": "Bicubic", "nearest": "最近邻"}[method],
            "vram_gb": result.estimated_vram_gb,
            "time_seconds": result.estimated_time_seconds if method == "neural" else 2.0,
            "quality": quality,
            "target_resolution": result.target_resolution,
        })
    return results


# ============================================================
# 工具函数
# ============================================================

def _align_to(value: int, divisor: int) -> int:
    """对齐到divisor的倍数"""
    return int(math.ceil(value / divisor) * divisor)


def list_supported_factors() -> List[float]:
    return list(UPSCALE_FACTORS)


def get_vram_requirement(target_width: int, target_height: int, frames: int) -> float:
    """获取目标分辨率的显存需求"""
    latent = calculate_latent_shape(target_width, target_height, frames)
    latent_pixels = latent[0] * latent[1] * latent[2] * H3_LATENT_CHANNELS
    return round(latent_pixels / 1_000_000 * 0.8 + 4.0, 1)
