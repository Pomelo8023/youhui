# -*- coding: utf-8 -*-
"""
柚绘 - 字幕烧录模块
用 ffmpeg 把对话字幕烧到视频上（红果短剧必备）
"""
import os
import logging
import subprocess
from pathlib import Path
from typing import List, Dict, Optional

logger = logging.getLogger(__name__)


def generate_srt(shots: List[Dict], output_path: str) -> str:
    """
    根据分镜列表生成 SRT 字幕文件
    shots: [{index, dialogue, start_time, end_time}]
    """
    lines = []
    for i, shot in enumerate(shots, 1):
        if not shot.get("dialogue"):
            continue
        start = shot.get("start_time", i * 5)
        end = shot.get("end_time", (i + 1) * 5)
        lines.append(f"{i}")
        lines.append(f"{_fmt_srt(start)} --> {_fmt_srt(end)}")
        lines.append(shot["dialogue"])
        lines.append("")

    Path(output_path).write_text("\n".join(lines), encoding="utf-8")
    return output_path


def _fmt_srt(seconds: float) -> str:
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = int(seconds % 60)
    ms = int((seconds % 1) * 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def burn_subtitles(video_path: str, srt_path: str, output_path: Optional[str] = None,
                   font_size: int = 24, font_color: str = "white", outline: int = 2) -> str:
    """
    用 ffmpeg 把字幕烧到视频上
    """
    if output_path is None:
        p = Path(video_path)
        output_path = str(p.parent / f"{p.stem}_with_subs{p.suffix}")

    # ffmpeg subtitles filter（Windows 路径需要转义）
    srt_escaped = str(Path(srt_path).resolve()).replace("\\", "/").replace(":", "\\:")
    vf = f"subtitles='{srt_escaped}':force_style='FontSize={font_size},PrimaryColour=&H00{font_color},Outline={outline}'"

    cmd = [
        "ffmpeg", "-y",
        "-i", video_path,
        "-vf", vf,
        "-c:a", "copy",
        output_path
    ]

    try:
        subprocess.run(cmd, check=True, capture_output=True, timeout=300)
        logger.info(f"字幕烧录完成: {output_path}")
        return output_path
    except FileNotFoundError:
        logger.warning("ffmpeg 未安装，跳过字幕烧录")
        return video_path
    except subprocess.CalledProcessError as e:
        logger.error(f"字幕烧录失败: {e.stderr.decode(errors='ignore')[:200]}")
        return video_path


if __name__ == "__main__":
    # 测试
    test_shots = [
        {"index": 1, "dialogue": "你疯了？", "start_time": 0, "end_time": 5},
        {"index": 2, "dialogue": "我没疯，我清醒得很。", "start_time": 5, "end_time": 10},
    ]
    srt = generate_srt(test_shots, "test.srt")
    print(f"SRT 已生成: {srt}")
    print(Path(srt).read_text(encoding="utf-8"))
