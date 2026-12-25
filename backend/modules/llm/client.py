# -*- coding: utf-8 -*-
"""
柚绘 - LLM客户端
融合Pomelo-H3-Pro的llm_client.py核心逻辑
"""

import json
import time
import logging
import urllib.request
import urllib.error
from dataclasses import dataclass, field
from typing import Optional, Dict, Any, List, Callable
from enum import Enum

logger = logging.getLogger(__name__)

MASKED_KEY = "__MASKED__"


class LLMModel(str, Enum):
    """LLM模型"""
    AGNES_25_FLASH = "agnes-2.5-flash"
    GPT4O = "gpt-4o"
    CLAUDE35 = "claude-3-5-sonnet"
    DEEPSEEK = "deepseek-chat"
    CUSTOM = "custom"


@dataclass
class LLMConfig:
    """LLM配置"""
    base_url: str = ""
    api_key: str = ""
    model: str = ""
    timeout: int = 60
    max_retries: int = 2
    temperature: float = 0.7
    max_tokens: int = 4000
    system_prompt: str = "你是一个专业的AI视频创作助手，擅长生成高质量的视频提示词、剧本拆解和运镜建议。"

    def is_configured(self) -> bool:
        """检查是否已配置"""
        return bool(
            self.base_url
            and self.api_key
            and self.api_key != MASKED_KEY
            and self.model
        )

    def mask_api_key(self) -> str:
        """脱敏API Key"""
        if not self.api_key or self.api_key == MASKED_KEY:
            return MASKED_KEY
        if len(self.api_key) <= 8:
            return "****"
        return f"{self.api_key[:4]}****{self.api_key[-4:]}"

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典（脱敏）"""
        return {
            "base_url": self.base_url,
            "api_key": self.mask_api_key(),
            "model": self.model,
            "timeout": self.timeout,
            "max_retries": self.max_retries,
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
            "system_prompt": self.system_prompt,
            "is_configured": self.is_configured(),
        }


class LLMClient:
    """LLM客户端（OpenAI兼容接口）"""

    def __init__(self, config: LLMConfig):
        self.config = config
        self.base_url = config.base_url.rstrip("/")
        self.api_key = config.api_key
        self.model = config.model
        self.timeout = config.timeout
        self.max_retries = config.max_retries
        self.temperature = config.temperature
        self.max_tokens = config.max_tokens
        self.system_prompt = config.system_prompt

    def is_configured(self) -> bool:
        """检查是否已配置"""
        return self.config.is_configured()

    def chat(
        self,
        messages: List[Dict[str, str]],
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        stream: bool = False,
        stream_callback: Optional[Callable[[str], None]] = None,
    ) -> str:
        """
        发送LLM请求（带重试和超时）

        参数:
            messages: 消息列表 [{"role": "user"/"system"/"assistant", "content": "..."}]
            temperature: 温度
            max_tokens: 最大token数
            stream: 是否流式输出
            stream_callback: 流式回调函数

        返回:
            生成的文本
        """
        if not self.is_configured():
            raise RuntimeError("LLM未配置，请在设置中填写接口地址、API Key和模型名")

        url = f"{self.base_url}/chat/completions"
        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature if temperature is not None else self.temperature,
            "max_tokens": max_tokens if max_tokens is not None else self.max_tokens,
            "stream": stream,
        }

        data = json.dumps(payload).encode("utf-8")
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.api_key}",
        }

        last_error = None
        for attempt in range(self.max_retries + 1):
            try:
                req = urllib.request.Request(url, data=data, headers=headers, method="POST")
                with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                    result = json.loads(resp.read().decode("utf-8"))
                    return result["choices"][0]["message"]["content"]
            except urllib.error.HTTPError as e:
                last_error = e
                if e.code == 429:  # 限流
                    time.sleep(2 ** attempt)
                    continue
                if e.code >= 500:
                    time.sleep(1 ** attempt)
                    continue
                raise RuntimeError(f"LLM请求失败 (HTTP {e.code}): {e.read().decode('utf-8', errors='ignore')[:500]}")
            except Exception as e:
                last_error = e
                if attempt < self.max_retries:
                    time.sleep(1 ** attempt)
                    continue
                raise RuntimeError(f"LLM请求失败: {str(e)[:500]}")

        raise RuntimeError(f"LLM请求重试耗尽: {str(last_error)[:500]}")

    def chat_with_system(
        self,
        user_message: str,
        system_prompt: Optional[str] = None,
        **kwargs,
    ) -> str:
        """
        带系统提示词的聊天

        参数:
            user_message: 用户消息
            system_prompt: 系统提示词（可选，默认使用配置中的）

        返回:
            生成的文本
        """
        messages = [
            {"role": "system", "content": system_prompt or self.system_prompt},
            {"role": "user", "content": user_message},
        ]
        return self.chat(messages, **kwargs)

    def expand_prompt(self, prompt: str, style: str = "cinematic") -> str:
        """
        提示词扩写

        参数:
            prompt: 原始提示词
            style: 风格（cinematic电影感/anime动漫/realistic写实）

        返回:
            扩写后的提示词
        """
        system_prompt = f"""你是一个专业的视频提示词专家。请将用户提供的简单描述扩写为专业的视频生成提示词。

要求：
1. 包含主体描述、场景环境、光影效果、镜头运动、画面质感
2. 风格：{style}
3. 语言：中文
4. 长度：200-500字
5. 不要添加任何额外解释，直接输出提示词"""

        return self.chat_with_system(prompt, system_prompt)

    def breakdown_script(self, script: str) -> str:
        """
        剧本拆解

        参数:
            script: 剧本文本

        返回:
            拆解后的分镜提示词
        """
        system_prompt = """你是一个专业的短剧导演。请将用户提供的剧本拆解为详细的分镜提示词。

要求：
1. 按镜头编号，每个镜头包含：画面描述、运镜、景别、台词、时长
2. 格式：镜头1、镜头2、镜头3...
3. 语言：中文
4. 每个镜头50-100字
5. 不要添加任何额外解释，直接输出分镜"""

        return self.chat_with_system(script, system_prompt)

    def recommend_camera(self, scene_description: str) -> str:
        """
        运镜推荐

        参数:
            scene_description: 场景描述

        返回:
            运镜建议
        """
        system_prompt = """你是一个专业的摄影指导。请根据用户提供的场景描述，推荐最合适的运镜方式。

要求：
1. 推荐1-3种运镜方式
2. 每种运镜包含：运镜名称、适用场景、效果说明
3. 语言：中文
4. 不要添加任何额外解释，直接输出推荐"""

        return self.chat_with_system(scene_description, system_prompt)

    def generate_character_three_view(self, character_description: str) -> str:
        """
        生成角色三视图描述

        参数:
            character_description: 角色描述

        返回:
            三视图描述（正面/侧面/背面）
        """
        system_prompt = """你是一个专业的角色设计师。请根据用户提供的角色描述，生成详细的三视图描述。

要求：
1. 包含：正面视图、侧面视图、背面视图
2. 每个视图包含：外貌特征、服装、配饰、姿势
3. 语言：中文
4. 保持角色一致性
5. 不要添加任何额外解释，直接输出三视图描述"""

        return self.chat_with_system(character_description, system_prompt)

    def test_connection(self) -> Dict[str, Any]:
        """
        测试连接

        返回:
            测试结果
        """
        try:
            result = self.chat_with_system("你好，请回复'连接成功'")
            return {
                "success": True,
                "message": "连接成功",
                "response": result,
            }
        except Exception as e:
            return {
                "success": False,
                "message": f"连接失败: {str(e)[:200]}",
                "error": str(e),
            }
