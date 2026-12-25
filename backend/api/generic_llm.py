# -*- coding: utf-8 -*-
"""
柚绘 - 通用 OpenAI 兼容 API 配置
"""
from fastapi import APIRouter
from pydantic import BaseModel
from adapters.generic_openai_adapter import get_generic_adapter, configure_generic

router = APIRouter(prefix="/api/generic-llm", tags=["generic-llm"])


class ConfigureReq(BaseModel):
    api_key: str
    base_url: str = "https://api.openai.com/v1"
    model: str = "gpt-4o"


class ChatReq(BaseModel):
    message: str
    system: str = "你是一个有用的助手。"


@router.get("/config")
def get_config():
    """获取当前配置（不返回完整 key）"""
    adapter = get_generic_adapter()
    return {
        "base_url": adapter.base_url,
        "model": adapter.model,
        "configured": adapter.is_configured,
        "has_key": bool(adapter.api_key),
    }


@router.post("/config")
def set_config(req: ConfigureReq):
    """设置通用 API 配置"""
    result = configure_generic(req.api_key, req.base_url, req.model)
    return result


@router.post("/chat")
def chat(req: ChatReq):
    """测试聊天"""
    adapter = get_generic_adapter()
    if not adapter.is_configured:
        return {"error": "未配置 API Key"}
    messages = [
        {"role": "system", "content": req.system},
        {"role": "user", "content": req.message},
    ]
    content = adapter.chat(messages)
    return {"response": content}
