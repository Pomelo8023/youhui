# -*- coding: utf-8 -*-
"""
柚绘 - 三级记忆系统（简化版）
借鉴story-shot-agent
三级记忆：工作记忆（当前分镜）/ 短期记忆（当前剧集）/ 长期记忆（全项目）
用JSON持久化，不依赖Chroma向量库。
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
MEMORY_DIR = BACKEND_DIR / "data" / "memory"
MEMORY_DIR.mkdir(parents=True, exist_ok=True)


@dataclass
class MemoryItem:
    """记忆条目"""
    key: str
    value: Any
    level: str  # working / short_term / long_term
    tags: List[str] = field(default_factory=list)
    created_at: float = 0.0
    updated_at: float = 0.0
    access_count: int = 0
    importance: float = 0.5  # 0-1 重要度

    def to_dict(self) -> dict:
        return {
            "key": self.key,
            "value": self.value,
            "level": self.level,
            "tags": self.tags,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "access_count": self.access_count,
            "importance": self.importance,
        }


class ThreeLevelMemory:
    """三级记忆系统"""

    def __init__(self, project_id: str = "default"):
        self.project_id = project_id
        self.memory: Dict[str, MemoryItem] = {}
        self._load()

    def _file_path(self) -> Path:
        safe_id = "".join(c for c in self.project_id if c.isalnum() or c in "_-")
        return MEMORY_DIR / f"{safe_id}_memory.json"

    def _load(self):
        """加载记忆"""
        f = self._file_path()
        if f.exists():
            try:
                data = json.loads(f.read_text(encoding="utf-8"))
                for item_data in data:
                    item = MemoryItem(**item_data)
                    self.memory[item.key] = item
            except Exception as e:
                logger.warning(f"加载记忆失败: {e}")

    def _save(self):
        """保存记忆"""
        f = self._file_path()
        f.write_text(
            json.dumps([item.to_dict() for item in self.memory.values()], ensure_ascii=False, indent=2),
            encoding="utf-8"
        )

    def set(
        self,
        key: str,
        value: Any,
        level: str = "short_term",
        tags: Optional[List[str]] = None,
        importance: float = 0.5,
    ) -> MemoryItem:
        """写入记忆"""
        now = time.time()
        if key in self.memory:
            item = self.memory[key]
            item.value = value
            item.level = level
            item.tags = tags or item.tags
            item.importance = importance
            item.updated_at = now
        else:
            item = MemoryItem(
                key=key,
                value=value,
                level=level,
                tags=tags or [],
                created_at=now,
                updated_at=now,
                importance=importance,
            )
            self.memory[key] = item
        self._save()
        return item

    def get(self, key: str, default: Any = None) -> Any:
        """读取记忆"""
        item = self.memory.get(key)
        if item:
            item.access_count += 1
            item.updated_at = time.time()
            self._save()
            return item.value
        return default

    def get_item(self, key: str) -> Optional[MemoryItem]:
        """读取记忆条目（含元数据）"""
        item = self.memory.get(key)
        if item:
            item.access_count += 1
            self._save()
        return item

    def delete(self, key: str) -> bool:
        """删除记忆"""
        if key in self.memory:
            del self.memory[key]
            self._save()
            return True
        return False

    def query_by_level(self, level: str) -> List[MemoryItem]:
        """按记忆层级查询"""
        return [item for item in self.memory.values() if item.level == level]

    def query_by_tags(self, tags: List[str]) -> List[MemoryItem]:
        """按标签查询（包含任意一个标签）"""
        return [
            item for item in self.memory.values()
            if any(tag in item.tags for tag in tags)
        ]

    def search(self, keyword: str) -> List[MemoryItem]:
        """关键词搜索（在key和value中搜索）"""
        results = []
        keyword_lower = keyword.lower()
        for item in self.memory.values():
            key_match = keyword_lower in item.key.lower()
            value_match = keyword_lower in json.dumps(item.value, ensure_ascii=False).lower()
            if key_match or value_match:
                results.append(item)
        return sorted(results, key=lambda x: x.importance, reverse=True)

    def promote(self, key: str, to_level: str) -> bool:
        """提升记忆层级（working -> short_term -> long_term）"""
        item = self.memory.get(key)
        if item:
            item.level = to_level
            item.updated_at = time.time()
            self._save()
            return True
        return False

    def get_character_memory(self, character_name: str) -> Dict[str, Any]:
        """获取角色相关记忆（外观/声音/行为/历史）"""
        result = {}
        prefixes = [
            f"character:{character_name}:appearance",
            f"character:{character_name}:voice",
            f"character:{character_name}:behavior",
            f"character:{character_name}:history",
            f"character:{character_name}:reference",
        ]
        for prefix in prefixes:
            value = self.get(prefix)
            if value is not None:
                category = prefix.split(":")[-1]
                result[category] = value
        return result

    def set_character_memory(
        self,
        character_name: str,
        category: str,  # appearance / voice / behavior / history / reference
        value: Any,
        level: str = "long_term",
    ) -> MemoryItem:
        """设置角色记忆"""
        key = f"character:{character_name}:{category}"
        return self.set(key, value, level=level, tags=["character", character_name, category])

    def get_scene_memory(self, scene_name: str) -> Dict[str, Any]:
        """获取场景相关记忆"""
        result = {}
        for category in ["description", "lighting", "props", "characters"]:
            key = f"scene:{scene_name}:{category}"
            value = self.get(key)
            if value is not None:
                result[category] = value
        return result

    def set_scene_memory(
        self,
        scene_name: str,
        category: str,
        value: Any,
        level: str = "long_term",
    ) -> MemoryItem:
        """设置场景记忆"""
        key = f"scene:{scene_name}:{category}"
        return self.set(key, value, level=level, tags=["scene", scene_name, category])

    def get_stats(self) -> dict:
        """获取记忆统计"""
        by_level = {"working": 0, "short_term": 0, "long_term": 0}
        for item in self.memory.values():
            by_level[item.level] = by_level.get(item.level, 0) + 1
        return {
            "total": len(self.memory),
            "by_level": by_level,
            "total_accesses": sum(item.access_count for item in self.memory.values()),
            "project_id": self.project_id,
        }

    def clear_level(self, level: str) -> int:
        """清除指定层级的记忆"""
        keys_to_delete = [k for k, v in self.memory.items() if v.level == level]
        for k in keys_to_delete:
            del self.memory[k]
        self._save()
        return len(keys_to_delete)


# 项目记忆缓存
_memory_cache: Dict[str, ThreeLevelMemory] = {}

def get_memory(project_id: str = "default") -> ThreeLevelMemory:
    if project_id not in _memory_cache:
        _memory_cache[project_id] = ThreeLevelMemory(project_id)
    return _memory_cache[project_id]
