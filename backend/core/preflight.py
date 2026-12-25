# -*- coding: utf-8 -*-
"""
提交前体检：把"跑到一半才炸"的问题提前到提交那一刻暴露。

包含三件事：
1. 显存档位判定（读 ComfyUI /system_stats 的 vram_free），给出推荐分辨率/时长
2. 工作流模板前置校验（模型是否齐全、节点是否装了），带缓存，避免每次提交都拉 object_info
3. ComfyUI history 清理（跑多了 /history 会一直涨）
"""

from __future__ import annotations

import threading
import time
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from utils import get_logger

logger = get_logger("core.preflight")

# 工作流校验缓存：path -> (时间戳, 结果)
_VALIDATE_CACHE: Dict[str, Tuple[float, Dict[str, Any]]] = {}
_CACHE_TTL = 300.0
_CACHE_LOCK = threading.Lock()

# 粗略的显存需求表（单位 MB，单卡 fp8 场景的经验值）
_BASE_NEED_MB = {"480p": 6000, "720p": 10000, "1080p": 16000}
_PER_SECOND_MB = 600


def _http_json(url: str, method: str = "GET", payload: Optional[dict] = None,               timeout: float = 3.0) -> Optional[Any]:
    import json
    import urllib.request

    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(
        url, data=data, method=method,
        headers={"Content-Type": "application/json"} if data else {},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8")
            return json.loads(body) if body else {}
    except Exception:  # noqa: BLE001
        return None


# ==================== 1. 显存档位 ====================

def comfyui_capacity(comfyui_url: str, timeout: float = 3.0) -> Dict[str, Any]:
    """
    读显存余量并给出档位建议。
    返回 {status, vram_total_mb, vram_free_mb, tier, recommend:{resolution,duration}}
    """
    if not comfyui_url:
        return {"status": "unknown", "message": "未配置 ComfyUI 地址", "tier": "unknown"}

    stats = _http_json(f"{comfyui_url.rstrip('/')}/system_stats", timeout=timeout)
    if not isinstance(stats, dict):
        return {"status": "offline", "message": "ComfyUI 未连接，无法读取显存", "tier": "unknown"}

    devices = stats.get("devices") or []
    dev = devices[0] if devices and isinstance(devices[0], dict) else {}
    total = int(dev.get("vram_total") or 0) // (1024 * 1024)
    free = int(dev.get("vram_free") or 0) // (1024 * 1024)
    name = dev.get("name") or "未知显卡"
    dev_type = str(dev.get("type") or "").lower()

    # CPU 模式：ComfyUI 会把系统内存报成 vram_total/free（type=cpu），
    # 不能当显存去拦人，否则 16G 内存机器会被误判“显存不足”
    if dev_type == "cpu" or str(name).lower() == "cpu":
        return {
            "status": "unknown",
            "message": "ComfyUI 运行在 CPU 模式，跳过显存判断",
            "tier": "unknown",
            "recommend": {"resolution": "480p", "duration": 5},
        }

    # 没有显卡信息（老版本不报 devices）时不能当成显存为 0 去拦人
    if total <= 0 and free <= 0:
        return {
            "status": "unknown",
            "message": "ComfyUI 未上报显卡信息（可能是 CPU 模式），跳过显存判断",
            "tier": "unknown",
            "recommend": {"resolution": "480p", "duration": 5},
        }

    # 档位按"可用显存"判，不按标称显存：标称 24G 但被别的进程占了 18G 一样跑不动 720P
    usable = free or total
    if usable >= 12000:
        tier, recommend = "high", {"resolution": "720p", "duration": 5}
    elif usable >= 7000:
        tier, recommend = "mid", {"resolution": "480p", "duration": 5}
    else:
        tier, recommend = "low", {"resolution": "480p", "duration": 3}

    return {
        "status": "ok",
        "device": name,
        "vram_total_mb": total,
        "vram_free_mb": free,
        "tier": tier,
        "recommend": recommend,
        "message": f"{name} 可用显存约 {usable} MB，建议 {recommend['resolution']} / {recommend['duration']} 秒",
    }


def _normalize_resolution(resolution: str) -> str:
    r = (resolution or "").lower()
    if "1080" in r:
        return "1080p"
    if "720" in r:
        return "720p"
    return "480p"


def estimate_need_mb(resolution: str, duration: int) -> int:
    base = _BASE_NEED_MB[_normalize_resolution(resolution)]
    return base + max(0, int(duration or 5) - 5) * _PER_SECOND_MB


def check_vram_for_request(comfyui_url: str, resolution: str, duration: int) -> Dict[str, Any]:
    """
    判断这次请求的显存够不够。
    返回 {ok, level: ok|warn|block, message, need_mb, free_mb, recommend}
    """
    cap = comfyui_capacity(comfyui_url)
    if cap.get("status") != "ok":
        # 读不到显存不能拦人，交给上层连通性预检处理
        return {"ok": True, "level": "unknown", "message": cap.get("message", ""), "recommend": None}

    free = int(cap.get("vram_free_mb") or 0)
    need = estimate_need_mb(resolution, duration)
    rec = cap.get("recommend") or {}
    same_as_recommend = (rec.get("resolution") == _normalize_resolution(resolution)
                         and int(rec.get("duration") or 0) == int(duration or 0))
    tip = "" if same_as_recommend else (
        f"建议改成 {rec.get('resolution')} / {rec.get('duration')} 秒，"
    )
    if free >= need:
        return {"ok": True, "level": "ok", "need_mb": need, "free_mb": free,
                "message": "", "recommend": cap.get("recommend")}
    if free >= need * 0.8:
        return {"ok": True, "level": "warn", "need_mb": need, "free_mb": free,
                "message": f"显存偏紧：本次约需 {need} MB，当前可用 {free} MB，可能需要更久或分块解码",
                "recommend": cap.get("recommend")}
    return {
        "ok": False, "level": "block", "need_mb": need, "free_mb": free,
        "message": (f"显存不足：{_normalize_resolution(resolution)} / {duration} 秒约需 {need} MB，"
                    f"当前可用 {free} MB。{tip}或关掉占用显存的程序后重试"),
        "recommend": cap.get("recommend"),
    }


# ==================== 2. 工作流模板前置校验 ====================

def preflight_template(template: Dict[str, Any], comfyui_url: str,
                       comfyui_base_dir: str = "") -> Dict[str, Any]:
    """
    校验工作流模板依赖是否齐全（带 5 分钟缓存）。
    返回 {ok, level, message, missing_models, unknown_nodes}
    """
    if not isinstance(template, dict) or not template:
        return {"ok": True, "level": "unknown", "message": "", "missing_models": {}, "unknown_nodes": []}

    key = str(template.get("id") or template.get("name") or id(template))
    now = time.time()
    with _CACHE_LOCK:
        cached = _VALIDATE_CACHE.get(key)
    if cached and now - cached[0] < _CACHE_TTL:
        result = cached[1]
    else:
        try:
            from core.diagnostics import validate_workflow
            result = validate_workflow(template, comfyui_url=comfyui_url,
                                       comfyui_base_dir=comfyui_base_dir or None)
        except Exception as e:  # noqa: BLE001
            logger.debug(f"[preflight] 模板校验跳过（{key}）: {e}")
            result = {"ok": True, "issues": [], "missing_models": {}, "nodes": 0}
        with _CACHE_LOCK:
            _VALIDATE_CACHE[key] = (now, result)

    missing = result.get("missing_models") or {}
    unknown = [i.get("message", "") for i in (result.get("issues") or [])
               if i.get("code") == "unknown_node"]

    if missing:
        parts = [f"{cat}: {', '.join(names)}" for cat, names in missing.items()]
        return {
            "ok": False, "level": "block",
            "message": "工作流缺少模型文件 —— " + "；".join(parts) +
                       "（把模型放到 ComfyUI/models/ 对应目录后重试）",
            "missing_models": missing, "unknown_nodes": unknown,
        }
    if unknown:
        return {
            "ok": False, "level": "block",
            "message": "ComfyUI 缺少自定义节点 —— " + "；".join(unknown) +
                       "（在 ComfyUI Manager 里安装缺失节点）",
            "missing_models": {}, "unknown_nodes": unknown,
        }
    return {"ok": True, "level": "ok", "message": "", "missing_models": {}, "unknown_nodes": []}


def clear_validate_cache() -> None:
    with _CACHE_LOCK:
        _VALIDATE_CACHE.clear()


# ==================== 3. 生成前一键预检 ====================

def generation_preflight(
    comfyui_url: str,
    resolution: str = "480p",
    duration: int = 5,
    model_id: str = "",
    timeout: float = 2.5,
) -> Dict[str, Any]:
    """提交生成前给前端用的轻量预检。

    - 云端/可灵模型直接通过，不探 ComfyUI
    - 本地模型检查 ComfyUI 是否在线、队列/显存是否紧张
    - 始终不抛异常：预检失败不应拦住用户“仍然尝试”
    """
    is_local = bool(model_id) and "cloud" not in (model_id or "").lower()
    result: Dict[str, Any] = {
        "ready": True,
        "is_local": is_local,
        "blockers": [],
        "warnings": [],
        "checks": [],
        "resolution": resolution,
        "duration": duration,
        "model_id": model_id,
    }
    if not is_local:
        return result

    try:
        from core.diagnostics import check_comfyui
        comfy = check_comfyui(comfyui_url, timeout=timeout)
        result["checks"].append({
            "key": "comfyui",
            "name": "ComfyUI 服务",
            "status": comfy.get("status", "warn"),
            "message": comfy.get("message", ""),
            "hint": comfy.get("hint", ""),
            "version": comfy.get("version"),
            "queue": comfy.get("queue"),
            "device": comfy.get("device"),
        })
        if comfy.get("status") == "error":
            result["blockers"].append(
                f"{comfy.get('message', 'ComfyUI 未就绪')}。{comfy.get('hint', '')}".strip()
            )
            result["ready"] = False
            return result
        for warn in comfy.get("warnings") or []:
            result["warnings"].append(str(warn))
    except Exception as e:  # noqa: BLE001
        result["warnings"].append(f"ComfyUI 预检跳过：{e}")
        return result

    try:
        vram = check_vram_for_request(comfyui_url, resolution, duration)
        level = vram.get("level", "unknown")
        result["checks"].append({
            "key": "vram",
            "name": "显存预检",
            "status": "ok" if level in ("ok", "unknown") else ("warn" if level == "warn" else "error"),
            "message": vram.get("message") or (
                f"约需 {vram.get('need_mb', '?')} MB，当前可用 {vram.get('free_mb', '?')} MB"
                if vram.get("need_mb") else "显存信息不可用，跳过判断"
            ),
            "hint": "",
        })
        if level == "block":
            result["blockers"].append(vram.get("message") or "显存不足")
        elif level == "warn" and vram.get("message"):
            result["warnings"].append(vram["message"])
    except Exception as e:  # noqa: BLE001
        result["warnings"].append(f"显存预检跳过：{e}")

    result["ready"] = not result["blockers"]
    return result


# ==================== 4. history 清理 ====================

_HISTORY_CLEAR_EVERY = 20  # 每完成 20 个任务清一次
_finished_counter = 0


def note_task_finished(comfyui_url: str) -> None:
    """任务结束时调用；累计到阈值就清一次 ComfyUI history，防止无限膨胀"""
    global _finished_counter
    _finished_counter += 1
    if _finished_counter < _HISTORY_CLEAR_EVERY:
        return
    _finished_counter = 0
    clear_history(comfyui_url)


def clear_history(comfyui_url: str) -> bool:
    """清空 ComfyUI 已完成记录的 history（不影响正在跑的任务）"""
    if not comfyui_url:
        return False
    ok = _http_json(f"{comfyui_url.rstrip('/')}/history", method="POST",
                    payload={"clear": True}, timeout=5.0) is not None
    if ok:
        logger.info("[preflight] 已清理 ComfyUI history")
    return ok


def free_comfyui_memory(comfyui_url: str) -> bool:
    """让 ComfyUI 卸载模型、回收显存（失败重试前先清场，避免接着 OOM）"""
    if not comfyui_url:
        return False
    ok = _http_json(f"{comfyui_url.rstrip('/')}/free", method="POST",
                    payload={"unload_models": True, "free_memory": True}, timeout=10.0) is not None
    if ok:
        logger.info("[preflight] 已请求 ComfyUI 释放显存")
    return ok
