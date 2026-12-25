# -*- coding: utf-8 -*-
"""
柚绘 - 视频合成API

两种用法：
1. 同步接口（/compose、/compose-from-shots）：短片段合成，调用方直接等结果
2. 任务接口（/jobs 系列）：长视频合成，提交后立即返回 job_id，
   前端轮询 /jobs/{id} 拿进度，随时可以 /jobs/{id}/cancel 取消

任务模式下取消会真正杀掉 ffmpeg 进程，不会在后台继续烧 CPU。
"""

import logging
import os
from pathlib import Path
from typing import List, Dict, Any, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from core.runtime_paths import app_root, writable_dir
from modules.video_composer.video_composer import (
    get_video_composer,
    ComposeConfig,
    SubtitleItem,
)
from services.compose_jobs import get_compose_job_center, JobState
from utils.ffmpeg_runner import check_disk_space

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/video-compose", tags=["视频合成"])


class ComposeRequest(BaseModel):
    video_paths: List[str] = Field(..., description="视频路径列表")
    output_path: str = Field("", description="输出路径")
    add_subtitles: bool = Field(True, description="是否添加字幕")
    subtitles: List[Dict[str, Any]] = Field(default_factory=list)
    add_bgm: bool = Field(False)
    bgm_path: str = Field("")
    bgm_volume: float = Field(0.3)
    transition: str = Field("none")
    crf: int = Field(23)
    timeout: int = Field(1800, description="超时秒数，0 表示不限")


class ComposeFromShotsRequest(BaseModel):
    shots: List[Dict[str, Any]] = Field(..., description="分镜列表")
    output_path: str = Field("")
    add_subtitles: bool = Field(True)
    add_bgm: bool = Field(False)
    bgm_path: str = Field("")
    timeout: int = Field(1800)


def _build_config(request) -> ComposeConfig:
    return ComposeConfig(
        output_path=request.output_path,
        add_subtitles=request.add_subtitles,
        add_bgm=request.add_bgm,
        bgm_path=request.bgm_path,
        bgm_volume=getattr(request, "bgm_volume", 0.3),
        transition=getattr(request, "transition", "none"),
        crf=getattr(request, "crf", 23),
    )


def _build_subtitles(items: List[Dict[str, Any]]) -> List[SubtitleItem]:
    return [
        SubtitleItem(
            text=s.get("text", ""),
            start=float(s.get("start", 0) or 0),
            end=float(s.get("end", 0) or 0),
            font_size=int(s.get("font_size", 28) or 28),
            position=s.get("position", "bottom"),
        )
        for s in items
    ]


def _precheck(video_paths: List[str], output_path: str) -> Optional[str]:
    """提交前预检：文件是否存在、磁盘是否够。返回错误信息，None 表示通过"""
    existing = [p for p in video_paths if p and os.path.exists(p)]
    if not existing:
        return "没有可用的视频文件（分镜视频可能还没生成，或路径已失效）"
    total_mb = sum(os.path.getsize(p) / (1024 * 1024) for p in existing)
    disk = check_disk_space(output_path or os.path.dirname(existing[0]) or ".", max(2048, total_mb * 1.5))
    if not disk["ok"]:
        return disk["message"]
    return None


# ==================== 云端产物落地 ====================
# 云端（Agnes / 可灵）返回的是 http 地址，FFmpeg 合成只认本地文件。
# 以前直接把 URL 丢给 _precheck，一定会报"路径已失效"，所以先下载到本地缓存。

_BACKEND_ROOT = Path(__file__).resolve().parents[1]
# 打包后要落在 exe 同级，别写进只读的 _internal
_COMPOSE_CACHE_DIR = writable_dir("data/compose_cache")
_VIDEO_EXTS = {".mp4", ".mov", ".webm", ".mkv", ".m4v"}


def _api_base() -> str:
    """本机 API 地址：产物 URL（/generate/file?...）要靠它回到自己身上取文件"""
    env = os.environ.get("POMELO_API_URL")
    if env:
        return env.rstrip("/")
    try:
        from utils import get_config
        port = get_config().port or 8001
    except Exception:
        port = 8001
    return f"http://127.0.0.1:{port}"


_MAX_VIDEO_DOWNLOAD_BYTES = 2 * 1024 * 1024 * 1024  # 远端视频下载上限 2GB，防无限流撑爆磁盘


def _download_video(url: str, timeout: int = 180) -> str:
    """下载远端视频到本地缓存，已下载过则直接复用（限制协议与体积，异常清理 .part）"""
    import hashlib
    from urllib.parse import parse_qs, unquote, urlparse

    parsed = urlparse(url)
    if parsed.scheme.lower() not in ("http", "https"):
        raise ValueError(f"不支持的视频下载协议: {parsed.scheme or 'unknown'}")

    _COMPOSE_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha1(url.encode("utf-8")).hexdigest()[:16]
    suffix = Path(unquote(parsed.path)).suffix.lower()
    if suffix not in _VIDEO_EXTS:
        # /generate/file?filename=xxx.mp4 这种把后缀放在查询串里的
        qs_name = (parse_qs(parsed.query).get("filename") or [""])[0]
        suffix = Path(unquote(qs_name)).suffix.lower()
    if suffix not in _VIDEO_EXTS:
        suffix = ".mp4"
    dest = _COMPOSE_CACHE_DIR / f"{digest}{suffix}"
    if dest.exists() and dest.stat().st_size > 0:
        return str(dest)

    import httpx

    tmp = dest.with_suffix(dest.suffix + ".part")
    try:
        with httpx.stream("GET", url, timeout=timeout, follow_redirects=True) as resp:
            resp.raise_for_status()
            content_length = resp.headers.get("content-length")
            if content_length and int(content_length) > _MAX_VIDEO_DOWNLOAD_BYTES:
                raise ValueError("远端视频超过大小上限（2GB）")
            written = 0
            with open(tmp, "wb") as f:
                for chunk in resp.iter_bytes(256 * 1024):
                    if not chunk:
                        continue
                    written += len(chunk)
                    if written > _MAX_VIDEO_DOWNLOAD_BYTES:
                        raise ValueError("远端视频超过大小上限（2GB）")
                    f.write(chunk)
        tmp.replace(dest)
    except Exception:
        try:
            if tmp.exists():
                tmp.unlink()
        except OSError:
            pass
        raise
    return str(dest)


def _materialize_sources(paths: List[str]) -> List[str]:
    """把 http 地址 / 以 / 开头的静态地址换成可读的本地文件路径"""
    resolved: List[str] = []
    for p in paths:
        if not p:
            resolved.append(p)
            continue
        if isinstance(p, str) and p.startswith(("http://", "https://")):
            try:
                resolved.append(_download_video(p))
            except Exception as e:  # noqa: BLE001 - 下载失败保留原值，让预检给出准确报错
                logger.warning(f"[合成] 云端视频下载失败 {p}: {e}")
                resolved.append(p)
            continue
        if isinstance(p, str) and p.startswith("/") and not os.path.exists(p):
            rel = p.lstrip("/").split("?", 1)[0]
            hit = ""
            for root in (app_root(), _BACKEND_ROOT):
                candidate = root / rel
                if candidate.exists():
                    hit = str(candidate)
                    break
            if hit:
                resolved.append(hit)
                continue
            # 形如 /generate/file?filename=... 的本机接口地址：回自己身上取一次
            try:
                resolved.append(_download_video(_api_base() + p))
                continue
            except Exception as e:  # noqa: BLE001 - 取不到就保留原值，让预检报准确原因
                logger.warning(f"[合成] 本机接口地址取文件失败 {p}: {e}")
                resolved.append(p)
                continue
        resolved.append(p)
    return resolved



# ==================== 状态 ====================

@router.get("/status")
async def get_compose_status():
    """FFmpeg 可用性 + 合成任务概况"""
    composer = get_video_composer()
    ffmpeg_available = composer.check_ffmpeg()
    return {
        "success": True,
        "data": {
            "ffmpeg_available": ffmpeg_available,
            "message": "FFmpeg可用" if ffmpeg_available else "FFmpeg未安装，将生成命令脚本",
            "jobs": get_compose_job_center().stats(),
        },
    }


# ==================== 同步合成（短片段） ====================

@router.post("/compose")
async def compose_videos(request: ComposeRequest):
    try:
        # 解析地址/下载云端产物是同步 IO，放线程里，别卡住事件循环
        video_paths = await run_in_threadpool(_materialize_sources, request.video_paths)
        error = _precheck(video_paths, request.output_path)
        if error:
            raise HTTPException(status_code=400, detail=error)

        composer = get_video_composer()
        result = await run_in_threadpool(
            composer.compose,
            video_paths,
            _build_config(request),
            _build_subtitles(request.subtitles),
            None,
            None,
            request.timeout or None,
        )
        return {"success": result.success, "data": result.to_dict()}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"合成失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/compose-from-shots")
async def compose_from_shots(request: ComposeFromShotsRequest):
    try:
        shots = []
        for s in request.shots:
            item = dict(s)
            src = item.get("video_path") or item.get("resultUrl") or item.get("output_path")
            if src:
                # 云端分镜给的是 URL，先落到本地缓存，composer 内部只认本地文件
                item["video_path"] = await run_in_threadpool(_materialize_sources, [src])
                item["video_path"] = item["video_path"][0]
            shots.append(item)

        error = _precheck([s.get("video_path") for s in shots if s.get("video_path")], request.output_path)
        if error:
            raise HTTPException(status_code=400, detail=error)

        composer = get_video_composer()
        result = await run_in_threadpool(
            composer.compose_from_shots,
            shots=shots,
            output_path=request.output_path,
            add_subtitles=request.add_subtitles,
            add_bgm=request.add_bgm,
            bgm_path=request.bgm_path,
            timeout=request.timeout or None,
        )
        return {"success": result.success, "data": result.to_dict()}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"分镜合成失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


# ==================== 任务式合成（长视频，可取消） ====================

@router.post("/jobs")
async def submit_compose_job(request: ComposeRequest):
    """提交异步合成任务，立即返回 job_id"""
    video_paths = _materialize_sources(request.video_paths)
    error = _precheck(video_paths, request.output_path)
    if error:
        raise HTTPException(status_code=400, detail=error)

    config = _build_config(request)
    subtitles = _build_subtitles(request.subtitles)
    timeout = request.timeout or None
    center = get_compose_job_center()

    def _run(job):
        composer = get_video_composer()

        def _progress(p: float) -> None:
            center.update(job.job_id, progress=p, message=f"合成中 {p:.0f}%")

        job.message = "合成中"
        result = composer.compose(
            video_paths,
            config,
            subtitles,
            cancel_event=job.cancel_event,
            on_progress=_progress,
            timeout=timeout,
        )
        payload = result.to_dict()
        payload["message"] = "合成完成" if result.success else (result.error or "合成失败")
        return payload

    job = center.submit(_run, title="视频合成")
    return {"success": True, "data": job.to_dict()}


@router.get("/jobs")
async def list_compose_jobs(limit: int = 30):
    jobs = get_compose_job_center().list(limit=limit)
    return {"success": True, "data": [j.to_dict() for j in jobs]}


@router.get("/jobs/{job_id}")
async def get_compose_job(job_id: str):
    job = get_compose_job_center().get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="任务不存在或已清理")
    return {"success": True, "data": job.to_dict()}


@router.post("/jobs/{job_id}/cancel")
async def cancel_compose_job(job_id: str):
    center = get_compose_job_center()
    job = center.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="任务不存在或已清理")
    if JobState.is_final(job.state):
        return {"success": False, "message": f"任务已结束（{job.state}）", "data": job.to_dict()}
    center.cancel(job_id)
    return {"success": True, "message": "已发送取消指令，ffmpeg 进程将被终止", "data": job.to_dict()}
