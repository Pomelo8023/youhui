# -*- coding: utf-8 -*-
"""角色库：全局角色卡存储（JSON 落地，线程安全）

之前 api/workflows.py 里直接 import 这个模块，但文件从未创建，导致
GET/POST /workflows/characters 稳定 500。这里补一个最小可用实现：
创建、列出、按名字取、更新、删除，数据落在 backend/data/character_library.json。
"""
from __future__ import annotations

import json
import logging
import threading
import time
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import List, Optional

logger = logging.getLogger(__name__)

from core.runtime_paths import writable_dir

DATA_DIR = writable_dir("data")
STORE_PATH = DATA_DIR / "character_library.json"


@dataclass
class Character:
    character_id: str
    name: str
    description: str = ""
    appearance: str = ""
    reference_images: List[str] = field(default_factory=list)
    voice: str = ""
    tags: List[str] = field(default_factory=list)
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)


class CharacterLibrary:
    """轻量角色库，进程内单例"""

    def __init__(self, path: Path = STORE_PATH):
        self._path = path
        self._lock = threading.RLock()
        self._items: dict[str, Character] = {}
        self._load()

    # ---------- 持久化 ----------
    def _load(self) -> None:
        try:
            if not self._path.exists():
                return
            raw = json.loads(self._path.read_text(encoding="utf-8"))
            for item in raw.get("characters", []):
                try:
                    c = Character(**item)
                except TypeError:
                    continue
                self._items[c.character_id] = c
        except Exception as e:  # 损坏就重来，不要阻塞接口
            logger.warning("角色库读取失败，按空库处理: %s", e)
            self._items = {}

    def _save(self) -> None:
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            payload = {"characters": [asdict(c) for c in self._items.values()]}
            tmp = self._path.with_suffix(".tmp")
            tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
            tmp.replace(self._path)
        except Exception as e:
            logger.error("角色库保存失败: %s", e)

    # ---------- 业务 ----------
    def create(
        self,
        name: str,
        description: str = "",
        appearance: str = "",
        reference_images: Optional[list] = None,
        voice: str = "",
        tags: Optional[list] = None,
    ) -> Character:
        name = (name or "").strip()
        if not name:
            raise ValueError("角色名不能为空")
        with self._lock:
            for c in self._items.values():
                if c.name == name:
                    # 同名就更新，避免重复卡片
                    c.description = description or c.description
                    c.appearance = appearance or c.appearance
                    if reference_images:
                        c.reference_images = list(reference_images)
                    c.voice = voice or c.voice
                    if tags:
                        c.tags = list(tags)
                    c.updated_at = time.time()
                    self._save()
                    return c
            c = Character(
                character_id="char_" + uuid.uuid4().hex[:10],
                name=name,
                description=description,
                appearance=appearance,
                reference_images=list(reference_images or []),
                voice=voice,
                tags=list(tags or []),
            )
            self._items[c.character_id] = c
            self._save()
            return c

    def list_all(self) -> List[Character]:
        with self._lock:
            return sorted(self._items.values(), key=lambda c: c.created_at, reverse=True)

    def get(self, name: str) -> Optional[Character]:
        with self._lock:
            for c in self._items.values():
                if c.name == name:
                    return c
            return None

    def delete(self, name: str) -> bool:
        with self._lock:
            target = None
            for c in self._items.values():
                if c.name == name:
                    target = c
                    break
            if target is None:
                return False
            del self._items[target.character_id]
            self._save()
            return True

    def stats(self) -> dict:
        with self._lock:
            values = list(self._items.values())
        return {
            "total": len(values),
            "with_reference": sum(1 for c in values if c.reference_images),
            "with_voice": sum(1 for c in values if c.voice),
        }


_library: Optional[CharacterLibrary] = None
_library_lock = threading.Lock()


def get_character_library() -> CharacterLibrary:
    global _library
    if _library is None:
        with _library_lock:
            if _library is None:
                _library = CharacterLibrary()
    return _library
