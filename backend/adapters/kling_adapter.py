# -*- coding: utf-8 -*-
"""
可灵 Kling 视频生成 Adapter
- 前端填 Bearer Token（兼容官方/阿里云/腾讯云代理）
- 异步任务：创建 → 轮询 → 取结果
"""
import os
import time
import logging
import requests
from typing import Optional, Dict

logger = logging.getLogger(__name__)

# 默认端点（国内）
DEFAULT_BASE_URL = "https://api-beijing.klingai.com/v1"

# 任务字典（模块级存储，重启清空）
_KLING_TASKS: Dict[str, dict] = {}


class KlingVideoAdapter:
    """可灵文生视频/图生视频"""

    def __init__(self, api_key: str = "", base_url: str = ""):
        self.api_key = api_key or os.environ.get("KLING_API_KEY", "")
        self.base_url = (base_url or os.environ.get("KLING_BASE_URL") or DEFAULT_BASE_URL).rstrip("/")

    def _headers(self) -> dict:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

    def generate(
        self,
        prompt: str,
        duration: int = 5,
        aspect_ratio: str = "16:9",
        image_url: str = "",
        mode: str = "std",
    ) -> dict:
        """
        创建生成任务
        image_url 非空 = 图生视频；否则文生视频
        """
        if not self.api_key:
            return {"success": False, "error": "未配置可灵 API Key"}

        payload = {
            "model_name": "kling-v2-5",
            "mode": mode,  # std / pro
            "prompt": prompt,
            "duration": duration,
            "aspect_ratio": aspect_ratio,
        }
        if image_url:
            payload["image"] = image_url
            url = f"{self.base_url}/videos/image2video"
        else:
            url = f"{self.base_url}/videos/text2video"

        try:
            resp = requests.post(url, json=payload, headers=self._headers(), timeout=30)
            data = resp.json()
            if resp.status_code != 200:
                return {"success": False, "error": f"HTTP {resp.status_code}: {data}"}

            task_id = data.get("data", {}).get("task_id") or data.get("task_id")
            if not task_id:
                return {"success": False, "error": f"未拿到 task_id: {data}"}

            _KLING_TASKS[task_id] = {
                "status": "submitted",
                "created_at": time.time(),
            }
            return {
                "success": True,
                "task_id": task_id,
                "status": "submitted",
            }
        except Exception as e:
            logger.error("kling generate: %s", e)
            return {"success": False, "error": str(e)}

    def get_status(self, task_id: str) -> dict:
        """查询任务状态"""
        if not self.api_key:
            return {"status": "failed", "error": "未配置 Key"}

        url = f"{self.base_url}/videos/text2video/{task_id}"
        try:
            resp = requests.get(url, headers=self._headers(), timeout=15)
            data = resp.json()
            d = data.get("data", {})
            status = d.get("task_status", "unknown")

            result = {
                "status": status,
                "video_url": "",
                "error": "",
            }
            if status == "succeed":
                videos = d.get("task_result", {}).get("videos", [])
                if videos:
                    result["video_url"] = videos[0].get("url", "")
            elif status == "failed":
                result["error"] = d.get("task_status_msg", "生成失败")
            return result
        except Exception as e:
            return {"status": "failed", "error": str(e)}
