# -*- coding: utf-8 -*-
"""
柚绘 - 创作工具API
包含：智能分镜、项目管理、模板库、视频编辑、批量导出、多关键帧、动作模仿
"""

from utils.logger import get_logger
logger = get_logger("api.creative")


import os
import json
import re
from fastapi import APIRouter, HTTPException, Request, UploadFile, File
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from services.storyboard import get_storyboard_generator, StoryboardShot
from services.project_manager import (
    get_project_manager,
    get_template_library,
    get_batch_exporter,
    is_safe_id,
    Project
)
from services.video_editor import get_video_editor, VideoSpeed
from utils.security import validate_video_path, validate_output_path, ensure_file_exists, validate_text_input

router = APIRouter(prefix="/creative", tags=["创作工具"])

storyboard_gen = get_storyboard_generator()
project_mgr = get_project_manager()
template_lib = get_template_library()
batch_exporter = get_batch_exporter()
video_editor = get_video_editor()


# ============================================================
# 请求模型
# ============================================================

class StoryboardGenerateRequest(BaseModel):
    script: str
    style: str = "cinematic"
    shot_count: int = Field(default=10, ge=1, le=50)
    duration_per_shot: float = Field(default=5.0, ge=1, le=15)
    use_llm: bool = False


class ProjectCreateRequest(BaseModel):
    name: str
    type: str = Field(default="drama", pattern="^(drama|comic)$")
    description: str = ""


class ProjectSaveRequest(BaseModel):
    id: str
    name: Optional[str] = None
    description: Optional[str] = None
    shots: Optional[List[Dict[str, Any]]] = None
    characters: Optional[List[Dict[str, Any]]] = None
    scenes: Optional[List[Dict[str, Any]]] = None
    settings: Optional[Dict[str, Any]] = None


class VideoSpeedRequest(BaseModel):
    input_path: str
    output_path: Optional[str] = None
    speed: str = Field(default="1x", pattern="^(0.25x|0.5x|1x|1.5x|2x|4x)$")
    keep_audio: bool = True


class VideoTrimRequest(BaseModel):
    input_path: str
    output_path: Optional[str] = None
    start_time: float = Field(ge=0)
    duration: Optional[float] = Field(default=None, ge=0)
    end_time: Optional[float] = Field(default=None, ge=0)


class VideoConcatRequest(BaseModel):
    input_paths: List[str]
    output_path: Optional[str] = None
    transition: str = "none"
    transition_duration: float = 0.5


class TemplateCreateRequest(BaseModel):
    name: str
    project_id: str
    category: str = "general"


# ============================================================
# 智能分镜API
# ============================================================

_STORYBOARD_SYSTEM = """你是短剧分镜师。把剧本拆成可直接生图生视频的分镜。
硬性要求：
1. 每个镜头只做一件事（一个动作或一句台词），2-6 秒能演完。
2. 画面描述必须写清：谁、在做什么、在哪、什么光，25-60 字，不要写"镜头推近"这类运镜词（运镜放到 camera_movement）。
3. 台词原样摘出来放 dialogue，画面描述里不要重复台词。
4. characters 填出场人物名字数组；scene 填场景名。
5. shot_type 只能从：大特写/特写/近景/中景/全景/远景 里选。
6. camera_movement 只能从：无/推镜/拉镜/左摇/右摇/上仰/下俯/前移/后移/环绕/手持/跟随 里选。
只输出 JSON，不要解释、不要 markdown 代码块：{"shots":[{"index":1,"shot_type":"中景","camera_movement":"推镜","camera_angle":"平视","duration":5,"prompt":"...","dialogue":"","characters":["林晚"],"scene":"便利店","transition":"none"}]}"""


def _extract_json(text: str) -> Any:
    """从模型输出里抠出第一段 JSON（模型常带解释或代码块）"""
    if not text:
        return None
    text = text.strip()
    text = re.sub(r"^```(?:json)?|```$", "", text, flags=re.MULTILINE).strip()
    try:
        return json.loads(text)
    except Exception:
        pass
    start = text.find("{")
    if start < 0:
        return None
    depth = 0
    for i in range(start, len(text)):
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
            if depth == 0:
                try:
                    return json.loads(text[start:i + 1])
                except Exception:
                    return None
    return None


def _split_with_ai(script: str, style: str, shot_count: int, duration_per_shot: float):
    """用 Agnes 文本模型拆镜；任何一步失败都返回空列表，交给规则版兜底"""
    try:
        from adapters.agnes_service import get_agnes_service
        from services.storyboard import StoryboardShot

        service = get_agnes_service()
        if not service.is_available:
            return []

        user_prompt = (
            f"剧本：\n{script}\n\n"
            f"风格：{style or '电影感写实'}\n"
            f"目标镜头数：{shot_count} 个左右，每镜约 {duration_per_shot} 秒。\n"
            "按剧情顺序拆，别漏掉台词，别把一句话拆成两镜。"
        )
        raw = service.text.simple_chat(
            prompt=user_prompt,
            system_prompt=_STORYBOARD_SYSTEM,
            temperature=0.5,
            max_tokens=3000,
        )
        data = _extract_json(raw)
        items = data.get("shots") if isinstance(data, dict) else data
        if not isinstance(items, list) or not items:
            logger.warning(f"[Storyboard] AI 拆镜返回不可解析: {str(raw)[:200]}")
            return []

        shots = []
        for i, item in enumerate(items):
            if not isinstance(item, dict):
                continue
            prompt = str(item.get("prompt") or "").strip()
            if not prompt:
                continue
            try:
                duration = float(item.get("duration") or duration_per_shot or 5)
            except (TypeError, ValueError):
                duration = duration_per_shot or 5
            chars = item.get("characters") or []
            if isinstance(chars, str):
                chars = [c.strip() for c in re.split(r"[，,、]", chars) if c.strip()]
            shots.append(StoryboardShot(
                index=i + 1,
                shot_type=str(item.get("shot_type") or "中景"),
                camera_movement=str(item.get("camera_movement") or "无"),
                camera_angle=str(item.get("camera_angle") or "平视"),
                duration=max(2.0, min(10.0, duration)),
                prompt=prompt,
                dialogue=str(item.get("dialogue") or "").strip(),
                characters=[str(c) for c in chars][:4],
                scene=str(item.get("scene") or ""),
                transition=str(item.get("transition") or "none"),
            ))
        logger.info(f"[Storyboard] AI 拆镜成功: {len(shots)} 镜")
        return shots
    except Exception as exc:  # noqa: BLE001
        logger.warning(f"[Storyboard] AI 拆镜失败，回退规则版: {exc}")
        return []


@router.post("/storyboard/generate")
async def generate_storyboard(request: StoryboardGenerateRequest):
    """生成智能分镜"""
    try:
        # 安全验证
        safe, msg = validate_text_input(request.script, max_length=50000, min_length=1)
        if not safe:
            raise HTTPException(status_code=400, detail=f'剧本输入不安全: {msg}')
        
        if request.use_llm:
            # 先用大模型拆（画面描述有人物、有动作、有景别有台词），拆不出来再退回规则版
            shots = _split_with_ai(request.script, request.style, request.shot_count, request.duration_per_shot)
            mode = "ai" if shots else "local"
            if not shots:
                shots = storyboard_gen.generate_from_script(
                    script=request.script,
                    style=request.style,
                    shot_count=request.shot_count,
                    duration_per_shot=request.duration_per_shot
                )
            return {
                "success": True,
                "mode": mode,
                "data": {
                    "shots": [
                        {
                            "index": s.index,
                            "shot_type": s.shot_type,
                            "camera_movement": s.camera_movement,
                            "camera_angle": s.camera_angle,
                            "duration": s.duration,
                            "prompt": s.prompt,
                            "dialogue": s.dialogue,
                            "characters": s.characters,
                            "scene": s.scene,
                            "transition": s.transition
                        }
                        for s in shots
                    ],
                    "count": len(shots)
                }
            }
        else:
            # 本地规则生成
            shots = storyboard_gen.generate_from_script(
                script=request.script,
                style=request.style,
                shot_count=request.shot_count,
                duration_per_shot=request.duration_per_shot
            )
            return {
                "success": True,
                "mode": "local",
                "data": {
                    "shots": [
                        {
                            "index": s.index,
                            "shot_type": s.shot_type,
                            "camera_movement": s.camera_movement,
                            "camera_angle": s.camera_angle,
                            "duration": s.duration,
                            "prompt": s.prompt,
                            "dialogue": s.dialogue,
                            "characters": s.characters,
                            "scene": s.scene,
                            "transition": s.transition
                        }
                        for s in shots
                    ],
                    "count": len(shots)
                }
            }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/storyboard/parse")
async def parse_storyboard(request: Request):
    """解析LLM返回的分镜"""
    try:
        try:
            body = await request.json()
        except Exception:
            body = {}
        if not isinstance(body, dict):
            body = {}
        llm_response = body.get('llm_response', '')
        if not llm_response:
            raise HTTPException(status_code=400, detail="缺少llm_response参数")
        
        shots = storyboard_gen.parse_llm_response(llm_response)
        return {
            "success": True,
            "data": {
                "shots": [
                    {
                        "index": s.index,
                        "shot_type": s.shot_type,
                        "camera_movement": s.camera_movement,
                        "camera_angle": s.camera_angle,
                        "duration": s.duration,
                        "prompt": s.prompt,
                        "dialogue": s.dialogue,
                        "characters": s.characters,
                        "scene": s.scene,
                        "transition": s.transition
                    }
                    for s in shots
                ],
                "count": len(shots)
            }
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ============================================================
# 项目管理API
# ============================================================

@router.get("/projects")
async def list_projects():
    """列出所有项目"""
    return {
        "success": True,
        "data": project_mgr.list_projects()
    }


@router.post("/projects/create")
async def create_project(request: ProjectCreateRequest, http_request: Request):
    """创建项目"""
    try:
        project = project_mgr.create_project(
            name=request.name,
            project_type=request.type,
            description=request.description
        )
        try:
            from api.mobile_sync import broadcast_project_change
            await broadcast_project_change(http_request, project.id, "created")
        except Exception:
            pass
        return {
            "success": True,
            "data": {
                "id": project.id,
                "name": project.name,
                "type": project.type,
                "created_at": project.created_at
            }
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/projects/{project_id}")
async def get_project(project_id: str):
    """获取项目详情"""
    project = project_mgr.load_project(project_id)
    if not project:
        raise HTTPException(status_code=404, detail="项目不存在")
    return {
        "success": True,
        "data": {
            "id": project.id,
            "name": project.name,
            "description": project.description,
            "type": project.type,
            "created_at": project.created_at,
            "updated_at": project.updated_at,
            "shots": project.shots,
            "characters": project.characters,
            "scenes": project.scenes,
            "settings": project.settings,
            "versions": project.versions
        }
    }


def _has_media_output(shot: Dict[str, Any]) -> bool:
    return any(bool(shot.get(k)) for k in ("outputUrl", "outputPath", "resultUrl", "video_path"))


def _merge_project_shots(existing: Any, incoming: Any) -> Any:
    """按镜头 id 合并两端保存的镜头，避免手机/电脑的旧内存覆盖对方刚生成的成片。
    同 id 镜头，一边已有成片而另一边没有时，保留已有成片及其 success 状态；其余字段以本次提交为准。
    """
    if not isinstance(incoming, list):
        return incoming
    old_by_id: Dict[str, Dict[str, Any]] = {}
    if isinstance(existing, list):
        for s in existing:
            if isinstance(s, dict) and s.get("id"):
                old_by_id[str(s["id"])] = s
    merged: List[Any] = []
    output_keys = ("outputUrl", "outputPath", "resultUrl", "video_path")
    for s in incoming:
        if not isinstance(s, dict) or not s.get("id"):
            merged.append(s)
            continue
        old = old_by_id.get(str(s.get("id")))
        if old and _has_media_output(old) and not _has_media_output(s):
            patched = dict(s)
            for k in output_keys:
                if old.get(k):
                    patched[k] = old.get(k)
            patched["status"] = "success"
            patched["progress"] = 100
            patched.pop("error", None)
            merged.append(patched)
        elif old and _has_media_output(old) and _has_media_output(s) and not s.get("outputUrl"):
            patched = dict(s)
            for k in output_keys:
                if old.get(k):
                    patched[k] = old.get(k)
            patched["status"] = "success"
            patched["progress"] = 100
            merged.append(patched)
        else:
            merged.append(s)
    return merged


@router.post("/projects/save")
async def save_project(request: ProjectSaveRequest, http_request: Request):
    """保存项目"""
    project = project_mgr.load_project(request.id)
    if not project:
        raise HTTPException(status_code=404, detail="项目不存在")
    
    if request.name:
        project.name = request.name
    if request.description is not None:
        project.description = request.description
    old_shots = project.shots
    if request.shots is not None:
        project.shots = _merge_project_shots(old_shots, request.shots)
    if request.characters is not None:
        project.characters = request.characters
    if request.scenes is not None:
        project.scenes = request.scenes
    if request.settings is not None:
        project.settings = request.settings
    # 无论本次是否带 settings，都要把手机快照里的 shots 更新为最新，
    # 否则电脑端清空/删除镜头后 __mobileState.shots 仍会残留旧数据
    if request.shots is not None:
        try:
            mobile_state = (project.settings or {}).get("__mobileState")
            if isinstance(mobile_state, dict):
                mobile_state["shots"] = project.shots
        except Exception:
            pass
    
    success = project_mgr.save_project(project)
    if success:
        try:
            from api.mobile_sync import broadcast_project_change
            await broadcast_project_change(http_request, request.id, "saved")
        except Exception:
            pass
    return {"success": success}


@router.delete("/projects/{project_id}")
async def delete_project(project_id: str, http_request: Request):
    """删除项目（幂等：已经不存在也返回成功，避免手机端旧缓存里的项目删不掉）"""
    if not is_safe_id(project_id):
        raise HTTPException(status_code=400, detail="非法项目 ID")
    success = project_mgr.delete_project(project_id)
    already_deleted = False
    if not success:
        if project_mgr.load_project(project_id) is None:
            success = True
            already_deleted = True
        else:
            raise HTTPException(status_code=500, detail="删除项目失败")
    if success and not already_deleted:
        try:
            from api.mobile_sync import broadcast_project_change
            await broadcast_project_change(http_request, project_id, "deleted")
        except Exception:
            pass
    return {"success": success, "already_deleted": already_deleted}


@router.post("/projects/{project_id}/versions/create")
async def create_version(project_id: str, request: Request):
    """创建项目版本"""
    try:
        body = await request.json()
    except Exception:
        body = {}
    if not isinstance(body, dict):
        body = {}
    version_name = body.get('name', '') or ''
    success = project_mgr.create_version(project_id, version_name)
    if success:
        try:
            from api.mobile_sync import broadcast_project_change
            await broadcast_project_change(request, project_id, "version_created")
        except Exception:
            pass
    return {"success": success}


@router.post("/projects/{project_id}/versions/{version_index}/restore")
async def restore_version(project_id: str, version_index: int, http_request: Request):
    """恢复项目版本"""
    success = project_mgr.restore_version(project_id, version_index)
    if success:
        try:
            from api.mobile_sync import broadcast_project_change
            await broadcast_project_change(http_request, project_id, "version_restored")
        except Exception:
            pass
    return {"success": success}


# ============================================================
# 模板库API
# ============================================================

@router.get("/templates")
async def list_templates(category: Optional[str] = None):
    """列出所有模板"""
    return {
        "success": True,
        "data": template_lib.list_templates(category)
    }


@router.get("/templates/{template_id}")
async def get_template(template_id: str):
    """获取模板详情"""
    template = template_lib.get_template(template_id)
    if not template:
        raise HTTPException(status_code=404, detail="模板不存在")
    return {"success": True, "data": template}


@router.post("/templates/create")
async def create_template(request: TemplateCreateRequest):
    """从项目创建模板"""
    project = project_mgr.load_project(request.project_id)
    if not project:
        raise HTTPException(status_code=404, detail="项目不存在")
    
    success = template_lib.create_template_from_project(
        name=request.name,
        project=project,
        category=request.category
    )
    return {"success": success}


# ============================================================
# 视频编辑API
# ============================================================

@router.post("/video/speed")
async def change_video_speed(request: VideoSpeedRequest):
    """改变视频速度"""
    try:
        # 安全验证
        safe, msg = validate_video_path(request.input_path)
        if not safe:
            raise HTTPException(status_code=400, detail=f'输入路径不安全: {msg}')
        safe, msg = ensure_file_exists(request.input_path)
        if not safe:
            raise HTTPException(status_code=400, detail=msg)
        if request.output_path:
            safe, msg = validate_output_path(request.output_path)
            if not safe:
                raise HTTPException(status_code=400, detail=f'输出路径不安全: {msg}')
        
        output_path = request.output_path or request.input_path.replace('.mp4', f'_{request.speed}.mp4')
        success, msg = await run_in_threadpool(
            video_editor.change_speed,
            input_path=request.input_path,
            output_path=output_path,
            speed=request.speed,
            keep_audio=request.keep_audio
        )
        return {
            "success": success,
            "message": msg,
            "data": {"output_path": output_path if success else None}
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/video/trim")
async def trim_video(request: VideoTrimRequest):
    """裁剪视频"""
    try:
        output_path = request.output_path or request.input_path.replace('.mp4', '_trimmed.mp4')
        success, msg = await run_in_threadpool(
            video_editor.trim_video,
            input_path=request.input_path,
            output_path=output_path,
            start_time=request.start_time,
            duration=request.duration,
            end_time=request.end_time
        )
        return {
            "success": success,
            "message": msg,
            "data": {"output_path": output_path if success else None}
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/video/concat")
async def concat_videos(request: VideoConcatRequest):
    """拼接视频"""
    try:
        # 安全验证
        if len(request.input_paths) < 2:
            raise HTTPException(status_code=400, detail='至少需要2个视频')
        for path in request.input_paths:
            safe, msg = validate_video_path(path)
            if not safe:
                raise HTTPException(status_code=400, detail=f'输入路径不安全: {msg}')
            safe, msg = ensure_file_exists(path)
            if not safe:
                raise HTTPException(status_code=400, detail=msg)
        if request.output_path:
            safe, msg = validate_output_path(request.output_path)
            if not safe:
                raise HTTPException(status_code=400, detail=f'输出路径不安全: {msg}')
        
        output_path = request.output_path or os.path.join(
            os.path.dirname(request.input_paths[0]),
            f'concat_{int(os.times()[4])}.mp4'
        )
        success, msg = await run_in_threadpool(
            video_editor.concat_videos,
            input_paths=request.input_paths,
            output_path=output_path,
            transition=request.transition,
            transition_duration=request.transition_duration
        )
        return {
            "success": success,
            "message": msg,
            "data": {"output_path": output_path if success else None}
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/video/info")
async def get_video_info(video_path: str):
    """获取视频信息"""
    safe, msg = validate_video_path(video_path)
    if not safe:
        raise HTTPException(status_code=400, detail=f'路径不安全: {msg}')
    safe, msg = ensure_file_exists(video_path)
    if not safe:
        raise HTTPException(status_code=400, detail=msg)
    info = video_editor.get_video_info(video_path)
    if not info:
        raise HTTPException(status_code=404, detail="无法获取视频信息")
    return {"success": True, "data": info}


# ============================================================
# 批量导出API
# ============================================================

@router.post("/export/project/{project_id}")
async def export_project(project_id: str, include_videos: bool = False):
    """导出项目为ZIP"""
    project = project_mgr.load_project(project_id)
    if not project:
        raise HTTPException(status_code=404, detail="项目不存在")
    
    zip_path = batch_exporter.export_project_as_zip(project, include_videos)
    if not zip_path:
        raise HTTPException(status_code=500, detail="导出失败")
    
    return {
        "success": True,
        "data": {"zip_path": zip_path}
    }


# ============================================================
# 多关键帧 & 动作模仿（框架）
# ============================================================

@router.get("/keyframes/supported")
async def get_keyframe_support():
    """获取多关键帧支持情况"""
    return {
        "success": True,
        "data": {
            "supported": False,
            "message": "多关键帧功能框架已就绪，需要模型支持",
            "max_keyframes": 5,
            "supported_models": ["future"]
        }
    }


@router.get("/motion-transfer/supported")
async def get_motion_transfer_support():
    """获取动作模仿支持情况"""
    return {
        "success": True,
        "data": {
            "supported": False,
            "message": "动作模仿功能框架已就绪，需要Motion Transfer模型支持",
            "supported_models": ["future"]
        }
    }

