# -*- coding: utf-8 -*-
"""
柚绘 - 剧本分析的统一 LLM 客户端

只有一个协议：OpenAI 兼容的 /chat/completions。
- 云端：Agnes / DeepSeek / 通义 / 任意中转，填 base_url + api_key + model
- 本地：Ollama（http://127.0.0.1:11434/v1）、LM Studio（http://127.0.0.1:1234/v1）

业务层（角色/场景/道具抽取）只认 `.chat(messages)`，换模型不改业务代码。
"""
import json
import logging
from typing import List, Dict, Optional

import httpx

logger = logging.getLogger(__name__)

DEFAULT_LOCAL_BASE_URL = "http://127.0.0.1:11434/v1"
DEFAULT_LOCAL_MODEL = "qwen2.5:7b"


class LLMError(RuntimeError):
    """LLM 调用失败，带上可读原因，方便前端直接提示"""


class OpenAICompatClient:
    """最小实现的 OpenAI 兼容客户端，够用就好，不引第三方 SDK。"""

    def __init__(
        self,
        base_url: str,
        model: str,
        api_key: str = "",
        timeout: float = 120.0,
    ):
        if not base_url:
            raise LLMError("缺少 base_url")
        if not model:
            raise LLMError("缺少 model 名称")
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.api_key = api_key or ""
        self.timeout = timeout

    def chat(self, messages: List[Dict[str, str]], max_tokens: int = 4000) -> str:
        url = f"{self.base_url}/chat/completions"
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": 0.2,
            "max_tokens": max_tokens,
            "stream": False,
        }
        try:
            # 连接阶段单独设短超时：域名被墙/DNS 污染时 Windows 默认要等 40 多秒才报错，
            # 期间前端一直转圈；读取阶段仍保留完整的 120s 给长文本生成
            client_timeout = httpx.Timeout(self.timeout, connect=min(5.0, float(self.timeout)))
            with httpx.Client(timeout=client_timeout) as client:
                resp = client.post(url, headers=headers, json=payload)
        except httpx.RequestError as e:
            raise LLMError(f"连不上模型服务 {self.base_url}：{e}") from e

        if resp.status_code >= 400:
            body = resp.text[:300]
            raise LLMError(f"模型返回 {resp.status_code}：{body}")

        try:
            data = resp.json()
        except json.JSONDecodeError as e:
            raise LLMError(f"模型返回的不是 JSON：{resp.text[:200]}") from e

        choices = data.get("choices") or []
        if not choices:
            raise LLMError(f"模型没有返回内容：{str(data)[:200]}")
        message = choices[0].get("message") or {}
        content = message.get("content")
        if isinstance(content, list):  # 少数实现返回分段
            content = "".join(seg.get("text", "") for seg in content if isinstance(seg, dict))
        if not content:
            raise LLMError("模型返回了空内容")
        return content


class AgnesLLMClient:
    """把现有的 Agnes 适配器包成 .chat() 接口，保持和本地/云端同一条路径。"""

    def __init__(self, api_key: Optional[str] = None):
        from adapters.agnes_text_adapter import AgnesTextAdapter
        from utils.key_pool import get_key_pool

        key = api_key or get_key_pool().get_current_key()
        if not key:
            raise LLMError("没有可用的云端密钥，请在设置里填写，或改用本地模型")
        self.adapter = AgnesTextAdapter(api_key=key)

    def chat(self, messages: List[Dict[str, str]], max_tokens: int = 4000) -> str:
        system = next((m["content"] for m in messages if m.get("role") == "system"), "")
        user = "\n".join(m["content"] for m in messages if m.get("role") == "user")
        return self.adapter.simple_chat(user, system_prompt=system, max_tokens=max_tokens)


def resolve_local_defaults(base_url: str = "", model: str = "") -> tuple:
    return (base_url or DEFAULT_LOCAL_BASE_URL, model or DEFAULT_LOCAL_MODEL)


def build_client(provider: str, base_url: str = "", api_key: str = "", model: str = ""):
    """
    按 provider 造客户端。

    provider:
      - cloud：有 base_url/model 就直连 OpenAI 兼容，否则走 Agnes
      - local：本地 OpenAI 兼容（Ollama / LM Studio）
    返回 (client, 实际使用的 provider 名)
    """
    if provider == "local":
        url, m = resolve_local_defaults(base_url, model)
        return OpenAICompatClient(url, m, api_key=""), "local"

    if base_url and model:
        # 旧默认国际站域名在国内解析被污染/超时，官方国内节点为 apihub.agnes-ai.cn，原 key 通用；
        # 这里把历史保存的 .com 自动切到 .cn，避免旧配置一直连不上
        if "apihub.agnes-ai.com" in base_url:
            base_url = base_url.replace("apihub.agnes-ai.com", "apihub.agnes-ai.cn")
        # 前端默认带着 Agnes 的 base_url/model、但把 api_key 留空，靠后端密钥池兜底；
        # 这里不补 key 就会裸发请求（401）并悄悄降级成正则提取
        key = api_key
        if not key and "apihub.agnes-ai.cn" in base_url:
            try:
                from utils.key_pool import get_key_pool
                key = get_key_pool().get_current_key() or ""
            except Exception:  # noqa: BLE001
                key = ""
        return OpenAICompatClient(base_url, model, api_key=key), "cloud"

    return AgnesLLMClient(api_key=api_key or None), "cloud"
