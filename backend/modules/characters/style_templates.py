# -*- coding: utf-8 -*-
"""
柚绘 - 艺术风格提示词模板库
借鉴Toonflow art_skills
内置多种风格的角色/场景/道具/分镜提示词模板，生成时自动注入风格约束。
"""
from __future__ import annotations
import logging
from typing import Dict, List, Optional, Any
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)


@dataclass
class StyleTemplate:
    """风格模板"""
    style_id: str
    style_name: str
    description: str
    # 角色提示词前缀（注入到角色参考图生成提示词）
    character_prefix: str = ""
    # 场景提示词前缀
    scene_prefix: str = ""
    # 道具提示词前缀
    prop_prefix: str = ""
    # 分镜/视频提示词前缀
    storyboard_prefix: str = ""
    # 负面提示词
    negative_prompt: str = ""
    # 风格关键词（用于标签）
    keywords: List[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "style_id": self.style_id,
            "style_name": self.style_name,
            "description": self.description,
            "character_prefix": self.character_prefix,
            "scene_prefix": self.scene_prefix,
            "prop_prefix": self.prop_prefix,
            "storyboard_prefix": self.storyboard_prefix,
            "negative_prompt": self.negative_prompt,
            "keywords": self.keywords,
        }


# 内置风格模板（借鉴Toonflow 11种风格的核心规则）
BUILTIN_STYLES: Dict[str, StyleTemplate] = {
    "anime_90s": StyleTemplate(
        style_id="anime_90s",
        style_name="90年代复古日漫",
        description="90年代复古日系动画手绘质感，柔和暖色、流畅线条、块面阴影",
        character_prefix="90s retro anime style, hand-drawn cel animation, soft warm colors, fluid lineart, block shading, anime character design, ",
        scene_prefix="90s retro anime background, hand-painted cel animation backgrounds, soft warm color palette, nostalgic atmosphere, ",
        prop_prefix="90s retro anime style prop design, clean lineart, cel shaded, ",
        storyboard_prefix="90s retro anime aesthetic, hand-drawn animation quality, film grain, warm color grading, ",
        negative_prompt="3d render, photorealistic, modern digital art, sharp edges, cgi",
        keywords=["anime", "90s", "retro", "cel", "hand-drawn"],
    ),
    "chinese_guofeng": StyleTemplate(
        style_id="chinese_guofeng",
        style_name="中国风二次元",
        description="国风二次元造型，线条流畅，古典气质，水墨晕染",
        character_prefix="Chinese guofeng anime style, elegant traditional Chinese clothing, flowing ink lines, classical beauty, xianxia aesthetic, ",
        scene_prefix="Chinese guofeng background, traditional Chinese architecture, ink wash painting style, misty mountains, classical garden, ",
        prop_prefix="Chinese guofeng prop design, traditional Chinese artifacts, elegant craftsmanship, ",
        storyboard_prefix="Chinese guofeng anime aesthetic, ink wash atmosphere, traditional Chinese color palette, ",
        negative_prompt="western style, modern clothing, 3d render, photorealistic",
        keywords=["guofeng", "chinese", "anime", "ink", "traditional"],
    ),
    "flat_design": StyleTemplate(
        style_id="flat_design",
        style_name="扁平化设计",
        description="2D扁平化设计风格，简洁色块，无渐变，现代感",
        character_prefix="flat design illustration, 2D vector style, solid colors, no gradients, minimal shading, clean geometric shapes, ",
        scene_prefix="flat design background, 2D vector illustration, solid color blocks, minimalist composition, ",
        prop_prefix="flat design prop, 2D vector icon style, solid colors, ",
        storyboard_prefix="flat design aesthetic, 2D vector animation style, clean composition, ",
        negative_prompt="3d, photorealistic, gradients, shadows, detailed texture",
        keywords=["flat", "2d", "vector", "minimal", "modern"],
    ),
    "urban_romance": StyleTemplate(
        style_id="urban_romance",
        style_name="都市成熟言情",
        description="成熟都市言情风格，写实比例，电影感光影",
        character_prefix="mature urban romance style, realistic proportions, cinematic lighting, modern fashion, sophisticated character design, ",
        scene_prefix="urban romance background, modern cityscape, cinematic lighting, shallow depth of field, ",
        prop_prefix="urban romance prop design, modern everyday objects, realistic detail, ",
        storyboard_prefix="mature urban romance aesthetic, cinematic color grading, film-like composition, ",
        negative_prompt="chibi, super deformed, cartoonish, childish",
        keywords=["urban", "romance", "mature", "cinematic", "modern"],
    ),
    "3d_anime": StyleTemplate(
        style_id="3d_anime",
        style_name="3D动漫渲染",
        description="3D渲染动漫风格，卡通着色，柔和光照",
        character_prefix="3D anime render style, cel-shaded 3D, toon shading, soft lighting, Pixar-like quality, anime character design, ",
        scene_prefix="3D anime render background, cel-shaded environment, toon lighting, stylized 3D, ",
        prop_prefix="3D anime render prop, cel-shaded 3D object, toon material, ",
        storyboard_prefix="3D anime render aesthetic, cel-shaded animation, stylized 3D quality, ",
        negative_prompt="photorealistic, live action, raw 3d scan, uncanny valley",
        keywords=["3d", "anime", "cel-shaded", "toon", "render"],
    ),
    "3d_chinese_traditional": StyleTemplate(
        style_id="3d_chinese_traditional",
        style_name="3D中国传统",
        description="3D渲染中国传统风格，古风建筑，精致材质",
        character_prefix="3D Chinese traditional style, cel-shaded 3D, traditional Chinese clothing, elegant craftsmanship, ",
        scene_prefix="3D Chinese traditional background, ancient Chinese architecture, cel-shaded environment, ",
        prop_prefix="3D Chinese traditional prop, ancient Chinese artifacts, cel-shaded 3D, ",
        storyboard_prefix="3D Chinese traditional aesthetic, cel-shaded animation, ",
        negative_prompt="modern, western, photorealistic",
        keywords=["3d", "chinese", "traditional", "cel-shaded"],
    ),
    "clay_stopmotion": StyleTemplate(
        style_id="clay_stopmotion",
        style_name="黏土定格动画",
        description="黏土定格动画风格，手工质感，温暖色调",
        character_prefix="clay stop-motion style, handmade claymation, tactile texture, warm lighting, Aardman style, ",
        scene_prefix="clay stop-motion background, handmade miniature sets, tactile clay texture, ",
        prop_prefix="clay stop-motion prop, handmade clay object, miniature scale, ",
        storyboard_prefix="clay stop-motion aesthetic, handmade animation quality, warm color palette, ",
        negative_prompt="3d cgi, smooth render, photorealistic, digital art",
        keywords=["clay", "stopmotion", "handmade", "miniature", "warm"],
    ),
    "guofeng_cyber": StyleTemplate(
        style_id="guofeng_cyber",
        style_name="国风赛博朋克",
        description="国风赛博朋克，传统元素与未来科技融合",
        character_prefix="guofeng cyberpunk style, traditional Chinese elements fused with futuristic tech, neon lights, cyberpunk aesthetic, ",
        scene_prefix="guofeng cyberpunk background, neon-lit Chinese architecture, futuristic tech with traditional motifs, ",
        prop_prefix="guofeng cyberpunk prop, tech-infused traditional artifacts, neon glow, ",
        storyboard_prefix="guofeng cyberpunk aesthetic, neon color grading, futuristic atmosphere, ",
        negative_prompt="pure traditional, pure cyberpunk without chinese elements",
        keywords=["guofeng", "cyberpunk", "neon", "futuristic", "fusion"],
    ),
    "real_ancient": StyleTemplate(
        style_id="real_ancient",
        style_name="真人古风",
        description="真人写实古风，古装剧质感，电影级光影",
        character_prefix="photorealistic ancient Chinese style, historical drama quality, traditional Chinese costume, cinematic lighting, realistic skin texture, ",
        scene_prefix="photorealistic ancient Chinese background, historical drama set, cinematic lighting, realistic architecture, ",
        prop_prefix="photorealistic ancient Chinese prop, historical artifacts, realistic material, ",
        storyboard_prefix="photorealistic ancient Chinese aesthetic, cinematic color grading, historical drama quality, ",
        negative_prompt="anime, cartoon, 3d render, stylized",
        keywords=["realistic", "ancient", "chinese", "historical", "cinematic"],
    ),
    "real_modern": StyleTemplate(
        style_id="real_modern",
        style_name="真人现代都市",
        description="真人写实现代都市，都市剧质感",
        character_prefix="photorealistic modern urban style, contemporary drama quality, modern fashion, realistic skin, cinematic lighting, ",
        scene_prefix="photorealistic modern city background, urban environment, cinematic lighting, realistic architecture, ",
        prop_prefix="photorealistic modern prop, everyday objects, realistic material, ",
        storyboard_prefix="photorealistic modern urban aesthetic, cinematic color grading, contemporary drama quality, ",
        negative_prompt="anime, cartoon, 3d render, historical",
        keywords=["realistic", "modern", "urban", "contemporary", "cinematic"],
    ),
}


class StyleTemplateLibrary:
    """风格模板库"""

    def __init__(self):
        self.styles: Dict[str, StyleTemplate] = dict(BUILTIN_STYLES)
        self.current_style_id: str = "anime_90s"

    def list_styles(self) -> List[dict]:
        """列出所有可用风格"""
        return [s.to_dict() for s in self.styles.values()]

    def get_style(self, style_id: str) -> Optional[StyleTemplate]:
        """获取指定风格"""
        return self.styles.get(style_id)

    def set_current_style(self, style_id: str) -> bool:
        """设置当前风格"""
        if style_id in self.styles:
            self.current_style_id = style_id
            return True
        return False

    def apply_character_style(self, base_prompt: str, style_id: str = "") -> str:
        """应用角色风格前缀"""
        style = self.get_style(style_id or self.current_style_id)
        if not style:
            return base_prompt
        return f"{style.character_prefix}{base_prompt}"

    def apply_scene_style(self, base_prompt: str, style_id: str = "") -> str:
        """应用场景风格前缀"""
        style = self.get_style(style_id or self.current_style_id)
        if not style:
            return base_prompt
        return f"{style.scene_prefix}{base_prompt}"

    def apply_storyboard_style(self, base_prompt: str, style_id: str = "") -> str:
        """应用分镜风格前缀"""
        style = self.get_style(style_id or self.current_style_id)
        if not style:
            return base_prompt
        return f"{style.storyboard_prefix}{base_prompt}"

    def get_negative_prompt(self, style_id: str = "") -> str:
        """获取负面提示词"""
        style = self.get_style(style_id or self.current_style_id)
        return style.negative_prompt if style else ""


# 全局单例
_library: Optional[StyleTemplateLibrary] = None

def get_style_library() -> StyleTemplateLibrary:
    global _library
    if _library is None:
        _library = StyleTemplateLibrary()
    return _library
