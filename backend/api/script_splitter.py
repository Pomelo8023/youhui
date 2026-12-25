# -*- coding: utf-8 -*-
"""从小说自动拆分镜 API"""
from fastapi import APIRouter
from pydantic import BaseModel, Field

from utils.script_splitter import split_script_to_shots

router = APIRouter(prefix="/script-splitter", tags=["剧本自动拆分镜"])


class SplitRequest(BaseModel):
    text: str = Field(..., description="小说/剧本文本")
    max_shots: int = Field(12, ge=1, le=50)


@router.post("")
async def split(req: SplitRequest):
    return split_script_to_shots(req.text, req.max_shots)
