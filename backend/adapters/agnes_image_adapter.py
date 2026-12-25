# -*- coding: utf-8 -*-
"""
Agnes Image 2.5 Flash 云端图像适配器
支持文生图、图生图、多图合成，1K/2K/3K/4K尺寸。

API文档: https://wiki.agnes-ai.com/
- 端点: POST {base_url}/images/generations
"""
import base64
import logging
import time
from typing import Any, Dict, List, Optional
from urllib.request import Request, urlopen
import json

log = logging.getLogger(__name__)


class AgnesImageAdapter:
    """Agnes Image 2.5 Flash 云端图像生成适配器"""

    model_id = "agnes-image-cloud"
    model_name = "Agnes Image 2.5 Flash"

    # 支持的尺寸档位
    SUPPORTED_SIZES = ["1K", "2K", "3K", "4K"]

    # 支持的宽高比
    SUPPORTED_RATIOS = ["1:1", "3:4", "4:3", "16:9", "9:16", "2:3", "3:2", "21:9"]

    # 尺寸映射表（ratio -> size -> 像素）
    SIZE_MAP = {
        "1:1": {"1K": "1024x1024", "2K": "2048x2048", "3K": "3072x3072", "4K": "4096x4096"},
        "3:4": {"1K": "864x1152", "2K": "1728x2304", "3K": "2592x3456", "4K": "3456x4608"},
        "4:3": {"1K": "1152x864", "2K": "2304x1728", "3K": "3456x2592", "4K": "4608x3456"},
        "16:9": {"1K": "1312x736", "2K": "2624x1472", "3K": "3936x2208", "4K": "5248x2944"},
        "9:16": {"1K": "736x1312", "2K": "1472x2624", "3K": "2208x3936", "4K": "2944x5248"},
        "2:3": {"1K": "832x1248", "2K": "1664x2496", "3K": "2496x3744", "4K": "3328x4992"},
        "3:2": {"1K": "1248x832", "2K": "2496x1664", "3K": "3744x2496", "4K": "4992x3328"},
        "21:9": {"1K": "1568x672", "2K": "3136x1344", "3K": "4704x2016", "4K": "6272x2688"},
    }

    def __init__(self, api_key: str = "", base_url: str = "https://apihub.agnes-ai.com/v1"):
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.model = "agnes-image-2.5-flash"

    @property
    def is_available(self) -> bool:
        return bool(self.api_key)

    def _headers(self) -> Dict[str, str]:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

    def _request(self, body: Dict) -> Dict:
        """发送图像生成请求"""
        url = f"{self.base_url}/images/generations"
        data = json.dumps(body).encode("utf-8")
        req = Request(url, data=data, headers=self._headers(), method="POST")
        try:
            with urlopen(req, timeout=120) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except Exception as e:
            log.error("[AgnesImageAdapter] 请求失败: %s", e)
            raise

    def generate(
        self,
        prompt: str,
        size: str = "2K",
        ratio: str = "16:9",
        images: Optional[List[str]] = None,
        return_base64: bool = False,
    ) -> Dict[str, Any]:
        """
        生成图像

        Args:
            prompt: 图像描述
            size: 尺寸档位 1K/2K/3K/4K
            ratio: 宽高比
            images: 参考图像URL或Data URI列表（图生图/多图合成）
            return_base64: 是否返回Base64

        Returns:
            {url, b64_json, revised_prompt, ...}
        """
        if not self.is_available:
            raise RuntimeError("Agnes API Key未配置")

        if size not in self.SUPPORTED_SIZES:
            # 尝试兼容精确尺寸写法
            if "x" in size:
                pass  # 直接使用
            else:
                size = "2K"

        body: Dict[str, Any] = {
            "model": self.model,
            "prompt": prompt,
            "size": size,
            "extra_body": {
                "response_format": "b64_json" if return_base64 else "url",
            },
        }

        # 图生图/多图合成
        if images:
            body["extra_body"]["image"] = images

        log.info("[AgnesImageAdapter] 生成图像 size=%s ratio=%s img2img=%s",
                 size, ratio, bool(images))

        result = self._request(body)

        # 提取结果
        data_list = result.get("data", [])
        if not data_list:
            raise RuntimeError(f"图像生成失败: {result}")

        first = data_list[0]
        output = {
            "url": first.get("url"),
            "b64_json": first.get("b64_json"),
            "revised_prompt": first.get("revised_prompt"),
            "created": result.get("created", int(time.time())),
            "size": size,
            "ratio": ratio,
            "raw": result,
        }

        # 保存到本地（如果是URL）
        if output["url"]:
            output["local_path"] = self._download_image(output["url"])

        return output

    def text_to_image(
        self,
        prompt: str,
        size: str = "2K",
        ratio: str = "16:9",
        return_base64: bool = False,
    ) -> Dict[str, Any]:
        """文生图"""
        return self.generate(prompt=prompt, size=size, ratio=ratio, return_base64=return_base64)

    def image_to_image(
        self,
        prompt: str,
        image_url: str,
        size: str = "2K",
        ratio: str = "16:9",
        return_base64: bool = False,
    ) -> Dict[str, Any]:
        """图生图"""
        return self.generate(
            prompt=prompt,
            size=size,
            ratio=ratio,
            images=[image_url],
            return_base64=return_base64,
        )

    def multi_image_composite(
        self,
        prompt: str,
        image_urls: List[str],
        size: str = "2K",
        ratio: str = "16:9",
        return_base64: bool = False,
    ) -> Dict[str, Any]:
        """多图合成"""
        return self.generate(
            prompt=prompt,
            size=size,
            ratio=ratio,
            images=image_urls,
            return_base64=return_base64,
        )

    def _download_image(self, url: str) -> Optional[str]:
        """下载图像到本地临时目录"""
        try:
            import os
            import tempfile
            req = Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urlopen(req, timeout=60) as resp:
                img_data = resp.read()
            tmp_dir = os.path.join(tempfile.gettempdir(), "agnes_images")
            os.makedirs(tmp_dir, exist_ok=True)
            filename = f"agnes_{int(time.time()*1000)}.png"
            filepath = os.path.join(tmp_dir, filename)
            with open(filepath, "wb") as f:
                f.write(img_data)
            return filepath
        except Exception as e:
            log.warning("[AgnesImageAdapter] 下载图像失败: %s", e)
            return None

    def get_pixel_size(self, size: str = "2K", ratio: str = "16:9") -> str:
        """获取实际像素尺寸"""
        return self.SIZE_MAP.get(ratio, {}).get(size, "未知")

    def get_capabilities(self) -> Dict[str, Any]:
        """获取模型能力声明"""
        return {
            "model_id": self.model_id,
            "model_name": self.model_name,
            "type": "cloud",
            "modes": ["text2img", "img2img", "multi_composite"],
            "sizes": self.SUPPORTED_SIZES,
            "ratios": self.SUPPORTED_RATIOS,
            "supports_base64": True,
            "supports_url": True,
            "max_reference_images": 10,
            "free": True,
        }


# 全局单例
_image_adapter: Optional[AgnesImageAdapter] = None


def get_agnes_image_adapter(api_key: str = "", base_url: str = "") -> AgnesImageAdapter:
    """获取Agnes图像适配器单例"""
    global _image_adapter
    if _image_adapter is None:
        _image_adapter = AgnesImageAdapter(
            api_key=api_key,
            base_url=base_url or "https://apihub.agnes-ai.com/v1",
        )
    return _image_adapter
