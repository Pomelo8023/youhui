# -*- coding: utf-8 -*-
"""
柚绘 - AI助手API
支持聊天、生成提示词、生成反向提示词
多平台LLM支持、限流、并发控制、自动重试
"""

from utils.logger import get_logger
from utils.key_pool import get_key_pool
logger = get_logger("api.ai_assistant")


import os
import time
import json
import asyncio
from typing import Optional, List, Dict, Any
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

router = APIRouter(prefix="/ai-assistant", tags=["AI助手"])

# 配置（默认使用Agnes 3.0 Flash）
LLM_CONFIG = {
    "provider": os.getenv("LLM_PROVIDER", "agnes"),
    "base_url": os.getenv("LLM_BASE_URL", "https://apihub.agnes-ai.com/v1"),
    "api_key": os.getenv("LLM_API_KEY", ""),
    "model": os.getenv("LLM_MODEL", "agnes-3.0-flash"),
    "max_concurrency": int(os.getenv("LLM_MAX_CONCURRENCY", "10")),
    "timeout_ms": int(os.getenv("LLM_TIMEOUT_MS", "120000")),
}

# 并发控制
if not LLM_CONFIG["api_key"]:
    logger.warning(
        "LLM_API_KEY 环境变量未设置，AI助手功能将不可用。"
        "请设置环境变量 LLM_API_KEY 后重启服务。"
    )

_semaphore = asyncio.Semaphore(LLM_CONFIG["max_concurrency"])
_active_requests = 0
_retry_delays = [1000, 3000, 8000, 15000]


class ChatMessage(BaseModel):
    role: str = Field(..., description="角色：user/assistant/system")
    content: str = Field(..., description="消息内容")


class ChatRequest(BaseModel):
    messages: List[ChatMessage] = Field(..., description="消息列表")
    temperature: float = Field(0.7, description="温度", ge=0, le=2)
    max_tokens: Optional[int] = Field(None, description="最大token数")
    stream: bool = Field(False, description="是否流式输出")


class GeneratePromptRequest(BaseModel):
    description: str = Field(..., description="用户描述")
    language: str = Field("english", description="提示词语言：english/chinese")


class GenerateScriptRequest(BaseModel):
    theme: str = Field(..., description="剧本主题")
    genre: str = Field("剧情", description="类型：剧情/喜剧/悬疑/科幻...")
    episode_count: int = Field(1, description="集数", ge=1, le=20)
    duration_per_episode: int = Field(60, description="每集时长（秒）", ge=5, le=300)


async def _call_llm(messages: List[Dict], temperature: float = 0.7, max_tokens: int = None, retry_index: int = 0) -> str:
    """调用LLM API（带限流、并发控制、自动重试）

    注意：429 重试必须在信号量外面做。Semaphore 不可重入，旧实现在持锁时递归调用，
    并发请求同时 429 会互相等锁，直接死锁；而且退避 sleep 也一直占着并发额度。
    """
    global _active_requests

    base_url = LLM_CONFIG["base_url"].rstrip("/")
    endpoint = f"{base_url}/chat/completions"

    body = {
        "model": LLM_CONFIG["model"],
        "messages": messages,
        "temperature": temperature,
    }
    if max_tokens:
        body["max_tokens"] = max_tokens

    headers = {}
    # 从密钥池获取当前可用密钥（自动轮询+熔断切换）
    _pool = get_key_pool()
    _current_key = _pool.get_current_key() or LLM_CONFIG["api_key"]
    if _current_key:
        headers["Authorization"] = f"Bearer {_current_key}"
        headers["Content-Type"] = "application/json"

    attempt = retry_index
    while True:
        import httpx

        async with _semaphore:
            _active_requests += 1
            try:
                async with httpx.AsyncClient(timeout=LLM_CONFIG["timeout_ms"] / 1000) as client:
                    response = await client.post(endpoint, json=body, headers=headers)
            finally:
                _active_requests -= 1

        if response.status_code == 429 and attempt < len(_retry_delays):
            await asyncio.sleep(_retry_delays[attempt] / 1000)
            attempt += 1
            continue

        if response.status_code != 200:
            raise HTTPException(status_code=response.status_code, detail=f"LLM API错误: {response.text}")

        data = response.json()
        return (data.get("choices") or [{}])[0].get("message", {}).get("content", "") or ""


@router.post("/chat")
async def chat(request: ChatRequest):
    """
    AI助手聊天
    支持多轮对话、自定义温度
    """
    try:
        messages = [{"role": m.role, "content": m.content} for m in request.messages]
        result = await _call_llm(messages, request.temperature, request.max_tokens)
        
        return {
            "success": True,
            "message": "聊天成功",
            "data": {
                "role": "assistant",
                "content": result,
                "timestamp": time.time()
            }
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"聊天失败: {e}")


@router.post("/generate-prompt")
async def generate_prompt(request: GeneratePromptRequest):
    """
    生成高质量提示词
    根据用户描述生成SD/视频生成提示词
    """
    try:
        language_instruction = "英文" if request.language == "english" else "中文"
        messages = [
            {"role": "system", "content": f"你是专业的AI视频/图片生成提示词专家。根据用户描述生成高质量{language_instruction}提示词，只输出提示词文本，逗号分隔，不要解释。"},
            {"role": "user", "content": request.description}
        ]
        
        result = await _call_llm(messages, temperature=0.5)
        
        return {
            "success": True,
            "message": "提示词生成成功",
            "data": {
                "prompt": result.strip(),
                "original_description": request.description
            }
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"生成提示词失败: {e}")


@router.post("/generate-negative-prompt")
async def generate_negative_prompt():
    """
    生成通用反向提示词
    排除低质量、畸形、水印、模糊等
    """
    try:
        messages = [
            {"role": "system", "content": "输出通用AI视频/图片生成反向提示词（英文），排除低质量、畸形、水印、模糊、变形、多余肢体。只输出文本，逗号分隔。"},
            {"role": "user", "content": "通用反向提示词"}
        ]
        
        result = await _call_llm(messages, temperature=0.3)
        
        return {
            "success": True,
            "message": "反向提示词生成成功",
            "data": {
                "negative_prompt": result.strip()
            }
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"生成反向提示词失败: {e}")


@router.post("/generate-script")
async def generate_script(request: GenerateScriptRequest):
    """
    生成剧本/分镜
    根据主题、类型、集数、时长自动生成完整剧本
    """
    try:
        messages = [
            {"role": "system", "content": """你是专业的短视频编剧。根据用户要求生成完整剧本，格式如下：
第X集：[集标题]
镜头1：[景别] [画面描述] | 台词：[角色]：[台词内容] | 时长：X秒
镜头2：...

要求：
1. 每个镜头包含景别（特写/近景/中景/全景/远景）
2. 画面描述要具体，适合AI视频生成
3. 台词要自然，符合人物性格
4. 总时长符合要求
5. 只输出剧本内容，不要解释"""},
            {"role": "user", "content": f"主题：{request.theme}\n类型：{request.genre}\n集数：{request.episode_count}\n每集时长：{request.duration_per_episode}秒"}
        ]
        
        result = await _call_llm(messages, temperature=0.8, max_tokens=4000)
        
        return {
            "success": True,
            "message": "剧本生成成功",
            "data": {
                "script": result,
                "theme": request.theme,
                "genre": request.genre,
                "episode_count": request.episode_count,
                "duration_per_episode": request.duration_per_episode
            }
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"生成剧本失败: {e}")


@router.get("/config")
async def get_config():
    """获取AI助手配置（不返回api_key）"""
    return {
        "success": True,
        "data": {
            "provider": LLM_CONFIG["provider"],
            "base_url": LLM_CONFIG["base_url"],
            "model": LLM_CONFIG["model"],
            "max_concurrency": LLM_CONFIG["max_concurrency"],
            "has_api_key": bool(LLM_CONFIG["api_key"]),
            "active_requests": _active_requests
        }
    }


@router.post("/config")
async def update_config(config: dict):
    """更新AI助手配置"""
    global LLM_CONFIG, _semaphore
    try:
        if "provider" in config:
            LLM_CONFIG["provider"] = config["provider"]
        if "base_url" in config:
            LLM_CONFIG["base_url"] = config["base_url"]
        if "api_key" in config:
            LLM_CONFIG["api_key"] = config["api_key"]
        if "model" in config:
            LLM_CONFIG["model"] = config["model"]
        if "max_concurrency" in config:
            LLM_CONFIG["max_concurrency"] = int(config["max_concurrency"])
        return {
            "success": True,
            "message": "配置更新成功"
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"配置更新失败: {e}")
