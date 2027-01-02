# -*- coding: utf-8 -*-
"""
柚绘 - 模型服务
封装模型管理、能力查询、模型注册等核心业务逻辑
"""

import time
from typing import Optional, Dict, Any, List
from domain.model import ModelInfo, ModelType, ModelCapability, ModelParam
from core.logger import get_logger

logger = get_logger("model_service")


class ModelService:
    """模型服务（封装核心业务逻辑）"""

    def __init__(self):
        self._models: Dict[str, ModelInfo] = {}
        self._builtin_ids = set()
        self._template_ids = set()
        self._custom_ids = set()
        self._register_default_models()
        self._builtin_ids = set(self._models.keys())
        self.refresh()

    def _register_default_models(self) -> None:
        """注册默认模型"""
        # MiniMax H3 本地模型
        local_capability = ModelCapability(
            name="MiniMax H3 (本地)",
            type=ModelType.LOCAL,
            description="MiniMax H3视频生成模型，本地ComfyUI工作流调用",
            params={
                "prompt": ModelParam(name="prompt", label="画面描述", type="string", required=True, max_length=2000),
                "resolution": ModelParam(name="resolution", label="分辨率", type="select", options=["768原生", "720p", "1080P高质", "1080p"], default="768原生"),
                "duration": ModelParam(name="duration", label="时长(秒)", type="int", min=5, max=10, default=5),
                "steps": ModelParam(name="steps", label="采样步数", type="int", min=4, max=20, default=12),
                "seed": ModelParam(name="seed", label="随机种子", type="int", default=-1),
                "first_frame": ModelParam(name="first_frame", label="首帧参考图", type="image"),
                "last_frame": ModelParam(name="last_frame", label="尾帧参考图", type="image"),
                "ref_images": ModelParam(name="ref_images", label="参考图列表", type="image_list", max_count=5),
            },
            output_type="video",
            output_format="mp4",
            has_audio=True,
            requirements={"vram_gb": 8.0, "models": ["MiniMax-H3"]},
            supported_modes=["text", "image", "first_last", "reference"],
        )

        local_model = ModelInfo(
            id="minimax-h3-local",
            name="MiniMax H3 (本地)",
            type=ModelType.LOCAL,
            description="MiniMax H3视频生成模型，本地ComfyUI工作流调用",
            capability=local_capability,
        )
        self._models[local_model.id] = local_model

        # MiniMax H3 云端模型
        cloud_capability = ModelCapability(
            name="MiniMax H3 (云端)",
            type=ModelType.CLOUD,
            description="MiniMax H3视频生成模型，云端API调用",
            params={
                "prompt": ModelParam(name="prompt", label="画面描述", type="string", required=True, max_length=2000),
                "resolution": ModelParam(name="resolution", label="分辨率", type="select", options=["768原生", "720p", "1080P高质", "1080p"], default="768原生"),
                "duration": ModelParam(name="duration", label="时长(秒)", type="int", min=5, max=10, default=5),
                "steps": ModelParam(name="steps", label="采样步数", type="int", min=4, max=20, default=12),
                "seed": ModelParam(name="seed", label="随机种子", type="int", default=-1),
            },
            output_type="video",
            output_format="mp4",
            has_audio=True,
            supported_modes=["text"],
        )

        cloud_model = ModelInfo(
            id="minimax-h3-cloud",
            name="MiniMax H3 (云端)",
            type=ModelType.CLOUD,
            description="MiniMax H3视频生成模型，云端API调用",
            capability=cloud_capability,
        )
        self._models[cloud_model.id] = cloud_model

        # Agnes 云三模型
        agnes_video_cap = ModelCapability(
            name="Agnes Video 2.5 Flash", type=ModelType.CLOUD,
            description="云端文生视频/参考图生视频备用链路",
            params={
                "prompt": ModelParam(name="prompt", label="画面描述", type="string", required=True, max_length=2000),
                "seconds": ModelParam(name="seconds", label="时长(秒)", type="int", min=4, max=12, default=5),
                "aspect_ratio": ModelParam(name="aspect_ratio", label="画幅", type="select",
                    options=["16:9","9:16","1:1","4:3","3:4","21:9"], default="16:9"),
            },
            output_type="video", output_format="mp4", has_audio=False,
            supported_modes=["text","keyframe","reference"],
        )
        self._models["agnes-video-cloud"] = ModelInfo(
            id="agnes-video-cloud", name="Agnes Video 2.5 Flash (云)",
            type=ModelType.CLOUD, description="云端视频备用", capability=agnes_video_cap)
        agnes_img_cap = ModelCapability(
            name="Agnes Image 2.5 Flash", type=ModelType.CLOUD,
            description="参考图/角色三视图生成",
            params={
                "prompt": ModelParam(name="prompt", label="图像描述", type="string", required=True),
                "size": ModelParam(name="size", label="分辨率", type="select", options=["1K","2K","3K","4K"], default="2K"),
                "ratio": ModelParam(name="ratio", label="画幅", type="select", options=["1:1","3:4","4:3","16:9","9:16"], default="1:1"),
            },
            output_type="image", output_format="png", has_audio=False, supported_modes=["text","image"],
        )
        self._models["agnes-image-2.5-flash"] = ModelInfo(
            id="agnes-image-2.5-flash", name="Agnes Image 2.5 Flash (云)",
            type=ModelType.CLOUD, description="参考图生成", capability=agnes_img_cap)
        agnes_text_cap = ModelCapability(
            name="Agnes 3.0 Flash", type=ModelType.CLOUD,
            description="小说拆分镜、剧本理解",
            params={
                "prompt": ModelParam(name="prompt", label="提示词", type="string", required=True),
                "max_tokens": ModelParam(name="max_tokens", label="最大Token", type="int", default=4096),
            },
            output_type="text", output_format="markdown", has_audio=False, supported_modes=["text"],
        )
        self._models["agnes-3.0-flash"] = ModelInfo(
            id="agnes-3.0-flash", name="Agnes 3.0 Flash (云文本)",
            type=ModelType.CLOUD, description="文本理解/拆分镜", capability=agnes_text_cap)


        # 可灵 Kling V2.5（云，前端填 key）
        kling_cap = ModelCapability(
            name="Kling V2.5", type=ModelType.CLOUD,
            description="可灵文生视频/图生视频，运动物理最真实，红果短剧主力",
            params={
                "prompt": ModelParam(name="prompt", label="画面描述", type="string", required=True),
                "duration": ModelParam(name="duration", label="时长(秒)", type="int", min=5, max=10, default=5),
                "aspect_ratio": ModelParam(name="aspect_ratio", label="画幅", type="select",
                    options=["16:9","9:16","1:1"], default="16:9"),
                "mode": ModelParam(name="mode", label="模式", type="select", options=["std","pro"], default="std"),
                "image_url": ModelParam(name="image_url", label="图生视频参考图", type="image"),
            },
            output_type="video", output_format="mp4", has_audio=True,
            supported_modes=["text","image"],
        )
        self._models["kling-v2-5-cloud"] = ModelInfo(
            id="kling-v2-5-cloud", name="Kling V2.5 (云)",
            type=ModelType.CLOUD, description="可灵，红果短剧主力", capability=kling_cap)

        logger.info(f"已注册 {len(self._models)} 个默认模型")

    def refresh(self) -> None:
        """刷新模板模型与用户自定义模型，保留内置模型及已有启用/使用状态"""
        saved_state = {mid: (m.is_enabled, m.use_count) for mid, m in self._models.items()}
        for mid in list(self._template_ids | self._custom_ids):
            if mid not in self._builtin_ids:
                self._models.pop(mid, None)
        self._template_ids.clear()
        self._custom_ids.clear()
        self._register_template_models()
        self._register_custom_models()
        for mid in self._template_ids | self._custom_ids:
            if mid in self._models and mid in saved_state:
                enabled, uses = saved_state[mid]
                self._models[mid].is_enabled = enabled
                self._models[mid].use_count = uses

    def _register_custom_models(self) -> None:
        """把用户通过模型管理添加的配置同步进能力列表（/models 与 /models/list）"""
        try:
            from services.model_config_store import model_config_store
            configs = model_config_store.list_models()
        except Exception:  # noqa: BLE001
            return
        try:
            from adapters.model_adapters import GenericLocalAdapter, GenericCloudAdapter
        except Exception:  # noqa: BLE001
            return

        for config in configs:
            if not isinstance(config, dict):
                continue
            model_id = str(config.get("id") or config.get("model_id") or "").strip()
            if not model_id or not config.get("enabled", True):
                continue
            if model_id in self._builtin_ids and not config.get("override_builtin"):
                continue

            model_type = str(config.get("type") or "").lower()
            if model_type not in ("local", "cloud"):
                model_type = "local" if config.get("workflow_template") else "cloud"
            adapter_cls = GenericLocalAdapter if model_type == "local" else GenericCloudAdapter
            try:
                adapter = adapter_cls(config)
                caps = adapter.get_capabilities() or {}
            except Exception as exc:  # noqa: BLE001
                logger.debug(f"用户模型 {model_id} 能力推导失败: {exc}")
                caps = {}

            mtype = ModelType.LOCAL if model_type == "local" else ModelType.CLOUD
            params: Dict[str, ModelParam] = {}
            for name, spec in (caps.get("params") or {}).items():
                if not isinstance(spec, dict):
                    spec = {}
                params[name] = ModelParam(
                    name=name,
                    type=str(spec.get("type") or "string"),
                    label=str(spec.get("label") or name),
                    default=spec.get("default"),
                    description=str(spec.get("description") or ""),
                    required=bool(spec.get("required", False)),
                    options=spec.get("options"),
                    min=spec.get("min"),
                    max=spec.get("max"),
                    max_length=spec.get("max_length"),
                    max_count=spec.get("max_count"),
                )
            capability = ModelCapability(
                name=str(caps.get("name") or config.get("name") or model_id),
                type=mtype,
                description=str(caps.get("description") or config.get("description") or ""),
                params=params,
                output_type=str(caps.get("output_type") or "video"),
                output_format=str(caps.get("output_format") or ""),
                has_audio=bool(caps.get("has_audio", False)),
                supported_modes=list(caps.get("supported_modes") or ["text"]),
                requirements=caps.get("requirements") or [],
            )
            self._models[model_id] = ModelInfo(
                id=model_id,
                name=capability.name,
                type=mtype,
                description=capability.description,
                capability=capability,
                requirements=capability.requirements,
            )
            self._custom_ids.add(model_id)
            logger.info(f"用户配置模型已同步: {model_id} ({model_type})")

    def _register_template_models(self) -> None:
        """
        把模板库里"有可执行模板、但还没被写死"的本地模型注册进来。
        能力声明直接来自模板的 io，不用再手写一份（加模型=加模板）。
        """
        try:
            from workflow_engine.template_io import derive_io
            from workflow_engine.workflow_manager import get_workflow_manager
        except Exception as exc:  # noqa: BLE001
            logger.debug(f"模板库不可用，跳过模板模型注册: {exc}")
            return

        try:
            manager = get_workflow_manager()
            templates = manager.list_templates()
        except Exception as exc:  # noqa: BLE001
            logger.debug(f"读取模板列表失败: {exc}")
            return

        by_model: Dict[str, list] = {}
        for item in templates:
            model_id = str(item.get("model_id") or "")
            if not model_id or not item.get("executable", False):
                continue
            by_model.setdefault(model_id, []).append(item.get("id") or "")

        for model_id, template_ids in sorted(by_model.items()):
            if model_id in self._builtin_ids:
                continue
            # minimax-h3 已经有 minimax-h3-local / minimax-h3-cloud 两个入口
            # （qwen-image-2511 这类带后缀的独立模型要照常注册）
            if f"{model_id}-local" in self._builtin_ids or f"{model_id}-cloud" in self._builtin_ids:
                continue
            ios = []
            for tid in template_ids:
                template = manager.get_template(tid) or {}
                ios.append(derive_io(template))
            if not ios:
                continue

            merged = max(ios, key=lambda io: (io.ref_images, int(io.first_frame), int(io.last_frame)))
            params: Dict[str, ModelParam] = {}
            if merged.prompt:
                params["prompt"] = ModelParam(name="prompt", label="画面描述", type="string", required=True)
            if merged.size:
                # 图片模型吃的是宽x高，视频模型吃 480p/720p/1080p
                options = (["1024x1024", "768x1344", "1344x768"] if merged.output == "image"
                           else ["480p", "720p", "1080P高质"])
                params["resolution"] = ModelParam(name="resolution", label="分辨率", type="select",
                                                  options=options,
                                                  default="1024x1024" if merged.output == "image" else "720p")
            if merged.frames or merged.duration:
                params["duration"] = ModelParam(name="duration", label="时长(秒)", type="int", min=3, max=12, default=5)
            if merged.seed:
                params["seed"] = ModelParam(name="seed", label="随机种子", type="int", default=-1)
            if merged.steps:
                params["steps"] = ModelParam(name="steps", label="采样步数", type="int", min=1, max=50, default=12)
            if merged.first_frame:
                params["first_frame"] = ModelParam(name="first_frame", label="首帧参考图", type="image")
            if merged.last_frame:
                params["last_frame"] = ModelParam(name="last_frame", label="尾帧参考图", type="image")
            if merged.ref_images:
                params["ref_images"] = ModelParam(name="ref_images", label="参考图列表",
                                                  type="image_list", max_count=merged.ref_images)

            modes = ["text"]
            if merged.first_frame:
                modes.append("image")
            if merged.first_frame and merged.last_frame:
                modes.append("first_last")
            if merged.ref_images:
                modes.append("reference")

            # 只有真的带音频解码/保存的模板才算"出声音"（H3 是，大多数 i2v 不是）
            has_audio = False
            for tid in template_ids:
                wf = (manager.get_template(tid) or {}).get("workflow") or {}
                classes = {str((node or {}).get("class_type") or "") for node in wf.values()
                           if isinstance(node, dict)}
                if any(("Audio" in c and ("Save" in c or "Decode" in c)) for c in classes):
                    has_audio = True
                    break

            # 模板可以写 display_name 给模型起个好认的名字（不写就沿用 model_id（本地））
            display_name = ""
            for tid in template_ids:
                template = manager.get_template(tid) or {}
                display_name = str(template.get("display_name") or "").strip()
                if display_name:
                    break
            model_name = display_name or f"{model_id}（本地）"

            capability = ModelCapability(
                name=model_name,
                type=ModelType.LOCAL,
                description=f"模板驱动：{len(template_ids)} 个模板可用",
                params=params,
                output_type=merged.output or "video",
                output_format="mp4" if merged.output == "video" else (
                    "png" if merged.output == "image" else "wav" if merged.output == "audio" else "txt"),
                has_audio=has_audio,
                supported_modes=modes,
            )
            self._models[model_id] = ModelInfo(
                id=model_id, name=model_name, type=ModelType.LOCAL,
                description=f"模板驱动本地模型（{len(template_ids)} 个模板）",
                capability=capability,
            )
            self._template_ids.add(model_id)
            logger.info(f"模板驱动注册模型: {model_id}（{len(template_ids)} 个模板）")

    def list_models(self, model_type: Optional[ModelType] = None, only_enabled: bool = True) -> List[ModelInfo]:
        """列出模型"""
        models = list(self._models.values())

        if model_type:
            models = [m for m in models if m.type == model_type]

        if only_enabled:
            models = [m for m in models if m.is_enabled]

        # 按使用次数排序
        models.sort(key=lambda x: x.use_count, reverse=True)
        return models

    def get_model(self, model_id: str) -> Optional[ModelInfo]:
        """获取模型"""
        return self._models.get(model_id)

    def get_model_capability(self, model_id: str) -> Optional[ModelCapability]:
        """获取模型能力声明"""
        model = self.get_model(model_id)
        return model.capability if model else None

    def register_model(self, model_info: ModelInfo) -> bool:
        """注册模型"""
        if model_info.id in self._models:
            logger.warning(f"模型已存在，将覆盖: {model_info.id}")
        self._models[model_info.id] = model_info
        logger.info(f"模型注册成功: {model_info.id} - {model_info.name}")
        return True

    def unregister_model(self, model_id: str) -> bool:
        """注销模型"""
        if model_id not in self._models:
            return False
        del self._models[model_id]
        logger.info(f"模型已注销: {model_id}")
        return True

    def enable_model(self, model_id: str) -> bool:
        """启用模型"""
        model = self.get_model(model_id)
        if not model:
            return False
        model.is_enabled = True
        logger.info(f"模型已启用: {model_id}")
        return True

    def disable_model(self, model_id: str) -> bool:
        """禁用模型"""
        model = self.get_model(model_id)
        if not model:
            return False
        model.is_enabled = False
        logger.info(f"模型已禁用: {model_id}")
        return True

    def validate_params(self, model_id: str, params: Dict[str, Any]) -> tuple[bool, str]:
        """验证模型参数"""
        model = self.get_model(model_id)
        if not model:
            return False, f"模型不存在: {model_id}"
        return model.capability.validate_params(params)

    def mark_model_used(self, model_id: str) -> None:
        """标记模型已使用"""
        model = self.get_model(model_id)
        if model:
            model.mark_used()

    def get_stats(self) -> Dict[str, Any]:
        """获取统计信息"""
        total = len(self._models)
        local = sum(1 for m in self._models.values() if m.type == ModelType.LOCAL)
        cloud = sum(1 for m in self._models.values() if m.type == ModelType.CLOUD)
        enabled = sum(1 for m in self._models.values() if m.is_enabled)
        disabled = total - enabled
        total_uses = sum(m.use_count for m in self._models.values())

        return {
            "total": total,
            "local": local,
            "cloud": cloud,
            "enabled": enabled,
            "disabled": disabled,
            "total_uses": total_uses,
        }


# 全局服务实例
_model_service: Optional[ModelService] = None


def get_model_service() -> ModelService:
    """获取全局模型服务实例（单例）"""
    global _model_service
    if _model_service is None:
        _model_service = ModelService()
    return _model_service
