# -*- coding: utf-8 -*-
"""
柚绘 - H3五模式纯逻辑层
不依赖 ComfyUI、torch 或项目内部基础设施，可独立单元测试。

模块:
    - camera_mapping: 运镜/景别/速度映射表
    - prompt_compiler: 中文导演输入 -> H3标准提示词编译器
    - mention_core: 语义化@素材引用编译（@主角身份 -> <Picture 1>）
    - segment_builder: 上下文分段长视频编排器
    - acceleration: TE-Speed推理加速配置
    - continuation: 高运动续镜提示词构建 + 帧选择策略
    - prompt_optimizer: AI提示词自动化优化器（评分+建议+一键优化+风格迁移）
    - core: 五模式核心处理器（模式枚举、自动检测、参数构建）
"""

from .camera_mapping import (
    CAMERA_MOVEMENT_MAP,
    SHOT_SIZE_MAP,
    CAMERA_SPEED_MAP,
    MOTION_STRENGTH_MAP,
    CAMERA_ANGLE_MAP,
    H3_MODES,
    H3_INPUT_MODES,
    N_GRID_CHOICES,
    GRID_ORDER_CHOICES,
    QUALITY_TIERS,
    NATIVE_H3_SCHEDULERS,
    map_camera_movement,
    map_shot_size,
    map_camera_speed,
    map_camera_angle,
    get_mode_info,
    get_input_mode_info,
)
from .mention_core import (
    IMAGE_ROLES,
    VIDEO_ROLES,
    AUDIO_ROLES,
    ROLE_ALIASES,
    MentionIssue,
    MentionResolutionError,
    MentionCompileResult,
    build_reference_map,
    compile_connected_mentions,
    compile_mentions_safe,
    list_available_roles,
    validate_mentions,
)
from .prompt_compiler import H3PromptCompiler
from .segment_builder import (
    VideoSegment,
    SegmentPlan,
    SegmentBuilder,
    CONTEXT_CONTINUITY_MODES,
    CONTEXT_CONTINUITY_LABELS,
)
from .acceleration import (
    AccelerationMode,
    GPUProfile,
    AccelerationConfig,
    AccelerationManager,
    RECOMMENDED_PROFILES,
    SPEED_ESTIMATES,
)
from .continuation import (
    HIGH_MOTION_TYPES,
    HIGH_MOTION_CAMERA_PATHS,
    HIGH_MOTION_RHYTHMS,
    HIGH_MOTION_CONTINUITY,
    CONTINUATION_DURATION_MODES,
    CONTINUATION_DURATION_SECONDS,
    FRAME_SELECTION_MODES,
    FRAME_SEARCH_REGIONS,
    ContinuationResult,
    FrameSelectionResult,
    build_high_motion_continuation_prompt,
    resolve_continuation_duration,
    select_frame_candidate,
    select_frame_objectives,
    get_search_frame_range,
    generate_candidate_indices,
    list_high_motion_options,
    align_h3_frame_count,
)
from .prompt_optimizer import (
    PromptScore, OptimizationSuggestion, OptimizationResult,
    STYLE_TEMPLATES,
    score_prompt, generate_suggestions, generate_negative_prompt,
    optimize_prompt, compress_prompt, apply_style, list_styles,
    build_llm_optimize_prompt,
)
from .core import (
    H3Mode,
    H3InputMode,
    H3PromptResult,
    H3FiveModeCore,
)

__all__ = [
    # camera_mapping
    "CAMERA_MOVEMENT_MAP", "SHOT_SIZE_MAP", "CAMERA_SPEED_MAP",
    "MOTION_STRENGTH_MAP", "CAMERA_ANGLE_MAP", "H3_MODES", "H3_INPUT_MODES",
    "N_GRID_CHOICES", "GRID_ORDER_CHOICES", "QUALITY_TIERS", "NATIVE_H3_SCHEDULERS",
    "map_camera_movement", "map_shot_size", "map_camera_speed",
    "map_camera_angle", "get_mode_info", "get_input_mode_info",
    # mention_core
    "IMAGE_ROLES", "VIDEO_ROLES", "AUDIO_ROLES", "ROLE_ALIASES",
    "MentionIssue", "MentionResolutionError", "MentionCompileResult",
    "build_reference_map", "compile_connected_mentions",
    "compile_mentions_safe", "list_available_roles", "validate_mentions",
    # prompt_compiler
    "H3PromptCompiler",
    # segment_builder
    "VideoSegment", "SegmentPlan", "SegmentBuilder",
    "CONTEXT_CONTINUITY_MODES", "CONTEXT_CONTINUITY_LABELS",
    # acceleration
    "AccelerationMode", "GPUProfile", "AccelerationConfig",
    "AccelerationManager", "RECOMMENDED_PROFILES", "SPEED_ESTIMATES",
    # continuation
    "HIGH_MOTION_TYPES", "HIGH_MOTION_CAMERA_PATHS", "HIGH_MOTION_RHYTHMS",
    "HIGH_MOTION_CONTINUITY", "CONTINUATION_DURATION_MODES",
    "CONTINUATION_DURATION_SECONDS", "FRAME_SELECTION_MODES", "FRAME_SEARCH_REGIONS",
    "ContinuationResult", "FrameSelectionResult",
    "build_high_motion_continuation_prompt", "resolve_continuation_duration",
    "select_frame_candidate", "select_frame_objectives",
    "get_search_frame_range", "generate_candidate_indices",
    "list_high_motion_options", "align_h3_frame_count",
    # prompt_optimizer
    "PromptScore", "OptimizationSuggestion", "OptimizationResult",
    "STYLE_TEMPLATES",
    "score_prompt", "generate_suggestions", "generate_negative_prompt",
    "optimize_prompt", "compress_prompt", "apply_style", "list_styles",
    "build_llm_optimize_prompt",
    # core
    "H3Mode", "H3InputMode", "H3PromptResult", "H3FiveModeCore",
]

__version__ = "2.3.0"
