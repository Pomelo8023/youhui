# -*- coding: utf-8 -*-
"""
柚绘 - FFmpeg 受控执行器

解决的问题：
1. 长视频合成时无法取消 —— 用户点取消后 ffmpeg 仍在后台烧 CPU/磁盘
2. 没有超时分级 —— "慢" 和 "卡死" 无法区分
3. 没有进度 —— 合成过程对前端完全不透明
4. 磁盘空间不足要跑到一半才失败
5. 失败原因全丢 —— 只留最后 500 字节，看不出是哪一步炸的

对外提供：
    FFmpegRunner(ffmpeg_path).run(cmd, timeout, cancel_event, on_progress)
    probe_duration(path, ffprobe_path)
    check_disk_space(path, need_mb)
    FFmpegNotFound / FFmpegTimeout / FFmpegCancelled / FFmpegFailed
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, List, Optional

from utils.logger import get_logger

logger = get_logger("utils.ffmpeg_runner")

# Windows 下不弹黑框
_CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0

_TIME_RE = re.compile(r"time=(\d+):(\d+):(\d+\.?\d*)")
_DURATION_RE = re.compile(r"Duration:\s*(\d+):(\d+):(\d+\.?\d*)")
_ERR_KEEP = 8000  # 保留 stderr 尾部字节数，够看清失败原因


class FFmpegError(RuntimeError):
    """FFmpeg 执行异常基类"""


class FFmpegNotFound(FFmpegError):
    """找不到 ffmpeg 可执行文件"""


class FFmpegTimeout(FFmpegError):
    """执行超时"""


class FFmpegCancelled(FFmpegError):
    """被用户取消"""


class FFmpegFailed(FFmpegError):
    """ffmpeg 返回非 0 退出码"""


@dataclass
class RunResult:
    success: bool
    returncode: int = 0
    stderr_tail: str = ""
    elapsed: float = 0.0
    cancelled: bool = False
    timed_out: bool = False
    progress: float = 0.0
    warnings: List[str] = field(default_factory=list)


def _hms_to_sec(h: str, m: str, s: str) -> float:
    try:
        return int(h) * 3600 + int(m) * 60 + float(s)
    except (TypeError, ValueError):
        return 0.0


def probe_duration(path: str, ffprobe_path: str = "ffprobe") -> float:
    """读取媒体时长（秒），失败返回 0"""
    try:
        result = subprocess.run(
            [ffprobe_path, "-v", "quiet", "-print_format", "json", "-show_format", path],
            capture_output=True, text=True, timeout=15,
            creationflags=_CREATE_NO_WINDOW,
        )
        if result.returncode == 0:
            import json
            data = json.loads(result.stdout or "{}")
            return float((data.get("format") or {}).get("duration") or 0)
    except Exception as e:  # noqa: BLE001 - 探测失败不应中断主流程
        logger.debug(f"[ffprobe] 读取时长失败 {path}: {e}")
    return 0.0


def check_disk_space(path: str, need_mb: float = 0) -> dict:
    """检查目标目录所在磁盘剩余空间"""
    target = Path(path or ".")
    # 找最近的已存在父目录，避免目录还没创建时报错
    while not target.exists() and target != target.parent:
        target = target.parent
    try:
        usage = shutil.disk_usage(str(target))
    except OSError as e:
        return {"ok": True, "free_mb": -1, "message": f"无法读取磁盘信息: {e}"}

    free_mb = usage.free / (1024 * 1024)
    ok = free_mb >= max(need_mb, 0)
    return {
        "ok": ok,
        "free_mb": round(free_mb, 1),
        "total_mb": round(usage.total / (1024 * 1024), 1),
        "need_mb": round(need_mb, 1),
        "message": "磁盘空间充足" if ok else f"磁盘空间不足：剩余 {free_mb:.0f}MB，预计需要 {need_mb:.0f}MB",
    }


class FFmpegRunner:
    """以可控方式执行 ffmpeg 命令"""

    def __init__(self, ffmpeg_path: str = "ffmpeg", ffprobe_path: Optional[str] = None):
        self.ffmpeg_path = ffmpeg_path
        ffprobe = ffprobe_path
        if not ffprobe and ffmpeg_path and ffmpeg_path not in ("ffmpeg",):
            candidate = Path(ffmpeg_path).with_name(
                "ffprobe.exe" if os.name == "nt" else "ffprobe"
            )
            if candidate.exists():
                ffprobe = str(candidate)
        self.ffprobe_path = ffprobe or "ffprobe"

    # ---------------- 环境检测 ----------------
    def version(self) -> Optional[str]:
        """返回 ffmpeg 版本首行，不可用返回 None"""
        try:
            out = subprocess.run(
                [self.ffmpeg_path, "-version"],
                capture_output=True, text=True, timeout=15,
                creationflags=_CREATE_NO_WINDOW,
            )
            if out.returncode == 0:
                first = (out.stdout or "").splitlines()
                return first[0].strip() if first else "unknown"
        except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
            return None
        return None

    def encoders(self) -> List[str]:
        """列出可用编码器（用于判断 h264/hevc/字幕烧录是否支持）"""
        try:
            out = subprocess.run(
                [self.ffmpeg_path, "-hide_banner", "-encoders"],
                capture_output=True, text=True, timeout=20,
                creationflags=_CREATE_NO_WINDOW,
            )
            if out.returncode != 0:
                return []
            names = []
            for line in (out.stdout or "").splitlines():
                parts = line.split()
                if len(parts) >= 2 and len(parts[0]) == 6:
                    names.append(parts[1])
            return names
        except Exception:  # noqa: BLE001
            return []

    def filters(self) -> List[str]:
        """列出可用滤镜（判断 drawtext / subtitles 是否可烧录字幕）"""
        try:
            out = subprocess.run(
                [self.ffmpeg_path, "-hide_banner", "-filters"],
                capture_output=True, text=True, timeout=20,
                creationflags=_CREATE_NO_WINDOW,
            )
            if out.returncode != 0:
                return []
            names = []
            for line in (out.stdout or "").splitlines():
                parts = line.split()
                # 形如 " T. drawtext  V->V  ..."：首列是标志位（可能只有 1~3 个字符）
                if len(parts) >= 2 and all(ch in "TSVN.|" for ch in parts[0]):
                    names.append(parts[1])
            return names
        except Exception:  # noqa: BLE001
            return []

    # ---------------- 受控执行 ----------------
    def run(
        self,
        cmd: List[str],
        timeout: Optional[int] = 600,
        cancel_event: Optional[threading.Event] = None,
        on_progress: Optional[Callable[[float], None]] = None,
        total_duration: Optional[float] = None,
    ) -> RunResult:
        """
        执行命令，支持取消、超时、进度回调。

        cmd 的第一个元素通常就是 ffmpeg 路径，这里会替换成 self.ffmpeg_path，
        避免调用方传错路径。
        """
        if not cmd:
            raise FFmpegFailed("空命令")
        full_cmd = [self.ffmpeg_path] + [str(c) for c in cmd[1:]]
        started = time.time()
        tail: List[str] = []
        result = RunResult(success=False)

        try:
            proc = subprocess.Popen(
                full_cmd,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
                creationflags=_CREATE_NO_WINDOW,
            )
        except FileNotFoundError as e:
            raise FFmpegNotFound(f"找不到 FFmpeg：{self.ffmpeg_path}") from e
        except OSError as e:
            raise FFmpegNotFound(f"FFmpeg 无法启动：{e}") from e

        def _reader():
            assert proc.stderr is not None
            for line in proc.stderr:
                tail.append(line)
                if len(tail) > 400:
                    del tail[:100]
                m = _TIME_RE.search(line)
                if m and total_duration and total_duration > 0 and on_progress:
                    done = _hms_to_sec(*m.groups())
                    try:
                        on_progress(max(0.0, min(99.0, done / total_duration * 100)))
                    except Exception:  # noqa: BLE001
                        pass

        reader = threading.Thread(target=_reader, daemon=True)
        reader.start()

        killed_reason = ""
        try:
            while True:
                if cancel_event is not None and cancel_event.is_set():
                    killed_reason = "cancelled"
                    self._kill(proc)
                    break
                if timeout and timeout > 0 and (time.time() - started) > timeout:
                    killed_reason = "timeout"
                    self._kill(proc)
                    break
                if proc.poll() is not None:
                    break
                time.sleep(0.25)
        finally:
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self._kill(proc)
            reader.join(timeout=3)

        result.elapsed = round(time.time() - started, 2)
        result.returncode = proc.returncode if proc.returncode is not None else -1
        result.stderr_tail = "".join(tail)[-_ERR_KEEP:]

        if killed_reason == "cancelled":
            result.cancelled = True
            result.success = False
            logger.info(f"[ffmpeg] 任务被取消（已运行 {result.elapsed}s）")
            return result
        if killed_reason == "timeout":
            result.timed_out = True
            result.success = False
            logger.warning(f"[ffmpeg] 执行超时（{timeout}s），已终止进程")
            return result

        result.success = result.returncode == 0
        if result.success:
            result.progress = 100.0
        return result

    @staticmethod
    def _kill(proc: subprocess.Popen) -> None:
        """终止进程（含子进程）"""
        try:
            if proc.poll() is not None:
                return
            if os.name == "nt":
                subprocess.run(
                    ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                    capture_output=True, creationflags=_CREATE_NO_WINDOW,
                )
            else:
                proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
        except Exception as e:  # noqa: BLE001
            logger.warning(f"[ffmpeg] 终止进程失败: {e}")


_runner: Optional[FFmpegRunner] = None


def get_ffmpeg_runner() -> FFmpegRunner:
    global _runner
    if _runner is None:
        from utils import get_config
        cfg = get_config()
        configured = os.getenv("POMELO_FFMPEG_PATH") or getattr(cfg, "ffmpeg_path", "") or "ffmpeg"
        _runner = FFmpegRunner(configured)
    return _runner


def reset_ffmpeg_runner() -> None:
    """配置变更后重置单例"""
    global _runner
    _runner = None
