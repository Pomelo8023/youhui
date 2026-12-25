# -*- coding: utf-8 -*-
"""
柚绘 - API密钥池配置API
前端设置页面直接调用，添加/删除/查看密钥，无需环境变量。
"""
import logging
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from typing import Optional

from utils.key_pool import get_key_pool

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/key-pool", tags=["密钥池"])


class AddKeyRequest(BaseModel):
    key: str = Field(..., description="API密钥", min_length=10)
    label: Optional[str] = Field("", description="密钥备注名称")


class RemoveKeyRequest(BaseModel):
    key: str = Field(..., description="要删除的密钥（或脱敏后的key）")


class ResetKeyRequest(BaseModel):
    key: str = Field(..., description="要重置的密钥（或label）")


@router.get("/status")
async def get_key_pool_status():
    """获取密钥池状态（所有密钥及可用性，脱敏显示）"""
    pool = get_key_pool()
    keys = pool.get_keys()
    return {
        "success": True,
        "data": {
            "total": pool.size,
            "available": sum(1 for k in keys if k["status"] == "active"),
            "keys": keys,
            "has_available": pool.has_available_key(),
        }
    }


@router.post("/add")
async def add_key(request: AddKeyRequest):
    """添加一个API密钥到密钥池"""
    pool = get_key_pool()
    key = request.key.strip()
    if not key.startswith("sk-"):
        raise HTTPException(status_code=400, detail="密钥格式不正确，应以 sk- 开头")
    ok = pool.add_key(key, request.label or "")
    if not ok:
        raise HTTPException(status_code=400, detail="该密钥已存在")
    return {"success": True, "message": "密钥添加成功", "data": pool.get_keys()}


@router.post("/remove")
async def remove_key(request: RemoveKeyRequest):
    """从密钥池删除一个密钥"""
    pool = get_key_pool()
    # 支持用完整key或脱敏key删除
    target = request.key
    all_keys = pool.get_keys()
    full_key = None
    for k in all_keys:
        if k["key"] == target or target in k["key"]:
            # 需要找到完整key来删除
            for real_k in pool._keys:
                if real_k.label == k["label"] or real_k.key[-4:] == target[-4:]:
                    full_key = real_k.key
                    break
    if full_key:
        pool.remove_key(full_key)
    else:
        pool.remove_key(target)
    return {"success": True, "message": "密钥已删除", "data": pool.get_keys()}


@router.post("/reset")
async def reset_key(request: ResetKeyRequest):
    """重置被禁用/限流的密钥状态"""
    pool = get_key_pool()
    ok = pool.reset_key(request.key)
    if not ok:
        raise HTTPException(status_code=404, detail="未找到该密钥")
    return {"success": True, "message": "密钥状态已重置", "data": pool.get_keys()}


@router.post("/test")
async def test_key_pool():
    """测试密钥池连通性（用当前可用密钥发一个简单请求）"""
    pool = get_key_pool()
    if not pool.has_available_key():
        raise HTTPException(status_code=400, detail="没有可用的密钥，请先添加")
    key = pool.get_current_key()
    try:
        from adapters.agnes_text_adapter import AgnesTextAdapter
        adapter = AgnesTextAdapter(api_key=key)
        result = adapter.simple_chat("回复OK", max_tokens=10)
        pool.report_result(key, success=True)
        return {"success": True, "message": "密钥池连通正常", "data": {"reply": result[:50]}}
    except Exception as e:
        error_type = "auth" if "401" in str(e) or "403" in str(e) else "unknown"
        pool.report_result(key, success=False, error_type=error_type)
        raise HTTPException(status_code=500, detail=f"测试失败: {str(e)}")
