# -*- coding: utf-8 -*-
"""
P1-1: 增强视频合成器

比ComfyUI默认VideoCombine强的FFmpeg输出节点：
- 自动编码参数选择（根据分辨率/帧率/平台）
- 多音轨混合
- 字幕烧录
- 开头噪声裁剪
- 预览图生成
- 元数据写入
"""

import os
import json
import logging
import subprocess
from dataclasses import dataclass, field
from typing import List, Dict, Optional, Tuple

logger = logging.getLogger(__name__)


# ============================================================
# 编码预设
# ============================================================

ENCODING_PRESETS = {
    "web": {
        "name": "网络分享",
        "video_codec": "libx264",
        "audio_codec": "aac",
        "video_bitrate": "5M",
        "audio_bitrate": "192k",
        "crf": 23,
        "preset": "medium",
        "pixel_format": "yuv420p",
        "max_width": 1920,
        "description": "适合微信/抖音/B站等平台分享",
    },
    "high_quality": {
        "name": "高质量",
        "video_codec": "libx264",
        "audio_codec": "aac",
        "video_bitrate": "15M",
        "audio_bitrate": "320k",
        "crf": 18,
        "preset": "slow",
        "pixel_format": "yuv420p",
        "max_width": 3840,
        "description": "适合最终成片/存档",
    },
    "proxy": {
        "name": "代理预览",
        "video_codec": "libx264",
        "audio_codec": "aac",
        "video_bitrate": "1M",
        "audio_bitrate": "128k",
        "crf": 28,
        "preset": "ultrafast",
        "pixel_format": "yuv420p",
        "max_width": 854,
        "description": "快速预览，文件小",
    },
    "lossless": {
        "name": "无损",
        "video_codec": "libx264",
        "audio_codec": "pcm_s16le",
        "video_bitrate": None,
        "audio_bitrate": None,
        "crf": 0,
        "preset": "veryslow",
        "pixel_format": "yuv420p",
        "max_width": 4096,
        "description": "无损存档，文件大",
    },
    "hevc": {
        "name": "HEVC高效",
        "video_codec": "libx265",
        "audio_codec": "aac",
        "video_bitrate": "3M",
        "audio_bitrate": "192k",
        "crf": 25,
        "preset": "medium",
        "pixel_format": "yuv420p",
        "max_width": 3840,
        "description": "H.265编码，文件小40%",
    },
}


# ============================================================
# 数据结构
# ============================================================

@dataclass
class VideoClip:
    """视频片段"""
    path: str
    start_time: float = 0.0  # 裁剪开始
    duration: Optional[float] = None  # 裁剪时长
    volume: float = 1.0  # 音量


@dataclass
class AudioTrack:
    """音轨"""
    path: str
    volume: float = 1.0
    delay: float = 0.0  # 延迟秒数
    loop: bool = False


@dataclass
class SubtitleConfig:
    """字幕配置"""
    path: str = ""
    font_size: int = 24
    font_color: str = "white"
    outline_color: str = "black"
    outline_width: int = 2
    position: str = "bottom"  # bottom / top / middle


@dataclass
class CombineConfig:
    """合成配置"""
    output_path: str
    clips: List[VideoClip] = field(default_factory=list)
    audio_tracks: List[AudioTrack] = field(default_factory=list)
    subtitle: Optional[SubtitleConfig] = None
    encoding_preset: str = "web"
    fps: int = 24
    resolution: Optional[Tuple[int, int]] = None  # (width, height)，None则保持原分辨率
    trim_lead_noise: float = 0.0  # 裁剪开头秒数
    generate_thumbnail: bool = True
    thumbnail_time: float = 1.0  # 缩略图截取时间
    metadata: Dict[str, str] = field(default_factory=dict)


@dataclass
class CombineResult:
    """合成结果"""
    success: bool
    output_path: str = ""
    thumbnail_path: str = ""
    duration: float = 0.0
    file_size: int = 0
    error: str = ""
    command: str = ""


# ============================================================
# FFmpeg命令构建
# ============================================================

def build_combine_command(config: CombineConfig) -> str:
    """构建FFmpeg合成命令"""
    preset = ENCODING_PRESETS.get(config.encoding_preset, ENCODING_PRESETS["web"])
    parts = ["ffmpeg", "-y"]

    # 输入视频片段
    for clip in config.clips:
        if clip.start_time > 0:
            parts.append(f"-ss {clip.start_time}")
        if clip.duration:
            parts.append(f"-t {clip.duration}")
        parts.append(f'-i "{clip.path}"')

    # 输入音轨
    for track in config.audio_tracks:
        if track.delay > 0:
            parts.append(f"-itsoffset {track.delay}")
        if track.loop:
            parts.append("-stream_loop -1")
        parts.append(f'-i "{track.path}"')

    # 裁剪开头噪声
    if config.trim_lead_noise > 0:
        parts.append(f"-ss {config.trim_lead_noise}")

    # 视频滤镜
    vf_parts = []

    # 分辨率缩放
    if config.resolution:
        w, h = config.resolution
        vf_parts.append(f"scale={w}:{h}:force_original_aspect_ratio=decrease")
        vf_parts.append(f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2")

    # 帧率
    vf_parts.append(f"fps={config.fps}")

    # 字幕
    if config.subtitle and config.subtitle.path and os.path.exists(config.subtitle.path):
        sub = config.subtitle
        sub_path = config.subtitle.path.replace("\\", "/").replace(":", "\\:")
        vf_parts.append(
            f"subtitles={sub_path}:force_style='"
            f"FontSize={sub.font_size},"
            f"PrimaryColour=&H{_color_to_hex(sub.font_color)}&,"
            f"OutlineColour=&H{_color_to_hex(sub.outline_color)}&,"
            f"Outline={sub.outline_width},"
            f"Alignment={_position_to_alignment(sub.position)}'"
        )

    if vf_parts:
        parts.append(f'-vf "{",".join(vf_parts)}"')

    # 音频混合
    if config.audio_tracks:
        audio_inputs = len(config.clips) + len(config.audio_tracks)
        # 混合所有音轨
        mix_parts = []
        for i in range(len(config.clips)):
            vol = config.clips[i].volume if i < len(config.clips) else 1.0
            mix_parts.append(f"[{i}:a]volume={vol}")
        for j, track in enumerate(config.audio_tracks):
            idx = len(config.clips) + j
            mix_parts.append(f"[{idx}:a]volume={track.volume}")
        if mix_parts:
            amix = "".join(mix_parts) + f"amix=inputs={len(mix_parts)}:normalize=0[aout]"
            parts.append(f'-filter_complex "{amix}"')
            parts.append("-map [aout]")
        else:
            parts.append("-map 0:a?")
    else:
        parts.append("-map 0:a?")

    # 视频映射
    parts.append("-map 0:v:0")

    # 编码参数
    parts.append(f"-c:v {preset['video_codec']}")
    parts.append(f"-preset {preset['preset']}")
    parts.append(f"-crf {preset['crf']}")
    if preset["video_bitrate"]:
        parts.append(f"-b:v {preset['video_bitrate']}")
    parts.append(f"-c:a {preset['audio_codec']}")
    if preset["audio_bitrate"]:
        parts.append(f"-b:a {preset['audio_bitrate']}")
    parts.append(f"-pix_fmt {preset['pixel_format']}")

    # 元数据
    for key, value in config.metadata.items():
        parts.append(f'-metadata {key}="{value}"')

    # 输出
    parts.append(f'"{config.output_path}"')

    return " ".join(parts)


def build_thumbnail_command(video_path: str, output_path: str, time_sec: float = 1.0) -> str:
    """构建缩略图生成命令"""
    return f'ffmpeg -y -ss {time_sec} -i "{video_path}" -vframes 1 -q:v 2 "{output_path}"'


def build_concat_command(clips: List[VideoClip], output_path: str, list_file: str) -> str:
    """构建concat命令（无重编码快速拼接）"""
    with open(list_file, "w", encoding="utf-8") as f:
        for clip in clips:
            f.write(f"file '{clip.path}'\n")
    return f'ffmpeg -y -f concat -safe 0 -i "{list_file}" -c copy "{output_path}"'


# ============================================================
# 执行合成
# ============================================================

def execute_combine(config: CombineConfig, ffmpeg_path: str = "ffmpeg") -> CombineResult:
    """执行视频合成"""
    result = CombineResult(success=False, output_path=config.output_path)

    if not config.clips:
        result.error = "没有视频片段"
        return result

    # 确保输出目录存在
    os.makedirs(os.path.dirname(config.output_path) or ".", exist_ok=True)

    # 单片段直接转码，多片段先concat再处理
    if len(config.clips) == 1 and not config.audio_tracks and not config.subtitle:
        # 简单转码
        cmd = build_simple_transcode(config, ffmpeg_path)
    else:
        cmd = build_combine_command(config)

    result.command = cmd

    try:
        import shlex
        cmd_list = shlex.split(cmd)
        proc = subprocess.run(
            cmd_list,
            capture_output=True, text=True,
            timeout=300,
        )
        if proc.returncode != 0:
            result.error = proc.stderr[-500:] if proc.stderr else "未知错误"
            return result

        result.success = True
        if os.path.exists(config.output_path):
            result.file_size = os.path.getsize(config.output_path)

        # 生成缩略图
        if config.generate_thumbnail and result.success:
            thumb_path = os.path.splitext(config.output_path)[0] + "_thumb.jpg"
            thumb_cmd = build_thumbnail_command(config.output_path, thumb_path, config.thumbnail_time)
            try:
                import shlex
                subprocess.run(shlex.split(thumb_cmd), capture_output=True, timeout=30)
                if os.path.exists(thumb_path):
                    result.thumbnail_path = thumb_path
            except Exception as e:
                logger.warning(f"缩略图生成失败: {e}")

    except subprocess.TimeoutExpired:
        result.error = "合成超时（>300秒）"
    except Exception as e:
        result.error = str(e)

    return result


def build_simple_transcode(config: CombineConfig, ffmpeg_path: str = "ffmpeg") -> str:
    """单片段简单转码命令"""
    preset = ENCODING_PRESETS.get(config.encoding_preset, ENCODING_PRESETS["web"])
    clip = config.clips[0]
    parts = [ffmpeg_path, "-y"]
    if clip.start_time > 0:
        parts.append(f"-ss {clip.start_time}")
    if clip.duration:
        parts.append(f"-t {clip.duration}")
    parts.append(f'-i "{clip.path}"')
    parts.append(f"-c:v {preset['video_codec']}")
    parts.append(f"-preset {preset['preset']}")
    parts.append(f"-crf {preset['crf']}")
    parts.append(f"-c:a {preset['audio_codec']}")
    parts.append(f'-pix_fmt {preset["pixel_format"]}')
    parts.append(f'"{config.output_path}"')
    return " ".join(parts)


# ============================================================
# 工具函数
# ============================================================

def _color_to_hex(color: str) -> str:
    """颜色名转ASS十六进制（BGR格式）"""
    colors = {
        "white": "00FFFFFF", "black": "00000000", "red": "000000FF",
        "green": "0000FF00", "blue": "00FF0000", "yellow": "0000FFFF",
    }
    return colors.get(color.lower(), "00FFFFFF")


def _position_to_alignment(position: str) -> int:
    """位置转ASS对齐编号"""
    return {"bottom": 2, "middle": 5, "top": 8}.get(position, 2)


def list_encoding_presets() -> List[dict]:
    """列出所有编码预设"""
    return [{"id": k, **v} for k, v in ENCODING_PRESETS.items()]


def estimate_file_size(duration_sec: float, preset_id: str = "web") -> float:
    """估算文件大小（MB）"""
    preset = ENCODING_PRESETS.get(preset_id, ENCODING_PRESETS["web"])
    if not preset["video_bitrate"]:
        return duration_sec * 10  # 无损估算
    # 解析bitrate
    br = preset["video_bitrate"]
    if br.endswith("M"):
        video_mbps = float(br[:-1])
    elif br.endswith("K"):
        video_mbps = float(br[:-1]) / 1000
    else:
        video_mbps = 5
    audio_kbps = 192
    if preset["audio_bitrate"]:
        ab = preset["audio_bitrate"]
        if ab.endswith("k"):
            audio_kbps = float(ab[:-1])
    total_mbps = video_mbps + audio_kbps / 1000
    return round(duration_sec * total_mbps / 8, 1)  # Mbps -> MB


# ============================================================
# 统一编辑器（整合原有VideoEditor + 高级合成）
# ============================================================

class EnhancedVideoEditor:
    """
    增强视频编辑器

    整合原有VideoEditor的简单操作（变速/裁剪/抽帧/GIF）
    和高级合成功能（编码预设/字幕/多音轨/缩略图）。
    原有VideoEditor接口保持兼容，高级功能通过本类调用。
    """

    def __init__(self, ffmpeg_path: str = "ffmpeg"):
        self.ffmpeg_path = ffmpeg_path
        self._simple_editor = None  # 延迟加载原有VideoEditor

    def _get_simple_editor(self) -> Optional[object]:
        """获取原有VideoEditor实例（延迟导入避免循环依赖）"""
        if self._simple_editor is None:
            try:
                from services.video_editor import VideoEditor
                self._simple_editor = VideoEditor(self.ffmpeg_path)
            except ImportError:
                self._simple_editor = None
        return self._simple_editor

    # ---- 原有简单操作（委托给VideoEditor） ----

    def change_speed(self, input_path: str, output_path: str,
                     speed: str = "1x", keep_audio: bool = True) -> Tuple[bool, str]:
        """变速（兼容原有接口）"""
        editor = self._get_simple_editor()
        if editor:
            return editor.change_speed(input_path, output_path, speed, keep_audio)
        return False, "VideoEditor不可用"

    def trim_video(self, input_path: str, output_path: str,
                   start_time: float, duration: float = None, end_time: Optional[float] = None) -> Tuple[bool, str]:
        """裁剪（兼容原有接口）"""
        editor = self._get_simple_editor()
        if editor:
            return editor.trim_video(input_path, output_path, start_time, duration, end_time)
        return False, "VideoEditor不可用"

    def extract_frames(self, input_path: str, output_dir: str, fps: int = 1) -> Tuple[bool, str]:
        """抽帧（兼容原有接口）"""
        editor = self._get_simple_editor()
        if editor and hasattr(editor, "extract_frames"):
            return editor.extract_frames(input_path, output_dir, fps)
        return False, "VideoEditor不可用"

    # ---- 高级合成 ----

    def combine(self, config: CombineConfig) -> CombineResult:
        """高级视频合成"""
        return execute_combine(config, self.ffmpeg_path)

    def quick_concat(self, input_paths: list, output_path: str,
                     preset: str = "web") -> CombineResult:
        """快速拼接多个视频"""
        clips = [VideoClip(path=p) for p in input_paths]
        config = CombineConfig(
            output_path=output_path,
            clips=clips,
            encoding_preset=preset,
        )
        return self.combine(config)

    def add_subtitles(self, input_path: str, output_path: str,
                      subtitle_path: str, preset: str = "high_quality") -> CombineResult:
        """添加字幕烧录"""
        config = CombineConfig(
            output_path=output_path,
            clips=[VideoClip(path=input_path)],
            subtitle=SubtitleConfig(path=subtitle_path),
            encoding_preset=preset,
        )
        return self.combine(config)

    def mix_audio(self, input_path: str, output_path: str,
                  audio_tracks: list, preset: str = "web") -> CombineResult:
        """混合多音轨"""
        tracks = [AudioTrack(path=t["path"], volume=t.get("volume", 1.0),
                             delay=t.get("delay", 0)) for t in audio_tracks]
        config = CombineConfig(
            output_path=output_path,
            clips=[VideoClip(path=input_path)],
            audio_tracks=tracks,
            encoding_preset=preset,
        )
        return self.combine(config)

    def get_encoding_presets(self) -> list:
        """获取编码预设列表"""
        return list_encoding_presets()

    def estimate_size(self, duration_sec: float, preset: str = "web") -> float:
        """估算文件大小"""
        return estimate_file_size(duration_sec, preset)
