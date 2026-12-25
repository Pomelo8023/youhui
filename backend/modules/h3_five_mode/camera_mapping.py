# -*- coding: utf-8 -*-
"""
纯逻辑模块：不依赖 ComfyUI、torch 或项目内部基础设施，可独立单元测试。
柚绘 - H3运镜/景别/速度映射
融合Pomelo-H3-Pro的h3_five_mode_core.py中的映射表
"""

import logging
logger = logging.getLogger(__name__)
# 运镜映射（中文 -> H3内部标识）
CAMERA_MOVEMENT_MAP = {
    "固定机位": "locked",
    "缓慢推近": "slow_dolly_in",
    "快速推近": "fast_dolly_in",
    "缓慢拉远": "slow_dolly_out",
    "横向跟拍": "lateral_tracking",
    "环绕运镜": "orbit",
    "摇镜": "pan",
    "俯冲运镜": "dive",
    "升降运镜": "crane",
    "手持跟随": "handheld_follow",
    "一镜到底": "continuous_take",
    "无": "none",
    "推镜": "dolly_in",
    "拉镜": "dolly_out",
    "左摇镜": "pan_left",
    "右摇镜": "pan_right",
    "上移镜": "tilt_up",
    "下移镜": "tilt_down",
    "跟镜": "follow",
}

# 景别映射（中文 -> H3内部标识）
SHOT_SIZE_MAP = {
    "远景": "extreme_wide",
    "全景": "wide",
    "中景": "medium",
    "半身": "medium_close",
    "近景": "close",
    "特写": "close_up",
    "大特写": "extreme_close_up",
    "由远到近": "wide_to_close",
    "由近到远": "close_to_wide",
    "未指定": "unspecified",
}

# 运镜速度映射（中文 -> H3内部标识）
CAMERA_SPEED_MAP = {
    "缓慢": "slow",
    "正常": "normal",
    "快速": "fast",
    "先慢后快": "slow_to_fast",
    "先快后慢": "fast_to_slow",
}

# 运动强度映射（中文 -> H3内部标识）
MOTION_STRENGTH_MAP = {
    "轻微": "subtle",
    "自然": "natural",
    "明显": "strong",
    "强烈": "extreme",
}

# 视角映射（中文 -> H3内部标识）
CAMERA_ANGLE_MAP = {
    "平视": "eye_level",
    "俯视": "high_angle",
    "仰视": "low_angle",
    "过肩": "over_shoulder",
    "正面": "front",
    "侧面": "side",
    "未指定": "unspecified",
}

# H3五种模式
H3_MODES = {
    "T2VA": {
        "name": "文生视频",
        "description": "纯文本生成视频，不需要参考图",
        "required_inputs": ["prompt"],
        "optional_inputs": ["first_frame", "last_frame"],
    },
    "I2VA": {
        "name": "图生视频",
        "description": "基于首帧图片生成视频",
        "required_inputs": ["prompt", "first_frame"],
        "optional_inputs": ["last_frame"],
    },
    "FL2VA": {
        "name": "首尾帧生视频",
        "description": "基于首帧和尾帧图片生成视频",
        "required_inputs": ["prompt", "first_frame", "last_frame"],
        "optional_inputs": [],
    },
    "L2VA": {
        "name": "尾帧生视频",
        "description": "基于尾帧图片生成视频（反向生成）",
        "required_inputs": ["prompt", "last_frame"],
        "optional_inputs": ["first_frame"],
    },
    "Ref2VA": {
        "name": "参考图生视频",
        "description": "基于多张参考图生成视频（角色/场景一致性）",
        "required_inputs": ["prompt", "ref_images"],
        "optional_inputs": ["first_frame", "last_frame"],
    },
}

# 输入模式
H3_INPUT_MODES = {
    "standard": {
        "name": "标准导演（推荐）",
        "description": "结构化输入，自动编译为H3提示词",
    },
    "timeline": {
        "name": "时间轴分镜",
        "description": "按时间轴分镜输入，支持多镜头",
    },
    "passthrough": {
        "name": "高级直通（原样使用）",
        "description": "直接使用用户输入的提示词，不做编译",
    },
}


def map_camera_movement(camera: str) -> str:
    """映射运镜（中文 -> H3内部标识）"""
    return CAMERA_MOVEMENT_MAP.get(camera, camera)


def map_shot_size(shot: str) -> str:
    """映射景别（中文 -> H3内部标识）"""
    return SHOT_SIZE_MAP.get(shot, shot)


def map_camera_speed(speed: str) -> str:
    """映射运镜速度（中文 -> H3内部标识）"""
    return CAMERA_SPEED_MAP.get(speed, speed)


def map_camera_angle(angle: str) -> str:
    """映射视角（中文 -> H3内部标识）"""
    return CAMERA_ANGLE_MAP.get(angle, angle)



# N宫格选项（分镜图生成）
N_GRID_CHOICES = (
    "不使用N宫格",
    "2宫格",
    "3宫格",
    "4宫格",
    "6宫格",
    "9宫格",
)

GRID_ORDER_CHOICES = (
    "从左到右、从上到下",
    "从上到下、从左到右",
    "自定义顺序（写入自由提示词）",
)

# 质量档位
QUALITY_TIERS = ("稳妥", "均衡", "高质")

# 调度器映射
NATIVE_H3_SCHEDULERS = {
    "官方基准（推荐先测）": "simple",
    "多参考强化（推荐成片）": "beta",
    "稳定对照": "normal",
}

def get_mode_info(mode: str) -> dict:
    """获取模式信息"""
    return H3_MODES.get(mode, {})


def get_input_mode_info(mode: str) -> dict:
    """获取输入模式信息"""
    return H3_INPUT_MODES.get(mode, {})
