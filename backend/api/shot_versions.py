# -*- coding: utf-8 -*-
"""
柚绘 - 镜头多版本管理 API
"""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from typing import Optional

from utils.shot_version_store import list_versions, add_version, adopt_version, delete_version

router = APIRouter(prefix="/shot-versions", tags=["镜头多版本"])


class AddVersionRequest(BaseModel):
    shot_key: str = Field(..., description="镜头唯一标识，如 project1_shot_003")
    url: str
    prompt: str = ""
    seed: Optional[int] = None
    note: str = ""


@router.get("/{shot_key}")
async def get_versions(shot_key: str):
    return {"success": True, "shot_key": shot_key, "versions": list_versions(shot_key)}


@router.post("")
async def create_version(req: AddVersionRequest):
    entry = add_version(req.shot_key, req.url, req.prompt, req.seed, req.note)
    return {"success": True, "version": entry}


@router.post("/{shot_key}/adopt/{version}")
async def adopt(shot_key: str, version: int):
    ok = adopt_version(shot_key, version)
    if not ok:
        raise HTTPException(404, "版本不存在")
    return {"success": True}


@router.delete("/{shot_key}/{version}")
async def remove(shot_key: str, version: int):
    ok = delete_version(shot_key, version)
    if not ok:
        raise HTTPException(404, "版本不存在")
    return {"success": True}
