# -*- coding: utf-8 -*-
"""
柚绘 - 参考图自动编号系统
借鉴ArcReel reference_image_numbering.py
自动把角色/场景/道具名映射为"图N"编号，生成类型声明行。
Agnes reference模式需要 <Picture N> 编号引用，本模块自动完成映射。
"""
from __future__ import annotations
import logging
from dataclasses import dataclass, field
from typing import List, Dict, Optional, Any, Sequence

logger = logging.getLogger(__name__)

# 类型描述
_TYPE_DESCRIPTIONS = {
    "character": "角色参考图",
    "scene": "场景参考图",
    "prop": "道具参考图",
    "product": "产品参考图",
    "previous_storyboard": "上一镜参考图（仅参考构图与色调）",
}

# 编号上限（Agnes Flash最多5张参考图）
MAX_REFERENCE_IMAGES = 5


@dataclass
class ReferenceImageSlot:
    """一张实际随请求发出的参考图"""
    role: str          # character/scene/prop/product/previous_storyboard
    name: str          # 资产名
    image_url: str     # 图片URL或本地路径
    picture_index: int = 0  # 编号（从1开始）
    description: str = ""   # 类型描述

    def to_dict(self) -> dict:
        return {
            "role": self.role,
            "name": self.name,
            "image_url": self.image_url,
            "picture_index": self.picture_index,
            "description": self.description,
        }


class ReferenceNumbering:
    """参考图自动编号器"""

    def __init__(self, max_images: int = MAX_REFERENCE_IMAGES):
        self.max_images = max_images

    def build_slots(
        self,
        characters: List[Dict[str, Any]],
        scenes: Optional[List[Dict[str, Any]]] = None,
        props: Optional[List[Dict[str, Any]]] = None,
        previous_storyboard_url: str = "",
    ) -> tuple[List[ReferenceImageSlot], List[str]]:
        """
        构建参考图槽位列表，自动编号。

        Returns:
            (slots, warnings) - 槽位列表和警告列表
        """
        slots: List[ReferenceImageSlot] = []
        warnings: List[str] = []
        idx = 1

        # 1. 角色参考图（优先）
        for char in characters:
            if idx > self.max_images:
                warnings.append(f"参考图超过{self.max_images}张上限，角色「{char.get('name','')}」被丢弃")
                break
            ref_imgs = self._get_ref_images(char)
            if not ref_imgs:
                continue
            slots.append(ReferenceImageSlot(
                role="character",
                name=char.get("name", ""),
                image_url=ref_imgs[0],
                picture_index=idx,
                description=_TYPE_DESCRIPTIONS["character"],
            ))
            idx += 1

        # 2. 场景参考图
        for scene in (scenes or []):
            if idx > self.max_images:
                warnings.append(f"参考图超过{self.max_images}张上限，场景「{scene.get('name','')}」被丢弃")
                break
            ref_imgs = self._get_ref_images(scene)
            if not ref_imgs:
                continue
            slots.append(ReferenceImageSlot(
                role="scene",
                name=scene.get("name", ""),
                image_url=ref_imgs[0],
                picture_index=idx,
                description=_TYPE_DESCRIPTIONS["scene"],
            ))
            idx += 1

        # 3. 道具参考图
        for prop in (props or []):
            if idx > self.max_images:
                warnings.append(f"参考图超过{self.max_images}张上限，道具「{prop.get('name','')}」被丢弃")
                break
            ref_imgs = self._get_ref_images(prop)
            if not ref_imgs:
                continue
            slots.append(ReferenceImageSlot(
                role="prop",
                name=prop.get("name", ""),
                image_url=ref_imgs[0],
                picture_index=idx,
                description=_TYPE_DESCRIPTIONS["prop"],
            ))
            idx += 1

        # 4. 上一镜尾帧（最后放）
        if previous_storyboard_url and idx <= self.max_images:
            slots.append(ReferenceImageSlot(
                role="previous_storyboard",
                name="previous_storyboard",
                image_url=previous_storyboard_url,
                picture_index=idx,
                description=_TYPE_DESCRIPTIONS["previous_storyboard"],
            ))
            idx += 1

        return slots, warnings

    def render_declaration(self, slots: List[ReferenceImageSlot]) -> str:
        """
        渲染类型声明行（YAML风格），插入到提示词开头。
        示例：
        Reference_Images:
        - Picture 1: 角色参考图（小美）
        - Picture 2: 场景参考图（校园教室）
        """
        if not slots:
            return ""
        lines = ["Reference_Images:"]
        for slot in slots:
            lines.append(f"- Picture {slot.picture_index}: {slot.description}（{slot.name}）")
        return "\n".join(lines)

    def render_prompt_with_refs(
        self,
        base_prompt: str,
        slots: List[ReferenceImageSlot],
        character_names: Optional[List[str]] = None,
    ) -> str:
        """
        在提示词中自动把角色名替换为 <Picture N> 引用。
        例如："小美站在教室里" -> "以<Picture 1>中的角色为准，小美站在教室里"
        """
        if not slots:
            return base_prompt

        # 构建名称到编号的映射
        name_to_pic: Dict[str, int] = {}
        for slot in slots:
            if slot.role in ("character", "prop", "product"):
                name_to_pic[slot.name] = slot.picture_index

        result = base_prompt

        # 为每个有参考图的角色/道具添加引用声明
        ref_prefixes = []
        for slot in slots:
            if slot.role == "character":
                ref_prefixes.append(f"以<Picture {slot.picture_index}>中的角色外观为准")
            elif slot.role == "scene":
                ref_prefixes.append(f"以<Picture {slot.picture_index}>中的场景为参考")
            elif slot.role == "prop":
                ref_prefixes.append(f"以<Picture {slot.picture_index}>中的道具为参考")
            elif slot.role == "previous_storyboard":
                ref_prefixes.append(f"以上一镜<Picture {slot.picture_index}>的构图和色调为参考")

        if ref_prefixes:
            declaration = self.render_declaration(slots)
            result = f"{declaration}\n\n{'; '.join(ref_prefixes)}。\n\n{result}"

        return result

    def get_image_urls(self, slots: List[ReferenceImageSlot]) -> List[str]:
        """从槽位列表提取图片URL列表（按编号排序）"""
        return [slot.image_url for slot in sorted(slots, key=lambda s: s.picture_index)]

    def _get_ref_images(self, asset: Dict[str, Any]) -> List[str]:
        """从资产字典中提取参考图URL"""
        urls: List[str] = []
        # 新格式：referenceImages数组
        if asset.get("referenceImages") and isinstance(asset["referenceImages"], list):
            urls.extend([u for u in asset["referenceImages"] if u])
        # 旧格式兼容
        for key in ("referenceImage", "imageUrl", "imagePath", "avatar"):
            if asset.get(key) and asset[key] not in urls:
                urls.append(asset[key])
        return urls


# 全局单例
_numbering: Optional[ReferenceNumbering] = None

def get_reference_numbering() -> ReferenceNumbering:
    global _numbering
    if _numbering is None:
        _numbering = ReferenceNumbering()
    return _numbering
