# -*- coding: utf-8 -*-
"""角色长期记忆 API"""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from typing import Optional, List

from utils.character_memory import (
    list_characters, get_character, upsert_character,
    delete_character, build_memory_prompt
)

router = APIRouter(prefix="/character-memory", tags=["角色长期记忆"])


class UpsertRequest(BaseModel):
    name: str
    appearance: str = ""
    clothing: str = ""
    voice: str = ""
    ref_images: Optional[List[str]] = None
    project: str = ""


class PromptRequest(BaseModel):
    names: List[str] = Field(default_factory=list)


@router.get("")
async def list_all():
    return {"success": True, "characters": list_characters()}


@router.get("/{name}")
async def get_one(name: str):
    c = get_character(name)
    if not c:
        raise HTTPException(404, "角色不在记忆库")
    return {"success": True, "character": {"name": name, **c}}


@router.post("")
async def upsert(req: UpsertRequest):
    return {"success": True, "character": upsert_character(
        req.name, req.appearance, req.clothing, req.voice, req.ref_images, req.project
    )}


@router.delete("/{name}")
async def delete(name: str):
    if not delete_character(name):
        raise HTTPException(404, "角色不在记忆库")
    return {"success": True}


@router.post("/build-prompt")
async def build_prompt(req: PromptRequest):
    return {"success": True, "memory_prompt": build_memory_prompt(req.names)}
