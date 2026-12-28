# -*- coding: utf-8 -*-
"""
柚绘 - 角色/场景转向参考表生成
借鉴ComfyUI-OrbitSheets：用图像模型生成多视角参考表
角色：全身→面部特写→左侧→右侧→背面（5视角）
场景：正面→右侧→背面→左侧→俯视（5视角）
"""
from __future__ import annotations
import os
import time
import logging
import requests
from pathlib import Path
from typing import List, Dict, Optional, Any
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)

from core.runtime_paths import writable_dir

BACKEND_DIR = Path(__file__).parent.parent.parent
# 打包版 _MEIPASS 退出即删，必须落到 exe 同级可写目录
SHEET_DIR = writable_dir("data/turnaround_sheets")

# Agnes Image API
AGNES_BASE_URL = os.getenv("AGNES_BASE_URL", "https://apihub.agnes-ai.cn/v1")

# 角色5视角预设（借鉴OrbitSheets的hard-cut方案）
CHARACTER_VIEWS = [
    {"id": "full_body", "name": "全身", "prompt": "full body shot, standing straight, facing camera, neutral pose, full character design sheet, plain white background"},
    {"id": "face_closeup", "name": "面部特写", "prompt": "face close-up, front view, detailed facial features, plain white background"},
    {"id": "left_profile", "name": "左侧", "prompt": "left profile view, character facing left, full body, plain white background"},
    {"id": "right_profile", "name": "右侧", "prompt": "right profile view, character facing right, full body, plain white background"},
    {"id": "back_view", "name": "背面", "prompt": "back view, character facing away from camera, full body, plain white background"},
]

# 场景5视角预设
SCENE_VIEWS = [
    {"id": "front", "name": "正面", "prompt": "front view of the location, establishing shot, architectural front facade"},
    {"id": "right_side", "name": "右侧", "prompt": "right side view of the location, showing the side facade"},
    {"id": "rear", "name": "背面", "prompt": "rear view of the location, showing the back facade"},
    {"id": "left_side", "name": "左侧", "prompt": "left side view of the location, showing the side facade"},
    {"id": "topdown", "name": "俯视", "prompt": "aerial top-down view of the location, bird's eye view, showing the layout"},
]


@dataclass
class TurnaroundSheet:
    """转向参考表"""
    asset_name: str
    asset_type: str  # character / scene
    views: List[Dict[str, Any]] = field(default_factory=list)
    contact_sheet_path: str = ""  # 拼接后的网格图
    individual_paths: List[str] = field(default_factory=list)  # 单独视角图
    success: bool = False
    error: str = ""

    def to_dict(self) -> dict:
        return {
            "asset_name": self.asset_name,
            "asset_type": self.asset_type,
            "views": self.views,
            "contact_sheet_path": self.contact_sheet_path,
            "individual_paths": self.individual_paths,
            "success": self.success,
            "error": self.error,
        }


class TurnaroundSheetGenerator:
    """转向参考表生成器"""

    def __init__(self, api_key: str = ""):
        self.api_key = api_key or os.getenv("AGNES_API_KEY", "")

    def _resolve_api_key(self) -> str:
        """环境变量没配时，回退到「设置 → 密钥池」里保存的 key（打包版只靠密钥池）"""
        if self.api_key:
            return self.api_key
        try:
            from utils.key_pool import get_key_pool
            return get_key_pool().get_current_key() or ""
        except Exception:  # noqa: BLE001
            return ""

    def generate_character_sheet(
        self,
        character_name: str,
        appearance: str = "",
        clothing: str = "",
        style: str = "anime style, clean lineart, cel shading",
    ) -> TurnaroundSheet:
        """生成角色5视角参考表"""
        result = TurnaroundSheet(asset_name=character_name, asset_type="character")
        base_desc = f"{appearance}, wearing {clothing}" if clothing else appearance

        for view in CHARACTER_VIEWS:
            prompt = f"{base_desc}, {view['prompt']}, {style}, character reference sheet, consistent design"
            try:
                img_url = self._call_image_api(prompt, size="2K", ratio="1:1")
                local_path = self._download_image(img_url, f"char_{character_name}_{view['id']}")
                result.views.append({
                    "view_id": view["id"],
                    "view_name": view["name"],
                    "image_path": local_path,
                    "image_url": img_url,
                })
                result.individual_paths.append(local_path)
            except Exception as e:
                logger.error(f"角色{character_name} {view['name']}生成失败: {e}")
                result.views.append({
                    "view_id": view["id"],
                    "view_name": view["name"],
                    "error": str(e),
                })

        result.success = len(result.views) > 0
        return result

    def generate_scene_sheet(
        self,
        scene_name: str,
        description: str = "",
        style: str = "cinematic, realistic, detailed environment",
    ) -> TurnaroundSheet:
        """生成场景5视角参考表"""
        result = TurnaroundSheet(asset_name=scene_name, asset_type="scene")

        for view in SCENE_VIEWS:
            prompt = f"{description}, {view['prompt']}, {style}, environment reference sheet, consistent location"
            try:
                img_url = self._call_image_api(prompt, size="2K", ratio="16:9")
                local_path = self._download_image(img_url, f"scene_{scene_name}_{view['id']}")
                result.views.append({
                    "view_id": view["id"],
                    "view_name": view["name"],
                    "image_path": local_path,
                    "image_url": img_url,
                })
                result.individual_paths.append(local_path)
            except Exception as e:
                logger.error(f"场景{scene_name} {view['name']}生成失败: {e}")
                result.views.append({
                    "view_id": view["id"],
                    "view_name": view["name"],
                    "error": str(e),
                })

        result.success = len(result.views) > 0
        return result

    def _call_image_api(self, prompt: str, size: str = "2K", ratio: str = "1:1") -> str:
        """调用Agnes Image API生成图片，返回URL"""
        api_key = self._resolve_api_key()
        if not api_key:
            raise RuntimeError("未配置Agnes API Key")

        url = f"{AGNES_BASE_URL}/images/generations"
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": "agnes-image-2.5-flash",
            "prompt": prompt,
            "size": size,
            "ratio": ratio,
            "extra_body": {"response_format": "url"},
        }
        resp = requests.post(url, headers=headers, json=payload, timeout=120)
        resp.raise_for_status()
        data = resp.json()
        if data.get("data") and len(data["data"]) > 0:
            return data["data"][0].get("url", "")
        raise RuntimeError("图像API未返回图片URL")

    def _download_image(self, url: str, name_prefix: str) -> str:
        """下载图片到本地"""
        if not url:
            return ""
        safe_name = "".join(c for c in name_prefix if c.isalnum() or c in "_-")
        filename = f"{safe_name}_{int(time.time())}.png"
        filepath = SHEET_DIR / filename
        resp = requests.get(url, timeout=60)
        resp.raise_for_status()
        filepath.write_bytes(resp.content)
        return str(filepath)


# 全局单例
_generator: Optional[TurnaroundSheetGenerator] = None

def get_turnaround_generator() -> TurnaroundSheetGenerator:
    global _generator
    if _generator is None:
        _generator = TurnaroundSheetGenerator()
    return _generator
