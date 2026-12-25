# -*- coding: utf-8 -*-
"""
柚绘 - 链式生成器
融合Pomelo-H3-Pro的tools/chain_generator.py核心逻辑
支持：多镜头顺序生成、首尾帧传递、自动拼接
"""

import os
import time
import logging
from dataclasses import dataclass, field
from typing import Optional, Dict, Any, List, Callable
from enum import Enum
from .frame_extractor import FrameExtractor, ExtractedFrame

logger = logging.getLogger(__name__)


class ChainStatus(str, Enum):
    """链式生成状态"""
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


@dataclass
class ChainShot:
    """链式生成中的单个镜头"""
    index: int
    prompt: str
    duration: float = 5.0
    status: str = "pending"
    video_path: Optional[str] = None
    first_frame_b64: Optional[str] = None
    last_frame_b64: Optional[str] = None
    error: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ChainConfig:
    """链式生成配置"""
    shots: List[Dict[str, Any]] = field(default_factory=list)
    mode: str = "FL2VA"  # T2VA/I2VA/FL2VA/L2VA/Ref2VA
    pass_last_frame: bool = True  # 是否传递尾帧到下一镜头
    pass_first_frame: bool = False  # 是否传递首帧到下一镜头
    auto_concat: bool = True  # 是否自动拼接
    concat_output_path: Optional[str] = None  # 拼接输出路径
    max_retries: int = 2  # 单镜头最大重试次数
    continue_on_error: bool = False  # 出错时是否继续
    ffmpeg_path: str = "ffmpeg"


@dataclass
class ChainResult:
    """链式生成结果"""
    status: str
    total_shots: int
    completed_shots: int
    failed_shots: int
    shots: List[ChainShot]
    output_video_path: Optional[str] = None
    total_duration: float = 0.0
    error: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)


class ChainGenerator:
    """链式生成器"""

    def __init__(self, config: ChainConfig):
        self.config = config
        self.frame_extractor = FrameExtractor(config.ffmpeg_path)
        self.shots: List[ChainShot] = []
        self.status = ChainStatus.PENDING
        self._cancelled = False
        self._progress_callback: Optional[Callable[[int, int, str], None]] = None

        # 初始化镜头列表
        for i, shot_data in enumerate(config.shots):
            self.shots.append(ChainShot(
                index=i,
                prompt=shot_data.get("prompt", ""),
                duration=shot_data.get("duration", 5.0),
                metadata=shot_data.get("metadata", {}),
            ))

    def set_progress_callback(self, callback: Callable[[int, int, str], None]):
        """设置进度回调"""
        self._progress_callback = callback

    def cancel(self):
        """取消生成"""
        self._cancelled = True
        self.status = ChainStatus.CANCELLED

    def generate(
        self,
        generate_fn: Callable[[Dict[str, Any]], Dict[str, Any]],
    ) -> ChainResult:
        """
        执行链式生成

        参数:
            generate_fn: 单镜头生成函数，接收参数字典，返回结果字典
                参数字典包含: prompt, duration, first_frame_b64, last_frame_b64, mode
                返回字典包含: success, video_path, first_frame_b64, last_frame_b64, error

        返回:
            ChainResult: 链式生成结果
        """
        self.status = ChainStatus.RUNNING
        completed = 0
        failed = 0

        try:
            for i, shot in enumerate(self.shots):
                if self._cancelled:
                    self.status = ChainStatus.CANCELLED
                    break

                shot.status = "running"
                self._report_progress(i, len(self.shots), f"正在生成镜头{i+1}")

                # 构建生成参数
                params = {
                    "prompt": shot.prompt,
                    "duration": shot.duration,
                    "mode": self.config.mode,
                    "index": i,
                    **shot.metadata,
                }

                # 传递上一镜头的尾帧作为当前镜头的首帧
                if i > 0 and self.config.pass_last_frame:
                    prev_shot = self.shots[i - 1]
                    if prev_shot.last_frame_b64:
                        params["first_frame_b64"] = prev_shot.last_frame_b64
                        shot.first_frame_b64 = prev_shot.last_frame_b64

                # 传递首帧（如果配置）
                if i > 0 and self.config.pass_first_frame:
                    first_shot = self.shots[0]
                    if first_shot.first_frame_b64:
                        params["ref_first_frame_b64"] = first_shot.first_frame_b64

                # 生成镜头（带重试）
                result = self._generate_shot_with_retry(generate_fn, params, shot)

                if result.get("success"):
                    shot.status = "completed"
                    shot.video_path = result.get("video_path")
                    shot.last_frame_b64 = result.get("last_frame_b64")
                    completed += 1

                    # 如果没有返回尾帧，从视频中提取
                    if not shot.last_frame_b64 and shot.video_path:
                        extracted = self.frame_extractor.extract_last_frame(shot.video_path)
                        if extracted:
                            shot.last_frame_b64 = extracted.b64_data

                else:
                    shot.status = "failed"
                    shot.error = result.get("error", "生成失败")
                    failed += 1

                    if not self.config.continue_on_error:
                        self.status = ChainStatus.FAILED
                        break

                self._report_progress(i + 1, len(self.shots), f"镜头{i+1}完成")

            # 自动拼接
            if self.config.auto_concat and completed > 0:
                self._report_progress(len(self.shots), len(self.shots), "正在拼接视频")
                output_path = self._concat_videos()
                if output_path:
                    self.status = ChainStatus.COMPLETED
                else:
                    logger.warning("视频拼接失败")
                    if self.status != ChainStatus.FAILED:
                        self.status = ChainStatus.COMPLETED
            else:
                if self.status == ChainStatus.RUNNING:
                    self.status = ChainStatus.COMPLETED

        except Exception as e:
            logger.error(f"链式生成失败: {e}")
            self.status = ChainStatus.FAILED
            return ChainResult(
                status="failed",
                total_shots=len(self.shots),
                completed_shots=completed,
                failed_shots=failed,
                shots=self.shots,
                error=str(e),
            )

        # 计算总时长
        total_duration = sum(
            shot.duration for shot in self.shots if shot.status == "completed"
        )

        return ChainResult(
            status=self.status.value,
            total_shots=len(self.shots),
            completed_shots=completed,
            failed_shots=failed,
            shots=self.shots,
            output_video_path=self.config.concat_output_path,
            total_duration=total_duration,
        )

    def _generate_shot_with_retry(
        self,
        generate_fn: Callable[[Dict[str, Any]], Dict[str, Any]],
        params: Dict[str, Any],
        shot: ChainShot,
    ) -> Dict[str, Any]:
        """带重试的单镜头生成"""
        last_error = None

        for attempt in range(self.config.max_retries + 1):
            if self._cancelled:
                return {"success": False, "error": "已取消"}

            try:
                result = generate_fn(params)
                if result.get("success"):
                    return result
                last_error = result.get("error", "生成失败")
            except Exception as e:
                last_error = str(e)
                logger.error(f"镜头{shot.index + 1}生成失败（尝试{attempt + 1}）: {e}")

            if attempt < self.config.max_retries:
                time.sleep(2 ** attempt)  # 指数退避

        return {"success": False, "error": last_error or "生成失败"}

    def _concat_videos(self) -> Optional[str]:
        """拼接视频"""
        try:
            completed_videos = [
                shot.video_path
                for shot in self.shots
                if shot.status == "completed" and shot.video_path and os.path.exists(shot.video_path)
            ]

            if not completed_videos:
                logger.warning("没有可拼接的视频")
                return None

            # 确定输出路径
            output_path = self.config.concat_output_path
            if not output_path:
                output_path = os.path.join(
                    os.path.dirname(completed_videos[0]),
                    f"chain_output_{int(time.time())}.mp4"
                )

            # 使用ffmpeg拼接
            import subprocess
            import tempfile

            # 创建文件列表
            list_file = os.path.join(tempfile.gettempdir(), f"concat_list_{int(time.time())}.txt")
            with open(list_file, "w", encoding="utf-8") as f:
                for video_path in completed_videos:
                    f.write(f"file '{video_path}'\n")

            cmd = [
                self.config.ffmpeg_path,
                "-y",
                "-f", "concat",
                "-safe", "0",
                "-i", list_file,
                "-c", "copy",
                output_path,
            ]

            result = subprocess.run(cmd, capture_output=True, text=True, timeout=300)

            # 清理临时文件
            try:
                os.remove(list_file)
            except OSError:
                pass

            if result.returncode != 0:
                logger.error(f"视频拼接失败: {result.stderr}")
                return None

            if os.path.exists(output_path):
                return output_path

            return None

        except Exception as e:
            logger.error(f"视频拼接失败: {e}")
            return None

    def _report_progress(self, current: int, total: int, message: str):
        """报告进度"""
        if self._progress_callback:
            try:
                self._progress_callback(current, total, message)
            except Exception as e:
                logger.error(f"进度回调失败: {e}")

    def get_status(self) -> Dict[str, Any]:
        """获取当前状态"""
        return {
            "status": self.status.value,
            "total_shots": len(self.shots),
            "completed_shots": sum(1 for s in self.shots if s.status == "completed"),
            "failed_shots": sum(1 for s in self.shots if s.status == "failed"),
            "running_shots": sum(1 for s in self.shots if s.status == "running"),
            "shots": [
                {
                    "index": shot.index,
                    "status": shot.status,
                    "video_path": shot.video_path,
                    "error": shot.error,
                }
                for shot in self.shots
            ],
        }
