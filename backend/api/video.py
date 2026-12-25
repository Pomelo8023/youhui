# -*- coding: utf-8 -*-
"""
柚绘 - 视频合成API
"""

from typing import Optional, List
from fastapi import APIRouter, Query
from pydantic import BaseModel

from utils import (
    PomeloError,
    ErrorCode,
    ErrorCategory,
    get_logger,
    get_config,
    get_video_composer,
    VideoClip,
    CompositionConfig,
    TransitionType,
    AudioMixMode,
)

router = APIRouter(prefix="/video", tags=["视频合成"])

config = get_config()
logger = get_logger("api-video", config.log_level)


class ComposeRequest(BaseModel):
    clips: List[VideoClip]
    output_path: str
    config: Optional[CompositionConfig] = None


@router.post("/compose")
async def compose_video(request: ComposeRequest):
    """合成多个视频片段"""
    try:
        composer = get_video_composer()

        # 检查ffmpeg是否可用
        if not composer.check_ffmpeg():
            raise PomeloError(
                code=ErrorCode.DEPENDENCY_MISSING,
                message="ffmpeg不可用，请先安装ffmpeg",
                category=ErrorCategory.NON_RETRYABLE,
                status_code=500
            )

        # 执行合成
        comp_config = request.config or CompositionConfig()
        success, message = composer.compose(
            clips=request.clips,
            output_path=request.output_path,
            config=comp_config
        )

        if not success:
            raise PomeloError(
                code=ErrorCode.VIDEO_COMPOSE_FAILED,
                message=message,
                category=ErrorCategory.NON_RETRYABLE,
                status_code=500
            )

        return {
            "success": True,
            "message": message,
            "output_path": request.output_path
        }

    except PomeloError:
        raise
    except Exception as e:
        logger.error(f"视频合成失败: {e}", exc_info=True)
        raise PomeloError(
            code=ErrorCode.UNKNOWN_ERROR,
            message=f"视频合成失败: {str(e)}",
            category=ErrorCategory.NON_RETRYABLE,
            status_code=500
        )


@router.get("/compose/info")
async def get_compose_info():
    """获取视频合成支持的信息"""
    try:
        from dataclasses import asdict

        composer = get_video_composer()
        default_cfg = CompositionConfig(output_path="")
        return {
            "success": True,
            "ffmpeg_available": composer.check_ffmpeg(),
            "supported_transitions": [t.value for t in TransitionType],
            "supported_audio_modes": [m.value for m in AudioMixMode],
            "default_config": asdict(default_cfg),
        }
    except Exception as e:
        logger.error(f"获取合成信息失败: {e}", exc_info=True)
        raise PomeloError(
            code=ErrorCode.UNKNOWN_ERROR,
            message=f"获取合成信息失败: {str(e)}",
            category=ErrorCategory.NON_RETRYABLE,
            status_code=500
        )


@router.post("/extract-audio")
async def extract_audio(video_path: str = Query(...), output_path: str = Query(...)):
    """从视频中提取音频"""
    try:
        composer = get_video_composer()
        success, message = composer.extract_audio(video_path, output_path)
        if success:
            return {
                "success": True,
                "message": message,
                "output_path": output_path
            }
        else:
            raise PomeloError(
                code=ErrorCode.VIDEO_COMPOSE_FAILED,
                message=message,
                category=ErrorCategory.NON_RETRYABLE,
                status_code=500
            )
    except PomeloError:
        raise
    except Exception as e:
        logger.error(f"提取音频失败: {e}", exc_info=True)
        raise PomeloError(
            code=ErrorCode.UNKNOWN_ERROR,
            message=f"提取音频失败: {str(e)}",
            category=ErrorCategory.NON_RETRYABLE,
            status_code=500
        )


@router.post("/add-audio")
async def add_audio(
    video_path: str = Query(...),
    audio_path: str = Query(...),
    output_path: str = Query(...)
):
    """为视频添加音频"""
    try:
        composer = get_video_composer()
        success, message = composer.add_audio(video_path, audio_path, output_path)
        if success:
            return {
                "success": True,
                "message": message,
                "output_path": output_path
            }
        else:
            raise PomeloError(
                code=ErrorCode.VIDEO_COMPOSE_FAILED,
                message=message,
                category=ErrorCategory.NON_RETRYABLE,
                status_code=500
            )
    except PomeloError:
        raise
    except Exception as e:
        logger.error(f"添加音频失败: {e}", exc_info=True)
        raise PomeloError(
            code=ErrorCode.UNKNOWN_ERROR,
            message=f"添加音频失败: {str(e)}",
            category=ErrorCategory.NON_RETRYABLE,
            status_code=500
        )


@router.get("/ffmpeg-check")
async def check_ffmpeg():
    """检查ffmpeg是否可用"""
    try:
        composer = get_video_composer()
        available = composer.check_ffmpeg()
        return {
            "success": True,
            "ffmpeg_available": available,
            "message": "ffmpeg可用" if available else "ffmpeg不可用，请先安装ffmpeg"
        }
    except Exception as e:
        logger.error(f"检查ffmpeg失败: {e}", exc_info=True)
        raise PomeloError(
            code=ErrorCode.UNKNOWN_ERROR,
            message=f"检查ffmpeg失败: {str(e)}",
            category=ErrorCategory.NON_RETRYABLE,
            status_code=500
        )
