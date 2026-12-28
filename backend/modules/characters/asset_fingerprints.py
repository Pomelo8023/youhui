# -*- coding: utf-8 -*-
"""
柚绘 - 资产指纹系统
借鉴ArcReel asset_fingerprints.py
扫描项目目录下所有媒体文件，计算mtime指纹，检测资产变更，用于URL cache-bust。
"""
from __future__ import annotations
import os
import time
import logging
import hashlib
from pathlib import Path
from typing import Dict, List, Optional, Any
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)

from core.runtime_paths import writable_dir

BACKEND_DIR = Path(__file__).parent.parent.parent
# 打包版 _MEIPASS 退出即删，统一落到 exe 同级可写目录（与 /data 静态挂载一致）
DATA_DIR = writable_dir("data")

# 扫描的媒体子目录
MEDIA_SUBDIRS = (
    "character_references",
    "turnaround_sheets",
    "end_frames",
    "composed_videos",
    "jianying_drafts",
)

# 已知媒体文件后缀
MEDIA_SUFFIXES = frozenset((".png", ".jpg", ".jpeg", ".webp", ".mp4", ".mp3", ".wav", ".gif"))


@dataclass
class AssetFingerprint:
    """资产指纹"""
    path: str
    mtime_ns: int
    size: int
    md5: str = ""  # 可选，内容哈希
    last_scanned: float = 0.0

    def to_dict(self) -> dict:
        return {
            "path": self.path,
            "mtime_ns": self.mtime_ns,
            "size": self.size,
            "md5": self.md5,
            "last_scanned": self.last_scanned,
        }


class AssetFingerprintSystem:
    """资产指纹系统"""

    def __init__(self, base_dir: Optional[Path] = None):
        self.base_dir = base_dir or DATA_DIR
        self.fingerprints: Dict[str, AssetFingerprint] = {}
        self.last_scan_time: float = 0.0

    def scan(self, compute_md5: bool = False) -> Dict[str, AssetFingerprint]:
        """
        扫描所有媒体文件，计算指纹。
        compute_md5=True时计算内容哈希（较慢）。
        """
        self.fingerprints.clear()
        self.last_scan_time = time.time()

        for subdir in MEDIA_SUBDIRS:
            dir_path = self.base_dir / subdir
            if not dir_path.exists():
                continue
            self._scan_dir(subdir, dir_path, compute_md5)

        logger.info(f"资产指纹扫描完成，共 {len(self.fingerprints)} 个文件")
        return self.fingerprints

    def _scan_dir(self, prefix: str, dir_path: Path, compute_md5: bool):
        """递归扫描目录"""
        for entry in dir_path.iterdir():
            if entry.is_file() and entry.suffix.lower() in MEDIA_SUFFIXES:
                rel_path = f"{prefix}/{entry.name}"
                stat = entry.stat()
                md5 = ""
                if compute_md5:
                    try:
                        md5 = hashlib.md5(entry.read_bytes()).hexdigest()[:16]
                    except Exception:
                        pass
                self.fingerprints[rel_path] = AssetFingerprint(
                    path=rel_path,
                    mtime_ns=stat.st_mtime_ns,
                    size=stat.st_size,
                    md5=md5,
                    last_scanned=self.last_scan_time,
                )
            elif entry.is_dir():
                self._scan_dir(f"{prefix}/{entry.name}", entry, compute_md5)

    def get_changed_files(self, previous: Dict[str, Any]) -> Dict[str, List[str]]:
        """
        与上一次指纹对比，返回变更文件。
        previous: 上一次scan的结果（dict格式）
        Returns: {added: [...], modified: [...], deleted: [...]}
        """
        current = {k: v.to_dict() for k, v in self.fingerprints.items()}
        prev_keys = set(previous.keys())
        curr_keys = set(current.keys())

        added = list(curr_keys - prev_keys)
        deleted = list(prev_keys - curr_keys)
        modified = []
        for key in curr_keys & prev_keys:
            if current[key]["mtime_ns"] != previous[key].get("mtime_ns", 0):
                modified.append(key)

        return {"added": added, "modified": modified, "deleted": deleted}

    def get_cache_bust_param(self, rel_path: str) -> str:
        """获取文件的cache-bust参数（?v=xxx）"""
        fp = self.fingerprints.get(rel_path)
        if fp:
            return f"?v={fp.mtime_ns}"
        return ""

    def get_stats(self) -> dict:
        """获取统计信息"""
        total_size = sum(v.size for v in self.fingerprints.values())
        by_type: Dict[str, int] = {}
        for v in self.fingerprints.values():
            ext = Path(v.path).suffix.lower()
            by_type[ext] = by_type.get(ext, 0) + 1
        return {
            "total_files": len(self.fingerprints),
            "total_size_mb": round(total_size / (1024 * 1024), 2),
            "by_type": by_type,
            "last_scan": self.last_scan_time,
            "base_dir": str(self.base_dir),
        }

    def list_assets(self, asset_type: str = "") -> List[dict]:
        """列出指定类型的资产"""
        results = []
        for v in self.fingerprints.values():
            if asset_type and not v.path.startswith(asset_type):
                continue
            results.append(v.to_dict())
        return sorted(results, key=lambda x: x["path"])


# 全局单例
_system: Optional[AssetFingerprintSystem] = None

def get_asset_fingerprint_system() -> AssetFingerprintSystem:
    global _system
    if _system is None:
        _system = AssetFingerprintSystem()
    return _system
