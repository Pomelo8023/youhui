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
import ipaddress
import socket
import subprocess
import logging
import tempfile
from pathlib import Path
from typing import Optional, List
from urllib.parse import urlsplit
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

router = APIRouter(prefix="/pipeline", tags=["pipeline"])
logger = logging.getLogger(__name__)

from core.runtime_paths import app_root, writable_dir
from utils.upload_security import is_safe_filename, sanitize_filename
from utils.security import is_public_http_url as _is_public_http_url

BACKEND_DIR = Path(__file__).parent.parent
DATA_DIR = app_root() / "data"
END_FRAME_DIR = writable_dir("data/end_frames")
VIDEO_EXTENSIONS = {".mp4", ".mov", ".webm", ".mkv", ".avi", ".flv"}
MAX_MEDIA_DOWNLOAD = 512 * 1024 * 1024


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


def _local_server_port() -> int:
    try:
        from utils import get_config
        return int(getattr(get_config(), "port", 8001) or 8001)
    except Exception:  # noqa: BLE001
        return 8001


def _download_media(url: str, dest: Path, *, allow_private: bool = False) -> None:
    """流式下载媒体；公网地址每跳重定向都重新校验，防止 30x 跳转到内网。"""
    import requests as rq
    from urllib.parse import urljoin

    current = url
    try:
        for hop in range(6):
            if not allow_private and not _is_public_http_url(current):
                raise RuntimeError("视频地址不安全：只允许公网 http/https 地址")
            with rq.get(current, timeout=60, stream=True, allow_redirects=False) as resp:
                if resp.status_code in (301, 302, 303, 307, 308):
                    headers = getattr(resp, "headers", {}) or {}
                    location = headers.get("Location") or headers.get("location") or ""
                    if not isinstance(location, str) or not location.strip() or hop >= 5:
                        raise RuntimeError("视频地址重定向次数过多或缺少 Location")
                    current = urljoin(current, location.strip())
                    continue
                resp.raise_for_status()
                total = 0
                with open(dest, "wb") as f:
                    for chunk in resp.iter_content(1 << 20):
                        if not chunk:
                            continue
                        total += len(chunk)
                        if total > MAX_MEDIA_DOWNLOAD:
                            raise RuntimeError("远程视频超过 512MB 上限")
                        f.write(chunk)
                return
        raise RuntimeError("视频地址重定向次数过多")
    except Exception:
        try:
            dest.unlink()
        except OSError:
            pass
        raise


def _resolve_local_media(src: str) -> Optional[Path]:
    """解析本机媒体路径：仅允许 data 目录、/generate/file 内部接口或应用目录下的视频文件"""
    raw = (src or "").strip()
    if not raw:
        raise RuntimeError("视频地址为空")
    parsed = urlsplit(raw)

    if raw.startswith("http://") or raw.startswith("https://"):
        return None
    if raw.startswith("/"):
        path_part = parsed.path
        if path_part == "/generate/file":
            return None  # 由调用方走本机内部接口
        if path_part.startswith("/data/"):
            base = DATA_DIR.resolve()
            candidate = (base / path_part[len("/data/"):]).resolve()
            if not candidate.is_relative_to(base) or not candidate.is_file():
                raise RuntimeError("视频文件不存在或路径非法")
            if candidate.suffix.lower() not in VIDEO_EXTENSIONS:
                raise RuntimeError("仅支持视频文件")
            return candidate
        raise RuntimeError("仅支持 /data/ 或 /generate/file 媒体地址")

    # 绝对本地路径：只允许应用目录/数据目录/配置输出目录内
    candidate = Path(raw).resolve()
    allowed_roots = [app_root().resolve(), DATA_DIR.resolve()]
    try:
        from utils import get_config
        out_dir = str(getattr(get_config(), "output_dir", "") or "").strip()
        if out_dir:
            allowed_roots.append(Path(out_dir).resolve())
    except Exception:  # noqa: BLE001
        pass
    if not any(candidate == root or candidate.is_relative_to(root) for root in allowed_roots):
        raise RuntimeError("本地视频路径不在允许目录内")
    if candidate.suffix.lower() not in VIDEO_EXTENSIONS or not candidate.is_file():
        raise RuntimeError("本地视频不存在或格式不支持")
    return candidate


def _resolve_media_source(src: str, dest: Path) -> Path:
    """把 video_url 安全地落到本地文件；返回可直接读取的路径"""
    raw = (src or "").strip()
    if raw.startswith("http://") or raw.startswith("https://"):
        if not _is_public_http_url(raw):
            raise RuntimeError("视频地址不安全：只允许公网 http/https 地址")
        _download_media(raw, dest)
        return dest
    if raw.startswith("/"):
        path_part = urlsplit(raw).path
        if path_part == "/generate/file":
            internal = f"http://127.0.0.1:{_local_server_port()}{raw}"
            _download_media(internal, dest, allow_private=True)
            return dest
    local = _resolve_local_media(raw)
    if local is None:
        raise RuntimeError("视频地址无法解析")
    return local


def _safe_output_name(name: str, default_prefix: str) -> str:
    raw = (name or "").strip()
    if not raw:
        raw = f"{default_prefix}_{int(__import__('time').time() * 1000)}.mp4"
    raw = raw.replace("\\", "/")
    base = raw.rsplit("/", 1)[-1]
    ok, reason = is_safe_filename(base)
    if not ok:
        raise HTTPException(status_code=400, detail=f"输出文件名不安全: {reason}")
    cleaned = sanitize_filename(base)
    if not cleaned.lower().endswith(".mp4"):
        cleaned += ".mp4"
    if ".." in cleaned or "/" in cleaned or "\\" in cleaned:
        raise HTTPException(status_code=400, detail="输出文件名不安全")
    return cleaned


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
        src = (req.video_url or "").strip()
        if not src:
            raise RuntimeError("video_url 为空")

        tmp_dir = writable_dir("data/temp")
        video_path = tmp_dir / f"{shot_id}.mp4"
        video_path = _resolve_media_source(src, video_path)

        # 用 ffmpeg 抽最后一帧（同步路由由 FastAPI 放入线程池执行）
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
        work_dir = DATA_DIR / "subtitle_work"
        work_dir.mkdir(parents=True, exist_ok=True)

        # 下载/解析视频（防 SSRF、路径穿越与超大文件）
        video_path = work_dir / "input.mp4"
        video_path = _resolve_media_source(req.video_url, video_path)

        # 生成 SRT
        srt_path = work_dir / "sub.srt"
        lines = []
        for i, sub in enumerate(req.subtitles, 1):
            def fmt(t):
                h = int(t // 3600); m = int((t % 3600) // 60); s = int(t % 60); ms = int((t % 1) * 1000)
                return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"
            lines.append(f"{i}\n{fmt(sub['start'])} --> {fmt(sub['end'])}\n{sub['text']}\n")
        srt_path.write_text("\n".join(lines), encoding="utf-8")

        # 烧录：输出文件名严格白名单校验，避免 ../ 写出 data 目录
        out_name = _safe_output_name(req.output_name, "burned")
        out_dir = DATA_DIR / "composed"
        out_dir.mkdir(parents=True, exist_ok=True)
        out_path = (out_dir / out_name).resolve()
        if not out_path.is_relative_to(out_dir.resolve()):
            raise HTTPException(status_code=400, detail="非法输出路径")

        cmd = [
            _ffmpeg_exe(), "-y", "-i", str(video_path),
            "-vf", "subtitles=sub.srt:force_style='FontSize=24,PrimaryColour=&HFFFFFF,OutlineColour=&H000000,BorderStyle=1'",
            "-c:a", "copy", str(out_path)
        ]
        subprocess.run(cmd, capture_output=True, timeout=120, cwd=str(work_dir))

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
