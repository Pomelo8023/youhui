# -*- coding: utf-8 -*-
"""
柚绘 - 项目流水线 API
导入剧本 → 自动拆角色+分镜 → 逐镜生视频 → 首尾帧接力 → TTS → 合成成片
"""
import time
import logging
from typing import Optional, List
from fastapi import APIRouter, HTTPException, BackgroundTasks
from pydantic import BaseModel

from models.project import (
    Project, ProjectShot, ProjectCharacter,
    create_project, get_project, list_projects, save_project, delete_project,
)

router = APIRouter(prefix="/projects", tags=["projects"])
logger = logging.getLogger(__name__)


# ============================================================
# 请求模型
# ============================================================

class CreateProjectReq(BaseModel):
    name: str
    script: str = ""
    model_id: str = "minimax-h3"


class SplitReq(BaseModel):
    max_shots: int = 12


class UpdateProjectReq(BaseModel):
    name: Optional[str] = None
    script: Optional[str] = None
    model_id: Optional[str] = None


class ShotUpdate(BaseModel):
    index: int
    title: Optional[str] = None
    prompt: Optional[str] = None
    dialogue: Optional[str] = None
    characters: Optional[List[str]] = None
    duration: Optional[int] = None
    first_frame: Optional[str] = None
    still_url: Optional[str] = None
    still_confirmed: Optional[bool] = None


class UpdateShotsReq(BaseModel):
    shots: List[ShotUpdate]


class RunProjectReq(BaseModel):
    from_index: int = 0
    to_index: int = -1  # -1 = 到最后


# ============================================================
# 项目 CRUD
# ============================================================

@router.post("")
def api_create_project(req: CreateProjectReq):
    p = create_project(name=req.name, script=req.script, model_id=req.model_id)
    return {"success": True, "project": p.to_dict()}


@router.get("")
def api_list_projects():
    # 只列短剧项目；创作页项目同库不同 kind，不能混进短剧列表
    return {"success": True, "projects": list_projects(kind="drama")}


@router.get("/{project_id}")
def api_get_project(project_id: str):
    p = get_project(project_id, kind="drama")
    if not p:
        raise HTTPException(404, "项目不存在")
    return {"success": True, "project": p.to_dict()}


@router.put("/{project_id}")
def api_update_project(project_id: str, req: UpdateProjectReq):
    """保存项目基础信息（剧本 / 名称 / 模型），供前端自动保存使用"""
    p = get_project(project_id, kind="drama")
    if not p:
        raise HTTPException(404, "项目不存在")
    if req.name is not None:
        p.name = req.name
    if req.script is not None:
        p.script = req.script
    if req.model_id is not None:
        p.model_id = req.model_id
    p.updated_at = time.time()
    save_project(p)
    return {"success": True, "project": p.to_dict()}


@router.delete("/{project_id}")
def api_delete_project(project_id: str):
    from services.project_manager import is_safe_id
    if not is_safe_id(project_id):
        raise HTTPException(status_code=400, detail="非法项目 ID")
    delete_project(project_id, kind="drama")
    return {"success": True}


# ============================================================
# 自动拆分镜 + 角色提取
# ============================================================

@router.post("/{project_id}/split")
def api_split(project_id: str, req: SplitReq):
    """自动拆角色 + 拆分镜"""
    p = get_project(project_id, kind="drama")
    if not p:
        raise HTTPException(404, "项目不存在")
    if not p.script.strip():
        raise HTTPException(400, "项目还没有剧本内容")

    p.status = "splitting"
    save_project(p)

    # 1. 角色提取
    notes = []
    try:
        from modules.characters.character_extractor import get_character_extractor
        extractor = get_character_extractor()
        result = extractor.extract(p.script)
        p.characters = [c.to_dict() for c in result.characters]
        logger.info("项目 %s 提取到 %d 个角色", project_id, len(p.characters))
        if not p.characters:
            notes.append("角色提取完成但未识别到角色")
    except Exception as e:
        logger.warning("角色提取失败（不阻断）: %s", e)
        p.characters = []
        notes.append(f"角色提取失败: {e}")

    # 2. 拆分镜
    try:
        from utils.script_splitter import split_script_to_shots
        result = split_script_to_shots(p.script, max_shots=req.max_shots)
        if result.get("success") and result.get("shots"):
            shots = []
            for i, s in enumerate(result["shots"]):
                shots.append(ProjectShot(
                    index=i,
                    title=s.get("title", f"镜头{i+1}"),
                    prompt=s.get("prompt", ""),
                    dialogue=s.get("dialogue", ""),
                    characters=s.get("characters", []),
                    scene=s.get("scene", ""),
                    duration=s.get("duration", 5),
                ).to_dict())
            p.shots = shots
            p.status = "ready"
            p.notes = "；".join(notes)
        else:
            p.status = "failed"
            p.notes = f"拆分镜失败: {result.get('error', '返回空镜头')}"
            save_project(p)
            raise HTTPException(500, p.notes)
    except HTTPException:
        raise
    except Exception as e:
        p.status = "failed"
        p.notes = f"拆分镜异常: {e}"
        save_project(p)
        raise HTTPException(500, p.notes)

    save_project(p)
    return {
        "success": True,
        "characters": p.characters,
        "shots": p.shots,
        "total_shots": len(p.shots),
    }


# ============================================================
# 手动编辑分镜
# ============================================================

@router.put("/{project_id}/shots")
def api_update_shots(project_id: str, req: UpdateShotsReq):
    p = get_project(project_id, kind="drama")
    if not p:
        raise HTTPException(404, "项目不存在")
    shot_map = {s["index"]: s for s in p.shots}
    for upd in req.shots:
        if upd.index in shot_map:
            for field_name in (
                "title", "prompt", "dialogue", "characters", "duration",
                "first_frame", "still_url", "still_confirmed",
            ):
                val = getattr(upd, field_name, None)
                if val is not None:
                    shot_map[upd.index][field_name] = val
    p.shots = [shot_map[k] for k in sorted(shot_map.keys())]
    save_project(p)
    return {"success": True, "shots": p.shots}


# ============================================================
# 先静帧、后开拍
# ============================================================

@router.post("/{project_id}/shots/{index}/still")
def api_generate_still(project_id: str, index: int):
    """出一张静帧（不生成视频）：构图/人物/光线先定死，确认后再开拍"""
    p = get_project(project_id, kind="drama")
    if not p:
        raise HTTPException(404, "项目不存在")
    if index < 0 or index >= len(p.shots):
        raise HTTPException(400, f"镜头序号 {index} 超出范围")

    from modules.short_drama.still_frame import generate_still
    result = generate_still(p, p.shots[index])
    if not result.get("success"):
        raise HTTPException(400, result.get("error", "静帧生成失败"))

    shot = p.shots[index]
    shot["still_url"] = result["url"]
    shot["still_confirmed"] = False
    # 静帧就是这一镜的起点，首帧跟着它走
    shot["first_frame"] = result["url"]
    p.status = "ready"
    save_project(p)
    return {"success": True, "shot": shot, "url": result["url"], "tip": "满意就点「确认这帧」，再开拍"}


class ConfirmStillReq(BaseModel):
    url: str = ""


@router.post("/{project_id}/shots/{index}/still/confirm")
def api_confirm_still(project_id: str, index: int, req: ConfirmStillReq):
    """确认静帧：从此这一镜才有资格开拍"""
    p = get_project(project_id, kind="drama")
    if not p:
        raise HTTPException(404, "项目不存在")
    if index < 0 or index >= len(p.shots):
        raise HTTPException(400, f"镜头序号 {index} 超出范围")

    shot = p.shots[index]
    url = (req.url or shot.get("still_url") or "").strip()
    if not url:
        raise HTTPException(400, "这一镜还没有静帧，先出一张")
    shot["still_url"] = url
    shot["first_frame"] = url
    shot["still_confirmed"] = True
    save_project(p)
    return {"success": True, "shot": shot}


# ============================================================
# 逐镜生成（单镜）
# ============================================================

@router.post("/{project_id}/shots/{index}/generate")
def api_generate_shot(project_id: str, index: int, background_tasks: BackgroundTasks):
    """生成单个镜头（后台异步跑）"""
    p = get_project(project_id, kind="drama")
    if not p:
        raise HTTPException(404, "项目不存在")
    if index < 0 or index >= len(p.shots):
        raise HTTPException(400, f"镜头序号 {index} 超出范围")

    from modules.short_drama.still_frame import gate_message
    blocked = gate_message(p, [index])
    if blocked:
        raise HTTPException(400, blocked)

    from modules.short_drama.project_pipeline import run_project_pipeline
    background_tasks.add_task(run_project_pipeline, project_id, index, index)

    return {
        "success": True,
        "shot": p.shots[index],
        "tip": f"镜头 {index+1} 已加入生成队列",
    }


# ============================================================
# 批量跑项目
# ============================================================

@router.post("/{project_id}/run")
def api_run_project(project_id: str, req: RunProjectReq, background_tasks: BackgroundTasks):
    """批量生成全部镜头（后台异步：首尾帧接力 + TTS + 自动合成 + 失败重试）"""
    p = get_project(project_id, kind="drama")
    if not p:
        raise HTTPException(404, "项目不存在")
    if not p.shots:
        raise HTTPException(400, "项目还没有分镜，请先拆分镜")

    start = req.from_index
    end = req.to_index if req.to_index >= 0 else len(p.shots) - 1

    from modules.short_drama.still_frame import gate_message
    blocked = gate_message(p, list(range(start, min(end + 1, len(p.shots)))))
    if blocked:
        raise HTTPException(400, blocked)

    p.status = "running"
    save_project(p)

    from modules.short_drama.project_pipeline import run_project_pipeline
    background_tasks.add_task(run_project_pipeline, project_id, start, end)

    total = end - start + 1
    return {
        "success": True,
        "project_id": project_id,
        "range": f"{start}-{end}",
        "total_shots": total,
        "chain_mode": p.enable_chain,
        "tts_enabled": p.enable_tts,
        "tip": f"已启动流水线 {total} 镜：逐镜生成 → 首尾帧接力 → TTS → 自动合成（失败自动重试3次）",
    }


# ============================================================
# 更新镜头状态（由生成队列回调）
# ============================================================

class ShotStatusUpdate(BaseModel):
    status: str
    video_path: str = ""
    audio_path: str = ""
    first_frame: str = ""
    last_frame: str = ""
    error: str = ""


@router.post("/{project_id}/shots/{index}/status")
def api_update_shot_status(project_id: str, index: int, req: ShotStatusUpdate):
    p = get_project(project_id, kind="drama")
    if not p:
        raise HTTPException(404, "项目不存在")
    if index < 0 or index >= len(p.shots):
        raise HTTPException(400, "镜头序号超出范围")

    shot = p.shots[index]
    shot["status"] = req.status
    if req.video_path:
        shot["video_path"] = req.video_path
    if req.audio_path:
        shot["audio_path"] = req.audio_path
    if req.first_frame:
        shot["first_frame"] = req.first_frame
    if req.last_frame:
        shot["last_frame"] = req.last_frame
    if req.error:
        shot["error"] = req.error
    if req.status == "completed":
        shot["generated_at"] = time.time()

    # 项目整体状态
    statuses = [s["status"] for s in p.shots]
    if all(s == "completed" for s in statuses):
        p.status = "completed"
    elif "failed" in statuses and not any(s in ("pending", "generating") for s in statuses):
        p.status = "failed"

    save_project(p)
    return {"success": True, "shot": shot, "project_status": p.status}


# ============================================================
# 项目进度查询（前端轮询用）
# ============================================================

@router.get("/{project_id}/progress")
def api_project_progress(project_id: str):
    p = get_project(project_id, kind="drama")
    if not p:
        raise HTTPException(404, "项目不存在")
    total = len(p.shots)
    completed = sum(1 for s in p.shots if s.get("status") == "completed")
    failed = sum(1 for s in p.shots if s.get("status") == "failed")
    generating = sum(1 for s in p.shots if s.get("status") == "generating")
    return {
        "success": True,
        "project_id": project_id,
        "status": p.status,
        "total": total,
        "completed": completed,
        "failed": failed,
        "generating": generating,
        "progress_pct": round(completed / total * 100, 1) if total else 0,
        "output_video": p.output_video,
        "shots": p.shots,
    }


# ============================================================
# 镜头版本管理
# ============================================================

@router.get("/{project_id}/shots/{index}/versions")
def api_list_versions(project_id: str, index: int):
    p = get_project(project_id, kind="drama")
    if not p:
        raise HTTPException(404, "项目不存在")
    from utils.shot_version_store import list_versions
    versions = list_versions(f"{project_id}_shot{index}")
    return {"success": True, "versions": versions, "current": p.shots[index] if index < len(p.shots) else None}


@router.post("/{project_id}/shots/{index}/versions/{version}/adopt")
def api_adopt_version(project_id: str, index: int, version: int):
    p = get_project(project_id, kind="drama")
    if not p:
        raise HTTPException(404, "项目不存在")
    from utils.shot_version_store import adopt_version, list_versions
    ok = adopt_version(f"{project_id}_shot{index}", version)
    if not ok:
        raise HTTPException(404, "版本不存在")
    # 把采用版路径写回当前镜头
    versions = list_versions(f"{project_id}_shot{index}")
    for v in versions:
        if v["version"] == version:
            if index < len(p.shots):
                p.shots[index]["video_path"] = v["url"]
                p.shots[index]["status"] = "completed"
                save_project(p)
            break
    return {"success": True}


@router.post("/{project_id}/shots/{index}/regenerate")
def api_regenerate_shot(project_id: str, index: int, background_tasks: BackgroundTasks):
    """重新生成单个镜头（保留历史版本）"""
    p = get_project(project_id, kind="drama")
    if not p:
        raise HTTPException(404, "项目不存在")
    if index < 0 or index >= len(p.shots):
        raise HTTPException(400, "镜头序号超出范围")
    # 旧版本自动保存（生成时会自动 add_version）
    p.shots[index]["status"] = "pending"
    p.shots[index]["error"] = ""
    save_project(p)
    from modules.short_drama.project_pipeline import run_project_pipeline
    background_tasks.add_task(run_project_pipeline, project_id, index, index)
    return {"success": True, "tip": f"镜头 {index+1} 重新生成中，历史版本已保留"}
