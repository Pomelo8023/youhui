# -*- coding: utf-8 -*-
"""
柚绘 - 角色声音绑定模式
借鉴ArcReel character_voice.py
两种绑定方式：
- prompt（软约束）：把角色voice_style写入提示词做软约束
- reference_audio（硬约束）：把已录的参考音频随请求挂给视频模型，跨片段原声一致
"""
from __future__ import annotations
import logging
from typing import Literal, Optional, Dict, Any, List
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)

CharacterVoiceBinding = Literal["prompt", "reference_audio"]
DEFAULT_BINDING: CharacterVoiceBinding = "prompt"

VALID_BINDINGS = frozenset(["prompt", "reference_audio"])

PROJECT_FIELD = "character_voice_binding"


@dataclass
class VoiceBindingConfig:
    """角色声音绑定配置"""
    mode: CharacterVoiceBinding = DEFAULT_BINDING  # prompt / reference_audio
    # 每个角色的参考音频路径（reference_audio模式下使用）
    character_audio_refs: Dict[str, str] = field(default_factory=dict)
    # 每个角色的音色描述（prompt模式下使用）
    character_voice_styles: Dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "mode": self.mode,
            "character_audio_refs": self.character_audio_refs,
            "character_voice_styles": self.character_voice_styles,
        }

    @classmethod
    def from_dict(cls, data: Optional[dict]) -> "VoiceBindingConfig":
        if not data:
            return cls()
        mode = data.get("mode", DEFAULT_BINDING)
        if mode not in VALID_BINDINGS:
            mode = DEFAULT_BINDING
        return cls(
            mode=mode,
            character_audio_refs=data.get("character_audio_refs", {}),
            character_voice_styles=data.get("character_voice_styles", {}),
        )


class VoiceBindingManager:
    """角色声音绑定管理器"""

    def __init__(self):
        self.config = VoiceBindingConfig()

    def set_mode(self, mode: CharacterVoiceBinding) -> bool:
        """设置绑定模式"""
        if mode not in VALID_BINDINGS:
            return False
        self.config.mode = mode
        logger.info(f"角色声音绑定模式切换为: {mode}")
        return True

    def bind_character_audio(self, character_name: str, audio_path: str) -> None:
        """绑定角色参考音频（reference_audio模式）"""
        self.config.character_audio_refs[character_name] = audio_path
        logger.info(f"角色「{character_name}」绑定参考音频: {audio_path}")

    def set_character_voice_style(self, character_name: str, voice_style: str) -> None:
        """设置角色音色描述（prompt模式）"""
        self.config.character_voice_styles[character_name] = voice_style
        logger.info(f"角色「{character_name}」音色描述: {voice_style}")

    def get_audio_references(self, character_names: List[str]) -> List[str]:
        """获取指定角色列表的参考音频URL列表（按顺序）"""
        refs = []
        for name in character_names:
            audio = self.config.character_audio_refs.get(name, "")
            if audio:
                refs.append(audio)
        return refs

    def build_voice_prompt(self, character_names: List[str]) -> str:
        """
        构建声音约束提示词（prompt模式下使用）。
        把每个角色的音色描述写入提示词。
        """
        if not character_names:
            return ""
        parts = []
        for name in character_names:
            style = self.config.character_voice_styles.get(name, "")
            if style:
                parts.append(f"角色{name}的声音：{style}")
        if parts:
            return "声音设定：" + "；".join(parts)
        return ""

    def get_generation_params(self, character_names: List[str]) -> Dict[str, Any]:
        """
        获取生成参数中的声音相关字段。
        根据当前模式返回不同参数：
        - prompt模式：返回 voice_prompt 文本
        - reference_audio模式：返回 audio_refs 音频URL列表
        """
        if self.config.mode == "reference_audio":
            audio_refs = self.get_audio_references(character_names)
            return {
                "voice_mode": "reference_audio",
                "audio_refs": audio_refs,
            }
        else:
            return {
                "voice_mode": "prompt",
                "voice_prompt": self.build_voice_prompt(character_names),
            }

    def get_status(self) -> dict:
        """获取当前状态"""
        return {
            "mode": self.config.mode,
            "bound_characters": list(self.config.character_audio_refs.keys()),
            "voice_style_count": len(self.config.character_voice_styles),
            "valid_modes": list(VALID_BINDINGS),
            "default_mode": DEFAULT_BINDING,
        }


# 全局单例
_manager: Optional[VoiceBindingManager] = None

def get_voice_binding_manager() -> VoiceBindingManager:
    global _manager
    if _manager is None:
        _manager = VoiceBindingManager()
    return _manager
