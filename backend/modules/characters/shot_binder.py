# -*- coding: utf-8 -*-
"""
柚绘 - 分镜一致性绑定器
将提取的角色卡、场景卡、道具卡与分镜自动绑定，
生成时自动注入参考图，实现一致性锁定。
"""
import re
import logging
from typing import List, Dict, Optional, Any
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)


@dataclass
class BoundShot:
    """绑定后的分镜 - 包含一致性锁定信息"""
    shot_id: str
    shot_number: int
    description: str = ""
    dialogue: str = ""
    characters: List[str] = field(default_factory=list)       # 出场角色名
    scene: str = ""                                           # 场景名
    props: List[str] = field(default_factory=list)            # 使用的道具
    character_references: Dict[str, List[str]] = field(default_factory=dict)  # 角色->参考图路径
    scene_reference: str = ""                                 # 场景参考图
    prop_references: Dict[str, str] = field(default_factory=dict)  # 道具->参考图
    generation_prompt: str = ""                               # 注入一致性信息后的生成提示词

    def to_dict(self) -> dict:
        return {
            "shot_id": self.shot_id,
            "shot_number": self.shot_number,
            "description": self.description,
            "dialogue": self.dialogue,
            "characters": self.characters,
            "scene": self.scene,
            "props": self.props,
            "character_references": self.character_references,
            "scene_reference": self.scene_reference,
            "prop_references": self.prop_references,
            "generation_prompt": self.generation_prompt,
        }


class ShotBinder:
    """分镜一致性绑定器"""

    def __init__(self):
        self.character_aliases = {}  # 别名映射：别名->标准名

    def _find_characters_in_text(self, text: str, character_names: List[str]) -> List[str]:
        """从分镜文本中找出出现的角色"""
        found = []
        for name in character_names:
            if name in text:
                found.append(name)
            # 检查别名
            for alias, std_name in self.character_aliases.items():
                if alias in text and std_name not in found:
                    found.append(std_name)
        return found

    def _find_scene_in_text(self, text: str, scene_names: List[str]) -> str:
        """从分镜文本中找出场景"""
        for name in scene_names:
            if name in text:
                return name
        # 简单关键词匹配
        scene_keywords = {
            "室内": "室内", "室外": "室外",
            "白天": "白天", "夜晚": "夜晚", "黄昏": "黄昏", "清晨": "清晨",
            "教室": "教室", "办公室": "办公室", "街道": "街道", "家": "家中",
            "医院": "医院", "餐厅": "餐厅", "公园": "公园",
        }
        for kw, scene in scene_keywords.items():
            if kw in text:
                return scene
        return ""

    def _build_generation_prompt(
        self,
        shot: Dict[str, Any],
        characters: List[Dict[str, Any]],
        scene: Optional[Dict[str, Any]],
    ) -> str:
        """构建注入一致性信息的生成提示词"""
        parts = []

        # 原始描述
        desc = shot.get("description", "") or shot.get("prompt", "")
        if desc:
            parts.append(desc)

        # 角色一致性描述
        shot_chars = shot.get("characters", [])
        for char in characters:
            if char.get("name") in shot_chars:
                appearance = char.get("appearance", "")
                clothing = char.get("clothing", "")
                if appearance:
                    parts.append(f"{char['name']}: {appearance}")
                if clothing:
                    parts.append(f"wearing {clothing}")

        # 场景描述
        if scene:
            location = scene.get("location", "")
            atmosphere = scene.get("atmosphere", "")
            if location:
                parts.append(f"scene: {location}")
            if atmosphere:
                parts.append(f"atmosphere: {atmosphere}")

        # 一致性要求
        parts.append("maintain character consistency with reference images")
        parts.append("same character design throughout")

        return ", ".join(parts)

    def bind(
        self,
        shots: List[Dict[str, Any]],
        characters: List[Dict[str, Any]],
        scenes: List[Dict[str, Any]],
        props: List[Dict[str, Any]],
    ) -> List[BoundShot]:
        """
        将角色/场景/道具与分镜绑定。

        Args:
            shots: 分镜列表（每个分镜需有description/dialogue）
            characters: 角色卡列表
            scenes: 场景卡列表
            props: 道具卡列表

        Returns:
            绑定后的分镜列表
        """
        char_names = [c.get("name", "") for c in characters if c.get("name")]
        scene_names = [s.get("name", "") for s in scenes if s.get("name")]
        prop_names = [p.get("name", "") for p in props if p.get("name")]

        # 建立角色参考图映射
        char_ref_map = {}
        for c in characters:
            name = c.get("name", "")
            refs = c.get("reference_images", [])
            if name and refs:
                char_ref_map[name] = refs

        # 建立场景参考图映射
        scene_ref_map = {}
        for s in scenes:
            name = s.get("name", "")
            ref = s.get("reference_image", "")
            if name and ref:
                scene_ref_map[name] = ref

        bound_shots = []
        for i, shot in enumerate(shots):
            shot_text = (shot.get("description", "") or "") + " " + (shot.get("dialogue", "") or "")

            # 识别出场角色
            shot_chars = self._find_characters_in_text(shot_text, char_names)
            # 识别场景
            shot_scene = self._find_scene_in_text(shot_text, scene_names)
            # 识别道具
            shot_props = [p for p in prop_names if p in shot_text]

            # 查找角色卡详情
            shot_char_cards = [c for c in characters if c.get("name") in shot_chars]
            # 查找场景卡详情
            shot_scene_card = next((s for s in scenes if s.get("name") == shot_scene), None)

            # 构建生成提示词
            gen_prompt = self._build_generation_prompt(shot, shot_char_cards, shot_scene_card)

            bound = BoundShot(
                shot_id=shot.get("id", f"shot_{i+1}"),
                shot_number=i + 1,
                description=shot.get("description", ""),
                dialogue=shot.get("dialogue", ""),
                characters=shot_chars,
                scene=shot_scene,
                props=shot_props,
                character_references={n: char_ref_map.get(n, []) for n in shot_chars},
                scene_reference=scene_ref_map.get(shot_scene, ""),
                generation_prompt=gen_prompt,
            )
            bound_shots.append(bound)

        logger.info(f"绑定完成: {len(bound_shots)}个分镜, 平均每镜{len(shot_chars)}个角色")
        return bound_shots


# 全局单例
_binder: Optional[ShotBinder] = None


def get_shot_binder() -> ShotBinder:
    global _binder
    if _binder is None:
        _binder = ShotBinder()
    return _binder
