# -*- coding: utf-8 -*-
"""ComfyUI 连接管理 API

前端只认这几个接口，不再自己拼地址：
  GET  /api/comfyui/status    三态状态（online / starting / offline / missing）
  POST /api/comfyui/discover  自动扫描（配置地址 → 进程端口 → 常见端口 → 安装目录）
  POST /api/comfyui/start     一键启动（后台拉起，前端轮询 status）
  POST /api/comfyui/free      释放显存
"""

from pathlib import Path
from typing import Any, Dict

import requests
from fastapi import APIRouter, Query
from pydantic import BaseModel

from core.config import get_config, save_config
from utils import comfyui_discovery as discovery
from utils.logger import get_logger

logger = get_logger("api.comfyui")
router = APIRouter(prefix="/api/comfyui", tags=["comfyui"])


class ManualConfig(BaseModel):
    """用户手动指定地址或安装目录（两个都给也行）"""
    url: str = ""
    path: str = ""


@router.get("/status")
def status() -> Dict[str, Any]:
    """ComfyUI 当前状态；前端拿它渲染状态条，失败时自动重试"""
    try:
        return discovery.get_status()
    except Exception as e:  # noqa: BLE001
        logger.error(f"[comfyui] 获取状态失败: {e}")
        return {"state": "missing", "online": False, "message": f"状态检查异常：{e}",
                "can_start": False, "hint": "可点「自动扫描」重试"}


@router.post("/discover")
def discover(deep: bool = Query(True, description="是否连安装目录一起扫（慢一些，但能找回没启动的 ComfyUI）")) -> Dict[str, Any]:
    """自动找 ComfyUI：找到了会自动写进配置，并立刻按新地址连"""
    result = discovery.discover(deep=deep)
    logger.info(f"[comfyui] 扫描完成: found={result.get('found')} url={result.get('url')}")
    return result


@router.post("/config")
def set_config(payload: ManualConfig) -> Dict[str, Any]:
    """手动填地址 / 指定安装目录（自动扫描找不到时的兜底）"""
    cfg = get_config()
    changed = False
    if payload.url:
        url = discovery.normalize_url(payload.url)
        info = discovery.probe(url)
        if not info:
            return {"success": False, "message": f"这个地址连不上 ComfyUI：{url}"}
        cfg.comfyui_url = info["url"]
        changed = True
    if payload.path:
        path = Path(payload.path)
        if not path.is_dir():
            return {"success": False, "message": f"目录不存在：{path}"}
        cfg.comfyui_path = str(path)
        changed = True
    if changed:
        save_config(cfg)
    return {"success": True, "message": "已保存", "status": discovery.get_status()}


@router.post("/start")
def start(payload: ManualConfig | None = None) -> Dict[str, Any]:
    """一键启动 ComfyUI

    目录能定位到就立刻返回（前端显示"正在启动"，每 5 秒轮询 status），
    定位不到就直接说清楚缺什么，不要让用户等 3 分钟才知道失败。
    """
    install = (payload.path if payload else "") or getattr(get_config(), "comfyui_path", "")
    if install and not Path(install).is_dir():
        install = ""

    if not install:
        found = discovery.find_install_dir(budget=8.0)
        install = str(found) if found else ""

    if not install:
        return {"success": False, "state": "missing",
                "message": "没找到 ComfyUI 安装目录，请先选择目录（含 python_embeded 或 ComfyUI 文件夹）"}

    discovery.start_in_background(install)
    return {"success": True, "state": "starting", "path": install,
            "message": "正在启动 ComfyUI，首次加载节点通常 30~90 秒"}


@router.post("/free")
def free_memory() -> Dict[str, Any]:
    """卸载模型、回收显存（上一轮失败把显存占住时用）"""
    cfg = get_config()
    base = discovery.normalize_url(cfg.comfyui_url)
    if not base:
        return {"success": False, "message": "还没连上 ComfyUI"}
    try:
        resp = requests.post(f"{base}/free",
                             json={"unload_models": True, "free_memory": True},
                             timeout=10)
        ok = resp.status_code == 200
        return {"success": ok, "message": "已请求 ComfyUI 释放显存" if ok else f"释放失败（{resp.status_code}）"}
    except Exception as e:  # noqa: BLE001
        return {"success": False, "message": f"释放失败：{e}"}
