# -*- coding: utf-8 -*-
"""
P0-3: 全局资产管理器

角色/场景/道具的全局资产池，一次注册全流程复用，通过名称引用无需连线。
"""

import os
import json
import hashlib
import logging
from pathlib import Path
from dataclasses import dataclass, field, asdict
from typing import Dict, List, Optional, Any
from datetime import datetime

logger = logging.getLogger(__name__)


# ============================================================
# 资产类型
# ============================================================

ASSET_TYPES = ("character", "scene", "prop", "reference", "audio", "video", "style")

ASSET_TYPE_LABELS = {
    "character": "角色",
    "scene": "场景",
    "prop": "道具",
    "reference": "参考图",
    "audio": "音频",
    "video": "视频",
    "style": "风格",
}


@dataclass
class Asset:
    """资产项"""
    asset_id: str
    name: str
    asset_type: str  # character / scene / prop / reference / audio / video / style
    file_path: str
    file_hash: str = ""
    thumbnail: str = ""
    description: str = ""
    tags: List[str] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    used_count: int = 0
    slot_id: str = ""  # 场景A~H / 角色A~H / 道具A~H


class AssetPool:
    """全局资产池"""

    def __init__(self, storage_dir: Optional[str] = None):
        self._assets: Dict[str, Asset] = {}
        self._storage_dir = storage_dir
        if storage_dir:
            os.makedirs(storage_dir, exist_ok=True)
            self._load()

    def _hash_file(self, filepath: str) -> str:
        """计算文件哈希"""
        if not os.path.exists(filepath):
            return ""
        h = hashlib.md5()
        with open(filepath, "rb") as f:
            for chunk in iter(lambda: f.read(8192), b""):
                h.update(chunk)
        return h.hexdigest()[:12]

    def register(
        self,
        name: str,
        asset_type: str,
        file_path: str,
        description: str = "",
        tags: Optional[List[str]] = None,
        slot_id: str = "",
        metadata: Optional[Dict] = None,
    ) -> Asset:
        """注册一个资产到全局池"""
        if asset_type not in ASSET_TYPES:
            raise ValueError(f"不支持的资产类型: {asset_type}")

        file_hash = self._hash_file(file_path)
        asset_id = f"{asset_type}_{file_hash}_{len(self._assets)}"

        asset = Asset(
            asset_id=asset_id,
            name=name,
            asset_type=asset_type,
            file_path=file_path,
            file_hash=file_hash,
            description=description,
            tags=tags or [],
            slot_id=slot_id,
            metadata=metadata or {},
        )
        self._assets[asset_id] = asset
        self._save()
        logger.info(f"注册资产: {name} ({asset_type}) -> {asset_id}")
        return asset

    def unregister(self, asset_id: str) -> bool:
        """移除资产"""
        if asset_id in self._assets:
            del self._assets[asset_id]
            self._save()
            return True
        return False

    def get(self, asset_id: str) -> Optional[Asset]:
        """按ID获取"""
        return self._assets.get(asset_id)

    def get_by_name(self, name: str, asset_type: Optional[str] = None) -> Optional[Asset]:
        """按名称获取"""
        for asset in self._assets.values():
            if asset.name == name:
                if asset_type is None or asset.asset_type == asset_type:
                    return asset
        return None

    def get_by_slot(self, slot_id: str) -> Optional[Asset]:
        """按槽位获取（角色A/场景B等）"""
        for asset in self._assets.values():
            if asset.slot_id == slot_id:
                return asset
        return None

    def list_by_type(self, asset_type: str) -> List[Asset]:
        """按类型列出"""
        return [a for a in self._assets.values() if a.asset_type == asset_type]

    def list_all(self) -> List[Asset]:
        """列出全部"""
        return list(self._assets.values())

    def search(self, keyword: str, asset_type: Optional[str] = None) -> List[Asset]:
        """搜索资产"""
        keyword = keyword.lower()
        results = []
        for asset in self._assets.values():
            if asset_type and asset.asset_type != asset_type:
                continue
            if (keyword in asset.name.lower() or
                keyword in asset.description.lower() or
                any(keyword in t.lower() for t in asset.tags)):
                results.append(asset)
        return results

    def increment_usage(self, asset_id: str):
        """增加使用计数"""
        if asset_id in self._assets:
            self._assets[asset_id].used_count += 1

    def assign_slot(self, asset_id: str, slot_id: str) -> bool:
        """分配槽位（角色A~H/场景A~H/道具A~H）"""
        asset = self._assets.get(asset_id)
        if asset:
            # 清除同槽位的其他资产
            for a in self._assets.values():
                if a.slot_id == slot_id and a.asset_id != asset_id:
                    a.slot_id = ""
            asset.slot_id = slot_id
            self._save()
            return True
        return False

    def get_slot_map(self) -> Dict[str, str]:
        """获取槽位->资产路径映射（工作流用）"""
        return {a.slot_id: a.file_path for a in self._assets.values() if a.slot_id}

    def _save(self):
        """持久化"""
        if not self._storage_dir:
            return
        data = {aid: asdict(a) for aid, a in self._assets.items()}
        path = os.path.join(self._storage_dir, "asset_pool.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    def _load(self):
        """加载"""
        path = os.path.join(self._storage_dir, "asset_pool.json")
        if not os.path.exists(path):
            return
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            for aid, adata in data.items():
                self._assets[aid] = Asset(**adata)
        except Exception as e:
            logger.warning(f"加载资产池失败: {e}")

    def stats(self) -> Dict[str, int]:
        """统计"""
        result = {"total": len(self._assets)}
        for t in ASSET_TYPES:
            result[t] = len(self.list_by_type(t))
        return result


# 全局单例
_pool: Optional[AssetPool] = None


def get_asset_pool(storage_dir: Optional[str] = None) -> AssetPool:
    global _pool
    if _pool is None:
        _pool = AssetPool(storage_dir=storage_dir)
    return _pool
