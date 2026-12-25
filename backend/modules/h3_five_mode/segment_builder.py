# -*- coding: utf-8 -*-
"""
纯逻辑模块：不依赖 ComfyUI、torch 或项目内部基础设施，可独立单元测试。
柚绘 - H3上下文分段长视频编排器

将长视频拆分为多个连续片段，每段保留独立提示词和时长，
同时从上一段取得连续性信息。

参考 ComfyUI-MiniMaxH3-Easy 的 Context Segments 设计。
"""

import logging
import re
from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional, Tuple

logger = logging.getLogger(__name__)


# 上下文连续模式
CONTEXT_CONTINUITY_GUIDE = "guide"           # 引导帧传递
CONTEXT_CONTINUITY_LATENT = "latent_guide"   # Latent引导
CONTEXT_CONTINUITY_SOFT_AV = "soft_av"       # 软音视频上下文
CONTEXT_CONTINUITY_HARD_AV = "hard_av"       # 硬音视频上下文

CONTEXT_CONTINUITY_MODES: Tuple[str, ...] = (
    CONTEXT_CONTINUITY_GUIDE,
    CONTEXT_CONTINUITY_LATENT,
    CONTEXT_CONTINUITY_SOFT_AV,
    CONTEXT_CONTINUITY_HARD_AV,
)

CONTEXT_CONTINUITY_LABELS: Dict[str, str] = {
    CONTEXT_CONTINUITY_GUIDE: "引导帧（推荐）",
    CONTEXT_CONTINUITY_LATENT: "Latent引导（更连贯）",
    CONTEXT_CONTINUITY_SOFT_AV: "软音视频上下文",
    CONTEXT_CONTINUITY_HARD_AV: "硬音视频上下文（最连贯）",
}

# 分段限制
SEGMENT_MAX_COUNT = 30
SEGMENT_MIN_SECONDS = 0.2
SEGMENT_MAX_SECONDS = 30.0
SEGMENT_DEFAULT_CONTEXT_FRAMES = 5
SEGMENT_MAX_CONTEXT_FRAMES = 141

# 上下文帧网格（推荐值）
SEGMENT_CONTEXT_FRAME_GRID: Tuple[int, ...] = (5, 22, 39, 56, 73)
SEGMENT_CONTEXT_AV_FRAME_GRID: Tuple[int, ...] = (39, 90, 141)


@dataclass
class VideoSegment:
    """单个视频片段"""
    index: int                              # 片段序号（从1开始）
    prompt: str                             # 该段提示词
    duration_seconds: float                 # 时长（秒）
    ref_images: List[str] = field(default_factory=list)   # 该段参考图
    ref_videos: List[str] = field(default_factory=list)   # 该段参考视频
    ref_audios: List[str] = field(default_factory=list)   # 该段参考音频
    context_mode: str = CONTEXT_CONTINUITY_GUIDE          # 上下文连续模式
    context_frames: int = SEGMENT_DEFAULT_CONTEXT_FRAMES  # 上下文帧数
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class SegmentPlan:
    """分段生成计划"""
    segments: List[VideoSegment]
    total_duration_seconds: float
    continuity_mode: str
    context_frames: int
    warnings: List[str] = field(default_factory=list)

    @property
    def segment_count(self) -> int:
        return len(self.segments)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "segment_count": self.segment_count,
            "total_duration_seconds": self.total_duration_seconds,
            "continuity_mode": self.continuity_mode,
            "context_frames": self.context_frames,
            "warnings": self.warnings,
            "segments": [
                {
                    "index": s.index,
                    "prompt": s.prompt,
                    "duration_seconds": s.duration_seconds,
                    "ref_images": s.ref_images,
                    "ref_videos": s.ref_videos,
                    "ref_audios": s.ref_audios,
                    "context_mode": s.context_mode,
                    "context_frames": s.context_frames,
                }
                for s in self.segments
            ],
        }


class SegmentBuilder:
    """H3长视频分段编排器"""

    def __init__(
        self,
        default_continuity: str = CONTEXT_CONTINUITY_GUIDE,
        default_context_frames: int = SEGMENT_DEFAULT_CONTEXT_FRAMES,
    ):
        if default_continuity not in CONTEXT_CONTINUITY_MODES:
            raise ValueError(f"不支持的上下文连续模式: {default_continuity}")
        self.default_continuity = default_continuity
        self.default_context_frames = default_context_frames

    def build_from_prompt(
        self,
        prompt: str,
        segment_durations: Optional[List[float]] = None,
        total_duration: Optional[float] = None,
        continuity_mode: Optional[str] = None,
        context_frames: Optional[int] = None,
    ) -> SegmentPlan:
        """
        从长提示词构建分段计划。

        用 --- 分隔每段提示词，例如：
            第一段描述
            ---
            第二段描述
            ---
            第三段描述

        参数:
            prompt: 长提示词，用 --- 分隔各段
            segment_durations: 每段时长列表（秒），如 [5, 5, 5]
            total_duration: 总时长（秒），未指定segment_durations时均分
            continuity_mode: 上下文连续模式
            context_frames: 上下文帧数

        返回:
            SegmentPlan 分段计划
        """
        warnings: List[str] = []
        cont_mode = continuity_mode or self.default_continuity
        ctx_frames = context_frames or self.default_context_frames

        # 校验连续模式
        if cont_mode not in CONTEXT_CONTINUITY_MODES:
            warnings.append(f"未知的连续模式 {cont_mode}，回退到 guide")
            cont_mode = CONTEXT_CONTINUITY_GUIDE

        # 校验上下文帧数
        if ctx_frames < 1:
            warnings.append(f"上下文帧数过小 ({ctx_frames})，使用默认值 {SEGMENT_DEFAULT_CONTEXT_FRAMES}")
            ctx_frames = SEGMENT_DEFAULT_CONTEXT_FRAMES
        if ctx_frames > SEGMENT_MAX_CONTEXT_FRAMES:
            warnings.append(f"上下文帧数过大 ({ctx_frames})，限制为 {SEGMENT_MAX_CONTEXT_FRAMES}")
            ctx_frames = SEGMENT_MAX_CONTEXT_FRAMES

        # 拆分提示词
        raw_segments = self._split_prompt(prompt)

        if not raw_segments:
            warnings.append("提示词为空或无法拆分，返回单段计划")
            raw_segments = [prompt or ""]

        # 限制最大段数
        if len(raw_segments) > SEGMENT_MAX_COUNT:
            warnings.append(f"段数过多 ({len(raw_segments)})，限制为 {SEGMENT_MAX_COUNT} 段")
            raw_segments = raw_segments[:SEGMENT_MAX_COUNT]

        # 计算每段时长
        durations = self._resolve_durations(
            segment_count=len(raw_segments),
            segment_durations=segment_durations,
            total_duration=total_duration,
            warnings=warnings,
        )

        # 构建片段
        segments: List[VideoSegment] = []
        for i, (seg_prompt, dur) in enumerate(zip(raw_segments, durations), 1):
            # 校验时长
            if dur < SEGMENT_MIN_SECONDS:
                warnings.append(f"第{i}段时长过短 ({dur}s)，调整为 {SEGMENT_MIN_SECONDS}s")
                dur = SEGMENT_MIN_SECONDS
            if dur > SEGMENT_MAX_SECONDS:
                warnings.append(f"第{i}段时长过长 ({dur}s)，限制为 {SEGMENT_MAX_SECONDS}s")
                dur = SEGMENT_MAX_SECONDS

            segments.append(VideoSegment(
                index=i,
                prompt=seg_prompt.strip(),
                duration_seconds=round(dur, 2),
                context_mode=cont_mode,
                context_frames=ctx_frames,
            ))

        total = sum(s.duration_seconds for s in segments)

        return SegmentPlan(
            segments=segments,
            total_duration_seconds=round(total, 2),
            continuity_mode=cont_mode,
            context_frames=ctx_frames,
            warnings=warnings,
        )

    def build_from_segments(
        self,
        segment_data: List[Dict[str, Any]],
        continuity_mode: Optional[str] = None,
        context_frames: Optional[int] = None,
    ) -> SegmentPlan:
        """
        从结构化片段数据构建计划。

        每段数据格式: {"prompt": "...", "duration_seconds": 5, "ref_images": [...]}
        """
        warnings: List[str] = []
        cont_mode = continuity_mode or self.default_continuity
        ctx_frames = context_frames or self.default_context_frames

        segments: List[VideoSegment] = []
        for i, data in enumerate(segment_data, 1):
            prompt = str(data.get("prompt", "")).strip()
            duration = float(data.get("duration_seconds", 5.0))
            segments.append(VideoSegment(
                index=i,
                prompt=prompt,
                duration_seconds=duration,
                ref_images=list(data.get("ref_images", [])),
                ref_videos=list(data.get("ref_videos", [])),
                ref_audios=list(data.get("ref_audios", [])),
                context_mode=data.get("context_mode", cont_mode),
                context_frames=int(data.get("context_frames", ctx_frames)),
            ))

        total = sum(s.duration_seconds for s in segments)
        return SegmentPlan(
            segments=segments,
            total_duration_seconds=round(total, 2),
            continuity_mode=cont_mode,
            context_frames=ctx_frames,
            warnings=warnings,
        )

    def _split_prompt(self, prompt: str) -> List[str]:
        """用 --- 拆分提示词"""
        text = (prompt or "").strip()
        if not text:
            return []
        parts = re.split(r"\n?---\n?", text)
        return [p.strip() for p in parts if p.strip()]

    def _resolve_durations(
        self,
        segment_count: int,
        segment_durations: Optional[List[float]],
        total_duration: Optional[float],
        warnings: List[str],
    ) -> List[float]:
        """解析每段时长"""
        if segment_durations:
            # 用户指定了每段时长
            durations = [float(d) for d in segment_durations]
            if len(durations) < segment_count:
                # 不足则用最后一个值补齐
                warnings.append(
                    f"时长列表长度 ({len(durations)}) 少于段数 ({segment_count})，用最后值补齐"
                )
                while len(durations) < segment_count:
                    durations.append(durations[-1] if durations else 5.0)
            elif len(durations) > segment_count:
                durations = durations[:segment_count]
            return durations

        if total_duration:
            # 按总时长均分
            per = total_duration / segment_count
            return [per] * segment_count

        # 默认每段5秒
        return [5.0] * segment_count

    def estimate_vram(self, plan: SegmentPlan) -> Dict[str, Any]:
        """
        估算分段生成的显存需求（粗略估算）。

        返回: {"estimated_gb": float, "level": "low"/"medium"/"high", "suggestion": str}
        """
        # 基础估算：每段约6-8GB，上下文模式增加开销
        base_per_segment = 6.0  # GB
        mode_multiplier = {
            CONTEXT_CONTINUITY_GUIDE: 1.0,
            CONTEXT_CONTINUITY_LATENT: 1.2,
            CONTEXT_CONTINUITY_SOFT_AV: 1.5,
            CONTEXT_CONTINUITY_HARD_AV: 1.8,
        }
        multiplier = mode_multiplier.get(plan.continuity_mode, 1.0)
        ctx_factor = 1.0 + (plan.context_frames / 141.0) * 0.3

        # 分段生成不需要同时加载所有段，但需要缓存上一段上下文
        estimated = base_per_segment * multiplier * ctx_factor

        if estimated <= 8:
            level = "low"
            suggestion = "8GB显存可流畅运行"
        elif estimated <= 16:
            level = "medium"
            suggestion = "建议12-16GB显存，可开启分块解码"
        else:
            level = "high"
            suggestion = "建议24GB以上显存，或使用guide模式降低上下文帧数"

        return {
            "estimated_gb": round(estimated, 1),
            "level": level,
            "suggestion": suggestion,
            "continuity_mode": plan.continuity_mode,
            "context_frames": plan.context_frames,
        }
