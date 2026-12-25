# -*- coding: utf-8 -*-
"""
Agnes AI API 端点
提供视频生成、图像生成、文本对话的REST API。

路由前缀: /api/agnes
"""
import logging
from typing import Optional
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from adapters.agnes_service import get_agnes_service

log = logging.getLogger(__name__)
router = APIRouter(prefix="/agnes", tags=["Agnes AI"])

# 全局API Key（从环境变量或配置读取）
import os as _os
AGNES_API_KEY = _os.getenv("AGNES_API_KEY", "")
if not AGNES_API_KEY:
    import logging as _logging
    _logging.getLogger(__name__).warning(
        "AGNES_API_KEY 环境变量未设置，Agnes AI功能将不可用。"
        "请设置环境变量 AGNES_API_KEY 后重启服务。"
    )
AGNES_BASE_URL = "https://apihub.agnes-ai.com/v1"


def _get_service():
    """获取Agnes服务实例"""
    return get_agnes_service(api_key=AGNES_API_KEY, base_url=AGNES_BASE_URL)


# ========== 请求模型 ==========

class VideoGenerateRequest(BaseModel):
    prompt: str = Field(..., description="视频内容描述")
    mode: str = Field("text", description="生成模式: text/keyframe/reference")
    seconds: int = Field(5, ge=4, le=12, description="视频时长4-12秒")
    aspect_ratio: str = Field("16:9", description="宽高比")
    seed: Optional[int] = Field(None, description="随机种子")
    first_frame: Optional[str] = Field(None, description="首帧图片URL")
    last_frame: Optional[str] = Field(None, description="尾帧图片URL")
    images: Optional[list] = Field(None, description="参考图片URL列表")
    audios: Optional[list] = Field(None, description="参考音频URL列表")


class ImageGenerateRequest(BaseModel):
    prompt: str = Field(..., description="图像描述")
    size: str = Field("2K", description="尺寸档位: 1K/2K/3K/4K")
    ratio: str = Field("16:9", description="宽高比")
    images: Optional[list] = Field(None, description="参考图像URL列表（图生图）")
    return_base64: bool = Field(False, description="是否返回Base64")


class TextChatRequest(BaseModel):
    prompt: str = Field(..., description="用户输入")
    system_prompt: str = Field("", description="系统提示词")
    temperature: float = Field(0.7, ge=0, le=2)
    max_tokens: int = Field(4096, ge=1, le=65536)


class PromptOptimizeRequest(BaseModel):
    prompt: str = Field(..., description="原始提示词")
    style: str = Field("cinematic", description="风格: cinematic/anime/realistic/commercial/documentary")
    language: str = Field("zh", description="输出语言: zh/en")


# ========== API端点 ==========

@router.get("/health")
async def health_check():
    """检查Agnes API连通性"""
    service = _get_service()
    result = service.test_connection()
    return {
        "success": result["success"],
        "message": result["message"],
        "api_key_configured": bool(_get_service().api_key),
        "models": {
            "video": "agnes-video-2.5-flash",
            "image": "agnes-image-2.5-flash",
            "text": "agnes-3.0-flash",
        },
    }


@router.get("/capabilities")
async def get_capabilities():
    """获取所有Agnes模型能力"""
    service = _get_service()
    return service.get_all_capabilities()


# ----- 视频生成 -----

@router.post("/video/generate")
async def generate_video(req: VideoGenerateRequest):
    """创建视频生成任务"""
    service = _get_service()
    try:
        task = service.video.generate(
            prompt=req.prompt,
            mode=req.mode,
            seconds=req.seconds,
            aspect_ratio=req.aspect_ratio,
            seed=req.seed,
            first_frame=req.first_frame,
            last_frame=req.last_frame,
            images=req.images,
            audios=req.audios,
        )
        return {
            "success": True,
            "data": {
                "task_id": task["task_id"],
                "video_id": task["video_id"],
                "status": task["status"],
            },
        }
    except Exception as e:
        log.error("[Agnes] 视频生成失败: %s", e)
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/video/status/{task_id}")
async def get_video_status(task_id: str):
    """查询视频任务状态"""
    service = _get_service()
    try:
        status = service.video.get_status(task_id)
        return {"success": True, "data": status}
    except Exception as e:
        log.error("[Agnes] 查询视频状态失败: %s", e)
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/video/wait/{task_id}")
async def wait_for_video(task_id: str, timeout: int = 300):
    """等待视频任务完成（轮询）"""
    service = _get_service()
    try:
        result = service.video.get_result(task_id, timeout=timeout)
        return {"success": True, "data": result}
    except Exception as e:
        log.error("[Agnes] 等待视频完成失败: %s", e)
        raise HTTPException(status_code=500, detail=str(e))


# ----- 图像生成 -----

@router.post("/image/generate")
async def generate_image(req: ImageGenerateRequest):
    """生成图像（文生图/图生图/多图合成）"""
    service = _get_service()
    try:
        result = service.image.generate(
            prompt=req.prompt,
            size=req.size,
            ratio=req.ratio,
            images=req.images,
            return_base64=req.return_base64,
        )
        return {
            "success": True,
            "data": {
                "url": result.get("url"),
                "b64_json": result.get("b64_json"),
                "local_path": result.get("local_path"),
                "size": result.get("size"),
                "ratio": result.get("ratio"),
                "pixel_size": service.image.get_pixel_size(req.size, req.ratio),
            },
        }
    except Exception as e:
        log.error("[Agnes] 图像生成失败: %s", e)
        raise HTTPException(status_code=500, detail=str(e))


# ----- 文本对话 -----

@router.post("/text/chat")
async def text_chat(req: TextChatRequest):
    """文本对话"""
    service = _get_service()
    try:
        reply = service.text.simple_chat(
            prompt=req.prompt,
            system_prompt=req.system_prompt,
            temperature=req.temperature,
            max_tokens=req.max_tokens,
        )
        return {"success": True, "data": {"reply": reply}}
    except Exception as e:
        log.error("[Agnes] 文本对话失败: %s", e)
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/text/optimize-prompt")
async def optimize_prompt(req: PromptOptimizeRequest):
    """优化提示词"""
    service = _get_service()
    try:
        optimized = service.text.optimize_prompt(
            prompt=req.prompt,
            style=req.style,
            language=req.language,
        )
        return {"success": True, "data": {"optimized_prompt": optimized}}
    except Exception as e:
        log.error("[Agnes] 提示词优化失败: %s", e)
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/text/generate-script")
async def generate_script(topic: str, duration: int = 30, style: str = "短剧"):
    """生成视频脚本"""
    service = _get_service()
    try:
        script = service.text.generate_script(topic=topic, duration=duration, style=style)
        return {"success": True, "data": {"script": script}}
    except Exception as e:
        log.error("[Agnes] 脚本生成失败: %s", e)
        raise HTTPException(status_code=500, detail=str(e))
