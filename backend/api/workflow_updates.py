# -*- coding: utf-8 -*-
"""
柚绘 - 工作流仓库自动更新 API

只负责官方内置模板与官方收录的社区模板：
检查清单、校验下载、原子应用、回滚、开关偏好。
"""

from typing import Optional

from fastapi import APIRouter
from pydantic import BaseModel

from workflow_engine.updater import get_workflow_updater

router = APIRouter(prefix="/workflows/updates", tags=["工作流自动更新"])


class CheckRequest(BaseModel):
    trigger: str = "manual"
    apply: Optional[bool] = None
    force: bool = False


class RollbackRequest(BaseModel):
    template_id: Optional[str] = None


class PreferencesRequest(BaseModel):
    auto_check: Optional[bool] = None
    auto_apply: Optional[bool] = None


@router.get("/status")
def get_update_status():
    updater = get_workflow_updater()
    data = updater.status()
    return {"success": True, **data}


@router.post("/check")
def check_updates(req: CheckRequest):
    updater = get_workflow_updater()
    trigger = req.trigger if req.trigger in ("manual", "startup", "foreground", "retry") else "manual"
    result = updater.check(trigger=trigger, apply=req.apply, force=req.force)
    return {"success": bool(result.get("success", True)), **result}


@router.post("/rollback")
def rollback_updates(req: RollbackRequest):
    updater = get_workflow_updater()
    result = updater.rollback(template_id=req.template_id)
    return result if "success" in result else {"success": True, **result}


@router.put("/preferences")
def update_preferences(req: PreferencesRequest):
    updater = get_workflow_updater()
    status = updater.set_preferences(auto_check=req.auto_check, auto_apply=req.auto_apply)
    return {"success": True, **status}
