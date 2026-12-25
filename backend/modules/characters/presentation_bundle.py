# -*- coding: utf-8 -*-
"""
柚绘 - 演示包导出
借鉴ArcReel presentation_bundle.py
把成片+分镜+角色卡+参考图打包成一个展示包，方便分享。
"""
from __future__ import annotations
import json
import time
import shutil
import logging
from pathlib import Path
from typing import List, Dict, Optional, Any
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)

BACKEND_DIR = Path(__file__).parent.parent.parent
BUNDLE_DIR = BACKEND_DIR / "data" / "presentation_bundles"
BUNDLE_DIR.mkdir(parents=True, exist_ok=True)


@dataclass
class PresentationBundle:
    """演示包"""
    bundle_id: str
    name: str
    path: str
    created_at: float
    file_count: int = 0
    total_size_mb: float = 0.0
    includes: Dict[str, bool] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "bundle_id": self.bundle_id,
            "name": self.name,
            "path": self.path,
            "created_at": self.created_at,
            "file_count": self.file_count,
            "total_size_mb": round(self.total_size_mb, 2),
            "includes": self.includes,
        }


class PresentationBundleExporter:
    """演示包导出器"""

    def create_bundle(
        self,
        name: str = "柚绘演示包",
        video_path: str = "",
        shots: Optional[List[Dict[str, Any]]] = None,
        characters: Optional[List[Dict[str, Any]]] = None,
        scenes: Optional[List[Dict[str, Any]]] = None,
        include_reference_images: bool = True,
        include_script: bool = True,
        include_character_cards: bool = True,
    ) -> PresentationBundle:
        """
        创建演示包。
        打包内容：成片视频 + 分镜JSON + 角色卡JSON + 参考图 + 说明文档
        """
        bundle_id = f"bundle_{int(time.time())}"
        bundle_path = BUNDLE_DIR / bundle_id
        bundle_path.mkdir(parents=True, exist_ok=True)

        includes = {
            "video": False,
            "shots": False,
            "characters": False,
            "scenes": False,
            "reference_images": False,
            "script": False,
        }
        file_count = 0

        # 1. 复制成片视频
        if video_path and Path(video_path).exists():
            dest = bundle_path / f"final_video{Path(video_path).suffix}"
            shutil.copy2(video_path, dest)
            includes["video"] = True
            file_count += 1

        # 2. 分镜数据
        if shots:
            shots_file = bundle_path / "shots.json"
            shots_file.write_text(
                json.dumps(shots, ensure_ascii=False, indent=2),
                encoding="utf-8"
            )
            includes["shots"] = True
            file_count += 1

        # 3. 角色卡
        if characters and include_character_cards:
            chars_file = bundle_path / "characters.json"
            chars_file.write_text(
                json.dumps(characters, ensure_ascii=False, indent=2),
                encoding="utf-8"
            )
            includes["characters"] = True
            file_count += 1

        # 4. 场景
        if scenes:
            scenes_file = bundle_path / "scenes.json"
            scenes_file.write_text(
                json.dumps(scenes, ensure_ascii=False, indent=2),
                encoding="utf-8"
            )
            includes["scenes"] = True
            file_count += 1

        # 5. 参考图
        if include_reference_images and characters:
            ref_dir = bundle_path / "reference_images"
            ref_dir.mkdir(exist_ok=True)
            ref_count = 0
            for char in characters:
                char_name = char.get("name", "unknown")
                ref_images = char.get("referenceImages", [])
                if isinstance(ref_images, list):
                    for i, img_path in enumerate(ref_images):
                        if img_path and Path(img_path).exists():
                            ext = Path(img_path).suffix
                            safe_name = "".join(c for c in char_name if c.isalnum() or c in "_-")
                            dest = ref_dir / f"{safe_name}_{i+1}{ext}"
                            shutil.copy2(img_path, dest)
                            ref_count += 1
                # 单张参考图
                single_ref = char.get("referenceImage") or char.get("imageUrl")
                if single_ref and Path(single_ref).exists():
                    ext = Path(single_ref).suffix
                    safe_name = "".join(c for c in char_name if c.isalnum() or c in "_-")
                    dest = ref_dir / f"{safe_name}_ref{ext}"
                    shutil.copy2(single_ref, dest)
                    ref_count += 1
            if ref_count > 0:
                includes["reference_images"] = True
                file_count += ref_count

        # 6. 剧本文本
        if include_script and shots:
            script_lines = []
            for i, shot in enumerate(shots):
                title = shot.get("title", f"镜头{i+1}")
                prompt = shot.get("prompt", "")
                dialogue = shot.get("dialogue", "")
                script_lines.append(f"## {title}\n")
                if prompt:
                    script_lines.append(f"画面：{prompt}\n")
                if dialogue:
                    script_lines.append(f"对话：{dialogue}\n")
                script_lines.append("\n")
            script_file = bundle_path / "script.md"
            script_file.write_text("\n".join(script_lines), encoding="utf-8")
            includes["script"] = True
            file_count += 1

        # 7. 说明文档
        readme = f"""# {name}

## 项目信息
- 创建时间：{time.strftime('%Y-%m-%d %H:%M:%S')}
- 分镜数量：{len(shots or [])}
- 角色数量：{len(characters or [])}

## 包含内容
"""
        for key, included in includes.items():
            readme += f"- {'[x]' if included else '[ ]'} {key}\n"
        readme += "\n## 使用说明\n将 final_video 用播放器打开即可观看成片。\n"
        (bundle_path / "README.md").write_text(readme, encoding="utf-8")
        file_count += 1

        # 计算总大小
        total_size = sum(f.stat().st_size for f in bundle_path.rglob("*") if f.is_file())
        total_size_mb = total_size / (1024 * 1024)

        return PresentationBundle(
            bundle_id=bundle_id,
            name=name,
            path=str(bundle_path),
            created_at=time.time(),
            file_count=file_count,
            total_size_mb=total_size_mb,
            includes=includes,
        )

    def list_bundles(self) -> List[dict]:
        """列出所有演示包"""
        bundles = []
        if BUNDLE_DIR.exists():
            for d in BUNDLE_DIR.iterdir():
                if d.is_dir():
                    readme = d / "README.md"
                    name = d.name
                    if readme.exists():
                        first_line = readme.read_text(encoding="utf-8").split("\n")[0]
                        name = first_line.lstrip("# ").strip()
                    total_size = sum(f.stat().st_size for f in d.rglob("*") if f.is_file())
                    file_count = sum(1 for f in d.rglob("*") if f.is_file())
                    bundles.append({
                        "bundle_id": d.name,
                        "name": name,
                        "path": str(d),
                        "file_count": file_count,
                        "total_size_mb": round(total_size / (1024 * 1024), 2),
                    })
        return sorted(bundles, key=lambda x: x["bundle_id"], reverse=True)


# 全局单例
_exporter: Optional[PresentationBundleExporter] = None

def get_presentation_exporter() -> PresentationBundleExporter:
    global _exporter
    if _exporter is None:
        _exporter = PresentationBundleExporter()
    return _exporter
