# -*- coding: utf-8 -*-
"""
P2-3: Music3 多风格Caption生成

借鉴JZL项目的nodes_music.py（62KB）核心逻辑：
- 从视频/音频提取音乐风格标签
- 多风格caption模板（史诗/悬疑/治愈/战斗/日常/恐怖/浪漫/科幻）
- BPM/调性/情绪分析
- 生成MusicGen/AudioLDM可用的prompt
"""

import re
import logging
from dataclasses import dataclass, field
from typing import Dict, Optional, List, Tuple

logger = logging.getLogger(__name__)


# ============================================================
# 音乐风格定义
# ============================================================

MUSIC_STYLES = {
    "epic": {
        "name": "史诗",
        "keywords": ["史诗", "宏大", "震撼", "战斗", "战争", "英雄", "荣耀", "胜利"],
        "instruments": ["管弦乐", "定音鼓", "铜管", "合唱", "大提琴"],
        "tempo_range": (80, 120),
        "mood": "激昂/壮丽",
        "template": "epic orchestral music, {instruments}, {mood} mood, {tempo} BPM, cinematic",
    },
    "suspense": {
        "name": "悬疑",
        "keywords": ["悬疑", "紧张", "神秘", "诡异", "推理", "阴谋", "未知"],
        "instruments": ["弦乐颤音", "钢琴低音", "电子音效", "打击乐"],
        "tempo_range": (60, 90),
        "mood": "紧张/不安",
        "template": "suspenseful ambient music, {instruments}, {mood} mood, {tempo} BPM, dark atmosphere",
    },
    "healing": {
        "name": "治愈",
        "keywords": ["治愈", "温暖", "宁静", "温柔", "日常", "阳光", "美好"],
        "instruments": ["钢琴", "木吉他", "弦乐", "风铃", "长笛"],
        "tempo_range": (60, 80),
        "mood": "温暖/宁静",
        "template": "gentle healing music, {instruments}, {mood} mood, {tempo} BPM, soft and warm",
    },
    "battle": {
        "name": "战斗",
        "keywords": ["战斗", "激烈", "追逐", "动作", "打斗", "爆发", "热血"],
        "instruments": ["电子鼓", "贝斯", "合成器", "铜管", "打击乐"],
        "tempo_range": (120, 160),
        "mood": "激烈/紧张",
        "template": "intense battle music, {instruments}, {mood} mood, {tempo} BPM, high energy",
    },
    "daily": {
        "name": "日常",
        "keywords": ["日常", "轻松", "愉快", "校园", "生活", "搞笑", "休闲"],
        "instruments": ["尤克里里", "口琴", "钢琴", "木吉他", "铃鼓"],
        "tempo_range": (90, 120),
        "mood": "轻松/愉快",
        "template": "lighthearted daily music, {instruments}, {mood} mood, {tempo} BPM, cheerful",
    },
    "horror": {
        "name": "恐怖",
        "keywords": ["恐怖", "惊悚", "黑暗", "血腥", "灵异", "诅咒", "绝望"],
        "instruments": ["低频嗡鸣", "金属敲击", "人声吟唱", "电子噪声"],
        "tempo_range": (40, 70),
        "mood": "恐惧/压抑",
        "template": "dark horror music, {instruments}, {mood} mood, {tempo} BPM, unsettling atmosphere",
    },
    "romantic": {
        "name": "浪漫",
        "keywords": ["浪漫", "爱情", "甜蜜", "心动", "告白", "温柔", "暧昧"],
        "instruments": ["钢琴", "小提琴", "萨克斯", "竖琴", "弦乐"],
        "tempo_range": (70, 100),
        "mood": "甜蜜/温柔",
        "template": "romantic music, {instruments}, {mood} mood, {tempo} BPM, emotional and tender",
    },
    "scifi": {
        "name": "科幻",
        "keywords": ["科幻", "未来", "太空", "机械", "赛博", "科技", "宇宙"],
        "instruments": ["合成器", "电子鼓", "氛围音效", "激光音效", "贝斯"],
        "tempo_range": (90, 130),
        "mood": "神秘/未来感",
        "template": "sci-fi electronic music, {instruments}, {mood} mood, {tempo} BPM, futuristic atmosphere",
    },
    "sad": {
        "name": "悲伤",
        "keywords": ["悲伤", "难过", "离别", "哭泣", "遗憾", "孤独", "回忆"],
        "instruments": ["钢琴", "大提琴", "小提琴", "人声吟唱"],
        "tempo_range": (50, 75),
        "mood": "悲伤/深情",
        "template": "sad emotional music, {instruments}, {mood} mood, {tempo} BPM, melancholic",
    },
    "comedy": {
        "name": "搞笑",
        "keywords": ["搞笑", "滑稽", "喜剧", "恶搞", "欢乐", "俏皮", "幽默"],
        "instruments": ["木琴", "小号", "班卓琴", "口哨", "打击乐"],
        "tempo_range": (100, 140),
        "mood": "滑稽/欢乐",
        "template": "comedy music, {instruments}, {mood} mood, {tempo} BPM, playful and funny",
    },
}


# ============================================================
# Caption数据结构
# ============================================================

@dataclass
class MusicCaption:
    """音乐Caption"""
    style: str
    style_name: str
    prompt: str
    bpm: int
    mood: str
    instruments: List[str]
    duration: int = 30  # 秒
    keywords: List[str] = field(default_factory=list)
    confidence: float = 0.0  # 风格匹配度 0-1


@dataclass
class CaptionConfig:
    """Caption生成配置"""
    duration: int = 30
    default_bpm: int = 100
    max_keywords: int = 5
    include_instruments: bool = True
    include_mood: bool = True
    language: str = "en"  # en / zh


# ============================================================
# 风格检测
# ============================================================

def detect_style_from_text(text: str) -> List[Tuple[str, float]]:
    """
    从文本（剧本/提示词）检测音乐风格

    Returns: [(style_id, confidence), ...] 按置信度排序
    """
    text_lower = text.lower()
    scores = {}

    for style_id, style in MUSIC_STYLES.items():
        score = 0
        for kw in style["keywords"]:
            if kw.lower() in text_lower:
                score += 1
        if score > 0:
            scores[style_id] = score / len(style["keywords"])

    # 排序
    sorted_styles = sorted(scores.items(), key=lambda x: x[1], reverse=True)
    return sorted_styles if sorted_styles else [("daily", 0.3)]


def detect_style_from_scene(scene_type: str, emotion: str = "") -> str:
    """
    从场景类型和情绪检测音乐风格

    Args:
        scene_type: 场景类型（动作/对话/风景/回忆等）
        emotion: 情绪标签
    """
    scene_map = {
        "action": "battle",
        "fight": "battle",
        "chase": "battle",
        "dialogue": "daily",
        "conversation": "daily",
        "landscape": "healing",
        "scenery": "scifi",
        "memory": "sad",
        "flashback": "sad",
        "climax": "epic",
        "ending": "healing",
        "opening": "epic",
        "mystery": "suspense",
        "horror": "horror",
        "romance": "romantic",
        "comedy": "comedy",
    }

    # 情绪优先
    emotion_map = {
        "happy": "daily",
        "sad": "sad",
        "angry": "battle",
        "fear": "horror",
        "surprise": "suspense",
        "love": "romantic",
        "excited": "epic",
        "calm": "healing",
    }

    if emotion and emotion.lower() in emotion_map:
        return emotion_map[emotion.lower()]

    return scene_map.get(scene_type.lower(), "daily")


# ============================================================
# Caption生成
# ============================================================

def generate_caption(
    style: str,
    config: Optional[CaptionConfig] = None,
    custom_keywords: Optional[List[str]] = None,
) -> MusicCaption:
    """
    生成音乐Caption

    Args:
        style: 风格ID
        config: 配置
        custom_keywords: 自定义关键词
    """
    config = config or CaptionConfig()
    style_info = MUSIC_STYLES.get(style, MUSIC_STYLES["daily"])

    # BPM
    bpm_min, bpm_max = style_info["tempo_range"]
    bpm = config.default_bpm if bpm_min <= config.default_bpm <= bpm_max else (bpm_min + bpm_max) // 2

    # 乐器
    instruments = style_info["instruments"][:3] if config.include_instruments else []
    instruments_str = ", ".join(instruments)

    # 关键词
    keywords = (custom_keywords or style_info["keywords"])[:config.max_keywords]

    # 生成prompt
    template = style_info["template"]
    prompt = template.format(
        instruments=instruments_str,
        mood=style_info["mood"] if config.include_mood else "",
        tempo=bpm,
    )

    # 中文版本
    if config.language == "zh":
        prompt = f"{style_info['name']}音乐，{instruments_str}，{style_info['mood']}，{bpm}BPM"

    return MusicCaption(
        style=style,
        style_name=style_info["name"],
        prompt=prompt,
        bpm=bpm,
        mood=style_info["mood"],
        instruments=instruments,
        duration=config.duration,
        keywords=keywords,
        confidence=1.0,
    )


def generate_captions_for_scene(
    scene_description: str,
    emotion: str = "",
    config: Optional[CaptionConfig] = None,
) -> List[MusicCaption]:
    """
    为场景生成多个风格的Caption（供用户选择）

    Returns: 按匹配度排序的Caption列表
    """
    config = config or CaptionConfig()

    # 检测风格
    detected = detect_style_from_text(scene_description)
    primary_style = detected[0][0] if detected else "daily"

    # 生成主风格 + 备选风格
    styles_to_generate = [primary_style]
    for sid, _ in detected[1:4]:
        if sid not in styles_to_generate:
            styles_to_generate.append(sid)

    # 补充常用备选
    for sid in ["healing", "epic", "suspense"]:
        if sid not in styles_to_generate and len(styles_to_generate) < 5:
            styles_to_generate.append(sid)

    captions = []
    for sid in styles_to_generate:
        cap = generate_caption(sid, config)
        # 设置置信度
        for d_sid, conf in detected:
            if d_sid == sid:
                cap.confidence = round(conf, 2)
                break
        captions.append(cap)

    return sorted(captions, key=lambda c: c.confidence, reverse=True)


def generate_bgm_caption(
    video_description: str,
    duration: int = 30,
) -> MusicCaption:
    """
    为视频生成BGM caption（便捷函数）
    """
    config = CaptionConfig(duration=duration)
    styles = detect_style_from_text(video_description)
    style = styles[0][0] if styles else "daily"
    return generate_caption(style, config)


def generate_sfx_caption(effect_type: str) -> str:
    """
    生成音效caption

    Args:
        effect_type: 音效类型（footstep/door/explosion/whoosh等）
    """
    sfx_map = {
        "footstep": "footstep sound on hard surface, clear and crisp",
        "door": "door creaking open, wooden door",
        "explosion": "explosion sound, deep boom with debris",
        "whoosh": "whoosh sound effect, fast movement",
        "punch": "punch impact sound, hard hit",
        "sword": "sword slash sound, metallic whoosh",
        "rain": "rain falling, ambient rain sound",
        "thunder": "thunder rumble, distant thunder",
        "wind": "wind howling, strong wind",
        "fire": "fire burning, crackling flames",
        "water": "water splashing, liquid sound",
        "bell": "bell ringing, clear bell tone",
        "alarm": "alarm beeping, emergency alarm",
        "crowd": "crowd murmuring, people talking",
        "silence": "ambient silence, subtle room tone",
    }
    return sfx_map.get(effect_type.lower(), f"{effect_type} sound effect")


# ============================================================
# 工具函数
# ============================================================

def list_styles() -> List[Dict]:
    """列出所有音乐风格"""
    return [{"id": k, "name": v["name"], "mood": v["mood"],
             "tempo_range": v["tempo_range"], "keywords": v["keywords"][:5]}
            for k, v in MUSIC_STYLES.items()]


def caption_to_dict(caption: MusicCaption) -> Dict:
    """Caption转字典"""
    return {
        "style": caption.style,
        "style_name": caption.style_name,
        "prompt": caption.prompt,
        "bpm": caption.bpm,
        "mood": caption.mood,
        "instruments": caption.instruments,
        "duration": caption.duration,
        "keywords": caption.keywords,
        "confidence": caption.confidence,
    }
