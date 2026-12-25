# -*- coding: utf-8 -*-
"""
柚绘 - 视频合成器
将多个分镜视频按顺序拼接，自动添加字幕、BGM、转场效果，输出成片。
基于FFmpeg，自动检测可用性，不可用时生成命令脚本。
"""
import os
import shutil
import tempfile
import logging
import threading
import time
from pathlib import Path
from typing import List, Dict, Optional, Tuple, Any, Callable
from dataclasses import dataclass, field

from utils.ffmpeg_runner import (
    FFmpegRunner,
    check_disk_space,
    probe_duration,
)

logger = logging.getLogger(__name__)

from core.runtime_paths import writable_dir

BACKEND_DIR = Path(__file__).parent.parent.parent
# 打包后必须落在 exe 同级：写进 _internal 既访问不到、退出还会被删
OUTPUT_DIR = writable_dir("data/composed_videos")


@dataclass
class SubtitleItem:
    """字幕项"""
    text: str
    start: float = 0.0      # 开始时间（秒）
    end: float = 0.0        # 结束时间（秒）
    font_size: int = 24
    font_color: str = "white"
    position: str = "bottom"  # top/middle/bottom


@dataclass
class ComposeConfig:
    """合成配置"""
    output_path: str = ""
    resolution: str = "1280x720"
    fps: int = 24
    transition: str = "none"       # none/fade/dissolve
    transition_duration: float = 0.3
    add_subtitles: bool = True
    subtitle_font_size: int = 28
    subtitle_position: str = "bottom"
    add_bgm: bool = False
    bgm_path: str = ""
    bgm_volume: float = 0.3
    video_codec: str = "libx264"
    audio_codec: str = "aac"
    crf: int = 23                  # 画质 0-51，越小越好


@dataclass
class ComposeResult:
    """合成结果"""
    success: bool
    output_path: str = ""
    duration: float = 0.0
    size_mb: float = 0.0
    command_script: str = ""       # 生成的FFmpeg命令（ffmpeg不可用时）
    error: str = ""
    warnings: List[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        # 成片在 data/composed_videos 下时，给一个 /data 静态地址，前端才播得了
        url = ""
        try:
            rel = Path(self.output_path).resolve().relative_to(OUTPUT_DIR.resolve())
            url = "/data/composed_videos/" + str(rel).replace("\\", "/")
        except (ValueError, OSError):
            url = ""
        return {
            "success": self.success,
            "output_path": self.output_path,
            "url": url,
            "duration": self.duration,
            "size_mb": round(self.size_mb, 2),
            "command_script": self.command_script,
            "error": self.error,
            "warnings": self.warnings,
        }


class VideoComposer:
    """视频合成器"""

    def __init__(self, ffmpeg_path: str = "ffmpeg", timeout: int = 1800):
        self.ffmpeg_path = ffmpeg_path
        self.default_timeout = timeout
        self._runner = FFmpegRunner(ffmpeg_path)
        self._ffmpeg_available = None

    def check_ffmpeg(self) -> bool:
        """检查FFmpeg是否可用"""
        if self._ffmpeg_available is not None:
            return self._ffmpeg_available
        version = self._runner.version()
        self._ffmpeg_available = bool(version)
        if version:
            logger.info(f"FFmpeg可用: {version}")
        else:
            logger.warning("FFmpeg不可用，将生成命令脚本")
        return self._ffmpeg_available

    def _run_ffmpeg(
        self,
        cmd: List[str],
        timeout: Optional[int] = None,
        cancel_event: Optional[threading.Event] = None,
        on_progress: Optional[Callable[[float], None]] = None,
        total_duration: Optional[float] = None,
    ) -> Tuple[bool, str]:
        """
        运行FFmpeg命令（可取消 / 可超时 / 可汇报进度）。

        返回 (成功与否, 错误信息)。取消与超时都会真正杀掉 ffmpeg 进程，
        不会留下后台进程继续占用 CPU 和磁盘。
        """
        result = self._runner.run(
            cmd,
            timeout=timeout or self.default_timeout,
            cancel_event=cancel_event,
            on_progress=on_progress,
            total_duration=total_duration,
        )
        if result.cancelled:
            return False, "已取消"
        if result.timed_out:
            return False, f"FFmpeg执行超时（超过 {timeout or self.default_timeout} 秒）"
        return result.success, "" if result.success else (result.stderr_tail or "FFmpeg执行失败")

    def _get_video_duration(self, video_path: str) -> float:
        """获取视频时长（秒），使用与 ffmpeg 同目录的 ffprobe"""
        return probe_duration(video_path, self._runner.ffprobe_path)

    def _supports_drawtext(self) -> bool:
        """当前 FFmpeg 是否带 drawtext 滤镜（不带就跳过字幕，别让整个合成失败）"""
        if getattr(self, "_drawtext_ok", None) is None:
            self._drawtext_ok = "drawtext" in set(self._runner.filters())
        return bool(self._drawtext_ok)

    def _font_file(self) -> str:
        """
        drawtext 找不到字体时会静默失败（fontconfig 缺配置），必须显式给字体文件。
        中文字幕优先用系统里的雅黑/黑体。
        """
        candidates = [
            os.environ.get("YOUHUI_FONT_FILE", ""),
            r"C:\Windows\Fonts\msyh.ttc",
            r"C:\Windows\Fonts\msyhbd.ttc",
            r"C:\Windows\Fonts\simhei.ttf",
            "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        ]
        for path in candidates:
            if path and os.path.exists(path):
                return path
        return ""

    def _build_subtitle_filter(self, subtitles: List[SubtitleItem], config: ComposeConfig) -> str:
        """构建字幕滤镜（drawtext）"""
        if not subtitles:
            return ""

        # Windows 路径里的盘符冒号要转义成 C\:/...
        font_path = self._font_file().replace("\\", "/").replace(":", "\\:")
        font_part = f":fontfile='{font_path}'" if font_path else ""

        filters = []
        for sub in subtitles:
            # 转义特殊字符
            text = sub.text.replace("'", "'\\''").replace(":", "\\:").replace(",", "\\,")
            y_pos = {
                "top": "h*0.1",
                "middle": "h/2",
                "bottom": "h*0.85",
            }.get(sub.position or config.subtitle_position, "h*0.85")

            drawtext = (
                f"drawtext=text='{text}'"
                f"{font_part}"
                f":fontsize={sub.font_size or config.subtitle_font_size}"
                f":fontcolor={sub.font_color}"
                f":x=(w-text_w)/2:y={y_pos}"
                f":borderw=2:bordercolor=black@0.7"
                f":enable='between(t,{sub.start},{sub.end})'"
            )
            filters.append(drawtext)

        return ",".join(filters)

    def _generate_command_script(
        self,
        video_paths: List[str],
        config: ComposeConfig,
        subtitles: List[SubtitleItem],
    ) -> str:
        """生成FFmpeg命令脚本（ffmpeg不可用时供用户手动运行）"""
        lines = ["@echo off", "chcp 65001 >nul", ""]
        lines.append("REM 柚绘视频合成命令脚本")
        lines.append(f"REM 输入: {len(video_paths)}个视频")
        lines.append("")

        # 生成文件列表
        list_file = os.path.join(tempfile.gettempdir(), "pomelo_concat_list.txt")
        lines.append(f"REM 1. 创建视频列表文件: {list_file}")
        for p in video_paths:
            lines.append(f"echo file '{p}' >> \"{list_file}\"")
        lines.append("")

        # 拼接命令
        output = config.output_path or os.path.join(str(OUTPUT_DIR), "output.mp4")
        cmd = [
            self.ffmpeg_path, "-y",
            "-f", "concat", "-safe", "0",
            "-i", f"\"{list_file}\"",
        ]

        # 字幕
        if config.add_subtitles and subtitles:
            sub_filter = self._build_subtitle_filter(subtitles, config)
            cmd.extend(["-vf", f"\"{sub_filter}\""])

        # BGM
        if config.add_bgm and config.bgm_path and os.path.exists(config.bgm_path):
            cmd.extend(["-i", f"\"{config.bgm_path}\""])
            cmd.extend(["-filter_complex", f"\"[0:a][1:a]amix=inputs=2:duration=first:dropout_transition=0,volume={config.bgm_volume}\""])

        # 编码参数
        cmd.extend([
            "-c:v", config.video_codec,
            "-crf", str(config.crf),
            "-c:a", config.audio_codec,
            "-shortest",
            f"\"{output}\"",
        ])

        lines.append("REM 2. 执行合成")
        lines.append(" ".join(cmd))
        lines.append("")
        lines.append("echo.")
        lines.append("echo 合成完成: " + output)
        lines.append("pause")

        return "\n".join(lines)

    def compose(
        self,
        video_paths: List[str],
        config: Optional[ComposeConfig] = None,
        subtitles: Optional[List[SubtitleItem]] = None,
        cancel_event: Optional[threading.Event] = None,
        on_progress: Optional[Callable[[float], None]] = None,
        timeout: Optional[int] = None,
    ) -> ComposeResult:
        """
        合成视频。

        Args:
            video_paths: 分镜视频路径列表（按顺序）
            config: 合成配置
            subtitles: 字幕列表
            cancel_event: 取消信号，置位后立即杀掉 ffmpeg
            on_progress: 进度回调（0-100）
            timeout: 超时秒数，默认 1800

        Returns:
            ComposeResult
        """
        config = config or ComposeConfig()
        subtitles = subtitles or []
        result = ComposeResult(success=False)

        def _cancelled() -> bool:
            return cancel_event is not None and cancel_event.is_set()

        if _cancelled():
            result.error = "已取消"
            return result

        # 验证输入：区分"路径不存在"和"文件损坏"
        valid_videos = []
        missing = []
        for p in video_paths:
            if not p:
                continue
            if os.path.exists(p):
                valid_videos.append(p)
            else:
                missing.append(p)
        if missing:
            result.warnings.append(f"{len(missing)} 个视频文件不存在，已跳过")
            for m in missing[:5]:
                logger.warning(f"[compose] 视频不存在: {m}")
        if not valid_videos:
            result.error = "没有有效的视频文件（请检查分镜视频是否已生成）"
            return result

        if len(valid_videos) == 1:
            output = config.output_path
            if not output:
                os.makedirs(str(OUTPUT_DIR), exist_ok=True)
                output = os.path.join(str(OUTPUT_DIR), f"成片_{int(time.time())}.mp4")
            os.makedirs(os.path.dirname(output) or ".", exist_ok=True)
            disk = check_disk_space(output, need_mb=max(50, os.path.getsize(valid_videos[0]) / 1024 / 1024 * 1.2))
            if not disk["ok"]:
                result.error = disk["message"]
                return result
            shutil.copy2(valid_videos[0], output)
            result.success = True
            result.output_path = output
            result.duration = self._get_video_duration(output)
            result.size_mb = os.path.getsize(output) / (1024 * 1024)
            if on_progress:
                on_progress(100.0)
            return result

        # 设置输出路径
        if not config.output_path:
            os.makedirs(str(OUTPUT_DIR), exist_ok=True)
            config.output_path = os.path.join(str(OUTPUT_DIR), f"成片_{int(time.time())}.mp4")
        os.makedirs(os.path.dirname(config.output_path) or ".", exist_ok=True)

        # 磁盘空间预检：按输入总大小的 1.5 倍估算，低于 2GB 余量直接拦
        total_input_mb = sum(
            os.path.getsize(p) / (1024 * 1024) for p in valid_videos if os.path.exists(p)
        )
        disk = check_disk_space(config.output_path, need_mb=max(2048, total_input_mb * 1.5))
        if not disk["ok"]:
            result.error = disk["message"]
            return result

        # 检查FFmpeg
        if not self.check_ffmpeg():
            result.warnings.append("FFmpeg未安装，已生成命令脚本，请手动运行")
            result.command_script = self._generate_command_script(valid_videos, config, subtitles)
            # 保存脚本（统一放临时目录，不污染输出目录）
            script_path = config.output_path.replace(".mp4", "_合成命令.bat")
            with open(script_path, "w", encoding="utf-8") as f:
                f.write(result.command_script)
            result.output_path = script_path
            result.success = True  # 脚本生成成功
            return result

        # 计算总时长，用于进度换算
        total_duration = 0.0
        for p in valid_videos:
            total_duration += self._get_video_duration(p)

        # 创建文件列表（临时目录，结束后必删）
        list_file = tempfile.NamedTemporaryFile(
            mode="w", suffix=".txt", delete=False, encoding="utf-8"
        )
        for path in valid_videos:
            safe_path = path.replace("'", "'\\''")
            list_file.write(f"file '{safe_path}'\n")
        list_file.close()

        partial_output = config.output_path + ".part.mp4"

        try:
            # 构建命令
            cmd = [
                self.ffmpeg_path, "-y",
                "-f", "concat", "-safe", "0",
                "-i", list_file.name,
            ]

            # 字幕滤镜
            vf_filters = []
            if config.add_subtitles and subtitles:
                if not self._supports_drawtext():
                    result.warnings.append("当前 FFmpeg 缺少 drawtext 滤镜，本次已跳过字幕烧录")
                    logger.warning("[compose] FFmpeg 无 drawtext 滤镜，跳过字幕")
                else:
                    sub_filter = self._build_subtitle_filter(subtitles, config)
                    if sub_filter:
                        vf_filters.append(sub_filter)

            if vf_filters:
                cmd.extend(["-vf", ",".join(vf_filters)])

            # BGM
            if config.add_bgm and config.bgm_path and os.path.exists(config.bgm_path):
                cmd.extend(["-i", config.bgm_path])
                cmd.extend([
                    "-filter_complex",
                    f"[0:a][1:a]amix=inputs=2:duration=first:dropout_transition=0,volume={config.bgm_volume}"
                ])

            # 编码参数：先写 .part 再改名，避免失败留下半截成片被当成成品
            cmd.extend([
                "-c:v", config.video_codec,
                "-crf", str(config.crf),
                "-c:a", config.audio_codec,
                "-shortest",
                "-progress", "pipe:2",
                partial_output,
            ])

            logger.info(f"开始合成: {len(valid_videos)}个视频 -> {config.output_path}")
            success, error = self._run_ffmpeg(
                cmd,
                timeout=timeout,
                cancel_event=cancel_event,
                on_progress=on_progress,
                total_duration=total_duration,
            )

            if success and os.path.exists(partial_output):
                os.replace(partial_output, config.output_path)
                result.success = True
                result.output_path = config.output_path
                result.duration = self._get_video_duration(config.output_path)
                result.size_mb = os.path.getsize(config.output_path) / (1024 * 1024)
                logger.info(f"合成完成: {result.duration:.1f}秒, {result.size_mb:.1f}MB")
            else:
                result.error = error or "合成失败"
                if _cancelled():
                    result.error = "已取消"
                else:
                    result.warnings.append("合成失败，已生成命令脚本供手动运行")
                    result.command_script = self._generate_command_script(
                        valid_videos, config, subtitles
                    )

        finally:
            # 无论成功失败，临时文件一律清理
            try:
                os.unlink(list_file.name)
            except OSError:
                pass
            if os.path.exists(partial_output):
                try:
                    os.unlink(partial_output)
                except OSError:
                    pass

        return result

    def compose_from_shots(
        self,
        shots: List[Dict[str, Any]],
        output_path: str = "",
        add_subtitles: bool = True,
        add_bgm: bool = False,
        bgm_path: str = "",
        cancel_event: Optional[threading.Event] = None,
        on_progress: Optional[Callable[[float], None]] = None,
        timeout: Optional[int] = None,
    ) -> ComposeResult:
        """
        从分镜数据合成视频。

        Args:
            shots: 分镜列表（含video_path/dialogue/duration）
            output_path: 输出路径
            add_subtitles: 是否添加字幕
            add_bgm: 是否添加BGM
            bgm_path: BGM文件路径
        """
        video_paths = []
        subtitles = []
        current_time = 0.0

        for shot in shots:
            video_path = shot.get("video_path") or shot.get("resultUrl") or shot.get("output_path")
            if video_path and os.path.exists(video_path):
                video_paths.append(video_path)
                duration = shot.get("duration") or self._get_video_duration(video_path) or 5.0

                # 生成字幕
                dialogue = shot.get("dialogue") or shot.get("subtitle") or ""
                if add_subtitles and dialogue:
                    subtitles.append(SubtitleItem(
                        text=dialogue,
                        start=current_time + 0.2,
                        end=current_time + duration - 0.2,
                        font_size=28,
                        position="bottom",
                    ))

                current_time += duration

        config = ComposeConfig(
            output_path=output_path,
            add_subtitles=add_subtitles,
            add_bgm=add_bgm,
            bgm_path=bgm_path,
        )

        return self.compose(
            video_paths,
            config,
            subtitles,
            cancel_event=cancel_event,
            on_progress=on_progress,
            timeout=timeout,
        )


# 全局单例
_composer: Optional[VideoComposer] = None


def get_video_composer() -> VideoComposer:
    global _composer
    if _composer is None:
        _composer = VideoComposer()
    return _composer
