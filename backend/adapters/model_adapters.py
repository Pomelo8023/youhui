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
import random
import time
from typing import Any, Dict, List, Optional, Callable

log = logging.getLogger(__name__)

# ============================================================
# 统一任务状态
# ============================================================
JOB_STATUS_QUEUED = "queued"
JOB_STATUS_RUNNING = "running"
JOB_STATUS_COMPLETED = "completed"
JOB_STATUS_FAILED = "failed"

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
    
    def __init__(self, config: Optional[Dict[str, Any]] = None):
        self.config = config or {}
        self.model_name = self.__class__.__name__
        # 使用类变量共享任务状态，不再使用实例变量
    
    def get_capabilities(self) -> Dict[str, Any]:
        """获取模型能力声明"""
        return MODEL_CAPABILITIES.get(self.model_id, {})
    
    def validate_params(self, params: Dict[str, Any]) -> Dict[str, Any]:
        """
        校验参数，返回校验后的参数
        第一阶段只做基本校验，以后完善
        """
        capabilities = self.get_capabilities()
        param_defs = capabilities.get("params", {})
        validated = {}
        
        for key, value in params.items():
            if key in param_defs:
                param_def = param_defs[key]
                # 基本类型转换
                if param_def.get("type") == "int" and value is not None:
                    try:
                        value = int(value)
                    except (ValueError, TypeError):
                        value = param_def.get("default")
                validated[key] = value
            else:
                # 未知参数直接传递
                validated[key] = value
        
        # 检查必填参数
        for key, param_def in param_defs.items():
            if param_def.get("required") and key not in validated:
                raise ValueError(f"必填参数缺失: {key}")
        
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
    
    def _load_workflow_template(self, template_name: str = None):
        """加载工作流模板（按模板 id 缓存，避免首尾帧/参考图来回切换时拿错模板）"""
        if not template_name:
            from utils.workflow_adapter import auto_select_template
            template_name = auto_select_template()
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
            template = self._load_workflow_template(template_id) if template_id else self._load_workflow_template(None)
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
            )
        return self._runner

    def get_capabilities(self) -> Dict[str, Any]:
        """有注册表就用注册表的；没有就按模板 io 现场生成，前端不用改"""
        caps = MODEL_CAPABILITIES.get(self.model_id)
        if caps:
            return caps
        try:
            from workflow_engine.template_io import derive_io

            candidates = self._get_runner().candidates()
            if not candidates:
                return {}
            best = max((io for _tid, _tpl, io in candidates), key=lambda io: io.ref_images + io.first_frame)
            merged = best.capabilities()
            display_name = ""
            for _tid, tpl, _io in candidates:
                display_name = str(tpl.get("display_name") or "").strip()
                if display_name:
                    break
            merged.update({
                "name": display_name or self.model_id,
                "type": "local",
                "description": f"本地模型（模板驱动）：{len(candidates)} 个模板",
            })
            return merged
        except Exception as exc:  # noqa: BLE001
            log.debug("[GenericLocalAdapter] 能力推导失败: %s", exc)
            return {}

    # ---------- 生成 ----------
    def generate(self, params: Dict[str, Any],
                 progress_callback: Optional[Callable[[str, float], None]] = None) -> Dict[str, Any]:
        try:
            validated = self.validate_params(params)
        except ValueError as exc:
            return {"job_id": "", "success": False, "status": JOB_STATUS_FAILED, "error": str(exc)}

        runner = self._get_runner()
        result = runner.submit(validated, progress_callback)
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
        return {"success": False, "type": "video", "url": "", "local_path": "",
                "metadata": {}, "error": "任务尚未完成或结果不可用"}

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


class GenericCloudAdapter(MiniMaxH3CloudAdapter):
    """通用云端适配器：model_id 取自配置（云端协议仍需各自实现，这里只做占位壳）"""

    def __init__(self, config: Optional[Dict[str, Any]] = None):
        super().__init__(config)
        self.model_id = (config or {}).get("model_id") or "generic-cloud"


# ============================================================
# 模型注册表
# 第一阶段：简单的注册表，以后可以扩展成插件化
# ============================================================
class ModelRegistry:
    """模型注册表"""
    
    _adapters = {}
    
    @classmethod
    def register(cls, model_id: str, adapter_class, config: Optional[Dict[str, Any]] = None):
        """注册模型适配器"""
        cls._adapters[model_id] = {
            "class": adapter_class,
            "config": config or {}
        }
        log.info("[ModelRegistry] 注册模型: %s", model_id)
    
    @classmethod
    def get(cls, model_id: str) -> Optional[BaseModelAdapter]:
        """获取模型适配器实例"""
        if model_id not in cls._adapters:
            return None
        adapter_info = cls._adapters[model_id]
        return adapter_info["class"](adapter_info["config"])
    
    @classmethod
    def list_all(cls) -> list:
        """列出所有已注册的模型"""
        return list(cls._adapters.keys())
    
    @classmethod
    def get_capabilities(cls, model_id: str) -> Dict[str, Any]:
        """获取模型能力声明"""
        return MODEL_CAPABILITIES.get(model_id, {})
    
    @classmethod
    def list_capabilities(cls) -> Dict[str, Any]:
        """列出所有模型的能力声明"""
        return MODEL_CAPABILITIES


# ============================================================
# 注册默认模型
# ============================================================
def register_default_models():
    """注册默认模型适配器"""
    ModelRegistry.register("minimax-h3-cloud", MiniMaxH3CloudAdapter)
    ModelRegistry.register("minimax-h3-local", MiniMaxH3LocalAdapter)
    # 注册 Agnes 云端视频模型（直接走 /agnes/video/generate 已有的 key pool）
    # Agnes 云端视频适配器
    try:
        from .agnes_video_adapter import AgnesVideoAdapter
        from utils.key_pool import get_key_pool as _kp

        # 模块级任务存储（避免每次实例化 wrapper 丢状态）
        _AGNES_TASKS = {}

        class _AgnesVideoAdapterWrapper:
            model_id = "agnes-video-cloud"

            def __init__(self, config=None):
                pass

            def _adapter(self):
                return AgnesVideoAdapter(api_key=_kp().get_current_key() or "")

            def is_configured(self):
                return bool(_kp().get_current_key())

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

        ModelRegistry.register("agnes-video-cloud", _AgnesVideoAdapterWrapper)
        log.info("[ModelRegistry] agnes-video-cloud 已注册")
    except Exception as e:
        log.warning(f"[ModelRegistry] agnes 注册失败: {e}")

    register_template_models()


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

    registered: List[str] = []
    already = set(ModelRegistry.list_all())
    for model_id, template_ids in sorted(by_model.items()):
        if model_id in already:
            continue
        # minimax-h3 已经以 minimax-h3-local / -cloud 注册过，别再多一个同名入口
        # （qwen-image-2511 这种带后缀的独立模型要照常注册，所以只认 -local/-cloud）
        if f"{model_id}-local" in already or f"{model_id}-cloud" in already:
            continue
        ModelRegistry.register(model_id, GenericLocalAdapter,
                               {"model_id": model_id, "template_ids": template_ids})
        registered.append(model_id)

    if registered:
        log.info("[ModelRegistry] 模板驱动自动注册: %s", ", ".join(registered))
    return registered


