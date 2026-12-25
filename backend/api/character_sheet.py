# -*- coding: utf-8 -*-
"""角色五视图参考表 API"""
from fastapi import APIRouter
from pydantic import BaseModel, Field

from utils.character_sheet import generate_character_sheet

router = APIRouter(prefix="/character-sheet", tags=["角色五视图"])


class SheetRequest(BaseModel):
    description: str = Field(..., description="角色外貌描述")
    name: str = Field("", description="角色名，用于落盘文件名")
    style: str = Field("", description="画风，跟当前项目一致")
    size: str = Field("2K", description="尺寸档位 1K/2K/3K/4K")
    ratio: str = Field("21:9", description="五宫格建议 21:9")


@router.post("")
async def make_sheet(req: SheetRequest):
    return generate_character_sheet(
        req.description, name=req.name, style=req.style, size=req.size, ratio=req.ratio
    )
