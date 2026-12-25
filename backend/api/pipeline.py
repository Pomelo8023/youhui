# -*- coding: utf-8 -*-
"""
柚绘 - 视频生成链路增强 API
包含：
- 首尾帧接力（上一镜尾帧自动当下一镜首帧）
- 自动抽帧质检（Agnes 3.0 看脸对不对）
- 字幕烧录（ffmpeg）
- 红果节奏模板（前 3 秒爆点）
- A/B 双版本生成
"""
import os
import re
import json
import subprocess
import logging
import tempfile
from pathlib import Path
from typing import Optional, List
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

router = APIRouter(prefix="/pipeline", tags=["pipeline"])
logger = logging.getLogger(__name__)

from core.runtime_paths import app_root, writable_dir

BACKEND_DIR = Path(__file__).parent.parent
DATA_DIR = app_root() / "data"
END_FRAME_DIR = writable_dir("data/end_frames")


def _ffmpeg_exe() -> str:
    """统一从配置取 FFmpeg 路径，打包环境 PATH 里通常没有 ffmpeg"""
    try:
        from utils import get_config

        return getattr(get_config(), "ffmpeg_path", "") or "ffmpeg"
    except Exception:  # noqa: BLE001
        return "ffmpeg"


_SHOT_ID_RE = re.compile(r"^[\w\u4e00-\u9fa5.-]{1,80}$")


def _safe_shot_id(value: str) -> str:
    """镜头 ID 会直接拼进文件名，必须挡住 ../ 与绝对路径"""
    v = (value or "").strip()
    if not _SHOT_ID_RE.match(v) or ".." in v:
        raise HTTPException(status_code=400, detail="shot_id 不合法：只能包含中英文、数字、下划线、点和短横线")
    return v


# ============================================================
# 1. 首尾帧接力
# ============================================================
class ExtractEndFrameReq(BaseModel):
    video_url: str
    shot_id: str


@router.post("/extract_end_frame")
def extract_end_frame(req: ExtractEndFrameReq):
    """
    从视频 URL 提取最后一帧，存为下一镜的 first_frame
    返回 frame_url，前端可直接当 first_frame 传
    """
    shot_id = _safe_shot_id(req.shot_id)
    try:
        import requests as rq
        src = (req.video_url or "").strip()
        if not src:
            raise RuntimeError("video_url 为空")

        tmp_dir = writable_dir("data/temp")
        video_path = tmp_dir / f"{shot_id}.mp4"

        if src.startswith("http"):
            # 云端产物：先下载
            resp = rq.get(src, timeout=60, stream=True)
            resp.raise_for_status()
            with open(video_path, "wb") as f:
                for chunk in resp.iter_content(1 << 20):
                    if chunk:
                        f.write(chunk)
        elif src.startswith("/"):
            # 本机相对地址（/generate/file?... 或 /data/xxx.mp4）
            local = None
            rel = src.lstrip("/").split("?", 1)[0]
            for root in (app_root(), BACKEND_DIR):
                cand = root / rel
                if cand.is_file():
                    local = cand
                    break
            if local is None:
                # 自己的接口地址：回自己身上取
                port = 8001
                try:
                    from utils import get_config
                    port = get_config().port or 8001
                except Exception:
                    pass
                resp = rq.get(f"http://127.0.0.1:{port}{src}", timeout=60, stream=True)
                resp.raise_for_status()
                with open(video_path, "wb") as f:
                    for chunk in resp.iter_content(1 << 20):
                        if chunk:
                            f.write(chunk)
            else:
                video_path = local  # 本地文件直接抽帧，不复制
        else:
            # 本地绝对路径
            candidate = Path(src)
            if not candidate.is_file():
                candidate = app_root() / src.lstrip("\\/")
            if not candidate.is_file():
                raise RuntimeError(f"视频文件不存在: {src}")
            video_path = candidate

        # 用 ffmpeg 抽最后一帧
        frame_path = END_FRAME_DIR / f"{shot_id}.jpg"
        cmd = [
            _ffmpeg_exe(), "-y", "-sseof", "-0.1",
            "-i", str(video_path), "-update", "1",
            "-q:v", "2", str(frame_path)
        ]
        subprocess.run(cmd, capture_output=True, timeout=30)

        if frame_path.exists():
            rel = frame_path.relative_to(DATA_DIR)
            return {
                "success": True,
                "frame_url": "/" + str(rel).replace("\\", "/"),
                "shot_id": req.shot_id
            }
        raise RuntimeError("ffmpeg 抽帧失败")
    except FileNotFoundError:
        return {"success": False, "error": "ffmpeg 未安装", "frame_url": ""}
    except Exception as e:
        logger.error("extract_end_frame: %s", e)
        return {"success": False, "error": str(e), "frame_url": ""}


# ============================================================
# 2. 自动抽帧质检
# ============================================================
class QualityCheckReq(BaseModel):
    frame_url: str
    expected_characters: List[str] = []


@router.post("/quality_check")
def quality_check(req: QualityCheckReq):
    """
    用 Agnes 3.0 看抽帧：角色脸对不对、手有没有崩、有没有穿帮
    返回 pass/fail + 原因
    """
    try:
        # 调 Agnes 3.0 看图片
        from adapters.agnes_text_adapter import AgnesTextAdapter
        adapter = AgnesTextAdapter()
        prompt = (
            f"你是短剧质检导演。看这张图，检查：\n"
            f"1. 角色 {req.expected_characters} 出现没有\n"
            f"2. 有没有六指、畸形脸、穿帮\n"
            f"3. 画面是否清晰\n"
            f"只返回 JSON: {{\"pass\": true/false, \"issues\": [\"问题1\"]}}"
        )
        result = adapter.generate(prompt=prompt, image_url=req.frame_url)
        return {"success": True, "result": result}
    except Exception as e:
        return {"success": False, "error": str(e), "result": "未检查"}


# ============================================================
# 3. 字幕烧录
# ============================================================
class BurnSubtitleReq(BaseModel):
    video_url: str
    subtitles: List[dict]  # [{text, start, end}]
    output_name: str = ""


@router.post("/burn_subtitle")
def burn_subtitle(req: BurnSubtitleReq):
    """
    ffmpeg 把字幕烧进视频
    """
    try:
        import requests as rq
        work_dir = DATA_DIR / "subtitle_work"
        work_dir.mkdir(parents=True, exist_ok=True)

        # 下载视频
        video_path = work_dir / "input.mp4"
        if req.video_url.startswith("http") or req.video_url.startswith("/"):
            url = req.video_url if req.video_url.startswith("http") else f"http://127.0.0.1:8001{req.video_url}"
            resp = rq.get(url, timeout=60)
            video_path.write_bytes(resp.content)

        # 生成 SRT
        srt_path = work_dir / "sub.srt"
        lines = []
        for i, sub in enumerate(req.subtitles, 1):
            def fmt(t):
                h = int(t // 3600); m = int((t % 3600) // 60); s = int(t % 60); ms = int((t % 1) * 1000)
                return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"
            lines.append(f"{i}\n{fmt(sub['start'])} --> {fmt(sub['end'])}\n{sub['text']}\n")
        srt_path.write_text("\n".join(lines), encoding="utf-8")

        # 烧录
        out_name = req.output_name or f"burned_{int(__import__('time').time()*1000)}.mp4"
        out_path = DATA_DIR / "composed" / out_name
        out_path.parent.mkdir(parents=True, exist_ok=True)

        cmd = [
            _ffmpeg_exe(), "-y", "-i", str(video_path),
            "-vf", f"subtitles={srt_path}:force_style='FontSize=24,PrimaryColour=&HFFFFFF,OutlineColour=&H000000,BorderStyle=1'",
            "-c:a", "copy", str(out_path)
        ]
        subprocess.run(cmd, capture_output=True, timeout=120)

        if out_path.exists():
            rel = out_path.relative_to(DATA_DIR)
            return {"success": True, "url": "/" + str(rel).replace("\\", "/")}
        raise RuntimeError("ffmpeg 烧录失败")
    except FileNotFoundError:
        return {"success": False, "error": "ffmpeg 未安装"}
    except Exception as e:
        return {"success": False, "error": str(e)}


# ============================================================
# 4. 红果节奏模板（前 3 秒爆点）
# ============================================================
@router.get("/hongguo_template")
def hongguo_template():
    """
    红果短剧标准节奏：前 3 秒必须爆点
    """
    return {
        "name": "红果短剧节奏模板",
        "shots": [
            {"index": 1, "duration": 3, "type": "爆点", "prompt_hint": "开场直接冲突，不要铺垫"},
            {"index": 2, "duration": 5, "type": "建立", "prompt_hint": "交代主角和场景"},
            {"index": 3, "duration": 5, "type": "反转", "prompt_hint": "第一个反转/钩子"},
            {"index": 4, "duration": 5, "type": "升级", "prompt_hint": "矛盾加剧"},
            {"index": 5, "duration": 5, "type": "高潮", "prompt_hint": "本集高潮"},
            {"index": 6, "duration": 3, "type": "钩子", "prompt_hint": "结尾留悬念，引导下集"},
        ],
        "total": 26,
        "rule": "前 3 秒必须有视觉冲击或台词爆点，否则用户划走"
    }


# ============================================================
# 5. A/B 双版本生成
# ============================================================
class ABGenerateReq(BaseModel):
    prompt: str
    first_frame: str = ""
    second_prompt: str = ""  # 可选不同提示词


@router.post("/ab_generate")
def ab_generate(req: ABGenerateReq):
    """
    同一镜头生成 2 个版本，前端挑好的
    """
    try:
        from adapters.agnes_video_adapter import AgnesVideoAdapter
        adapter = AgnesVideoAdapter()

        prompt_b = req.second_prompt or req.prompt
        job_a = adapter.generate(prompt=req.prompt, first_frame=req.first_frame)
        job_b = adapter.generate(prompt=prompt_b, first_frame=req.first_frame)

        return {
            "success": True,
            "version_a": job_a,
            "version_b": job_b,
            "tip": "两个版本都生成完后，挑好的那个用"
        }
    except Exception as e:
        return {"success": False, "error": str(e)}
