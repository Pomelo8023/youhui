# -*- coding: utf-8 -*-
"""
P0-1: LLM场景分类 + H3缓存配置自动路由

纯逻辑模块：分析镜头提示词，自动分类场景类型，推荐最优TE-Speed加速配置。
不依赖LLM也能用规则分类，有LLM时做深度分类。
"""

import re
import json
import logging
from dataclasses import dataclass, field
from typing import List, Dict, Optional, Tuple

logger = logging.getLogger(__name__)


# ============================================================
# 场景分类
# ============================================================

@dataclass
class SceneClassification:
    """场景分类结果"""
    scene_class: str  # dialogue / action / static / transition / panorama / emotional
    speech_intensity: str  # none / low / medium / high
    motion_intensity: str  # none / low / medium / high
    camera_motion: str  # static / slow / medium / fast
    lip_sync_critical: bool
    audio_timing_sensitive: bool
    recommended_profile: str  # TE-Speed配置ID
    confidence: float
    reason: str


# 场景关键词库
SCENE_KEYWORDS = {
    "dialogue": ["对话", "交谈", "说话", "对白", "台词", "聊天", "讨论", "争吵", "解释", "回答",
                 "dialogue", "talk", "speak", "conversation", "chat", "argue", "explain"],
    "action": ["奔跑", "追逐", "战斗", "打斗", "跳跃", "飞行", "爆炸", "冲撞", "挥剑", "射击",
               "action", "run", "chase", "fight", "jump", "fly", "explosion", "battle"],
    "static": ["站立", "静坐", "凝视", "沉思", "等待", "静止", "特写", "微笑", "哭泣",
               "static", "stand", "sit", "gaze", "wait", "close-up", "portrait"],
    "transition": ["转场", "淡入", "淡出", "黑场", "闪回", "回忆", "梦境", "穿越",
                   "transition", "fade", "flashback", "dream", "crossfade"],
    "panorama": ["全景", "远景", "俯瞰", "航拍", "城市", "山川", "海洋", "战场",
                 "panorama", "wide shot", "aerial", "landscape", "cityscape"],
    "emotional": ["悲伤", "欢乐", "愤怒", "恐惧", "惊喜", "感动", "孤独", "希望",
                  "emotional", "sad", "happy", "angry", "scared", "lonely", "hopeful"],
}

MOTION_KEYWORDS = {
    "high": ["高速", "极速", "狂奔", "激战", "爆炸", "飞射", "瞬移", "fast", "rapid", "explosive"],
    "medium": ["行走", "移动", "转身", "挥手", "缓慢", "medium", "walk", "turn", "slow"],
    "low": ["微动", "眨眼", "呼吸", "轻微", "subtle", "slight", "barely"],
    "none": ["静止", "定格", "不动", "static", "frozen", "still"],
}

CAMERA_KEYWORDS = {
    "fast": ["快速推镜", "急速", "甩镜", "快速切换", "fast pan", "whip pan", "quick zoom"],
    "medium": ["推镜", "拉镜", "摇镜", "移镜", "跟镜", "pan", "tilt", "dolly", "tracking"],
    "slow": ["缓慢推镜", "缓缓", "慢摇", "slow push", "slow pan", "gradual"],
    "static": ["固定镜头", "静止", "锁镜", "static", "locked", "fixed"],
}


def classify_scene_rules(prompt: str) -> SceneClassification:
    """基于规则的场景分类（不依赖LLM）"""
    text = prompt.lower()

    # 场景类别评分
    scores = {}
    for scene_type, keywords in SCENE_KEYWORDS.items():
        scores[scene_type] = sum(1 for k in keywords if k.lower() in text)

    scene_class = max(scores, key=scores.get) if max(scores.values()) > 0 else "static"
    confidence = min(0.9, 0.3 + 0.1 * max(scores.values()))

    # 运动强度
    motion = "none"
    for level, keywords in MOTION_KEYWORDS.items():
        if any(k.lower() in text for k in keywords):
            motion = level
            break

    # 镜头运动
    camera = "static"
    for level, keywords in CAMERA_KEYWORDS.items():
        if any(k.lower() in text for k in keywords):
            camera = level
            break

    # 对白强度
    speech = "none"
    dialogue_score = scores.get("dialogue", 0)
    if dialogue_score >= 3:
        speech = "high"
    elif dialogue_score >= 1:
        speech = "medium"

    # 口型关键
    lip_sync = speech in ("medium", "high")

    # 音频时序敏感
    audio_sensitive = speech != "none" or "音乐" in text or "节奏" in text

    # 推荐缓存配置
    profile = recommend_cache_profile(scene_class, motion, lip_sync, audio_sensitive)

    reason = f"检测到{scene_class}场景关键词{max(scores.values())}个，运动{motion}，镜头{camera}"

    return SceneClassification(
        scene_class=scene_class,
        speech_intensity=speech,
        motion_intensity=motion,
        camera_motion=camera,
        lip_sync_critical=lip_sync,
        audio_timing_sensitive=audio_sensitive,
        recommended_profile=profile,
        confidence=round(confidence, 2),
        reason=reason,
    )


# ============================================================
# TE-Speed 缓存配置路由
# ============================================================

CACHE_PROFILES = {
    "quality_max": {
        "name": "质量优先",
        "description": "全精度，无加速，适合最终成片",
        "te_speed": False,
        "cache_density": 1.0,
        "steps_override": None,
        "use_fp8": False,
        "estimated_speedup": "1.0x",
        "best_for": ["dialogue", "emotional", "static"],
    },
    "balanced": {
        "name": "平衡加速",
        "description": "适度缓存，质量速度兼顾",
        "te_speed": True,
        "cache_density": 0.7,
        "steps_override": None,
        "use_fp8": False,
        "estimated_speedup": "1.5x",
        "best_for": ["static", "panorama", "transition"],
    },
    "action_fast": {
        "name": "动作极速",
        "description": "高缓存密度+FP8，动作场景质量损失不明显",
        "te_speed": True,
        "cache_density": 0.5,
        "steps_override": None,
        "use_fp8": True,
        "estimated_speedup": "2.5x",
        "best_for": ["action", "transition"],
    },
    "preview_turbo": {
        "name": "预览极速",
        "description": "最大加速，适合快速预览",
        "te_speed": True,
        "cache_density": 0.3,
        "steps_override": 8,
        "use_fp8": True,
        "estimated_speedup": "4.0x",
        "best_for": ["panorama", "transition"],
    },
    "lip_sync_precision": {
        "name": "口型精准",
        "description": "口型关键帧全精度，非关键帧加速",
        "te_speed": True,
        "cache_density": 0.6,
        "steps_override": None,
        "use_fp8": False,
        "estimated_speedup": "1.8x",
        "best_for": ["dialogue", "emotional"],
    },
}


def recommend_cache_profile(
    scene_class: str,
    motion_intensity: str,
    lip_sync_critical: bool,
    audio_timing_sensitive: bool,
) -> str:
    """根据场景特征推荐最优缓存配置"""
    # 口型精准优先
    if lip_sync_critical and scene_class in ("dialogue", "emotional"):
        return "lip_sync_precision"

    # 动作场景极速
    if scene_class == "action" or motion_intensity == "high":
        return "action_fast"

    # 转场/全景可极速预览
    if scene_class in ("transition", "panorama"):
        return "preview_turbo"

    # 静态/情感质量优先
    if scene_class in ("static", "emotional"):
        return "quality_max"

    # 默认平衡
    return "balanced"


def get_profile_config(profile_id: str) -> Optional[dict]:
    """获取缓存配置详情"""
    return CACHE_PROFILES.get(profile_id)


def list_profiles() -> List[dict]:
    """列出所有缓存配置"""
    return [{"id": k, **v} for k, v in CACHE_PROFILES.items()]


# ============================================================
# LLM深度分类（构建请求prompt，不直接调用LLM）
# ============================================================

def build_llm_classify_prompt(shot_prompt: str, context: Optional[str] = None) -> str:
    """
    构建发给LLM的场景分类请求prompt。
    项目有LLM客户端时，用这个prompt调用，返回JSON格式的分类结果。
    """
    context_text = f"\n上下文（前一镜头）：{context}" if context else ""
    return f"""你是一个专业的短剧场景分析专家。请分析以下镜头提示词，输出JSON格式的场景分类。

镜头提示词：
{shot_prompt}
{context_text}

请严格输出以下JSON（不要输出其他内容）：
{{
  "scene_class": "dialogue|action|static|transition|panorama|emotional",
  "speech_intensity": "none|low|medium|high",
  "motion_intensity": "none|low|medium|high",
  "camera_motion": "static|slow|medium|fast",
  "lip_sync_critical": true/false,
  "audio_timing_sensitive": true/false,
  "confidence": 0.0-1.0,
  "reason": "分类理由，50字以内"
}}

分类标准：
- dialogue: 以人物对话为主
- action: 以动作/战斗/运动为主
- static: 人物静止或微动，特写/肖像
- transition: 转场/回忆/梦境
- panorama: 全景/远景/环境展示
- emotional: 情感表达为主，需要细腻表演"""


def parse_llm_classification(response: str) -> Optional[SceneClassification]:
    """解析LLM返回的分类JSON"""
    text = str(response).strip()
    # 提取JSON
    decoder = json.JSONDecoder()
    parsed = None
    for i, ch in enumerate(text):
        if ch == "{":
            try:
                parsed, _ = decoder.raw_decode(text[i:])
                break
            except json.JSONDecodeError:
                continue

    if not parsed or not isinstance(parsed, dict):
        return None

    try:
        profile = recommend_cache_profile(
            parsed.get("scene_class", "static"),
            parsed.get("motion_intensity", "none"),
            parsed.get("lip_sync_critical", False),
            parsed.get("audio_timing_sensitive", False),
        )
        return SceneClassification(
            scene_class=parsed.get("scene_class", "static"),
            speech_intensity=parsed.get("speech_intensity", "none"),
            motion_intensity=parsed.get("motion_intensity", "none"),
            camera_motion=parsed.get("camera_motion", "static"),
            lip_sync_critical=bool(parsed.get("lip_sync_critical", False)),
            audio_timing_sensitive=bool(parsed.get("audio_timing_sensitive", False)),
            recommended_profile=profile,
            confidence=float(parsed.get("confidence", 0.5)),
            reason=parsed.get("reason", ""),
        )
    except Exception as e:
        logger.warning(f"解析LLM分类结果失败: {e}")
        return None


def classify_scene(prompt: str, use_llm: bool = False, llm_response: Optional[str] = None) -> SceneClassification:
    """
    统一分类入口。
    - use_llm=False: 规则分类
    - use_llm=True且提供llm_response: 解析LLM结果
    """
    if use_llm and llm_response:
        result = parse_llm_classification(llm_response)
        if result:
            return result
    return classify_scene_rules(prompt)


def batch_classify(prompts: List[str]) -> List[SceneClassification]:
    """批量分类多个镜头"""
    return [classify_scene_rules(p) for p in prompts]
