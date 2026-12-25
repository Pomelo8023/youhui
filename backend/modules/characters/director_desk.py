# -*- coding: utf-8 -*-
"""
柚绘 - 导演工作台（简化版）
借鉴JR_MiniMaxH3Node DIRECTOR_DESK
时间线感知的导演数据管理，管理镜头/参考图/音频的时间区间。
"""
from __future__ import annotations
import json
import time
import logging
from pathlib import Path
from typing import List, Dict, Optional, Any
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)

BACKEND_DIR = Path(__file__).parent.parent.parent
DESK_DIR = BACKEND_DIR / "data" / "director_desk"
DESK_DIR.mkdir(parents=True, exist_ok=True)


@dataclass
class TimelineItem:
    """时间线项目"""
    item_id: str
    item_type: str  # shot / reference_image / reference_audio / first_frame / last_frame
    start: float = 0.0  # 开始时间（秒）
    duration: float = 5.0  # 持续时间（秒）
    title: str = ""
    description: str = ""
    source_path: str = ""
    metadata: Dict[str, Any] = field(default_factory=dict)

    @property
    def end(self) -> float:
        return self.start + self.duration

    def to_dict(self) -> dict:
        return {
            "item_id": self.item_id,
            "item_type": self.item_type,
            "start": self.start,
            "duration": self.duration,
            "end": self.end,
            "title": self.title,
            "description": self.description,
            "source_path": self.source_path,
            "metadata": self.metadata,
        }


@dataclass
class DirectorProject:
    """导演工作台项目"""
    project_id: str
    name: str
    timeline: List[TimelineItem] = field(default_factory=list)
    global_direction: str = ""  # 全局风格/连续性约束
    created_at: float = 0.0
    updated_at: float = 0.0

    def to_dict(self) -> dict:
        return {
            "project_id": self.project_id,
            "name": self.name,
            "global_direction": self.global_direction,
            "timeline": [item.to_dict() for item in self.timeline],
            "total_duration": max((item.end for item in self.timeline), default=0),
            "item_count": len(self.timeline),
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }


class DirectorDesk:
    """导演工作台"""

    def __init__(self):
        self.projects: Dict[str, DirectorProject] = {}
        self._load()

    def _load(self):
        """加载项目"""
        projects_file = DESK_DIR / "projects.json"
        if projects_file.exists():
            try:
                data = json.loads(projects_file.read_text(encoding="utf-8"))
                for proj_data in data:
                    items = [TimelineItem(**item) for item in proj_data.pop("timeline", [])]
                    proj = DirectorProject(timeline=items, **proj_data)
                    self.projects[proj.project_id] = proj
            except Exception as e:
                logger.warning(f"加载导演工作台项目失败: {e}")

    def _save(self):
        """保存项目"""
        projects_file = DESK_DIR / "projects.json"
        projects_file.write_text(
            json.dumps([p.to_dict() for p in self.projects.values()], ensure_ascii=False, indent=2),
            encoding="utf-8"
        )

    def create_project(self, name: str, global_direction: str = "") -> DirectorProject:
        """创建新项目"""
        proj_id = f"desk_{int(time.time())}"
        now = time.time()
        proj = DirectorProject(
            project_id=proj_id,
            name=name,
            global_direction=global_direction,
            created_at=now,
            updated_at=now,
        )
        self.projects[proj_id] = proj
        self._save()
        return proj

    def add_shot(
        self,
        project_id: str,
        title: str,
        start: float,
        duration: float = 5.0,
        description: str = "",
        source_path: str = "",
    ) -> Optional[TimelineItem]:
        """添加镜头到时间线"""
        proj = self.projects.get(project_id)
        if not proj:
            return None
        item = TimelineItem(
            item_id=f"shot_{int(time.time() * 1000)}",
            item_type="shot",
            start=start,
            duration=duration,
            title=title,
            description=description,
            source_path=source_path,
        )
        proj.timeline.append(item)
        proj.updated_at = time.time()
        self._save()
        return item

    def add_reference(
        self,
        project_id: str,
        ref_type: str,  # reference_image / reference_audio
        title: str,
        start: float,
        duration: float,
        source_path: str,
    ) -> Optional[TimelineItem]:
        """添加参考素材到时间线"""
        proj = self.projects.get(project_id)
        if not proj:
            return None
        item = TimelineItem(
            item_id=f"ref_{int(time.time() * 1000)}",
            item_type=ref_type,
            start=start,
            duration=duration,
            title=title,
            source_path=source_path,
        )
        proj.timeline.append(item)
        proj.updated_at = time.time()
        self._save()
        return item

    def remove_item(self, project_id: str, item_id: str) -> bool:
        """删除时间线项目"""
        proj = self.projects.get(project_id)
        if not proj:
            return False
        before = len(proj.timeline)
        proj.timeline = [item for item in proj.timeline if item.item_id != item_id]
        if len(proj.timeline) < before:
            proj.updated_at = time.time()
            self._save()
            return True
        return False

    def move_item(self, project_id: str, item_id: str, new_start: float) -> bool:
        """移动时间线项目"""
        proj = self.projects.get(project_id)
        if not proj:
            return False
        for item in proj.timeline:
            if item.item_id == item_id:
                item.start = new_start
                proj.updated_at = time.time()
                self._save()
                return True
        return False

    def get_items_at_time(self, project_id: str, time_point: float) -> List[TimelineItem]:
        """获取指定时间点的所有项目"""
        proj = self.projects.get(project_id)
        if not proj:
            return []
        return [item for item in proj.timeline if item.start <= time_point < item.end]

    def get_shots(self, project_id: str) -> List[TimelineItem]:
        """获取所有镜头"""
        proj = self.projects.get(project_id)
        if not proj:
            return []
        return sorted(
            [item for item in proj.timeline if item.item_type == "shot"],
            key=lambda x: x.start
        )

    def get_references_for_shot(self, project_id: str, shot_id: str) -> List[TimelineItem]:
        """获取与指定镜头时间重叠的参考素材"""
        proj = self.projects.get(project_id)
        if not proj:
            return []
        shot = next((item for item in proj.timeline if item.item_id == shot_id), None)
        if not shot:
            return []
        return [
            item for item in proj.timeline
            if item.item_type in ("reference_image", "reference_audio")
            and item.start < shot.end and item.end > shot.start
        ]

    def auto_arrange_shots(self, project_id: str) -> bool:
        """自动排列镜头（按顺序首尾相接）"""
        proj = self.projects.get(project_id)
        if not proj:
            return False
        shots = sorted(
            [item for item in proj.timeline if item.item_type == "shot"],
            key=lambda x: x.start
        )
        current_time = 0.0
        for shot in shots:
            shot.start = current_time
            current_time += shot.duration
        proj.updated_at = time.time()
        self._save()
        return True

    def list_projects(self) -> List[dict]:
        """列出所有项目"""
        return [p.to_dict() for p in self.projects.values()]

    def get_project(self, project_id: str) -> Optional[DirectorProject]:
        """获取项目"""
        return self.projects.get(project_id)

    def delete_project(self, project_id: str) -> bool:
        """删除项目"""
        if project_id in self.projects:
            del self.projects[project_id]
            self._save()
            return True
        return False


# 全局单例
_desk: Optional[DirectorDesk] = None

def get_director_desk() -> DirectorDesk:
    global _desk
    if _desk is None:
        _desk = DirectorDesk()
    return _desk
