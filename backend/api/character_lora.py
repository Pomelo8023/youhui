# -*- coding: utf-8 -*-
"""
柚绘 - 角色 LoRA 管理 API
上传参考图 → 触发 ComfyUI LoRA 训练 → 生成时自动加载
"""
import os
import re
import time
import shutil
import logging
from typing import List, Optional
from fastapi import APIRouter, UploadFile, File, Form, HTTPException
from pydantic import BaseModel

from core.runtime_paths import writable_dir
from models.project import get_project, save_project

router = APIRouter(prefix="/characters", tags=["characters"])
logger = logging.getLogger(__name__)

# 参考图会落盘到 /data 下并由静态服务暴露，必须走可写目录：
# 打包后 __file__ 在只读的 _MEIPASS，写进去重启就没了
DATA_DIR = writable_dir("data")
REF_IMG_DIR = DATA_DIR / "character_refs"
REF_IMG_DIR.mkdir(parents=True, exist_ok=True)

_SAFE_EXT_RE = re.compile(r"^\.[A-Za-z0-9]{1,5}$")


class TrainLoraReq(BaseModel):
    character_name: str


@router.post("/{project_id}/characters/{name}/reference-images")
async def upload_reference_images(
    project_id: str,
    name: str,
    files: List[UploadFile] = File(...),
):
    """上传角色参考图（至少 5 张，建议 10-20 张）"""
    p = get_project(project_id, kind="drama")
    if not p:
        raise HTTPException(404, "项目不存在")

    char_dir = REF_IMG_DIR / f"{project_id}_{name}"
    char_dir.mkdir(parents=True, exist_ok=True)

    saved = []
    for f in files:
        ext = os.path.splitext(f.filename or "")[1]
        if not _SAFE_EXT_RE.match(ext or ""):
            ext = ".png"
        fname = f"{int(time.time())}_{len(saved)}{ext}"
        fpath = char_dir / fname
        with open(fpath, "wb") as out:
            shutil.copyfileobj(f.file, out)
        rel = fpath.relative_to(DATA_DIR)
        saved.append("/data/" + str(rel).replace("\\", "/"))

    # 更新角色卡
    for c in p.characters:
        if c.get("name") == name:
            existing = c.get("reference_images", [])
            c["reference_images"] = existing + saved
            save_project(p)
            break

    return {"success": True, "uploaded": saved, "total": len(saved)}


@router.post("/{project_id}/characters/{name}/train-lora")
def train_lora(project_id: str, name: str, req: TrainLoraReq):
    """触发 LoRA 训练（调 ComfyUI 训练工作流）

    训练参数（基于全网最佳实践）：
    - 15-30 张高质量参考图
    - Rank（网络维度）16-64
    - UNet 学习率 1e-4
    - Text Encoder 学习率 5e-5
    - 训练步数 1500-2000
    """
    p = get_project(project_id, kind="drama")
    if not p:
        raise HTTPException(404, "项目不存在")

    target = None
    for c in p.characters:
        if c.get("name") == name:
            target = c
            break
    if not target:
        raise HTTPException(404, f"角色 {name} 不存在")

    refs = target.get("reference_images", [])
    if len(refs) < 5:
        raise HTTPException(400, f"参考图不足（当前 {len(refs)} 张，至少 5 张）")

    # 构建 ComfyUI 训练工作流 JSON
    workflow = {
        "prompt": {
            "1": {
                "class_type": "LoraTrainer",
                "inputs": {
                    "train_data_dir": str(REF_IMG_DIR / f"{project_id}_{name}"),
                    "output_dir": str(DATA_DIR / "lora_output"),
                    "model": "base_model.safetensors",
                    "network_dim": 32,  # Rank 16-64
                    "network_alpha": 16,
                    "learning_rate": 1e-4,  # UNet 学习率
                    "text_encoder_lr": 5e-5,  # Text Encoder 学习率
                    "max_train_steps": 1500,  # 训练步数
                    "save_every_n_epochs": 10,
                    "resolution": 1024,
                    "mixed_precision": "fp16",
                }
            }
        }
    }

    # 提交到 ComfyUI
    try:
        import requests
        from core.config import get_config
        settings = get_config()
        comfy_url = getattr(settings, "comfyui_url", "http://127.0.0.1:8188")
        resp = requests.post(f"{comfy_url}/prompt", json={"prompt": workflow}, timeout=10)
        if resp.status_code == 200:
            result = resp.json()
            target["lora_status"] = "training"
            target["lora_job_id"] = result.get("prompt_id", "")
            save_project(p)
            return {
                "success": True,
                "character": name,
                "status": "training",
                "reference_count": len(refs),
                "job_id": result.get("prompt_id", ""),
                "tip": f"已提交 {name} 的 LoRA 训练（{len(refs)} 张参考图），预计 15-30 分钟",
            }
        else:
            raise HTTPException(500, f"ComfyUI 返回错误: {resp.status_code}")
    except requests.ConnectionError:
        # ComfyUI 没启动，标记为待训练
        target["lora_status"] = "pending"
        save_project(p)
        return {
            "success": True,
            "character": name,
            "status": "pending",
            "reference_count": len(refs),
            "tip": "ComfyUI 未连接，参考图已保存，启动 ComfyUI 后自动训练",
        }
    except Exception as e:
        logger.error("LoRA 训练提交失败: %s", e)
        raise HTTPException(500, f"训练提交失败: {e}")


@router.get("/{project_id}/characters/{name}/lora-status")
def lora_status(project_id: str, name: str):
    p = get_project(project_id, kind="drama")
    if not p:
        raise HTTPException(404, "项目不存在")
    for c in p.characters:
        if c.get("name") == name:
            return {
                "success": True,
                "name": name,
                "lora_path": c.get("lora_path", ""),
                "lora_weight": c.get("lora_weight", 0.7),
                "lora_status": c.get("lora_status", "none"),
                "reference_count": len(c.get("reference_images", [])),
            }
    raise HTTPException(404, f"角色 {name} 不存在")


class LoraAdoptReq(BaseModel):
    lora_path: str
    lora_weight: float = 0.7


@router.post("/{project_id}/characters/{name}/adopt-lora")
def adopt_lora(project_id: str, name: str, req: LoraAdoptReq):
    """训练完成后，手动绑定 LoRA 路径"""
    p = get_project(project_id, kind="drama")
    if not p:
        raise HTTPException(404, "项目不存在")
    for c in p.characters:
        if c.get("name") == name:
            c["lora_path"] = req.lora_path
            c["lora_weight"] = req.lora_weight
            c["lora_status"] = "ready"
            save_project(p)
            return {"success": True, "character": c}
    raise HTTPException(404, f"角色 {name} 不存在")
