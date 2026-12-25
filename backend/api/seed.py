# -*- coding: utf-8 -*-
"""
柚绘 - 全局种子管理 API
"""
from fastapi import APIRouter
from pydantic import BaseModel
from typing import Optional

from utils.seed_manager import get_global_seed, set_global_seed, random_seed, resolve_seed

router = APIRouter(prefix="/seed", tags=["全局种子"])


class SeedSetRequest(BaseModel):
    seed: Optional[int] = None  # None 表示关闭统一种子


@router.get("")
async def get_seed():
    """获取当前全局种子状态"""
    s = get_global_seed()
    return {
        "success": True,
        "global_seed": s if s is not None else -1,
        "enabled": s is not None,
    }


@router.post("")
async def set_seed(req: SeedSetRequest):
    """设置全局种子。seed=None 或 -1 表示关闭统一模式（每次随机）"""
    seed = None if req.seed is None or req.seed < 0 else req.seed
    set_global_seed(seed)
    return {
        "success": True,
        "global_seed": seed if seed is not None else -1,
        "enabled": seed is not None,
    }


@router.post("/random")
async def new_random_seed():
    """生成一个随机种子并设为全局种子"""
    s = random_seed()
    set_global_seed(s)
    return {"success": True, "global_seed": s}


@router.post("/preview")
async def preview_seed(shot_index: int = 0, explicit_seed: Optional[int] = None):
    """预览某个镜头最终用哪个 seed（调试用）"""
    return {"success": True, "resolved_seed": resolve_seed(explicit_seed, shot_index)}
