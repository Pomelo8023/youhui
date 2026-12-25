# -*- coding: utf-8 -*-
"""
P2-2: 混合模型加载器（内存高效）

借鉴JR项目的h3_hybrid_loader：
- FL-base模型常驻显存
- REF模型按需加载/卸载
- 支持模型预热和LRU缓存
- 显存预算管理
"""

import os
import time
import logging
from dataclasses import dataclass, field
from typing import Dict, Optional, List, Tuple, Any
from collections import OrderedDict

logger = logging.getLogger(__name__)


# ============================================================
# 模型类型
# ============================================================

MODEL_TYPES = {
    "fl_base": {
        "name": "FL基础模型",
        "always_resident": True,
        "vram_gb": 6.5,
        "description": "FLUX基础模型，常驻显存",
    },
    "ref": {
        "name": "REF参考模型",
        "always_resident": False,
        "vram_gb": 3.2,
        "description": "参考图模型，按需加载",
    },
    "vae": {
        "name": "VAE",
        "always_resident": True,
        "vram_gb": 0.5,
        "description": "VAE编解码器，常驻",
    },
    "clip": {
        "name": "CLIP文本编码器",
        "always_resident": True,
        "vram_gb": 1.2,
        "description": "文本编码器，常驻",
    },
    "upscaler": {
        "name": "放大模型",
        "always_resident": False,
        "vram_gb": 2.0,
        "description": "超分模型，按需加载",
    },
    "controlnet": {
        "name": "ControlNet",
        "always_resident": False,
        "vram_gb": 2.5,
        "description": "控制网络，按需加载",
    },
    "lora": {
        "name": "LoRA",
        "always_resident": False,
        "vram_gb": 0.2,
        "description": "LoRA微调，按需加载",
    },
}


@dataclass
class LoadedModel:
    """已加载模型"""
    model_id: str
    model_type: str
    path: str
    loaded_at: float = 0.0
    last_used_at: float = 0.0
    vram_gb: float = 0.0
    ref_count: int = 0
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class LoaderConfig:
    """加载器配置"""
    total_vram_gb: float = 12.0  # 总显存预算
    reserved_vram_gb: float = 2.0  # 预留显存
    max_cached_models: int = 5  # 最大缓存模型数
    lru_enabled: bool = True
    auto_unload: bool = True
    warmup_on_start: bool = True
    models_dir: str = ""


# ============================================================
# 混合加载器
# ============================================================

class HybridModelLoader:
    """
    混合模型加载器

    - 常驻模型（FL-base/VAE/CLIP）启动时加载，不卸载
    - 按需模型（REF/Upscaler/ControlNet/LoRA）使用时加载，LRU缓存
    - 显存不足时自动卸载最久未使用的按需模型
    """

    def __init__(self, config: Optional[LoaderConfig] = None):
        self.config = config or LoaderConfig()
        self._loaded: OrderedDict[str, LoadedModel] = OrderedDict()
        self._resident_models: List[str] = []  # 常驻模型ID列表

    @property
    def used_vram_gb(self) -> float:
        """已用显存"""
        return sum(m.vram_gb for m in self._loaded.values())

    @property
    def available_vram_gb(self) -> float:
        """可用显存"""
        return self.config.total_vram_gb - self.config.reserved_vram_gb - self.used_vram_gb

    @property
    def loaded_count(self) -> int:
        return len(self._loaded)

    # --------------------------------------------------------
    # 模型加载
    # --------------------------------------------------------

    def load_model(
        self,
        model_id: str,
        model_type: str,
        path: str,
        metadata: Optional[Dict] = None,
    ) -> Tuple[bool, str]:
        """
        加载模型

        Returns: (是否成功, 消息)
        """
        # 已加载则增加引用计数
        if model_id in self._loaded:
            model = self._loaded[model_id]
            model.ref_count += 1
            model.last_used_at = time.time()
            self._loaded.move_to_end(model_id)
            return True, f"模型已加载，引用计数={model.ref_count}"

        # 检查模型类型
        type_info = MODEL_TYPES.get(model_type, {})
        vram = type_info.get("vram_gb", 1.0)

        # 检查显存
        if vram > self.available_vram_gb:
            if not self._evict_for_vram(vram):
                return False, f"显存不足，需要{vram}GB，可用{self.available_vram_gb:.1f}GB"

        # 检查缓存数量
        if (not type_info.get("always_resident", False) and
                len(self._loaded) >= self.config.max_cached_models):
            self._evict_lru(1)

        # 加载模型（实际加载由ComfyUI执行，这里记录状态）
        model = LoadedModel(
            model_id=model_id,
            model_type=model_type,
            path=path,
            loaded_at=time.time(),
            last_used_at=time.time(),
            vram_gb=vram,
            ref_count=1,
            metadata=metadata or {},
        )
        self._loaded[model_id] = model

        if type_info.get("always_resident", False):
            self._resident_models.append(model_id)

        logger.info(f"模型加载: {model_id} ({model_type}, {vram}GB)")
        return True, f"模型加载成功，已用显存{self.used_vram_gb:.1f}GB"

    def unload_model(self, model_id: str, force: bool = False) -> Tuple[bool, str]:
        """
        卸载模型

        Args:
            model_id: 模型ID
            force: 强制卸载（忽略引用计数和常驻标记）
        """
        if model_id not in self._loaded:
            return False, "模型未加载"

        model = self._loaded[model_id]

        # 常驻模型不卸载（除非force）
        if model.model_id in self._resident_models and not force:
            return False, "常驻模型，不允许卸载"

        # 引用计数>0时减少计数
        if model.ref_count > 1 and not force:
            model.ref_count -= 1
            return True, f"引用计数减少，剩余={model.ref_count}"

        del self._loaded[model_id]
        if model_id in self._resident_models:
            self._resident_models.remove(model_id)

        logger.info(f"模型卸载: {model_id} (释放{model.vram_gb}GB)")
        return True, f"模型已卸载，释放{model.vram_gb}GB"

    def release_model(self, model_id: str) -> None:
        """释放模型引用（使用完毕后调用）"""
        if model_id in self._loaded:
            model = self._loaded[model_id]
            if model.ref_count > 0:
                model.ref_count -= 1
            model.last_used_at = time.time()

    # --------------------------------------------------------
    # 显存管理
    # --------------------------------------------------------

    def _evict_for_vram(self, needed_vram: float) -> bool:
        """为需要的显存腾出空间"""
        evicted = 0.0
        # 按LRU顺序卸载非常驻模型
        for mid in list(self._loaded.keys()):
            if mid in self._resident_models:
                continue
            model = self._loaded[mid]
            if model.ref_count > 0:
                continue
            del self._loaded[mid]
            evicted += model.vram_gb
            logger.info(f"显存回收: 卸载{mid} ({model.vram_gb}GB)")
            if self.available_vram_gb >= needed_vram:
                return True
        return self.available_vram_gb >= needed_vram

    def _evict_lru(self, count: int = 1) -> int:
        """LRU卸载"""
        evicted = 0
        for mid in list(self._loaded.keys()):
            if evicted >= count:
                break
            if mid in self._resident_models:
                continue
            model = self._loaded[mid]
            if model.ref_count > 0:
                continue
            del self._loaded[mid]
            evicted += 1
        return evicted

    def cleanup_unused(self, max_age_seconds: int = 300) -> int:
        """清理长时间未使用的模型"""
        now = time.time()
        cleaned = 0
        for mid in list(self._loaded.keys()):
            if mid in self._resident_models:
                continue
            model = self._loaded[mid]
            if model.ref_count == 0 and (now - model.last_used_at) > max_age_seconds:
                del self._loaded[mid]
                cleaned += 1
        return cleaned

    # --------------------------------------------------------
    # 预热
    # --------------------------------------------------------

    def warmup(self, model_configs: List[Dict]) -> Dict:
        """
        预热常驻模型

        Args:
            model_configs: [{"id": "", "type": "fl_base", "path": ""}, ...]

        Returns: 预热结果
        """
        results = {"loaded": [], "failed": [], "vram_used": 0.0}
        for cfg in model_configs:
            type_info = MODEL_TYPES.get(cfg.get("type", ""), {})
            if type_info.get("always_resident", False):
                ok, msg = self.load_model(
                    cfg["id"], cfg["type"], cfg["path"], cfg.get("metadata")
                )
                if ok:
                    results["loaded"].append(cfg["id"])
                else:
                    results["failed"].append({"id": cfg["id"], "error": msg})
        results["vram_used"] = self.used_vram_gb
        return results

    # --------------------------------------------------------
    # 查询
    # --------------------------------------------------------

    def get_status(self) -> Dict:
        """获取加载器状态"""
        return {
            "total_vram_gb": self.config.total_vram_gb,
            "used_vram_gb": round(self.used_vram_gb, 2),
            "available_vram_gb": round(self.available_vram_gb, 2),
            "loaded_count": self.loaded_count,
            "resident_count": len(self._resident_models),
            "cached_count": self.loaded_count - len(self._resident_models),
            "models": [
                {
                    "id": m.model_id,
                    "type": m.model_type,
                    "vram_gb": m.vram_gb,
                    "ref_count": m.ref_count,
                    "resident": m.model_id in self._resident_models,
                    "last_used_seconds_ago": round(time.time() - m.last_used_at, 1),
                }
                for m in self._loaded.values()
            ],
        }

    def get_model(self, model_id: str) -> Optional[LoadedModel]:
        return self._loaded.get(model_id)

    def is_loaded(self, model_id: str) -> bool:
        return model_id in self._loaded


# ============================================================
# 便捷函数
# ============================================================

def create_loader(vram_gb: float = 12.0, models_dir: str = "") -> HybridModelLoader:
    """创建加载器实例"""
    config = LoaderConfig(total_vram_gb=vram_gb, models_dir=models_dir)
    return HybridModelLoader(config)


def list_model_types() -> List[Dict]:
    """列出所有模型类型"""
    return [{"id": k, **v} for k, v in MODEL_TYPES.items()]
