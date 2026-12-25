# -*- coding: utf-8 -*-
"""
柚绘 - 帧提取器
从视频中提取首帧和尾帧，用于链式生成的首尾帧传递
"""

import os
import base64
import logging
import tempfile
from typing import Optional, Tuple, List
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass
class ExtractedFrame:
    """提取的帧"""
    frame_index: int
    timestamp: float
    b64_data: str
    file_path: Optional[str] = None


class FrameExtractor:
    """帧提取器"""

    def __init__(self, ffmpeg_path: str = "ffmpeg"):
        self.ffmpeg_path = ffmpeg_path
        self.temp_dir = tempfile.mkdtemp(prefix="pomelo_frames_")

    def extract_first_frame(
        self,
        video_path: str,
        output_path: Optional[str] = None,
    ) -> Optional[ExtractedFrame]:
        """
        提取首帧

        参数:
            video_path: 视频文件路径
            output_path: 输出图片路径（可选）

        返回:
            ExtractedFrame或None
        """
        return self.extract_frame(video_path, timestamp=0.0, output_path=output_path)

    def extract_last_frame(
        self,
        video_path: str,
        output_path: Optional[str] = None,
    ) -> Optional[ExtractedFrame]:
        """
        提取尾帧

        参数:
            video_path: 视频文件路径
            output_path: 输出图片路径（可选）

        返回:
            ExtractedFrame或None
        """
        try:
            # 获取视频时长
            duration = self._get_video_duration(video_path)
            if duration is None:
                logger.error("无法获取视频时长")
                return None

            # 提取最后一帧（减去0.1秒避免黑屏）
            timestamp = max(0, duration - 0.1)
            return self.extract_frame(video_path, timestamp=timestamp, output_path=output_path)

        except Exception as e:
            logger.error(f"提取尾帧失败: {e}")
            return None

    def extract_frame(
        self,
        video_path: str,
        timestamp: float = 0.0,
        output_path: Optional[str] = None,
    ) -> Optional[ExtractedFrame]:
        """
        提取指定时间点的帧

        参数:
            video_path: 视频文件路径
            timestamp: 时间点（秒）
            output_path: 输出图片路径（可选）

        返回:
            ExtractedFrame或None
        """
        try:
            if not os.path.exists(video_path):
                logger.error(f"视频文件不存在: {video_path}")
                return None

            # 确定输出路径
            if not output_path:
                output_path = os.path.join(
                    self.temp_dir,
                    f"frame_{int(timestamp * 1000)}_{os.path.basename(video_path)}.jpg"
                )

            # 使用ffmpeg提取帧
            cmd = [
                self.ffmpeg_path,
                "-y",
                "-ss", str(timestamp),
                "-i", video_path,
                "-vframes", "1",
                "-q:v", "2",
                output_path,
            ]

            import subprocess
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)

            if result.returncode != 0:
                logger.error(f"ffmpeg提取帧失败: {result.stderr}")
                return None

            if not os.path.exists(output_path):
                logger.error("提取的帧文件不存在")
                return None

            # 读取为base64
            with open(output_path, "rb") as f:
                b64_data = base64.b64encode(f.read()).decode("utf-8")

            return ExtractedFrame(
                frame_index=int(timestamp * 24),  # 假设24fps
                timestamp=timestamp,
                b64_data=b64_data,
                file_path=output_path,
            )

        except Exception as e:
            logger.error(f"提取帧失败: {e}")
            return None

    def extract_key_frames(
        self,
        video_path: str,
        num_frames: int = 5,
    ) -> List[ExtractedFrame]:
        """
        提取关键帧（均匀分布）

        参数:
            video_path: 视频文件路径
            num_frames: 关键帧数量

        返回:
            关键帧列表
        """
        try:
            duration = self._get_video_duration(video_path)
            if duration is None or duration <= 0:
                return []

            frames = []
            interval = duration / (num_frames + 1)

            for i in range(1, num_frames + 1):
                timestamp = interval * i
                frame = self.extract_frame(video_path, timestamp=timestamp)
                if frame:
                    frames.append(frame)

            return frames

        except Exception as e:
            logger.error(f"提取关键帧失败: {e}")
            return []

    def _get_video_duration(self, video_path: str) -> Optional[float]:
        """获取视频时长（秒）"""
        try:
            import subprocess
            cmd = [
                self.ffmpeg_path,
                "-i", video_path,
                "-hide_banner",
            ]
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=10)

            # 从输出中解析时长
            import re
            match = re.search(r"Duration: (\d+):(\d+):(\d+\.\d+)", result.stderr)
            if match:
                hours = int(match.group(1))
                minutes = int(match.group(2))
                seconds = float(match.group(3))
                return hours * 3600 + minutes * 60 + seconds

            return None

        except Exception as e:
            logger.error(f"获取视频时长失败: {e}")
            return None

    def cleanup(self):
        """清理临时文件"""
        try:
            import shutil
            if os.path.exists(self.temp_dir):
                shutil.rmtree(self.temp_dir)
                logger.info(f"已清理临时目录: {self.temp_dir}")
        except Exception as e:
            logger.error(f"清理临时文件失败: {e}")
