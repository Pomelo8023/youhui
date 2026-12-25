# -*- coding: utf-8 -*-
"""
柚绘 - 工作流通用交接层（Workflow Contract）

任何一份 ComfyUI 工作流（UI 格式或 API 格式）进来，这一层负责把它变成
软件能直接调用的「契约」：

    结构层  ui_to_api 已经把 UI 格式拍平成 API 格式（这里只按需复用）
    语义层  本模块：从连线拓扑推出「哪一格是提示词/负向/分辨率/时长/种子/
            参考图·视频·音频/输出」，并给每一项标置信度
    执行层  param_mapping → ParamInjector 注入，output_mapping → OutputExtractor
            取结果，requirements → preflight 做依赖校验

设计原则（对应产品决策）：
1. 推断一定有错的时候，所以每一项都带 confidence；低于 0.8 的标 needs_confirm，
   前端标黄但**不阻断**提交（先能跑，再纠错）。
2. 档位由可数的成本指标算出来，不猜文件名；每个档位都带 tier_reason 说明依据，
   人工可覆盖（manual_tier 优先级最高）。
3. 契约落盘进模板 JSON，运行时不重新推断，保证同一模板每次结果稳定。
"""

from __future__ import annotations

import re
from typing import Any, Dict, Iterable, List, Optional, Tuple

SCHEMA_VERSION = "1.0"

TIERS = ("fast", "standard", "high_quality")

# 置信度低于这个值就标"待确认"
CONFIRM_THRESHOLD = 0.8

# 输入类型（前端据此渲染对应的控件）
TYPE_STRING = "string"
TYPE_INT = "int"
TYPE_FLOAT = "float"
TYPE_IMAGE = "image"
TYPE_VIDEO = "video"
TYPE_AUDIO = "audio"

# 文件类输入的名字（需要走到 set_image / 上传流程）
MAPPING_TYPE_IMAGE = "image_path"

# 采样器判断：带 steps 输入，或者类名里带 Sampler
_SAMPLER_HINTS = ("sampler", "selflifth3", "selflift")

# 视频输出节点，按优先级排列
_VIDEO_OUTPUT_TYPES = (
    "VHS_VideoCombine",
    "SaveVideo",
    "SaveWEBM",
    "SaveAnimatedWEBP",
    # XB / JZL 工具箱里的落盘节点
    "XB_SaveVideo",
    "XB_BatchVideoMerge",
    "XB_LongVideoVSRUpscale",
    "JZL_SaveVideo",
)
_IMAGE_OUTPUT_TYPES = ("SaveImage", "PreviewImage", "JZL_SeeThrough_Output")
_AUDIO_OUTPUT_TYPES = (
    "SaveAudio",
    "SaveAudioMP3",
    "SaveAudioOpus",
    "SaveAudioFLAC",
    "SaveAudioVorbis",
)

# 模型文件名所在字段
_MODEL_FIELD_SUFFIXES = (
    "_name", "ckpt_name", "unet_name", "vae_name", "clip_name",
    "control_net_name", "model_name", "lora_name", "filename",
)
_MODEL_FILE_RE = re.compile(
    r".+\.(safetensors|ckpt|pt|pth|bin|gguf|sft|onnx)$", re.IGNORECASE
)

# 从模型文件名猜 model_id（老库按模型分目录，猜错也没关系，用户能改）
_MODEL_KEYWORDS = (
    ("minimax", "minimax-h3"),
    ("h3", "minimax-h3"),
    ("wan2.2", "wan2.2"),
    ("ltx", "ltx"),
    ("qwen", "qwen-image"),
    ("flux", "flux2"),
    ("hunyuan", "hunyuan-video"),
    ("cogvideo", "cogvideox"),
    ("sd3.5", "sd3.5"),
    ("infinite", "infinitetalk"),
    ("krea", "krea2"),
    ("z-image", "z-image"),
    ("scail", "scail2"),
    ("anima", "anima"),
)

# 功能档关键词（和快/中/高不是同一个维度）
_PURPOSE_KEYWORDS = (
    ("角色一致性", ("一致性", "character", "faceid", "instantid", "identity", "anchor")),
    ("姿态控制", ("姿态", "pose", "controlnet")),
    ("首尾帧", ("首尾", "fl2va", "extend", "video_extend")),
    ("多主体", ("多主体", "multi_character", "multi-character")),
    ("音频驱动", ("口型", "lip", "talk", "音频驱动", "audio_drive")),
)


class ContractError(Exception):
    """契约分析失败"""


# --------------------------------------------------------------------------
# 基础工具
# --------------------------------------------------------------------------

def _iter_nodes(workflow: Dict[str, Any]) -> Iterable[Tuple[str, Dict[str, Any]]]:
    if not isinstance(workflow, dict):
        return []
    return [(str(k), v) for k, v in workflow.items() if isinstance(v, dict)]


def _class_type(node: Dict[str, Any]) -> str:
    return str(node.get("class_type") or "")


def _inputs(node: Dict[str, Any]) -> Dict[str, Any]:
    value = node.get("inputs")
    return value if isinstance(value, dict) else {}


def _link_target(value: Any) -> Optional[str]:
    """输入值是 [上游节点id, 槽位] 就返回节点 id"""
    if isinstance(value, (list, tuple)) and len(value) == 2 and isinstance(value[0], (str, int)):
        return str(value[0])
    return None


def _numeric_id(node_id: str) -> int:
    try:
        return int(node_id)
    except (TypeError, ValueError):
        return 10 ** 9


def _as_int(value: Any) -> Optional[int]:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, str) and value.strip().lstrip("-").isdigit():
        return int(value.strip())
    return None


def _resolve_literal(workflow: Dict[str, Any], node_id: str, depth: int = 0) -> Tuple[Optional[Any], Optional[str], Optional[str]]:
    """
    顺着连线找到真正存字面值的节点。
    返回 (值, 节点id, 字段名)，字段名形如 "inputs.text"。
    """
    if depth > 6:
        return None, None, None
    node = workflow.get(str(node_id))
    if not isinstance(node, dict):
        return None, None, None
    inputs = _inputs(node)
    for key in ("text", "string", "value", "text_g", "prompt"):
        if key not in inputs:
            continue
        raw = inputs[key]
        upstream = _link_target(raw)
        if upstream:
            got = _resolve_literal(workflow, upstream, depth + 1)
            if got[0] is not None:
                return got
            continue
        if isinstance(raw, str) and raw.strip():
            return raw, str(node_id), f"inputs.{key}"
    # 没有字面值，就顺着第一个连线继续找（String Literal 之类的包装节点）
    for key, raw in inputs.items():
        upstream = _link_target(raw)
        if upstream:
            got = _resolve_literal(workflow, upstream, depth + 1)
            if got[0] is not None:
                return got
    return None, None, None


def _is_sampler(node: Dict[str, Any]) -> bool:
    """
    只认真正执行采样的节点。
    注意 KSamplerSelect / BasicScheduler 这类"选算法/定步数"的节点名字里也有
    sampler/scheduler，但它们不采样，之前被误判成采样器，导致 4 步图被算成
    "3 个采样器 = 二次采样 = 高画质"。
    """
    cls = _class_type(node).lower()
    if any(word in cls for word in ("select", "scheduler", "noise", "guidance")):
        return False
    return "sampler" in cls or "selflift" in cls


def _scalar(workflow: Dict[str, Any], raw: Any, depth: int = 0) -> Tuple[Optional[float], Optional[str], Optional[str]]:
    """
    把数字类输入解析成字面值，允许穿过 PrimitiveInt / INTConstant 这类包装节点。
    返回 (值, 存字面值的节点id, 字段名)。
    """
    if depth > 6:
        return None, None, None
    if isinstance(raw, bool):
        return None, None, None
    if isinstance(raw, (int, float)):
        return float(raw), None, None
    link = _link_target(raw)
    if not link:
        return None, None, None
    node = workflow.get(link)
    if not isinstance(node, dict):
        return None, None, None
    inputs = _inputs(node)
    for key in ("value", "int", "float", "number", "integer", "steps", "width", "height", "length", "seed", "noise_seed"):
        if key not in inputs:
            continue
        inner = inputs[key]
        if isinstance(inner, bool):
            continue
        if isinstance(inner, (int, float)):
            return float(inner), link, f"inputs.{key}"
        found = _scalar(workflow, inner, depth + 1)
        if found[0] is not None:
            return found
    return None, None, None


def _entry(name: str, value_type: str, node: Optional[str], field: Optional[str],
           confidence: float, note: str = "", source: str = "inferred",
           required: bool = False, extra: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    item: Dict[str, Any] = {
        "name": name,
        "type": value_type,
        "required": required,
        "confidence": round(confidence, 2),
        "source": source,
        "needs_confirm": source == "inferred" and confidence < CONFIRM_THRESHOLD,
        "target": {"node": node, "field": field} if node else None,
        "note": note,
    }
    if extra:
        item.update(extra)
    return item


# --------------------------------------------------------------------------
# 语义推断
# --------------------------------------------------------------------------

def _detect_prompt(workflow: Dict[str, Any]) -> Tuple[Optional[Dict[str, Any]], Optional[Dict[str, Any]]]:
    """返回 (prompt 项, negative 项)"""
    samplers = [(nid, node) for nid, node in _iter_nodes(workflow) if _is_sampler(node)]
    # 采样器多于一个时，以步数最多的那个为准（主采样）
    def sampler_steps(item):
        return _as_int(_inputs(item[1]).get("steps")) or 0
    samplers.sort(key=sampler_steps, reverse=True)

    positive_item = None
    negative_item = None

    for nid, node in samplers:
        inputs = _inputs(node)
        for key, slot_name, target in (("positive", "prompt", "positive"), ("negative", "negative_prompt", "negative")):
            raw = inputs.get(key)
            upstream = _link_target(raw)
            if not upstream:
                continue
            text, text_node, field = _resolve_literal(workflow, upstream)
            if text is None:
                continue
            confidence = 0.92 if text_node == upstream else 0.75
            item = _entry(
                slot_name, TYPE_STRING, text_node, field, confidence,
                note=f"来自采样器 {nid} 的 {key} 输入",
                required=(slot_name == "prompt"),
            )
            if target == "positive" and positive_item is None:
                positive_item = item
            elif target == "negative" and negative_item is None:
                negative_item = item

    # 兜底：没有从采样器连到文本节点，就按 CLIPTextEncode 的顺序猜
    if positive_item is None:
        encoders = [
            (nid, node) for nid, node in _iter_nodes(workflow)
            if "textencode" in _class_type(node).lower() or "cliptextencode" in _class_type(node).lower()
        ]
        encoders.sort(key=lambda item: _numeric_id(item[0]))
        for index, (nid, node) in enumerate(encoders[:2]):
            text, text_node, field = _resolve_literal(workflow, nid)
            if text is None:
                continue
            item = _entry(
                "prompt" if index == 0 else "negative_prompt",
                TYPE_STRING, text_node, field, 0.5 if index == 0 else 0.35,
                note="未连到采样器，按文本节点顺序推断",
                required=(index == 0),
            )
            if index == 0 and positive_item is None:
                positive_item = item
            elif index == 1 and negative_item is None:
                negative_item = item

    return positive_item, negative_item


def _detect_media(workflow: Dict[str, Any]) -> List[Dict[str, Any]]:
    """参考图 / 参考视频 / 参考音频"""
    images: List[str] = []
    videos: List[str] = []
    audios: List[str] = []

    for nid, node in sorted(_iter_nodes(workflow), key=lambda item: _numeric_id(item[0])):
        cls = _class_type(node).lower()
        if "loadimage" in cls or cls == "load image":
            images.append(nid)
        elif "loadvideo" in cls or "vhs_loadvideo" in cls:
            videos.append(nid)
        elif "loadaudio" in cls or "vhs_loadaudio" in cls:
            audios.append(nid)

    items: List[Dict[str, Any]] = []
    for index, nid in enumerate(images, start=1):
        confidence = 0.55 if len(images) > 1 else 0.7
        items.append(_entry(
            f"ref_image_{index}", TYPE_IMAGE, nid, "inputs.image", confidence,
            note="LoadImage 节点，可能是参考图也可能是首帧",
            extra={"mapping_type": MAPPING_TYPE_IMAGE},
        ))
    for index, nid in enumerate(videos, start=1):
        items.append(_entry(
            f"ref_video_{index}", TYPE_VIDEO, nid, "inputs.file", 0.75,
            note="LoadVideo 节点",
        ))
    for index, nid in enumerate(audios, start=1):
        items.append(_entry(
            f"ref_audio_{index}", TYPE_AUDIO, nid, "inputs.audio", 0.8,
            note="LoadAudio 节点",
        ))
    return items


def _detect_sampling(workflow: Dict[str, Any]) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
    """步数/种子/分辨率/帧数，返回 (cost 片段, 输入项)"""
    steps_candidates: List[Tuple[float, str, Optional[str]]] = []
    seed_candidates: List[Tuple[str, str, str]] = []
    resolutions: List[Tuple[int, int, str, str, str]] = []
    frame_candidates: List[Tuple[int, str, str]] = []

    sampler_ids = {nid for nid, node in _iter_nodes(workflow) if _is_sampler(node)}

    for nid, node in _iter_nodes(workflow):
        inputs = _inputs(node)

        # 步数：KSampler 自带，SamplerCustom 系列放在 BasicScheduler 里
        if "steps" in inputs:
            value, source_id, field = _scalar(workflow, inputs.get("steps"))
            if value is not None:
                steps_candidates.append((value, source_id or nid, field))

        if nid in sampler_ids:
            for key in ("seed", "noise_seed"):
                if key not in inputs:
                    continue
                value, source_id, field = _scalar(workflow, inputs.get(key))
                if value is not None:
                    seed_candidates.append((source_id or nid, field or f"inputs.{key}", str(int(value))))
                    break
        else:
            # SamplerCustom 的种子在 RandomNoise 里
            if "noise_seed" in inputs:
                value, source_id, field = _scalar(workflow, inputs.get("noise_seed"))
                if value is not None and not seed_candidates:
                    seed_candidates.append((source_id or nid, field or "inputs.noise_seed", str(int(value))))

        width_value, width_id, width_field = _scalar(workflow, inputs.get("width")) if "width" in inputs else (None, None, None)
        height_value, height_id, height_field = _scalar(workflow, inputs.get("height")) if "height" in inputs else (None, None, None)
        if width_value and height_value:
            width, height = int(width_value), int(height_value)
            if 16 <= width <= 8192 and 16 <= height <= 8192:
                resolutions.append((width, height, width_id or nid, width_field or "inputs.width",
                                    height_field or "inputs.height"))

        for key in ("length", "num_frames", "frames", "video_frames", "frame_count"):
            if key not in inputs:
                continue
            value, source_id, field = _scalar(workflow, inputs.get(key))
            if value is not None and 0 < value <= 20000:
                frame_candidates.append((int(value), source_id or nid, field or f"inputs.{key}"))
                break

    cost: Dict[str, Any] = {}
    items: List[Dict[str, Any]] = []

    if steps_candidates:
        steps_candidates.sort(key=lambda item: item[0], reverse=True)
        steps, source_id, field = steps_candidates[0]
        cost["steps"] = int(steps)
        cost["total_steps"] = int(sum(item[0] for item in steps_candidates))
        items.append(_entry(
            "steps", TYPE_INT, source_id, field or "inputs.steps", 0.9,
            note="取主采样器步数",
        ))

    if seed_candidates:
        nid, field, _ = seed_candidates[0]
        items.append(_entry("seed", TYPE_INT, nid, field, 0.85, note="采样器种子"))

    if resolutions:
        resolutions.sort(key=lambda item: item[0] * item[1], reverse=True)
        width, height, nid, width_field, height_field = resolutions[0]
        cost["width"], cost["height"] = width, height
        items.append(_entry("width", TYPE_INT, nid, width_field, 0.8, note="最大画布"))
        items.append(_entry("height", TYPE_INT, nid, height_field, 0.8, note="最大画布"))

    if frame_candidates:
        frame_candidates.sort(key=lambda item: item[0], reverse=True)
        frames, nid, field = frame_candidates[0]
        cost["frames"] = frames
        items.append(_entry("frames", TYPE_INT, nid, field, 0.75, note="帧数/时长相关"))

    return cost, items


def _is_output_node(node: Dict[str, Any]) -> bool:
    """是不是"把结果存下来"的节点。音频/图片/视频都要认，别只认图片。"""
    cls = _class_type(node)
    if cls in _VIDEO_OUTPUT_TYPES or cls in _IMAGE_OUTPUT_TYPES:
        return True
    if cls in _AUDIO_OUTPUT_TYPES:
        return True
    low = cls.lower()
    # 各种带 Save 的自定义节点（SaveAudioMP3 / SaveSVD / SaveAnimatedPNG…）
    return low.startswith("save") and "preview" not in low


def _check_executable(workflow: Dict[str, Any]) -> Tuple[List[str], List[str]]:
    """
    能不能真提交给 ComfyUI 跑。

    返回 (阻断原因, 告警)。

    踩过的最坑的一种坏数据：工作流被导出成"位置数组"格式，连线全丢了，
    节点还在、参数还在，但 ComfyUI 收到的是一个个孤岛，必然报缺输入。
    这种模板以前在列表里和好模板长得一模一样，用户点了只会失败。

    注意：悬空引用只算告警不算阻断——执行器提交前会把这些输入清掉，
    真正致命的是采样器整张图没连上，或者压根没有保存节点。
    """
    problems: List[str] = []
    warnings: List[str] = []

    for nid, node in _iter_nodes(workflow):
        inputs = _inputs(node)
        for key, raw in inputs.items():
            target = _link_target(raw)
            if target and target not in workflow:
                warnings.append(f"节点 {nid}({_class_type(node)}) 的 {key} 指向不存在的节点 {target}")

    samplers = [(nid, node) for nid, node in _iter_nodes(workflow) if _is_sampler(node)]
    for nid, node in samplers:
        has_link = any(_link_target(raw) for raw in _inputs(node).values())
        if not has_link:
            problems.append(f"采样器 {nid}({_class_type(node)}) 没有任何连线，工作流导出时丢了图")

    has_output = any(_is_output_node(node) for _nid, node in _iter_nodes(workflow))
    if not has_output:
        problems.append("没有找到保存/输出节点（SaveImage / SaveVideo / SaveAudio 等）")

    return problems, warnings


def _detect_outputs(workflow: Dict[str, Any]) -> Tuple[List[Dict[str, Any]], Optional[Dict[str, Any]]]:
    """返回 (输出项列表, output_mapping)"""
    found: List[Dict[str, Any]] = []
    for nid, node in sorted(_iter_nodes(workflow), key=lambda item: _numeric_id(item[0])):
        cls = _class_type(node)
        if cls in _VIDEO_OUTPUT_TYPES:
            found.append({"type": "video", "node": nid, "class_type": cls, "priority": 0})
        elif cls in _IMAGE_OUTPUT_TYPES:
            found.append({"type": "image", "node": nid, "class_type": cls, "priority": 1})
        elif cls in _AUDIO_OUTPUT_TYPES or (cls.lower().startswith("save") and "preview" not in cls.lower()):
            found.append({"type": "audio", "node": nid, "class_type": cls, "priority": 2})

    if not found:
        return [], None

    found.sort(key=lambda item: (item["priority"], _numeric_id(item["node"])))
    primary = found[0]
    output_mapping = {"type": primary["type"], "match": {"type": primary["class_type"]}}
    return found, output_mapping


def _collect_requirements(workflow: Dict[str, Any]) -> Dict[str, List[str]]:
    models: List[str] = []
    nodes: List[str] = []
    for _nid, node in _iter_nodes(workflow):
        cls = _class_type(node)
        if cls and cls not in nodes:
            nodes.append(cls)
        for key, raw in _inputs(node).items():
            if not isinstance(raw, str):
                continue
            if not _MODEL_FILE_RE.match(raw.strip()):
                continue
            if key.endswith(_MODEL_FIELD_SUFFIXES) or "name" in key:
                if raw not in models:
                    models.append(raw)
    return {"models": sorted(models), "nodes": sorted(nodes)}


def _guess_model_id(models: List[str]) -> str:
    haystack = " ".join(models).lower()
    for keyword, model_id in _MODEL_KEYWORDS:
        if keyword in haystack:
            return model_id
    return "custom"


def _guess_purpose(category: str, name: str, tags: Optional[List[str]] = None) -> str:
    blob = f"{category} {name} {' '.join(tags or [])}".lower()
    for label, keywords in _PURPOSE_KEYWORDS:
        if any(keyword.lower() in blob for keyword in keywords):
            return label
    return "基础生成"


# --------------------------------------------------------------------------
# 档位判定
# --------------------------------------------------------------------------

def decide_tier(cost: Dict[str, Any]) -> Tuple[str, List[str], str]:
    """
    按可数的成本指标定档，不猜文件名。
    返回 (tier, tier_reason, tier_confidence)
    """
    steps = cost.get("steps")
    total_steps = cost.get("total_steps") or steps
    sampler_count = cost.get("sampler_count") or 1
    has_upscale = bool(cost.get("has_upscale"))
    pixels = cost.get("pixels")
    frames = cost.get("frames")
    lora_count = cost.get("lora_count") or 0

    reasons: List[str] = []

    # 二次采样只有在两次都认真采样时才算"重"：4+4 步的两段式仍然很快
    second_pass_heavy = sampler_count >= 2 and (total_steps or 0) >= 20
    if second_pass_heavy:
        reasons.append(f"二次采样（{sampler_count} 个采样器，合计 {int(total_steps or 0)} 步）")
    if has_upscale:
        reasons.append("含放大/超分环节")
    if (total_steps or 0) > 20:
        reasons.append(f"总步数 {int(total_steps)} 偏多")
    if pixels and pixels >= 1920 * 1080:
        reasons.append(f"分辨率 {(cost.get('width') or 0)}x{(cost.get('height') or 0)} ≥ 1080p")
    if lora_count >= 4:
        reasons.append(f"叠加 {lora_count} 个 LoRA")
    if frames and frames >= 300:
        reasons.append(f"帧数 {frames} 偏长")

    if reasons:
        return "high_quality", reasons, "high"

    fast_reasons: List[str] = []
    fast_ok = True
    if not total_steps:
        fast_ok = False
    elif total_steps <= 6 and sampler_count <= 1:
        fast_reasons.append(f"总步数 {int(total_steps)} ≤ 6")
    else:
        fast_ok = False
    if pixels is None:
        fast_ok = False
    elif pixels <= 1_100_000:
        fast_reasons.append(f"分辨率 {(cost.get('width') or 0)}x{(cost.get('height') or 0)} ≤ 1.1MP")
    else:
        # 1080p 起步的不判快，后面标准档会接住
        fast_ok = False
    if frames is not None:
        if frames <= 160:
            fast_reasons.append(f"帧数 {frames} ≤ 160")
        else:
            fast_ok = False
    if lora_count > 1:
        fast_ok = False

    if fast_ok:
        return "fast", fast_reasons, "medium"

    standard_reasons = []
    if steps is not None:
        standard_reasons.append(f"步数 {steps}")
    if pixels:
        standard_reasons.append(f"分辨率 {(cost.get('width') or 0)}x{(cost.get('height') or 0)}")
    if not standard_reasons:
        standard_reasons.append("成本指标不全，按默认档处理")
    return "standard", standard_reasons, "low" if steps is None else "medium"


def _cost_score(cost: Dict[str, Any]) -> int:
    """0-100 的成本评分，用于同一档位内排序（越小越轻）"""
    score = 0.0
    steps = cost.get("total_steps") or cost.get("steps") or 0
    score += min(steps, 30) / 30 * 35
    if cost.get("two_pass"):
        score += 18
    if cost.get("has_upscale"):
        score += 12
    pixels = cost.get("pixels") or 0
    if pixels:
        score += min(pixels / (1280 * 720), 1.5) * 20
    score += min(cost.get("lora_count") or 0, 5) * 3
    frames = cost.get("frames") or 0
    if frames:
        score += min(frames / 300, 1.0) * 10
    return int(round(min(score, 100)))


# --------------------------------------------------------------------------
# 对外入口
# --------------------------------------------------------------------------

def _normalize_workflow(raw: Any) -> Tuple[Dict[str, Any], List[str]]:
    """接受 UI 格式或 API 格式，统一成 API 格式，返回 (workflow, warnings)"""
    warnings: List[str] = []
    if not isinstance(raw, dict) or not raw:
        return {}, ["工作流为空或格式不对"]

    # 模板包装格式 {workflow: {...}}
    if isinstance(raw.get("workflow"), dict) and not raw.get("nodes"):
        raw = raw["workflow"]

    if "nodes" in raw and isinstance(raw["nodes"], list):
        try:
            from workflow_engine.ui_to_api import convert_ui_to_api
        except Exception as exc:  # pragma: no cover - 仅在极端环境触发
            return {}, [f"UI 格式转换器不可用: {exc}"]
        result = convert_ui_to_api(raw)
        warnings.extend(result.warnings or [])
        api = result.workflow
    else:
        api = {str(k): v for k, v in raw.items() if isinstance(v, dict) and v.get("class_type")}

    if not api:
        return {}, ["既不是 UI 格式也不是 API 格式"]

    # 位置式控件（老导出的 _widgets_values / 数组 inputs）先归位，
    # 否则参数读不到、提交也会缺项
    try:
        from workflow_engine.widget_normalizer import normalize as normalize_widgets
        api, widget_warnings, _count = normalize_widgets(api)
        warnings.extend(widget_warnings)
    except Exception as exc:  # pragma: no cover
        warnings.append(f"控件归位失败: {exc}")
    return api, warnings


def _mapping_from_entry(item: Dict[str, Any]) -> Dict[str, Any]:
    target = item.get("target") or {}
    mapping: Dict[str, Any] = {
        "match": {"node": target.get("node")},
        "field": target.get("field"),
    }
    if item.get("mapping_type") == MAPPING_TYPE_IMAGE:
        mapping["apply"] = "set_image"
    return mapping


def analyze(raw_workflow: Any, template: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """
    分析一份工作流，产出契约。

    template 传了的话，已有的 param_mapping / output_mapping 视为"已声明"，
    优先级高于推断结果（人工/历史标注不被覆盖）。
    """
    workflow, warnings = _normalize_workflow(raw_workflow)
    if not workflow:
        return {
            "schema_version": SCHEMA_VERSION,
            "ok": False,
            "executable": False,
            "blocked_reason": warnings,
            "warnings": warnings,
            "inputs": [],
            "outputs": [],
            "requirements": {"models": [], "nodes": []},
            "cost": {},
            "tier": "standard",
            "tier_reason": ["无法解析工作流，按默认档"],
            "tier_confidence": "low",
            "needs_review": warnings,
        }

    template = template or {}
    declared_mapping: Dict[str, Any] = template.get("param_mapping") or {}
    declared_output = template.get("output_mapping") or None

    positive, negative = _detect_prompt(workflow)
    media_items = _detect_media(workflow)
    cost_part, sampling_items = _detect_sampling(workflow)
    outputs, inferred_output_mapping = _detect_outputs(workflow)
    requirements = _collect_requirements(workflow)

    inputs: List[Dict[str, Any]] = []
    for item in [positive, negative] + sampling_items + media_items:
        if not item or not item.get("target"):
            continue
        name = item["name"]
        if name in declared_mapping:
            target = declared_mapping[name]
            item = dict(item)
            if isinstance(target, dict):
                match = target.get("match") or {}
                item.update({
                    "source": "declared",
                    "confidence": 1.0,
                    "needs_confirm": False,
                    "target": {
                        "node": match.get("node") or match.get("node_id"),
                        "field": target.get("field"),
                    },
                    "note": "模板内已声明",
                })
            else:
                # 老模板里有少量 param_mapping 写成了字符串路径，保留但不改写
                item.update({
                    "source": "declared",
                    "confidence": 1.0,
                    "needs_confirm": False,
                    "note": "模板内已声明（字符串路径，未解析到节点）",
                })
        inputs.append(item)

    # 已声明但没被推断出来的参数也要保留，否则用户标注会丢
    known = {item["name"] for item in inputs}
    for name, target in declared_mapping.items():
        if name in known:
            continue
        if not isinstance(target, dict):
            entry = _entry(name, TYPE_STRING, None, None, 1.0,
                           note="模板内已声明（字符串路径，未解析到节点）", source="declared")
            entry["needs_confirm"] = False
            inputs.append(entry)
            continue
        entry = _entry(name, TYPE_STRING, None, None, 1.0,
                       note="模板内已声明的自定义参数", source="declared")
        entry["target"] = {
            "node": (target.get("match") or {}).get("node") or (target.get("match") or {}).get("node_id"),
            "field": target.get("field"),
        }
        entry["needs_confirm"] = False
        inputs.append(entry)

    param_mapping: Dict[str, Any] = {}
    for item in inputs:
        if not item.get("target") or not item["target"].get("node"):
            continue
        param_mapping[item["name"]] = _mapping_from_entry(item)

    samplers = [(nid, node) for nid, node in _iter_nodes(workflow) if _is_sampler(node)]
    lora_count = sum(1 for _nid, node in _iter_nodes(workflow) if "lora" in _class_type(node).lower())
    has_upscale = any(
        any(keyword in _class_type(node).lower() for keyword in ("upscale", "imagescale", "esrgan"))
        for _nid, node in _iter_nodes(workflow)
    )

    cost = dict(cost_part)
    cost.update({
        "sampler_count": len(samplers),
        "two_pass": len(samplers) >= 2,
        "lora_count": lora_count,
        "has_upscale": has_upscale,
        "node_count": len(workflow),
    })
    if cost.get("width") and cost.get("height"):
        cost["pixels"] = cost["width"] * cost["height"]
        cost["resolution"] = f"{cost['width']}x{cost['height']}"
        cost["megapixels"] = round(cost["pixels"] / 1_000_000, 2)
    cost["lora_count"] = lora_count

    tier, tier_reason, tier_confidence = decide_tier(cost)
    cost["score"] = _cost_score(cost)

    needs_review = [item["name"] for item in inputs if item.get("needs_confirm")]
    if not any(item["name"] == "prompt" for item in inputs):
        needs_review.append("prompt(未找到提示词入口)")
    if not outputs:
        needs_review.append("outputs(未找到保存节点)")

    blocked_reason, link_warnings = _check_executable(workflow)

    return {
        "schema_version": SCHEMA_VERSION,
        "ok": True,
        "executable": not blocked_reason,
        "blocked_reason": blocked_reason,
        "link_warnings": link_warnings,
        "warnings": warnings,
        "inputs": inputs,
        "param_mapping": param_mapping,
        "outputs": outputs,
        "output_mapping": declared_output or inferred_output_mapping,
        "requirements": requirements,
        "cost": cost,
        "tier": tier,
        "tier_reason": tier_reason,
        "tier_confidence": tier_confidence,
        "purpose": _guess_purpose(
            str(template.get("category") or ""),
            str(template.get("name") or ""),
            template.get("tags") or [],
        ),
        "model_id_guess": template.get("model_id") or _guess_model_id(requirements["models"]),
        "needs_review": needs_review,
    }


def build_template(name: str, raw_workflow: Any, source_name: str = "",
                   category: str = "", model_id: Optional[str] = None,
                   description: str = "") -> Dict[str, Any]:
    """把一份未知工作流组装成可直接入库的模板（含契约）"""
    contract = analyze(raw_workflow)
    template: Dict[str, Any] = {
        "name": name or source_name or "未命名工作流",
        "description": description or "由通用解析层自动生成，待确认项见 contract.needs_review",
        "model_id": model_id or contract.get("model_id_guess") or "custom",
        "category": category or "导入工作流",
        "tags": ["自动解析"],
        "version": "1.0.0",
        "workflow": _normalize_workflow(raw_workflow)[0],
        "param_mapping": contract.get("param_mapping") or {},
        "output_mapping": contract.get("output_mapping") or {},
        "required_models": (contract.get("requirements") or {}).get("models", []),
        "contract": contract,
        "tier": contract.get("tier", "standard"),
        "tier_reason": contract.get("tier_reason", []),
        "tier_source": "auto",
        "purpose": contract.get("purpose", "基础生成"),
        "source_file": source_name,
        "notes": "导入时自动解析，needs_review 里的项目建议人工确认一次",
    }
    return template
