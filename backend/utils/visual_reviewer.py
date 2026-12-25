# -*- coding: utf-8 -*-
"""
柚绘 - 视觉自动质检
生成完成后用 agnes-3.0-flash 多模态检查：
  - 是否符合提示词
  - 是否有畸形肢体 / 穿模 / 多余手指
  - 角色/场景是否与描述一致
不通过自动标红，给出问题清单。
"""
import os
import logging
import requests
from typing import Optional, List, Dict, Any

log = logging.getLogger(__name__)

MODEL = "agnes-3.0-flash"
BASE_URL = "https://apihub.agnes-ai.com/v1"

REVIEW_SYSTEM = (
    "你是一名严格的AI视频/图像质检官。用户会给你一张生成结果图（首帧或抽帧）和对应提示词。"
    "你要判断：\n"
    "1. 画面主体是否与提示词一致\n"
    "2. 是否有明显畸形（多余手指、扭曲肢体、穿模、面部崩坏）\n"
    "3. 是否有乱码文字、水印、Logo 穿帮\n"
    "4. 构图/光照是否合理\n"
    "严格按 JSON 返回，不要解释。"
)

REVIEW_PROMPT_TEMPLATE = (
    "提示词：{prompt}\n\n"
    "请检查这张生成结果。返回 JSON：\n"
    "{{\"passed\": true/false, \"score\": 0-100, \"issues\": [\"问题1\",\"问题2\"], \"summary\": \"一句话总结\"}}"
)


def _load_api_key() -> Optional[str]:
    # 优先环境变量
    k = os.environ.get("AGNES_API_KEY")
    if k:
        return k
    # 统一走密钥池（打包后密钥池在 exe 同级）
    try:
        from utils.key_pool import get_key_pool

        return get_key_pool().get_current_key() or None
    except Exception as e:
        log.warning("[VisualReview] 读密钥池失败: %s", e)
        return None


def review_image(image_url: str, prompt: str, timeout: int = 60) -> Dict[str, Any]:
    """
    对单张图做质检。
    返回: {success, passed, score, issues[], summary}
    """
    api_key = _load_api_key()
    if not api_key:
        return {"success": False, "error": "未配置 Agnes API Key", "passed": False, "score": 0, "issues": [], "summary": ""}

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    body = {
        "model": MODEL,
        "messages": [
            {"role": "system", "content": REVIEW_SYSTEM},
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": REVIEW_PROMPT_TEMPLATE.format(prompt=prompt)},
                    {"type": "image_url", "image_url": {"url": image_url}},
                ],
            },
        ],
        "temperature": 0.1,
        "max_tokens": 500,
    }

    try:
        r = requests.post(f"{BASE_URL}/chat/completions", headers=headers, json=body, timeout=timeout)
        r.raise_for_status()
        data = r.json()
        content = data["choices"][0]["message"]["content"]
        # 解析 JSON
        import json as _json
        # 去掉 markdown 代码块
        clean = content.strip()
        if clean.startswith("```"):
            clean = clean.split("\n", 1)[1] if "\n" in clean else clean.strip("`")
            if clean.endswith("```"):
                clean = clean.rsplit("```", 1)[0]
        result = _json.loads(clean.strip())
        return {
            "success": True,
            "passed": bool(result.get("passed", False)),
            "score": int(result.get("score", 0)),
            "issues": result.get("issues", []) or [],
            "summary": result.get("summary", ""),
        }
    except Exception as e:
        log.warning("[VisualReview] 质检失败: %s", e)
        return {"success": False, "error": str(e), "passed": False, "score": 0, "issues": [], "summary": ""}
