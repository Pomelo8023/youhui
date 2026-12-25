# -*- coding: utf-8 -*-
"""
柚绘 - 角色长期记忆库
跨项目复用：同一角色在不同短剧里保持外貌/服装/声线一致。
存储：backend/data/character_memory.json
结构：{ character_name: { appearance, clothing, voice, ref_images[], updated_at, projects[] } }
"""
import os
import json
import time
import threading
from typing import Dict, List, Any, Optional

from core.runtime_paths import writable_dir

_lock = threading.Lock()
# 打包后必须落 exe 同级，否则角色记忆随临时目录一起被清掉
_DIR = str(writable_dir("data"))
_DB = os.path.join(_DIR, "character_memory.json")


def _ensure():
    os.makedirs(_DIR, exist_ok=True)
    if not os.path.exists(_DB):
        with open(_DB, "w", encoding="utf-8") as f:
            json.dump({}, f, ensure_ascii=False, indent=2)


def _load() -> Dict[str, Any]:
    _ensure()
    try:
        with open(_DB, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def _save(data: Dict[str, Any]):
    _ensure()
    tmp = _DB + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, _DB)


def list_characters() -> List[Dict[str, Any]]:
    with _lock:
        data = _load()
        return [{"name": k, **v} for k, v in data.items()]


def get_character(name: str) -> Optional[Dict[str, Any]]:
    with _lock:
        return _load().get(name)


def upsert_character(name: str, appearance: str = "", clothing: str = "",
                     voice: str = "", ref_images: Optional[List[str]] = None,
                     project: str = "") -> Dict[str, Any]:
    with _lock:
        data = _load()
        old = data.get(name, {})
        entry = {
            "appearance": appearance or old.get("appearance", ""),
            "clothing": clothing or old.get("clothing", ""),
            "voice": voice or old.get("voice", ""),
            "ref_images": ref_images or old.get("ref_images", []),
            "updated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "projects": list(set(old.get("projects", []) + ([project] if project else []))),
        }
        data[name] = entry
        _save(data)
        return {"name": name, **entry}


def delete_character(name: str) -> bool:
    with _lock:
        data = _load()
        if name in data:
            del data[name]
            _save(data)
            return True
        return False


def build_memory_prompt(character_names: List[str]) -> str:
    """
    根据镜头里出现的角色名，自动生成一致性提示词片段。
    例："[角色一致性锁定] 主角：黑长发、白裙（来自记忆库）；配角：..."
    """
    if not character_names:
        return ""
    data = _load()
    lines = []
    for name in character_names:
        info = data.get(name)
        if not info:
            continue
        parts = []
        if info.get("appearance"):
            parts.append(info["appearance"])
        if info.get("clothing"):
            parts.append("穿着" + info["clothing"])
        if parts:
            lines.append(f"{name}（{ '，'.join(parts) }）")
    if not lines:
        return ""
    return "[角色一致性锁定] " + "；".join(lines) + "。所有镜头必须严格保持上述外貌服装一致，不得漂移。"
