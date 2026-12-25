# -*- coding: utf-8 -*-
"""
Agnes AI 统一服务入口
整合 Agnes Video 2.5 Flash（视频）、Agnes Image 2.5 Flash（图像）、Agnes 3.0 Flash（文本）。

使用方式:
    from backend.adapters.agnes_service import get_agnes_service
    service = get_agnes_service(api_key="sk-xxx")
    # 文生视频
    task = service.video.generate(prompt="...", seconds=5)
    # 文生图
    image = service.image.generate(prompt="...", size="2K", ratio="16:9")
    # 文本对话
    reply = service.text.simple_chat("你好")
"""
import logging
from typing import Optional

from utils.key_pool import get_key_pool
from .agnes_video_adapter import AgnesVideoAdapter, get_agnes_video_adapter
from .agnes_image_adapter import AgnesImageAdapter, get_agnes_image_adapter
from .agnes_text_adapter import AgnesTextAdapter, get_agnes_text_adapter

log = logging.getLogger(__name__)


class AgnesService:
    """Agnes AI 统一服务"""

    def __init__(self, api_key: str = "", base_url: str = "https://apihub.agnes-ai.com/v1"):
        self.base_url = base_url
        self._key_pool = get_key_pool()
        # 如果传入了api_key，添加到密钥池
        if api_key and api_key not in [k.key for k in self._key_pool._keys]:
            self._key_pool.add_key(api_key, "手动传入")
        self._video: Optional[AgnesVideoAdapter] = None
        self._image: Optional[AgnesImageAdapter] = None
        self._text: Optional[AgnesTextAdapter] = None

    @property
    def api_key(self) -> str:
        """从密钥池获取当前可用密钥（自动轮询+熔断切换）"""
        return self._key_pool.get_current_key() or ""

    def report_result(self, success: bool, error_type: str = ""):
        """报告调用结果，更新密钥池状态"""
        key = self._key_pool.get_current_key()
        if key:
            self._key_pool.report_result(key, success, error_type)

    @property
    def video(self) -> AgnesVideoAdapter:
        """视频生成适配器"""
        if self._video is None:
            self._video = get_agnes_video_adapter(self.api_key, self.base_url)
        return self._video

    @property
    def image(self) -> AgnesImageAdapter:
        """图像生成适配器"""
        if self._image is None:
            self._image = get_agnes_image_adapter(self.api_key, self.base_url)
        return self._image

    @property
    def text(self) -> AgnesTextAdapter:
        """文本模型适配器"""
        if self._text is None:
            self._text = get_agnes_text_adapter(self.api_key, self.base_url)
        return self._text

    @property
    def is_available(self) -> bool:
        """API是否可用"""
        return bool(self.api_key)

    def get_all_capabilities(self) -> dict:
        """获取所有模型能力"""
        return {
            "video": self.video.get_capabilities(),
            "image": self.image.get_capabilities(),
            "text": self.text.get_capabilities(),
        }

    def test_connection(self) -> dict:
        """测试API连通性（用文本模型发一个简单请求）"""
        try:
            result = self.text.simple_chat("回复OK", max_tokens=10)
            return {
                "success": True,
                "message": "API连接正常",
                "reply": result[:50],
            }
        except Exception as e:
            return {
                "success": False,
                "message": f"API连接失败: {str(e)}",
            }


# 全局单例
_service_instance: Optional[AgnesService] = None


def get_agnes_service(api_key: str = "", base_url: str = "") -> AgnesService:
    """获取Agnes服务单例"""
    global _service_instance
    if _service_instance is None:
        _service_instance = AgnesService(
            api_key=api_key,
            base_url=base_url or "https://apihub.agnes-ai.com/v1",
        )
    return _service_instance
