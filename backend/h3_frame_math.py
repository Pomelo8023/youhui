# -*- coding: utf-8 -*-
"""H3 帧网格纯函数单一实现（adapters/core.py 与 h3_five_mode/continuation.py 共用）"""

import math

FPS = 24
H3_FRAME_BASE = 5
H3_FRAME_STRIDE = 17


def align_h3_frame_count(duration_seconds) -> int:
    """将请求时长转换为H3有效的帧数（5 + 17k）"""
    if duration_seconds <= 0:
        raise ValueError("duration_seconds must be greater than zero")
    requested_frames = math.ceil(float(duration_seconds) * FPS)
    grid_index = max(0, math.ceil((requested_frames - H3_FRAME_BASE) / H3_FRAME_STRIDE))
    return H3_FRAME_BASE + H3_FRAME_STRIDE * grid_index
