# -*- coding: utf-8 -*-
"""
柚绘 API 路由包
统一导出所有API路由
"""
from .health import router as health_router
from .models import router as models_router
from .generation import router as generation_router
from .workflows import router as workflows_router
from .workflow_updates import router as workflow_updates_router
from .video import router as video_router
from .websocket import router as websocket_router
from .advanced import router as advanced_router
from .creative import router as creative_router
from .canvas import router as canvas_router
from .upload import router as upload_router
from .model_management import router as model_management_router
from .custom_adapters import router as custom_adapters_router
from .ai_assistant import router as ai_assistant_router
from .agnes import router as agnes_router
from .key_pool import router as key_pool_router
from .sse import router as sse_router
from .script_intel import router as script_intel_router
from .video_compose import router as video_compose_router
from .seed import router as seed_router
from .visual_review import router as visual_review_router
from .shot_versions import router as shot_versions_router
from .prompt_templates import router as prompt_templates_router
from .script_splitter import router as script_splitter_router
from .tts import router as tts_router
from .pipeline import router as pipeline_router
from .kling import router as kling_router
from .one_click import router as one_click_router
from .character_memory import router as character_memory_router
from .character_sheet import router as character_sheet_router
from .still import router as still_router
from .projects import router as projects_router
from .character_lora import router as character_lora_router
from .prompt_formula import router as prompt_formula_router
from .generic_llm import router as generic_llm_router
from .comfyui_check import router as comfyui_check_router
from .comfyui_status import router as comfyui_status_router
from .template_check import router as template_check_router
from .system import router as system_router
from .mobile_sync import router as mobile_sync_router
from .mcp import router as mcp_router

__all__ = [
    "health_router",
    "models_router",
    "generation_router",
    "workflows_router",
    "workflow_updates_router",
    "video_router",
    "websocket_router",
    "advanced_router",
    "creative_router",
    "canvas_router",
    "upload_router",
    "model_management_router",
    "custom_adapters_router",
    "ai_assistant_router",
    "agnes_router",
    "key_pool_router",
    "sse_router",
    "script_intel_router",
    "video_compose_router",
    "seed_router",
    "visual_review_router",
    "shot_versions_router",
    "character_sheet_router",
    "still_router",
    "character_memory_router",
    "script_splitter_router",
    "tts_router",
    "pipeline_router",
    "kling_router",
    "one_click_router",
    "prompt_templates_router",
    "projects_router",
    "character_lora_router",
    "prompt_formula_router",
    "generic_llm_router",
    "comfyui_check_router",
    "comfyui_status_router",
    "template_check_router",
    "system_router",
    "mobile_sync_router",
    "mcp_router",
]
