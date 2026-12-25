# -*- coding: utf-8 -*-
"""
柚绘 - 剧集规划/账本
借鉴ArcReel episode_planner.py + episode_ledger.py
多集管理，每集目标时长/音量/预算，记录生成历史。
"""
from __future__ import annotations
import json
import time
import logging
from pathlib import Path
from typing import List, Dict, Optional, Any
from dataclasses import dataclass, field, asdict

logger = logging.getLogger(__name__)

BACKEND_DIR = Path(__file__).parent.parent.parent
EPISODE_DIR = BACKEND_DIR / "data" / "episodes"
EPISODE_DIR.mkdir(parents=True, exist_ok=True)


@dataclass
class Episode:
    """单集信息"""
    episode_id: str
    title: str = ""
    episode_number: int = 1
    target_duration: float = 120.0  # 目标时长（秒）
    target_volume: float = -16.0  # 目标音量（LUFS）
    budget: float = 0.0  # 预算（美元）
    status: str = "planning"  # planning / generating / completed
    shot_count: int = 0
    actual_duration: float = 0.0
    actual_cost: float = 0.0
    created_at: float = 0.0
    updated_at: float = 0.0
    notes: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class LedgerEntry:
    """账本条目"""
    entry_id: str
    episode_id: str
    timestamp: float
    action: str  # generate / compose / export / edit
    description: str = ""
    cost: float = 0.0
    duration: float = 0.0
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return asdict(self)


class EpisodePlanner:
    """剧集规划器"""

    def __init__(self):
        self.episodes: Dict[str, Episode] = {}
        self.ledger: List[LedgerEntry] = []
        self._load()

    def _load(self):
        """从磁盘加载"""
        episodes_file = EPISODE_DIR / "episodes.json"
        ledger_file = EPISODE_DIR / "ledger.json"
        if episodes_file.exists():
            try:
                data = json.loads(episodes_file.read_text(encoding="utf-8"))
                for ep_data in data:
                    ep = Episode(**ep_data)
                    self.episodes[ep.episode_id] = ep
            except Exception as e:
                logger.warning(f"加载剧集失败: {e}")
        if ledger_file.exists():
            try:
                data = json.loads(ledger_file.read_text(encoding="utf-8"))
                for entry_data in data:
                    self.ledger.append(LedgerEntry(**entry_data))
            except Exception as e:
                logger.warning(f"加载账本失败: {e}")

    def _save(self):
        """保存到磁盘"""
        episodes_file = EPISODE_DIR / "episodes.json"
        ledger_file = EPISODE_DIR / "ledger.json"
        episodes_file.write_text(
            json.dumps([e.to_dict() for e in self.episodes.values()], ensure_ascii=False, indent=2),
            encoding="utf-8"
        )
        ledger_file.write_text(
            json.dumps([e.to_dict() for e in self.ledger], ensure_ascii=False, indent=2),
            encoding="utf-8"
        )

    def create_episode(
        self,
        title: str,
        episode_number: int = 1,
        target_duration: float = 120.0,
        budget: float = 0.0,
    ) -> Episode:
        """创建新剧集"""
        ep_id = f"ep_{int(time.time())}_{episode_number}"
        now = time.time()
        ep = Episode(
            episode_id=ep_id,
            title=title,
            episode_number=episode_number,
            target_duration=target_duration,
            budget=budget,
            created_at=now,
            updated_at=now,
        )
        self.episodes[ep_id] = ep
        self._save()
        self.add_ledger_entry(ep_id, "create", f"创建剧集「{title}」")
        return ep

    def update_episode(self, episode_id: str, **kwargs) -> Optional[Episode]:
        """更新剧集信息"""
        ep = self.episodes.get(episode_id)
        if not ep:
            return None
        for key, value in kwargs.items():
            if hasattr(ep, key):
                setattr(ep, key, value)
        ep.updated_at = time.time()
        self._save()
        return ep

    def delete_episode(self, episode_id: str) -> bool:
        """删除剧集"""
        if episode_id in self.episodes:
            del self.episodes[episode_id]
            self._save()
            return True
        return False

    def list_episodes(self) -> List[Episode]:
        """列出所有剧集"""
        return sorted(self.episodes.values(), key=lambda e: e.episode_number)

    def get_episode(self, episode_id: str) -> Optional[Episode]:
        """获取单集"""
        return self.episodes.get(episode_id)

    def add_ledger_entry(
        self,
        episode_id: str,
        action: str,
        description: str = "",
        cost: float = 0.0,
        duration: float = 0.0,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> LedgerEntry:
        """添加账本条目"""
        entry = LedgerEntry(
            entry_id=f"ledger_{int(time.time() * 1000)}",
            episode_id=episode_id,
            timestamp=time.time(),
            action=action,
            description=description,
            cost=cost,
            duration=duration,
            metadata=metadata or {},
        )
        self.ledger.append(entry)
        # 更新剧集实际成本
        ep = self.episodes.get(episode_id)
        if ep:
            ep.actual_cost += cost
            ep.actual_duration += duration
            ep.updated_at = time.time()
        self._save()
        return entry

    def get_ledger(self, episode_id: str = "") -> List[LedgerEntry]:
        """获取账本"""
        if episode_id:
            return [e for e in self.ledger if e.episode_id == episode_id]
        return self.ledger

    def get_episode_summary(self, episode_id: str) -> Optional[dict]:
        """获取剧集摘要"""
        ep = self.episodes.get(episode_id)
        if not ep:
            return None
        entries = self.get_ledger(episode_id)
        return {
            **ep.to_dict(),
            "total_entries": len(entries),
            "generate_count": sum(1 for e in entries if e.action == "generate"),
            "compose_count": sum(1 for e in entries if e.action == "compose"),
            "progress": min(100, int(ep.actual_duration / ep.target_duration * 100)) if ep.target_duration > 0 else 0,
            "budget_remaining": round(ep.budget - ep.actual_cost, 4) if ep.budget > 0 else None,
        }

    def get_project_summary(self) -> dict:
        """获取项目整体摘要"""
        episodes = self.list_episodes()
        total_duration = sum(e.actual_duration for e in episodes)
        total_cost = sum(e.actual_cost for e in episodes)
        total_budget = sum(e.budget for e in episodes)
        return {
            "episode_count": len(episodes),
            "completed_count": sum(1 for e in episodes if e.status == "completed"),
            "total_target_duration": sum(e.target_duration for e in episodes),
            "total_actual_duration": total_duration,
            "total_budget": total_budget,
            "total_actual_cost": total_cost,
            "total_ledger_entries": len(self.ledger),
            "episodes": [e.to_dict() for e in episodes],
        }


# 全局单例
_planner: Optional[EpisodePlanner] = None

def get_episode_planner() -> EpisodePlanner:
    global _planner
    if _planner is None:
        _planner = EpisodePlanner()
    return _planner
