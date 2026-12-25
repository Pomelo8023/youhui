# -*- coding: utf-8 -*-
"""
P1-2: 长视频生成 - 顺序音频 + 时间块采样

把长视频分成多个时间块逐块生成，保持块间连续性。
磁盘备份的检查点机制，防止内存溢出。
"""

import math
import logging
from dataclasses import dataclass, field
from typing import List, Dict, Optional, Tuple

logger = logging.getLogger(__name__)


# ============================================================
# H3帧数学
# ============================================================

H3_BASE_FRAMES = 5
H3_STRIDE = 17
H3_FPS = 24


def align_h3_frames(duration_seconds: float) -> int:
    """将时长对齐到H3有效帧数（5 + 17k）"""
    if duration_seconds <= 0:
        return H3_BASE_FRAMES
    requested = math.ceil(duration_seconds * H3_FPS)
    k = max(0, math.ceil((requested - H3_BASE_FRAMES) / H3_STRIDE))
    return H3_BASE_FRAMES + H3_STRIDE * k


def frames_to_duration(frames: int) -> float:
    return frames / H3_FPS


# ============================================================
# 时间块规划
# ============================================================

@dataclass
class TemporalChunk:
    """时间块"""
    chunk_index: int
    start_frame: int
    end_frame: int
    frame_count: int
    start_time: float
    end_time: float
    is_first: bool = False
    is_last: bool = False
    continuation_frame: Optional[int] = None  # 从上一块继承的帧
    checkpoint_path: str = ""


@dataclass
class ChunkPlan:
    """时间块规划"""
    total_frames: int
    total_duration: float
    chunk_size: int  # 每块帧数
    overlap_frames: int  # 重叠帧数（用于连续性）
    chunks: List[TemporalChunk] = field(default_factory=list)


def plan_temporal_chunks(
    total_duration: float,
    max_frames_per_chunk: int = 107,  # H3最大单次生成帧数（5+17*6）
    overlap_frames: int = 5,
) -> ChunkPlan:
    """
    规划长视频的时间块分割

    Args:
        total_duration: 总时长（秒）
        max_frames_per_chunk: 每块最大帧数
        overlap_frames: 块间重叠帧数（用于连续性）
    """
    total_frames = align_h3_frames(total_duration)
    chunk_size = min(max_frames_per_chunk, total_frames)

    plan = ChunkPlan(
        total_frames=total_frames,
        total_duration=frames_to_duration(total_frames),
        chunk_size=chunk_size,
        overlap_frames=overlap_frames,
    )

    if total_frames <= chunk_size:
        # 不需要分块
        plan.chunks.append(TemporalChunk(
            chunk_index=0,
            start_frame=0,
            end_frame=total_frames,
            frame_count=total_frames,
            start_time=0,
            end_time=frames_to_duration(total_frames),
            is_first=True,
            is_last=True,
        ))
        return plan

    # 分块
    start = 0
    idx = 0
    while start < total_frames:
        end = min(start + chunk_size, total_frames)
        # 对齐到H3有效帧数
        actual_count = align_h3_frames(frames_to_duration(end - start))
        end = start + actual_count

        chunk = TemporalChunk(
            chunk_index=idx,
            start_frame=start,
            end_frame=min(end, total_frames),
            frame_count=min(end, total_frames) - start,
            start_time=frames_to_duration(start),
            end_time=frames_to_duration(min(end, total_frames)),
            is_first=(idx == 0),
            is_last=(end >= total_frames),
            continuation_frame=start if idx > 0 else None,
        )
        plan.chunks.append(chunk)

        if end >= total_frames:
            break
        # 下一块从重叠前开始
        start = end - overlap_frames
        idx += 1

    return plan


# ============================================================
# 顺序音频生成
# ============================================================

@dataclass
class AudioChunk:
    """音频块"""
    chunk_index: int
    start_time: float
    end_time: float
    prompt: str = ""
    checkpoint_path: str = ""
    status: str = "pending"  # pending / generating / done / failed


@dataclass
class SequentialAudioPlan:
    """顺序音频生成计划"""
    total_duration: float
    chunk_duration: float
    overlap_seconds: float
    chunks: List[AudioChunk] = field(default_factory=list)


def plan_sequential_audio(
    total_duration: float,
    max_duration_per_chunk: float = 10.0,
    overlap_seconds: float = 0.5,
) -> SequentialAudioPlan:
    """规划顺序音频生成"""
    plan = SequentialAudioPlan(
        total_duration=total_duration,
        chunk_duration=max_duration_per_chunk,
        overlap_seconds=overlap_seconds,
    )

    if total_duration <= max_duration_per_chunk:
        plan.chunks.append(AudioChunk(
            chunk_index=0,
            start_time=0,
            end_time=total_duration,
        ))
        return plan

    start = 0.0
    idx = 0
    while start < total_duration:
        end = min(start + max_duration_per_chunk, total_duration)
        plan.chunks.append(AudioChunk(
            chunk_index=idx,
            start_time=start,
            end_time=end,
        ))
        if end >= total_duration:
            break
        start = end - overlap_seconds
        idx += 1

    return plan


# ============================================================
# 连续性引导
# ============================================================

@dataclass
class ContinuationGuide:
    """连续性引导参数"""
    enabled: bool = True
    strength: float = 0.7  # 连续性强度 0-1
    reference_frame: Optional[int] = None
    reference_latent_path: str = ""
    blend_mode: str = "crossfade"  # crossfade / last_frame / latent_interp


def build_continuation_guide(
    prev_chunk: TemporalChunk,
    strength: float = 0.7,
) -> ContinuationGuide:
    """为下一块构建连续性引导"""
    return ContinuationGuide(
        enabled=True,
        strength=strength,
        reference_frame=prev_chunk.end_frame - 1,
        blend_mode="crossfade",
    )


# ============================================================
# 潜空间检查点
# ============================================================

@dataclass
class LatentCheckpoint:
    """潜空间检查点"""
    chunk_index: int
    frame_range: Tuple[int, int]
    latent_path: str = ""
    audio_latent_path: str = ""
    video_latent_path: str = ""
    created_at: str = ""
    size_bytes: int = 0


def should_save_checkpoint(chunk: TemporalChunk, save_every: int = 2) -> bool:
    """是否应该保存检查点"""
    return chunk.chunk_index % save_every == 0 or chunk.is_last


# ============================================================
# 便捷函数
# ============================================================

def estimate_long_video_resources(
    duration: float,
    resolution: str = "480p",
    has_audio: bool = True,
) -> Dict:
    """估算长视频生成资源需求"""
    total_frames = align_h3_frames(duration)
    plan = plan_temporal_chunks(duration)

    # 粗略显存估算
    vram_base = {"480p": 12, "720p": 20, "1080p": 32}
    vram = vram_base.get(resolution, 12)

    return {
        "total_frames": total_frames,
        "total_duration": round(frames_to_duration(total_frames), 2),
        "chunk_count": len(plan.chunks),
        "chunk_size_frames": plan.chunk_size,
        "estimated_vram_gb": vram,
        "estimated_checkpoints": sum(1 for c in plan.chunks if should_save_checkpoint(c)),
        "has_audio": has_audio,
        "audio_chunks": len(plan_sequential_audio(duration).chunks) if has_audio else 0,
    }
