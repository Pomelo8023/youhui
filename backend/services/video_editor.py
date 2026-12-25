# -*- coding: utf-8 -*-
"""
柚绘 - 视频编辑服务
包含：速度控制、视频裁剪、视频拼接、音量调整、格式转换
"""

from utils.logger import get_logger
logger = get_logger("services.video_editor")


import os
import subprocess
import tempfile
from typing import Optional, List, Dict, Any, Tuple
from enum import Enum


class VideoSpeed(str, Enum):
    """视频速度"""
    SLOW_MOTION_025 = "0.25x"
    SLOW_MOTION_05 = "0.5x"
    NORMAL = "1x"
    FAST_15 = "1.5x"
    FAST_2 = "2x"
    FAST_4 = "4x"


SPEED_FACTORS = {
    "0.25x": 0.25,
    "0.5x": 0.5,
    "1x": 1.0,
    "1.5x": 1.5,
    "2x": 2.0,
    "4x": 4.0,
}


class VideoEditor:
    """视频编辑器（基于ffmpeg）"""
    
    def __init__(self, ffmpeg_path: str = "ffmpeg"):
        self.ffmpeg_path = ffmpeg_path
    
    def _run_ffmpeg(self, cmd: List[str], timeout: int = 300) -> Tuple[bool, str]:
        """运行ffmpeg命令"""
        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=timeout
            )
            if result.returncode == 0:
                return True, "成功"
            else:
                return False, result.stderr or "未知错误"
        except subprocess.TimeoutExpired:
            return False, "超时"
        except Exception as e:
            return False, str(e)
    
    def change_speed(
        self,
        input_path: str,
        output_path: str,
        speed: str = "1x",
        keep_audio: bool = True
    ) -> Tuple[bool, str]:
        """
        改变视频速度
        :param input_path: 输入视频路径
        :param output_path: 输出视频路径
        :param speed: 速度（0.25x/0.5x/1x/1.5x/2x/4x）
        :param keep_audio: 是否保留音频
        :return: (是否成功, 消息)
        """
        factor = SPEED_FACTORS.get(speed, 1.0)
        
        if factor == 1.0:
            # 速度不变，直接复制
            import shutil
            shutil.copy2(input_path, output_path)
            return True, "速度不变，已复制"
        
        # 视频速度滤镜
        video_filter = f"setpts={1/factor}*PTS"
        
        if keep_audio:
            # 音频速度也要调整（atempo只支持0.5-2.0，超出需要链式）
            audio_filter = self._get_audio_speed_filter(factor)
            cmd = [
                self.ffmpeg_path, '-y',
                '-i', input_path,
                '-filter_complex', f'[0:v]{video_filter}[v];[0:a]{audio_filter}[a]',
                '-map', '[v]', '-map', '[a]',
                '-c:v', 'libx264', '-preset', 'fast',
                '-c:a', 'aac',
                output_path
            ]
        else:
            cmd = [
                self.ffmpeg_path, '-y',
                '-i', input_path,
                '-filter:v', video_filter,
                '-an',
                '-c:v', 'libx264', '-preset', 'fast',
                output_path
            ]
        
        return self._run_ffmpeg(cmd)
    
    def _get_audio_speed_filter(self, factor: float) -> str:
        """获取音频速度滤镜（atempo只支持0.5-2.0，超出需要链式）"""
        if 0.5 <= factor <= 2.0:
            return f"atempo={factor}"
        elif factor < 0.5:
            # 慢速：0.5 * 0.5 = 0.25
            return f"atempo=0.5,atempo={factor/0.5}"
        else:
            # 快速：2.0 * 2.0 = 4.0
            return f"atempo=2.0,atempo={factor/2.0}"
    
    def trim_video(
        self,
        input_path: str,
        output_path: str,
        start_time: float,
        duration: Optional[float] = None,
        end_time: Optional[float] = None
    ) -> Tuple[bool, str]:
        """
        裁剪视频
        :param input_path: 输入视频路径
        :param output_path: 输出视频路径
        :param start_time: 开始时间（秒）
        :param duration: 持续时间（秒）
        :param end_time: 结束时间（秒）
        """
        cmd = [
            self.ffmpeg_path, '-y',
            '-ss', str(start_time),
            '-i', input_path,
        ]
        
        if duration:
            cmd.extend(['-t', str(duration)])
        elif end_time:
            cmd.extend(['-to', str(end_time)])
        
        cmd.extend([
            '-c', 'copy',
            output_path
        ])
        
        return self._run_ffmpeg(cmd)
    
    def concat_videos(
        self,
        input_paths: List[str],
        output_path: str,
        transition: str = "none",
        transition_duration: float = 0.5
    ) -> Tuple[bool, str]:
        """
        拼接视频
        :param input_paths: 输入视频路径列表
        :param output_path: 输出视频路径
        :param transition: 转场效果
        :param transition_duration: 转场时长
        """
        if len(input_paths) == 1:
            import shutil
            shutil.copy2(input_paths[0], output_path)
            return True, "只有一个视频，已复制"
        
        if transition == "none":
            # 无转场，直接拼接
            # 创建临时文件列表
            list_file = tempfile.NamedTemporaryFile(mode='w', suffix='.txt', delete=False)
            for path in input_paths:
                list_file.write(f"file '{path}'\n")
            list_file.close()
            
            cmd = [
                self.ffmpeg_path, '-y',
                '-f', 'concat',
                '-safe', '0',
                '-i', list_file.name,
                '-c', 'copy',
                output_path
            ]
            
            success, msg = self._run_ffmpeg(cmd)
            os.unlink(list_file.name)
            return success, msg
        else:
            # 有转场，使用xfade滤镜（复杂，这里简化为直接拼接）
            # 完整的转场实现请参考video_composer.py
            return self.concat_videos(input_paths, output_path, "none")
    
    def adjust_volume(
        self,
        input_path: str,
        output_path: str,
        volume: float = 1.0
    ) -> Tuple[bool, str]:
        """
        调整音量
        :param volume: 音量（0.0-2.0，1.0为原音量）
        """
        cmd = [
            self.ffmpeg_path, '-y',
            '-i', input_path,
            '-filter:a', f'volume={volume}',
            '-c:v', 'copy',
            '-c:a', 'aac',
            output_path
        ]
        return self._run_ffmpeg(cmd)
    
    def extract_audio(
        self,
        input_path: str,
        output_path: str,
        format: str = "mp3"
    ) -> Tuple[bool, str]:
        """提取音频"""
        cmd = [
            self.ffmpeg_path, '-y',
            '-i', input_path,
            '-vn',
            '-acodec', 'libmp3lame' if format == 'mp3' else 'aac',
            output_path
        ]
        return self._run_ffmpeg(cmd)
    
    def extract_frames(
        self,
        input_path: str,
        output_dir: str,
        fps: int = 1,
        format: str = "png"
    ) -> Tuple[bool, str]:
        """
        提取视频帧
        :param fps: 每秒提取帧数
        """
        os.makedirs(output_dir, exist_ok=True)
        output_pattern = os.path.join(output_dir, f'frame_%04d.{format}')
        
        cmd = [
            self.ffmpeg_path, '-y',
            '-i', input_path,
            '-vf', f'fps={fps}',
            output_pattern
        ]
        return self._run_ffmpeg(cmd)
    
    def get_video_info(self, video_path: str) -> Optional[Dict[str, Any]]:
        """获取视频信息"""
        try:
            cmd = [
                'ffprobe', '-v', 'quiet',
                '-print_format', 'json',
                '-show_format', '-show_streams',
                video_path
            ]
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
            if result.returncode == 0:
                data = json.loads(result.stdout)
                format_info = data.get('format', {})
                video_stream = next((s for s in data.get('streams', []) if s.get('codec_type') == 'video'), {})
                
                return {
                    "duration": float(format_info.get('duration', 0)),
                    "size": int(format_info.get('size', 0)),
                    "bit_rate": int(format_info.get('bit_rate', 0)),
                    "width": int(video_stream.get('width', 0)),
                    "height": int(video_stream.get('height', 0)),
                    "fps": _parse_frame_rate(video_stream.get('r_frame_rate', '0/1')),
                    "codec": video_stream.get('codec_name', '')
                }
        except Exception as e:
            logger.error(f"[VideoEditor] 获取视频信息失败: {e}")
        return None
    
    def convert_format(
        self,
        input_path: str,
        output_path: str,
        target_format: str = "mp4"
    ) -> Tuple[bool, str]:
        """转换视频格式"""
        cmd = [
            self.ffmpeg_path, '-y',
            '-i', input_path,
            '-c', 'copy',
            output_path
        ]
        return self._run_ffmpeg(cmd)
    
    def create_gif(
        self,
        input_path: str,
        output_path: str,
        fps: int = 10,
        width: int = 480
    ) -> Tuple[bool, str]:
        """创建GIF"""
        # 先生成调色板
        palette_path = output_path + '.palette.png'
        cmd1 = [
            self.ffmpeg_path, '-y',
            '-i', input_path,
            '-vf', f'fps={fps},scale={width}:-1:flags=lanczos,palettegen',
            palette_path
        ]
        success, msg = self._run_ffmpeg(cmd1)
        if not success:
            return False, msg
        
        # 再生成GIF
        cmd2 = [
            self.ffmpeg_path, '-y',
            '-i', input_path,
            '-i', palette_path,
            '-filter_complex', f'fps={fps},scale={width}:-1:flags=lanczos[x];[x][1:v]paletteuse',
            output_path
        ]
        success, msg = self._run_ffmpeg(cmd2)
        os.unlink(palette_path)
        return success, msg


import json

# 全局实例
_video_editor = None

def get_video_editor() -> VideoEditor:
    global _video_editor
    if _video_editor is None:
        _video_editor = VideoEditor()
    return _video_editor
