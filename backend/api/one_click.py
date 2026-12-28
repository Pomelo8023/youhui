# -*- coding: utf-8 -*-
"""
一键成片 API
接收已拆好的镜头列表，批量生视频 + TTS 配音 + 合成
"""
import time
import logging
from pathlib import Path
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import List, Optional

router = APIRouter(prefix="/one-click", tags=["one-click"])
logger = logging.getLogger(__name__)

from core.runtime_paths import writable_dir

DATA_DIR = writable_dir("data")


class ShotItem(BaseModel):
    index: int
    prompt: str
    dialogue: str = ""  # 台词（用于 TTS）
    character: str = ""  # 角色名
    duration: int = 5
    voice_id: str = ""  # 角色锁定音色（来自角色卡，优先级最高）
    gender: str = ""    # 性别兜底（male/female）


class OneClickReq(BaseModel):
    shots: List[ShotItem]
    model_id: str = "agnes-video-cloud"
    kling_api_key: str = ""
    agnes_api_key: str = ""
    aspect_ratio: str = "16:9"
    enable_tts: bool = True


@router.post("/one_click")
def one_click(req: OneClickReq):
    """
    一键成片：
    1. 逐镜生视频（Agnes 或 Kling）
    2. 逐镜 TTS 配音
    3. 返回 manifest，前端轮询
    """
    manifest_id = f"oc_{int(time.time())}"
    results = []

    for shot in req.shots:
        item = {
            "index": shot.index,
            "prompt": shot.prompt,
            "status": "pending",
            "video_url": "",
            "audio_url": "",
            "error": "",
        }
        # 1. TTS 配音
        if req.enable_tts and shot.dialogue:
            try:
                from modules.tts.synth import synth, resolve_voice_id, DEFAULT_VOICE_ID
                # 音色优先级：镜头锁定的角色音色 > 角色名里的性别 > 性别字段 > 旁白
                voice_id = shot.voice_id or ""
                if not voice_id:
                    if "男" in shot.character:
                        voice_id = "male_warm"
                    elif "女" in shot.character:
                        voice_id = "female_bright"
                    else:
                        voice_id = shot.gender or DEFAULT_VOICE_ID
                voice_id = resolve_voice_id(voice_id, shot.gender)
                audio_path = synth(shot.dialogue, voice_id, f"{manifest_id}_shot{shot.index}.mp3")
                if audio_path:
                    # backend/data 挂在 /data，音频在 data/tts 下，URL 要带 /data 前缀
                    rel = Path(audio_path).relative_to(DATA_DIR)
                    item["audio_url"] = "/data/" + str(rel).replace("\\", "/")
                    item["voice_id"] = voice_id
            except Exception as e:
                item["error"] = f"TTS失败: {e}"

        item["status"] = "ready_for_video"
        results.append(item)

    return {
        "success": True,
        "manifest_id": manifest_id,
        "total_shots": len(req.shots),
        "shots": results,
        "tip": "TTS 已就绪。视频生成请逐镜点生成按钮，或等下一版自动批量生成。"
    }
