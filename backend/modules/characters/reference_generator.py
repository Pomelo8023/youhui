# -*- coding: utf-8 -*-
"""
柚绘 - 角色参考图生成器
为每个角色卡生成多角度参考图（正面/侧面/半身），用于一致性锁定。
生成的图片保存到素材库，后续分镜生成时自动注入参考图。
"""
import os
import time
import logging
from pathlib import Path
from typing import List, Dict, Optional, Any
from dataclasses import dataclass

logger = logging.getLogger(__name__)

# 参考图保存目录
from core.runtime_paths import writable_dir

BACKEND_DIR = Path(__file__).parent.parent.parent
# 打包版 _MEIPASS 退出即删，必须落到 exe 同级可写目录（与 /data 静态挂载一致）
REFERENCE_DIR = writable_dir("data/character_references")

# 多角度预设
ANGLES = [
    {"id": "front", "name": "正面", "prompt": "front view, facing camera, full face visible"},
    {"id": "side", "name": "侧面", "prompt": "side profile view, 90 degree angle"},
    {"id": "half", "name": "半身", "prompt": "upper body shot, waist up"},
]


@dataclass
class GeneratedReference:
    """生成的参考图"""
    character_name: str
    angle: str
    angle_name: str
    image_path: str
    image_url: str = ""
    prompt: str = ""
    success: bool = True
    error: str = ""


class ReferenceGenerator:
    """角色参考图生成器"""

    def __init__(self, image_adapter=None):
        """
        Args:
            image_adapter: 图像生成适配器。如果为None，使用Agnes Image API。
        """
        self.image_adapter = image_adapter

    def _build_prompt(self, character_card: Dict[str, Any], angle: Dict[str, str]) -> str:
        """构建角色参考图提示词"""
        parts = []
        # 角色描述
        appearance = character_card.get("appearance", "")
        clothing = character_card.get("clothing", "")
        if appearance:
            parts.append(appearance)
        if clothing:
            parts.append(f"wearing {clothing}")
        # 角度
        parts.append(angle["prompt"])
        # 质量要求
        parts.append("character reference sheet, detailed face, consistent character design")
        parts.append("high quality, detailed, clean background, studio lighting")
        parts.append("white background, full character in frame")
        return ", ".join(parts)

    def _get_image_adapter(self):
        """获取图像适配器"""
        if self.image_adapter:
            return self.image_adapter
        from adapters.agnes_image_adapter import AgnesImageAdapter
        from utils.key_pool import get_key_pool
        pool = get_key_pool()
        api_key = pool.get_current_key()
        if not api_key:
            raise RuntimeError("没有可用的API密钥，请先在设置中添加密钥")
        return AgnesImageAdapter(api_key=api_key)

    def generate_for_character(
        self,
        character_card: Dict[str, Any],
        angles: Optional[List[str]] = None,
        size: str = "1K",
        ratio: str = "3:4",
    ) -> List[GeneratedReference]:
        """
        为单个角色生成多角度参考图。

        Args:
            character_card: 角色卡字典
            angles: 要生成的角度ID列表，None表示全部
            size: 图像尺寸档位
            ratio: 宽高比

        Returns:
            生成的参考图列表
        """
        name = character_card.get("name", "unknown")
        results = []
        target_angles = [a for a in ANGLES if angles is None or a["id"] in angles]

        adapter = self._get_image_adapter()

        for angle in target_angles:
            prompt = self._build_prompt(character_card, angle)
            try:
                logger.info(f"生成角色参考图: {name} - {angle['name']}")
                result = adapter.generate(
                    prompt=prompt,
                    size=size,
                    ratio=ratio,
                )
                # 保存图片
                timestamp = int(time.time())
                safe_name = "".join(c for c in name if c.isalnum() or c in '\u4e00-\u9fff')[:20]
                filename = f"{safe_name}_{angle['id']}_{timestamp}.png"
                save_path = REFERENCE_DIR / filename

                # result可能是url或base64
                image_url = ""
                if isinstance(result, dict):
                    image_url = result.get("url", "") or result.get("local_path", "")
                    if result.get("b64_json"):
                        import base64
                        img_data = base64.b64decode(result["b64_json"])
                        save_path.write_bytes(img_data)
                    elif result.get("url"):
                        # 下载URL到本地
                        import urllib.request
                        try:
                            urllib.request.urlretrieve(result["url"], str(save_path))
                        except Exception as de:
                            logger.warning(f"下载参考图失败: {de}")
                elif isinstance(result, str) and result.startswith("http"):
                    image_url = result
                    import urllib.request
                    urllib.request.urlretrieve(result, str(save_path))
                elif isinstance(result, str) and len(result) > 100:
                    import base64
                    img_data = base64.b64decode(result)
                    save_path.write_bytes(img_data)

                # 生成本地 /data URL，让前端能直接显示
                try:
                    rel = save_path.relative_to(REFERENCE_DIR.parent)
                    image_url = "/data/" + str(rel).replace("\\", "/")
                except Exception:
                    pass
                ref = GeneratedReference(
                    character_name=name,
                    angle=angle["id"],
                    angle_name=angle["name"],
                    image_path=str(save_path),
                    image_url=image_url,
                    prompt=prompt,
                    success=True,
                )
                results.append(ref)
                logger.info(f"  成功: {save_path}")

            except Exception as e:
                logger.error(f"  失败: {name} - {angle['name']}: {e}")
                results.append(GeneratedReference(
                    character_name=name,
                    angle=angle["id"],
                    angle_name=angle["name"],
                    image_path="",
                    prompt=prompt,
                    success=False,
                    error=str(e),
                ))

        return results

    def generate_for_all(
        self,
        characters: List[Dict[str, Any]],
        angles: Optional[List[str]] = None,
    ) -> Dict[str, List[GeneratedReference]]:
        """
        为所有角色生成参考图。

        Returns:
            {角色名: [参考图列表]}
        """
        all_results = {}
        for char in characters:
            name = char.get("name", "unknown")
            results = self.generate_for_character(char, angles)
            all_results[name] = results
        return all_results

    def bind_to_asset_library(self, references: List[GeneratedReference], character_name: str) -> bool:
        """将生成的参考图绑定到素材库"""
        try:
            from modules.assets.asset_manager import AssetPool
            pool = AssetPool()
            for ref in references:
                if ref.success and ref.image_path and os.path.exists(ref.image_path):
                    pool.register(
                        name=f"{character_name}_{ref.angle_name}",
                        asset_type="character",
                        file_path=ref.image_path,
                        metadata={
                            "character_name": character_name,
                            "angle": ref.angle,
                            "angle_name": ref.angle_name,
                        }
                    )
            return True
        except Exception as e:
            logger.error(f"绑定素材库失败: {e}")
            return False


# 全局单例
_generator: Optional[ReferenceGenerator] = None


def get_reference_generator() -> ReferenceGenerator:
    global _generator
    if _generator is None:
        _generator = ReferenceGenerator()
    return _generator
