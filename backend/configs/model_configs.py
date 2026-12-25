# -*- coding: utf-8 -*-
"""
第四阶段：完善模型注册表 + 配置驱动
- 把所有模型配置抽成配置文件
- 完善模型注册表
- 新增模型只需要加配置，不用改核心代码
"""
import json
import os
import logging

log = logging.getLogger(__name__)

# ============================================================
# 模型配置文件（配置驱动）
# 新增模型只需要在这里加配置，不用改核心代码
# ============================================================
MODEL_CONFIGS = {
    "minimax-h3-local": {
        "name": "MiniMax H3 (本地)",
        "type": "local",
        "description": "MiniMax H3视频生成模型，本地ComfyUI工作流调用",
        "adapter": "MiniMaxH3LocalAdapter",
        "workflow_template": "minimax_h3_t2va_example",
        "params": {
            "prompt": {"type": "string", "required": True, "label": "画面描述", "max_length": 2000},
            "resolution": {"type": "select", "required": False, "label": "分辨率", "options": ["768原生", "720p", "1080P高质", "1080p"], "default": "768原生"},
            "duration": {"type": "int", "required": False, "label": "时长(秒)", "min": 5, "max": 10, "default": 5},
            "steps": {"type": "int", "required": False, "label": "采样步数", "min": 4, "max": 20, "default": 12},
            "seed": {"type": "int", "required": False, "label": "随机种子", "default": -1},
            "first_frame": {"type": "image", "required": False, "label": "首帧参考图"},
            "last_frame": {"type": "image", "required": False, "label": "尾帧参考图"},
            "ref_images": {"type": "image_list", "required": False, "label": "参考图列表", "max_count": 5}
        },
        "output": {"type": "video", "format": "mp4", "has_audio": True},
        "requirements": {"vram_gb": 8.0, "models": ["MiniMax-H3"]}
    },
    "minimax-h3-cloud": {
        "name": "MiniMax H3 (云端)",
        "type": "cloud",
        "description": "MiniMax H3视频生成模型，云端API调用",
        "adapter": "MiniMaxH3CloudAdapter",
        "params": {
            "prompt": {"type": "string", "required": True, "label": "画面描述", "max_length": 2000},
            "resolution": {"type": "select", "required": False, "label": "分辨率", "options": ["768原生", "720p", "1080P高质", "1080p"], "default": "768原生"},
            "duration": {"type": "int", "required": False, "label": "时长(秒)", "min": 5, "max": 10, "default": 5},
            "steps": {"type": "int", "required": False, "label": "采样步数", "min": 4, "max": 20, "default": 12},
            "seed": {"type": "int", "required": False, "label": "随机种子", "default": -1},
            "first_frame": {"type": "image", "required": False, "label": "首帧参考图"},
            "last_frame": {"type": "image", "required": False, "label": "尾帧参考图"},
            "ref_images": {"type": "image_list", "required": False, "label": "参考图列表", "max_count": 5}
        },
        "output": {"type": "video", "format": "mp4", "has_audio": True}
    },
}


def get_model_config(model_id: str) -> dict:
    """获取模型配置"""
    return MODEL_CONFIGS.get(model_id, {})


def list_all_models() -> list:
    """列出所有可用模型"""
    models = []
    for model_id, config in MODEL_CONFIGS.items():
        models.append({
            "id": model_id,
            "name": config.get("name", model_id),
            "type": config.get("type", "unknown"),
            "description": config.get("description", ""),
            "status": config.get("status", "stable")
        })
    return models


def get_all_capabilities() -> dict:
    """获取所有模型的能力声明"""
    return MODEL_CONFIGS


if __name__ == "__main__":
    logger.info("模型配置文件加载成功")
    logger.info(f"已注册模型数量: {len(MODEL_CONFIGS)}")
    for m in list_all_models():
        logger.info(f"  - {m['id']}: {m['name']} ({m['type']})")


# ============================================================
# Agnes 云模型（2026-09 新增，作为备用生成链路）
# ============================================================
AGNES_CONFIGS = {
    "agnes-video-cloud": {
        "name": "Agnes Video 2.5 Flash (云)",
        "type": "cloud",
        "description": "云端文生视频/参考图生视频备用链路",
        "adapter": "AgnesVideoAdapter",
        "params": {
            "prompt": {"type": "string", "required": True, "label": "画面描述"},
            "seconds": {"type": "int", "required": False, "label": "时长(秒)", "min": 4, "max": 12, "default": 5},
            "aspect_ratio": {"type": "select", "required": False, "label": "画幅",
                "options": ["16:9","9:16","1:1","4:3","3:4","21:9"], "default": "16:9"}
        },
        "output": {"type": "video", "format": "mp4", "has_audio": False}
    },
    "agnes-image-2.5-flash": {
        "name": "Agnes Image 2.5 Flash (云)",
        "type": "cloud",
        "description": "参考图/角色三视图生成",
        "adapter": "AgnesImageAdapter",
        "params": {
            "prompt": {"type": "string", "required": True, "label": "图像描述"},
            "size": {"type": "select", "options": ["1K","2K","3K","4K"], "default": "2K"},
            "ratio": {"type": "select", "options": ["1:1","3:4","4:3","16:9","9:16"], "default": "1:1"}
        },
        "output": {"type": "image", "format": "png"}
    },
    "agnes-3.0-flash": {
        "name": "Agnes 3.0 Flash (云文本)",
        "type": "cloud",
        "description": "小说拆分镜、剧本理解、角色抽取",
        "adapter": "AgnesTextAdapter",
        "params": {
            "prompt": {"type": "string", "required": True, "label": "提示词"},
            "max_tokens": {"type": "int", "default": 4096}
        },
        "output": {"type": "text", "format": "markdown"}
    },
}
MODEL_CONFIGS.update(AGNES_CONFIGS)

