# -*- coding: utf-8 -*-
"""
柚绘 - 角色五视图（转面）参考表

一次生成"同一个人"的五个角度，作为后续每个镜头的身份锚点：
正身 / 正面特写 / 左侧脸 / 右侧脸 / 背面。
落盘到 data/characters/sheets/ 供前端 /data/... 直接显示，也能直接被生成流程当参考图。
"""
import re
import shutil
import time
from typing import Any, Dict, Optional

from adapters.agnes_service import get_agnes_service
from core.runtime_paths import writable_dir

SHEET_PROMPT = (
    "A character turnaround reference sheet on a clean white background, "
    "showing the SAME character in 5 equal panels arranged horizontally: "
    "[full body front view], [close-up face front], [left profile], [right profile], [back view]. "
    "Exactly the same face, hairstyle, clothing and colors across all 5 panels, no extra characters, no text. "
    "Character description: {desc}.{style}"
    " Clean orthographic reference sheet style, even lighting, no shadows, plain background."
)


def _safe_name(name: str) -> str:
    cleaned = re.sub(r"[^\w\u4e00-\u9fa5-]", "_", name or "").strip("_")
    return (cleaned or "character")[:40]


def generate_character_sheet(
    description: str,
    name: str = "",
    style: str = "",
    size: str = "2K",
    ratio: str = "21:9",
) -> Dict[str, Any]:
    """生成角色五视图参考表

    Returns:
        {"success": True, "local_url": "/data/characters/sheets/xxx.png", "remote_url": "https://..."}
        失败时 {"success": False, "error": "..."}
    """
    desc = (description or "").strip()
    if not desc:
        return {"success": False, "error": "先写一句角色外貌描述，比如：短发、米色风衣、20 岁女生"}

    service = get_agnes_service()
    if not service.is_available:
        return {"success": False, "error": "没有可用的 Agnes API Key，先到「设置 → 模型设置」里填一个"}

    prompt = SHEET_PROMPT.format(desc=desc, style=f" Art style: {style}." if style else "")
    try:
        out = service.image.generate(prompt=prompt, size=size, ratio=ratio)
    except Exception as e:  # 网络 / 额度 / 内容审核
        return {"success": False, "error": f"五视图生成失败：{e}"}

    local_path: Optional[str] = out.get("local_path")
    remote_url = out.get("url") or ""
    local_url = ""
    if local_path:
        try:
            target_dir = writable_dir("data/characters/sheets")
            filename = f"{_safe_name(name)}_{int(time.time())}.png"
            shutil.copyfile(local_path, target_dir / filename)
            local_url = f"/data/characters/sheets/{filename}"
        except Exception:
            local_url = ""

    if not local_url and not remote_url:
        return {"success": False, "error": "模型返回了空结果，重试一次看看"}

    return {
        "success": True,
        "local_url": local_url,
        "remote_url": remote_url,
        "prompt": prompt,
    }
