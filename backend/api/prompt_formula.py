# -*- coding: utf-8 -*-
"""
柚绘 - Prompt 公式引导器 API
"""
from fastapi import APIRouter
from pydantic import BaseModel
from typing import Optional
from utils.prompt_formula import build_prompt, get_options, get_presets

router = APIRouter(prefix="/api/prompt-formula", tags=["prompt-formula"])


class BuildReq(BaseModel):
    identity: str
    action: str
    setting: Optional[str] = ""
    camera: Optional[str] = ""
    lighting: Optional[str] = ""
    mood: Optional[str] = ""
    extra: Optional[str] = ""


@router.get("/options")
def options():
    """返回所有可选项"""
    return {"data": get_options()}


@router.get("/presets")
def presets():
    """返回预设模板"""
    return {"data": get_presets()}


@router.post("/build")
def build(req: BuildReq):
    """组装 prompt"""
    prompt = build_prompt(
        identity=req.identity,
        action=req.action,
        setting=req.setting,
        camera=req.camera,
        lighting=req.lighting,
        mood=req.mood,
        extra=req.extra,
    )
    return {"prompt": prompt}
