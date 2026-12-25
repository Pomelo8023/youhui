# -*- coding: utf-8 -*-
"""
纯逻辑模块：不依赖 ComfyUI、torch 或项目内部基础设施，可独立单元测试。
柚绘 - H3续镜与帧选择模块

包含：
1. 高运动续镜提示词构建（7种高速运动类型 + 7种运镜路径 + 4种节奏 + 4种连续性锁定）
2. 帧选择策略（5种选帧模式 + 4种搜索区域 + 多目标帧评分）

参考 LtoJ manga_studio_nodes/core.py 设计。
"""

import logging
import math
from dataclasses import dataclass
from typing import Sequence, Tuple, List, Dict, Any, Optional

from h3_frame_math import (
    FPS,
    H3_FRAME_BASE,
    H3_FRAME_STRIDE,
    align_h3_frame_count,
)

logger = logging.getLogger(__name__)


# ============================================================
# 高运动续镜常量
# ============================================================
HIGH_MOTION_TYPES: Tuple[str, ...] = (
    "高速追逐（推荐）",
    "空中穿梭",
    "御剑追击",
    "瞬移交锋",
    "高速逃亡",
    "载具竞速",
    "自定义",
)

HIGH_MOTION_CAMERA_PATHS: Tuple[str, ...] = (
    "高速自由运镜（推荐）",
    "保持上一镜头运镜",
    "追逐位移",
    "俯冲与抬升",
    "环绕换位",
    "横向穿越",
    "穿障碍转场",
)

HIGH_MOTION_RHYTHMS: Tuple[str, ...] = (
    "爆发—短暂清晰—再加速（推荐）",
    "持续高速",
    "逐步加速",
    "先快后慢",
)

HIGH_MOTION_CONTINUITY: Tuple[str, ...] = (
    "身份、场景和方向强锁定（推荐）",
    "身份与服装强锁定",
    "场景与运动方向强锁定",
    "适度连续，允许镜头换位",
)

CONTINUATION_DURATION_MODES: Tuple[str, ...] = (
    "瞬间切镜（0.1秒）",
    "瞬发冲击（0.3秒）",
    "快速运镜（0.8秒）",
    "短镜头（1.5秒）",
    "标准续镜（3秒）",
    "完整动作（5秒）",
    "长镜头（10秒）",
    "自定义（0.1-10秒）",
)

CONTINUATION_DURATION_SECONDS: Dict[str, float] = {
    "瞬间切镜（0.1秒）": 0.1,
    "瞬发冲击（0.3秒）": 0.3,
    "快速运镜（0.8秒）": 0.8,
    "短镜头（1.5秒）": 1.5,
    "标准续镜（3秒）": 3.0,
    "完整动作（5秒）": 5.0,
    "长镜头（10秒）": 10.0,
}


# ============================================================
# 帧选择常量
# ============================================================
FRAME_SELECTION_MODES: Tuple[str, ...] = (
    "自动：最适合续动作（推荐）",
    "自动：最稳定帧",
    "自动：最接近原始尾帧",
    "自动：清晰度最佳（推荐）",
    "手动：使用候选序号",
)

FRAME_SEARCH_REGIONS: Tuple[str, ...] = (
    "结尾2秒（推荐）",
    "结尾1秒",
    "最后25%",
    "全片",
)

FRAME_SEARCH_RANGES: Dict[str, float] = {
    "结尾2秒（推荐）": 2.0,
    "结尾1秒": 1.0,
    "最后25%": 0.25,  # 比例
    "全片": 1.0,       # 比例
}


# ============================================================
# 数据结构
# ============================================================
@dataclass(frozen=True)
class ContinuationResult:
    """续镜提示词构建结果"""
    prompt: str
    report: str
    motion_type: str
    camera_path: str
    motion_rhythm: str
    continuity_lock: str
    duration_mode: str
    requested_seconds: float
    frame_count: int
    actual_seconds: float
    delivery_frames: int
    delivery_seconds: float


@dataclass(frozen=True)
class FrameSelectionResult:
    """帧选择结果"""
    position: int           # 候选列表中的位置（0-based）
    frame_index: int        # 原始视频中的帧序号
    selection_mode: str
    scores: Dict[str, float]  # 各项评分


# ============================================================
# 高运动续镜
# ============================================================
def resolve_continuation_duration(
    duration_mode: str,
    custom_duration_seconds: float = 0.8,
) -> Tuple[float, int, float, int, float]:
    """
    将续镜时长请求解析到H3的17k+5帧网格。

    返回: (requested_seconds, frame_count, actual_seconds, delivery_frames, delivery_seconds)
    """
    mode = str(duration_mode)
    if mode not in CONTINUATION_DURATION_MODES:
        raise ValueError(f"不支持的续镜时长模式：{mode}")
    if mode == "自定义（0.1-10秒）":
        requested_seconds = float(custom_duration_seconds)
    else:
        requested_seconds = CONTINUATION_DURATION_SECONDS[mode]
    if not math.isfinite(requested_seconds) or not 0.1 <= requested_seconds <= 10.0:
        raise ValueError("自定义续镜时长必须位于0.1到10秒之间")
    frame_count = align_h3_frame_count(requested_seconds)
    actual_seconds = frame_count / FPS
    delivery_frames = max(1, math.ceil(requested_seconds * FPS))
    delivery_seconds = delivery_frames / FPS
    return requested_seconds, frame_count, actual_seconds, delivery_frames, delivery_seconds


def build_high_motion_continuation_prompt(
    *,
    next_action: str,
    motion_type: str = HIGH_MOTION_TYPES[0],
    camera_path: str = HIGH_MOTION_CAMERA_PATHS[0],
    motion_rhythm: str = HIGH_MOTION_RHYTHMS[0],
    continuity_lock: str = HIGH_MOTION_CONTINUITY[0],
    sound_direction: str = "",
    custom_prompt: str = "",
    duration_mode: str = "快速运镜（0.8秒）",
    custom_duration_seconds: float = 0.8,
) -> ContinuationResult:
    """
    构建高运动续镜提示词。

    从上一镜头的真实尾帧无缝继续，特别适合追逐、打斗、飞行等高速场景。

    参数:
        next_action: 下一段动作描述
        motion_type: 高速运动类型
        camera_path: 高速运镜路径
        motion_rhythm: 速度节奏
        continuity_lock: 连续性锁定策略
        sound_direction: 声音方向（可空）
        custom_prompt: 自由补充（可空）
        duration_mode: 续镜时长模式
        custom_duration_seconds: 自定义时长（仅duration_mode为自定义时生效）

    返回:
        ContinuationResult
    """
    if motion_type not in HIGH_MOTION_TYPES:
        raise ValueError(f"不支持的高速运动类型：{motion_type}")
    if camera_path not in HIGH_MOTION_CAMERA_PATHS:
        raise ValueError(f"不支持的高速运镜路径：{camera_path}")
    if motion_rhythm not in HIGH_MOTION_RHYTHMS:
        raise ValueError(f"不支持的速度节奏：{motion_rhythm}")
    if continuity_lock not in HIGH_MOTION_CONTINUITY:
        raise ValueError(f"不支持的连续性策略：{continuity_lock}")

    requested_seconds, frame_count, actual_seconds, delivery_frames, delivery_seconds = (
        resolve_continuation_duration(duration_mode, custom_duration_seconds)
    )

    action = str(next_action or "").strip()
    custom = str(custom_prompt or "").strip()
    sound = str(sound_direction or "").strip()
    if not action and not custom:
        raise ValueError("请填写下一段动作，或提供自定义续镜提示词")

    sections = [
        "以输入首帧作为上一镜头的真实承接帧，从该帧的构图、人物姿态、运动朝向、惯性和摄影机空间位置无缝继续；不得重新开场。",
        (
            f"【续镜时间】{duration_mode}；核心动作和运镜必须从00:00.000开始，并在"
            f"00:{requested_seconds:06.3f}前完成。H3按24fps生成{frame_count}帧，实际片段约"
            f"{actual_seconds:.3f}秒；输出前裁切为{delivery_frames}帧、约{delivery_seconds:.3f}秒。"
            "对齐后多出的帧只用于生成余量，不得重复动作、延长停顿或增加第二个镜头。"
        ),
        f"【高速运动类型】{motion_type}",
        f"【下一段动作】{action}" if action else "",
        f"【高速运镜路径】{camera_path}",
        f"【速度节奏】{motion_rhythm}",
        f"【连续性锁定】{continuity_lock}",
        (
            "【画面质量】全程保持主体可识别和运动轨迹清晰；关键动作瞬间保留可辨识姿态；"
            "背景视差、景深、光影和运动模糊符合真实空间速度。高速不等于无目的甩镜或剧烈抖动。"
        ),
        (
            "【禁止】身份漂移、服装突变、运动方向反转、无因瞬移、跳帧、冻结、肢体复制、"
            "背景突然切换、镜头穿模、字幕和水印。"
        ),
        f"【声音】{sound}" if sound else "",
        f"【自由补充】{custom}" if custom else "",
    ]
    prompt = "\n".join(section for section in sections if section)

    report = "\n".join([
        "高运动续镜提示词：完成",
        "首帧来源：上一段视频抽取的真实帧",
        f"运动类型：{motion_type}",
        f"运镜路径：{camera_path}",
        f"速度节奏：{motion_rhythm}",
        f"连续性：{continuity_lock}",
        f"续镜时长模式：{duration_mode}",
        f"目标动作时间：{requested_seconds:.3f}秒",
        f"H3内部生成：{frame_count}帧 / {actual_seconds:.3f}秒",
        f"裁切后交付：{delivery_frames}帧 / {delivery_seconds:.3f}秒",
    ])

    return ContinuationResult(
        prompt=prompt,
        report=report,
        motion_type=motion_type,
        camera_path=camera_path,
        motion_rhythm=motion_rhythm,
        continuity_lock=continuity_lock,
        duration_mode=duration_mode,
        requested_seconds=requested_seconds,
        frame_count=frame_count,
        actual_seconds=actual_seconds,
        delivery_frames=delivery_frames,
        delivery_seconds=delivery_seconds,
    )


# ============================================================
# 帧选择策略
# ============================================================
def get_search_frame_range(
    total_frames: int,
    search_region: str = "结尾2秒（推荐）",
    fps: int = 24,
) -> Tuple[int, int]:
    """
    根据搜索区域计算帧搜索范围（start, end），end不包含。

    参数:
        total_frames: 视频总帧数
        search_region: 搜索区域
        fps: 帧率

    返回:
        (start_frame, end_frame)
    """
    if search_region not in FRAME_SEARCH_REGIONS:
        raise ValueError(f"不支持的搜索区域：{search_region}")

    if search_region in ("结尾2秒（推荐）", "结尾1秒"):
        seconds = FRAME_SEARCH_RANGES[search_region]
        start = max(0, total_frames - int(seconds * fps))
    else:
        ratio = FRAME_SEARCH_RANGES[search_region]
        start = max(0, total_frames - int(total_frames * ratio))

    return start, total_frames


def generate_candidate_indices(
    start_frame: int,
    end_frame: int,
    count: int = 5,
) -> Tuple[int, ...]:
    """
    在搜索范围内均匀生成候选帧索引。

    参数:
        start_frame: 起始帧
        end_frame: 结束帧（不包含）
        count: 候选数量

    返回:
        候选帧索引元组
    """
    if count < 1:
        raise ValueError("候选数量必须大于0")
    span = max(1, end_frame - start_frame - 1)
    if count == 1:
        return (start_frame + span // 2,)
    indices = [round(start_frame + span * item / (count - 1)) for item in range(count)]
    return tuple(dict.fromkeys(int(value) for value in indices))


def select_frame_candidate(
    candidate_indices: Sequence[int],
    scores: Sequence[float],
    selection_mode: str,
    manual_candidate: int = 1,
) -> FrameSelectionResult:
    """
    根据选帧模式从候选中选择最佳帧。

    参数:
        candidate_indices: 候选帧索引列表
        scores: 每个候选的综合评分（越高越好）
        selection_mode: 选帧模式
        manual_candidate: 手动模式下的候选序号（1-based）

    返回:
        FrameSelectionResult
    """
    if selection_mode not in FRAME_SELECTION_MODES:
        raise ValueError(f"不支持的选帧方式：{selection_mode}")
    if not candidate_indices or len(candidate_indices) != len(scores):
        raise ValueError("candidate indices and scores must be non-empty and aligned")

    if selection_mode == "手动：使用候选序号":
        position = max(0, min(len(candidate_indices) - 1, int(manual_candidate) - 1))
    else:
        position = max(range(len(scores)), key=lambda index: float(scores[index]))

    return FrameSelectionResult(
        position=position,
        frame_index=int(candidate_indices[position]),
        selection_mode=selection_mode,
        scores={"selected_score": float(scores[position])},
    )


def select_frame_objectives(
    candidate_indices: Sequence[int],
    quality_scores: Sequence[float],
    motion_scores: Sequence[float],
    continuity_scores: Sequence[float],
) -> Tuple[int, int, int]:
    """
    多目标帧选择：同时返回最稳定、最适合续动作、最接近尾帧的三个候选位置。

    评分权重:
    - 稳定帧: 纯质量分最高
    - 续动作帧: 质量0.50 + 运动0.25 + 连续性0.20 + 位置偏后0.05
    - 尾帧: 可接受质量(>=0.35归一化)的最后一帧

    参数:
        candidate_indices: 候选帧索引
        quality_scores: 清晰度/质量评分
        motion_scores: 运动幅度评分
        continuity_scores: 连续性评分

    返回:
        (stable_position, action_position, tail_position) — 均为0-based位置
    """
    count = len(candidate_indices)
    if count < 1 or not (
        len(quality_scores) == len(motion_scores) == len(continuity_scores) == count
    ):
        raise ValueError("frame objective inputs must be non-empty and aligned")

    def normalize(values: Sequence[float]) -> Tuple[float, ...]:
        numeric = tuple(float(value) for value in values)
        low, high = min(numeric), max(numeric)
        if high - low <= 1e-12:
            return tuple(0.5 for _ in numeric)
        return tuple((value - low) / (high - low) for value in numeric)

    quality = normalize(quality_scores)
    motion = normalize(motion_scores)
    continuity = normalize(continuity_scores)

    # 最稳定帧：纯质量最高
    stable_position = max(range(count), key=lambda index: quality[index])

    # 最适合续动作：综合质量+运动+连续性+位置偏后
    action_position = max(
        range(count),
        key=lambda index: (
            quality[index] * 0.50
            + motion[index] * 0.25
            + continuity[index] * 0.20
            + (index / max(1, count - 1)) * 0.05
        ),
    )

    # 最接近尾帧：可接受质量的最后一帧
    acceptable = [index for index in range(count) if quality[index] >= 0.35]
    tail_position = acceptable[-1] if acceptable else stable_position

    return stable_position, action_position, tail_position


def list_high_motion_options() -> Dict[str, Tuple[str, ...]]:
    """列出所有高运动续镜选项（供前端下拉使用）"""
    return {
        "motion_types": HIGH_MOTION_TYPES,
        "camera_paths": HIGH_MOTION_CAMERA_PATHS,
        "motion_rhythms": HIGH_MOTION_RHYTHMS,
        "continuity_locks": HIGH_MOTION_CONTINUITY,
        "duration_modes": CONTINUATION_DURATION_MODES,
        "frame_selection_modes": FRAME_SELECTION_MODES,
        "frame_search_regions": FRAME_SEARCH_REGIONS,
    }
