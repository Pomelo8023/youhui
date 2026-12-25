"""
TTS 配音 API

配音是「声音一致性」的落地点：角色卡上锁定的 voice_id 在这里变成真正的音频。
单条 /tts/synth 用于试听和单镜重配，/tts/synth-batch 用于整集台词批量配音。
"""
import os
from typing import List, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from modules.tts.synth import synth, VOICE_MAP, DEFAULT_VOICE_ID
from core.runtime_paths import writable_dir

router = APIRouter(prefix="/tts", tags=["tts"])

# 与 yuhui_app 的 /data 静态挂载保持一致（打包后都在 exe 同级）
DATA_DIR = str(writable_dir("data"))


class TTSReq(BaseModel):
    text: str
    voice_id: str = "male_warm"
    out_name: Optional[str] = None
    gender: str = ""


class TTSItem(TTSReq):
    pass


class TTSBatchReq(BaseModel):
    items: List[TTSItem] = []


def _to_url(path: str) -> str:
    """绝对路径 → /data/... 可播放 URL"""
    try:
        rel = os.path.relpath(path, DATA_DIR)
        return "/data/" + rel.replace("\\", "/")
    except Exception:
        return path


def _presets():
    """把 voice_manager 的预设音色带上是否可直接发声"""
    try:
        from modules.characters.voice_manager import PRESET_VOICES
    except Exception:
        PRESET_VOICES = []
    return [
        {
            "id": v.voice_id,
            "name": v.name,
            "gender": v.gender,
            "age_range": v.age_range,
            "tone": v.tone,
            "description": v.description,
            "edge_voice": VOICE_MAP.get(v.voice_id, ""),
            "available": v.voice_id in VOICE_MAP,
        }
        for v in PRESET_VOICES
    ]


@router.get("/voices")
def list_voices():
    """列出所有可用音色：预设（中文名）+ edge 直连 id"""
    return {
        "presets": _presets(),
        "voices": [{"id": k, "edge_voice": v} for k, v in VOICE_MAP.items()],
        "default": DEFAULT_VOICE_ID,
    }


@router.post("/synth")
def synthesize(req: TTSReq):
    """合成一段语音（试听 / 单镜重配）"""
    try:
        path = synth(req.text, req.voice_id, req.out_name, gender=req.gender)
        if not path or not os.path.exists(path):
            raise RuntimeError("合成失败")
        return {"success": True, "url": _to_url(path), "path": path}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/synth-batch")
def synthesize_batch(req: TTSBatchReq):
    """
    批量配音：一条请求合成整集台词。

    单条失败不影响其他条，前端按 index 回填到对应镜头，
    失败的镜头保留原文，用户可单独重配。
    """
    results = []
    for i, item in enumerate(req.items):
        try:
            path = synth(item.text, item.voice_id, item.out_name, gender=item.gender)
            if path and os.path.exists(path):
                results.append({"index": i, "success": True, "url": _to_url(path), "path": path})
            else:
                results.append({"index": i, "success": False, "error": "合成失败"})
        except Exception as e:
            results.append({"index": i, "success": False, "error": str(e)})
    ok = len([r for r in results if r["success"]])
    return {
        "success": True,
        "results": results,
        "total": len(results),
        "ok": ok,
        "failed": len(results) - ok,
    }
