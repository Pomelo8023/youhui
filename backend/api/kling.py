# -*- coding: utf-8 -*-
"""
可灵 Kling API
前端填 key 直接调，不需要环境变量
"""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import Optional
from adapters.kling_adapter import KlingVideoAdapter

router = APIRouter(prefix="/kling", tags=["kling"])


class KlingGenerateReq(BaseModel):
    api_key: str
    base_url: str = ""
    prompt: str
    duration: int = 5
    aspect_ratio: str = "16:9"
    image_url: str = ""
    mode: str = "std"


class KlingStatusReq(BaseModel):
    api_key: str
    base_url: str = ""
    task_id: str


@router.post("/generate")
def generate(req: KlingGenerateReq):
    """创建可灵生成任务"""
    adapter = KlingVideoAdapter(api_key=req.api_key, base_url=req.base_url)
    r = adapter.generate(
        prompt=req.prompt,
        duration=req.duration,
        aspect_ratio=req.aspect_ratio,
        image_url=req.image_url,
        mode=req.mode,
    )
    if not r.get("success"):
        raise HTTPException(status_code=500, detail=r.get("error", "生成失败"))
    return r


@router.get("/status/{task_id}")
def status(task_id: str, api_key: str = "", base_url: str = ""):
    """查询任务状态（前端轮询用）"""
    adapter = KlingVideoAdapter(api_key=api_key, base_url=base_url)
    return adapter.get_status(task_id)
