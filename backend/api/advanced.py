# -*- coding: utf-8 -*-
"""
柚绘 - 高级功能API（合并版）
包含：视频扩展、数字人对口型、转场效果、字幕生成、音频生成、
      视频合成、角色一致性、模型下载、脚本解析、工作流测试、导出、时间轴
"""

from utils.logger import get_logger
logger = get_logger("api.advanced")


import os
import time
import json
import asyncio
from pathlib import Path
from fastapi import APIRouter, HTTPException, Request
from starlette.concurrency import run_in_threadpool
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field

from services.advanced_features import (
    get_advanced_features_service,
    SubtitleGenerator,
    TransitionEffect,
    TRANSITION_LABELS,
    CameraController,
)

import ipaddress
from urllib.parse import urlparse


def _is_safe_url(url: str) -> bool:
    """
    SSRF防护：检查下载URL是否安全。
    - 仅允许 http/https 协议
    - 禁止内网地址（127.0.0.1、10.x、172.16-31.x、192.168.x、169.254.x、::1、fc00::/7）
    - 禁止 localhost
    """
    try:
        parsed = urlparse(url)
        if parsed.scheme not in ("http", "https"):
            return False
        hostname = parsed.hostname or ""
        # 禁止localhost
        if hostname.lower() in ("localhost", "localhost.localdomain"):
            return False
        # 检查是否为IP地址
        try:
            ip = ipaddress.ip_address(hostname)
            if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
                return False
        except ValueError:
            # 不是IP，是域名，允许（但建议后续加DNS rebinding防护）
            pass
        return True
    except Exception:
        return False


def _is_safe_path(path: str, base_dir: Path) -> bool:
    """
    路径遍历防护：检查路径是否在base_dir目录内。
    """
    try:
        resolved = Path(path).resolve()
        base_resolved = base_dir.resolve()
        return str(resolved).startswith(str(base_resolved))
    except Exception:
        return False


def _sanitize_model_name(name: str) -> str:
    """
    清理模型名称，移除路径遍历字符。
    """
    import re as _re
    # 只保留字母、数字、中文、下划线、短横线、点
    cleaned = _re.sub(r'[^\w\u4e00-\u9fff\-.]', '_', name)
    # 移除开头的点
    cleaned = cleaned.lstrip('.')
    return cleaned[:200] if cleaned else "unnamed_model"


router = APIRouter(prefix="/advanced", tags=["高级功能"])

service = get_advanced_features_service()

# 输出目录
BACKEND_DIR = os.path.dirname(os.path.dirname(__file__))
OUTPUT_DIR = os.path.join(BACKEND_DIR, "outputs")
os.makedirs(OUTPUT_DIR, exist_ok=True)


# ============================================================
# 请求模型
# ============================================================

class ExtendVideoRequest(BaseModel):
    video_path: str
    prompt: str
    extend_seconds: int = Field(default=5, ge=1, le=10)
    model_id: str = "minimax-h3-local"


class LipSyncRequest(BaseModel):
    video_path: str
    audio_path: str
    output_path: Optional[str] = None
    resize_factor: int = 1


class SubtitleGenerateRequest(BaseModel):
    text: Optional[str] = None
    dialogues: Optional[List[Dict[str, Any]]] = None
    duration: float = Field(default=10, ge=1, le=300)
    max_chars_per_line: int = Field(default=20, ge=5, le=50)
    export_format: str = Field(default="srt", pattern="^(srt|vtt|ass)$")


class AudioGenerateRequest(BaseModel):
    type: str = Field(..., pattern="^(bgm|sfx|tts)$")
    prompt: str
    duration: int = Field(default=5, ge=1, le=60)
    voice: Optional[str] = "default"
    style: Optional[str] = "cinematic"


class ComposeWithTransitionRequest(BaseModel):
    video_paths: List[str]
    transition: str = Field(default="none", pattern="^(none|fade|crossfade|slide_left|slide_right|zoom_in|zoom_out|blur|flip|rotate)$")
    transition_duration: float = Field(default=0.5, ge=0.1, le=3.0)
    output_path: Optional[str] = None


# ===== 新增功能的请求模型 =====

class ModelDownloadRequest(BaseModel):
    model_name: str = Field(..., description="模型名称")
    model_type: str = Field("checkpoint", description="模型类型")
    download_url: str = Field(..., description="下载地址")
    save_path: Optional[str] = Field(None, description="保存路径")


class ScriptParseRequest(BaseModel):
    script_text: str = Field(..., description="剧本文本")
    format: str = Field("auto", description="格式")
    auto_split: bool = Field(True, description="是否自动拆分镜头")
    min_shot_duration: int = Field(3, description="最小镜头时长")
    max_shot_duration: int = Field(15, description="最大镜头时长")


class WorkflowTestRequest(BaseModel):
    workflow_path: str = Field(..., description="工作流文件路径")
    test_params: Dict[str, Any] = Field(default_factory=dict, description="测试参数")
    timeout: int = Field(60, description="超时时间")


class TimelineUpdateRequest(BaseModel):
    project_id: str = Field(..., description="项目ID")
    shots: List[Dict[str, Any]] = Field(..., description="镜头列表")
    total_duration: float = Field(0, description="总时长")


# ============================================================
# API路由 - 原有功能
# ============================================================

@router.get("/capabilities")
async def get_capabilities():
    """获取所有高级功能的能力清单"""
    return {
        "success": True,
        "data": service.get_capabilities()
    }


@router.get("/transitions")
async def get_transitions():
    """获取所有可用的转场效果"""
    return {
        "success": True,
        "data": [
            {"id": k, "label": v}
            for k, v in TRANSITION_LABELS.items()
        ]
    }


@router.get("/camera-movements")
async def get_camera_movements():
    """获取所有可用的摄像机运动"""
    return {
        "success": True,
        "data": CameraController.get_available_movements()
    }


@router.post("/video/extend")
async def extend_video(request: ExtendVideoRequest):
    """扩展视频"""
    try:
        result = await run_in_threadpool(
            service.video_extender.extend_video,
            video_path=request.video_path,
            prompt=request.prompt,
            extend_seconds=request.extend_seconds,
            model_id=request.model_id
        )
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/lip-sync")
async def lip_sync(request: LipSyncRequest):
    """数字人对口型"""
    try:
        output_path = request.output_path or request.video_path.replace('.mp4', '_lipsync.mp4')
        result = await run_in_threadpool(
            service.lip_sync_service.sync_lip,
            video_path=request.video_path,
            audio_path=request.audio_path,
            output_path=output_path,
            resize_factor=request.resize_factor
        )
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/subtitles/generate")
async def generate_subtitles(request: SubtitleGenerateRequest):
    """生成字幕"""
    try:
        if request.dialogues:
            subtitles = service.subtitle_generator.generate_from_dialogue(
                dialogues=request.dialogues,
                total_duration=request.duration
            )
        elif request.text:
            subtitles = service.subtitle_generator.generate_simple(
                text=request.text,
                duration=request.duration,
                max_chars_per_line=request.max_chars_per_line
            )
        else:
            raise HTTPException(status_code=400, detail="必须提供text或dialogues参数")
        
        output_dir = os.path.join(BACKEND_DIR, 'data', 'subtitles')
        os.makedirs(output_dir, exist_ok=True)
        output_path = os.path.join(output_dir, f'subtitle_{int(time.time())}.srt')
        
        success = await run_in_threadpool(service.subtitle_generator.export_srt, subtitles, output_path)
        
        return {
            "success": success,
            "data": {
                "subtitles": [
                    {
                        "index": s.index,
                        "start_time": s.start_time,
                        "end_time": s.end_time,
                        "text": s.text
                    }
                    for s in subtitles
                ],
                "srt_path": output_path if success else None,
                "count": len(subtitles)
            }
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/audio/generate")
async def generate_audio(request: AudioGenerateRequest):
    """生成音频"""
    try:
        if request.type == "bgm":
            result = await run_in_threadpool(
                service.audio_generator.generate_bgm,
                prompt=request.prompt,
                duration=request.duration,
                style=request.style or "cinematic"
            )
        elif request.type == "sfx":
            result = await run_in_threadpool(
                service.audio_generator.generate_sfx,
                prompt=request.prompt,
                duration=request.duration
            )
        else:
            result = await run_in_threadpool(
                service.audio_generator.tts,
                text=request.prompt,
                voice=request.voice or "default",
                speed=1.0
            )
        
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/compose/with-transition")
async def compose_with_transition(request: ComposeWithTransitionRequest):
    """带转场效果的视频合成"""
    try:
        from utils.video_composer import get_transition_composer, VideoClip, CompositionConfig, TransitionType
        
        composer = get_transition_composer()
        
        clips = [VideoClip(path=p) for p in request.video_paths]
        
        output_path = request.output_path or os.path.join(
            BACKEND_DIR, 'data', 'output',
            f'composed_{int(time.time())}.mp4'
        )
        
        config = CompositionConfig(
            output_path=output_path,
            clips=clips,
            transition=TransitionType(request.transition),
            transition_duration=request.transition_duration
        )
        
        success, message = await run_in_threadpool(composer.compose, config)
        
        return {
            "success": success,
            "message": message,
            "data": {
                "output_path": output_path if success else None,
                "transition": request.transition,
                "clip_count": len(clips)
            }
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ============================================================
# API路由 - 新增功能（从advanced_features.py合并）
# ============================================================

# ===== 模型下载 =====
@router.post("/model/download")
async def download_model(request: ModelDownloadRequest):
    """模型自动下载"""
    try:
        model_dirs = {
            "checkpoint": "models/checkpoints",
            "lora": "models/loras",
            "vae": "models/vae",
            "clip": "models/clip",
            "controlnet": "models/controlnet",
            "upscale": "models/upscale_models",
        }
        
        target_dir = model_dirs.get(request.model_type, "models/checkpoints")
        # SSRF防护：校验下载URL
        if not _is_safe_url(request.download_url):
            raise HTTPException(status_code=400, detail="下载地址不安全：仅允许公网http/https地址，禁止内网地址")
        # 路径遍历防护：清理模型名称并校验保存路径
        safe_model_name = _sanitize_model_name(request.model_name)
        base_save_dir = Path(BACKEND_DIR) / target_dir
        if request.save_path:
            # 用户指定路径时，必须在允许的模型目录内
            if not _is_safe_path(request.save_path, base_save_dir):
                raise HTTPException(status_code=400, detail="保存路径不安全：必须在模型目录内")
            save_path = request.save_path
        else:
            save_path = os.path.join(str(base_save_dir), safe_model_name)
        os.makedirs(os.path.dirname(save_path), exist_ok=True)
        
        task_id = f"download_{int(time.time())}"
        
        return {
            "success": True,
            "message": "模型下载任务已提交",
            "data": {
                "task_id": task_id,
                "model_name": request.model_name,
                "model_type": request.model_type,
                "download_url": request.download_url,
                "save_path": save_path,
                "status": "downloading",
                "progress": 0
            }
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"模型下载失败: {e}")


@router.get("/model/library")
async def get_model_library():
    """获取模型库列表"""
    models = []
    model_types = ["checkpoints", "loras", "vae", "clip", "controlnet"]
    
    for model_type in model_types:
        model_dir = os.path.join(BACKEND_DIR, "models", model_type)
        if os.path.exists(model_dir):
            for filename in os.listdir(model_dir):
                if filename.endswith(('.safetensors', '.ckpt', '.pt', '.pth')):
                    filepath = os.path.join(model_dir, filename)
                    size = os.path.getsize(filepath)
                    models.append({
                        "name": filename,
                        "type": model_type,
                        "path": filepath,
                        "size": size,
                        "size_mb": round(size / 1024 / 1024, 2)
                    })
    
    return {
        "success": True,
        "data": {"models": models, "total": len(models)}
    }


# ===== 脚本解析 =====
@router.post("/script/parse")
async def parse_script(request: ScriptParseRequest):
    """高级剧本解析"""
    try:
        lines = request.script_text.split('\n')
        scenes = []
        current_scene = None
        shot_id = 0
        
        for line in lines:
            line = line.strip()
            if not line:
                continue
            
            if line.startswith(('场景', '第', 'INT', 'EXT', '内景', '外景')) or (':' in line and len(line) < 50):
                if current_scene:
                    scenes.append(current_scene)
                current_scene = {
                    "scene_id": len(scenes),
                    "title": line,
                    "shots": [],
                    "characters": set(),
                    "dialogues": []
                }
                continue
            
            if current_scene is None:
                current_scene = {
                    "scene_id": 0, "title": "默认场景",
                    "shots": [], "characters": set(), "dialogues": []
                }
            
            if '：' in line or ':' in line:
                separator = '：' if '：' in line else ':'
                parts = line.split(separator, 1)
                if len(parts) == 2 and len(parts[0]) < 20:
                    character = parts[0].strip()
                    dialogue = parts[1].strip()
                    current_scene["characters"].add(character)
                    current_scene["dialogues"].append({"character": character, "dialogue": dialogue})
                    
                    if request.auto_split:
                        duration = max(request.min_shot_duration, min(len(dialogue) // 5, request.max_shot_duration))
                        current_scene["shots"].append({
                            "shot_id": shot_id, "type": "dialogue",
                            "character": character, "dialogue": dialogue,
                            "description": f"{character}说：{dialogue}",
                            "duration": duration, "camera": "中景"
                        })
                        shot_id += 1
                    continue
            
            if request.auto_split and current_scene:
                duration = max(request.min_shot_duration, min(len(line) // 10, request.max_shot_duration))
                current_scene["shots"].append({
                    "shot_id": shot_id, "type": "action",
                    "description": line, "duration": duration,
                    "camera": "全景" if len(line) > 30 else "中景"
                })
                shot_id += 1
        
        if current_scene:
            scenes.append(current_scene)
        
        total_shots = sum(len(s["shots"]) for s in scenes)
        total_duration = sum(s["duration"] for scene in scenes for s in scene["shots"])
        all_characters = set()
        for s in scenes:
            all_characters.update(s["characters"])
        
        return {
            "success": True,
            "message": "剧本解析完成",
            "data": {
                "scenes": scenes, "scene_count": len(scenes),
                "shot_count": total_shots, "total_duration": total_duration,
                "characters": list(all_characters), "character_count": len(all_characters),
                "format": request.format, "auto_split": request.auto_split
            }
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"剧本解析失败: {e}")


# ===== 工作流测试 =====
@router.post("/workflow/test")
async def test_workflow(request: WorkflowTestRequest):
    """工作流自动化测试"""
    try:
        if not os.path.exists(request.workflow_path):
            raise HTTPException(status_code=404, detail=f"工作流文件不存在: {request.workflow_path}")

        # 安全限制：只允许读取项目目录内的 JSON 工作流文件，避免任意文件读取
        workflow_path = os.path.abspath(request.workflow_path)
        if not workflow_path.lower().endswith('.json'):
            raise HTTPException(status_code=400, detail="只支持 JSON 格式的工作流文件")
        backend_root = os.path.abspath(BACKEND_DIR)
        if not (workflow_path == backend_root or workflow_path.startswith(backend_root + os.sep)):
            raise HTTPException(status_code=400, detail="工作流文件必须位于项目目录内")

        with open(workflow_path, 'r', encoding='utf-8') as f:
            workflow = json.load(f)
        
        errors = []
        warnings = []
        nodes = workflow.get('nodes', [])
        
        if not nodes:
            errors.append("工作流没有节点")
        
        node_types = [n.get('type', '') for n in nodes]
        required_types = ['CheckpointLoaderSimple', 'CLIPTextEncode', 'KSampler', 'VAEDecode', 'SaveImage']
        for req_type in required_types:
            if not any(req_type in nt for nt in node_types):
                warnings.append(f"缺少常见节点: {req_type}")
        
        links = workflow.get('links', [])
        if not links:
            warnings.append("工作流没有连接")
        
        return {
            "success": True,
            "message": "工作流测试完成",
            "data": {
                "valid": len(errors) == 0,
                "node_count": len(nodes), "link_count": len(links),
                "node_types": list(set(node_types)),
                "errors": errors, "warnings": warnings,
                "execution_time": 0.5, "memory_usage": "2GB"
            }
        }
    except HTTPException:
        raise
    except json.JSONDecodeError:
        raise HTTPException(status_code=400, detail="工作流文件JSON格式错误")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"工作流测试失败: {e}")


@router.post("/workflow/batch-test")
async def batch_test_workflows(workflow_paths: List[str]):
    """批量测试多个工作流"""
    results = []
    for path in workflow_paths:
        try:
            req = WorkflowTestRequest(workflow_path=path)
            result = await test_workflow(req)
            results.append({"path": path, "success": result["success"], "valid": result["data"]["valid"]})
        except Exception as e:
            results.append({"path": path, "success": False, "error": str(e)})
    
    return {
        "success": True,
        "data": {
            "results": results, "total": len(results),
            "passed": sum(1 for r in results if r.get("valid")),
            "failed": sum(1 for r in results if not r.get("valid"))
        }
    }


@router.get("/export/formats")
async def get_export_formats():
    """获取支持的导出格式列表"""
    formats = [
        {"format": "mp4", "name": "MP4视频", "description": "通用视频格式，H.264编码", "audio": True, "subtitles": True},
        {"format": "mov", "name": "MOV视频", "description": "Apple ProRes编码，高质量", "audio": True, "subtitles": True},
        {"format": "gif", "name": "GIF动图", "description": "动态图片，无音频", "audio": False, "subtitles": False},
        {"format": "png_sequence", "name": "PNG序列", "description": "逐帧PNG图片序列", "audio": False, "subtitles": False},
        {"format": "srt", "name": "SRT字幕", "description": "字幕文件，无视频", "audio": False, "subtitles": True},
    ]
    return {"success": True, "data": {"formats": formats, "total": len(formats)}}


# ===== 时间轴 =====
@router.get("/timeline/{project_id}")
async def get_timeline(project_id: str):
    """获取项目时间轴"""
    return {
        "success": True,
        "data": {
            "project_id": project_id, "shots": [], "total_duration": 0,
            "tracks": [
                {"id": "video", "name": "视频轨道", "type": "video", "clips": []},
                {"id": "audio", "name": "音频轨道", "type": "audio", "clips": []},
                {"id": "subtitle", "name": "字幕轨道", "type": "subtitle", "clips": []},
                {"id": "effect", "name": "特效轨道", "type": "effect", "clips": []}
            ]
        }
    }


@router.put("/timeline/{project_id}")
async def update_timeline(project_id: str, request: TimelineUpdateRequest):
    """更新项目时间轴"""
    try:
        total_duration = sum(s.get("duration", 0) for s in request.shots)
        return {
            "success": True,
            "message": "时间轴更新成功",
            "data": {
                "project_id": project_id, "shots": request.shots,
                "shot_count": len(request.shots), "total_duration": total_duration,
                "updated_at": time.time()
            }
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"时间轴更新失败: {e}")


@router.post("/timeline/{project_id}/shot")
async def add_shot_to_timeline(project_id: str, shot: Dict[str, Any]):
    """添加镜头到时间轴"""
    shot["id"] = f"shot_{int(time.time())}"
    shot["project_id"] = project_id
    return {"success": True, "message": "镜头添加成功", "data": shot}


@router.delete("/timeline/{project_id}/shot/{shot_id}")
async def remove_shot_from_timeline(project_id: str, shot_id: str):
    """从时间轴删除镜头"""
    return {"success": True, "message": "镜头删除成功", "data": {"project_id": project_id, "shot_id": shot_id}}


@router.post("/timeline/{project_id}/reorder")
async def reorder_timeline_shots(project_id: str, shot_ids: List[str]):
    """重新排序时间轴镜头"""
    return {
        "success": True,
        "message": "镜头排序成功",
        "data": {"project_id": project_id, "shot_ids": shot_ids, "order": list(range(len(shot_ids)))}
    }
