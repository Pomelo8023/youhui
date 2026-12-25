# -*- coding: utf-8 -*-
"""
柚绘 - 模板依赖检查 API
"""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import Optional, Dict, List
import os
import json
import logging

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/template-check", tags=["模板依赖检查"])


class CheckRequest(BaseModel):
    model: str
    mode: str
    tier: str


@router.post("/check")
async def check_template(req: CheckRequest):
    """
    检查一个模板能不能跑
    返回：缺什么模型、缺什么节点
    """
    from workflow_engine.model_tier_manager import ModelTierManager
    from utils.template_dependency_check import check_template_dependencies

    mgr = ModelTierManager()
    tpl_path = mgr.get_template_path(req.model, req.mode, req.tier)

    if not tpl_path:
        raise HTTPException(404, f"找不到 {req.model}/{req.mode}/{req.tier} 的工作流")

    with open(tpl_path, encoding='utf-8') as f:
        tpl_data = json.load(f)

    result = check_template_dependencies(tpl_data)
    result["template_path"] = tpl_path
    return result


@router.get("/models")
async def list_models():
    """
    列出所有有三档的模型
    """
    from workflow_engine.model_tier_manager import ModelTierManager
    mgr = ModelTierManager()
    return mgr.list_models()


@router.get("/comfyui-path")
async def get_comfyui_path():
    """
    获取 ComfyUI 路径
    """
    from utils.template_dependency_check import COMFYUI_ROOT
    return {"comfyui_root": COMFYUI_ROOT}


class ComfyUIPathRequest(BaseModel):
    path: str


@router.post("/comfyui-path")
async def set_comfyui_path(req: ComfyUIPathRequest):
    """
    设置 ComfyUI 路径
    """
    # 保存到配置文件
    config_file = os.path.join(os.path.dirname(__file__), "..", "comfyui_config.json")
    with open(config_file, 'w', encoding='utf-8') as f:
        json.dump({"comfyui_root": req.path}, f, ensure_ascii=False, indent=2)

    # 更新模块变量
    import utils.template_dependency_check as mod
    mod.COMFYUI_ROOT = req.path

    return {"status": "ok", "comfyui_root": req.path}
