# -*- coding: utf-8 -*-
"""
柚绘 - 声音一致性管理器
预设音色库，根据角色声音描述自动匹配TTS音色，实现声音一致性锁定。
支持CosyVoice等本地TTS，以及云端TTS服务。
"""
import re
import logging
from typing import List, Dict, Optional, Any
from dataclasses import dataclass, field, asdict

logger = logging.getLogger(__name__)


@dataclass
class VoicePreset:
    """音色预设"""
    voice_id: str                    # 音色ID（TTS引擎用）
    name: str                        # 显示名称
    gender: str = "neutral"          # male/female/neutral
    age_range: str = "adult"         # child/teen/adult/senior
    tone: str = "neutral"            # 音色特质：deep/bright/warm/cold/soft/energetic
    description: str = ""            # 中文描述
    tags: List[str] = field(default_factory=list)
    engine: str = "cosyvoice"        # TTS引擎
    sample_audio: str = ""           # 示例音频路径

    def to_dict(self) -> dict:
        return asdict(self)


# 预设音色库（基于CosyVoice常见音色 + 通用分类）
PRESET_VOICES: List[VoicePreset] = [
    # 男性音色
    VoicePreset("male_deep", "低沉磁性男声", "male", "adult", "deep",
                "低沉磁性，适合成熟男性、旁白、反派", ["低沉", "磁性", "成熟", "稳重", "大叔"], "cosyvoice"),
    VoicePreset("male_warm", "温暖青年男声", "male", "adult", "warm",
                "温暖阳光，适合青年男主、邻家哥哥", ["温暖", "阳光", "青年", "温柔", "男主"], "cosyvoice"),
    VoicePreset("male_energetic", "活力少年男声", "male", "teen", "energetic",
                "活力充沛，适合少年、热血角色", ["活力", "少年", "热血", "年轻", "开朗"], "cosyvoice"),
    VoicePreset("male_cold", "清冷禁欲男声", "male", "adult", "cold",
                "清冷疏离，适合高冷男主、霸总", ["清冷", "高冷", "禁欲", "疏离", "霸总"], "cosyvoice"),
    VoicePreset("male_elder", "沧桑老年男声", "male", "senior", "deep",
                "沧桑厚重，适合老年角色、长辈", ["沧桑", "老年", "长辈", "厚重", "爷爷"], "cosyvoice"),
    VoicePreset("male_funny", "诙谐搞笑男声", "male", "adult", "energetic",
                "诙谐幽默，适合喜剧角色、旁白", ["诙谐", "搞笑", "幽默", "逗比", "喜剧"], "cosyvoice"),

    # 女性音色
    VoicePreset("female_bright", "清亮少女音", "female", "teen", "bright",
                "清亮甜美，适合少女、女主", ["清亮", "甜美", "少女", "可爱", "女主"], "cosyvoice"),
    VoicePreset("female_warm", "温柔御姐音", "female", "adult", "warm",
                "温柔成熟，适合御姐、知性女性", ["温柔", "御姐", "成熟", "知性", "姐姐"], "cosyvoice"),
    VoicePreset("female_soft", "软糯萌妹音", "female", "teen", "soft",
                "软糯可爱，适合萝莉、萌系角色", ["软糯", "萌", "可爱", "萝莉", "软妹"], "cosyvoice"),
    VoicePreset("female_cold", "清冷女王音", "female", "adult", "cold",
                "清冷高贵，适合女王、女强人", ["清冷", "女王", "高贵", "女强人", "御姐"], "cosyvoice"),
    VoicePreset("female_elder", "慈祥老年女声", "female", "senior", "warm",
                "慈祥温和，适合老年女性、奶奶", ["慈祥", "老年", "奶奶", "温和", "长辈"], "cosyvoice"),
    VoicePreset("female_energetic", "活力少女音", "female", "teen", "energetic",
                "活力四射，适合元气少女", ["活力", "元气", "少女", "开朗", "热血"], "cosyvoice"),

    # 中性/旁白
    VoicePreset("neutral_narrator", "专业旁白音", "neutral", "adult", "neutral",
                "标准专业，适合旁白、解说", ["旁白", "解说", "标准", "专业", "中性"], "cosyvoice"),
    VoicePreset("neutral_child", "童声", "neutral", "child", "bright",
                "童真可爱，适合儿童角色", ["童声", "儿童", "小孩", "童真", "可爱"], "cosyvoice"),
]


class VoiceManager:
    """声音一致性管理器"""

    def __init__(self):
        self.voices = PRESET_VOICES
        self.custom_voices: Dict[str, VoicePreset] = {}  # 用户自定义音色（声音克隆）

    def list_voices(self, gender: Optional[str] = None) -> List[VoicePreset]:
        """列出可用音色"""
        result = list(self.voices) + list(self.custom_voices.values())
        if gender:
            result = [v for v in result if v.gender == gender or v.gender == "neutral"]
        return result

    def match_voice(self, description: str, gender: str = "") -> Optional[VoicePreset]:
        """
        根据声音描述自动匹配音色。

        Args:
            description: 声音描述文本，如"低沉磁性"、"清亮少女"
            gender: 性别偏好 male/female

        Returns:
            匹配的音色预设，没有匹配返回默认音色
        """
        if not description:
            # 根据性别返回默认
            if gender == "male":
                return self.get_voice("male_warm")
            elif gender == "female":
                return self.get_voice("female_bright")
            return self.get_voice("neutral_narrator")

        desc_lower = description.lower()
        best_match = None
        best_score = 0

        candidates = self.list_voices(gender if gender else None)

        for voice in candidates:
            score = 0
            # 标签匹配
            for tag in voice.tags:
                if tag in description:
                    score += 2
            # 描述匹配
            if voice.tone in desc_lower:
                score += 1
            if voice.description and any(w in description for w in voice.description):
                score += 1
            # 性别匹配加分
            if gender and voice.gender == gender:
                score += 1

            if score > best_score:
                best_score = score
                best_match = voice

        if best_match and best_score > 0:
            logger.info(f"声音匹配: '{description}' -> {best_match.name} (score={best_score})")
            return best_match

        # 没有匹配，用默认
        logger.info(f"声音未精确匹配: '{description}'，使用默认音色")
        if gender == "male":
            return self.get_voice("male_warm")
        elif gender == "female":
            return self.get_voice("female_bright")
        return self.get_voice("neutral_narrator")

    def get_voice(self, voice_id: str) -> Optional[VoicePreset]:
        """根据ID获取音色"""
        for v in self.voices:
            if v.voice_id == voice_id:
                return v
        return self.custom_voices.get(voice_id)

    def add_custom_voice(self, voice: VoicePreset):
        """添加自定义音色（声音克隆）"""
        self.custom_voices[voice.voice_id] = voice
        logger.info(f"添加自定义音色: {voice.name}")

    def assign_voice_to_character(self, character: Dict[str, Any]) -> Dict[str, Any]:
        """
        为角色自动分配音色。

        Args:
            character: 角色卡字典

        Returns:
            更新后的角色卡（添加voice_id, voice_name字段）
        """
        voice_desc = character.get("voice_description", "")
        gender = character.get("gender", "")
        voice = self.match_voice(voice_desc, gender)

        if voice:
            character["voice_id"] = voice.voice_id
            character["voice_name"] = voice.name
            character["voice_engine"] = voice.engine
        return character

    def assign_voices_to_all(self, characters: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """为所有角色分配音色"""
        for char in characters:
            self.assign_voice_to_character(char)
        return characters


# 全局单例
_voice_manager: Optional[VoiceManager] = None


def get_voice_manager() -> VoiceManager:
    global _voice_manager
    if _voice_manager is None:
        _voice_manager = VoiceManager()
    return _voice_manager
