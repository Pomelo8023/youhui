# -*- coding: utf-8 -*-
"""
柚绘 - Vidu Q3 云端视频适配器
Vidu Q3：为剧而生，万物可参，音画同出
"""
import os
import logging
import requests
from typing import Optional, Dict, Any

logger = logging.getLogger(__name__)

VIDU_API_URL = "https://api.vidu.com/v1"


class ViduQ3Adapter:
    """Vidu Q3 云端视频生成"""

    def __init__(self, api_key: str = ""):
        self.api_key = api_key or os.environ.get("VIDU_API_KEY", "")
        self.base_url = VIDU_API_URL

    @property
    def is_configured(self) -> bool:
        return bool(self.api_key)

    def generate(self, prompt: str, duration: int = 5, resolution: str = "720p") -> Dict[str, Any]:
        """生成视频"""
        if not self.is_configured:
            return {"error": "未配置 Vidu API Key"}

        try:
            r = requests.post(
                f"{self.base_url}/videos",
                headers={"Authorization": f"Bearer {self.api_key}"},
                json={
                    "model": "vidu-q3",
                    "prompt": prompt,
                    "duration": duration,
                    "resolution": resolution,
                },
                timeout=120,
            )
            r.raise_for_status()
            return r.json()
        except Exception as e:
            logger.error(f"Vidu Q3 调用失败: {e}")
            return {"error": str(e)}


# 全局单例
_adapter: Optional[ViduQ3Adapter] = None


def get_vidu_adapter() -> ViduQ3Adapter:
    global _adapter
    if _adapter is None:
        _adapter = ViduQ3Adapter()
    return _adapter
