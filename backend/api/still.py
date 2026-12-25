# -*- coding: utf-8 -*-
"""柚绘 - 静帧生成（先静帧、后开拍）

前端把这一镜的提示词、参考图（角色锚点）丢过来，出一张静帧落盘到 data/stills，
返回可直接显示的 /data/stills/xxx.png。确认后再拿它当首帧去生视频。
"""
import time
import re
from typing import List, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from adapters.agnes_service import get_agnes_service
from core.runtime_paths import writable_dir

router = APIRouter(prefix="/still", tags=["静帧"])


class StillRequest(BaseModel):
    prompt: str
    ratio: str = "9:16"
    size: str = "2K"
    name: str = ""
    images: Optional[List[str]] = None


def _safe(text: str) -> str:
    cleaned = re.sub(r"[^\w\u4e00-\u9fa5-]", "_", text or "").strip("_")
    return (cleaned or "shot")[:40]


@router.post("")
def make_still(req: StillRequest):
    prompt = (req.prompt or "").strip()
    if len(prompt) < 4:
        raise HTTPException(400, "这一镜还没有画面描述，先写点内容再出静帧")

    service = get_agnes_service()
    if not service.is_available:
        raise HTTPException(400, "没有可用的 Agnes API Key，先到「设置 → 模型设置」里填一个")

    ratio = req.ratio if req.ratio in ("16:9", "9:16", "1:1", "4:3", "3:4", "21:9") else "9:16"
    try:
        out = service.image.generate(
            prompt=prompt, size=req.size, ratio=ratio, images=req.images or None
        )
    except Exception as e:
        raise HTTPException(400, f"静帧生成失败：{e}")

    local_path = out.get("local_path")
    url = ""
    if local_path:
        try:
            from pathlib import Path
            target_dir = writable_dir("data/stills")
            filename = f"{_safe(req.name)}_{int(time.time())}.png"
            (target_dir / filename).write_bytes(Path(local_path).read_bytes())
            url = f"/data/stills/{filename}"
        except Exception:
            url = ""
    if not url:
        url = out.get("url") or ""
    if not url:
        raise HTTPException(400, "模型返回了空结果，重试一次看看")

    return {"success": True, "url": url, "remote_url": out.get("url") or "", "prompt": prompt}
