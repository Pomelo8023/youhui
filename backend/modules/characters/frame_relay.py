# -*- coding: utf-8 -*-
"""
柚绘 - 帧中继管理器（Frame Relay）
借鉴 ArcReel end_frame.py，实现上一镜尾帧→下一镜首帧的自动传递。
核心：每镜生成后自动提取尾帧快照，下一镜生成时作为first_frame传入，保证跨镜视觉连贯。
"""
import os
import json
import shutil
import logging
import threading
from pathlib import Path
from typing import Optional, Dict, List, Any, Tuple
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)

BACKEND_DIR = Path(__file__).parent.parent.parent
END_FRAME_DIR = BACKEND_DIR / "data" / "end_frames"
END_FRAME_DIR.mkdir(parents=True, exist_ok=True)


@dataclass
class EndFrame:
    """尾帧快照"""
    shot_id: str
    frame_path: str
    frame_url: str = ""
    timestamp: float = 0.0
    video_path: str = ""
    extracted: bool = False
    error: str = ""

    def to_dict(self) -> dict:
        return {
            "shot_id": self.shot_id,
            "frame_path": self.frame_path,
            "frame_url": self.frame_url,
            "timestamp": self.timestamp,
            "video_path": self.video_path,
            "extracted": self.extracted,
            "error": self.error,
        }


class FrameRelayManager:
    """
    帧中继管理器。

    工作流程：
    1. 第N镜视频生成完成后，调用capture_end_frame()提取尾帧
    2. 第N+1镜生成前，调用get_prev_end_frame()获取上一镜尾帧
    3. 将尾帧作为first_frame传入Agnes keyframe模式（或ComfyUI LoadImage）
    4. 保证跨镜视觉连贯（角色位置/服装/光影延续）
    """

    def __init__(self, end_frame_dir: str = ""):
        self.end_frame_dir = Path(end_frame_dir) if end_frame_dir else END_FRAME_DIR
        self.end_frame_dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._end_frames: Dict[str, EndFrame] = {}  # shot_id -> EndFrame
        self._shot_order: List[str] = []  # 分镜顺序
        self._load_index()

    def _index_path(self) -> Path:
        return self.end_frame_dir / "end_frame_index.json"

    def _load_index(self):
        """加载尾帧索引"""
        idx = self._index_path()
        if idx.exists():
            try:
                data = json.loads(idx.read_text(encoding="utf-8"))
                self._shot_order = data.get("shot_order", [])
                for shot_id, frame_data in data.get("end_frames", {}).items():
                    self._end_frames[shot_id] = EndFrame(**frame_data)
            except Exception as e:
                logger.warning(f"加载尾帧索引失败: {e}")

    def _save_index(self):
        """保存尾帧索引（原子写入）"""
        idx = self._index_path()
        tmp = idx.with_suffix(".tmp")
        data = {
            "shot_order": self._shot_order,
            "end_frames": {k: v.to_dict() for k, v in self._end_frames.items()},
        }
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(idx)

    def register_shot(self, shot_id: str, order: int = -1):
        """注册分镜到顺序列表"""
        with self._lock:
            if shot_id not in self._shot_order:
                if order >= 0 and order < len(self._shot_order):
                    self._shot_order.insert(order, shot_id)
                else:
                    self._shot_order.append(shot_id)
                self._save_index()

    def capture_end_frame(
        self,
        shot_id: str,
        video_path: str,
        output_path: str = "",
    ) -> EndFrame:
        """
        从视频中提取尾帧快照。

        Args:
            shot_id: 分镜ID
            video_path: 视频文件路径
            output_path: 输出图片路径（为空自动生成）

        Returns:
            EndFrame
        """
        if not os.path.exists(video_path):
            return EndFrame(
                shot_id=shot_id,
                frame_path="",
                video_path=video_path,
                extracted=False,
                error=f"视频文件不存在: {video_path}",
            )

        if not output_path:
            output_path = str(self.end_frame_dir / f"endframe_{shot_id}.png")

        frame = EndFrame(
            shot_id=shot_id,
            frame_path=output_path,
            video_path=video_path,
        )

        # 用ffmpeg提取最后一帧
        try:
            import subprocess
            # 先获取视频时长
            probe_cmd = [
                "ffprobe", "-v", "quiet", "-print_format", "json",
                "-show_format", video_path
            ]
            result = subprocess.run(probe_cmd, capture_output=True, text=True, timeout=10)
            duration = 0.0
            if result.returncode == 0:
                import json as _json
                info = _json.loads(result.stdout)
                duration = float(info.get("format", {}).get("duration", 0))

            # 提取倒数第0.5秒的帧（避免纯黑末帧）
            seek_time = max(0, duration - 0.5)
            cmd = [
                "ffmpeg", "-y",
                "-ss", str(seek_time),
                "-i", video_path,
                "-frames:v", "1",
                "-q:v", "2",
                output_path,
            ]
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
            if result.returncode == 0 and os.path.exists(output_path):
                frame.extracted = True
                frame.timestamp = seek_time
                logger.info(f"尾帧提取成功: {shot_id} -> {output_path}")
            else:
                frame.error = f"ffmpeg提取失败: {result.stderr[-200:]}"
                logger.warning(f"尾帧提取失败: {shot_id}: {frame.error}")
        except FileNotFoundError:
            frame.error = "ffmpeg未安装，无法提取尾帧"
            logger.warning(frame.error)
        except Exception as e:
            frame.error = f"提取异常: {e}"
            logger.error(f"尾帧提取异常: {e}", exc_info=True)

        with self._lock:
            self._end_frames[shot_id] = frame
            if shot_id not in self._shot_order:
                self._shot_order.append(shot_id)
            self._save_index()

        return frame

    def get_end_frame(self, shot_id: str) -> Optional[EndFrame]:
        """获取指定分镜的尾帧"""
        return self._end_frames.get(shot_id)

    def get_prev_end_frame(self, shot_id: str) -> Optional[EndFrame]:
        """获取上一分镜的尾帧（用于帧中继）"""
        if shot_id not in self._shot_order:
            return None
        idx = self._shot_order.index(shot_id)
        if idx <= 0:
            return None  # 第一镜没有上一镜
        prev_shot_id = self._shot_order[idx - 1]
        frame = self._end_frames.get(prev_shot_id)
        if frame and frame.extracted:
            return frame
        return None

    def get_next_end_frame(self, shot_id: str) -> Optional[EndFrame]:
        """获取下一分镜的尾帧（用于首尾帧同时控制）"""
        if shot_id not in self._shot_order:
            return None
        idx = self._shot_order.index(shot_id)
        if idx >= len(self._shot_order) - 1:
            return None
        next_shot_id = self._shot_order[idx + 1]
        frame = self._end_frames.get(next_shot_id)
        if frame and frame.extracted:
            return frame
        return None

    def build_keyframe_params(
        self,
        shot_id: str,
        use_prev_as_first: bool = True,
        use_next_as_last: bool = False,
    ) -> Dict[str, Any]:
        """
        构建Agnes keyframe模式参数。

        Args:
            shot_id: 当前分镜ID
            use_prev_as_first: 是否用上一镜尾帧作为首帧
            use_next_as_last: 是否用下一镜尾帧作为尾帧

        Returns:
            {"mode": "keyframe", "first_frame": "...", "last_frame": "..."}
            如果没有可用帧，返回{"mode": "text"}
        """
        params = {"mode": "text"}
        first_frame = None
        last_frame = None

        if use_prev_as_first:
            prev = self.get_prev_end_frame(shot_id)
            if prev and prev.frame_path:
                first_frame = prev.frame_path

        if use_next_as_last:
            nxt = self.get_next_end_frame(shot_id)
            if nxt and nxt.frame_path:
                last_frame = nxt.frame_path

        if first_frame or last_frame:
            params["mode"] = "keyframe"
            if first_frame:
                params["first_frame"] = first_frame
            if last_frame:
                params["last_frame"] = last_frame

        return params

    def get_relay_chain(self) -> List[Dict[str, Any]]:
        """获取完整的帧中继链路"""
        chain = []
        for i, shot_id in enumerate(self._shot_order):
            frame = self._end_frames.get(shot_id)
            prev_id = self._shot_order[i - 1] if i > 0 else None
            chain.append({
                "shot_id": shot_id,
                "order": i,
                "has_end_frame": frame is not None and frame.extracted,
                "end_frame_path": frame.frame_path if frame else "",
                "relays_from": prev_id,
            })
        return chain

    def clear(self, shot_id: str = ""):
        """清除尾帧（指定分镜或全部）"""
        with self._lock:
            if shot_id:
                if shot_id in self._end_frames:
                    frame = self._end_frames.pop(shot_id)
                    if frame.frame_path and os.path.exists(frame.frame_path):
                        try:
                            os.remove(frame.frame_path)
                        except OSError:
                            pass
                self._save_index()
            else:
                for frame in self._end_frames.values():
                    if frame.frame_path and os.path.exists(frame.frame_path):
                        try:
                            os.remove(frame.frame_path)
                        except OSError:
                            pass
                self._end_frames.clear()
                self._shot_order.clear()
                self._save_index()

    def get_stats(self) -> Dict[str, Any]:
        """获取统计信息"""
        total = len(self._shot_order)
        extracted = sum(1 for f in self._end_frames.values() if f.extracted)
        return {
            "total_shots": total,
            "extracted_frames": extracted,
            "relay_ready": extracted >= 2,
            "chain": self.get_relay_chain(),
        }


# 全局单例
_manager: Optional[FrameRelayManager] = None


def get_frame_relay_manager() -> FrameRelayManager:
    global _manager
    if _manager is None:
        _manager = FrameRelayManager()
    return _manager
