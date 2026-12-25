# -*- coding: utf-8 -*-
"""
柚绘 - 镜头多版本管理
每个镜头（shot）支持 N 个版本，可预览对比、选最优、设为采用版。
存储：backend/data/shot_versions.json
结构：{ shot_key: [ {version, url, prompt, seed, created_at, note, adopted} ] }
"""
import os
import json
import time
import threading
from typing import List, Dict, Any, Optional

from core.runtime_paths import writable_dir

_lock = threading.Lock()
# 打包后必须落 exe 同级，否则镜头版本历史重启即丢
_DATA_DIR = str(writable_dir("data"))
_DB = os.path.join(_DATA_DIR, "shot_versions.json")


def _ensure():
    os.makedirs(_DATA_DIR, exist_ok=True)
    if not os.path.exists(_DB):
        with open(_DB, "w", encoding="utf-8") as f:
            json.dump({}, f, ensure_ascii=False, indent=2)


def _load() -> Dict[str, List[Dict[str, Any]]]:
    _ensure()
    try:
        with open(_DB, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def _save(data: Dict[str, List[Dict[str, Any]]]):
    _ensure()
    tmp = _DB + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, _DB)


def list_versions(shot_key: str) -> List[Dict[str, Any]]:
    with _lock:
        data = _load()
        return data.get(shot_key, [])


def add_version(shot_key: str, url: str, prompt: str = "", seed: Optional[int] = None, note: str = "") -> Dict[str, Any]:
    with _lock:
        data = _load()
        versions = data.get(shot_key, [])
        new_ver = len(versions) + 1
        entry = {
            "version": new_ver,
            "url": url,
            "prompt": prompt,
            "seed": seed,
            "note": note,
            "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "adopted": False,
        }
        versions.append(entry)
        data[shot_key] = versions
        _save(data)
        return entry


def adopt_version(shot_key: str, version: int) -> bool:
    """把指定版本设为采用版，其他版本取消采纳"""
    with _lock:
        data = _load()
        versions = data.get(shot_key, [])
        found = False
        for v in versions:
            v["adopted"] = (v["version"] == version)
            if v["version"] == version:
                found = True
        if found:
            _save(data)
        return found


def delete_version(shot_key: str, version: int) -> bool:
    with _lock:
        data = _load()
        versions = data.get(shot_key, [])
        new_versions = [v for v in versions if v["version"] != version]
        if len(new_versions) == len(versions):
            return False
        data[shot_key] = new_versions
        _save(data)
        return True
