# -*- coding: utf-8 -*-
"""
柚绘 - 上传管理API
支持工作流上传、插件上传、模型上传
"""

import os
import re
import json
import uuid
import zipfile
import shutil
import logging
from typing import Optional, Dict, Any
from pathlib import Path
from fastapi import APIRouter, UploadFile, File, Form, HTTPException, Depends
from pydantic import BaseModel

from utils import get_logger, get_config
from core.local_admin import require_local_admin
from core.runtime_paths import workflow_templates_dir, writable_dir
from utils.upload_security import (
    is_safe_filename, sanitize_filename, validate_file_size,
    is_safe_zip_member, validate_zip_archive, validate_json_workflow
)
from workflow_engine.workflow_manager import is_safe_template_id

router = APIRouter(prefix="/upload", tags=["上传管理"])

config = get_config()
logger = get_logger("api-upload", config.log_level)

# 基础路径配置
BASE_DIR = Path(__file__).parent.parent
COMFYUI_DIR = Path(config.comfyui_path) if getattr(config, "comfyui_path", "") else (BASE_DIR / "comfyui" / "ComfyUI")
# 打包后必须落在 exe 同级，否则用户导入的模板写进临时解包目录、重启就没了
WORKFLOW_TEMPLATES_DIR = workflow_templates_dir()
CUSTOM_NODES_DIR = COMFYUI_DIR / "custom_nodes"
MODELS_DIR = COMFYUI_DIR / "models"

# 文件大小限制（字节）
MAX_WORKFLOW_SIZE = 10 * 1024 * 1024      # 工作流：10MB
MAX_PLUGIN_SIZE = 100 * 1024 * 1024        # 插件压缩包：100MB
MAX_PLUGIN_UNCOMPRESSED = 300 * 1024 * 1024  # 插件解压后总大小：300MB（防 Zip Bomb）
MAX_MODEL_SIZE = 2 * 1024 * 1024 * 1024    # 模型：2GB

def format_size(size_bytes: int) -> str:
    """格式化文件大小显示"""
    if size_bytes < 1024:
        return f"{size_bytes} B"
    elif size_bytes < 1024 * 1024:
        return f"{size_bytes / 1024:.1f} KB"
    elif size_bytes < 1024 * 1024 * 1024:
        return f"{size_bytes / (1024 * 1024):.1f} MB"
    else:
        return f"{size_bytes / (1024 * 1024 * 1024):.1f} GB"

# 确保目录存在
WORKFLOW_TEMPLATES_DIR.mkdir(parents=True, exist_ok=True)
CUSTOM_NODES_DIR.mkdir(parents=True, exist_ok=True)
MODELS_DIR.mkdir(parents=True, exist_ok=True)


class UploadResponse(BaseModel):
    success: bool
    message: str
    data: Optional[Dict[str, Any]] = None


# ============================================================
# 1. 工作流上传
# ============================================================

@router.post("/workflow", response_model=UploadResponse)
async def upload_workflow(
    file: UploadFile = File(...),
    template_id: Optional[str] = Form(None),
    model_id: Optional[str] = Form(None),
    category: Optional[str] = Form("custom"),
):
    """
    上传工作流模板文件（JSON格式）
    自动保存到 workflow_templates 目录
    """
    try:
        # 验证文件名安全
        safe, reason = is_safe_filename(file.filename)
        if not safe:
            return UploadResponse(success=False, message=f"文件名不安全: {reason}")

        # 验证文件类型
        if not file.filename.endswith('.json'):
            return UploadResponse(
                success=False,
                message="只支持JSON格式的工作流文件"
            )

        # 检查文件大小
        file_size = file.size or 0
        ok, msg = validate_file_size(file_size, MAX_WORKFLOW_SIZE, "工作流文件")
        if not ok:
            return UploadResponse(success=False, message=msg)

        # 读取文件内容
        content = await file.read()
        try:
            workflow_data = json.loads(content)
        except json.JSONDecodeError:
            return UploadResponse(
                success=False,
                message="JSON文件格式错误，请检查文件内容"
            )

        # 验证工作流结构
        valid, msg = validate_json_workflow(workflow_data)
        if not valid:
            return UploadResponse(success=False, message=f"工作流结构无效: {msg}")

        # 生成模板ID
        if not template_id:
            base = os.path.splitext(file.filename or "workflow")[0]
            template_id = re.sub(r"[^\w\u4e00-\u9fa5-]", "_", base)[:60].lower() or "workflow"

        # 模板ID 会拼进文件名，挡住 ../ 和路径分隔符
        template_id = str(template_id).strip()
        if not is_safe_template_id(template_id):
            return UploadResponse(
                success=False,
                message="模板ID不合法：只能包含中英文、数字、下划线、短横线和点，且不能包含 .."
            )

        # 构建模板对象
        template = {
            "id": template_id,
            "name": workflow_data.get("name", file.filename.replace('.json', '')),
            "description": workflow_data.get("description", ""),
            "version": workflow_data.get("version", "1.0.0"),
            "category": category,
            "tags": workflow_data.get("tags", []),
            "model_id": model_id or workflow_data.get("model_id", ""),
            "workflow": workflow_data.get("workflow", workflow_data),
            "param_mapping": workflow_data.get("param_mapping", {}),
            "output_mapping": workflow_data.get("output_mapping"),
            "optimal_params": workflow_data.get("optimal_params", {}),
            "is_builtin": False,
            "is_tested": False,
        }

        # 保存文件
        output_path = WORKFLOW_TEMPLATES_DIR / f"{template_id}.json"
        tmp_path = output_path.with_suffix(".json.tmp")
        try:
            with open(tmp_path, 'w', encoding='utf-8') as f:
                json.dump(template, f, ensure_ascii=False, indent=2)
            os.replace(tmp_path, output_path)
        finally:
            if tmp_path.exists():
                try:
                    tmp_path.unlink()
                except OSError:
                    pass

        # 立刻刷新模板库与模型注册表，让新上传的工作流无需重启即可被自动发现
        try:
            from workflow_engine.workflow_manager import get_workflow_manager
            from adapters.model_registry import refresh_model_registry

            get_workflow_manager().reload()
            refresh_model_registry(reload_templates=False)
        except Exception as refresh_exc:  # noqa: BLE001
            logger.warning("上传后刷新模型注册表失败（重启后生效）: %s", refresh_exc)

        logger.info(f"工作流上传成功: {template_id} -> {output_path}")

        return UploadResponse(
            success=True,
            message=f"工作流 '{template['name']}' 上传成功",
            data={
                "template_id": template_id,
                "name": template["name"],
                "path": str(output_path),
                "size": len(content)
            }
        )

    except Exception as e:
        logger.error(f"工作流上传失败: {e}", exc_info=True)
        return UploadResponse(
            success=False,
            message=f"上传失败: {str(e)}"
        )


# ============================================================
# 2. 插件上传
# ============================================================

@router.post("/plugin", response_model=UploadResponse, dependencies=[Depends(require_local_admin)])
async def upload_plugin(
    file: UploadFile = File(...),
    auto_install_deps: bool = Form(False),
):
    """
    上传ComfyUI插件（ZIP格式）
    仅本机确认后可用；解压到 custom_nodes 目录。
    出于安全考虑不再自动执行 pip install，如插件带 requirements.txt 需手动安装。
    """
    try:
        # 验证文件名安全
        safe, reason = is_safe_filename(file.filename)
        if not safe:
            return UploadResponse(success=False, message=f"文件名不安全: {reason}")

        # 验证文件类型
        if not file.filename.endswith('.zip'):
            return UploadResponse(
                success=False,
                message="只支持ZIP格式的插件包"
            )

        # 检查文件大小（拿得到 Content-Length 时先拦一次；拿不到靠写盘累计兜底）
        file_size = file.size or 0
        if file_size > 0:
            ok, msg = validate_file_size(file_size, MAX_PLUGIN_SIZE, "插件包")
            if not ok:
                return UploadResponse(success=False, message=msg)

        plugin_name = sanitize_filename(file.filename[:-4]).replace(' ', '_')[:60]
        if not plugin_name or plugin_name in ('.', '..'):
            return UploadResponse(success=False, message="插件包文件名不合法")

        # 临时目录必须可写：打包后 BASE_DIR 在只读的 _MEIPASS 里
        temp_dir = writable_dir("data/temp/plugin_upload")
        temp_zip = temp_dir / f"upload_{uuid.uuid4().hex}.zip"

        # 分块落盘，避免 100MB 整包读进内存
        file_size = 0
        over_limit = False
        with open(temp_zip, 'wb') as f:
            while True:
                chunk = await file.read(4 * 1024 * 1024)
                if not chunk:
                    break
                file_size += len(chunk)
                if file_size > MAX_PLUGIN_SIZE:
                    over_limit = True
                    break
                f.write(chunk)

        if over_limit:
            try:
                temp_zip.unlink()
            except OSError:
                pass
            return UploadResponse(
                success=False,
                message=f"插件包超过 {MAX_PLUGIN_SIZE // (1024 * 1024)}MB 上限"
            )
        if file_size == 0:
            try:
                temp_zip.unlink()
            except OSError:
                pass
            return UploadResponse(success=False, message="插件包为空")

        # 解压到临时目录
        extract_dir = temp_dir / plugin_name
        if extract_dir.exists():
            shutil.rmtree(extract_dir, ignore_errors=True)
        extract_dir.mkdir(parents=True, exist_ok=True)

        def _cleanup_temp() -> None:
            """只清本次上传的目录和 zip，不能 rmtree 共享的 plugin_upload（并发上传会互相删）"""
            shutil.rmtree(extract_dir, ignore_errors=True)
            try:
                temp_zip.unlink()
            except OSError:
                pass

        try:
            with zipfile.ZipFile(temp_zip, 'r') as zip_ref:
                # Zip Slip防护：检查每个成员路径
                zip_ok, zip_msg = validate_zip_archive(zip_ref, MAX_PLUGIN_UNCOMPRESSED)
                if not zip_ok:
                    _cleanup_temp()
                    return UploadResponse(success=False, message=zip_msg)
                for member in zip_ref.namelist():
                    if not is_safe_zip_member(member, extract_dir):
                        _cleanup_temp()
                        return UploadResponse(
                            success=False,
                            message=f"ZIP文件包含非法路径: {member}，可能存在安全风险"
                        )
                zip_ref.extractall(extract_dir)
        except zipfile.BadZipFile:
            _cleanup_temp()
            return UploadResponse(
                success=False,
                message="ZIP文件损坏或格式错误"
            )

        # 查找插件根目录（包含__init__.py的目录）
        plugin_root = None
        for root, dirs, files in os.walk(extract_dir):
            if '__init__.py' in files:
                plugin_root = Path(root)
                break

        if not plugin_root:
            _cleanup_temp()
            return UploadResponse(
                success=False,
                message="未找到有效的插件（缺少__init__.py文件）"
            )

        # 移动到custom_nodes目录
        target_dir = CUSTOM_NODES_DIR / plugin_name
        if target_dir.exists():
            # 备份旧插件
            backup_dir = CUSTOM_NODES_DIR / f"{plugin_name}_backup"
            if backup_dir.exists():
                shutil.rmtree(backup_dir)
            shutil.move(str(target_dir), str(backup_dir))
            logger.info(f"已备份旧插件到: {backup_dir}")

        shutil.move(str(plugin_root), str(target_dir))

        # 检查requirements.txt
        # 安全策略：禁止自动执行 pip install（避免插件包获得任意代码/依赖安装权限）
        requirements_path = target_dir / "requirements.txt"
        deps_installed = False
        deps_note = ""
        if requirements_path.exists():
            deps_note = (
                "插件包含 requirements.txt。出于安全考虑不会自动执行 pip install，"
                "请使用 ComfyUI 对应的 Python 环境手动安装该文件中的依赖。"
            )
            if auto_install_deps:
                logger.warning("已忽略 auto_install_deps=True：自动安装插件依赖功能已禁用")
            logger.info(f"插件 {plugin_name} 含 requirements.txt，已跳过自动安装依赖")

        # 清理临时文件
        _cleanup_temp()

        logger.info(f"插件上传成功: {plugin_name} -> {target_dir}")
        message = f"插件 '{plugin_name}' 安装成功！请重启ComfyUI生效"
        if deps_note:
            message = f"{message}（依赖未自动安装，请手动处理 requirements.txt）"

        return UploadResponse(
            success=True,
            message=message,
            data={
                "plugin_name": plugin_name,
                "path": str(target_dir),
                "deps_installed": deps_installed,
                "deps_note": deps_note,
                "requirements_file": str(requirements_path) if requirements_path.exists() else "",
                "needs_restart": True
            }
        )

    except Exception as e:
        logger.error(f"插件上传失败: {e}", exc_info=True)
        return UploadResponse(
            success=False,
            message=f"上传失败: {str(e)}"
        )


# ============================================================
# 3. 模型上传
# ============================================================

# 支持的模型类型
MODEL_TYPES = {
    "checkpoint": "checkpoints",
    "clip": "clip",
    "clip_vision": "clip_vision",
    "vae": "vae",
    "lora": "loras",
    "controlnet": "controlnet",
    "style_model": "style_models",
    "gligen": "gligen",
    "upscale": "upscale_models",
    "embedding": "embeddings",
    "diffusion_model": "diffusion_models",
    "unet": "unet",
    "audio": "audio",
    "configs": "configs",
}

# 默认仅允许不会触发 pickle 反序列化执行的模型格式
MODEL_EXTENSIONS = {'.safetensors', '.gguf', '.onnx'}

# 旧式序列化/可执行图格式：默认禁用，仅在配置显式放开且本机确认后允许
LEGACY_MODEL_EXTENSIONS = {
    '.ckpt', '.pth', '.pt', '.bin', '.pkl', '.joblib', '.h5', '.pb', '.tflite'
}


@router.get("/model-types", response_model=UploadResponse)
async def get_model_types():
    """获取支持的模型类型列表"""
    return UploadResponse(
        success=True,
        message="支持的模型类型",
        data={
            "types": list(MODEL_TYPES.keys()),
            "extensions": sorted(MODEL_EXTENSIONS),
            "legacy_formats_enabled": bool(getattr(config, "allow_legacy_model_formats", False)),
        }
    )


@router.post("/model", response_model=UploadResponse, dependencies=[Depends(require_local_admin)])
async def upload_model(
    file: UploadFile = File(...),
    model_type: str = Form("checkpoint"),
    subfolder: Optional[str] = Form(None),
):
    """
    上传模型文件
    仅本机确认后可用；自动保存到 ComfyUI/models 对应目录
    """
    try:
        # 验证文件名安全
        safe, reason = is_safe_filename(file.filename)
        if not safe:
            return UploadResponse(success=False, message=f"文件名不安全: {reason}")

        # 验证模型类型
        if model_type not in MODEL_TYPES:
            return UploadResponse(
                success=False,
                message=f"不支持的模型类型: {model_type}，支持的类型: {', '.join(MODEL_TYPES.keys())}"
            )

        # 验证文件扩展名
        file_ext = Path(file.filename).suffix.lower()
        if file_ext in LEGACY_MODEL_EXTENSIONS:
            if not bool(getattr(config, "allow_legacy_model_formats", False)):
                return UploadResponse(
                    success=False,
                    message=(
                        f"出于安全考虑，已禁止上传旧式序列化/可执行模型格式 {file_ext}。"
                        f"请使用安全格式: {', '.join(sorted(MODEL_EXTENSIONS))}；"
                        "如确需旧格式，请将配置 allow_legacy_model_formats 显式设为 true 后在本机确认上传。"
                    )
                )
        elif file_ext not in MODEL_EXTENSIONS:
            allowed = sorted(MODEL_EXTENSIONS | LEGACY_MODEL_EXTENSIONS)
            return UploadResponse(
                success=False,
                message=f"不支持的模型文件格式: {file_ext}，支持的格式: {', '.join(allowed)}"
            )

        # 检查文件大小
        file_size = file.size or 0
        ok, msg = validate_file_size(file_size, MAX_MODEL_SIZE, "模型文件")
        if not ok:
            return UploadResponse(success=False, message=msg)

        # 目标目录
        target_dir = MODELS_DIR / MODEL_TYPES[model_type]
        if subfolder:
            # 防止路径穿越
            safe_sub = sanitize_filename(subfolder)
            if safe_sub != subfolder or '..' in subfolder:
                return UploadResponse(success=False, message="子目录名称不安全")
            target_dir = target_dir / safe_sub
        target_dir.mkdir(parents=True, exist_ok=True)

        # 保存文件：分块落盘，别把 2GB 模型整个读进内存
        target_path = target_dir / file.filename
        file_size = 0
        with open(target_path, 'wb') as f:
            while True:
                chunk = await file.read(4 * 1024 * 1024)
                if not chunk:
                    break
                file_size += len(chunk)
                if file_size > MAX_MODEL_SIZE:
                    f.close()
                    try:
                        target_path.unlink()
                    except OSError:
                        pass
                    return UploadResponse(
                        success=False,
                        message=f"模型文件超过 {MAX_MODEL_SIZE // (1024 * 1024)}MB 上限"
                    )
                f.write(chunk)

        file_size_mb = file_size / (1024 * 1024)

        logger.info(f"模型上传成功: {file.filename} ({file_size_mb:.1f}MB) -> {target_path}")

        return UploadResponse(
            success=True,
            message=f"模型 '{file.filename}' 上传成功！({file_size_mb:.1f}MB)",
            data={
                "filename": file.filename,
                "model_type": model_type,
                "path": str(target_path),
                "size": file_size,
                "size_mb": round(file_size_mb, 2)
            }
        )

    except Exception as e:
        logger.error(f"模型上传失败: {e}", exc_info=True)
        return UploadResponse(
            success=False,
            message=f"上传失败: {str(e)}"
        )


# ============================================================
# 4. 获取已安装列表
# ============================================================

@router.get("/workflows", response_model=UploadResponse)
async def list_uploaded_workflows():
    """列出已上传的工作流"""
    try:
        workflows = []
        if WORKFLOW_TEMPLATES_DIR.exists():
            for f in WORKFLOW_TEMPLATES_DIR.glob("*.json"):
                try:
                    with open(f, 'r', encoding='utf-8') as fp:
                        data = json.load(fp)
                    workflows.append({
                        "id": data.get("id", f.stem),
                        "name": data.get("name", f.stem),
                        "model_id": data.get("model_id", ""),
                        "category": data.get("category", "custom"),
                        "size": f.stat().st_size
                    })
                except Exception:
                    pass
        return UploadResponse(
            success=True,
            message=f"共 {len(workflows)} 个工作流",
            data={"workflows": workflows, "total": len(workflows)}
        )
    except Exception as e:
        return UploadResponse(success=False, message=str(e))


@router.post("/delete", response_model=UploadResponse)
async def delete_uploaded_workflow(payload: dict):
    """删除已上传的工作流文件（仅允许删除 workflow_templates 目录内的 .json）"""
    raw_path = (payload or {}).get("path") or ""
    if not raw_path:
        return UploadResponse(success=False, message="缺少文件路径")

    try:
        base = WORKFLOW_TEMPLATES_DIR.resolve()
        candidate = Path(raw_path)
        if not candidate.is_absolute():
            candidate = (WORKFLOW_TEMPLATES_DIR / candidate)
        target = candidate.resolve()

        # 越界检查：必须落在 workflow_templates 目录内
        if base not in target.parents and target != base:
            return UploadResponse(success=False, message="非法的文件路径")
        if target.suffix.lower() != ".json":
            return UploadResponse(success=False, message="只允许删除 .json 工作流文件")
        if not target.exists():
            return UploadResponse(success=False, message="文件不存在")

        target.unlink()
        # 立即重载模板库并刷新注册表，避免已删除模板仍可被选中
        try:
            from workflow_engine.workflow_manager import get_workflow_manager
            from adapters.model_registry import refresh_model_registry

            get_workflow_manager().reload()
            refresh_model_registry(reload_templates=False)
        except Exception as refresh_exc:  # noqa: BLE001
            logger.warning("删除工作流后刷新模型注册表失败（重启后生效）: %s", refresh_exc)
        logger.info("工作流已删除: %s", target)
        return UploadResponse(success=True, message="已删除", data={"path": str(target)})
    except Exception as e:
        logger.error("删除工作流失败: %s", e, exc_info=True)
        return UploadResponse(success=False, message=f"删除失败: {e}")


@router.get("/plugins", response_model=UploadResponse)
async def list_installed_plugins():
    """列出已安装的插件"""
    try:
        plugins = []
        if CUSTOM_NODES_DIR.exists():
            for d in CUSTOM_NODES_DIR.iterdir():
                if d.is_dir() and not d.name.startswith('.'):
                    init_file = d / "__init__.py"
                    req_file = d / "requirements.txt"
                    plugins.append({
                        "name": d.name,
                        "path": str(d),
                        "has_init": init_file.exists(),
                        "has_requirements": req_file.exists()
                    })
        return UploadResponse(
            success=True,
            message=f"共 {len(plugins)} 个插件",
            data={"plugins": plugins, "total": len(plugins)}
        )
    except Exception as e:
        return UploadResponse(success=False, message=str(e))


@router.get("/models", response_model=UploadResponse)
async def list_installed_models():
    """列出已安装的模型（按类型分组）"""
    try:
        models_by_type = {}
        total = 0
        for model_type, folder in MODEL_TYPES.items():
            model_dir = MODELS_DIR / folder
            models = []
            if model_dir.exists():
                for f in model_dir.rglob("*"):
                    if f.is_file() and f.suffix.lower() in (MODEL_EXTENSIONS | LEGACY_MODEL_EXTENSIONS):
                        models.append({
                            "name": f.name,
                            "path": str(f),
                            "size": f.stat().st_size,
                            "size_mb": round(f.stat().st_size / (1024 * 1024), 2)
                        })
            if models:
                models_by_type[model_type] = models
                total += len(models)
        return UploadResponse(
            success=True,
            message=f"共 {total} 个模型文件",
            data={"models": models_by_type, "total": total}
        )
    except Exception as e:
        return UploadResponse(success=False, message=str(e))
