# -*- coding: utf-8 -*-
"""
柚绘 - 视频扩展（多镜头衔接）
自动把多个短镜头接成长视频
"""
import os
import logging
from typing import List, Dict

logger = logging.getLogger(__name__)


class VideoExtender:
    """视频扩展器：用上一镜头最后一帧作为下一镜头首帧"""

    def __init__(self):
        self.shots = []

    def add_shot(self, prompt: str, first_frame: str = "", duration: int = 5):
        """
        添加一个镜头

        参数:
            prompt: 镜头提示词
            first_frame: 首帧图路径（第一个镜头可以没有）
            duration: 镜头时长（秒）
        """
        self.shots.append({
            "prompt": prompt,
            "first_frame": first_frame,
            "duration": duration,
            "output": None,
        })

    def get_next_first_frame(self, shot_index: int) -> str:
        """
        获取下一镜头的首帧 = 上一镜头的最后一帧
        """
        if shot_index == 0:
            return self.shots[0].get("first_frame", "")

        prev_shot = self.shots[shot_index - 1]
        if prev_shot.get("output"):
            # 从输出视频中提取最后一帧
            return self._extract_last_frame(prev_shot["output"])

        return ""

    def _extract_last_frame(self, video_path: str) -> str:
        """用 ffmpeg 提取视频最后一帧，失败时返回空串（让调用方按无首帧继续）"""
        if not video_path or not os.path.isfile(video_path):
            return ""
        output_path = os.path.splitext(video_path)[0] + "_last_frame.png"
        try:
            from core.config import get_config
            ffmpeg = getattr(get_config(), "ffmpeg_path", "") or "ffmpeg"
            import subprocess
            subprocess.run(
                [ffmpeg, "-y", "-sseof", "-1", "-i", video_path,
                 "-update", "1", "-frames:v", "1", "-q:v", "2", output_path],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=30,
                check=False,
            )
        except Exception as exc:  # noqa: BLE001
            logger.warning(f"提取最后一帧失败: {video_path}: {exc}")
            return ""
        if os.path.isfile(output_path) and os.path.getsize(output_path) > 0:
            logger.info(f"提取最后一帧: {video_path} → {output_path}")
            return output_path
        return ""

    def get_plan(self) -> List[Dict]:
        """
        生成执行计划
        """
        plan = []
        for i, shot in enumerate(self.shots):
            first_frame = self.get_next_first_frame(i)
            plan.append({
                "shot_index": i,
                "prompt": shot["prompt"],
                "first_frame": first_frame,
                "is_first_shot": i == 0,
                "is_extending": i > 0,
            })
        return plan


if __name__ == "__main__":
    # 测试
    extender = VideoExtender()
    extender.add_shot("女人走进房间", first_frame="scene1.png", duration=5)
    extender.add_shot("女人走到窗前", duration=5)
    extender.add_shot("女人转身回头", duration=5)

    print("=== 视频扩展计划 ===")
    for step in extender.get_plan():
        print(f"  镜头 {step['shot_index']}: {step['prompt']}")
        print(f"    首帧: {step['first_frame'] or '无（第一个镜头）'}")
        print(f"    类型: {'起始' if step['is_first_shot'] else '衔接'}")
