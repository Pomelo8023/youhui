# -*- coding: utf-8 -*-
"""
Agnes Video 2.5 Flash 云端适配器
基于 OpenAI Videos 兼容 API，支持文生视频、首尾帧控制、图片/音频参考生成。

API文档: https://wiki.agnes-ai.com/
- 创建任务: POST {base_url}/videos
- 查询任务: GET {base_url}/agnesapi?video_id=<ID>&model_name=agnes-video-2.5-flash
"""
import logging
import time
from typing import Any, Dict, Optional
from urllib.error import HTTPError
from urllib.request import Request, urlopen
import json

log = logging.getLogger(__name__)


class AgnesVideoAdapter:
    """Agnes Video 2.5 Flash 云端视频生成适配器"""

    model_id = "agnes-video-cloud"
    model_name = "Agnes Video 2.5 Flash"

    # 支持的生成模式
    SUPPORTED_MODES = ["text", "keyframe", "reference"]

    # 支持的宽高比
    SUPPORTED_ASPECT_RATIOS = ["21:9", "16:9", "4:3", "1:1", "3:4", "9:16"]

    # 时长范围
    MIN_SECONDS = 4
    MAX_SECONDS = 12

    def __init__(self, api_key: str = "", base_url: str = "https://apihub.agnes-ai.com/v1"):
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.model = "agnes-video-2.5-flash"
        self._task_cache: Dict[str, Dict[str, Any]] = {}

    @property
    def is_available(self) -> bool:
        return bool(self.api_key)

    def _headers(self) -> Dict[str, str]:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

    def _request(self, method: str, path: str, body: Optional[Dict] = None) -> Dict:
        """发送HTTP请求；出错时把后端返回的正文带出来，否则前端只能看到 400 Bad Request"""
        url = f"{self.base_url}{path}"
        data = json.dumps(body).encode("utf-8") if body else None
        req = Request(url, data=data, headers=self._headers(), method=method)
        try:
            with urlopen(req, timeout=60) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except HTTPError as e:
            detail = ""
            try:
                detail = e.read().decode("utf-8")[:400]
            except Exception:
                pass
            log.error("[AgnesVideoAdapter] 请求失败 %s %s: %s %s body=%s", method, url, e, detail, json.dumps(body, ensure_ascii=False)[:400] if body else "")
            raise RuntimeError(f"Agnes 视频接口 {e.code}: {detail or e.reason}") from e
        except Exception as e:
            log.error("[AgnesVideoAdapter] 请求失败 %s %s: %s", method, url, e)
            raise

    def generate(
        self,
        prompt: str,
        mode: str = "text",
        seconds: int = 5,
        aspect_ratio: str = "16:9",
        seed: Optional[int] = None,
        first_frame: Optional[str] = None,
        last_frame: Optional[str] = None,
        images: Optional[list] = None,
        audios: Optional[list] = None,
    ) -> Dict[str, Any]:
        """
        创建视频生成任务

        Args:
            prompt: 视频内容描述
            mode: 生成模式 text/keyframe/reference
            seconds: 视频时长 4-12秒
            aspect_ratio: 宽高比 21:9/16:9/4:3/1:1/3:4/9:16
            seed: 随机种子
            first_frame: 首帧图片URL (keyframe模式)
            last_frame: 尾帧图片URL (keyframe模式)
            images: 参考图片URL列表 (reference模式, 最多5张)
            audios: 参考音频URL列表 (reference模式, 最多3段)

        Returns:
            {task_id, video_id, status, ...}
        """
        if not self.is_available:
            raise RuntimeError("Agnes API Key未配置")

        if mode not in self.SUPPORTED_MODES:
            raise ValueError(f"不支持的模式: {mode}，支持: {self.SUPPORTED_MODES}")

        seconds = max(self.MIN_SECONDS, min(self.MAX_SECONDS, seconds))

        body: Dict[str, Any] = {
            "model": self.model,
            "prompt": prompt,
            "mode": mode,
            "seconds": str(seconds),
            "size": "720P",  # Flash固定720P
            "n": 1,
        }
        # keyframe 模式画幅跟随首帧，传 aspect_ratio 会被接口判 400
        if mode != "keyframe":
            body["aspect_ratio"] = aspect_ratio

        if seed is not None:
            body["seed"] = seed

        if mode == "keyframe":
            if first_frame:
                body["first_frame"] = first_frame
            if last_frame:
                body["last_frame"] = last_frame
            if not first_frame and not last_frame:
                raise ValueError("keyframe模式需要至少提供首帧或尾帧")

        elif mode == "reference":
            if images:
                body["images"] = images[:5]  # 最多5张
            if audios:
                body["audios"] = audios[:3]  # 最多3段
            if not images and not audios:
                raise ValueError("reference模式需要至少提供图片或音频参考")

        log.info("[AgnesVideoAdapter] 创建任务 mode=%s seconds=%s", mode, seconds)
        result = self._request("POST", "/videos", body)

        # 提取任务ID
        task_id = result.get("id") or result.get("task_id") or result.get("video_id") or ""
        video_id = result.get("video_id") or task_id

        task_info = {
            "task_id": task_id,
            "video_id": video_id,
            "status": result.get("status", "pending"),
            "prompt": prompt,
            "mode": mode,
            "created_at": time.time(),
            "raw": result,
        }
        self._task_cache[task_id] = task_info
        return task_info

    def get_status(self, task_id: str) -> Dict[str, Any]:
        """
        查询任务状态

        Returns:
            {status, progress, video_url, message, ...}
            status: pending/processing/completed/failed
        """
        cached = self._task_cache.get(task_id, {})
        video_id = cached.get("video_id") or task_id

        try:
            # 推荐方式: video_id + model_name
            path = f"/agnesapi?video_id={video_id}&model_name={self.model}"
            result = self._request("GET", path)
        except Exception:
            # 降级: 仅video_id（仅text模式）
            try:
                path = f"/agnesapi?video_id={video_id}"
                result = self._request("GET", path)
            except Exception as e:
                log.error("[AgnesVideoAdapter] 查询状态失败: %s", e)
                return {
                    "status": "error",
                    "progress": 0,
                    "message": f"查询失败: {str(e)}",
                }

        status = result.get("status", "pending").lower()

        # 统一状态映射
        status_map = {
            "pending": "pending",
            "queued": "pending",
            "processing": "processing",
            "running": "processing",
            "completed": "completed",
            "success": "completed",
            "failed": "failed",
            "error": "failed",
            "cancelled": "cancelled",
        }
        unified_status = status_map.get(status, status)

        # 提取视频URL
        video_url = (
            result.get("video_url")
            or result.get("output_url")
            or result.get("url")
            or result.get("video", {}).get("url") if isinstance(result.get("video"), dict) else None
        )

        progress = result.get("progress", 0)
        if unified_status == "completed" and not progress:
            progress = 100

        return {
            "status": unified_status,
            "progress": progress,
            "video_url": video_url,
            "message": result.get("message", ""),
            "raw": result,
        }

    def get_result(self, task_id: str, timeout: int = 300, interval: int = 2) -> Dict[str, Any]:
        """
        轮询等待任务完成

        Args:
            task_id: 任务ID
            timeout: 超时时间（秒）
            interval: 轮询间隔（秒）

        Returns:
            {status, video_url, ...}
        """
        start = time.time()
        while time.time() - start < timeout:
            status_info = self.get_status(task_id)
            status = status_info["status"]

            if status in ("completed", "failed", "cancelled"):
                return status_info

            time.sleep(interval)

        return {
            "status": "timeout",
            "progress": 0,
            "message": f"等待超时（{timeout}秒）",
        }

    def cancel(self, task_id: str) -> bool:
        """取消任务（Agnes API暂不支持取消，返回False）"""
        log.warning("[AgnesVideoAdapter] Agnes API暂不支持取消任务")
        return False

    def get_capabilities(self) -> Dict[str, Any]:
        """获取模型能力声明"""
        return {
            "model_id": self.model_id,
            "model_name": self.model_name,
            "type": "cloud",
            "modes": self.SUPPORTED_MODES,
            "max_seconds": self.MAX_SECONDS,
            "min_seconds": self.MIN_SECONDS,
            "resolutions": ["720P"],
            "aspect_ratios": self.SUPPORTED_ASPECT_RATIOS,
            "max_reference_images": 5,
            "max_reference_audios": 3,
            "supports_keyframe": True,
            "supports_reference": True,
            "supports_seed": True,
            "free": True,  # 当前限时免费
        }


# 全局单例
_adapter_instance: Optional[AgnesVideoAdapter] = None


def get_agnes_video_adapter(api_key: str = "", base_url: str = "") -> AgnesVideoAdapter:
    """获取Agnes视频适配器单例"""
    global _adapter_instance
    if _adapter_instance is None:
        _adapter_instance = AgnesVideoAdapter(
            api_key=api_key,
            base_url=base_url or "https://apihub.agnes-ai.com/v1",
        )
    return _adapter_instance
