# -*- coding: utf-8 -*-
"""
柚绘 - 视频合成服务模块
提供多镜头拼接、转场效果、音轨合成、输出最终视频等功能
基于ffmpeg实现
"""

from utils.logger import get_logger
logger = get_logger("utils.video_composer")


import os
import subprocess
import tempfile
from typing import Optional, List, Dict, Any, Tuple
from dataclasses import dataclass, field
from enum import Enum


class TransitionType(str, Enum):
    """转场效果类型"""
    NONE = "none"               # 无转场，直接拼接
    FADE = "fade"               # 淡入淡出
    CROSSFADE = "crossfade"     # 交叉淡化
    SLIDE_LEFT = "slide_left"   # 左滑
    SLIDE_RIGHT = "slide_right" # 右滑
    ZOOM_IN = "zoom_in"         # 放大
    ZOOM_OUT = "zoom_out"       # 缩小
    BLUR = "blur"               # 模糊


class AudioMixMode(str, Enum):
    """音频混合模式"""
    FIRST = "first"             # 使用第一个视频的音频
    LAST = "last"               # 使用最后一个视频的音频
    ALL = "all"                 # 混合所有音频
    NONE = "none"               # 无音频
    EXTERNAL = "external"       # 使用外部音频


@dataclass
class VideoClip:
    """视频片段"""
    path: str                              # 视频文件路径
    duration: Optional[float] = None      # 时长（秒），None表示使用完整时长
    start_time: Optional[float] = None    # 开始时间（秒）
    end_time: Optional[float] = None      # 结束时间（秒）
    has_audio: bool = True                 # 是否包含音频


@dataclass
class CompositionConfig:
    """视频合成配置"""
    output_path: str                        # 输出文件路径
    clips: List[VideoClip] = field(default_factory=list)  # 视频片段列表
    transition: TransitionType = TransitionType.NONE       # 转场效果
    transition_duration: float = 0.5       # 转场时长（秒）
    audio_mode: AudioMixMode = AudioMixMode.FIRST          # 音频混合模式
    external_audio: Optional[str] = None   # 外部音频文件路径
    resolution: Optional[Tuple[int, int]] = None  # 输出分辨率 (width, height)
    fps: Optional[int] = None               # 输出帧率
    video_codec: str = "libx264"           # 视频编码器
    audio_codec: str = "aac"               # 音频编码器
    crf: int = 23                           # 视频质量 (0-51, 越小质量越高)
    preset: str = "medium"                  # 编码速度预设


class TransitionComposer:
    """视频合成器"""
    
    def __init__(self, ffmpeg_path: str = "ffmpeg", ffprobe_path: str = "ffprobe"):
        self.ffmpeg_path = ffmpeg_path
        self.ffprobe_path = ffprobe_path
    
    def check_ffmpeg(self) -> bool:
        """检查ffmpeg是否可用"""
        try:
            result = subprocess.run(
                [self.ffmpeg_path, "-version"],
                capture_output=True,
                text=True,
                timeout=5
            )
            return result.returncode == 0
        except Exception:
            return False
    
    def get_video_info(self, video_path: str) -> Dict[str, Any]:
        """获取视频信息"""
        try:
            result = subprocess.run(
                [
                    self.ffprobe_path,
                    "-v", "quiet",
                    "-print_format", "json",
                    "-show_format",
                    "-show_streams",
                    video_path
                ],
                capture_output=True,
                text=True,
                timeout=10
            )
            if result.returncode == 0:
                import json
                return json.loads(result.stdout)
        except Exception as e:
            logger.error(f"[VideoComposer] 获取视频信息失败: {e}")
        return {}
    
    def get_duration(self, video_path: str) -> float:
        """获取视频时长（秒）"""
        info = self.get_video_info(video_path)
        if info and "format" in info:
            return float(info["format"].get("duration", 0))
        return 0.0
    
    def compose(self, config: CompositionConfig) -> Tuple[bool, str]:
        """合成视频
        
        Returns:
            (success, message): 是否成功及消息
        """
        if not config.clips:
            return False, "没有视频片段"
        
        if not self.check_ffmpeg():
            return False, "ffmpeg不可用，请先安装ffmpeg"
        
        # 检查所有视频文件是否存在
        for clip in config.clips:
            if not os.path.exists(clip.path):
                return False, f"视频文件不存在: {clip.path}"
        
        try:
            # 根据转场类型选择合成方式
            if config.transition == TransitionType.NONE:
                return self._concat_simple(config)
            else:
                return self._concat_with_transition(config)
        except Exception as e:
            return False, f"合成失败: {str(e)}"
    
    def _concat_simple(self, config: CompositionConfig) -> Tuple[bool, str]:
        """简单拼接（无转场）"""
        # 创建临时文件列表
        with tempfile.NamedTemporaryFile(mode='w', suffix='.txt', delete=False, encoding='utf-8') as f:
            list_file = f.name
            for clip in config.clips:
                # 处理路径中的反斜杠
                path = clip.path.replace('\\', '/')
                f.write(f"file '{path}'\n")
        
        try:
            # 构建ffmpeg命令
            cmd = [
                self.ffmpeg_path,
                "-y",
                "-f", "concat",
                "-safe", "0",
                "-i", list_file,
            ]
            
            # 视频编码设置
            cmd.extend([
                "-c:v", config.video_codec,
                "-crf", str(config.crf),
                "-preset", config.preset,
            ])
            
            # 音频设置
            if config.audio_mode == AudioMixMode.NONE:
                cmd.extend(["-an"])
            else:
                cmd.extend([
                    "-c:a", config.audio_codec,
                    "-b:a", "192k"
                ])
            
            # 分辨率设置
            if config.resolution:
                w, h = config.resolution
                cmd.extend(["-vf", f"scale={w}:{h}"])
            
            # 帧率设置
            if config.fps:
                cmd.extend(["-r", str(config.fps)])
            
            cmd.append(config.output_path)
            
            # 执行命令
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
            
            if result.returncode == 0 and os.path.exists(config.output_path):
                return True, f"合成成功: {config.output_path}"
            else:
                return False, f"合成失败: {result.stderr[-500:] if result.stderr else '未知错误'}"
        finally:
            # 清理临时文件
            if os.path.exists(list_file):
                os.unlink(list_file)
    
    def _concat_with_transition(self, config: CompositionConfig) -> Tuple[bool, str]:
        """带转场效果的拼接（使用xfade滤镜）"""
        if len(config.clips) < 2:
            return self._concat_simple(config)
        
        # 构建复杂的ffmpeg命令（使用filter_complex）
        inputs = []
        for clip in config.clips:
            inputs.extend(["-i", clip.path])
        
        # 构建filter_complex
        filter_parts = []
        transition = config.transition.value
        duration = config.transition_duration
        
        # 获取每个视频的时长
        durations = []
        for clip in config.clips:
            if clip.duration:
                durations.append(clip.duration)
            else:
                durations.append(self.get_duration(clip.path))
        
        # 构建xfade链
        current = "0:v"
        for i in range(1, len(config.clips)):
            offset = sum(durations[:i]) - (i * duration)
            next_input = f"{i}:v"
            output = f"v{i}"
            
            # 选择转场效果
            if transition == "fade":
                effect = "fade"
            elif transition == "crossfade":
                effect = "fade"
            elif transition == "slide_left":
                effect = "slideleft"
            elif transition == "slide_right":
                effect = "slideright"
            elif transition == "zoom_in":
                effect = "zoomin"
            elif transition == "zoom_out":
                effect = "zoomout"
            elif transition == "blur":
                effect = "fadeblack"
            else:
                effect = "fade"
            
            filter_parts.append(
                f"[{current}][{next_input}]xfade=transition={effect}:duration={duration}:offset={max(0, offset)}[{output}]"
            )
            current = output
        
        filter_complex = ";".join(filter_parts)
        
        cmd = [
            self.ffmpeg_path,
            "-y",
            *inputs,
            "-filter_complex", filter_complex,
            "-map", f"[{current}]",
            "-c:v", config.video_codec,
            "-crf", str(config.crf),
            "-preset", config.preset,
        ]
        
        # 音频设置（简化：使用第一个视频的音频）
        if config.audio_mode != AudioMixMode.NONE:
            cmd.extend([
                "-map", "0:a?",
                "-c:a", config.audio_codec,
                "-b:a", "192k"
            ])
        else:
            cmd.append("-an")
        
        cmd.append(config.output_path)
        
        # 执行命令
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
        
        if result.returncode == 0 and os.path.exists(config.output_path):
            return True, f"合成成功: {config.output_path}"
        else:
            return False, f"合成失败: {result.stderr[-500:] if result.stderr else '未知错误'}"
    
    def extract_audio(self, video_path: str, output_path: str) -> Tuple[bool, str]:
        """从视频中提取音频"""
        try:
            cmd = [
                self.ffmpeg_path,
                "-y",
                "-i", video_path,
                "-vn",
                "-acodec", "libmp3lame",
                "-q:a", "2",
                output_path
            ]
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
            if result.returncode == 0:
                return True, f"音频提取成功: {output_path}"
            return False, f"音频提取失败: {result.stderr}"
        except Exception as e:
            return False, f"音频提取失败: {str(e)}"
    
    def add_audio(self, video_path: str, audio_path: str, output_path: str) -> Tuple[bool, str]:
        """为视频添加音频"""
        try:
            cmd = [
                self.ffmpeg_path,
                "-y",
                "-i", video_path,
                "-i", audio_path,
                "-c:v", "copy",
                "-c:a", "aac",
                "-map", "0:v:0",
                "-map", "1:a:0",
                "-shortest",
                output_path
            ]
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
            if result.returncode == 0:
                return True, f"音频添加成功: {output_path}"
            return False, f"音频添加失败: {result.stderr}"
        except Exception as e:
            return False, f"音频添加失败: {str(e)}"
    
    def get_composition_info(self, config: CompositionConfig) -> Dict[str, Any]:
        """获取合成信息（预估时长、大小等）"""
        total_duration = 0.0
        total_size = 0
        
        for clip in config.clips:
            if clip.duration:
                total_duration += clip.duration
            else:
                total_duration += self.get_duration(clip.path)
            
            if os.path.exists(clip.path):
                total_size += os.path.getsize(clip.path)
        
        # 减去转场重叠时间
        if config.transition != TransitionType.NONE:
            total_duration -= (len(config.clips) - 1) * config.transition_duration
        
        return {
            "clip_count": len(config.clips),
            "total_duration": round(total_duration, 2),
            "total_input_size": total_size,
            "transition": config.transition.value,
            "transition_duration": config.transition_duration,
            "estimated_output_size": "约 " + str(round(total_size * 0.8 / (1024*1024), 2)) + " MB"
        }


# 全局视频合成器实例
_composer: Optional[TransitionComposer] = None


def get_transition_composer() -> TransitionComposer:
    """获取全局视频合成器实例"""
    global _composer
    if _composer is None:
        _composer = TransitionComposer()
    return _composer


# === 向后兼容 alias ===
VideoComposer = TransitionComposer
get_video_composer = get_transition_composer
