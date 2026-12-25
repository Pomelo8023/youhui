# -*- coding: utf-8 -*-
"""
柚绘 - ComfyUI 控件表（widget schema）

内置表只能覆盖常见节点。WAN2.2、LTX、CogVideo、SCAIL 这些自定义节点包
（XB_* / WanImageToVideo / ManualSigmas ...）的控件顺序，只有 ComfyUI 自己知道。

所以这里不猜：起一次 ComfyUI，拉一次 /object_info，按它的 input_order
把每个节点类型的控件顺序算出来，落盘缓存。之后遇到位置式控件就能准确归位，
不用把节点名字硬编码进来。
"""

from __future__ import annotations

import json
import logging
import os
import tempfile
import time
import urllib.request
from typing import Any, Callable, Dict, List, Optional

log = logging.getLogger(__name__)

# 这些类型是"连线"，不是控件，不占 widgets_values 的位置
_LINK_TYPES = {
    "MODEL", "CLIP", "VAE", "IMAGE", "LATENT", "AUDIO", "VIDEO", "MASK",
    "CONDITIONING", "CONTROL_NET", "CLIP_VISION", "STYLE_MODEL", "UPSCALE_MODEL",
    "SIGMAS", "SAMPLER", "SCHEDULER", "NOISE", "GUIDER", "CLIP_VISION_OUTPUT",
    "WEBCAM", "PHOTOMAKER",
}

# seed 后面那个"fixed / randomize"伪控件，占位但不要写进 inputs
_PSEUDO_WIDGET_NAMES = {"control_after_generate", "control_before_generate"}

CACHE_TTL = 300.0
FAIL_TTL = 60.0  # 拉失败也要记一笔，否则每个模板都重试一次超时
_MEMORY_CACHE: Dict[str, tuple] = {}
_FAILED_AT: Dict[str, float] = {}
_DISK_CACHE_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "temp", "comfy_object_info.json"
)


def _cache_key(url: str) -> str:
    return (url or "http://127.0.0.1:8188").rstrip("/")


def _is_widget_input(spec: Any) -> bool:
    """judge 一个 input spec 是不是控件（有值、要占位）"""
    if not isinstance(spec, (list, tuple)) or not spec:
        return False
    kind = spec[0]
    if isinstance(kind, list):  # 下拉选项
        return True
    if isinstance(kind, str) and kind.upper() in ("INT", "FLOAT", "STRING", "BOOLEAN"):
        return True
    return False


def schema_from_object_info(node_def: Dict[str, Any]) -> Optional[List[Optional[str]]]:
    """把一个节点定义转成控件名顺序表；None 位表示伪控件"""
    if not isinstance(node_def, dict):
        return None
    inputs = node_def.get("input") or {}
    if not isinstance(inputs, dict):
        return None

    order = node_def.get("input_order") or {}
    names: List[str] = []
    if isinstance(order, dict) and order:
        for group in ("required", "optional"):
            names.extend([str(n) for n in (order.get(group) or [])])
    if not names:
        for group in ("required", "optional"):
            names.extend([str(n) for n in ((inputs.get(group) or {}).keys())])

    schema: List[Optional[str]] = []
    for name in names:
        spec = None
        for group in ("required", "optional"):
            group_inputs = inputs.get(group) or {}
            if name in group_inputs:
                spec = group_inputs[name]
                break
        if not _is_widget_input(spec):
            continue  # 连线输入不占位置
        schema.append(None if name in _PSEUDO_WIDGET_NAMES else name)
    return schema


def _load_disk_cache(url: str) -> Optional[Dict[str, Any]]:
    try:
        if not os.path.isfile(_DISK_CACHE_PATH):
            return None
        with open(_DISK_CACHE_PATH, encoding="utf-8") as f:
            payload = json.load(f)
        if payload.get("url") != _cache_key(url):
            return None
        if time.time() - float(payload.get("saved_at", 0)) > 86400:
            return None
        return payload.get("object_info") or None
    except Exception:  # noqa: BLE001
        return None


def _save_disk_cache(url: str, object_info: Dict[str, Any]) -> None:
    try:
        os.makedirs(os.path.dirname(_DISK_CACHE_PATH), exist_ok=True)
        with open(_DISK_CACHE_PATH, "w", encoding="utf-8") as f:
            json.dump({"url": _cache_key(url), "saved_at": time.time(), "object_info": object_info},
                      f, ensure_ascii=False)
    except Exception as exc:  # noqa: BLE001
        log.debug("[widget_schema] 写缓存失败: %s", exc)


def fetch_object_info(comfyui_url: str = "", timeout: float = 5.0,
                      force: bool = False) -> Dict[str, Any]:
    """拉 ComfyUI /object_info（内存缓存 5 分钟，磁盘缓存 1 天）"""
    url = _cache_key(comfyui_url)
    now = time.time()
    if not force:
        cached = _MEMORY_CACHE.get(url)
        if cached and now - cached[0] < CACHE_TTL:
            return cached[1]
        failed = _FAILED_AT.get(url)
        if failed and now - failed < FAIL_TTL:
            return {}
        disk = _load_disk_cache(url)
        if disk:
            _MEMORY_CACHE[url] = (now, disk)
            return disk

    try:
        req = urllib.request.Request(f"{url}/object_info", method="GET")
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        if isinstance(data, dict) and data:
            _MEMORY_CACHE[url] = (now, data)
            _FAILED_AT.pop(url, None)
            _save_disk_cache(url, data)
            log.info("[widget_schema] 已拉取 %d 个节点定义", len(data))
            return data
        _FAILED_AT[url] = now
    except Exception as exc:  # noqa: BLE001
        _FAILED_AT[url] = now
        log.debug("[widget_schema] 拉 object_info 失败: %s", exc)
    return {}


def build_schema_map(object_info: Dict[str, Any]) -> Dict[str, List[Optional[str]]]:
    """{class_type: 控件名顺序}"""
    result: Dict[str, List[Optional[str]]] = {}
    for cls, node_def in (object_info or {}).items():
        schema = schema_from_object_info(node_def)
        if schema is not None:
            result[str(cls)] = schema
    return result


class ComfySchemaProvider:
    """给 widget_normalizer 用的控件表来源：先内置表，再问 ComfyUI"""

    def __init__(self, comfyui_url: str = "", object_info: Optional[Dict[str, Any]] = None):
        self.comfyui_url = comfyui_url
        self._map: Optional[Dict[str, List[Optional[str]]]] = None
        self._object_info = object_info

    def _ensure(self) -> Dict[str, List[Optional[str]]]:
        if self._map is None:
            info = self._object_info if self._object_info is not None else fetch_object_info(self.comfyui_url)
            self._map = build_schema_map(info)
        return self._map

    def __call__(self, class_type: str) -> Optional[List[Optional[str]]]:
        return self._ensure().get(str(class_type))


def clear_cache() -> None:
    _MEMORY_CACHE.clear()
    _FAILED_AT.clear()
    try:
        if os.path.isfile(_DISK_CACHE_PATH):
            os.remove(_DISK_CACHE_PATH)
    except Exception:  # noqa: BLE001
        pass


SchemaProvider = Callable[[str], Optional[List[Optional[str]]]]
