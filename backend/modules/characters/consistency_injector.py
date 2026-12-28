# -*- coding: utf-8 -*-
"""
柚绘 - 一致性注入器
在视频/图像生成时，自动注入角色参考图、场景参考图、一致性提示词。
支持两种后端：
1. Agnes Video reference模式 - 把参考图URL作为images传递，提示词用<Picture N>指代
2. ComfyUI工作流 - 通过param_mapping注入到LoadImage节点
"""
import os
import base64
import logging
from pathlib import Path
from typing import List, Dict, Optional, Any, Tuple
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)

from core.runtime_paths import writable_dir

BACKEND_DIR = Path(__file__).parent.parent.parent
REFERENCE_DIR = writable_dir("data/character_references")


@dataclass
class ConsistencyConfig:
    """一致性配置"""
    enable_character_lock: bool = True      # 角色一致性锁定
    enable_scene_lock: bool = True          # 场景一致性锁定
    enable_prop_lock: bool = False          # 道具一致性锁定（实验性）
    max_reference_images: int = 5           # 最大参考图数量（Agnes限制5张）
    reference_strength: float = 0.8         # 参考强度 0-1
    inject_prompt_suffix: bool = True       # 是否在提示词后追加一致性描述


@dataclass
class InjectionResult:
    """注入结果"""
    prompt: str = ""                        # 增强后的提示词
    ref_images: List[str] = field(default_factory=list)  # 参考图列表（URL或路径）
    mode: str = "text"                      # 生成模式 text/reference/keyframe
    extra_params: Dict[str, Any] = field(default_factory=dict)
    character_names: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "prompt": self.prompt,
            "ref_images": self.ref_images,
            "mode": self.mode,
            "extra_params": self.extra_params,
            "character_names": self.character_names,
            "warnings": self.warnings,
        }


class ConsistencyInjector:
    """一致性注入器"""

    def __init__(self, config: Optional[ConsistencyConfig] = None):
        self.config = config or ConsistencyConfig()

    def _image_path_to_url(self, image_path: str) -> Tuple[str, bool]:
        """
        将本地图片路径转换为可用的引用。
        返回 (引用值, 是否为URL)。
        Agnes需要公开URL，本地路径只能用于ComfyUI。
        """
        if not image_path:
            return "", False
        # 已经是URL
        if image_path.startswith(("http://", "https://", "data:")):
            return image_path, True
        # 本地文件 - 检查是否存在
        if os.path.exists(image_path):
            return image_path, False
        return "", False

    def _build_character_prompt_segment(self, character: Dict[str, Any], picture_index: int) -> str:
        """构建角色提示词片段，用<Picture N>指代参考图"""
        name = character.get("name", "角色")
        appearance = character.get("appearance", "")
        clothing = character.get("clothing", "")

        parts = [f"<Picture {picture_index}> is {name}"]
        if appearance:
            parts.append(appearance)
        if clothing:
            parts.append(f"wearing {clothing}")
        return ", ".join(parts)

    def inject_for_agnes(
        self,
        prompt: str,
        characters: List[Dict[str, Any]],
        scene: Optional[Dict[str, Any]] = None,
        props: List[Dict[str, Any]] = None,
    ) -> InjectionResult:
        """
        为Agnes Video注入一致性参数。
        Agnes reference模式：images参数传参考图URL，提示词用<Picture N>指代。
        """
        result = InjectionResult(prompt=prompt, mode="reference")
        ref_images = []
        picture_index = 1
        prompt_segments = []

        # 注入角色参考图
        if self.config.enable_character_lock:
            for char in characters:
                refs = char.get("reference_images", [])
                if refs and picture_index <= self.config.max_reference_images:
                    # 取第一张参考图（正面）
                    ref_path = refs[0] if isinstance(refs, list) else refs
                    ref_val, is_url = self._image_path_to_url(ref_path)
                    if ref_val:
                        if not is_url:
                            result.warnings.append(
                                f"角色{char.get('name')}的参考图是本地文件，"
                                f"Agnes需要公开URL。请先上传到图床或使用ComfyUI工作流。"
                            )
                        ref_images.append(ref_val)
                        segment = self._build_character_prompt_segment(char, picture_index)
                        prompt_segments.append(segment)
                        result.character_names.append(char.get("name", ""))
                        picture_index += 1

        # 注入场景参考图
        if self.config.enable_scene_lock and scene and picture_index <= self.config.max_reference_images:
            scene_ref = scene.get("reference_image", "")
            if scene_ref:
                ref_val, is_url = self._image_path_to_url(scene_ref)
                if ref_val:
                    if not is_url:
                        result.warnings.append(f"场景参考图是本地文件，Agnes需要公开URL。")
                    ref_images.append(ref_val)
                    scene_name = scene.get("name", "场景")
                    prompt_segments.append(f"<Picture {picture_index}> is the scene: {scene_name}")
                    picture_index += 1

        # 构建最终提示词
        if prompt_segments and self.config.inject_prompt_suffix:
            consistency_desc = "; ".join(prompt_segments)
            result.prompt = f"{prompt}. {consistency_desc}. Maintain character consistency."
        else:
            result.prompt = prompt

        result.ref_images = ref_images
        if not ref_images:
            result.mode = "text"
            result.warnings.append("没有可用的参考图，回退到text模式")

        return result

    def inject_for_comfyui(
        self,
        prompt: str,
        characters: List[Dict[str, Any]],
        scene: Optional[Dict[str, Any]] = None,
        props: List[Dict[str, Any]] = None,
    ) -> InjectionResult:
        """
        为ComfyUI工作流注入一致性参数。
        本地文件路径可以直接用于LoadImage节点。
        """
        result = InjectionResult(prompt=prompt, mode="text")
        ref_images = []
        prompt_segments = []

        # 角色参考图 - ComfyUI用本地路径
        if self.config.enable_character_lock:
            for char in characters:
                refs = char.get("reference_images", [])
                if refs:
                    ref_path = refs[0] if isinstance(refs, list) else refs
                    if os.path.exists(ref_path):
                        ref_images.append(ref_path)
                        name = char.get("name", "")
                        appearance = char.get("appearance", "")
                        if appearance:
                            prompt_segments.append(f"{name}: {appearance}")
                        result.character_names.append(name)

        # 场景参考图
        if self.config.enable_scene_lock and scene:
            scene_ref = scene.get("reference_image", "")
            if scene_ref and os.path.exists(scene_ref):
                ref_images.append(scene_ref)

        # 增强提示词
        if prompt_segments and self.config.inject_prompt_suffix:
            consistency_desc = ", ".join(prompt_segments)
            result.prompt = f"{prompt}, {consistency_desc}, consistent character design"
        else:
            result.prompt = prompt

        result.ref_images = ref_images
        result.extra_params = {
            "ref_images": ref_images,
            "character_names": result.character_names,
        }
        return result

    def inject(
        self,
        prompt: str,
        characters: List[Dict[str, Any]],
        scene: Optional[Dict[str, Any]] = None,
        props: List[Dict[str, Any]] = None,
        backend: str = "auto",
    ) -> InjectionResult:
        """
        统一注入入口。

        Args:
            prompt: 原始提示词
            characters: 角色卡列表（含reference_images）
            scene: 场景卡
            props: 道具卡列表
            backend: "agnes" / "comfyui" / "auto"（自动检测）
        """
        if backend == "auto":
            # 检测：如果所有参考图都是URL，用agnes；否则用comfyui
            all_urls = True
            for char in characters:
                refs = char.get("reference_images", [])
                for ref in refs:
                    if not ref.startswith(("http://", "https://", "data:")):
                        all_urls = False
                        break
            backend = "agnes" if all_urls else "comfyui"

        if backend == "agnes":
            return self.inject_for_agnes(prompt, characters, scene, props)
        else:
            return self.inject_for_comfyui(prompt, characters, scene, props)

    def inject_from_bound_shot(
        self,
        shot: Dict[str, Any],
        all_characters: List[Dict[str, Any]],
        all_scenes: List[Dict[str, Any]] = None,
        backend: str = "auto",
    ) -> InjectionResult:
        """
        从绑定后的分镜数据直接注入。

        Args:
            shot: 绑定后的分镜（含boundCharacters/boundScene/consistencyPrompt）
            all_characters: 所有角色卡
            all_scenes: 所有场景卡
            backend: 后端类型
        """
        # 找出场角色的完整角色卡
        shot_char_names = shot.get("boundCharacters", shot.get("characters", []))
        shot_chars = [c for c in all_characters if c.get("name") in shot_char_names]

        # 找场景卡
        shot_scene_name = shot.get("boundScene", shot.get("scene", ""))
        shot_scene = None
        if all_scenes and shot_scene_name:
            shot_scene = next((s for s in all_scenes if s.get("name") == shot_scene_name), None)

        prompt = shot.get("consistencyPrompt") or shot.get("prompt") or shot.get("description", "")

        return self.inject(prompt, shot_chars, shot_scene, backend=backend)


# 全局单例
_injector: Optional[ConsistencyInjector] = None


def get_consistency_injector() -> ConsistencyInjector:
    global _injector
    if _injector is None:
        _injector = ConsistencyInjector()
    return _injector
