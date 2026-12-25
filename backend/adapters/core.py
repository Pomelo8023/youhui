# -*- coding: utf-8 -*-
"""
柚绘 - H3一体化总控台核心常量与生产参数构建
被 control_desk_nodes.py 导入，提供：
- 画面比例、运镜、景别、速度、动作幅度等选项常量
- 调度器映射
- 生产参数构建（分辨率/时长/步数/GPU档位校验与警告）
- 输出文件名前缀构建

参考 LtoJ manga_studio_nodes/core.py 设计，精简到总控台所需范围。
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Tuple, Dict

from h3_frame_math import (
    FPS,
    H3_FRAME_BASE,
    H3_FRAME_STRIDE,
    align_h3_frame_count,
)

# ============================================================
# 基础常量（FPS / H3_FRAME_BASE / H3_FRAME_STRIDE 来自 h3_frame_math 单一来源）
# ============================================================
H3_CANVAS_MULTIPLE = 32
H3_OFFICIAL_REFERENCE_CANVAS_PIXELS = 768 * 1344

DURATION_CHOICES = (5, 10, 15)
STEP_CHOICES = (10, 12, 15, 20)
GPU_CHOICES = ("自动检测GPU", "RTX 4090D 24GB", "RTX 4090D 48GB", "RTX 5090 32GB")

ASPECT_RATIOS: Dict[str, Tuple[int, int]] = {
    "16:9 横屏": (16, 9),
    "9:16 竖屏": (9, 16),
    "1:1 方形": (1, 1),
    "4:3 横屏": (4, 3),
    "3:4 竖屏": (3, 4),
}

RESOLUTION_LEVELS: Dict[str, int] = {
    "360p": 360,
    "480p": 480,
    "720p": 720,
    "1080p": 1080,
}

# 运镜/景别/速度/动作幅度选项（与 h3_five_mode/camera_mapping 保持一致）
SHOT_SIZE_CHOICES = (
    "自动/未指定", "远景", "全景", "中景", "半身",
    "近景", "特写", "由远到近", "由近到远",
)

CAMERA_MOVEMENT_CHOICES = (
    "自动/未指定", "固定机位", "缓慢推近", "快速推近", "缓慢拉远",
    "横向跟拍", "环绕运镜", "摇镜", "俯冲运镜", "升降运镜",
    "手持跟随", "一镜到底",
)

CAMERA_SPEED_CHOICES = (
    "自动/未指定", "缓慢", "正常", "快速", "先慢后快", "先快后慢",
)

MOTION_STRENGTH_CHOICES = (
    "自动/未指定", "轻微", "自然", "明显", "强烈",
)

NATIVE_H3_SCHEDULERS: Dict[str, str] = {
    "官方基准（推荐先测）": "simple",
    "多参考强化（推荐成片）": "beta",
    "稳定对照": "normal",
}

_INVALID_FILENAME_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


# ============================================================
# 数据结构
# ============================================================
@dataclass(frozen=True)
class ProductionProfile:
    """生产参数配置"""
    gpu: str
    duration_seconds: int
    frames: int
    actual_seconds: float
    steps: int
    aspect_ratio: str
    resolution: str
    width: int
    height: int
    ref_image_size: str
    relative_sampling_load: float
    warnings: Tuple[str, ...]

    def render(self) -> str:
        lines = [
            f"GPU：{self.gpu}",
            f"画面比例：{self.aspect_ratio}",
            f"分辨率档位：{self.resolution}",
            f"H3实际画布：{self.width}x{self.height}（宽高已对齐到 {H3_CANVAS_MULTIPLE} 的倍数）",
            f"时长：选择 {self.duration_seconds}s -> {self.frames} 帧 / {self.actual_seconds:.3f}s",
            f"采样：{self.steps} 步",
            f"参考图策略：{self.ref_image_size}",
            f"相对采样规模：{self.relative_sampling_load:.2f}x",
        ]
        lines.extend(f"提示：{msg}" for msg in self.warnings)
        return "\n".join(lines)


# ============================================================
# 辅助函数
# ============================================================
def _align_canvas_dimension(value: float) -> int:
    """对齐到32的倍数"""
    return int(H3_CANVAS_MULTIPLE * round(value / H3_CANVAS_MULTIPLE))


def resolve_h3_dimensions(aspect_ratio: str, resolution: str) -> Tuple[int, int]:
    """将用户面的比例和分辨率转换为H3安全的32px对齐画布"""
    if aspect_ratio not in ASPECT_RATIOS:
        raise ValueError(f"unsupported aspect ratio: {aspect_ratio}")
    if resolution not in RESOLUTION_LEVELS:
        raise ValueError(f"unsupported resolution: {resolution}")

    ratio_width, ratio_height = ASPECT_RATIOS[aspect_ratio]
    requested_short_edge = RESOLUTION_LEVELS[resolution]
    short_edge = _align_canvas_dimension(requested_short_edge)
    if ratio_width >= ratio_height:
        height = short_edge
        width = _align_canvas_dimension(short_edge * ratio_width / ratio_height)
    else:
        width = short_edge
        height = _align_canvas_dimension(short_edge * ratio_height / ratio_width)
    return width, height


def _sanitize_component(value: str) -> str:
    """清理文件名组件"""
    cleaned = _INVALID_FILENAME_CHARS.sub("_", str(value).strip())
    cleaned = re.sub(r"\s+", "_", cleaned)
    return cleaned.strip(". _")


# ============================================================
# 核心函数
# ============================================================
def build_production_profile(
    gpu: str,
    duration_seconds: int,
    steps: int,
    aspect_ratio: str,
    resolution: str,
    ref_image_size: str = "match",
) -> ProductionProfile:
    """
    构建生产参数配置，附带透明的警告信息。

    参数:
        gpu: GPU档位
        duration_seconds: 时长（秒），必须是5/10/15
        steps: 采样步数，必须是10/12/15/20
        aspect_ratio: 画面比例
        resolution: 分辨率档位
        ref_image_size: 参考图策略（match/max）

    返回:
        ProductionProfile
    """
    if gpu not in GPU_CHOICES:
        raise ValueError(f"unsupported gpu profile: {gpu}")
    if duration_seconds not in DURATION_CHOICES:
        raise ValueError("duration must be one of 5, 10 or 15 seconds")
    if steps not in STEP_CHOICES:
        raise ValueError("steps must be one of 10, 12, 15 or 20")
    if aspect_ratio not in ASPECT_RATIOS:
        raise ValueError(f"unsupported aspect ratio: {aspect_ratio}")
    if resolution not in RESOLUTION_LEVELS:
        raise ValueError(f"unsupported resolution: {resolution}")
    if ref_image_size not in {"match", "max"}:
        raise ValueError("ref_image_size must be 'match' or 'max'")

    width, height = resolve_h3_dimensions(aspect_ratio, resolution)
    frames = align_h3_frame_count(duration_seconds)
    actual_seconds = frames / FPS
    baseline = 864 * 480 * 124 * 12
    relative_load = (width * height * frames * steps) / baseline
    warnings = []

    if duration_seconds == 15:
        warnings.append("15 秒位于官方注明训练范围上沿，首轮按实验档处理")
    if steps == 20:
        warnings.append("20 步计算量较高；先比较 15 步是否已经达到目标")
    if ref_image_size == "max":
        warnings.append("max 会让高分辨率参考图 token 贯穿每一步，可能显著变慢")
    if width * height > H3_OFFICIAL_REFERENCE_CANVAS_PIXELS:
        warnings.append(
            "当前画布超过 H3 官方 768x1344 参考画布像素量；建议先生成 480p/720p，再后期超分"
        )
    elif resolution == "720p":
        warnings.append("720p 属于高负载生产档，建议先用相同种子的 480p 确认镜头")

    if gpu == "自动检测GPU":
        warnings.append("实际显卡与主模型精度将由 H3 GPU加速加载器在执行时检测")
    elif gpu == "RTX 4090D 24GB":
        if resolution in {"720p", "1080p"}:
            warnings.append("4090D 24GB 直接生成 720p/1080p 风险很高，建议先生成 480p 再超分")
        if duration_seconds >= 10 and width * height > 608 * 352:
            warnings.append("4090D 24GB 的 10/15 秒首测建议先用 360p，确认稳定后再提高画布")
    elif gpu == "RTX 4090D 48GB":
        if duration_seconds == 15 and width * height > 736 * 416:
            warnings.append("4090D 48GB 的 15 秒首测建议先用 736x416 或更低档")
    elif gpu == "RTX 5090 32GB":
        if duration_seconds == 10 and width * height > 736 * 416:
            warnings.append("5090 32GB 的 10 秒首测建议先用 736x416 或更低档")
        if duration_seconds == 15 and width * height > 608 * 352:
            warnings.append("5090 32GB 的 15 秒首测建议先用 608x352")

    if duration_seconds == 15 and steps == 20:
        warnings.append("15 秒 + 20 步属于最高负载组合，不能作为开箱默认值")

    return ProductionProfile(
        gpu=gpu,
        duration_seconds=duration_seconds,
        frames=frames,
        actual_seconds=actual_seconds,
        steps=steps,
        aspect_ratio=aspect_ratio,
        resolution=resolution,
        width=width,
        height=height,
        ref_image_size=ref_image_size,
        relative_sampling_load=round(relative_load, 2),
        warnings=tuple(warnings),
    )


def build_output_prefix(
    project: str,
    episode: int,
    scene: int,
    shot: int,
    take: int,
    duration_seconds,
    steps: int,
) -> str:
    """
    构建稳定的、Windows/Linux安全的输出文件前缀。

    格式: Pomelo/{project}/E{ep}_S{scene}_SH{shot}_T{take}_{dur}s_{steps}step
    """
    if min(episode, scene, shot, take) < 1:
        raise ValueError("episode, scene, shot and take must be positive")
    project_name = _sanitize_component(project) or "未命名项目"
    return (
        f"Pomelo/{project_name}/"
        f"E{episode:03d}_S{scene:03d}_SH{shot:04d}_T{take:02d}_"
        f"{duration_seconds}s_{steps}step"
    )
