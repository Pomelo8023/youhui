# -*- coding: utf-8 -*-
"""提示词模板读取/覆盖 API"""
from fastapi import APIRouter
from pydantic import BaseModel
from typing import Dict, Any

from modules.llm.prompt_templates import PromptTemplates

router = APIRouter(prefix="/prompt-templates", tags=["提示词模板"])


@router.get("")
async def list_templates():
    return {"success": True, "templates": PromptTemplates.SYSTEM_PROMPTS}


class OverrideRequest(BaseModel):
    name: str
    content: str


@router.post("/override")
async def override_template(req: OverrideRequest):
    if req.name not in PromptTemplates.SYSTEM_PROMPTS:
        return {"success": False, "error": f"未知模板: {req.name}"}
    PromptTemplates.SYSTEM_PROMPTS[req.name] = req.content
    return {"success": True}


@router.post("/reset")
async def reset_templates():
    # 简单做法：重启服务后恢复；这里只提示
    return {"success": True, "hint": "重启后端后恢复默认"}
