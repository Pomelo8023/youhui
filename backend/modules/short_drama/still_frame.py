# -*- coding: utf-8 -*-
"""
柚绘 - 先静帧、后开拍

每一步先出一张静帧（构图/人物/光线都定死），用户确认后才允许拿它当首帧去生视频。
理由很实在：图便宜、视频贵；图不满意重抽一张，别等视频出来才发现人不对、景不对。
"""
import base64
import mimetypes
import re
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from adapters.agnes_service import get_agnes_service
from core.runtime_paths import app_root, writable_dir

STILLS_SUBDIR = "data/stills"


def _safe(text: str, limit: int = 60) -> str:
    cleaned = re.sub(r"[^\w\u4e00-\u9fa5-]", "_", text or "").strip("_")
    return (cleaned or "shot")[:limit]


def _characters_lines(project, shot: Dict[str, Any]) -> List[str]:
    """把出场角色的外观写成一句句锚点，避免每镜脸在飘"""
    names = shot.get("characters") or []
    lines: List[str] = []
    for c in getattr(project, "characters", []) or []:
        if names and c.get("name") not in names:
            continue
        parts = [c.get("appearance", ""), c.get("clothing", "")]
        desc = "，".join([p for p in parts if p])
        if desc:
            lines.append(f"{c.get('name', '角色')}：{desc}")
    return lines


def _character_ref_images(project, shot: Dict[str, Any], limit: int = 4) -> List[str]:
    """取本镜出场角色的参考图，转成 API 能吃的形式（本地路径 → data URI）"""
    names = shot.get("characters") or []
    refs: List[str] = []
    for c in getattr(project, "characters", []) or []:
        if names and c.get("name") not in names:
            continue
        for url in (c.get("referenceImages") or c.get("reference_images") or [])[:2]:
            value = to_first_frame_value(url)
            if value:
                refs.append(value)
        if len(refs) >= limit:
            break
    return refs[:limit]


def build_still_prompt(project, shot: Dict[str, Any]) -> str:
    chunks: List[str] = []
    prompt = (shot.get("prompt") or "").strip()
    if prompt:
        chunks.append(prompt)
    if shot.get("action"):
        chunks.append(f"动作：{shot['action']}")
    if shot.get("scene"):
        chunks.append(f"场景：{shot['scene']}")
    if shot.get("shotSize"):
        chunks.append(f"景别：{shot['shotSize']}")
    if shot.get("cameraAngle"):
        chunks.append(f"机位：{shot['cameraAngle']}")

    chars = _characters_lines(project, shot)
    if chars:
        chunks.append("人物设定：" + "；".join(chars))

    style = getattr(project, "style_prompt", "") or ""
    if style:
        chunks.append(f"画风：{style}")

    chunks.append("电影感静帧，构图完整，人物面部清晰，光线自然，不要文字、水印、分屏")
    return "。".join(chunks)


def generate_still(project, shot: Dict[str, Any], size: str = "2K") -> Dict[str, Any]:
    prompt = build_still_prompt(project, shot)
    if len(prompt) < 8:
        return {"success": False, "error": "这一镜还没有画面描述，先写点内容再出静帧"}

    service = get_agnes_service()
    if not service.is_available:
        return {"success": False, "error": "没有可用的 Agnes API Key，先到「设置 → 模型设置」里填一个"}

    ratio = "9:16" if (getattr(project, "aspect_ratio", "") or "").startswith("9") else "16:9"

    # 带上本镜出场角色的参考图，静帧才会是同一个人；没有参考图就纯文生图
    ref_images = _character_ref_images(project, shot)
    try:
        out = service.image.generate(prompt=prompt, size=size, ratio=ratio, images=ref_images or None)
    except Exception as e:
        return {"success": False, "error": f"静帧生成失败：{e}"}

    local_path = out.get("local_path")
    remote_url = out.get("url") or ""
    url = ""
    if local_path and Path(local_path).exists():
        target_dir = writable_dir(STILLS_SUBDIR)
        filename = f"{_safe(project.project_id, 20)}_{shot.get('index', 0)}_{int(time.time())}.png"
        target = target_dir / filename
        try:
            target.write_bytes(Path(local_path).read_bytes())
            url = f"/{STILLS_SUBDIR}/{filename}"
        except Exception:
            url = ""
    if not url and remote_url:
        url = remote_url
    if not url:
        return {"success": False, "error": "模型返回了空结果，重试一次看看"}

    return {"success": True, "url": url, "prompt": prompt, "remote_url": remote_url}


def to_first_frame_value(value: str) -> Optional[str]:
    """把镜头里的首帧/静帧转成模型能吃的值

    /data/... 这种本机路径云端拿不到，读文件转 data URI；http(s) 原样返回。
    """
    value = (value or "").strip()
    if not value:
        return None
    if value.startswith(("http://", "https://", "data:")):
        return value
    rel = value.lstrip("/")
    path = app_root() / rel
    if not path.exists():
        return None
    mime = mimetypes.guess_type(path.name)[0] or "image/png"
    try:
        payload = base64.b64encode(path.read_bytes()).decode("ascii")
    except Exception:
        return None
    return f"data:{mime};base64,{payload}"


def gate_message(project, indexes: List[int]) -> Optional[str]:
    """列出还没确认静帧的镜头，给前端一句可直接显示的话"""
    missing = []
    for i in indexes:
        if i < 0 or i >= len(project.shots):
            continue
        shot = project.shots[i]
        if not (shot.get("still_confirmed") and (shot.get("still_url") or shot.get("first_frame"))):
            missing.append(i + 1)
    if not missing:
        return None
    shown = "、".join(str(x) for x in missing[:6])
    more = " 等" if len(missing) > 6 else ""
    return f"镜头 {shown}{more} 还没确认静帧：先出静帧、确认画面，再开拍（图便宜视频贵）"
