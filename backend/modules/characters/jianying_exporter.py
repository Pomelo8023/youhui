# -*- coding: utf-8 -*-
"""
柚绘 - 剪映草稿导出
借鉴ArcReel jianying_draft_service.py
将生成的分镜视频导出为剪映可编辑的.draft工程文件。
"""
from __future__ import annotations
import json
import time
import uuid
import logging
import shutil
from pathlib import Path
from typing import List, Dict, Optional, Any
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)

BACKEND_DIR = Path(__file__).parent.parent.parent
DRAFT_DIR = BACKEND_DIR / "data" / "jianying_drafts"
DRAFT_DIR.mkdir(parents=True, exist_ok=True)


@dataclass
class DraftClip:
    """草稿片段"""
    clip_id: str = ""
    video_path: str = ""
    duration: float = 5.0  # 秒
    start: float = 0.0
    title: str = ""
    prompt: str = ""


class JianyingDraftExporter:
    """剪映草稿导出器"""

    def __init__(self):
        self.draft_version = "3.4.0"

    def export_draft(
        self,
        clips: List[Dict[str, Any]],
        draft_name: str = "柚绘导出",
        output_dir: str = "",
    ) -> Dict[str, Any]:
        """
        导出剪映草稿。

        clips: [{video_path, duration, title, prompt}, ...]
        """
        if not clips:
            return {"success": False, "error": "没有可导出的片段"}

        # 创建草稿目录
        draft_id = str(uuid.uuid4())
        target_dir = Path(output_dir) if output_dir else DRAFT_DIR / f"{draft_name}_{int(time.time())}"
        target_dir.mkdir(parents=True, exist_ok=True)

        # 复制视频文件到草稿目录
        material_dir = target_dir / "materials"
        material_dir.mkdir(exist_ok=True)

        draft_clips: List[DraftClip] = []
        current_time = 0.0

        for i, clip_data in enumerate(clips):
            video_path = clip_data.get("video_path", "")
            if not video_path or not Path(video_path).exists():
                logger.warning(f"片段{i+1}视频文件不存在，跳过: {video_path}")
                continue

            duration = float(clip_data.get("duration", 5.0))
            ext = Path(video_path).suffix
            dest_name = f"clip_{i+1:03d}{ext}"
            dest_path = material_dir / dest_name
            shutil.copy2(video_path, dest_path)

            draft_clip = DraftClip(
                clip_id=str(uuid.uuid4()),
                video_path=str(dest_path),
                duration=duration,
                start=current_time,
                title=clip_data.get("title", f"镜头{i+1}"),
                prompt=clip_data.get("prompt", ""),
            )
            draft_clips.append(draft_clip)
            current_time += duration

        if not draft_clips:
            return {"success": False, "error": "没有有效的视频片段"}

        # 构建剪映草稿JSON
        draft_content = self._build_draft_json(draft_name, draft_id, draft_clips)

        # 写入draft_content.json
        draft_file = target_dir / "draft_content.json"
        draft_file.write_text(json.dumps(draft_content, ensure_ascii=False, indent=2), encoding="utf-8")

        # 写入draft_meta_info.json
        meta = {
            "draft_id": draft_id,
            "draft_name": draft_name,
            "tm_draft_create": int(time.time() * 1000),
            "tm_draft_modified": int(time.time() * 1000),
            "draft_fold_path": str(target_dir),
        }
        meta_file = target_dir / "draft_meta_info.json"
        meta_file.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

        return {
            "success": True,
            "draft_path": str(target_dir),
            "draft_id": draft_id,
            "clip_count": len(draft_clips),
            "total_duration": round(current_time, 2),
            "note": "将整个文件夹导入剪映即可编辑",
        }

    def _build_draft_json(
        self,
        draft_name: str,
        draft_id: str,
        clips: List[DraftClip],
    ) -> Dict[str, Any]:
        """构建剪映草稿JSON结构（简化版）"""
        total_duration = sum(c.duration for c in clips)

        # 构建素材列表
        materials = []
        for clip in clips:
            materials.append({
                "id": clip.clip_id,
                "type": "video",
                "path": clip.video_path,
                "name": Path(clip.video_path).name,
                "duration": clip.duration * 1_000_000,  # 微秒
                "width": 1280,
                "height": 720,
                "has_audio": True,
            })

        # 构建轨道片段
        track_segments = []
        for clip in clips:
            track_segments.append({
                "id": str(uuid.uuid4()),
                "material_id": clip.clip_id,
                "target_timerange": {
                    "start": int(clip.start * 1_000_000),
                    "duration": int(clip.duration * 1_000_000),
                },
                "source_timerange": {
                    "start": 0,
                    "duration": int(clip.duration * 1_000_000),
                },
                "speed": 1.0,
                "volume": 1.0,
            })

        draft = {
            "version": self.draft_version,
            "draft_id": draft_id,
            "draft_name": draft_name,
            "duration": int(total_duration * 1_000_000),
            "canvas_config": {
                "width": 1280,
                "height": 720,
                "ratio": "16:9",
            },
            "materials": {
                "videos": materials,
                "audios": [],
                "texts": [],
                "stickers": [],
            },
            "tracks": [
                {
                    "id": str(uuid.uuid4()),
                    "type": "video",
                    "segments": track_segments,
                }
            ],
            "fps": 30,
            "color_space": "Rec.709",
        }
        return draft


# 全局单例
_exporter: Optional[JianyingDraftExporter] = None

def get_jianying_exporter() -> JianyingDraftExporter:
    global _exporter
    if _exporter is None:
        _exporter = JianyingDraftExporter()
    return _exporter
