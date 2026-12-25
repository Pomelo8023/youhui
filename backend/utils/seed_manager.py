# -*- coding: utf-8 -*-
"""
柚绘 - 全局种子管理（防漂移）
项目级统一 seed，所有镜头默认继承：effective_seed = global_seed + shot_index
用户可在设置页改 global_seed，也可对单个镜头覆盖。
"""
import threading
import secrets
from typing import Optional

_lock = threading.Lock()
_global_seed: Optional[int] = None  # None = 未设置，每次随机


def get_global_seed() -> Optional[int]:
    """获取当前全局种子，None 表示未启用"""
    return _global_seed


def set_global_seed(seed: Optional[int]) -> int:
    """设置全局种子，传 None 表示关闭统一种子（每次随机）"""
    global _global_seed
    with _lock:
        if seed is None:
            _global_seed = None
        else:
            _global_seed = int(seed)
    return _global_seed if _global_seed is not None else -1


def random_seed() -> int:
    """生成一个随机种子（用户点"随机"按钮用）"""
    return secrets.randbits(31)


def resolve_seed(explicit_seed: Optional[int], shot_index: int = 0) -> Optional[int]:
    """
    解析最终使用的 seed。
    优先级：
      1. 用户显式传了 seed（>=0），用它
      2. 全局 seed 已设置，用 global_seed + shot_index
      3. 都没有，返回 None（让模型自己随机）
    """
    if explicit_seed is not None and explicit_seed >= 0:
        return explicit_seed
    if _global_seed is not None:
        return (_global_seed + shot_index) & 0x7FFFFFFF  # 保证非负 int31
    return None
