# -*- coding: utf-8 -*-
"""pytest 会话级路径引导：保证任意单个测试文件也能直接运行。"""

import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
EXTRA_PATHS = (
    BACKEND_DIR,
    BACKEND_DIR / "modules",
)
for item in reversed(EXTRA_PATHS):
    value = str(item)
    if value not in sys.path:
        sys.path.insert(0, value)
