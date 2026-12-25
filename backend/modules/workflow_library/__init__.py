# -*- coding: utf-8 -*-
"""
柚绘 - 工作流库模块
纯逻辑层：不依赖 ComfyUI、torch 或项目内部基础设施，可独立单元测试。

三档工作流管理 + 多模型支持：
- 三档: turbo(极速) / balanced(平衡) / high_quality(高质量)
- 模型: minimax-h3, ltx, wan2.2, qwen-image, infinitetalk, anima, boogu,
        scail2, minimax-music, flux2, z-image, cosyvoice, bernini 等
"""

from .catalog import (
    ModelType,
    WorkflowTier,
    WorkflowSpec,
    WorkflowCatalog,
    list_all_tiers,
    get_recommended_tier,
)
from .turbo import TURBO_WORKFLOWS
from .balanced import BALANCED_WORKFLOWS
from .high_quality import HIGH_QUALITY_WORKFLOWS
from .ltx import LTX_WORKFLOWS
from .wan22 import WAN22_WORKFLOWS
from .qwen_image import QWEN_IMAGE_WORKFLOWS
from .other_models import OTHER_MODELS_WORKFLOWS
from .new_models import (
    KREA2_WORKFLOWS, HUNYUAN_VIDEO_WORKFLOWS, COGVIDEOWORKFLOWS, SD35_WORKFLOWS,
    NEW_MODELS_WORKFLOWS,
)

__version__ = "2.1.0"

__all__ = [
    # 核心
    "ModelType",
    "WorkflowTier",
    "WorkflowSpec",
    "WorkflowCatalog",
    "list_all_tiers",
    "get_recommended_tier",
    # MiniMax-H3 三档
    "TURBO_WORKFLOWS",
    "BALANCED_WORKFLOWS",
    "HIGH_QUALITY_WORKFLOWS",
    # 其他模型
    "LTX_WORKFLOWS",
    "WAN22_WORKFLOWS",
    "QWEN_IMAGE_WORKFLOWS",
    "OTHER_MODELS_WORKFLOWS",
    "KREA2_WORKFLOWS", "HUNYUAN_VIDEO_WORKFLOWS", "COGVIDEOWORKFLOWS", "SD35_WORKFLOWS",
    "NEW_MODELS_WORKFLOWS",
]
