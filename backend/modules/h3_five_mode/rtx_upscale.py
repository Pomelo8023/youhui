# -*- coding: utf-8 -*-
"""
P2-1: RTX视频超分模块

NVIDIA RTX Video Super Resolution 的本地封装。
支持RTX 20/30/40系显卡，通过FFmpeg的vulkan滤镜调用。
也提供传统Real-ESRGAN作为回退方案。
"""

import os
import logging
import subprocess
from dataclasses import dataclass, field
from typing import Dict, Optional, List, Tuple

logger = logging.getLogger(__name__)


# ============================================================
# RTX超分配置
# ============================================================

RTX_QUALITY_LEVELS = {
    1: {"name": "性能", "scale": 2, "description": "最快，质量一般"},
    2: {"name": "均衡", "scale": 2, "description": "速度质量平衡"},
    3: {"name": "质量", "scale": 2, "description": "较慢，质量好"},
    4: {"name": "无损", "scale": 2, "description": "最慢，最高质量"},
}

UPSCALE_METHODS = {
    "rtx": {
        "name": "RTX Video Super Resolution",
        "requires_nvidia": True,
        "supported_gpus": ["RTX 20", "RTX 30", "RTX 40", "RTX 50"],
        "max_scale": 4,
        "description": "NVIDIA硬件加速超分，速度最快",
    },
    "real_esrgan": {
        "name": "Real-ESRGAN",
        "requires_nvidia": False,
        "max_scale": 4,
        "description": "通用AI超分，质量好，速度中等",
    },
    "anime4k": {
        "name": "Anime4K",
        "requires_nvidia": False,
        "max_scale": 2,
        "description": "动漫专用超分，极快",
    },
    "bicubic": {
        "name": "Bicubic",
        "requires_nvidia": False,
        "max_scale": 4,
        "description": "传统插值，最快，质量一般",
    },
}


@dataclass
class UpscaleConfig:
    """超分配置"""
    input_path: str
    output_path: str
    method: str = "rtx"  # rtx / real_esrgan / anime4k / bicubic
    scale_factor: float = 2.0
    rtx_quality: int = 3  # 1-4
    target_width: int = 0  # 0=按scale计算
    target_height: int = 0
    keep_audio: bool = True
    hw_accel: bool = True
    extra_args: Dict = field(default_factory=dict)


@dataclass
class UpscaleResult:
    """超分结果"""
    success: bool
    output_path: str = ""
    method: str = ""
    source_resolution: Tuple[int, int] = (0, 0)
    target_resolution: Tuple[int, int] = (0, 0)
    duration_seconds: float = 0.0
    file_size: int = 0
    error: str = ""
    command: str = ""


# ============================================================
# GPU检测
# ============================================================

def detect_nvidia_gpu() -> Dict:
    """检测NVIDIA GPU信息"""
    result = {
        "has_nvidia": False,
        "gpu_name": "",
        "vram_gb": 0,
        "driver_version": "",
        "supports_rtx": False,
    }
    try:
        proc = subprocess.run(
            ["nvidia-smi", "--query-gpu=name,memory.total,driver_version",
             "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=10,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            parts = proc.stdout.strip().split(",")
            result["has_nvidia"] = True
            result["gpu_name"] = parts[0].strip()
            result["vram_gb"] = int(parts[1].strip()) // 1024
            result["driver_version"] = parts[2].strip()
            result["supports_rtx"] = "RTX" in result["gpu_name"]
    except Exception as e:
        logger.debug(f"GPU检测失败: {e}")
    return result


def check_rtx_available() -> bool:
    """检查RTX超分是否可用"""
    gpu = detect_nvidia_gpu()
    return gpu["supports_rtx"] and gpu["vram_gb"] >= 4


# ============================================================
# 命令构建
# ============================================================

def build_rtx_upscale_command(config: UpscaleConfig, ffmpeg_path: str = "ffmpeg") -> str:
    """构建RTX超分FFmpeg命令"""
    parts = [ffmpeg_path, "-y"]

    if config.hw_accel:
        parts.extend(["-hwaccel", "cuda"])

    parts.extend(["-i", f'"{config.input_path}"'])

    # RTX超分滤镜
    quality = config.rtx_quality
    vf = f"scale_npp={config.target_width}:{config.target_height}:interp_algo=lanczos" if config.target_width else f"scale_npp=w=iw*{config.scale_factor}:h=ih*{config.scale_factor}:interp_algo=lanczos"

    # 实际RTX VSR通过vulkan调用
    if config.method == "rtx":
        vf = f"vulkan=rtx={quality}"

    parts.extend(["-vf", f'"{vf}"'])
    parts.extend(["-c:v", "libx264", "-preset", "slow", "-crf", "18"])

    if config.keep_audio:
        parts.extend(["-c:a", "copy"])
    else:
        parts.append("-an")

    parts.append(f'"{config.output_path}"')
    return " ".join(parts)


def build_esrgan_upscale_command(config: UpscaleConfig) -> str:
    """构建Real-ESRGAN命令"""
    # Real-ESRGAN通常用Python推理
    scale = int(config.scale_factor)
    return (
        f'python -m realesrgan '
        f'-i "{config.input_path}" '
        f'-o "{config.output_path}" '
        f'-s {scale} '
        f'--model_name RealESRGAN_x{scale}.pth'
    )


def build_bicubic_upscale_command(config: UpscaleConfig, ffmpeg_path: str = "ffmpeg") -> str:
    """构建Bicubic放大命令"""
    if config.target_width:
        scale_filter = f"scale={config.target_width}:{config.target_height}:flags=lanczos"
    else:
        scale_filter = f"scale=iw*{config.scale_factor}:ih*{config.scale_factor}:flags=lanczos"
    return (
        f'{ffmpeg_path} -y -i "{config.input_path}" '
        f'-vf "{scale_filter}" '
        f'-c:v libx264 -preset medium -crf 20 '
        f'{"-c:a copy" if config.keep_audio else "-an"} '
        f'"{config.output_path}"'
    )


# ============================================================
# 执行超分
# ============================================================

def execute_upscale(config: UpscaleConfig, ffmpeg_path: str = "ffmpeg") -> UpscaleResult:
    """执行视频超分"""
    result = UpscaleResult(success=False, method=config.method, output_path=config.output_path)

    if not os.path.exists(config.input_path):
        result.error = f"输入文件不存在: {config.input_path}"
        return result

    # 自动选择方法
    if config.method == "rtx" and not check_rtx_available():
        logger.warning("RTX不可用，回退到Real-ESRGAN")
        config.method = "real_esrgan"
        result.method = "real_esrgan"

    # 构建命令
    if config.method == "rtx":
        cmd = build_rtx_upscale_command(config, ffmpeg_path)
    elif config.method == "real_esrgan":
        cmd = build_esrgan_upscale_command(config)
    else:
        cmd = build_bicubic_upscale_command(config, ffmpeg_path)

    result.command = cmd

    try:
        import shlex
        proc = subprocess.run(shlex.split(cmd), capture_output=True, text=True, timeout=600)
        if proc.returncode != 0:
            result.error = proc.stderr[-500:] if proc.stderr else "未知错误"
            return result

        result.success = True
        if os.path.exists(config.output_path):
            result.file_size = os.path.getsize(config.output_path)

    except subprocess.TimeoutExpired:
        result.error = "超分超时（>600秒）"
    except Exception as e:
        result.error = str(e)

    return result


# ============================================================
# 工具函数
# ============================================================

def list_upscale_methods() -> List[Dict]:
    """列出所有超分方法"""
    gpu = detect_nvidia_gpu()
    methods = []
    for mid, m in UPSCALE_METHODS.items():
        available = True
        if m["requires_nvidia"] and not gpu["supports_rtx"]:
            available = False
        methods.append({
            "id": mid,
            **m,
            "available": available,
        })
    return methods


def estimate_upscale_time(
    duration_sec: float,
    source_width: int,
    method: str = "rtx",
) -> float:
    """估算超分时间（秒）"""
    # 基准：480p视频，各方法的处理倍率
    factors = {
        "rtx": 0.3,        # 硬件加速，0.3x实时
        "real_esrgan": 3.0,  # AI推理，3x实时
        "anime4k": 0.5,
        "bicubic": 0.1,
    }
    # 分辨率因子（相对480p）
    size_factor = (source_width / 832) ** 1.5
    return round(duration_sec * factors.get(method, 1.0) * size_factor, 1)


def recommend_method(gpu_info: Dict, source_resolution: Tuple[int, int]) -> str:
    """根据GPU和分辨率推荐超分方法"""
    if gpu_info.get("supports_rtx") and gpu_info.get("vram_gb", 0) >= 6:
        return "rtx"
    elif source_resolution[0] <= 832:
        return "real_esrgan"
    else:
        return "bicubic"
