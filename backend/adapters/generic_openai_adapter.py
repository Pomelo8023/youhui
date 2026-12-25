# -*- coding: utf-8 -*-
"""
柚绘 - 通用 OpenAI 兼容 API 适配器
任何 OpenAI 兼容的后端都能用：OpenAI、DeepSeek、智谱、硅基流动、阿里云百炼等
"""
import os
import json
import logging
import requests
from typing import Optional, List, Dict, Any

logger = logging.getLogger(__name__)


class GenericOpenAIAdapter:
    """通用 OpenAI 兼容文本生成适配器"""

    def __init__(self, api_key: str = "", base_url: str = "https://api.openai.com/v1", model: str = "gpt-4o"):
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.model = model

    @property
    def is_configured(self) -> bool:
        return bool(self.api_key)

    def _headers(self) -> Dict[str, str]:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

    def chat(self, messages: List[Dict[str, str]], temperature: float = 0.7, max_tokens: int = 4000) -> str:
        """调用 chat/completions"""
        url = f"{self.base_url}/chat/completions"
        body = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        try:
            r = requests.post(url, headers=self._headers(), json=body, timeout=120)
            r.raise_for_status()
            data = r.json()
            return data["choices"][0]["message"]["content"]
        except Exception as e:
            logger.error(f"通用 OpenAI 调用失败: {e}")
            return ""

    def chat_json(self, messages: List[Dict[str, str]], temperature: float = 0.7, max_tokens: int = 4000) -> Any:
        """调用 chat/completions 并解析 JSON"""
        content = self.chat(messages, temperature, max_tokens)
        if not content:
            return None
        clean = content.strip()
        if clean.startswith("```"):
            clean = clean.split("\n", 1)[1] if "\n" in clean else clean.strip("`")
            if clean.endswith("```"):
                clean = clean.rsplit("```", 1)[0]
        try:
            return json.loads(clean.strip())
        except Exception as e:
            logger.error(f"JSON 解析失败: {e}")
            return None


# 全局单例
_adapter: Optional[GenericOpenAIAdapter] = None


def get_generic_adapter() -> GenericOpenAIAdapter:
    global _adapter
    if _adapter is None:
        # 从环境变量或配置文件读
        api_key = os.environ.get("GENERIC_API_KEY", "")
        base_url = os.environ.get("GENERIC_BASE_URL", "https://api.openai.com/v1")
        model = os.environ.get("GENERIC_MODEL", "gpt-4o")
        _adapter = GenericOpenAIAdapter(api_key, base_url, model)
    return _adapter


def configure_generic(api_key: str, base_url: str, model: str):
    """配置通用 API"""
    global _adapter
    _adapter = GenericOpenAIAdapter(api_key, base_url, model)
    return {"success": True, "base_url": base_url, "model": model}
