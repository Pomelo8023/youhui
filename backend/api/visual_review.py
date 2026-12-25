# -*- coding: utf-8 -*-
"""
柚绘 - 视觉质检 API
"""
from fastapi import APIRouter
from pydantic import BaseModel, Field
from typing import Optional

from utils.visual_reviewer import review_image

router = APIRouter(prefix="/visual-review", tags=["视觉质检"])


class ReviewRequest(BaseModel):
    image_url: str = Field(..., description="待检查图片URL")
    prompt: str = Field("", description="生成时用的提示词")


@router.post("")
async def review(req: ReviewRequest):
    """对单张生成图做自动质检"""
    result = review_image(req.image_url, req.prompt)
    return result
