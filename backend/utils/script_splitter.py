# -*- coding: utf-8 -*-
"""
柚绘 - 从小说/剧本自动拆分镜
输入一段小说文本，用 agnes-3.0-flash 拆成多个镜头。
"""
import os
import json
import requests
from typing import List, Dict, Any, Optional

MODEL = "agnes-3.0-flash"
BASE_URL = "https://apihub.agnes-ai.com/v1"

SYSTEM = """你是一名专业AI短剧分镜师。用户会给你一段小说/剧本文本。
你要把它拆成多个镜头，每个镜头 4-6 秒，画面独立。
严格返回 JSON 数组，不要解释：
[
  {
    "title": "镜头标题（如：开场-主角出场）",
    "prompt": "英文/中文画面描述，包含人物动作、场景、光照、运镜、风格关键词",
    "dialogue": "台词或旁白，没有就空字符串",
    "action": "人物动作描述",
    "scene": "场景名",
    "characters": ["出场角色名"],
    "style": "本镜头风格关键词（如：电影感、暖色调、赛博朋克）"
  }
]
要求：
- 每段小说拆成 5-15 个镜头
- prompt 要具体可视化，不要抽象
- 保留原文的关键情节
- 【风格继承】从第2个镜头开始，style 字段必须继承前一个镜头的风格，保持整部短剧画风统一
- 【角色一致】同一角色在不同镜头的外貌描述必须完全一致
"""


def _load_key() -> Optional[str]:
    k = os.environ.get("AGNES_API_KEY")
    if k:
        return k
    # 走统一密钥池：打包后密钥池在 exe 同级，直接拼 backend 路径会读不到
    try:
        from utils.key_pool import get_key_pool

        return get_key_pool().get_current_key() or None
    except Exception:
        return None


def split_script_to_shots(text: str, max_shots: int = 12, timeout: int = 120) -> Dict[str, Any]:
    key = _load_key()
    if not key:
        return {"success": False, "error": "未配置 Agnes API Key"}

    headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
    body = {
        "model": MODEL,
        "messages": [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": f"把下面这段文本拆成最多 {max_shots} 个镜头，返回 JSON 数组：\n\n{text}"},
        ],
        "temperature": 0.7,
        "max_tokens": 4000,
    }
    try:
        r = requests.post(f"{BASE_URL}/chat/completions", headers=headers, json=body, timeout=timeout)
        r.raise_for_status()
        payload = r.json()
        content = payload["choices"][0]["message"]["content"]
        # 解析 JSON
        clean = content.strip()
        if clean.startswith("```"):
            clean = clean.split("\n", 1)[1] if "\n" in clean else clean.strip("`")
            if clean.endswith("```"):
                clean = clean.rsplit("```", 1)[0]
        shots = json.loads(clean.strip())
        if not isinstance(shots, list):
            shots = [shots]
        return {"success": True, "shots": shots}
    except Exception as e:
        return {"success": False, "error": str(e)}
