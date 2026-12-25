# -*- coding: utf-8 -*-
"""
柚绘 - ComfyUI 环境自检 API

注意：地址一律走配置/自动发现（utils.comfyui_check.comfyui_url）。
以前这里硬编码 127.0.0.1:8188，用户换了端口，前端就永远显示"连不上"。
"""
from fastapi import APIRouter
from utils.comfyui_check import check_comfyui_online, check_nodes, comfyui_url

router = APIRouter(prefix="/api/comfyui-check", tags=["comfyui-check"])


@router.get("/status")
def status():
    """检查 ComfyUI 是否在线"""
    return {"online": check_comfyui_online(), "url": comfyui_url()}


@router.get("/nodes")
def nodes():
    """检查节点是否齐全"""
    return check_nodes()
