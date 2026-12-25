# -*- coding: utf-8 -*-
"""
Agnes 3.0 Flash 文本模型适配器
OpenAI兼容Chat Completions API，支持工具调用、图像URL输入、Thinking模式。

API文档: https://wiki.agnes-ai.com/
- 端点: POST {base_url}/chat/completions
- 模型: agnes-3.0-flash
- 上下文: 512K, 最大输出: 65536 Token
"""
import json
import logging
from typing import Any, Dict, List, Optional
from urllib.request import Request, urlopen

log = logging.getLogger(__name__)


class AgnesTextAdapter:
    """Agnes 3.0 Flash 文本模型适配器"""

    model_id = "agnes-text-cloud"
    model_name = "Agnes 3.0 Flash"

    def __init__(self, api_key: str = "", base_url: str = "https://apihub.agnes-ai.com/v1"):
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.model = "agnes-3.0-flash"

    @property
    def is_available(self) -> bool:
        return bool(self.api_key)

    def _headers(self) -> Dict[str, str]:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

    def chat(
        self,
        messages: List[Dict[str, Any]],
        temperature: float = 0.7,
        max_tokens: int = 4096,
        stream: bool = False,
        tools: Optional[List[Dict]] = None,
        tool_choice: Optional[str] = None,
        enable_thinking: bool = False,
    ) -> Dict[str, Any]:
        """
        聊天补全

        Args:
            messages: 对话消息数组 [{role, content}]
            temperature: 温度
            max_tokens: 最大输出Token
            stream: 是否流式
            tools: 工具定义（函数调用）
            tool_choice: 工具选择策略
            enable_thinking: 是否启用Thinking模式

        Returns:
            {content, role, finish_reason, tool_calls, usage, ...}
        """
        if not self.is_available:
            raise RuntimeError("Agnes API Key未配置")

        body: Dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": stream,
        }

        if tools:
            body["tools"] = tools
        if tool_choice:
            body["tool_choice"] = tool_choice
        if enable_thinking:
            body["chat_template_kwargs"] = {"enable_thinking": True}

        url = f"{self.base_url}/chat/completions"
        data = json.dumps(body).encode("utf-8")
        req = Request(url, data=data, headers=self._headers(), method="POST")

        try:
            with urlopen(req, timeout=120) as resp:
                result = json.loads(resp.read().decode("utf-8"))
        except Exception as e:
            log.error("[AgnesTextAdapter] 聊天请求失败: %s", e)
            raise

        # 解析响应
        choices = result.get("choices", [])
        if not choices:
            raise RuntimeError(f"模型返回空响应: {result}")

        message = choices[0].get("message", {})
        usage = result.get("usage", {})

        return {
            "content": message.get("content", ""),
            "role": message.get("role", "assistant"),
            "finish_reason": choices[0].get("finish_reason", "stop"),
            "tool_calls": message.get("tool_calls"),
            "usage": usage,
            "model": result.get("model", self.model),
            "raw": result,
        }

    def simple_chat(
        self,
        prompt: str,
        system_prompt: str = "",
        temperature: float = 0.7,
        max_tokens: int = 4096,
    ) -> str:
        """
        简单单轮对话，返回文本内容

        Args:
            prompt: 用户输入
            system_prompt: 系统提示词
            temperature: 温度
            max_tokens: 最大Token

        Returns:
            模型回复文本
        """
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        result = self.chat(
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
        )
        return result["content"]

    def chat_with_image(
        self,
        prompt: str,
        image_url: str,
        system_prompt: str = "",
        temperature: float = 0.7,
        max_tokens: int = 4096,
    ) -> str:
        """
        带图像的对话（图像URL输入）

        Args:
            prompt: 文本提示
            image_url: 图像URL
            system_prompt: 系统提示
            temperature: 温度
            max_tokens: 最大Token

        Returns:
            模型回复文本
        """
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})

        messages.append({
            "role": "user",
            "content": [
                {"type": "text", "text": prompt},
                {"type": "image_url", "image_url": {"url": image_url}},
            ],
        })

        result = self.chat(
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
        )
        return result["content"]

    def optimize_prompt(
        self,
        prompt: str,
        style: str = "cinematic",
        language: str = "zh",
    ) -> str:
        """
        优化视频/图像生成提示词

        Args:
            prompt: 原始提示词
            style: 风格 cinematic/anime/realistic/commercial/documentary
            language: 输出语言 zh/en

        Returns:
            优化后的提示词
        """
        style_desc = {
            "cinematic": "电影感，专业运镜，景深，电影级调色",
            "anime": "动漫风格，赛璐璐上色，动态线条",
            "realistic": "超写实，照片级真实，自然光影",
            "commercial": "商业广告质感，高对比度，产品级布光",
            "documentary": "纪录片风格，真实自然，手持感",
        }.get(style, "电影感")

        system = (
            "你是专业的AI视频/图像提示词优化专家。"
            "将用户输入的简单描述扩展为详细、专业、高质量的生成提示词。"
            "包含：主体细节、场景环境、光照、构图、镜头运动、风格、画质要求。"
            f"输出语言：{'中文' if language == 'zh' else 'English'}。"
            "只输出优化后的提示词，不要解释。"
        )

        user = f"风格：{style_desc}\n\n原始描述：{prompt}\n\n请优化为专业生成提示词："

        return self.simple_chat(prompt=user, system_prompt=system, temperature=0.8, max_tokens=1024)

    def generate_script(
        self,
        topic: str,
        duration: int = 30,
        style: str = "短剧",
    ) -> str:
        """
        生成短剧/视频脚本

        Args:
            topic: 主题
            duration: 时长（秒）
            style: 风格

        Returns:
            分镜脚本
        """
        system = (
            "你是专业的短视频/短剧编剧。根据用户给出的主题，生成分镜脚本。"
            "每个镜头包含：镜头编号、时长、画面描述、运镜方式、台词/旁白。"
            "输出格式清晰，可直接用于视频生成。"
        )

        user = f"主题：{topic}\n总时长：约{duration}秒\n风格：{style}\n\n请生成完整分镜脚本："

        return self.simple_chat(prompt=user, system_prompt=system, temperature=0.9, max_tokens=4096)

    def get_capabilities(self) -> Dict[str, Any]:
        """获取模型能力声明"""
        return {
            "model_id": self.model_id,
            "model_name": self.model_name,
            "type": "cloud",
            "context_window": "512K",
            "max_output": 65536,
            "supports_tools": True,
            "supports_image_input": True,
            "supports_thinking": True,
            "endpoints": ["/chat/completions", "/responses", "/messages"],
            "free": True,
        }


# 全局单例
_text_adapter: Optional[AgnesTextAdapter] = None


def get_agnes_text_adapter(api_key: str = "", base_url: str = "") -> AgnesTextAdapter:
    """获取Agnes文本适配器单例"""
    global _text_adapter
    if _text_adapter is None:
        _text_adapter = AgnesTextAdapter(
            api_key=api_key,
            base_url=base_url or "https://apihub.agnes-ai.com/v1",
        )
    return _text_adapter
