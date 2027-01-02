"""
模型适配器层 v1.0.0
第一阶段：定义统一接口 + 模型能力声明 + MiniMax H3云端/本地适配器

核心设计：
- BaseModelAdapter：所有模型适配器的统一接口
- MODEL_CAPABILITIES：模型能力声明，前端动态渲染参数、后端校验参数
- MiniMaxH3CloudAdapter：MiniMax H3云端适配器（包装现有的CloudClient）
- MiniMaxH3LocalAdapter：MiniMax H3本地适配器（包装现有的本地工作流调用）

换模型只需要：
1. 写一个新的适配器（继承BaseModelAdapter）
2. 注册到模型注册表
3. 添加模型能力声明
"""

import logging
import os
import random
import threading
import time
from typing import Any, Dict, List, Optional, Callable

import requests

log = logging.getLogger(__name__)

# ============================================================
# 统一任务状态
# ============================================================
JOB_STATUS_QUEUED = "queued"
JOB_STATUS_RUNNING = "running"
JOB_STATUS_COMPLETED = "completed"
JOB_STATUS_FAILED = "failed"


# ============================================================
# 能力声明归一化（静态配置 / 模板推导 / 用户配置共用同一结构）
# ============================================================
_PARAM_ALLOWED_FIELDS = (
    "type", "required", "label", "description", "options", "default",
    "min", "max", "max_length", "max_count", "name",
)


def normalize_capability(raw: Optional[Dict[str, Any]], model_id: str = "",
                         model_type: str = "local",
                         base: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """把各种来源的能力声明归一成同一份结构（含旧前端用的 output 字段）。

    params / supported_modes 做字段级合并；输出类型等标量字段以 raw 优先、base 兜底。
    """
    raw = raw if isinstance(raw, dict) else {}
    base = base if isinstance(base, dict) else {}
    raw_out = raw.get("output") if isinstance(raw.get("output"), dict) else {}
    base_out = base.get("output") if isinstance(base.get("output"), dict) else {}

    def pick(key: str, default: Any = None) -> Any:
        if key in raw and raw.get(key) is not None:
            return raw.get(key)
        if key in base and base.get(key) is not None:
            return base.get(key)
        return default

    params: Dict[str, Dict[str, Any]] = {}
    for source in (base.get("params"), raw.get("params")):
        if not isinstance(source, dict):
            continue
        for name, spec in source.items():
            if hasattr(spec, "model_dump"):
                spec = spec.model_dump()
            if not isinstance(spec, dict):
                spec = {}
            cleaned = {k: v for k, v in spec.items() if k in _PARAM_ALLOWED_FIELDS}
            cleaned.setdefault("name", name)
            cleaned.setdefault("type", "string")
            cleaned.setdefault("label", name)
            cleaned["required"] = bool(cleaned.get("required", False))
            params[name] = cleaned

    output_type = (
        raw.get("output_type")
        or raw_out.get("type")
        or base.get("output_type")
        or base_out.get("type")
        or ("image" if raw.get("type") == "image" else "video")
    )
    output_format = (
        raw.get("output_format")
        or raw_out.get("format")
        or base.get("output_format")
        or base_out.get("format")
        or {"video": "mp4", "image": "png", "audio": "wav", "text": "markdown"}.get(output_type, "mp4")
    )

    def bool_pick(explicit_keys: List[str]) -> bool:
        for src in (raw, raw_out, base, base_out):
            for key in explicit_keys:
                if key in src and src.get(key) is not None:
                    return bool(src.get(key))
        return False

    has_audio = bool_pick(["has_audio"])
    modes = raw.get("supported_modes") or base.get("supported_modes")
    if not modes:
        modes = ["text"]
        if any(k in params for k in ("first_frame", "image", "image_url", "input_image")):
            modes.append("image")
        if "first_frame" in params and "last_frame" in params:
            modes.append("first_last")
        if "ref_images" in params:
            modes.append("reference")
    if not isinstance(modes, list):
        modes = [str(modes)]
    normalized_type = str(raw.get("type") or base.get("type") or model_type or "local").lower()
    if normalized_type not in ("local", "cloud"):
        normalized_type = (model_type or "local").lower()

    requirements = raw.get("requirements") if "requirements" in raw else base.get("requirements", [])
    return {
        "name": str(pick("name", model_id) or model_id),
        "type": normalized_type,
        "description": str(pick("description", "") or ""),
        "params": params,
        "output_type": output_type,
        "output_format": output_format,
        "has_audio": has_audio,
        "supported_modes": list(modes),
        "requirements": requirements if requirements is not None else [],
        "output": {"type": output_type, "format": output_format, "has_audio": has_audio},
    }


# ============================================================
# 模型能力声明
# 前端动态渲染参数、后端校验参数都依赖这个
# ============================================================
MODEL_CAPABILITIES = {
    "minimax-h3-cloud": {
        "name": "MiniMax H3 (云端)",
        "type": "cloud",
        "description": "MiniMax H3视频生成模型，云端API调用",
        "params": {
            "prompt": {
                "type": "string",
                "required": True,
                "label": "画面描述",
                "max_length": 2000
            },
            "resolution": {
                "type": "select",
                "required": False,
                "label": "分辨率",
                "options": ["768原生", "720p", "1080P高质", "1080p"],
                "default": "768原生"
            },
            "duration": {
                "type": "int",
                "required": False,
                "label": "时长(秒)",
                "min": 5,
                "max": 10,
                "default": 5
            },
            "steps": {
                "type": "int",
                "required": False,
                "label": "采样步数",
                "min": 4,
                "max": 20,
                "default": 12
            },
            "seed": {
                "type": "int",
                "required": False,
                "label": "随机种子",
                "default": -1
            },
            "first_frame": {
                "type": "image",
                "required": False,
                "label": "首帧参考图"
            },
            "last_frame": {
                "type": "image",
                "required": False,
                "label": "尾帧参考图"
            },
            "ref_images": {
                "type": "image_list",
                "required": False,
                "label": "参考图列表",
                "max_count": 5
            }
        },
        "output": {
            "type": "video",
            "format": "mp4",
            "has_audio": True
        }
    },
    "minimax-h3-local": {
        "name": "MiniMax H3 (本地)",
        "type": "local",
        "description": "MiniMax H3视频生成模型，本地ComfyUI工作流调用",
        "params": {
            "prompt": {
                "type": "string",
                "required": True,
                "label": "画面描述",
                "max_length": 2000
            },
            "resolution": {
                "type": "select",
                "required": False,
                "label": "分辨率",
                "options": ["768原生", "720p", "1080P高质", "1080p"],
                "default": "768原生"
            },
            "duration": {
                "type": "int",
                "required": False,
                "label": "时长(秒)",
                "min": 5,
                "max": 10,
                "default": 5
            },
            "steps": {
                "type": "int",
                "required": False,
                "label": "采样步数",
                "min": 4,
                "max": 20,
                "default": 12
            },
            "seed": {
                "type": "int",
                "required": False,
                "label": "随机种子",
                "default": -1
            },
            "first_frame": {
                "type": "image",
                "required": False,
                "label": "首帧参考图"
            },
            "last_frame": {
                "type": "image",
                "required": False,
                "label": "尾帧参考图"
            },
            "ref_images": {
                "type": "image_list",
                "required": False,
                "label": "参考图列表",
                "max_count": 5
            }
        },
        "output": {
            "type": "video",
            "format": "mp4",
            "has_audio": True
        },
        "requirements": {
            "vram_gb": 8.0,
            "models": ["MiniMax-H3"]
        }
    }
}


# ============================================================
# 统一模型适配器基类
# ============================================================
class BaseModelAdapter:
    """
    所有模型适配器的统一接口
    
    所有模型（云端/本地）都必须实现这三个方法：
    - generate(params): 提交生成任务，返回job_id
    - get_status(job_id): 查询任务状态
    - get_result(job_id): 获取任务结果
    """
    
    # 类变量：全局共享的任务状态（解决多实例任务丢失问题）
    _jobs = {}
    model_id = ""
    model_type = ""
    model_name = "ModelAdapter"
    
    def __init__(self, config: Optional[Dict[str, Any]] = None):
        self.config = config or {}
        self.model_name = self.__class__.__name__
        if self.config.get("type") in ("local", "cloud"):
            self.model_type = str(self.config.get("type"))
        # 使用类变量共享任务状态，不再用实例变量
    
    def get_capabilities(self) -> Dict[str, Any]:
        """获取模型能力声明"""
        return MODEL_CAPABILITIES.get(self.model_id, {})
    
    def validate_params(self, params: Dict[str, Any]) -> Dict[str, Any]:
        """
        校验参数，返回校验后的参数
        第一阶段只做基本校验，以后完善
        """
        capabilities = self.get_capabilities()
        param_defs = capabilities.get("params", {}) if isinstance(capabilities, dict) else {}
        if not isinstance(param_defs, dict):
            param_defs = {}
        validated = {}
        
        for key, value in params.items():
            if key in param_defs:
                param_def = param_defs[key]
                if not isinstance(param_def, dict):
                    param_def = {}
                # 基本类型转换
                if param_def.get("type") == "int" and value is not None and value != "":
                    try:
                        value = int(value)
                    except (ValueError, TypeError):
                        value = param_def.get("default")
                elif param_def.get("type") == "float" and value is not None and value != "":
                    try:
                        value = float(value)
                    except (ValueError, TypeError):
                        value = param_def.get("default")
                elif param_def.get("type") == "bool" and value is not None:
                    if isinstance(value, str):
                        value = value.strip().lower() in ("1", "true", "yes", "on")
                    else:
                        value = bool(value)
                validated[key] = value
            else:
                # 未知参数直接传递
                validated[key] = value
        
        # 检查必填参数
        for key, param_def in param_defs.items():
            if not isinstance(param_def, dict):
                continue
            if param_def.get("required") and key not in validated:
                raise ValueError(f"必填参数缺失: {key}")
            if key not in validated and "default" in param_def:
                validated[key] = param_def.get("default")
        
        return validated
    
    def generate(self, params: Dict[str, Any], 
                 progress_callback: Optional[Callable[[str, float], None]] = None) -> Dict[str, Any]:
        """
        提交生成任务
        
        Args:
            params: 生成参数（prompt, resolution, duration等）
            progress_callback: 进度回调函数 callback(stage, percent)
        
        Returns:
            {"job_id": str, "success": bool, "error": str}
        """
        raise NotImplementedError("子类必须实现generate方法")
    
    def get_status(self, job_id: str) -> Dict[str, Any]:
        """
        查询任务状态
        
        Returns:
            {"status": "queued|running|completed|failed", 
             "progress": float, 
             "stage": str,
             "error": str}
        """
        if job_id in self._jobs:
            return self._jobs[job_id]
        return {"status": JOB_STATUS_FAILED, "progress": 0, "stage": "", "error": "任务不存在"}
    
    def get_result(self, job_id: str) -> Dict[str, Any]:
        """
        获取任务结果
        
        Returns:
            {"success": bool, 
             "type": "video|image",
             "url": str,
             "local_path": str,
             "metadata": dict,
             "error": str}
        """
        raise NotImplementedError("子类必须实现get_result方法")
    
    def _update_job(self, job_id: str, **kwargs):
        """更新任务状态"""
        if job_id not in self._jobs:
            self._jobs[job_id] = {"status": JOB_STATUS_QUEUED, "progress": 0, "stage": ""}
        self._jobs[job_id].update(kwargs)
        self._prune_jobs()

    def cancel(self, job_id: str) -> Dict[str, Any]:
        """取消任务（默认不支持，子类覆写）"""
        return {"success": False, "error": "该模型适配器不支持取消"}

    @classmethod
    def _prune_jobs(cls, keep: int = 300):
        """任务表只保留最近记录，避免长时间运行后内存持续增长"""
        if len(cls._jobs) <= keep:
            return
        finished = [
            (jid, info) for jid, info in cls._jobs.items()
            if info.get("status") in (JOB_STATUS_COMPLETED, JOB_STATUS_FAILED, "cancelled")
        ]
        finished.sort(key=lambda item: item[1].get("submitted_at", 0))
        for jid, _info in finished[: max(0, len(cls._jobs) - keep)]:
            cls._jobs.pop(jid, None)


# ============================================================
# MiniMax H3 云端适配器
# 包装现有的CloudClient
# ============================================================
class MiniMaxH3CloudAdapter(BaseModelAdapter):
    """MiniMax H3云端适配器"""
    
    model_id = "minimax-h3-cloud"
    model_type = "cloud"
    
    def __init__(self, config: Optional[Dict[str, Any]] = None):
        super().__init__(config)
        self._cloud_client = None
    
    def _get_cloud_client(self):
        """获取云端客户端（懒加载）"""
        if self._cloud_client is None:
            from .cloud_client import CloudClient
            self._cloud_client = CloudClient(self.config)
        return self._cloud_client
    
    def is_configured(self) -> bool:
        """检查云端API是否配置"""
        return self._get_cloud_client().is_configured()
    
    def generate(self, params: Dict[str, Any],
                 progress_callback: Optional[Callable[[str, float], None]] = None) -> Dict[str, Any]:
        """
        提交云端生成任务
        
        第一阶段：同步调用CloudClient.generate_shot，直接返回结果
        以后可以改成异步，返回job_id，然后轮询
        """
        try:
            # 校验参数
            validated = self.validate_params(params)
            
            # 分辨率转换
            resolution = validated.get("resolution", "768原生")
            width, height = self._resolution_to_wh(resolution)
            
            # 时长转帧数
            duration = int(validated.get("duration", 5))
            fps = 24
            length_frames = duration * fps + 4  # MiniMax H3的帧数计算
            
            # 调用云端客户端
            cloud_client = self._get_cloud_client()
            result = cloud_client.generate_shot(
                prompt=validated.get("prompt", ""),
                width=width,
                height=height,
                length_frames=length_frames,
                first_frame_b64=validated.get("first_frame"),
                last_frame_b64=validated.get("last_frame"),
                ref_images=validated.get("ref_images"),
                seed=int(validated.get("seed", -1)),
                progress_callback=progress_callback,
            )
            
            if result.get("success"):
                job_id = f"cloud_{int(time.time() * 1000)}"
                self._update_job(job_id, 
                                status=JOB_STATUS_COMPLETED, 
                                progress=100, 
                                stage="完成",
                                result=result)
                return {"job_id": job_id, "success": True, "error": ""}
            else:
                return {"job_id": "", "success": False, "error": result.get("error", "生成失败")}
                
        except Exception as e:
            log.error("[MiniMaxH3CloudAdapter] generate failed: %s", e)
            return {"job_id": "", "success": False, "error": str(e)}
    
    def get_result(self, job_id: str) -> Dict[str, Any]:
        """获取任务结果"""
        job = self._jobs.get(job_id)
        if not job:
            return {"success": False, "error": "任务不存在"}
        
        result = job.get("result", {})
        return {
            "success": result.get("success", False),
            "type": "video",
            "url": result.get("video_url", ""),
            "local_path": result.get("local_path", ""),
            "metadata": {
                "last_frame_b64": result.get("last_frame_b64"),
                "audio": result.get("audio")
            },
            "error": result.get("error", "")
        }
    
    def _resolution_to_wh(self, resolution: str):
        """分辨率转宽高"""
        resolution_map = {
            "768原生": (1344, 768),
            "768极速": (1344, 768),
            "720p": (1280, 720),
            "1080P高质": (1920, 1080),
            "1080P极速": (1920, 1080),
            "1080p": (1920, 1080),
        }
        return resolution_map.get(resolution, (1344, 768))


# ============================================================
# MiniMax H3 本地适配器
# 包装现有的本地工作流调用
# ============================================================
class MiniMaxH3LocalAdapter(BaseModelAdapter):
    """
    MiniMax H3本地适配器
    
    支持两种模式：
    1. 传统模式：通过GraphBuilder动态构建工作流（现有的control_desk_nodes.py逻辑）
    2. 模板模式：通过工作流模板系统调用（新的workflow_engine.py逻辑）
    
    默认使用传统模式，以后可以切换到模板模式。
    模板模式已经准备好了，以后加新模型只需要准备工作流模板+写参数映射。
    """
    
    model_id = "minimax-h3-local"
    model_type = "local"
    
    def __init__(self, config: Optional[Dict[str, Any]] = None):
        super().__init__(config)
        self._workflow_executor = None
        self._workflow_template = None
        self._templates: Dict[str, Any] = {}
        # 默认使用模板模式（实际调用ComfyUI API提交生成任务）
        self._use_template_mode = self.config.get("use_template_mode", True)
    
    def _get_workflow_executor(self):
        """获取工作流执行器（懒加载，地址跟随配置）"""
        if self._workflow_executor is None:
            from workflow_engine.workflow_engine import LocalWorkflowExecutor
            from core.config import get_config
            self._workflow_executor = LocalWorkflowExecutor(get_config().comfyui_url)
        return self._workflow_executor
    
    def _load_workflow_template(self, template_name: str = None, params: Optional[Dict[str, Any]] = None):
        """加载工作流模板（按模板 id 缓存，避免首尾帧/参考图来回切换时拿错模板）"""
        if not template_name:
            from utils.workflow_adapter import auto_select_template
            template_name = auto_select_template(model_id="minimax-h3-local", params=params)
        if template_name not in self._templates:
            from workflow_engine.workflow_manager import get_workflow_manager
            self._templates[template_name] = get_workflow_manager().get_template(template_name)
        return self._templates[template_name]

    # 柚绘标准 H3 模板（由 tools/build_h3_templates.py 从上游 V8 结构生成）
    TEMPLATE_REF2VA = "minimax-h3/ref2va/youhui_h3_ref2va_v8"
    TEMPLATE_REF2VA_2CAI = "minimax-h3/ref2va/youhui_h3_ref2va_v8_2cai"
    TEMPLATE_REF2VA_SELFLIFT = "minimax-h3/ref2va/youhui_h3_ref2va_v8_selflift"
    TEMPLATE_FL2VA_FIRST = "minimax-h3/fl2va/youhui_h3_fl2va_v8_first"
    TEMPLATE_FL2VA = "minimax-h3/fl2va/youhui_h3_fl2va_v8"

    def _pick_template_id(self, params: Dict[str, Any]) -> Optional[str]:
        """
        按镜头参数选模板：首尾帧 → fl2va，有参考图 → ref2va，纯文本 → 交给旧逻辑。
        以前不管什么镜头都走 t2va，参考图和首尾帧等于白传。
        """
        if params.get("workflow_id"):
            return str(params["workflow_id"])

        first = params.get("first_frame")
        last = params.get("last_frame")
        refs = [r for r in (params.get("ref_images") or []) if r]
        # /generate 会把 extra_params 拍平进 params，这里两种形态都认
        extra = params.get("extra_params") or {}
        if not extra:
            extra = {k: params.get(k) for k in ("second_pass", "quality", "engine") if params.get(k) is not None}

        if first and last:
            return self.TEMPLATE_FL2VA
        if first:
            return self.TEMPLATE_FL2VA_FIRST
        if refs:
            quality = str(extra.get("second_pass") or extra.get("quality") or "").lower()
            if quality in ("1", "true", "yes", "high", "2cai", "selflift"):
                if quality == "selflift":
                    return self.TEMPLATE_REF2VA_SELFLIFT
                return self.TEMPLATE_REF2VA_2CAI
            return self.TEMPLATE_REF2VA
        return None

    def _prepare_template_params(self, params: Dict[str, Any], template_id: Optional[str],
                                 comfyui_url: str) -> Dict[str, Any]:
        """把镜头参数翻译成模板认的入参：尺寸、帧数、参考素材总线、首尾帧文件名"""
        from utils.comfy_media import build_media_settings, duration_to_frames, resolution_to_size, upload_image, upload_images

        prepared = dict(params)
        # 短剧默认竖屏；用户选 16:9/横屏时别再硬按 9:16 出片
        _res = str(prepared.get("resolution") or "").lower()
        _portrait = not ("16:9" in _res or "横" in _res)
        width, height = resolution_to_size(prepared.get("resolution"), portrait=_portrait)
        prepared["width"] = width
        prepared["height"] = height
        prepared["length"] = duration_to_frames(prepared.get("duration"))
        # 老的 t2va 模板参数名是 frames，新模板是 length，两个都给，省得按模板分支
        prepared["frames"] = prepared["length"]

        if not template_id:
            return prepared

        if template_id.startswith("minimax-h3/ref2va/"):
            refs = [r for r in (prepared.get("ref_images") or []) if isinstance(r, str) and r.strip()]
            image_names = upload_images(comfyui_url, refs, limit=9) if refs else []
            prepared["media_settings"] = build_media_settings(image_names)
            log.info("[MiniMaxH3LocalAdapter] 参考图上传 %d/%d 张", len(image_names), len(refs))

        elif template_id.startswith("minimax-h3/fl2va/"):
            first = prepared.get("first_frame")
            last = prepared.get("last_frame")
            if first:
                prepared["first_frame_image"] = upload_image(comfyui_url, first)
            if last:
                prepared["last_frame_image"] = upload_image(comfyui_url, last)

        return prepared
    
    def generate(self, params: Dict[str, Any],
                 progress_callback: Optional[Callable[[str, float], None]] = None) -> Dict[str, Any]:
        """
        提交本地生成任务
        
        支持两种模式：
        - 模板模式：通过工作流模板系统调用（新的逻辑）
        - 传统模式：通过GraphBuilder动态构建工作流（现有的逻辑，由control_desk_nodes.py执行）
        """
        try:
            # 校验参数
            validated = self.validate_params(params)
            
            if self._use_template_mode:
                # 模板模式：通过工作流模板系统调用
                return self._generate_with_template(validated, progress_callback)
            else:
                # 传统模式：记录任务，实际的本地生成由control_desk_nodes.py执行
                job_id = f"local_{int(time.time() * 1000)}"
                self._update_job(job_id, 
                                status=JOB_STATUS_QUEUED, 
                                progress=0, 
                                stage="排队中",
                                params=validated)
                
                return {
                    "job_id": job_id, 
                    "success": True, 
                    "error": "",
                    "mode": "traditional",
                    "note": "传统模式：本地生成由ComfyUI节点直接执行。模板模式已就绪，可通过配置use_template_mode=True切换。"
                }
            
        except Exception as e:
            log.error("[MiniMaxH3LocalAdapter] generate failed: %s", e)
            return {"job_id": "", "success": False, "error": str(e)}
    
    def _generate_with_template(self, params: Dict[str, Any],
                                progress_callback: Optional[Callable[[str, float], None]] = None) -> Dict[str, Any]:
        """
        模板模式：通过工作流模板系统生成（异步提交）
        
        1. 加载工作流模板
        2. 参数注入
        3. 提交工作流到ComfyUI（立即返回，不等待完成）
        4. 后台任务轮询状态
        """
        try:
            # 1. 加载工作流模板（首尾帧/参考图/纯文本分别走不同模板）
            from core.config import get_config as _cfg_getter
            comfyui_url = _cfg_getter().comfyui_url
            template_id = params.get("workflow_id") or self._pick_template_id(params)
            params = self._prepare_template_params(params, template_id, comfyui_url)
            template = self._load_workflow_template(template_id, params)
            if template is None:
                return {"job_id": "", "success": False, "error": f"工作流模板不存在: {template_id or '自动选择'}"}
            
            # 1.5 提交前体检：模型/节点缺失就别提交了，让用户直接看到缺什么
            try:
                from core.preflight import preflight_template
                from core.config import get_config as _get_cfg
                _cfg = _get_cfg()
                check = preflight_template(template, _cfg.comfyui_url, _cfg.comfyui_path or "")
                if not check.get("ok"):
                    return {"job_id": "", "success": False, "error": check.get("message", "工作流预检未通过")}
            except Exception as _e:  # noqa: BLE001
                log.debug("[MiniMaxH3LocalAdapter] 工作流预检跳过: %s", _e)

            # 2. 处理seed=-1（随机种子）
            if params.get("seed", -1) == -1:
                params["seed"] = random.randint(0, 2**31 - 1)
            
            # 3. 参数注入
            from workflow_engine.workflow_engine import ParamInjector
            injector = ParamInjector(template.get("param_mapping", {}))
            workflow = injector.inject(template.get("workflow", {}), params)
            
            # 3. 提交工作流到ComfyUI（异步，立即返回）
            executor = self._get_workflow_executor()
            output_mapping = template.get("output_mapping", {})
            
            submit_result = executor.submit(workflow)
            if not submit_result["success"]:
                return {"job_id": "", "success": False, "error": submit_result["error"]}
            
            prompt_id = submit_result["prompt_id"]
            
            # 4. 创建job_id并记录任务（状态为running，后台轮询更新）
            job_id = f"local_template_{int(time.time() * 1000)}"
            
            # 保存prompt_id和output_mapping，供get_status和get_result使用
            self._jobs[job_id] = {
                "status": JOB_STATUS_RUNNING,
                "progress": 0,
                "stage": "提交到ComfyUI",
                "prompt_id": prompt_id,
                "output_mapping": output_mapping,
                "executor": executor,
                "submitted_at": time.time()
            }
            
            return {
                "job_id": job_id, 
                "success": True, 
                "error": "",
                "mode": "template",
                "status": JOB_STATUS_RUNNING,
                "prompt_id": prompt_id
            }
            
        except Exception as e:
            log.error("[MiniMaxH3LocalAdapter] _generate_with_template failed: %s", e)
            return {"job_id": "", "success": False, "error": str(e)}
    
    def get_status(self, job_id: str) -> Dict[str, Any]:
        """查询任务状态（模板模式：查询ComfyUI任务状态）"""
        job = self._jobs.get(job_id)
        if not job:
            return {"status": JOB_STATUS_FAILED, "progress": 0, "stage": "", "error": "任务不存在"}

        # 已取消/已完成的任务不再回查 ComfyUI：
        # 否则取消后队列里找不到 prompt，会被过期的"任务丢失"逻辑改判成失败
        if job.get("status") in ("cancelled", JOB_STATUS_COMPLETED):
            return {
                "status": job["status"],
                "progress": job.get("progress", 0),
                "stage": job.get("stage", ""),
                "error": job.get("error", ""),
            }

        # 模板模式：查询ComfyUI的任务状态
        if "prompt_id" in job and "executor" in job:
            prompt_id = job["prompt_id"]
            executor = job["executor"]

            try:
                status = executor.poll_status(prompt_id)
                current_status = status.get("status", "running")
                progress = status.get("progress", 0)

                # ComfyUI 执行器返回 success/error/generating/waiting，
                # 这里必须映射成统一状态，否则永远等不到 completed，结果也就取不到
                mapped = {
                    "success": JOB_STATUS_COMPLETED,
                    "completed": JOB_STATUS_COMPLETED,
                    "error": JOB_STATUS_FAILED,
                    "failed": JOB_STATUS_FAILED,
                    "cancelled": "cancelled",
                    "waiting": JOB_STATUS_QUEUED,
                    "generating": JOB_STATUS_RUNNING,
                    "running": JOB_STATUS_RUNNING,
                }.get(current_status, current_status)

                job["status"] = mapped
                job["progress"] = progress
                job["stage"] = status.get("stage", current_status)
                if status.get("error"):
                    job["error"] = status["error"]

                # 完成时立刻取回结果，避免上层拿到 completed 却没有文件
                if mapped == JOB_STATUS_COMPLETED and "result" not in job:
                    output_mapping = job.get("output_mapping", {})
                    result = executor.get_result(prompt_id, output_mapping)
                    job["result"] = result
                    if not result.get("success"):
                        job["status"] = JOB_STATUS_FAILED
                        job["error"] = result.get("error") or "结果提取失败"
                elif mapped == JOB_STATUS_COMPLETED:
                    # 已取过结果但提取失败过的，补一次
                    if not (job.get("result") or {}).get("success"):
                        result = executor.get_result(prompt_id, job.get("output_mapping", {}))
                        job["result"] = result
                        if not result.get("success"):
                            job["status"] = JOB_STATUS_FAILED
                            job["error"] = result.get("error") or "结果提取失败"

                return {
                    "status": job["status"],
                    "progress": job.get("progress", 0),
                    "stage": job.get("stage", ""),
                    "error": job.get("error", "") if job["status"] == JOB_STATUS_FAILED else "",
                }
            except Exception as e:
                log.error("[MiniMaxH3LocalAdapter] get_status failed: %s", e)
                return {"status": JOB_STATUS_FAILED, "progress": 0, "stage": "", "error": str(e)}

        # 传统模式：返回本地存储的状态
        return {
            "status": job.get("status", "unknown"),
            "progress": job.get("progress", 0),
            "stage": job.get("stage", ""),
            "error": job.get("error", "")
        }

    def cancel(self, job_id: str) -> Dict[str, Any]:
        """取消本地任务：从 ComfyUI 队列删除 + 中断正在跑的生成"""
        job = self._jobs.get(job_id)
        if not job:
            return {"success": False, "error": "任务不存在"}
        if job.get("status") in (JOB_STATUS_COMPLETED, JOB_STATUS_FAILED, "cancelled"):
            return {"success": False, "error": f"任务已结束（{job.get('status')}）"}

        prompt_id = job.get("prompt_id")
        executor = job.get("executor")
        detail = ""
        if prompt_id and executor and hasattr(executor, "cancel"):
            res = executor.cancel(prompt_id)
            detail = res.get("detail", "")

        job["status"] = "cancelled"
        job["stage"] = "已取消"
        return {"success": True, "detail": detail or "已在本地标记取消"}
    
    def get_result(self, job_id: str) -> Dict[str, Any]:
        """获取任务结果"""
        job = self._jobs.get(job_id)
        if not job:
            return {"success": False, "error": "任务不存在"}
        
        # 模板模式：如果已经获取了结果，直接返回
        if "result" in job:
            return job["result"]
        
        # 模板模式：如果任务已完成但还没获取结果，现在获取
        if job.get("status") in (JOB_STATUS_COMPLETED, "success") and "prompt_id" in job:
            prompt_id = job["prompt_id"]
            executor = job.get("executor")
            output_mapping = job.get("output_mapping", {})
            
            if prompt_id and executor:
                try:
                    result = executor.get_result(prompt_id, output_mapping)
                    job["result"] = result
                    return result
                except Exception as e:
                    log.error("[MiniMaxH3LocalAdapter] get_result failed: %s", e)
                    return {"success": False, "error": str(e)}
        
        # 传统模式：本地生成的结果由control_desk_nodes.py直接返回
        return {
            "success": False,
            "type": "video",
            "url": "",
            "local_path": "",
            "metadata": {},
            "error": "任务尚未完成或结果不可用"
        }


# ============================================================
# 通用本地适配器（模板驱动，不认识具体模型）
# ============================================================

class GenericLocalAdapter(BaseModelAdapter):
    """
    通用本地适配器：
      - 模板从 workflow_templates/<model_id>/ 自动发现
      - 认什么参数看模板的 io 声明（template_io.derive_io）
      - 参考图/首尾帧由 io.media 决定怎么编码
      - 加新模型 = 加模板（+可选 io），不改这里
    """

    model_id = "generic-local"
    model_type = "local"

    def __init__(self, config: Optional[Dict[str, Any]] = None):
        super().__init__(config)
        self.model_id = (config or {}).get("model_id") or self.model_id
        self._runner = None

    # ---------- 执行器 ----------
    def _get_runner(self):
        if self._runner is None:
            from core.config import get_config
            try:
                url = get_config().comfyui_url
            except Exception:  # noqa: BLE001
                url = "http://127.0.0.1:8188"
            from workflow_engine.template_runner import TemplateRunner

            self._runner = TemplateRunner(
                self.model_id,
                comfyui_url=url,
                template_ids=(self.config or {}).get("template_ids"),
                default_template_id=(self.config or {}).get("default_template_id"),
            )
        return self._runner

    def _derived_capability(self) -> Dict[str, Any]:
        """按模板 io 现场推导能力（不写死任何模型）"""
        try:
            from workflow_engine.template_io import derive_io

            candidates = self._get_runner().candidates()
            if not candidates:
                return {}
            best = max((io for _tid, _tpl, io in candidates), key=lambda io: io.ref_images + io.first_frame)
            merged = best.capabilities()
            display_name = ""
            has_audio = False
            for _tid, tpl, _io in candidates:
                display_name = str(tpl.get("display_name") or "").strip() or display_name
                workflow = tpl.get("workflow") or {}
                classes = {str((node or {}).get("class_type") or "") for node in workflow.values()
                           if isinstance(node, dict)}
                if any(("Audio" in c and ("Save" in c or "Decode" in c)) for c in classes):
                    has_audio = True
            merged.update({
                "name": display_name or self.model_id,
                "type": "local",
                "description": f"本地模型（模板驱动）：{len(candidates)} 个模板",
                "has_audio": has_audio,
                "output_type": best.output or "video",
                "output_format": "mp4" if best.output == "video" else (
                    "png" if best.output == "image" else "wav" if best.output == "audio" else "txt"),
            })
            modes = ["text"]
            if best.first_frame:
                modes.append("image")
            if best.first_frame and best.last_frame:
                modes.append("first_last")
            if best.ref_images:
                modes.append("reference")
            merged["supported_modes"] = modes
            return merged
        except Exception as exc:  # noqa: BLE001
            log.debug("[GenericLocalAdapter] 能力推导失败: %s", exc)
            return {}

    def get_capabilities(self) -> Dict[str, Any]:
        """配置声明 > 静态声明 > 模板 io 推导；三者同结构并做字段合并，前端不用改"""
        config_caps = (self.config or {}).get("capability")
        config_caps = config_caps if isinstance(config_caps, dict) else {}
        static_caps = MODEL_CAPABILITIES.get(self.model_id) or {}
        # 模板 io 始终推导一次：即使有静态能力，也能补齐新模板新增的参数/首尾帧能力
        derived_caps = self._derived_capability()

        base: Dict[str, Any] = {}
        if static_caps:
            base = dict(static_caps)
        elif derived_caps:
            base = dict(derived_caps)
        if static_caps and derived_caps:
            # 静态声明为主，模板推导补齐缺失参数（例如新模板额外支持首尾帧）
            base = dict(static_caps)
            base_params = dict(base.get("params") or {})
            for name, spec in (derived_caps.get("params") or {}).items():
                base_params.setdefault(name, spec)
            base["params"] = base_params

        caps = normalize_capability(config_caps, self.model_id, "local", base=base)
        # 本地模型的输出类型由模板决定（模板 io 是真实能力），避免前端默认 video 把图片模型带偏
        if derived_caps and derived_caps.get("output_type"):
            out_type = str(derived_caps.get("output_type"))
            caps["output_type"] = out_type
            caps["output_format"] = str(derived_caps.get("output_format") or caps.get("output_format") or "")
            caps["has_audio"] = bool(derived_caps.get("has_audio", caps.get("has_audio", False)))
            caps["output"] = {"type": out_type, "format": caps["output_format"], "has_audio": caps["has_audio"]}
        if base and not caps.get("name"):
            caps["name"] = base.get("name", self.model_id)
        if not caps.get("description"):
            caps["description"] = (self.config or {}).get("description") or (
                base.get("description") if base else f"本地模型：{self.model_id}")
        return caps

    # ---------- 生成 ----------
    def generate(self, params: Dict[str, Any],
                 progress_callback: Optional[Callable[[str, float], None]] = None) -> Dict[str, Any]:
        try:
            validated = self.validate_params(params)
        except ValueError as exc:
            return {"job_id": "", "success": False, "status": JOB_STATUS_FAILED, "error": str(exc)}

        runner = self._get_runner()
        try:
            result = runner.submit(validated, progress_callback)
        except Exception as exc:  # noqa: BLE001
            log.error("[GenericLocalAdapter] generate: %s", exc)
            return {"job_id": "", "success": False, "status": JOB_STATUS_FAILED, "error": str(exc)}
        if not result.get("ok"):
            return {"job_id": "", "success": False, "status": JOB_STATUS_FAILED,
                    "error": result.get("error") or "提交失败"}

        job_id = f"local_{self.model_id}_{int(time.time() * 1000)}"
        self._jobs[job_id] = {
            "status": JOB_STATUS_RUNNING,
            "progress": 0,
            "stage": "提交到ComfyUI",
            "prompt_id": result.get("prompt_id", ""),
            "output_mapping": result.get("output_mapping") or {},
            "executor": result.get("executor"),
            "template_id": result.get("template_id", ""),
            "params": result.get("params") or {},
            "submitted_at": time.time(),
        }
        return {
            "job_id": job_id,
            "success": True,
            "status": JOB_STATUS_RUNNING,
            "error": "",
            "mode": "template",
            "template_id": result.get("template_id", ""),
            "note": "；".join(result.get("notes") or []),
        }

    # ---------- 状态 / 结果 ----------
    def get_status(self, job_id: str) -> Dict[str, Any]:
        from workflow_engine.template_runner import map_status

        job = self._jobs.get(job_id)
        if not job:
            return {"status": JOB_STATUS_FAILED, "progress": 0, "stage": "", "error": "任务不存在"}
        if job.get("status") in ("cancelled", JOB_STATUS_COMPLETED):
            return {"status": job["status"], "progress": job.get("progress", 0),
                    "stage": job.get("stage", ""), "error": job.get("error", "")}

        executor = job.get("executor")
        prompt_id = job.get("prompt_id")
        if not executor or not prompt_id:
            return {"status": job.get("status", "unknown"), "progress": job.get("progress", 0),
                    "stage": job.get("stage", ""), "error": job.get("error", "")}

        try:
            raw = executor.poll_status(prompt_id)
            status = map_status(raw.get("status"))
            job.update(status=status, progress=raw.get("progress", 0), stage=raw.get("stage", ""))
            if raw.get("error"):
                job["error"] = raw["error"]

            if status == JOB_STATUS_COMPLETED:
                if not (job.get("result") or {}).get("success"):
                    job["result"] = executor.get_result(prompt_id, job.get("output_mapping") or {})
                    if not job["result"].get("success"):
                        job["status"] = JOB_STATUS_FAILED
                        job["error"] = job["result"].get("error") or "结果提取失败"
            return {"status": job["status"], "progress": job.get("progress", 0),
                    "stage": job.get("stage", ""),
                    "error": job.get("error", "") if job["status"] == JOB_STATUS_FAILED else ""}
        except Exception as exc:  # noqa: BLE001
            log.error("[GenericLocalAdapter] get_status: %s", exc)
            return {"status": JOB_STATUS_FAILED, "progress": 0, "stage": "", "error": str(exc)}

    def get_result(self, job_id: str) -> Dict[str, Any]:
        job = self._jobs.get(job_id)
        if not job:
            return {"success": False, "error": "任务不存在"}
        if job.get("result"):
            return job["result"]
        if job.get("status") == JOB_STATUS_COMPLETED and job.get("executor"):
            result = job["executor"].get_result(job.get("prompt_id", ""), job.get("output_mapping") or {})
            job["result"] = result
            return result
        return {"success": False, "type": self.get_capabilities().get("output_type", "video"),
                "url": "", "local_path": "", "metadata": {},
                "error": "任务尚未完成或结果不可用"}

    def cancel(self, job_id: str) -> Dict[str, Any]:
        job = self._jobs.get(job_id)
        if not job:
            return {"success": False, "error": "任务不存在"}
        if job.get("status") in (JOB_STATUS_COMPLETED, JOB_STATUS_FAILED, "cancelled"):
            return {"success": False, "error": f"任务已结束（{job.get('status')}）"}
        detail = ""
        if job.get("prompt_id") and job.get("executor"):
            try:
                detail = job["executor"].cancel(job["prompt_id"]).get("detail", "")
            except Exception:  # noqa: BLE001
                detail = ""
        job["status"] = "cancelled"
        job["stage"] = "已取消"
        return {"success": True, "detail": detail or "已在本地标记取消"}


# ============================================================
# 通用云端适配器（声明式 HTTP 协议）
# ============================================================
class CloudRequestError(RuntimeError):
    """云端 HTTP 请求错误，带状态码方便区分 404/鉴权失败等"""

    def __init__(self, message: str, status_code: int = 0):
        super().__init__(message)
        self.status_code = int(status_code or 0)


class GenericCloudAdapter(BaseModelAdapter):
    """通用云端适配器：配置驱动，不再只认 MiniMax H3。

    支持：
      - generic：提交 → 轮询 → 取结果（submit_path / status_path / result_path 可覆盖）
      - openai_images：OpenAI 兼容 /images/generations（同步返回 url / b64_json）
      - openai_chat：OpenAI 兼容 /chat/completions（文本）
      - runninghub / comfyui_cloud：常见云端 ComfyUI 协议预设

    协议、端点、字段映射、状态字段路径都能写在模型配置里；只填 api_base + api_key 时
    按输出类型自动选择最接近的协议。
    """

    model_type = "cloud"
    _CLOUD_TIMEOUT = 60
    _MAX_REDIRECTS = 5

    def __init__(self, config: Optional[Dict[str, Any]] = None):
        super().__init__(config)
        self.model_id = (config or {}).get("model_id") or (config or {}).get("id") or "generic-cloud"
        self.model_type = "cloud"

    # ---------- 配置 / 能力 ----------
    def get_capabilities(self) -> Dict[str, Any]:
        config_caps = (self.config or {}).get("capability")
        config_caps = config_caps if isinstance(config_caps, dict) else {}
        static_caps = MODEL_CAPABILITIES.get(self.model_id) or {}
        caps = normalize_capability(config_caps, self.model_id, "cloud", base=static_caps or None)
        if not caps.get("description"):
            caps["description"] = (self.config or {}).get("description") or f"云端模型：{self.model_id}"
        if (not config_caps.get("name")) and (self.config or {}).get("name"):
            caps["name"] = self.config["name"]
        return caps

    def _api_base(self) -> str:
        return str((self.config or {}).get("api_base") or (self.config or {}).get("base_url") or "").rstrip("/")

    def _api_key(self) -> str:
        key = str((self.config or {}).get("api_key") or "")
        return "" if key == "__MASKED__" else key

    def is_configured(self) -> bool:
        base = self._api_base()
        return bool(base and base.startswith(("http://", "https://")))

    def _protocol(self) -> str:
        requested = str((self.config or {}).get("protocol") or (self.config or {}).get("provider") or "").strip().lower()
        aliases = {"custom": "generic", "auto": "", "openai": "openai_chat"}
        requested = aliases.get(requested, requested)
        if requested:
            return requested
        if any((self.config or {}).get(k) for k in ("submit_url", "submit_path", "endpoint")):
            return "generic"
        output_type = self.get_capabilities().get("output_type", "video")
        if output_type == "image":
            return "openai_images"
        if output_type == "text":
            return "openai_chat"
        return "generic"

    # ---------- HTTP ----------
    def _validate_url(self, url: str) -> str:
        from utils.security import is_public_http_url

        if not is_public_http_url(url):
            raise ValueError("云端 API 地址不安全：只允许公网 http/https 地址，已拦截内网/回环/元数据地址")
        return url

    def _headers(self) -> Dict[str, str]:
        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        custom = (self.config or {}).get("headers")
        if isinstance(custom, dict):
            headers.update({str(k): str(v) for k, v in custom.items()})
        key = self._api_key()
        if key:
            auth_header = str((self.config or {}).get("auth_header") or "Authorization")
            scheme = str((self.config or {}).get("auth_scheme") or "Bearer")
            headers[auth_header] = f"{scheme} {key}".strip()
        return headers

    def _request_json(self, method: str, url: str, payload: Optional[Dict[str, Any]] = None,
                      timeout: Optional[float] = None) -> Dict[str, Any]:
        from urllib.parse import urljoin

        current_url = self._validate_url(url)
        current_method = method.upper()
        current_payload = payload
        timeout = float(timeout or (self.config or {}).get("timeout") or self._CLOUD_TIMEOUT)
        resp = None
        for hop in range(self._MAX_REDIRECTS + 1):
            try:
                resp = requests.request(
                    method=current_method, url=current_url, headers=self._headers(),
                    json=current_payload if current_payload is not None else None,
                    timeout=timeout, allow_redirects=False,
                )
            except requests.RequestException as exc:
                raise CloudRequestError(f"网络请求失败: {exc}") from exc
            if resp.status_code not in (301, 302, 303, 307, 308):
                break
            headers = getattr(resp, "headers", {}) or {}
            location = headers.get("Location") or headers.get("location") or ""
            if not isinstance(location, str) or not location.strip():
                raise CloudRequestError("云端重定向缺少 Location", resp.status_code)
            if hop >= self._MAX_REDIRECTS:
                raise CloudRequestError(f"云端重定向次数过多（超过 {self._MAX_REDIRECTS} 次）", resp.status_code)
            # 每一跳都重新做公网校验，防止公网地址 30x 跳转到内网/元数据地址
            current_url = self._validate_url(urljoin(current_url, location.strip()))
            if resp.status_code == 303 or (resp.status_code in (301, 302) and current_method == "POST"):
                current_method = "GET"
                current_payload = None
        if resp is None:
            raise CloudRequestError("网络请求未返回响应")
        if resp.status_code >= 400:
            snippet = (getattr(resp, "text", "") or "")[:300]
            raise CloudRequestError(f"HTTP {resp.status_code}: {snippet}", resp.status_code)
        if not getattr(resp, "content", b""):
            return {}
        try:
            data = resp.json()
        except Exception as exc:  # noqa: BLE001
            raise CloudRequestError(f"云端返回的不是 JSON: {str(exc)[:120]}", resp.status_code) from exc
        return data if isinstance(data, dict) else {"data": data}

    # ---------- 字段映射工具 ----------
    @staticmethod
    def _dig(data: Any, path: Any) -> Any:
        if not path:
            return None
        cur = data
        text = str(path).lstrip("$").lstrip(".")
        for part in text.replace("[", ".").replace("]", "").split("."):
            part = part.strip()
            if not part:
                continue
            if isinstance(cur, dict):
                if part not in cur:
                    return None
                cur = cur[part]
            elif isinstance(cur, list):
                try:
                    cur = cur[int(part)]
                except (ValueError, IndexError):
                    return None
            else:
                return None
        return cur

    @staticmethod
    def _find_by_keys(data: Any, keys: List[str], max_depth: int = 6) -> Any:
        keyset = {str(k).lower() for k in keys}
        stack = [(data, 0)]
        while stack:
            node, depth = stack.pop(0)
            if isinstance(node, dict):
                for key, value in node.items():
                    if str(key).lower() in keyset and value not in (None, "", [], {}):
                        return value
                if depth < max_depth:
                    for value in node.values():
                        if isinstance(value, (dict, list)):
                            stack.append((value, depth + 1))
            elif isinstance(node, list):
                if depth < max_depth:
                    for value in node:
                        if isinstance(value, (dict, list)):
                            stack.append((value, depth + 1))
        return None

    def _mapped(self, data: Any, key: str) -> Any:
        mapping = (self.config or {}).get("response_mapping")
        if isinstance(mapping, dict) and mapping.get(key):
            value = self._dig(data, mapping.get(key))
            if value not in (None, ""):
                return value
        return None

    def _extract_job_id(self, data: Any) -> str:
        value = self._mapped(data, "job_id")
        if value in (None, ""):
            value = self._find_by_keys(data, [
                "task_id", "taskId", "job_id", "jobId", "prompt_id", "promptId",
                "request_id", "requestId", "id",
            ])
        return str(value) if value not in (None, "") else ""

    def _extract_result_url(self, data: Any) -> str:
        value = self._mapped(data, "result_url")
        if value in (None, ""):
            value = self._find_by_keys(data, [
                "video_url", "videoUrl", "output_url", "outputUrl", "result_url", "resultUrl",
                "image_url", "imageUrl", "audio_url", "audioUrl", "url",
                "output", "result", "video", "image",
            ])
        if isinstance(value, dict):
            value = self._find_by_keys(value, ["url", "video_url", "image_url", "output_url", "result_url", "src"])
        if isinstance(value, list):
            value = self._find_by_keys(value, ["url", "video_url", "image_url", "output_url", "result_url", "src"])
        if isinstance(value, str) and value.strip():
            url = value.strip()
            base = self._api_base()
            if url.startswith("/") and base:
                url = f"{base}{url}"
            # 只接受可访问的远程地址或内联 data URL，拒绝 file:// / javascript: 等危险协议
            allowed_prefixes = ("http://", "https://", "data:image/", "data:video/", "data:audio/")
            if url.lower().startswith(allowed_prefixes):
                return url
        return ""

    def _extract_error(self, data: Any) -> str:
        value = self._mapped(data, "error")
        if value in (None, ""):
            value = self._find_by_keys(data, [
                "error", "error_message", "errorMessage", "fail_reason", "failReason", "message", "msg",
            ])
        if isinstance(value, dict):
            value = value.get("message") or value.get("msg") or str(value)
        return str(value) if value not in (None, "") else ""

    def _extract_state(self, data: Any) -> str:
        value = self._mapped(data, "status")
        if value in (None, ""):
            value = self._find_by_keys(data, [
                "status", "state", "task_status", "taskStatus", "task_state", "taskState", "phase", "finished", "done",
            ])
        if isinstance(value, bool):
            return "completed" if value else "running"
        return str(value or "").strip().lower()

    def _extract_progress(self, data: Any) -> int:
        value = self._mapped(data, "progress")
        if value in (None, ""):
            value = self._find_by_keys(data, ["progress", "percent", "percentage", "progress_percent"])
        try:
            if isinstance(value, str):
                value = value.strip().rstrip("%")
            number = float(value)
        except (TypeError, ValueError):
            return 0
        if 0 < number <= 1 and isinstance(value, (int, float, str)) and "." in str(value):
            number *= 100
        return max(0, min(100, int(round(number))))

    @staticmethod
    def _set_path(target: Dict[str, Any], path: str, value: Any) -> None:
        parts = [p for p in str(path).split(".") if p]
        if not parts:
            return
        cur = target
        for part in parts[:-1]:
            if not isinstance(cur.get(part), dict):
                cur[part] = {}
            cur = cur[part]
        cur[parts[-1]] = value

    def _result_type(self) -> str:
        return str(self.get_capabilities().get("output_type") or "video")

    def _make_result(self, url: str = "", result_type: Optional[str] = None,
                     metadata: Optional[Dict[str, Any]] = None, text: str = "") -> Dict[str, Any]:
        rtype = result_type or self._result_type()
        result: Dict[str, Any] = {
            "success": bool(url or text),
            "type": rtype,
            "url": url,
            "local_path": "",
            "metadata": metadata or {},
            "error": "" if (url or text) else "云端未返回结果地址",
        }
        if text:
            result["text"] = text
            result["metadata"] = {**result.get("metadata", {}), "text": text}
        return result

    def _join(self, base: str, path: str) -> str:
        path = str(path or "").strip()
        if path.startswith(("http://", "https://")):
            return path
        return f"{base.rstrip('/')}/{path.lstrip('/')}"

    # ---------- 请求构造 ----------
    def _core_params(self, validated: Dict[str, Any]) -> Dict[str, Any]:
        skip = {"extra_params", "workflow_id", "model_id", "use_template_mode", "protocol"}
        out: Dict[str, Any] = {}
        for key, value in validated.items():
            if key in skip or value is None or value == "":
                continue
            if isinstance(value, (dict, list)) and not value:
                continue
            out[key] = value
        extra = validated.get("extra_params")
        if isinstance(extra, dict):
            for key, value in extra.items():
                if value is not None and value != "" and key not in out:
                    out[key] = value
        return out

    def _mapped_payload(self, validated: Dict[str, Any], protocol: str) -> Dict[str, Any]:
        params = self._core_params(validated)
        mapping = (self.config or {}).get("param_mapping")
        mapping = mapping if isinstance(mapping, dict) else {}
        payload: Dict[str, Any] = {}
        for key, value in params.items():
            target = mapping.get(key, key)
            if target is False or target is None or target == "":
                continue
            self._set_path(payload, str(target), value)

        # OpenAI 图片接口的 size 换算
        if protocol == "openai_images" and "size" not in payload:
            size = params.get("size") or params.get("resolution")
            if not size and params.get("width") and params.get("height"):
                size = f"{int(params['width'])}x{int(params['height'])}"
            if isinstance(size, str) and size.strip():
                payload["size"] = size.strip()
        if protocol == "openai_images":
            # steps/seed 这类本地采样参数不属于 OpenAI 图片标准字段，未显式映射就丢掉
            for key in ("resolution", "duration", "steps", "seed", "aspect_ratio"):
                if key not in mapping:
                    payload.pop(key, None)

        if protocol == "runninghub":
            from utils.comfy_media import resolution_to_size

            resolution = params.get("resolution") or "720p"
            try:
                width, height = resolution_to_size(resolution, portrait=False)
            except Exception:  # noqa: BLE001
                width, height = 1280, 720
            duration = int(params.get("duration") or 5)
            payload.setdefault("width", width)
            payload.setdefault("height", height)
            payload.setdefault("length", duration * 24 + 4)
            payload.setdefault("seed", int(params.get("seed") if params.get("seed") is not None else -1))
            payload.setdefault("model", (self.config or {}).get("model") or self.model_id)
            for key in ("resolution", "duration", "steps", "aspect_ratio"):
                if key not in mapping:
                    payload.pop(key, None)

        if protocol == "comfyui_cloud":
            if (self.config or {}).get("workflow_id"):
                payload.setdefault("workflow_id", self.config.get("workflow_id"))
            payload.setdefault("model", (self.config or {}).get("model") or self.model_id)

        if (self.config or {}).get("send_model", True) and protocol not in ("runninghub",):
            model_target = mapping.get("model")
            if model_target is not False and model_target is not None and model_target != "":
                self._set_path(payload, str(model_target), (self.config or {}).get("model") or self.model_id)
            elif protocol not in ("openai_images",) or "model" not in payload:
                payload.setdefault("model", (self.config or {}).get("model") or self.model_id)
        if (self.config or {}).get("workflow_id") and protocol == "generic":
            payload.setdefault("workflow_id", self.config.get("workflow_id"))
        return payload

    def _build_body(self, protocol: str, validated: Dict[str, Any]) -> Dict[str, Any]:
        params = self._core_params(validated)
        extra_body = (self.config or {}).get("extra_body") or (self.config or {}).get("static_params")
        extra_body = dict(extra_body) if isinstance(extra_body, dict) else {}

        if protocol == "openai_chat":
            body: Dict[str, Any] = {"messages": [{"role": "user", "content": str(params.get("prompt") or "")}]}
            if params.get("temperature") is not None:
                body["temperature"] = params["temperature"]
            if params.get("max_tokens") is not None:
                body["max_tokens"] = params["max_tokens"]
            body.setdefault("model", (self.config or {}).get("model") or self.model_id)
            body.update({k: v for k, v in extra_body.items() if k not in body})
            return body

        if protocol == "runninghub":
            payload = self._mapped_payload(validated, protocol)
            return {"workflowId": (self.config or {}).get("workflow_id") or "", "parameters": payload}

        payload = self._mapped_payload(validated, protocol)
        body = dict(extra_body)
        wrapper = str((self.config or {}).get("body_wrapper") or "").strip()
        if wrapper:
            body[wrapper] = payload
        else:
            body.update(payload)
        return body

    def _submit_url(self, protocol: str) -> str:
        base = self._api_base()
        explicit = (self.config or {}).get("submit_url")
        if explicit:
            return self._join(base, explicit)
        endpoint = (self.config or {}).get("endpoint") or (self.config or {}).get("submit_path")
        if endpoint:
            return self._join(base, endpoint)
        defaults = {
            "openai_images": "/images/generations",
            "openai_chat": "/chat/completions",
            "runninghub": "/api/v1/generate",
            "comfyui_cloud": "/api/v1/prompt",
            "generic": "/generate",
        }
        return self._join(base, defaults.get(protocol, "/generate"))

    def _status_url_candidates(self, protocol: str) -> List[str]:
        base = self._api_base()
        explicit = (self.config or {}).get("status_url") or (self.config or {}).get("status_endpoint")
        if explicit:
            return [self._join(base, explicit)]
        path = (self.config or {}).get("status_path")
        if path:
            return [self._join(base, path)]
        defaults = {
            "runninghub": ["/api/v1/generate/{id}"],
            "comfyui_cloud": ["/api/v1/history/{id}"],
            "generic": ["/tasks/{id}", "/status/{id}", "/task/{id}", "/jobs/{id}", "/result/{id}", "/generate/{id}", "/{id}"],
        }
        return [self._join(base, item) for item in defaults.get(protocol, defaults["generic"])]

    @staticmethod
    def _format_url(template: str, task_id: str) -> str:
        if "{" in template:
            return template.format(task_id=task_id, job_id=task_id, id=task_id)
        return f"{template.rstrip('/')}/{task_id}"

    # ---------- 同步协议（OpenAI 兼容） ----------
    def _sync_generate(self, protocol: str, validated: Dict[str, Any]) -> Dict[str, Any]:
        url = self._submit_url(protocol)
        body = self._build_body(protocol, validated)
        data = self._request_json("POST", url, body)
        if protocol == "openai_chat":
            content = self._dig(data, "choices.0.message.content")
            if not content:
                content = self._find_by_keys(data, ["content", "text", "output_text"])
            if not content:
                return self._make_result(text="", metadata={"error": self._extract_error(data) or "文本接口未返回内容"})
            return self._make_result(text=str(content))
        # openai_images：url 或 b64_json
        result_url = self._extract_result_url(data)
        if not result_url:
            b64 = self._find_by_keys(data, ["b64_json", "b64", "base64"])
            if b64:
                result_url = f"data:image/png;base64,{b64}"
        if not result_url:
            return self._make_result(url="", metadata={"error": self._extract_error(data) or "图片接口未返回结果"})
        return self._make_result(url=result_url)

    # ---------- 提交 / 轮询 / 结果 ----------
    def generate(self, params: Dict[str, Any],
                 progress_callback: Optional[Callable[[str, float], None]] = None) -> Dict[str, Any]:
        if not self.is_configured():
            return {"job_id": "", "success": False, "status": JOB_STATUS_FAILED,
                    "error": "云端模型未配置 api_base（需为 http/https 公网地址）"}
        try:
            validated = self.validate_params(params)
            protocol = self._protocol()
            if protocol in ("openai_images", "openai_chat"):
                result = self._sync_generate(protocol, validated)
                if not result.get("success"):
                    return {"job_id": "", "success": False, "status": JOB_STATUS_FAILED,
                            "error": result.get("metadata", {}).get("error") or result.get("error") or "云端生成失败"}
                job_id = f"{self.model_id}_{int(time.time() * 1000)}"
                self._update_job(job_id, status=JOB_STATUS_COMPLETED, progress=100, stage="完成",
                                 result=result, submitted_at=time.time())
                if progress_callback:
                    progress_callback("完成", 100)
                return {"job_id": job_id, "success": True, "status": JOB_STATUS_COMPLETED, "error": ""}

            submit_url = self._submit_url(protocol)
            body = self._build_body(protocol, validated)
            data = self._request_json("POST", submit_url, body)

            result_url = self._extract_result_url(data)
            task_id = self._extract_job_id(data)
            if not result_url and (data.get("success") is False or (not task_id and data.get("error"))):
                raise RuntimeError(self._extract_error(data) or "云端任务提交失败")
            if not result_url and not task_id:
                raise RuntimeError(self._extract_error(data) or "云端未返回 task_id 或结果地址")

            job_id = f"{self.model_id}_{int(time.time() * 1000)}"
            now = time.time()
            if result_url:
                result = self._make_result(url=result_url)
                self._update_job(job_id, status=JOB_STATUS_COMPLETED, progress=100, stage="完成",
                                 task_id=task_id, protocol=protocol, result=result,
                                 submitted_at=now)
                return {"job_id": job_id, "success": True, "status": JOB_STATUS_COMPLETED, "error": ""}

            self._update_job(job_id, status=JOB_STATUS_QUEUED, progress=0, stage="排队中",
                             task_id=task_id, protocol=protocol, status_url="", submitted_at=now)
            return {"job_id": job_id, "success": True, "status": JOB_STATUS_QUEUED, "error": ""}
        except Exception as exc:  # noqa: BLE001
            log.error("[GenericCloudAdapter] generate: %s", exc)
            return {"job_id": "", "success": False, "status": JOB_STATUS_FAILED, "error": str(exc)}

    def _fetch_declared_result(self, task_id: str) -> str:
        """有些 API 状态接口只报完成，需要单独再请求一次结果端点"""
        template = ((self.config or {}).get("result_path") or (self.config or {}).get("result_endpoint")
                    or (self.config or {}).get("result_url"))
        if not template:
            return ""
        url = self._format_url(self._join(self._api_base(), template), task_id)
        data = self._request_json("GET", url)
        result_url = self._extract_result_url(data)
        if result_url:
            return result_url
        fallback = self._find_by_keys(data, [
            "url", "video_url", "videoUrl", "image_url", "imageUrl", "audio_url", "output_url", "result_url",
        ])
        if isinstance(fallback, dict):
            fallback = self._find_by_keys(fallback, ["url", "video_url", "image_url", "audio_url", "output_url", "result_url"])
        return str(fallback).strip() if isinstance(fallback, str) and fallback.strip() else ""

    def _comfy_output_url(self, data: Any) -> str:
        outputs = data.get("outputs") if isinstance(data, dict) else None
        if not isinstance(outputs, dict):
            return ""
        from urllib.parse import urlencode

        for node in outputs.values():
            if not isinstance(node, dict):
                continue
            for kind in ("videos", "gifs", "images", "audio"):
                items = node.get(kind)
                if not isinstance(items, list):
                    continue
                for item in items:
                    if not isinstance(item, dict) or not item.get("filename"):
                        continue
                    query = urlencode({
                        "filename": item.get("filename", ""),
                        "subfolder": item.get("subfolder", ""),
                        "type": item.get("type", "output"),
                    })
                    return f"{self._api_base()}/view?{query}"
        return ""

    def get_status(self, job_id: str) -> Dict[str, Any]:
        job = self._jobs.get(job_id)
        if not job:
            return {"status": JOB_STATUS_FAILED, "progress": 0, "stage": "", "error": "任务不存在"}
        if job.get("status") in (JOB_STATUS_COMPLETED, JOB_STATUS_FAILED, "cancelled"):
            return {"status": job["status"], "progress": job.get("progress", 0),
                    "stage": job.get("stage", ""), "error": job.get("error", "")}

        timeout = int((self.config or {}).get("timeout") or 300)
        if time.time() - float(job.get("submitted_at") or time.time()) > timeout:
            job.update(status=JOB_STATUS_FAILED, stage="超时", error=f"云端任务超时（{timeout} 秒）")
            return {"status": JOB_STATUS_FAILED, "progress": job.get("progress", 0),
                    "stage": "超时", "error": job["error"]}

        task_id = str(job.get("task_id") or "")
        if not task_id:
            return {"status": JOB_STATUS_FAILED, "progress": 0, "stage": "", "error": "缺少远端任务ID"}
        protocol = job.get("protocol") or self._protocol()

        status_url = job.get("status_url") or ""
        data: Dict[str, Any] = {}
        if status_url:
            try:
                data = self._request_json("GET", status_url)
            except CloudRequestError as exc:
                if exc.status_code in (404, 405):
                    status_url = ""
                else:
                    return {"status": JOB_STATUS_RUNNING, "progress": job.get("progress", 0),
                            "stage": f"状态查询失败，稍后重试: {exc}", "error": ""}
            except Exception as exc:  # noqa: BLE001
                return {"status": JOB_STATUS_RUNNING, "progress": job.get("progress", 0),
                        "stage": f"状态查询失败，稍后重试: {exc}", "error": ""}

        if not status_url:
            candidates = self._status_url_candidates(protocol)
            errors: List[str] = []
            for template in candidates:
                url = self._format_url(template, task_id)
                try:
                    probe = self._request_json("GET", url)
                except CloudRequestError as exc:
                    if exc.status_code in (404, 405):
                        errors.append(f"{url} -> HTTP {exc.status_code}")
                        continue
                    if exc.status_code in (401, 403):
                        job.update(status=JOB_STATUS_FAILED, stage="鉴权失败", error=str(exc))
                        return {"status": JOB_STATUS_FAILED, "progress": 0, "stage": "鉴权失败", "error": str(exc)}
                    return {"status": JOB_STATUS_RUNNING, "progress": job.get("progress", 0),
                            "stage": f"状态查询失败，稍后重试: {exc}", "error": ""}
                except ValueError as exc:
                    job.update(status=JOB_STATUS_FAILED, stage="", error=str(exc))
                    return {"status": JOB_STATUS_FAILED, "progress": 0, "stage": "", "error": str(exc)}
                except Exception as exc:  # noqa: BLE001
                    return {"status": JOB_STATUS_RUNNING, "progress": job.get("progress", 0),
                            "stage": f"状态查询失败，稍后重试: {exc}", "error": ""}
                # 404 以外有响应就认为命中了状态接口
                status_url = url
                data = probe
                break
            if not status_url:
                error = "状态查询接口不存在（已尝试 " + "；".join(errors[:3]) + "），可在模型配置中填写 status_path/status_url"
                job.update(status=JOB_STATUS_FAILED, stage="状态接口错误", error=error)
                return {"status": JOB_STATUS_FAILED, "progress": job.get("progress", 0),
                        "stage": "状态接口错误", "error": error}
            job["status_url"] = status_url

        state = self._extract_state(data)
        result_url = self._extract_result_url(data)
        if protocol == "comfyui_cloud" and not result_url:
            result_url = self._comfy_output_url(data)
        if not result_url and state in ("success", "completed", "succeeded", "done"):
            try:
                result_url = self._fetch_declared_result(task_id)
            except Exception as exc:  # noqa: BLE001
                return {"status": JOB_STATUS_RUNNING, "progress": job.get("progress", 0),
                        "stage": f"结果地址获取失败，稍后重试: {exc}", "error": ""}

        if state in ("failed", "error", "cancel", "cancelled", "canceled") or (
                state in ("success", "completed", "succeeded", "done") and not result_url):
            if result_url and state not in ("failed", "error", "cancel", "cancelled", "canceled"):
                pass
            else:
                error = self._extract_error(data) or ("任务已取消" if "cancel" in state else "云端任务失败")
                if state in ("cancel", "cancelled", "canceled"):
                    job.update(status="cancelled", stage="已取消", error=error)
                    return {"status": "cancelled", "progress": job.get("progress", 0),
                            "stage": "已取消", "error": error}
                job.update(status=JOB_STATUS_FAILED, stage="失败", error=error)
                return {"status": JOB_STATUS_FAILED, "progress": job.get("progress", 0),
                        "stage": "失败", "error": error}

        if result_url and state not in ("queued", "pending", "submitted", "starting", "running",
                                       "processing", "generating", "in_progress"):
            result = self._make_result(url=result_url)
            job.update(status=JOB_STATUS_COMPLETED, progress=100, stage="完成", result=result, error="")
            return {"status": JOB_STATUS_COMPLETED, "progress": 100, "stage": "完成", "error": ""}

        progress = self._extract_progress(data)
        if state in ("queued", "pending", "submitted", "waiting", ""):
            status = JOB_STATUS_QUEUED
            stage = "排队中"
        else:
            status = JOB_STATUS_RUNNING
            stage = "生成中"
        job.update(status=status, progress=progress or job.get("progress", 0), stage=stage)
        return {"status": status, "progress": job.get("progress", 0), "stage": stage, "error": ""}

    def get_result(self, job_id: str) -> Dict[str, Any]:
        job = self._jobs.get(job_id)
        if not job:
            return {"success": False, "error": "任务不存在"}
        if job.get("result"):
            return job["result"]
        if job.get("status") == JOB_STATUS_FAILED:
            return {"success": False, "error": job.get("error") or "任务失败"}
        return {"success": False, "type": self._result_type(), "url": "", "local_path": "",
                "metadata": {}, "error": "任务尚未完成或结果不可用"}

    def cancel(self, job_id: str) -> Dict[str, Any]:
        job = self._jobs.get(job_id)
        if not job:
            return {"success": False, "error": "任务不存在"}
        if job.get("status") in (JOB_STATUS_COMPLETED, JOB_STATUS_FAILED, "cancelled"):
            return {"success": False, "error": f"任务已结束（{job.get('status')}）"}
        detail = ""
        task_id = str(job.get("task_id") or "")
        cancel_url = (self.config or {}).get("cancel_url") or (self.config or {}).get("cancel_path")
        if cancel_url and task_id:
            try:
                self._request_json("POST", self._format_url(self._join(self._api_base(), cancel_url), task_id), {})
                detail = "已通知云端取消"
            except Exception:  # noqa: BLE001
                detail = "云端取消失败，已本地标记取消"
        job.update(status="cancelled", stage="已取消")
        return {"success": True, "detail": detail or "已在本地标记取消"}


# ============================================================
# 模型注册表
# ============================================================
class ModelRegistry:
    """模型注册表（内置 / 配置 / 模板自动发现 / 用户配置统一入口）"""

    _adapters: Dict[str, Dict[str, Any]] = {}
    _lock = threading.RLock()

    @classmethod
    def register(cls, model_id: str, adapter_class, config: Optional[Dict[str, Any]] = None,
                 source: str = "builtin"):
        """注册模型适配器；adapter_class 可以是类，也可以是已实例化对象（兼容旧调用）"""
        adapter_config = dict(config or {})
        adapter_config.setdefault("model_id", model_id)
        with cls._lock:
            cls._adapters[model_id] = {
                "class": adapter_class,
                "config": adapter_config,
                "source": source,
            }
        log.info("[ModelRegistry] 注册模型: %s (%s)", model_id, source)

    @classmethod
    def unregister(cls, model_id: str, source: Optional[str] = None) -> bool:
        """注销模型；传 source 时只允许删除该来源的条目，避免误删内置模型"""
        with cls._lock:
            info = cls._adapters.get(model_id)
            if not info:
                return False
            if source is not None and info.get("source") != source:
                return False
            cls._adapters.pop(model_id, None)
            return True

    @classmethod
    def get_entry(cls, model_id: str) -> Optional[Dict[str, Any]]:
        with cls._lock:
            info = cls._adapters.get(model_id)
            return dict(info) if info else None

    @classmethod
    def get(cls, model_id: str) -> Optional[BaseModelAdapter]:
        """获取模型适配器实例"""
        info = cls.get_entry(model_id)
        if not info:
            return None
        target = info.get("class")
        if target is None:
            return None
        if isinstance(target, BaseModelAdapter):
            return target
        # 某些测试/旧代码可能把实例塞进 "class" 字段（非 BaseModelAdapter 的 wrapper 也算）
        if not isinstance(target, type) and hasattr(target, "generate"):
            return target
        try:
            return target(info.get("config", {}))
        except Exception as exc:  # noqa: BLE001
            log.error("[ModelRegistry] 实例化模型适配器失败 %s: %s", model_id, exc)
            return None

    @classmethod
    def list_all(cls) -> list:
        """列出所有已注册的模型"""
        with cls._lock:
            return list(cls._adapters.keys())

    @classmethod
    def list_by_source(cls, source: str) -> List[str]:
        with cls._lock:
            return [mid for mid, info in cls._adapters.items() if info.get("source") == source]

    @classmethod
    def get_capabilities(cls, model_id: str) -> Dict[str, Any]:
        """获取模型能力声明（静态能力优先，其次现算适配器能力）"""
        if model_id in MODEL_CAPABILITIES:
            return MODEL_CAPABILITIES[model_id]
        adapter = cls.get(model_id)
        if adapter is not None:
            try:
                return adapter.get_capabilities()
            except Exception:  # noqa: BLE001
                pass
        return {}

    @classmethod
    def list_capabilities(cls) -> Dict[str, Any]:
        """列出所有模型的能力声明"""
        return MODEL_CAPABILITIES


# ============================================================
# 注册默认模型 / 配置模型 / 模板模型 / 用户模型
# ============================================================
_MODEL_ADAPTER_CLASSES: Dict[str, Any] = {}
_AGNES_TASKS: Dict[str, Any] = {}
_BUILTIN_JOBS: Dict[str, Any] = {}


def _static_capability(model_id: str, model_type: str = "cloud",
                       extra: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    raw: Dict[str, Any] = {}
    try:
        from configs.model_configs import MODEL_CONFIGS
        configured = MODEL_CONFIGS.get(model_id)
        if isinstance(configured, dict):
            raw = dict(configured)
    except Exception:  # noqa: BLE001
        raw = {}
    if extra:
        merged = dict(raw)
        merged.update(extra)
        raw = merged
    return normalize_capability(raw, model_id, model_type)


def _adapter_class_by_name(name: Any):
    """按配置里的 adapter 字段解析适配器类（避免 eval/import 任意路径）"""
    mapping = {
        "MiniMaxH3CloudAdapter": MiniMaxH3CloudAdapter,
        "MiniMaxH3LocalAdapter": MiniMaxH3LocalAdapter,
        "GenericLocalAdapter": GenericLocalAdapter,
        "GenericCloudAdapter": GenericCloudAdapter,
    }
    mapping.update(_MODEL_ADAPTER_CLASSES)
    return mapping.get(str(name or ""))


def _register_agnes_image_text_wrappers():
    """把 ModelService 已对外展示的 Agnes 图像/文本模型接入统一 /generate 链路"""
    try:
        from .agnes_image_adapter import AgnesImageAdapter
        from .agnes_text_adapter import AgnesTextAdapter
        from utils.key_pool import get_key_pool as _kp

        class _AgnesImageWrapper:
            model_id = "agnes-image-2.5-flash"
            model_type = "cloud"

            def __init__(self, config=None):
                self.config = config or {}

            def is_configured(self):
                return bool(_kp().get_current_key())

            def get_capabilities(self):
                return _static_capability("agnes-image-2.5-flash", "cloud")

            def generate(self, params, progress_callback=None):
                try:
                    adapter = AgnesImageAdapter(api_key=_kp().get_current_key() or "")
                    out = adapter.generate(
                        prompt=params.get("prompt", ""),
                        size=str(params.get("size") or "2K"),
                        ratio=str(params.get("ratio") or params.get("aspect_ratio") or "16:9"),
                        images=params.get("ref_images") or None,
                    )
                    url = str(out.get("url") or out.get("b64_json") or "")
                    if out.get("b64_json") and not str(out.get("b64_json")).startswith("data:"):
                        url = f"data:image/png;base64,{out['b64_json']}"
                    result = {"success": bool(url), "type": "image", "url": url,
                              "local_path": str(out.get("local_path") or ""),
                              "metadata": {"revised_prompt": out.get("revised_prompt", ""), "size": out.get("size")},
                              "error": "" if url else "图像接口未返回结果"}
                    job_id = f"agnes_image_{int(time.time() * 1000)}"
                    _BUILTIN_JOBS[job_id] = {"status": "completed" if url else "failed",
                                             "progress": 100 if url else 0, "result": result,
                                             "error": "" if url else result["error"]}
                    return {"job_id": job_id, "success": bool(url),
                            "status": "completed" if url else "failed", "error": result["error"]}
                except Exception as exc:  # noqa: BLE001
                    return {"job_id": "", "success": False, "status": "failed", "error": str(exc)}

            def get_status(self, job_id):
                job = _BUILTIN_JOBS.get(job_id) or {}
                return {"status": job.get("status", "failed"), "progress": job.get("progress", 0),
                        "error": job.get("error", "")}

            def get_result(self, job_id):
                job = _BUILTIN_JOBS.get(job_id) or {}
                return job.get("result") or {"success": False, "type": "image", "url": "", "local_path": "", "error": "任务不存在"}

            def cancel(self, job_id):
                return {"success": False, "error": "同步图像任务无需取消"}

        class _AgnesTextWrapper:
            model_id = "agnes-3.0-flash"
            model_type = "cloud"

            def __init__(self, config=None):
                self.config = config or {}

            def is_configured(self):
                return bool(_kp().get_current_key())

            def get_capabilities(self):
                return _static_capability("agnes-3.0-flash", "cloud")

            def generate(self, params, progress_callback=None):
                try:
                    adapter = AgnesTextAdapter(api_key=_kp().get_current_key() or "")
                    text = adapter.simple_chat(
                        prompt=str(params.get("prompt") or ""),
                        max_tokens=int(params.get("max_tokens") or 4096),
                    )
                    result = {"success": bool(text), "type": "text", "url": "", "local_path": "",
                              "text": text, "metadata": {"text": text},
                              "error": "" if text else "文本接口未返回内容"}
                    job_id = f"agnes_text_{int(time.time() * 1000)}"
                    _BUILTIN_JOBS[job_id] = {"status": "completed" if text else "failed",
                                             "progress": 100 if text else 0, "result": result,
                                             "error": "" if text else result["error"]}
                    return {"job_id": job_id, "success": bool(text),
                            "status": "completed" if text else "failed", "error": result["error"]}
                except Exception as exc:  # noqa: BLE001
                    return {"job_id": "", "success": False, "status": "failed", "error": str(exc)}

            def get_status(self, job_id):
                job = _BUILTIN_JOBS.get(job_id) or {}
                return {"status": job.get("status", "failed"), "progress": job.get("progress", 0),
                        "error": job.get("error", "")}

            def get_result(self, job_id):
                job = _BUILTIN_JOBS.get(job_id) or {}
                return job.get("result") or {"success": False, "type": "text", "url": "", "local_path": "", "error": "任务不存在"}

            def cancel(self, job_id):
                return {"success": False, "error": "同步文本任务无需取消"}

        ModelRegistry.register("agnes-image-2.5-flash", _AgnesImageWrapper,
                               {"model_id": "agnes-image-2.5-flash", "type": "cloud"}, source="builtin")
        ModelRegistry.register("agnes-3.0-flash", _AgnesTextWrapper,
                               {"model_id": "agnes-3.0-flash", "type": "cloud"}, source="builtin")
    except Exception as exc:  # noqa: BLE001
        log.warning("[ModelRegistry] Agnes 图像/文本注册失败: %s", exc)


def _register_kling_wrapper():
    """把可灵模型接入统一 /generate 链路（Key 取模型配置或环境变量 KLING_API_KEY）"""
    if "kling-v2-5-cloud" in ModelRegistry.list_all():
        return
    try:
        from .kling_adapter import KlingVideoAdapter

        class _KlingWrapper:
            model_id = "kling-v2-5-cloud"
            model_type = "cloud"

            def __init__(self, config=None):
                self.config = config or {}

            def _adapter(self):
                return KlingVideoAdapter(
                    api_key=str(self.config.get("api_key") or ""),
                    base_url=str(self.config.get("base_url") or ""),
                )

            def is_configured(self):
                return bool(self.config.get("api_key") or os.environ.get("KLING_API_KEY"))

            def get_capabilities(self):
                return _static_capability(self.model_id, "cloud", {
                    "params": {
                        "prompt": {"type": "string", "required": True, "label": "画面描述"},
                        "duration": {"type": "int", "label": "时长(秒)", "default": 5},
                        "aspect_ratio": {"type": "select", "label": "画幅", "default": "16:9"},
                        "mode": {"type": "select", "label": "模式", "default": "std"},
                    },
                    "output": {"type": "video", "format": "mp4", "has_audio": True},
                })

            def generate(self, params, progress_callback=None):
                adapter = self._adapter()
                res = adapter.generate(
                    prompt=str(params.get("prompt") or ""),
                    duration=int(params.get("duration") or 5),
                    aspect_ratio=str(params.get("aspect_ratio") or "16:9"),
                    image_url=str(params.get("image_url") or params.get("first_frame") or ""),
                    mode=str(params.get("mode") or "std"),
                )
                if not res.get("success"):
                    return {"job_id": "", "success": False, "status": "failed",
                            "error": res.get("error") or "可灵任务提交失败"}
                task_id = str(res.get("task_id") or "")
                job_id = task_id or f"kling_{int(time.time() * 1000)}"
                _BUILTIN_JOBS[job_id] = {"status": "queued", "progress": 0,
                                         "adapter": adapter, "task_id": task_id}
                return {"job_id": job_id, "success": True, "status": "queued", "error": ""}

            def get_status(self, job_id):
                job = _BUILTIN_JOBS.get(job_id)
                if not job:
                    return {"status": "failed", "progress": 0, "error": "任务不存在"}
                if job.get("status") in ("completed", "failed", "cancelled"):
                    return {"status": job["status"], "progress": job.get("progress", 0), "error": job.get("error", "")}
                try:
                    status = (job.get("adapter") or self._adapter()).get_status(job.get("task_id") or job_id)
                    raw = str(status.get("status") or "").lower()
                    if raw in ("succeed", "succeeded", "success", "completed"):
                        url = str(status.get("video_url") or "")
                        result = {"success": bool(url), "type": "video", "url": url, "local_path": "",
                                  "metadata": {"task_id": job.get("task_id")},
                                  "error": "" if url else "可灵未返回视频地址"}
                        job.update(status="completed", progress=100, result=result)
                        return {"status": "completed", "progress": 100, "error": ""}
                    if raw in ("failed", "error"):
                        err = str(status.get("error") or "可灵生成失败")
                        job.update(status="failed", error=err)
                        return {"status": "failed", "progress": 0, "error": err}
                    job.update(status="running")
                    return {"status": "running", "progress": int(status.get("progress") or 10), "error": ""}
                except Exception as exc:  # noqa: BLE001
                    return {"status": "running", "progress": 10, "error": str(exc)}

            def get_result(self, job_id):
                job = _BUILTIN_JOBS.get(job_id) or {}
                if job.get("result"):
                    return job["result"]
                return {"success": False, "type": "video", "url": "", "local_path": "",
                        "error": job.get("error") or "任务尚未完成或结果不可用"}

            def cancel(self, job_id):
                job = _BUILTIN_JOBS.get(job_id)
                if job:
                    job.update(status="cancelled")
                    return {"success": True, "detail": "已本地标记可灵任务取消"}
                return {"success": False, "error": "任务不存在"}

        ModelRegistry.register("kling-v2-5-cloud", _KlingWrapper,
                               {"model_id": "kling-v2-5-cloud", "type": "cloud"}, source="builtin")
    except Exception as exc:  # noqa: BLE001
        log.warning("[ModelRegistry] 可灵注册失败: %s", exc)


def _register_agnes_wrapper():
    """注册 Agnes 云端视频模型（直接走 /agnes/video/generate 已有的 key pool）"""
    if "agnes-video-cloud" in ModelRegistry.list_all():
        return
    try:
        from .agnes_video_adapter import AgnesVideoAdapter
        from utils.key_pool import get_key_pool as _kp

        class _AgnesVideoAdapterWrapper:
            model_id = "agnes-video-cloud"
            model_type = "cloud"

            def __init__(self, config=None):
                self.config = config or {}

            def _adapter(self):
                return AgnesVideoAdapter(api_key=_kp().get_current_key() or "")

            def is_configured(self):
                return bool(_kp().get_current_key())

            def get_capabilities(self):
                return _static_capability(self.model_id, "cloud")

            def generate(self, params, progress_callback=None):
                try:
                    a = self._adapter()
                    prompt = params.get("prompt", "")
                    duration = int(params.get("duration", 5))
                    res = str(params.get("resolution", ""))
                    ar = "9:16" if ("9:16" in res or "portrait" in res.lower()) else ("1:1" if "1:1" in res else "16:9")
                    seed = params.get("seed", -1)
                    if seed is None or seed < 0:
                        seed = None

                    # 静帧/参考图要真的送上去，否则「先静帧」等于白做，人物跨镜必漂
                    from modules.short_drama.still_frame import to_first_frame_value

                    first = to_first_frame_value(params.get("first_frame") or "")
                    last = to_first_frame_value(params.get("last_frame") or "")
                    refs = [to_first_frame_value(u) for u in (params.get("ref_images") or []) if u]
                    if first or last:
                        mode = "keyframe"
                    elif refs:
                        mode = "reference"
                    else:
                        mode = "text"

                    info = None
                    last_err = ""
                    # 队列满 503 时退避重试，别让用户刚点就吃一个错误
                    for attempt in range(5):
                        try:
                            info = a.generate(
                                prompt=prompt, mode=mode,
                                seconds=max(4, min(12, duration)),
                                aspect_ratio=ar, seed=seed,
                                first_frame=first or None,
                                last_frame=last or None,
                                images=refs or None,
                            )
                            break
                        except RuntimeError as exc:
                            last_err = str(exc)
                            if "video_queue_full" in last_err or "503" in last_err:
                                time.sleep(8 * (attempt + 1))
                                continue
                            raise
                    if not info:
                        if "video_queue_full" in last_err:
                            raise RuntimeError("云端视频队列已满，过几分钟再点一次（这一下没扣额度）")
                        raise RuntimeError(last_err or "Agnes 视频任务提交失败")

                    job_id = info.get("task_id") or info.get("video_id") or f"agnes_{int(time.time()*1000)}"
                    _AGNES_TASKS[job_id] = {"adapter": a, "info": info}
                    return {"job_id": job_id, "success": True, "status": "pending", "error": ""}
                except Exception as e:
                    log.error("[AgnesWrapper] generate: %s", e)
                    return {"job_id": "", "success": False, "status": "failed", "error": str(e)}

            def get_status(self, job_id):
                t = _AGNES_TASKS.get(job_id)
                if not t:
                    return {"status": "unknown", "progress": 0, "error": "任务不存在"}
                try:
                    s = t["adapter"].get_status(job_id)
                    st = s.get("status", "pending")
                    if st == "completed":
                        return {"status": "completed", "progress": 100,
                                "video_url": s.get("video_url", "")}
                    if st == "failed":
                        return {"status": "failed", "error": s.get("message", "生成失败")}
                    return {"status": st, "progress": s.get("progress", 0)}
                except Exception as e:
                    return {"status": "failed", "error": str(e)}

            def get_result(self, job_id):
                t = _AGNES_TASKS.get(job_id, {})
                s = t.get("adapter", None)
                if s:
                    try:
                        info = s.get_status(job_id)
                        return {"success": True, "type": "video",
                                "url": info.get("video_url", ""),
                                "local_path": info.get("video_url", ""),
                                "metadata": {"duration": 5}}
                    except Exception:
                        pass
                return {"success": False, "type": "video", "url": "", "local_path": "", "error": "任务不存在"}

            def cancel(self, job_id):
                return {"success": False, "error": "Agnes 云端任务不支持取消"}

        ModelRegistry.register("agnes-video-cloud", _AgnesVideoAdapterWrapper, source="builtin")
        log.info("[ModelRegistry] agnes-video-cloud 已注册")
    except Exception as e:
        log.warning(f"[ModelRegistry] agnes 注册失败: {e}")


def register_default_models():
    """注册内置模型 + 配置模型（幂等，可反复刷新）"""
    ModelRegistry.register("minimax-h3-cloud", MiniMaxH3CloudAdapter,
                           {"model_id": "minimax-h3-cloud", "type": "cloud"}, source="builtin")
    ModelRegistry.register("minimax-h3-local", MiniMaxH3LocalAdapter,
                           {"model_id": "minimax-h3-local", "type": "local"}, source="builtin")
    _register_agnes_wrapper()
    _register_agnes_image_text_wrappers()
    _register_kling_wrapper()

    # 静态 MODEL_CONFIGS 里新增的配置模型（adapter 类名映射，不执行任意代码）
    try:
        from configs.model_configs import MODEL_CONFIGS
    except Exception:  # noqa: BLE001
        MODEL_CONFIGS = {}
    for model_id, config in (MODEL_CONFIGS or {}).items():
        if model_id in ModelRegistry.list_all():
            continue
        adapter_cls = _adapter_class_by_name(config.get("adapter"))
        if adapter_cls is None:
            continue
        adapter_config = dict(config)
        adapter_config["model_id"] = model_id
        adapter_config.setdefault("type", config.get("type", "local"))
        ModelRegistry.register(model_id, adapter_cls, adapter_config, source="config")

    register_template_models()
    register_custom_models()


def _resolve_template_ids_for_model(manager, model_id: str,
                                    workflow_template: str = "") -> tuple:
    """解析用户配置里的工作流模板：返回 (该模型全部模板ID, 默认模板ID)

    workflow_template 可能是模板ID、相对模板目录路径，或上传后保存的绝对路径。
    统一转成管理器里的模板ID，不把任意文件路径交给执行器。
    """
    all_ids: List[str] = []
    try:
        for item in manager.list_templates():
            if item.get("model_id") == model_id and item.get("executable", False):
                all_ids.append(item.get("id") or "")
    except Exception:  # noqa: BLE001
        pass
    all_ids = [tid for tid in all_ids if tid]

    default_id = ""
    raw = str(workflow_template or "").strip()
    if raw:
        if manager.get_template(raw):
            default_id = raw
        else:
            try:
                base = os.path.realpath(manager.template_dir)
                candidate = raw
                if not os.path.isabs(candidate):
                    candidate = os.path.join(base, candidate)
                real = os.path.realpath(candidate)
                if os.path.commonpath([base, real]) == base and os.path.isfile(real):
                    rel = os.path.relpath(real, base)
                    default_id = os.path.splitext(rel)[0].replace(os.sep, "/")
            except Exception:  # noqa: BLE001
                default_id = ""
    if not default_id and all_ids:
        default_id = all_ids[0]
    return all_ids, default_id


def register_custom_models() -> List[str]:
    """把用户通过模型管理添加的本地/云端配置注册为通用适配器"""
    try:
        from services.model_config_store import model_config_store
        configs = model_config_store.list_models()
    except Exception as exc:  # noqa: BLE001
        log.debug("[ModelRegistry] 读取用户模型配置跳过: %s", exc)
        return []

    manager = None
    try:
        from workflow_engine.workflow_manager import get_workflow_manager

        manager = get_workflow_manager()
    except Exception:  # noqa: BLE001
        manager = None

    existing = ModelRegistry.list_all()
    current_custom: List[str] = []
    for raw_config in configs:
        if not isinstance(raw_config, dict):
            continue
        model_id = str(raw_config.get("id") or raw_config.get("model_id") or "").strip()
        if not model_id:
            continue
        if not raw_config.get("enabled", True):
            ModelRegistry.unregister(model_id, source="custom")
            continue
        entry = ModelRegistry.get_entry(model_id)
        if entry and entry.get("source") == "builtin" and not raw_config.get("override_builtin"):
            log.warning("[ModelRegistry] 用户模型 %s 与内置模型重名，已跳过", model_id)
            continue

        config = dict(raw_config)
        config["model_id"] = model_id
        model_type = str(config.get("type") or "").lower()
        if model_type not in ("local", "cloud"):
            model_type = "local" if (config.get("workflow_template") or (manager and manager.get_template(model_id))) else "cloud"
            config["type"] = model_type

        if model_type == "local":
            template_ids, default_id = ([], "")
            if manager is not None:
                template_ids, default_id = _resolve_template_ids_for_model(
                    manager, model_id, config.get("workflow_template", ""))
            config["template_ids"] = template_ids
            config["default_template_id"] = default_id
            ModelRegistry.register(model_id, GenericLocalAdapter, config, source="custom")
        else:
            ModelRegistry.register(model_id, GenericCloudAdapter, config, source="custom")
        current_custom.append(model_id)

    # 清理已删除/禁用的用户模型
    for existing_id in existing:
        if existing_id in current_custom:
            continue
        ModelRegistry.unregister(existing_id, source="custom")
    return current_custom


def register_template_models() -> List[str]:
    """
    扫模板库自动注册本地模型：有模板目录就算一个模型，用 GenericLocalAdapter 承载。
    这样加模型只加模板，不用回来改注册表。
    """
    try:
        from workflow_engine.workflow_manager import get_workflow_manager
    except Exception as exc:  # noqa: BLE001
        log.warning("[ModelRegistry] 模板库不可用，跳过自动注册: %s", exc)
        return []

    manager = get_workflow_manager()
    templates = manager.list_templates()
    by_model: Dict[str, List[str]] = {}
    for item in templates:
        model_id = str(item.get("model_id") or "")
        if not model_id or not item.get("executable", False):
            continue
        by_model.setdefault(model_id, []).append(item.get("id") or "")

    # 先移除上一轮注册、但现在已经不存在的模板模型
    for old_id in ModelRegistry.list_by_source("template"):
        if old_id not in by_model:
            ModelRegistry.unregister(old_id, source="template")

    registered: List[str] = []
    builtin_ids = set(ModelRegistry.list_by_source("builtin")) | set(ModelRegistry.list_by_source("config"))
    for model_id, template_ids in sorted(by_model.items()):
        if model_id in builtin_ids:
            continue
        # minimax-h3 已经以 minimax-h3-local / -cloud 注册过，别再多一个同名入口
        # （qwen-image-2511 这种带后缀的独立模型要照常注册，所以只认 -local/-cloud）
        if f"{model_id}-local" in builtin_ids or f"{model_id}-cloud" in builtin_ids:
            continue
        # 用户自定义模型覆盖同名模板模型时，保留用户配置的适配器
        entry = ModelRegistry.get_entry(model_id)
        if entry and entry.get("source") == "custom":
            continue
        ModelRegistry.register(model_id, GenericLocalAdapter,
                               {"model_id": model_id, "template_ids": template_ids,
                                "type": "local"},
                               source="template")
        registered.append(model_id)

    if registered:
        log.info("[ModelRegistry] 模板驱动自动注册: %s", ", ".join(registered))
    return registered


def is_local_model(model_id: str) -> bool:
    """统一判断模型是否本地执行（用于 ComfyUI 预检 / 并发队列 / 显存释放）"""
    entry = ModelRegistry.get_entry(model_id) or {}
    config = entry.get("config") or {}
    if str(config.get("type") or "").lower() == "local":
        return True
    if str(config.get("type") or "").lower() == "cloud":
        return False
    adapter_cls = entry.get("class")
    if adapter_cls in (GenericLocalAdapter, MiniMaxH3LocalAdapter):
        return True
    if adapter_cls in (GenericCloudAdapter, MiniMaxH3CloudAdapter):
        return False
    try:
        from configs.model_configs import MODEL_CONFIGS
        configured = (MODEL_CONFIGS.get(model_id) or {}).get("type")
        if configured:
            return str(configured).lower() == "local"
    except Exception:  # noqa: BLE001
        pass
    adapter = ModelRegistry.get(model_id)
    if adapter is not None:
        mt = str(getattr(adapter, "model_type", "") or "").lower()
        if mt in ("local", "cloud"):
            return mt == "local"
    lowered = str(model_id or "").lower()
    return "local" in lowered or ("cloud" not in lowered and lowered not in ("agnes-video-cloud",))


