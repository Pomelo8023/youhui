# -*- coding: utf-8 -*-
"""
柚绘 - 模型管理API
支持全自动添加模型（配置驱动，不需要写代码）
"""

from fastapi import APIRouter, HTTPException, UploadFile, File
from pydantic import BaseModel
from typing import Optional, Dict, Any, List
import os
import json
import re
import shutil
import time
from core.logger import get_logger
from services.model_config_store import model_config_store

logger = get_logger("model_management_api")

router = APIRouter(prefix="/model-management", tags=["模型管理"])

# 工作流模板存储目录（用户新增模型附带的工作流要能长期保存）
from core.runtime_paths import workflow_templates_dir

WORKFLOW_TEMPLATE_DIR = str(workflow_templates_dir())


def _validate_model_id(model_id: str) -> str:
    """模型 ID 仅允许字母数字开头的字母/数字/下划线/点/连字符，最长 64，禁止 .. 与路径分隔符"""
    if (
        not model_id
        or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", model_id)
        or ".." in model_id
    ):
        raise HTTPException(status_code=400, detail="非法的模型ID")
    return model_id


def _safe_model_dir(model_id: str) -> str:
    _validate_model_id(model_id)
    base = os.path.realpath(WORKFLOW_TEMPLATE_DIR)
    model_dir = os.path.realpath(os.path.join(base, model_id))
    if os.path.commonpath([base, model_dir]) != base or model_dir == base:
        raise HTTPException(status_code=400, detail="非法的模型目录")
    return model_dir


# ==================== 请求模型 ====================

class AddModelRequest(BaseModel):
    """添加模型请求（本地/云端统一；云端协议字段可选，不填自动推断）"""
    id: str
    name: str
    type: str  # local / cloud
    description: Optional[str] = ""
    adapter_type: Optional[str] = "generic"  # generic / custom
    workflow_template: Optional[str] = ""  # 本地模型需要
    api_base: Optional[str] = ""  # 云端模型需要
    api_key: Optional[str] = ""  # 云端模型需要
    protocol: Optional[str] = "auto"  # auto / generic / openai_images / openai_chat / runninghub / comfyui_cloud
    submit_path: Optional[str] = ""
    status_path: Optional[str] = ""
    result_path: Optional[str] = ""
    submit_url: Optional[str] = ""
    status_url: Optional[str] = ""
    result_url: Optional[str] = ""
    cancel_path: Optional[str] = ""
    cancel_url: Optional[str] = ""
    workflow_id: Optional[str] = ""
    model: Optional[str] = ""
    auth_header: Optional[str] = ""
    auth_scheme: Optional[str] = ""
    send_model: Optional[bool] = None
    body_wrapper: Optional[str] = ""
    timeout: Optional[float] = None
    headers: Optional[Dict[str, str]] = None
    extra_body: Optional[Dict[str, Any]] = None
    capability: Optional[Dict[str, Any]] = None
    param_mapping: Optional[Dict[str, Any]] = None
    response_mapping: Optional[Dict[str, Any]] = None
    enabled: Optional[bool] = True


class UpdateModelRequest(BaseModel):
    """更新模型请求"""
    name: Optional[str] = None
    description: Optional[str] = None
    type: Optional[str] = None
    adapter_type: Optional[str] = None
    workflow_template: Optional[str] = None
    api_base: Optional[str] = None
    api_key: Optional[str] = None
    protocol: Optional[str] = None
    submit_path: Optional[str] = None
    status_path: Optional[str] = None
    result_path: Optional[str] = None
    submit_url: Optional[str] = None
    status_url: Optional[str] = None
    result_url: Optional[str] = None
    cancel_path: Optional[str] = None
    cancel_url: Optional[str] = None
    workflow_id: Optional[str] = None
    model: Optional[str] = None
    auth_header: Optional[str] = None
    auth_scheme: Optional[str] = None
    send_model: Optional[bool] = None
    body_wrapper: Optional[str] = None
    timeout: Optional[float] = None
    headers: Optional[Dict[str, str]] = None
    extra_body: Optional[Dict[str, Any]] = None
    capability: Optional[Dict[str, Any]] = None
    param_mapping: Optional[Dict[str, Any]] = None
    response_mapping: Optional[Dict[str, Any]] = None
    enabled: Optional[bool] = None


# ==================== API路由 ====================

@router.get("/list")
async def list_models():
    """获取所有模型列表"""
    try:
        models = model_config_store.list_models()
        return {
            "success": True,
            "message": "获取模型列表成功",
            "data": {
                "models": models,
                "total": len(models)
            }
        }
    except Exception as e:
        logger.error(f"获取模型列表失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"获取模型列表失败: {e}")


@router.get("/detail/{model_id}")
async def get_model(model_id: str):
    """获取指定模型配置"""
    try:
        config = model_config_store.get_model(model_id)
        if not config:
            raise HTTPException(status_code=404, detail=f"模型不存在: {model_id}")
        return {
            "success": True,
            "message": "获取模型配置成功",
            "data": config
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取模型配置失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"获取模型配置失败: {e}")


@router.post("/add")
async def add_model(request: AddModelRequest):
    """
    添加新模型（全自动，只需要配置）

    这是最重要的API：用户不需要写任何代码，只需要填写配置就能添加新模型！
    """
    try:
        config = request.model_dump()

        # 验证必填字段
        if not config.get("id"):
            raise HTTPException(status_code=400, detail="模型ID不能为空")
        _validate_model_id(config["id"])
        if not config.get("name"):
            raise HTTPException(status_code=400, detail="模型名称不能为空")
        if config.get("type") not in ("local", "cloud"):
            raise HTTPException(status_code=400, detail="模型类型必须是 local 或 cloud")
        if config.get("type") == "cloud":
            api_base = str(config.get("api_base") or "").strip()
            if not api_base:
                raise HTTPException(status_code=400, detail="云端模型必须填写 api_base")
            if not api_base.startswith(("http://", "https://")):
                raise HTTPException(status_code=400, detail="api_base 必须是 http/https 地址")

        # 本地模型需要工作流模板
        if config.get("type") == "local" and not config.get("workflow_template"):
            logger.warning(f"本地模型 {config.get('id')} 未配置工作流模板，将使用默认模板")

        # 添加模型
        result = model_config_store.add_model(config)

        logger.info(f"添加新模型成功: {result['id']} ({result['name']})")
        return {
            "success": True,
            "message": f"添加模型成功: {result['name']}",
            "data": result
        }
    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"添加模型失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"添加模型失败: {e}")


@router.put("/update/{model_id}")
async def update_model(model_id: str, request: UpdateModelRequest):
    """更新模型配置"""
    try:
        updates = request.model_dump(exclude_none=True)
        if not updates:
            raise HTTPException(status_code=400, detail="没有需要更新的字段")

        result = model_config_store.update_model(model_id, updates)
        return {
            "success": True,
            "message": f"更新模型成功: {result['name']}",
            "data": result
        }
    except HTTPException:
        raise
    except ValueError as e:
        if "不存在" in str(e):
            raise HTTPException(status_code=404, detail=str(e))
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"更新模型失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"更新模型失败: {e}")


@router.delete("/delete/{model_id}")
async def delete_model(model_id: str):
    """删除模型"""
    try:
        model_config_store.delete_model(model_id)
        return {
            "success": True,
            "message": f"删除模型成功: {model_id}"
        }
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        logger.error(f"删除模型失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"删除模型失败: {e}")


@router.post("/test/{model_id}")
async def test_model(model_id: str):
    """测试模型连接"""
    try:
        result = model_config_store.test_model(model_id)
        return {
            "success": result["success"],
            "message": result["message"],
            "data": result.get("details", {})
        }
    except Exception as e:
        logger.error(f"测试模型失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"测试模型失败: {e}")


@router.post("/upload-workflow/{model_id}")
async def upload_workflow(model_id: str, file: UploadFile = File(...)):
    """
    上传工作流模板

    用户上传工作流JSON文件，系统自动保存到对应目录，并更新模型配置
    """
    try:
        # 验证模型ID与文件名（防路径穿越写任意 .json 文件）
        from utils.upload_security import is_safe_filename
        model_dir = _safe_model_dir(model_id)
        if not file.filename or not file.filename.lower().endswith(".json"):
            raise HTTPException(status_code=400, detail="只支持JSON格式的工作流文件")
        is_safe, name_reason = is_safe_filename(file.filename)
        if not is_safe:
            raise HTTPException(status_code=400, detail=f"文件名不安全: {name_reason}")

        # 分块读取并限制大小，避免超大 JSON 占满内存
        max_bytes = 10 * 1024 * 1024
        chunks = []
        total = 0
        while True:
            chunk = await file.read(1024 * 1024)
            if not chunk:
                break
            total += len(chunk)
            if total > max_bytes:
                raise HTTPException(status_code=413, detail="工作流文件过大（上限 10MB）")
            chunks.append(chunk)
        content = b"".join(chunks)
        try:
            workflow_data = json.loads(content.decode("utf-8-sig"))
        except (json.JSONDecodeError, UnicodeDecodeError):
            raise HTTPException(status_code=400, detail="工作流文件格式错误，不是有效的UTF-8 JSON")
        if not isinstance(workflow_data, dict):
            raise HTTPException(status_code=400, detail="工作流 JSON 顶层必须是对象")

        # 保存工作流模板（使用清洗后的文件名，并校验最终路径仍在模型目录内）
        os.makedirs(model_dir, exist_ok=True)

        workflow_filename = os.path.basename(str(file.filename).strip())
        if not workflow_filename.lower().endswith(".json"):
            workflow_filename = f"{workflow_filename}.json"
        workflow_path = os.path.realpath(os.path.join(model_dir, workflow_filename))
        base_real = os.path.realpath(model_dir)
        try:
            inside = os.path.normcase(os.path.commonpath([base_real, workflow_path])) == os.path.normcase(base_real)
        except ValueError:
            inside = False
        if not inside or workflow_path == base_real:
            raise HTTPException(status_code=400, detail="非法的工作流保存路径")

        tmp_path = f"{workflow_path}.tmp"
        try:
            with open(tmp_path, "w", encoding="utf-8") as f:
                json.dump(workflow_data, f, ensure_ascii=False, indent=2)
            os.replace(tmp_path, workflow_path)
        finally:
            if os.path.exists(tmp_path):
                try:
                    os.remove(tmp_path)
                except OSError:
                    pass

        # 更新模型配置（先重载模板库，让新上传模板立刻进入自动发现/注册链路）
        config = model_config_store.get_model(model_id)
        if config:
            try:
                from workflow_engine.workflow_manager import get_workflow_manager

                get_workflow_manager().reload()
            except Exception as reload_exc:  # noqa: BLE001
                logger.warning(f"上传后重载模板库失败（已保存文件）: {reload_exc}")
            model_config_store.update_model(model_id, {
                "workflow_template": workflow_path
            })
            try:
                from adapters.model_registry import refresh_model_registry

                refresh_model_registry(reload_templates=False)
            except Exception as refresh_exc:  # noqa: BLE001
                logger.warning(f"上传后刷新模型注册表失败（重启后生效）: {refresh_exc}")

        logger.info(f"上传工作流模板成功: {model_id}/{workflow_filename}")
        return {
            "success": True,
            "message": f"上传工作流模板成功: {workflow_filename}",
            "data": {
                "model_id": model_id,
                "workflow_path": workflow_path,
                "workflow_filename": workflow_filename
            }
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"上传工作流模板失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"上传工作流模板失败: {e}")


@router.get("/workflows/{model_id}")
async def list_model_workflows(model_id: str):
    """获取指定模型的所有工作流模板"""
    model_dir = _safe_model_dir(model_id)
    try:
        workflows = []

        if os.path.exists(model_dir):
            for filename in os.listdir(model_dir):
                if filename.endswith(".json"):
                    filepath = os.path.join(model_dir, filename)
                    try:
                        with open(filepath, "r", encoding="utf-8") as f:
                            data = json.load(f)
                        workflows.append({
                            "filename": filename,
                            "path": filepath,
                            "size": os.path.getsize(filepath),
                            "nodes_count": len(data.get("nodes", [])) if isinstance(data, dict) else "unknown"
                        })
                    except Exception as e:
                        logger.warning(f"读取工作流文件失败 {filename}: {e}")

        return {
            "success": True,
            "message": "获取工作流列表成功",
            "data": {
                "model_id": model_id,
                "workflows": workflows,
                "total": len(workflows)
            }
        }
    except Exception as e:
        logger.error(f"获取工作流列表失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"获取工作流列表失败: {e}")


@router.get("/templates/default-config")
async def get_default_config():
    """
    获取默认模型配置模板

    用户可以参考这个模板来填写自己的模型配置
    """
    return {
        "success": True,
        "message": "获取默认配置模板成功",
        "data": {
            "local_model_example": {
                "id": "my-local-model",
                "name": "我的本地模型",
                "type": "local",
                "description": "这是一个本地模型示例",
                "adapter_type": "generic",
                "workflow_template": "workflow_templates/my-model/t2v.json",
                "capability": {
                    "name": "我的本地模型",
                    "type": "local",
                    "description": "本地ComfyUI工作流调用",
                    "params": {
                        "prompt": {"type": "string", "required": True, "label": "画面描述", "max_length": 2000},
                        "steps": {"type": "int", "required": False, "label": "采样步数", "min": 4, "max": 20, "default": 12},
                        "seed": {"type": "int", "required": False, "label": "随机种子", "default": -1}
                    },
                    "output_type": "video",
                    "output_format": "mp4",
                    "supported_modes": ["text", "image"]
                },
                "param_mapping": {
                    "prompt": "nodes.12.inputs.text",
                    "steps": "nodes.15.inputs.steps",
                    "seed": "nodes.3.inputs.seed"
                }
            },
            "cloud_model_example": {
                "id": "my-cloud-model",
                "name": "我的云端模型",
                "type": "cloud",
                "description": "这是一个云端模型示例",
                "adapter_type": "generic",
                "api_base": "https://api.example.com/v1",
                "api_key": "your-api-key-here",
                "protocol": "auto",
                "submit_path": "",
                "status_path": "",
                "result_path": "",
                "body_wrapper": "",
                "extra_body": {},
                "param_mapping": {
                    "prompt": "prompt",
                    "duration": "duration",
                    "resolution": "resolution"
                },
                "capability": {
                    "name": "我的云端模型",
                    "type": "cloud",
                    "description": "云端API调用",
                    "params": {
                        "prompt": {"type": "string", "required": True, "label": "画面描述", "max_length": 2000},
                        "duration": {"type": "int", "required": False, "label": "时长(秒)", "min": 5, "max": 10, "default": 5}
                    },
                    "output_type": "video",
                    "output_format": "mp4",
                    "supported_modes": ["text"]
                }
            }
        }
    }


# ==================== 模型市场：导出/导入 ====================

@router.get("/export/{model_id}")
async def export_model_config(model_id: str):
    """
    导出模型配置（用于分享/备份）
    用户可以把自己的模型配置导出成JSON，分享给别人，别人一键导入就能用。
    """
    try:
        config = model_config_store.get_model(model_id)
        if not config:
            raise HTTPException(status_code=404, detail=f"模型不存在: {model_id}")
        
        # 导出配置（移除敏感信息如api_key）
        export_config = {k: v for k, v in config.items() if k != 'api_key'}
        export_config['_export_info'] = {
            'exported_at': time.time(),
            'version': '1.0',
            'app': '柚绘 - AI视频生成工作台'
        }
        
        return {
            "success": True,
            "message": f"导出模型配置成功: {config.get('name')}",
            "data": export_config
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"导出模型配置失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"导出模型配置失败: {e}")


@router.post("/import")
async def import_model_config(config: dict):
    """
    导入模型配置（从别人分享的JSON一键导入）
    用户可以把别人分享的模型配置JSON粘贴进来，一键导入就能用。
    """
    try:
        if not config.get('id'):
            raise HTTPException(status_code=400, detail="模型配置缺少id字段")
        if not config.get('name'):
            raise HTTPException(status_code=400, detail="模型配置缺少name字段")
        
        model_id = config['id']
        
        # 检查是否已存在
        existing = model_config_store.get_model(model_id)
        if existing:
            model_id = f"{model_id}_imported_{int(time.time())}"
            config['id'] = model_id
            config['name'] = f"{config.get('name')} (导入)"
        
        # 移除导出信息
        if '_export_info' in config:
            del config['_export_info']
        
        # 导入配置
        result = model_config_store.add_model(config)
        
        return {
            "success": True,
            "message": f"导入模型配置成功: {result.get('name')}",
            "data": result
        }
    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"导入模型配置失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"导入模型配置失败: {e}")


@router.get("/market/examples")
async def get_market_examples():
    """
    获取模型市场示例配置（内置推荐模型）
    用户可以一键导入这些示例配置，快速开始使用。
    """
    examples = [
        {
            'id': 'ltx-2.5',
            'name': 'LTX Video 2.5',
            'type': 'local',
            'description': 'Lightricks出品的高质量视频生成模型，支持文生视频和图生视频',
            'adapter_type': 'generic',
            'workflow_template': '',
            'capability': {
                'name': 'LTX Video 2.5',
                'type': 'local',
                'params': {
                    'prompt': {'type': 'string', 'required': True, 'label': '画面描述', 'max_length': 2000},
                    'steps': {'type': 'int', 'required': False, 'label': '采样步数', 'min': 20, 'max': 50, 'default': 30},
                    'cfg': {'type': 'float', 'required': False, 'label': 'CFG Scale', 'min': 1.0, 'max': 10.0, 'default': 3.0},
                    'seed': {'type': 'int', 'required': False, 'label': '随机种子', 'default': -1}
                },
                'output': {'type': 'video', 'format': 'mp4', 'has_audio': False}
            },
            'tags': ['文生视频', '图生视频', '高质量']
        },
        {
            'id': 'wan2.1',
            'name': 'Wan 2.1',
            'type': 'local',
            'description': '阿里通义万相2.1，支持480P/720P视频生成，画质优秀',
            'adapter_type': 'generic',
            'workflow_template': '',
            'capability': {
                'name': 'Wan 2.1',
                'type': 'local',
                'params': {
                    'prompt': {'type': 'string', 'required': True, 'label': '画面描述', 'max_length': 2000},
                    'steps': {'type': 'int', 'required': False, 'label': '采样步数', 'min': 20, 'max': 40, 'default': 30},
                    'shift': {'type': 'float', 'required': False, 'label': 'Shift', 'min': 1.0, 'max': 20.0, 'default': 5.0},
                    'seed': {'type': 'int', 'required': False, 'label': '随机种子', 'default': -1}
                },
                'output': {'type': 'video', 'format': 'mp4', 'has_audio': False}
            },
            'tags': ['文生视频', '高画质', '720P']
        },
        {
            'id': 'hunyuan-video',
            'name': 'Hunyuan Video',
            'type': 'local',
            'description': '腾讯混元视频生成模型，支持5秒/10秒视频生成',
            'adapter_type': 'generic',
            'workflow_template': '',
            'capability': {
                'name': 'Hunyuan Video',
                'type': 'local',
                'params': {
                    'prompt': {'type': 'string', 'required': True, 'label': '画面描述', 'max_length': 2000},
                    'steps': {'type': 'int', 'required': False, 'label': '采样步数', 'min': 30, 'max': 60, 'default': 50},
                    'seed': {'type': 'int', 'required': False, 'label': '随机种子', 'default': -1}
                },
                'output': {'type': 'video', 'format': 'mp4', 'has_audio': False}
            },
            'tags': ['文生视频', '10秒', '腾讯']
        }
    ]
    
    return {
        "success": True,
        "message": "获取模型市场示例成功",
        "data": {
            "examples": examples,
            "total": len(examples)
        }
    }


# ==================== 模型版本管理 ====================

@router.post("/{model_id}/versions/save")
async def save_model_version(model_id: str, version_name: str = None):
    """
    保存当前配置为一个版本
    """
    try:
        from services.model_config_store import model_config_store
        version_info = model_config_store.save_version(model_id, version_name)
        return {
            "success": True,
            "message": f"版本保存成功: {version_info.get('version_name')}",
            "data": version_info
        }
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        logger.error(f"保存版本失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"保存版本失败: {e}")


@router.get("/{model_id}/versions")
async def list_model_versions(model_id: str):
    """
    获取模型的所有版本列表
    """
    try:
        from services.model_config_store import model_config_store
        versions = model_config_store.list_versions(model_id)
        return {
            "success": True,
            "message": "获取版本列表成功",
            "data": {
                "versions": versions,
                "total": len(versions)
            }
        }
    except Exception as e:
        logger.error(f"获取版本列表失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"获取版本列表失败: {e}")


@router.post("/{model_id}/versions/{version_id}/restore")
async def restore_model_version(model_id: str, version_id: str):
    """
    恢复到指定版本
    """
    try:
        from services.model_config_store import model_config_store
        config = model_config_store.restore_version(model_id, version_id)
        return {
            "success": True,
            "message": "版本恢复成功",
            "data": config
        }
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        logger.error(f"恢复版本失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"恢复版本失败: {e}")


@router.delete("/{model_id}/versions/{version_id}")
async def delete_model_version(model_id: str, version_id: str):
    """
    删除指定版本
    """
    try:
        from services.model_config_store import model_config_store
        success = model_config_store.delete_version(model_id, version_id)
        if success:
            return {
                "success": True,
                "message": "版本删除成功"
            }
        else:
            raise HTTPException(status_code=404, detail="版本不存在")
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"删除版本失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"删除版本失败: {e}")


@router.get("/{model_id}/versions/{version_id}")
async def get_model_version(model_id: str, version_id: str):
    """
    获取指定版本的完整信息
    """
    try:
        from services.model_config_store import model_config_store
        version_info = model_config_store.get_version(model_id, version_id)
        if not version_info:
            raise HTTPException(status_code=404, detail="版本不存在")
        return {
            "success": True,
            "message": "获取版本信息成功",
            "data": version_info
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取版本信息失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"获取版本信息失败: {e}")
