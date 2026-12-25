# -*- coding: utf-8 -*-
"""柚绘 - ComfyUI 环境自检

地址不再写死：统一用 utils.comfyui_discovery 里配置/自动发现的结果，
用户换了端口或换了机器，这里跟着走。
"""
import logging
from typing import Dict, List

import requests

from utils.comfyui_discovery import normalize_url

logger = logging.getLogger(__name__)

DEFAULT_URL = "http://127.0.0.1:8188"

# 必需节点（基础版）
REQUIRED_NODES_BASIC = [
    "UNETLoader", "CLIPLoader", "VAELoader",
    "MiniMaxH3ImageToVideo", "MiniMaxH3SigmaShift",
    "RandomNoise", "BasicGuider", "KSamplerSelect",
    "BasicScheduler", "SamplerCustomAdvanced",
    "VAEDecode", "VAEDecodeAudio", "CreateVideo", "SaveVideo",
    "ModelAttentionBackend",
]

# 可选节点（装了加速，没装也能跑）
OPTIONAL_NODES = {
    "PatchSageAttentionKj": "KJNodes（SageAttention 加速，快50%）",
    "easy clearCacheAll": "ComfyUI-Easy-Use（防 OOM）",
}


def comfyui_url() -> str:
    """当前生效的 ComfyUI 地址（配置里是什么就用什么）"""
    try:
        from core.config import get_config
        url = normalize_url(getattr(get_config(), "comfyui_url", "") or "")
        if url:
            return url
    except Exception:  # noqa: BLE001
        pass
    return DEFAULT_URL


def check_comfyui_online(timeout: float = 3.0) -> bool:
    """检查 ComfyUI 是否在线"""
    try:
        r = requests.get(f"{comfyui_url()}/system_stats", timeout=timeout)
        return r.status_code == 200
    except Exception:  # noqa: BLE001
        return False


def list_available_nodes() -> List[str]:
    """获取 ComfyUI 所有可用节点

    原来对 requests.Response 调 model_dump_json()（pydantic 的方法），
    必然抛 AttributeError 再被吞掉，导致节点列表永远是空、界面显示"节点全缺"。
    """
    try:
        r = requests.get(f"{comfyui_url()}/object_info", timeout=8)
        if r.status_code != 200:
            return []
        data = r.json()
        return list(data.keys()) if isinstance(data, dict) else []
    except Exception as e:  # noqa: BLE001
        logger.debug(f"[comfyui-check] 拉取节点失败: {e}")
        return []


def check_nodes() -> Dict:
    """检查节点是否齐全"""
    if not check_comfyui_online():
        return {
            "online": False,
            "missing_required": REQUIRED_NODES_BASIC,
            "missing_optional": list(OPTIONAL_NODES.keys()),
            "warnings": [f"ComfyUI 未启动（{comfyui_url()}）"],
        }

    available = set(list_available_nodes())
    missing_required = [n for n in REQUIRED_NODES_BASIC if n not in available]
    missing_optional = []
    for node, desc in OPTIONAL_NODES.items():
        if node not in available:
            missing_optional.append(f"{node}（{desc}）")

    warnings = []
    if missing_required:
        warnings.append(f"缺必需节点: {', '.join(missing_required)}")
    if missing_optional:
        warnings.append(f"缺可选节点（加速用）: {', '.join(missing_optional)}")

    return {
        "online": True,
        "missing_required": missing_required,
        "missing_optional": missing_optional,
        "warnings": warnings,
    }


if __name__ == "__main__":
    import json
    result = check_nodes()
    print(json.dumps(result, ensure_ascii=False, indent=2))
