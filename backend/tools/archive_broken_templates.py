# -*- coding: utf-8 -*-
r"""
柚绘 - 把跑不了的模板归档（不是删除）

为什么是归档不是删：
这些工作流能跑的图丢了（采样器一个连线都没有），或者压根没有保存节点，
留在列表里只会让用户点了报错。但节点名、模型名、LoRA 叠法、分辨率这些
参数知识还在文件里，删了就真没了，所以整份挪到 _archive/ 下面。

归档区不参与模板列表（workflow_manager 会跳过 _archive）。

用法（backend 目录）：
    & "..\python_env\python.exe" tools\archive_broken_templates.py --dry-run
    & "..\python_env\python.exe" tools\archive_broken_templates.py
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from typing import Dict, List, Tuple

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEMPLATE_DIR = os.path.join(BACKEND_DIR, "workflow_engine", "workflow_templates")
ARCHIVE_DIR = os.path.join(TEMPLATE_DIR, "_archive")

FOLDER_NO_LINK = "01-连线丢失"
FOLDER_NO_OUTPUT = "02-缺保存节点"


def classify(reasons: List[str]) -> str:
    text = " ".join(reasons)
    if "没有任何连线" in text:
        return FOLDER_NO_LINK
    if "没有找到保存" in text:
        return FOLDER_NO_OUTPUT
    return "03-其他"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    targets: List[Tuple[str, str]] = []
    for base, dirs, names in os.walk(TEMPLATE_DIR):
        # 已经在归档区里的不再处理
        dirs[:] = [d for d in dirs if os.path.join(base, d) != ARCHIVE_DIR]
        for name in names:
            if not name.endswith(".json"):
                continue
            path = os.path.join(base, name)
            try:
                with open(path, encoding="utf-8") as f:
                    data = json.load(f)
            except Exception:
                continue
            if "workflow" not in data:
                continue
            if data.get("executable", True):
                continue
            rel = os.path.relpath(path, TEMPLATE_DIR)
            targets.append((path, classify(data.get("blocked_reason") or [])))

    print(f"待归档: {len(targets)}")
    buckets: Dict[str, int] = {}
    for _path, folder in targets:
        buckets[folder] = buckets.get(folder, 0) + 1
    print("分类:", buckets)

    if args.dry_run:
        for path, folder in targets[:8]:
            print(f"  [{folder}] {os.path.relpath(path, TEMPLATE_DIR)}")
        return 0

    moved = 0
    for path, folder in targets:
        rel = os.path.relpath(path, TEMPLATE_DIR)
        dest = os.path.join(ARCHIVE_DIR, folder, rel)
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        shutil.move(path, dest)
        moved += 1

    print(f"已归档: {moved} → {os.path.relpath(ARCHIVE_DIR, TEMPLATE_DIR)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
