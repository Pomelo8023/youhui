# -*- coding: utf-8 -*-
"""
工作流目录管理 - 核心数据结构与目录操作
"""

import logging
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional, Dict, Any, List, Tuple

logger = logging.getLogger(__name__)



class ModelType(str, Enum):
    """支持的AI模型类型"""
    MINIMAX_H3 = "minimax-h3"
    LTX = "ltx"
    WAN22 = "wan2.2"
    QWEN_IMAGE = "qwen-image"
    INFINITETALK = "infinitetalk"
    ANIMA = "anima"
    BOOGU = "boogu"
    SCAIL2 = "scail2"
    MINIMAX_MUSIC = "minimax-music"
    FLUX2 = "flux2"
    Z_IMAGE = "z-image"
    KREA2 = "krea2"
    BERNINI = "bernini"
    IDEOGRAM = "ideogram"
    COSYVOICE = "cosyvoice"
    CUSTOM = "custom"

    @property
    def display_name(self) -> str:
        return {
            "minimax-h3": "MiniMax H3 (海螺视频)",
            "ltx": "LTX (2.3/2.5)",
            "wan2.2": "WAN 2.2",
            "qwen-image": "Qwen-Image (2512/2511)",
            "infinitetalk": "InfiniteTalk (数字人)",
            "anima": "Anima (文生图)",
            "boogu": "Boogu (文生图/编辑)",
            "scail2": "Scail2 (人物替换/动作迁移)",
            "minimax-music": "MiniMax Music (歌曲创作)",
            "flux2": "Flux 2 (图片编辑)",
            "z-image": "Z-Image (文生图)",
            "krea2": "Krea 2 (图片生成)",
            "bernini": "Bernini (视频编辑)",
            "ideogram": "Ideogram (文生图)",
            "cosyvoice": "CosyVoice (TTS)",
            "custom": "自定义",
        }[self.value]

    @property
    def category(self) -> str:
        """模型类别: video(视频生成)/image(图片生成)/audio(音频)/digital_human(数字人)"""
        return {
            "minimax-h3": "video",
            "ltx": "video",
            "wan2.2": "video",
            "qwen-image": "image",
            "infinitetalk": "digital_human",
            "anima": "image",
            "boogu": "image",
            "scail2": "video",
            "minimax-music": "audio",
            "flux2": "image",
            "z-image": "image",
            "krea2": "image",
            "bernini": "video",
            "ideogram": "image",
            "cosyvoice": "audio",
            "custom": "custom",
        }[self.value]

class WorkflowTier(str, Enum):
    """工作流档位"""
    TURBO = "turbo"              # 极速档
    BALANCED = "balanced"        # 平衡档
    HIGH_QUALITY = "high_quality"  # 高质量档

    @property
    def display_name(self) -> str:
        return {
            "turbo": "极速档",
            "balanced": "平衡档",
            "high_quality": "高质量档",
        }[self.value]

    @property
    def description(self) -> str:
        return {
            "turbo": "4-8步快速出片，适合预览、迭代、试错",
            "balanced": "12-16步标准质量，适合日常生产",
            "high_quality": "20步以上+二采+放大，适合最终交付",
        }[self.value]

    @property
    def step_range(self) -> Tuple[int, int]:
        return {
            "turbo": (4, 8),
            "balanced": (12, 16),
            "high_quality": (20, 30),
        }[self.value]


@dataclass(frozen=True)
class WorkflowSpec:
    """
    工作流规格定义（元数据，不含实际JSON工作流）。

    实际工作流JSON存放在 workflow_engine/workflow_templates/minimax-h3/<mode>/ 下，
    这里只记录元数据和引用路径。
    """
    # 基本标识
    id: str                              # 唯一ID，如 "t2va_turbo_v1"
    name: str                            # 显示名称
    tier: WorkflowTier                   # 档位
    mode: str                            # 生成模式: T2VA/I2VA/FL2VA/L2VA/Ref2VA/T2I/I2I等
    model_id: str = "minimax-h3"          # 模型ID
    version: str = "1.0.0"

    # 描述
    description: str = ""
    tags: Tuple[str, ...] = field(default_factory=tuple)

    # 性能特征
    steps: int = 12                      # 采样步数
    resolution: str = "864x480"          # 默认分辨率
    estimated_seconds_per_5s: float = 30.0  # 预估每5秒视频生成时间(秒)
    min_vram_gb: float = 8.0             # 最低显存需求
    recommended_vram_gb: float = 12.0    # 推荐显存

    # 特性
    has_second_pass: bool = False        # 是否二采
    has_upscale: bool = False            # 是否放大
    has_context_segments: bool = False   # 是否上下文分段
    has_controlnet: bool = False         # 是否ControlNet
    has_audio: bool = True               # 是否支持音频

    # 文件引用
    workflow_file: str = ""              # 相对于workflow_templates的路径
    param_mapping: Dict[str, Any] = field(default_factory=dict)

    # 适用场景
    best_for: Tuple[str, ...] = field(default_factory=tuple)  # 最佳使用场景
    not_recommended_for: Tuple[str, ...] = field(default_factory=tuple)  # 不推荐场景

    # 质量评分(0-10)
    quality_score: float = 7.0
    speed_score: float = 7.0
    stability_score: float = 7.0
    required_models: list = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "tier": self.tier.value,
            "tier_name": self.tier.display_name,
            "mode": self.mode,
            "model_id": self.model_id,
            "version": self.version,
            "description": self.description,
            "tags": list(self.tags),
            "steps": self.steps,
            "resolution": self.resolution,
            "estimated_seconds_per_5s": self.estimated_seconds_per_5s,
            "min_vram_gb": self.min_vram_gb,
            "recommended_vram_gb": self.recommended_vram_gb,
            "has_second_pass": self.has_second_pass,
            "has_upscale": self.has_upscale,
            "has_context_segments": self.has_context_segments,
            "has_controlnet": self.has_controlnet,
            "has_audio": self.has_audio,
            "workflow_file": self.workflow_file,
            "best_for": list(self.best_for),
            "not_recommended_for": list(self.not_recommended_for),
            "quality_score": self.quality_score,
            "speed_score": self.speed_score,
            "stability_score": self.stability_score,
        }




# ============================================================
# 工作流自动档位分类器
# ============================================================

def _extract_widgets_values(node: dict) -> list:
    """从节点中提取widgets_values，兼容多种格式"""
    if "widgets_values" in node:
        return node["widgets_values"]
    inputs = node.get("inputs", {})
    if isinstance(inputs, dict) and "_widgets_values" in inputs:
        return inputs["_widgets_values"]
    if isinstance(inputs, list):
        return inputs
    return []


def _find_steps(nodes: list) -> int:
    """从节点中提取步数：优先从Sampler/Guider/Sampling节点提取，其次全局搜索"""
    # 第一优先级：从inputs字典直接提取steps字段（BasicScheduler等分离结构）
    for node in nodes:
        ct = str(node.get("class_type", node.get("type", "")))
        inputs = node.get("inputs", {})
        if isinstance(inputs, dict) and "steps" in inputs:
            v = inputs["steps"]
            if isinstance(v, int) and 1 <= v <= 200 and not isinstance(v, list):
                return v
    # 第二优先级：KSampler系列节点（widgets_values第3个通常是步数）
    for node in nodes:
        ct = str(node.get("class_type", node.get("type", "")))
        if "KSampler" in ct:
            wv = _extract_widgets_values(node)
            if len(wv) >= 3 and isinstance(wv[2], int) and 1 <= wv[2] <= 200:
                return wv[2]
    # 第三优先级：H3Sampler等自定义采样节点
    for node in nodes:
        ct = str(node.get("class_type", node.get("type", "")))
        if any(k in ct for k in ["H3Sampler", "MiniMaxH3", "WanSampler", "LTXSampler"]):
            inputs = node.get("inputs", {})
            if isinstance(inputs, dict):
                for k in ["steps", "num_steps", "sample_steps"]:
                    if k in inputs and isinstance(inputs[k], int):
                        return inputs[k]
            wv = _extract_widgets_values(node)
            for v in wv:
                if isinstance(v, int) and 2 <= v <= 100:
                    return v
    # 第四优先级：Guider/Sampling节点的widgets
    for node in nodes:
        ct = str(node.get("class_type", node.get("type", "")))
        if any(k in ct for k in ["Guider", "Sampling", "RandomNoise", "SamplerSelect"]):
            wv = _extract_widgets_values(node)
            for v in wv:
                if isinstance(v, int) and 2 <= v <= 100:
                    return v
    # 第五优先级：全局搜索
    for node in nodes:
        ct = str(node.get("class_type", node.get("type", "")))
        if any(k in ct for k in ["Empty", "Load", "VAE", "Save", "Decode", "Encode"]):
            continue
        wv = _extract_widgets_values(node)
        for v in wv:
            if isinstance(v, int) and 2 <= v <= 60:
                return v
    return None


def _find_resolution(nodes: list) -> tuple:
    """从Empty*节点或自定义节点中提取分辨率"""
    # 第一优先级：从inputs字典直接提取width/height（MiniMaxH3等自定义节点）
    for node in nodes:
        ct = str(node.get("class_type", node.get("type", "")))
        inputs = node.get("inputs", {})
        if isinstance(inputs, dict) and "width" in inputs and "height" in inputs:
            w = inputs["width"]
            h = inputs["height"]
            if isinstance(w, int) and isinstance(h, int) and not isinstance(w, list) and not isinstance(h, list):
                if 256 <= w <= 4096 and 256 <= h <= 4096:
                    return (w, h)
    # 第二优先级：Empty*节点的widgets_values
    for node in nodes:
        ct = str(node.get("class_type", node.get("type", "")))
        if "Empty" in ct and ("Latent" in ct or "Image" in ct or "Video" in ct):
            wv = _extract_widgets_values(node)
            if len(wv) >= 2 and isinstance(wv[0], int) and isinstance(wv[1], int):
                if 256 <= wv[0] <= 4096 and 256 <= wv[1] <= 4096:
                    return (wv[0], wv[1])
    return (None, None)


def _detect_second_pass(nodes: list) -> bool:
    """检测二采：需要明确的二采证据（节点名含refine/pass2，或有LatentRefine/Refine节点）"""
    # 检查是否有专门的Refine节点
    for node in nodes:
        ct = str(node.get("class_type", node.get("type", ""))).lower()
        title = str(node.get("_meta", {}).get("title", node.get("title", ""))).lower()
        if any(k in ct for k in ["refine", "pass2", "secondpass"]) or any(k in title for k in ["refine", "pass2", "二采", "精修", "二次采样"]):
            return True
    # 检查是否有2个以上KSampler且第二个连接到第一个的输出（通过inputs引用）
    ksamplers = [n for n in nodes if "KSampler" in str(n.get("class_type", n.get("type", "")))]
    if len(ksamplers) >= 2:
        # 检查是否有Refine在节点名中
        for node in nodes:
            title = str(node.get("_meta", {}).get("title", node.get("title", ""))).lower()
            if any(k in title for k in ["refine", "pass2", "二采", "精修"]):
                return True
    return False


def _detect_upscale(nodes: list) -> bool:
    """检测放大模块"""
    for node in nodes:
        ct = str(node.get("class_type", node.get("type", ""))).lower()
        if any(k in ct for k in ["upscale", "upscaler", "latentupscale", "ultralsd", "4x", "2x"]):
            return True
    return False


def _detect_quantized(nodes: list) -> bool:
    """检测模型是否为量化/蒸馏版（检查所有模型加载节点）"""
    quant_keywords = ["gguf", "fp8", "int4", "int8", "q4_", "q8_", "distilled", "turbo", "lightning", "lcm", "tcd", "4step", "2step", "fast"]
    for node in nodes:
        ct = str(node.get("class_type", node.get("type", "")))
        if any(k in ct for k in ["UNETLoader", "CheckpointLoader", "LoraLoader", "ModelLoader"]):
            wv = _extract_widgets_values(node)
            for v in wv:
                if isinstance(v, str):
                    model_name = v.lower()
                    if any(k in model_name for k in quant_keywords):
                        return True
    return False


def classify_workflow_tier(workflow_data: dict) -> dict:
    """
    基于工作流JSON特征自动判断档位（turbo/balanced/high_quality）

    评分维度与权重：
    - 步数(3分)：<=6→turbo, 7-15→balanced, >15→high_quality
    - 分辨率(2分)：<=480p→turbo, 720p→balanced, >=1080p→high_quality
    - 放大(1.5分)：有→high_quality
    - 二采(1.5分)：有→high_quality
    - 量化(1.5分)：有→turbo
    - 节点数(1分)：<=15→turbo, 16-40→balanced, >40→high_quality
    - CFG(0.5分)：<=2→turbo

    返回: {tier, confidence, scores, features, reason}
    """
    scores = {"turbo": 0.0, "balanced": 0.0, "high_quality": 0.0}
    features = {}
    reasons = []

    # 兼容UI格式和API格式
    nodes = workflow_data.get("nodes", [])
    workflow = workflow_data.get("workflow", workflow_data)
    if not nodes and isinstance(workflow, dict):
        nodes = [{"id": k, **v} for k, v in workflow.items() if isinstance(v, dict)]

    features["node_count"] = len(nodes)

    # 1. 步数
    steps = _find_steps(nodes)
    features["steps"] = steps
    if steps is not None:
        if steps <= 6:
            scores["turbo"] += 3.0
            reasons.append(f"步数{steps}极少")
        elif steps <= 10:
            scores["turbo"] += 1.5
            scores["balanced"] += 1.0
            reasons.append(f"步数{steps}偏少")
        elif steps <= 20:
            scores["balanced"] += 3.0
            reasons.append(f"步数{steps}适中")
        elif steps <= 35:
            scores["balanced"] += 1.0
            scores["high_quality"] += 1.5
            reasons.append(f"步数{steps}偏多")
        else:
            scores["high_quality"] += 3.0
            reasons.append(f"步数{steps}很多")

    # 2. 分辨率
    w, h = _find_resolution(nodes)
    features["resolution"] = f"{w}x{h}" if w and h else None
    if w and h:
        pixels = w * h
        if pixels <= 864 * 480:
            scores["turbo"] += 2.0
            reasons.append(f"分辨率{w}x{h}较低")
        elif pixels <= 1280 * 720:
            scores["balanced"] += 2.0
            reasons.append(f"分辨率{w}x{h}适中")
        else:
            scores["high_quality"] += 2.0
            reasons.append(f"分辨率{w}x{h}较高")

    # 3. 放大
    has_upscale = _detect_upscale(nodes)
    features["has_upscale"] = has_upscale
    if has_upscale:
        scores["high_quality"] += 1.5
        reasons.append("有放大模块")

    # 4. 二采
    has_second_pass = _detect_second_pass(nodes)
    features["has_second_pass"] = has_second_pass
    if has_second_pass:
        scores["high_quality"] += 1.5
        reasons.append("有二采/精修")

    # 5. 量化
    is_quantized = _detect_quantized(nodes)
    features["is_quantized"] = is_quantized
    if is_quantized:
        scores["turbo"] += 1.5
        reasons.append("模型为量化/蒸馏版")

    # 6. 节点数
    nc = len(nodes)
    if nc <= 15:
        scores["turbo"] += 1.0
    elif nc <= 40:
        scores["balanced"] += 1.0
    else:
        scores["high_quality"] += 1.0

    # 7. CFG
    cfg = None
    for node in nodes:
        ct = str(node.get("class_type", node.get("type", "")))
        if "Guider" in ct or "CFG" in ct:
            wv = _extract_widgets_values(node)
            for v in wv:
                if isinstance(v, (int, float)) and 1.0 <= v <= 20.0:
                    cfg = float(v)
                    break
            if cfg: break
    features["cfg"] = cfg
    if cfg is not None and cfg <= 2.0:
        scores["turbo"] += 0.5
        reasons.append(f"CFG={cfg}极低")

    # 计算结果
    total = sum(scores.values())
    if total == 0:
        scores = {"turbo": 1, "balanced": 1, "high_quality": 1}
        total = 3

    best_tier = max(scores, key=scores.get)
    confidence = round(scores[best_tier] / total, 2)
    normalized = {k: round(v / total, 2) for k, v in scores.items()}

    return {
        "tier": best_tier,
        "confidence": confidence,
        "scores": normalized,
        "raw_scores": scores,
        "features": features,
        "reason": "；".join(reasons[:5]) if reasons else "特征不足，默认平衡档",
    }


def classify_workflow_file(filepath: str) -> dict:
    """从文件路径加载工作流并分类"""
    import json
    with open(filepath, "r", encoding="utf-8") as f:
        data = json.load(f)
    return classify_workflow_tier(data)


# 上游换版后模板文件名变了：老规格不删，路径重定向到新模板；
# 映射成 None 表示这项能力当前库里确实没有对应模板，直接下线该规格。
TEMPLATE_ALIASES: Dict[str, Optional[str]] = {
    # LTX：导演台/多参考/面部锁定/数字人这几套上游没有新版，先下线
    "ltx/director/ltx23_director_desk_2.json": None,
    "ltx/multi_ref/ltx23_msr_multi_ref.json": None,
    "ltx/multi_ref/ltx23_ingredients.json": None,
    "ltx/face_lock/ltx23_face_lock.json": None,
    "ltx/digital_human/ltx23_digital_human.json": None,
    "ltx/i2v/ltx25_i2v.json": "ltx/i2v/ltx23_i2v_basic.json",
    # WAN2.2 无限时长/无限首尾帧那几套随旧库一起没了
    "wan2.2/infinite/wan22_infinite_duration.json": None,
    "wan2.2/infinite/wan22_infinite_fl.json": None,
    "wan2.2/animate/wan22_animate_infinite.json": None,
    # Qwen-Image：2512/2511 新版文件名全变了
    "qwen-image/t2i/qwen2512_t2i_2step.json": "qwen-image/t2i/qwen2512_01.json",
    "qwen-image/t2i/qwen2512_t2i_4modal.json": "qwen-image/control/qwen2512_03.json",
    "qwen-image/t2i/qwen2512_panorama.json": "qwen-image/panorama/qwen2512_05.json",
    "qwen-image/i2i/qwen2512_i2i_4modal_fp8.json": "qwen-image-2511/edit/qwen2511_01.json",
    "qwen-image/edit/qwen2511_edit_multi_lora.json": "qwen-image-2511/lora/qwen2511_05.json",
    "qwen-image/edit/qwen2511_96view.json": "qwen-image-2511/view/qwen2511_09.json",
    "qwen-image/edit/qwen2511_face_optimize.json": "qwen-image-2511/edit/qwen2511_03.json",
    "qwen-image/edit/qwen2511_face_swap.json": None,
    "qwen-image/storyboard/qwen_edit_storyboard_v2.json": None,
    # InfiniteTalk 基础版没了，统一走 infinite 那套
    "infinitetalk/basic/infinitetalk_single.json": None,
    "infinitetalk/basic/infinitetalk_single_gguf.json": None,
    # Anima / Boogu / Flux2 / Z-image 换成 11-29 新文件名
    "anima/t2i/anima_t2i_basic.json": "anima/t2i/anima_01.json",
    "anima/t2i/anima_t2i_upscale.json": "anima/t2i/anima_02.json",
    "boogu/t2i/boogu_t2i_basic.json": "boogu/t2i/boogu_01.json",
    "boogu/edit/boogu_edit_basic.json": "boogu/edit/boogu_02.json",
    "flux2/edit/flux2_single_edit.json": "flux2/edit/flux2_03.json",
    "flux2/faceswap/flux2_faceswap.json": "flux2/faceswap/flux2_08.json",
    "flux2/storyboard/flux2_storyboard_v2.json": None,
    "z-image/t2i/zimage_turbo_t2i.json": "z-image/t2i/zimage_01.json",
    "z-image/t2i/zimage_18style.json": "z-image/style/zimage_07.json",
    # Krea2
    "krea2/t2i/krea2_t2v_no_lora.json": "krea2/t2i/krea2_01.json",
    "krea2/t2i/krea2_prompt_enhance_10style.json": "krea2/style/krea2_03.json",
    "krea2/control/krea2_depth_control.json": None,
    "krea2/edit/krea2_identity_edit.json": None,
    # 已整体下线的模型（规格若被外部引用，也在这里兜一层）
    "minimax-music/song_creation.json": None,
    "bernini/edit/bernini_video_edit.json": None,
    # H3 旧版 Easy 系列（MiniMaxH3Easy 节点包）被 t2va/ref2va/fl2va 新版取代
    "minimax-h3/t2va/1.MiniMax_H3_Easy.json": None,
    "minimax-h3/t2va/2.MiniMax_H3_Easy_Pass2.json": None,
    "minimax-h3/t2va/3.MiniMax_H3_Easy_Selected_Video_Refine.json": None,
    "minimax-h3/t2va/4.MiniMax_H3_Easy_Context_Segments.json": None,
    "minimax-h3/t2va/5.MiniMax_H3_Easy_Context_Segments_Latent_Refine.json": None,
    "minimax-h3/t2va/6.MiniMax_H3_Easy_Context_Segments_Pixel_Refine.json": None,
    "minimax-h3/t2va/7.MiniMax_H3_Easy_Context_Segments_Control.json": None,
}


def resolve_template_alias(path: Optional[str]) -> Optional[str]:
    """把老规格里的文件名换成当前库里的新文件；返回 None 表示该规格下线"""
    if not path:
        return path
    return TEMPLATE_ALIASES.get(path, path)



class WorkflowCatalog:
    """
    工作流目录：加载、搜索、推荐、档位切换。

    用法:
        catalog = WorkflowCatalog()
        catalog.load_defaults()  # 加载内置三档定义

        # 按档位+模式查找
        specs = catalog.find(tier="turbo", mode="T2VA")

        # 智能推荐
        best = catalog.recommend(
            mode="T2VA", vram_gb=8, priority="speed", duration=5
        )

        # 列出所有
        all_specs = catalog.list_all()
    """

    def __init__(self):
        self._specs: Dict[str, WorkflowSpec] = {}
        self._loaded = False

    def load_defaults(self) -> "WorkflowCatalog":
        """加载内置全部工作流定义（所有模型+三档）+ 自动扫描 workflow_templates/ 目录"""
        import os

        from .turbo import TURBO_WORKFLOWS
        from .balanced import BALANCED_WORKFLOWS
        from .high_quality import HIGH_QUALITY_WORKFLOWS
        from .ltx import LTX_WORKFLOWS
        from .wan22 import WAN22_WORKFLOWS
        from .qwen_image import QWEN_IMAGE_WORKFLOWS
        from .other_models import OTHER_MODELS_WORKFLOWS
        from .new_models import NEW_MODELS_WORKFLOWS

        all_workflows = list(TURBO_WORKFLOWS) + list(BALANCED_WORKFLOWS) + list(HIGH_QUALITY_WORKFLOWS) + list(LTX_WORKFLOWS) + list(WAN22_WORKFLOWS) + list(QWEN_IMAGE_WORKFLOWS) + list(OTHER_MODELS_WORKFLOWS) + list(NEW_MODELS_WORKFLOWS)

        # 模板文件已经清理掉的规格不能再出现在目录里，否则用户点进去就是"文件不存在"
        from core.runtime_paths import workflow_templates_dir
        templates_dir = str(workflow_templates_dir())

        def _template_exists(spec: WorkflowSpec) -> bool:
            if not spec.workflow_file:
                return True
            path = os.path.join(templates_dir, spec.workflow_file.replace("/", os.sep))
            return os.path.isfile(path)

        from dataclasses import replace as _dc_replace

        for spec in all_workflows:
            resolved = resolve_template_alias(spec.workflow_file)
            if resolved is None:
                logger.info("规格已下线（库里没有对应模板）: %s (%s)", spec.id, spec.workflow_file)
                continue
            spec = _dc_replace(spec, workflow_file=resolved)
            if not _template_exists(spec):
                logger.info("跳过模板已删除的规格: %s (%s)", spec.id, spec.workflow_file)
                continue
            self._specs[spec.id] = spec

        # 收集硬编码引用的文件路径（用于扫描去重）
        hardcoded_files = {s.workflow_file for s in all_workflows if s.workflow_file}

        # 自动扫描目录里未被硬编码注册的 JSON 模板
        scanned = scan_templates_directory(
            existing_ids=set(self._specs.keys()),
            existing_files=hardcoded_files,
        )
        for spec in scanned:
            self._specs[spec.id] = spec

        self._loaded = True
        return self

    def register(self, spec: WorkflowSpec) -> None:
        """注册自定义工作流规格"""
        self._specs[spec.id] = spec

    def list_all(self) -> List[WorkflowSpec]:
        """列出所有工作流规格"""
        if not self._loaded:
            self.load_defaults()
        return sorted(self._specs.values(), key=lambda s: (s.tier.value, s.mode, s.id))

    def find(
        self,
        tier: Optional[str] = None,
        mode: Optional[str] = None,
        model_id: Optional[str] = None,
        tag: Optional[str] = None,
        has_second_pass: Optional[bool] = None,
        has_upscale: Optional[bool] = None,
    ) -> List[WorkflowSpec]:
        """按条件筛选工作流"""
        if not self._loaded:
            self.load_defaults()

        results = list(self._specs.values())
        if tier:
            results = [s for s in results if s.tier.value == tier]
        if mode:
            results = [s for s in results if s.mode.upper() == mode.upper()]
        if model_id:
            results = [s for s in results if s.model_id == model_id]
        if tag:
            results = [s for s in results if tag in s.tags]
        if has_second_pass is not None:
            results = [s for s in results if s.has_second_pass == has_second_pass]
        if has_upscale is not None:
            results = [s for s in results if s.has_upscale == has_upscale]
        return sorted(results, key=lambda s: (s.tier.value, s.mode))

    def get(self, workflow_id: str) -> Optional[WorkflowSpec]:
        """按ID获取工作流规格"""
        if not self._loaded:
            self.load_defaults()
        return self._specs.get(workflow_id)

    def recommend(
        self,
        mode: str,
        vram_gb: float = 12.0,
        priority: str = "balanced",  # speed/balanced/quality
        duration: float = 5.0,
        need_second_pass: bool = False,
        need_upscale: bool = False,
    ) -> WorkflowSpec:
        """
        智能推荐工作流。

        参数:
            mode: H3生成模式
            vram_gb: 可用显存
            priority: 优先级 speed(速度)/balanced(平衡)/quality(质量)
            duration: 视频时长(秒)
            need_second_pass: 是否需要二采
            need_upscale: 是否需要放大

        返回:
            最匹配的WorkflowSpec
        """
        if not self._loaded:
            self.load_defaults()

        candidates = self.find(mode=mode)
        if not candidates:
            raise ValueError(f"没有找到模式 {mode} 的工作流")

        # 显存过滤
        candidates = [s for s in candidates if s.min_vram_gb <= vram_gb]
        if not candidates:
            # 退而求其次：选显存需求最低的
            candidates = self.find(mode=mode)
            candidates.sort(key=lambda s: s.min_vram_gb)
            return candidates[0]

        # 二采/放大过滤
        if need_second_pass:
            filtered = [s for s in candidates if s.has_second_pass]
            if filtered:
                candidates = filtered
        if need_upscale:
            filtered = [s for s in candidates if s.has_upscale]
            if filtered:
                candidates = filtered

        # 长视频偏好上下文分段
        if duration > 10:
            filtered = [s for s in candidates if s.has_context_segments]
            if filtered:
                candidates = filtered

        # 按优先级排序
        if priority == "speed":
            candidates.sort(key=lambda s: (-s.speed_score, s.steps, s.estimated_seconds_per_5s))
        elif priority == "quality":
            candidates.sort(key=lambda s: (-s.quality_score, -s.stability_score))
        else:  # balanced
            candidates.sort(
                key=lambda s: (
                    -(s.quality_score + s.speed_score + s.stability_score) / 3,
                    abs(s.steps - 12),
                )
            )

        return candidates[0]

    def compare(self, spec_ids: List[str]) -> List[Dict[str, Any]]:
        """对比多个工作流规格"""
        if not self._loaded:
            self.load_defaults()
        results = []
        for sid in spec_ids:
            spec = self._specs.get(sid)
            if spec:
                results.append(spec.to_dict())
        return results


    def list_models(self) -> List[Dict[str, Any]]:
        """列出所有已注册的模型及其工作流数量"""
        if not self._loaded:
            self.load_defaults()
        models = {}
        for spec in self._specs.values():
            mid = spec.model_id
            if mid not in models:
                models[mid] = {"count": 0, "tiers": set(), "modes": set()}
            models[mid]["count"] += 1
            models[mid]["tiers"].add(spec.tier.value)
            models[mid]["modes"].add(spec.mode)
        result = []
        for mid, info in sorted(models.items()):
            result.append({
                "model_id": mid,
                "count": info["count"],
                "tiers": sorted(info["tiers"]),
                "modes": sorted(info["modes"]),
            })
        return result

    def get_tier_summary(self) -> Dict[str, Dict[str, Any]]:
        """获取各档位摘要"""
        if not self._loaded:
            self.load_defaults()
        summary = {}
        for tier in WorkflowTier:
            specs = [s for s in self._specs.values() if s.tier == tier]
            summary[tier.value] = {
                "name": tier.display_name,
                "description": tier.description,
                "step_range": tier.step_range,
                "count": len(specs),
                "modes": sorted(set(s.mode for s in specs)),
                "avg_quality": sum(s.quality_score for s in specs) / len(specs) if specs else 0,
                "avg_speed": sum(s.speed_score for s in specs) / len(specs) if specs else 0,
            }
        return summary


def list_all_tiers() -> List[Dict[str, Any]]:
    """列出所有档位信息"""
    return [
        {
            "id": tier.value,
            "name": tier.display_name,
            "description": tier.description,
            "step_range": tier.step_range,
        }
        for tier in WorkflowTier
    ]


def get_recommended_tier(
    vram_gb: float = 12.0,
    priority: str = "balanced",
    is_final_output: bool = False,
) -> WorkflowTier:
    """根据硬件和用途推荐档位"""
    if is_final_output or priority == "quality":
        if vram_gb >= 16:
            return WorkflowTier.HIGH_QUALITY
        return WorkflowTier.BALANCED
    if priority == "speed" or vram_gb < 8:
        return WorkflowTier.TURBO
    return WorkflowTier.BALANCED


# ============================================================



# ============================================================
# 注: jizhiluo/ 导出包已移至 workflow_templates/_reference_jizhiluo/ 作为参考库
# 规范工作流定义见 turbo.py / balanced.py / high_quality.py / ltx.py 等模块
# ============================================================


# ============================================================
# 自动目录扫描：发现 workflow_templates/ 下未被硬编码注册的 JSON
# ============================================================

# category(目录名) -> mode 映射
_CATEGORY_TO_MODE = {
    "t2v": "T2V", "i2v": "I2V", "t2va": "T2VA", "i2va": "I2VA",
    "fl2va": "FL2VA", "l2va": "L2VA", "ref2va": "Ref2VA",
    "t2i": "T2I", "i2i": "I2I", "edit": "EDIT", "faceswap": "FACESWAP",
    "storyboard": "STORYBOARD", "director": "DIRECTOR",
    "face_lock": "FACELOCK", "multi_ref": "MULTIREF",
    "animate": "ANIMATE", "character": "CHARACTER", "motion": "MOTION",
    "infinite": "INFINITE", "fl2v": "FL2V",
    "tts": "TTS",
}


def _detect_tier(tags: list) -> "WorkflowTier":
    """从 tags 推断档位"""
    tag_str = " ".join(str(t).lower() for t in tags)
    if any(k in tag_str for k in ("turbo", "极速", "fast", "轻量", "gguf")):
        return WorkflowTier.TURBO
    if any(k in tag_str for k in ("high_quality", "高质量", "二采", "放大", "upscale", "director")):
        return WorkflowTier.HIGH_QUALITY
    return WorkflowTier.BALANCED


def _detect_mode(category: str, name: str) -> str:
    """从 category/name 推断 mode"""
    cat = (category or "").lower().strip()
    if cat in _CATEGORY_TO_MODE:
        return _CATEGORY_TO_MODE[cat]
    # 从 name 兜底
    n = (name or "").lower()
    if "文生视频" in name or "t2v" in n: return "T2V"
    if "图生视频" in name or "i2v" in n: return "I2V"
    if "文生图" in name or "t2i" in n: return "T2I"
    if "图生图" in name or "i2i" in n: return "I2I"
    if "编辑" in name or "edit" in n: return "EDIT"
    if "tts" in n or "语音" in name: return "TTS"
    return "CUSTOM"


def scan_templates_directory(existing_ids: set = None, existing_files: set = None) -> List[WorkflowSpec]:
    """
    扫描 workflow_templates/ 目录，自动发现未被硬编码注册的 JSON 模板。

    - 跳过 _ 前缀目录（参考库）
    - 跳过 .disabled 文件
    - 跳过 model_manifest.json
    - 已在 existing_ids 里的跳过（按 id）
    - 已在 existing_files 里的跳过（按文件路径，避免同一 JSON 被硬编码+扫描重复注册）
    """
    import os, json

    if existing_ids is None:
        existing_ids = set()
    if existing_files is None:
        existing_files = set()

    # model_id 归一化：别名 -> 标准名
    MODEL_ID_ALIAS = {
        "minimax-h3-local": "minimax-h3",
        "minimax_h3": "minimax-h3",
        "wan22": "wan2.2",
        "qwen": "qwen-image",
        "qwen_image": "qwen-image",
        "qwen_image_2512": "qwen-image",
        "qwen-image-2511": "qwen-image",
    }

    # 定位 workflow_templates 目录（打包后在 exe 同级，用户导入的模板才不会丢）
    from core.runtime_paths import workflow_templates_dir
    templates_dir = str(workflow_templates_dir())
    if not os.path.isdir(templates_dir):
        logger.warning("workflow_templates 目录不存在: %s", templates_dir)
        return []

    specs: List[WorkflowSpec] = []
    skipped = 0

    for dp, dn, fn in os.walk(templates_dir):
        # 跳过 _ 前缀目录（参考库）
        rel_dp = os.path.relpath(dp, templates_dir)
        if rel_dp != "." and (rel_dp.startswith("_") or "_reference" in rel_dp):
            dn[:] = []  # 不继续往下遍历
            continue

        for f in fn:
            if not f.endswith(".json"):
                continue
            if f == "model_manifest.json":
                continue
            if f.endswith(".disabled"):
                continue

            fpath = os.path.join(dp, f)
            rel_path = os.path.relpath(fpath, templates_dir).replace("\\", "/")

            # 按文件路径去重：硬编码已引用的 JSON 不再重复注册
            if rel_path in existing_files:
                skipped += 1
                continue

            # 用文件名（去 .json）作为 id
            fid = f[:-5]
            if fid in existing_ids:
                skipped += 1
                continue

            try:
                with open(fpath, encoding="utf-8") as fh:
                    data = json.load(fh)
            except Exception as e:
                logger.warning("跳过损坏模板 %s: %s", rel_path, e)
                continue

            # 必须有 workflow 字段才是模板
            if not isinstance(data.get("workflow"), dict):
                continue

            name = data.get("name") or fid
            model_id = data.get("model_id") or "unknown"
            # model_id 归一化
            model_id = MODEL_ID_ALIAS.get(model_id, model_id)
            category = data.get("category") or ""
            tags = data.get("tags") or []
            if isinstance(tags, str):
                tags = [tags]
            version = data.get("version") or "1.0.0"
            description = data.get("description") or ""
            opt = data.get("optimal_params") or {}
            steps = opt.get("steps", 12) if isinstance(opt, dict) else 12
            resolution = opt.get("resolution", "864x480") if isinstance(opt, dict) else "864x480"

            # 按模型类型给真实显存/性能基准（替代默认 8G/6分）
            MODEL_BASELINE = {
                "minimax-h3":       (12.0, 16.0, 7.5, 6.5, 7.5),
                "ltx":              (7.0, 10.5, 7.0, 7.0, 8.0),
                "wan2.2":           (8.0, 12.0, 7.0, 6.5, 7.5),
                "qwen-image":      (6.0, 10.0, 7.5, 7.5, 8.0),
                "infinitetalk":     (8.0, 10.0, 7.0, 6.0, 7.0),
                "scail2":           (8.0, 12.0, 6.5, 6.0, 6.5),
                "flux2":            (8.0, 12.0, 7.0, 6.5, 7.0),
                "krea2":            (6.0, 8.0, 7.0, 7.5, 7.0),
                "z-image":          (6.0, 8.0, 7.5, 8.0, 8.0),
                "boogu":            (6.0, 8.0, 6.5, 7.0, 7.0),
                "anima":            (6.0, 8.0, 6.5, 7.0, 7.0),
                "cogvideox":        (6.0, 8.0, 6.0, 6.5, 6.5),
                "hunyuan-video":    (10.0, 14.0, 7.0, 5.5, 7.0),
                "sd3.5":            (8.0, 12.0, 7.0, 6.0, 7.5),
                "cosyvoice":        (4.0, 6.0, 7.0, 8.0, 7.5),
                "minimax-music":    (4.0, 6.0, 7.0, 7.5, 7.0),
                "bernini":          (8.0, 12.0, 6.5, 6.0, 6.5),
            }
            vram_min, vram_rec, q_score, s_score, st_score = MODEL_BASELINE.get(
                model_id, (8.0, 12.0, 6.0, 6.0, 6.0)
            )

            spec = WorkflowSpec(
                id=fid,
                name=name,
                tier=_detect_tier(tags),
                mode=_detect_mode(category, name),
                model_id=model_id,
                version=str(version),
                description=description or f"自动注册: {rel_path}",
                tags=tuple(tags),
                steps=steps if isinstance(steps, int) else 12,
                resolution=str(resolution),
                workflow_file=rel_path,
                required_models=data.get("required_models") or [],
                min_vram_gb=vram_min,
                recommended_vram_gb=vram_rec,
                quality_score=q_score,
                speed_score=s_score,
                stability_score=st_score,
            )
            specs.append(spec)

    logger.info("自动扫描: 新注册 %d 个模板, 跳过已硬编码 %d 个", len(specs), skipped)
    return specs
