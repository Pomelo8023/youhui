# -*- coding: utf-8 -*-
"""工作流嫁接层（归一化 + 按名称分类）

职责：
1. 识别上游文件格式：柚绘模板 / ComfyUI API 工作流 / ComfyUI UI 工作流；
2. 统一归一化成柚绘模板（API 格式 workflow + 契约 + 参数映射）；
3. 按「名称 + 路径 + 节点/模型线索」自动分类：
   - 模型族：minimax-h3-local / minimax-image / qwen-image / flux2 ...
   - 任务类型：t2i / edit / t2v / i2v / ref2v / upscale ...
4. 生成安全的落盘 ID（绝不接受 ../ 或绝对路径），供更新器原子替换。
"""

from __future__ import annotations

import copy
import re
import unicodedata
from pathlib import PurePosixPath
from typing import Any, Dict, Iterable, List, Optional, Tuple

from core.workflow_contract import analyze, build_template

try:  # 复用体检里的模型文件名收集（API 节点 -> 模型类别/文件名）
    from core.diagnostics import _collect_models
except Exception:  # pragma: no cover - 极端环境下仍能归一化，只是不产出模型清单
    _collect_models = None  # type: ignore[assignment]


CATEGORY_LABELS: Dict[str, str] = {
    "t2i": "文生图",
    "i2i": "图生图",
    "edit": "图片编辑",
    "inpaint": "局部重绘",
    "outpaint": "扩图",
    "upscale": "放大修复",
    "control": "控制生图",
    "style": "风格迁移 / 转绘",
    "view": "多视角",
    "faceswap": "换脸",
    "layer": "图层拆解",
    "panorama": "全景",
    "t2v": "文生视频",
    "i2v": "图生视频",
    "ref2v": "参考生视频",
    "fl2v": "首尾帧生视频",
    "t2va": "文生视频（带音频）",
    "longform": "长视频 / 连续叙事",
    "music": "音乐生成",
    "tts": "语音合成",
    "other": "其他",
}

# 旧模板里的中文分类 -> 统一 code（用于展示/筛选，不改写旧模板文件）
CATEGORY_ALIASES: Dict[str, str] = {
    "文生图": "t2i",
    "图生图": "i2i",
    "图片编辑": "edit",
    "局部重绘": "inpaint",
    "扩图": "outpaint",
    "放大": "upscale",
    "放大修复": "upscale",
    "控制生图": "control",
    "风格": "style",
    "多视角": "view",
    "换脸": "faceswap",
    "拆层": "layer",
    "图层拆解": "layer",
    "全景": "panorama",
    "文生视频": "t2v",
    "图生视频": "i2v",
    "参考生视频": "ref2v",
    "参考图生视频": "ref2v",
    "尾帧生视频": "fl2v",
    "首尾帧生视频": "fl2v",
    "文生视频（带音频）": "t2va",
    "音乐": "music",
    "音乐生成": "music",
    "语音合成": "tts",
}

MODEL_FAMILY_LABELS: Dict[str, str] = {
    "minimax-h3-local": "MiniMax H3（视频）",
    "minimax-image": "MiniMax H3 Image",
    "qwen-image": "Qwen-Image",
    "flux2": "FLUX.2",
    "flux3": "FLUX.3",
    "z-image": "Z-Image",
    "moss-image": "Moss-Image",
    "krea2": "Krea 2",
    "boogu": "Boogu-Image",
    "anima": "Anima",
    "sd3.5": "SD 3.5",
    "minimax-music": "MiniMax Music",
    "yue2": "YuE2",
    "cosyvoice": "CosyVoice",
    "cogvideox": "CogVideoX",
    "hunyuan-video": "HunyuanVideo",
    "ltx": "LTX",
    "wan2.2": "Wan 2.2",
    "scail2": "SCAIL2",
    "animatediff-lightning": "AnimateDiff Lightning",
    "relayvsr": "RelayVSR",
    "seethrough": "SeeThrough",
    "infinitetalk": "InfiniteTalk",
    "custom": "通用 / 自定义",
    "unknown": "未知",
}

MODEL_ALIASES: Dict[str, str] = {
    "minimax-h3": "minimax-h3-local",
    "minimax_h3": "minimax-h3-local",
    "minimaxh3": "minimax-h3-local",
    "h3": "minimax-h3-local",
    "h3-image": "minimax-image",
    "minimax-h3-image": "minimax-image",
    "minimax_h3_image": "minimax-image",
    "qwen_image": "qwen-image",
    "qwen-image-2.1": "qwen-image",
    "qwen-image-2511": "qwen-image",
    "qwen-image-2512": "qwen-image",
    "z_image": "z-image",
    "wan2.2": "wan2.2",
    "wan-2.2": "wan2.2",
    "sd3.5": "sd3.5",
    "sd-3.5": "sd3.5",
}

# (正则, 分类 code, 置信度, 说明) —— 顺序即优先级：先具体任务，后通用生成
_CATEGORY_RULES: List[Tuple[re.Pattern, str, float, str]] = [
    (re.compile(r"(?i)(text[-_ ]?to[-_ ]?music|musicgen|歌曲|音乐|singing|song|suno|yue2|minimax[-_ ]?music)"), "music", 0.95, "名称含音乐关键词"),
    (re.compile(r"(?i)(\btts\b|text[-_ ]?to[-_ ]?speech|语音合成|配音|cosyvoice|speech)"), "tts", 0.95, "名称含语音关键词"),
    (re.compile(r"(?i)(seethrough|layer[-_ ]?decomp|拆解|拆层|图层分离)"), "layer", 0.95, "名称含拆层关键词"),
    (re.compile(r"(?i)(face[-_ ]?swap|faceswap|reface|换脸|人脸替换|角色替换)"), "faceswap", 0.95, "名称含换脸关键词"),
    (re.compile(r"(?i)(inpaint|in[-_ ]?paint|局部重绘|重绘|修复手部|修脸|擦除|remove[-_ ]?background|移除背景)"), "inpaint", 0.9, "名称含重绘/修复关键词"),
    (re.compile(r"(?i)(outpaint|out[-_ ]?paint|扩图|图片扩展|图像扩展|image[-_ ]?expand|\bexpand\b)"), "outpaint", 0.9, "名称含扩图关键词"),
    (re.compile(r"(?i)(upscal|放大|超分|sharpen|hr[-_ ]?fix|high[-_ ]?res|temporal[-_ ]?latent|高清修复|画质增强)"), "upscale", 0.9, "名称含放大/修复关键词"),
    (re.compile(r"(?i)(风格迁移|风格转换|转绘|style[-_ ]?transfer|styliz|ip[-_ ]?adapter)"), "style", 0.85, "名称含风格/转绘关键词"),
    (re.compile(r"(?i)(多视角|多角度|视角生成|\bviews?\b|turn[-_ ]?around|turntable)"), "view", 0.85, "名称含视角关键词"),
    (re.compile(r"(?i)(controlnet|控制生图|控制图|姿态控制|pose[-_ ]?control|canny|depth[-_ ]?control)"), "control", 0.85, "名称含控制生图关键词"),
    (re.compile(r"(?i)(long[-_ ]?form|longform|chained[-_ ]?shots|长视频|连续叙事|多镜头)"), "longform", 0.9, "名称含长视频/连续叙事关键词"),
    (re.compile(r"(?i)(ref2v|ref2va|r2v|reference[-_ ]?to[-_ ]?video|参考生视频|参考图生视频|参考视频)"), "ref2v", 0.95, "名称含参考生视频关键词"),
    (re.compile(r"(?i)(flf2v|fl2v|fl2va|first[-_ ]?last[-_ ]?frame|首尾帧|尾帧生视频|首尾帧生视频)"), "fl2v", 0.95, "名称含首尾帧关键词"),
    (re.compile(r"(?i)(i2v|i2va|img2vid|image[-_ ]?to[-_ ]?video|图生视频|图片生成视频)"), "i2v", 0.95, "名称含图生视频关键词"),
    (re.compile(r"(?i)(t2va|text[-_ ]?to[-_ ]?video.*audio|文生视频.*音频|带音频)"), "t2va", 0.9, "名称含带音频文生视频关键词"),
    (re.compile(r"(?i)(t2v|txt2vid|text[-_ ]?to[-_ ]?video|文生视频|文字生成视频)"), "t2v", 0.95, "名称含文生视频关键词"),
    (re.compile(r"(?i)(i2i|img2img|image[-_ ]?to[-_ ]?image|图生图)"), "i2i", 0.9, "名称含图生图关键词"),
    (re.compile(r"(?i)(image[-_ ]?edit|image[-_ ]?editing|\bedit\b|编辑|改图|修图|换装|换背景|局部编辑)"), "edit", 0.9, "名称含图片编辑关键词"),
    (re.compile(r"(?i)(t2i|txt2img|text[-_ ]?to[-_ ]?image|文生图|文字生成图片|海报|封面)"), "t2i", 0.95, "名称含文生图关键词"),
]

_MODEL_RULES: List[Tuple[re.Pattern, str]] = [
    # 先判断 H3 图像模型，避免被 H3 视频规则吞掉；
    # 但 "MiniMax H3 Image to Video" 是视频工作流，不能因出现 Image 就归到图像模型
    (re.compile(r"(?i)(minimax[-_ ]?h3[-_ ]?image|minimax[-_ ]?image|h3[-_ ]?image|h3_image)(?!\s*(?:to|-)\s*video)"), "minimax-image"),
    (re.compile(r"(?i)(minimax[-_ ]?h3|minimaxh3|minimax_h3|h3[_-]?(t2v|i2v|r2v|t2va|ref2v|fl2v))"), "minimax-h3-local"),
    (re.compile(r"(?i)(qwen[-_ ]?image|qwen[-_ ]?2\.1|qwen[-_ ]?2511|qwen[-_ ]?2512|qwen[-_ ]?image[-_ ]?2)"), "qwen-image"),
    (re.compile(r"(?i)(flux[-_ ]?2|flux2|flux[-_ ]?klein)"), "flux2"),
    (re.compile(r"(?i)(flux[-_ ]?3|flux3)"), "flux3"),
    (re.compile(r"(?i)(z[-_ ]?image|zimage)"), "z-image"),
    (re.compile(r"(?i)(moss[-_ ]?image|moss[-_ ]?sft|moss)"), "moss-image"),
    (re.compile(r"(?i)(krea[-_ ]?2|krea2)"), "krea2"),
    (re.compile(r"(?i)(boogu[-_ ]?image|boogu)"), "boogu"),
    (re.compile(r"(?i)(\banima\b|anima[-_ ]?(t2i|inpaint))"), "anima"),
    (re.compile(r"(?i)(sd[-_ ]?3\.5|sd3\.5)"), "sd3.5"),
    (re.compile(r"(?i)(minimax[-_ ]?music)"), "minimax-music"),
    (re.compile(r"(?i)(\byue2\b|yue[-_ ]?2)"), "yue2"),
    (re.compile(r"(?i)(cosyvoice)"), "cosyvoice"),
    (re.compile(r"(?i)(cogvideo[-_ ]?x|cogvideox)"), "cogvideox"),
    (re.compile(r"(?i)(hunyuan[-_ ]?video|hunyuan[-_ ]?dit|hunyuan)"), "hunyuan-video"),
    (re.compile(r"(?i)(\bltx\b|ltx[-_ ]?video)"), "ltx"),
    (re.compile(r"(?i)(wan[-_ ]?2\.2|wan2\.2)"), "wan2.2"),
    (re.compile(r"(?i)(animatediff)"), "animatediff-lightning"),
    (re.compile(r"(?i)(relayvsr)"), "relayvsr"),
    (re.compile(r"(?i)(seethrough)"), "seethrough"),
]

_TARGET_SEGMENT_RE = re.compile(r"^[\w\u4e00-\u9fa5.-]+$", re.UNICODE)


class AdapterError(ValueError):
    """嫁接层无法归一化/分类时抛出，由更新器记为失败项，不覆盖旧文件。"""


def is_safe_template_path(value: str) -> bool:
    """校验模板 ID / 相对路径，禁止路径穿越、盘符、隐藏文件。"""
    text = str(value or "").strip().replace("\\", "/")
    if not text or text.startswith("/") or len(text) > 180:
        return False
    if ":" in text or "\x00" in text:
        return False
    parts = text.split("/")
    if len(parts) > 8:
        return False
    for part in parts:
        if not part or part in (".", "..") or part.startswith("."):
            return False
        if not _TARGET_SEGMENT_RE.match(part):
            return False
    return True


def slugify(value: Any, fallback: str = "workflow", max_len: int = 48) -> str:
    text = unicodedata.normalize("NFKC", str(value or "")).strip().lower()
    text = re.sub(r"[^a-z0-9\u4e00-\u9fa5]+", "-", text).strip("-")
    if len(text) > max_len:
        text = text[:max_len].rstrip("-")
    return text or fallback


def humanize_name(value: Any) -> str:
    """把文件名/ID 转成可读名称（不覆盖上游已有的正式标题）。"""
    raw = str(value or "").strip()
    if not raw:
        return "未命名工作流"
    stem = PurePosixPath(raw.replace("\\", "/")).stem
    text = re.sub(r"[_\-]+", " ", stem)
    text = re.sub(r"\s+", " ", text).strip()
    if not text:
        return "未命名工作流"
    # 纯英文统一成标题格式；含中文保持原样
    if not re.search(r"[\u4e00-\u9fa5]", text):
        little = {"to", "of", "and", "the", "for", "in", "with", "a", "an", "on"}
        words = []
        for idx, word in enumerate(text.split(" ")):
            low = word.lower()
            if idx > 0 and low in little:
                words.append(low)
            elif word.isupper() and len(word) <= 5:
                words.append(word)
            else:
                words.append(low.capitalize() if low not in ("gguf", "lora", "vae", "h3") else low.upper())
        text = " ".join(words)
    return text


def detect_format(raw: Any, declared: Optional[str] = None) -> str:
    """判断下载内容格式：youhui-template / comfyui-workflow。"""
    declared = str(declared or "").strip().lower()
    if declared in ("youhui-template", "template"):
        return "youhui-template"
    if declared in ("comfyui-workflow", "workflow", "comfyui"):
        return "comfyui-workflow"
    if isinstance(raw, dict):
        wf = raw.get("workflow")
        if isinstance(wf, dict) and wf:
            return "youhui-template"
        if isinstance(raw.get("nodes"), list):
            return "comfyui-workflow"
        if raw and all(isinstance(v, dict) and v.get("class_type") for v in raw.values()):
            return "comfyui-workflow"
    return "comfyui-workflow"


def _hint_to_category(hint: Any) -> Optional[str]:
    text = str(hint or "").strip().lower()
    if not text:
        return None
    if text in CATEGORY_LABELS:
        return text
    if hint in CATEGORY_ALIASES:
        return CATEGORY_ALIASES[str(hint).strip()]
    return CATEGORY_ALIASES.get(text)


def normalize_category(category: Any) -> str:
    text = str(category or "").strip()
    if not text:
        return "other"
    if text in CATEGORY_LABELS:
        return text
    if text in CATEGORY_ALIASES:
        return CATEGORY_ALIASES[text]
    if text.lower() in CATEGORY_LABELS:
        return text.lower()
    return "other"


def classify_category(
    name: str = "",
    path_text: str = "",
    category_hint: Optional[str] = None,
    tags: Optional[Iterable[str]] = None,
) -> Dict[str, Any]:
    """按名称/路径对工作流分类。显式 category_hint 优先，其余按关键词顺序匹配。"""
    hint = _hint_to_category(category_hint)
    if hint:
        return {
            "category": hint,
            "label": CATEGORY_LABELS.get(hint, hint),
            "confidence": 1.0,
            "reason": "清单显式分类",
        }
    haystacks: List[Tuple[str, str]] = [
        ("名称", str(name or "")),
        ("路径", str(path_text or "").replace("\\", "/")),
        ("标签", " ".join(str(t) for t in (tags or []))),
    ]
    for source_label, text in haystacks:
        if not text:
            continue
        for pattern, code, confidence, reason in _CATEGORY_RULES:
            m = pattern.search(text)
            if m:
                return {
                    "category": code,
                    "label": CATEGORY_LABELS.get(code, code),
                    "confidence": confidence,
                    "reason": f"{source_label}命中「{m.group(0)}」({reason})",
                }
    return {
        "category": "other",
        "label": CATEGORY_LABELS["other"],
        "confidence": 0.3,
        "reason": "名称与路径没有命中分类关键词，归入其他",
    }


def classify_model_family(
    name: str = "",
    path_text: str = "",
    model_hint: Optional[str] = None,
    contract: Optional[Dict[str, Any]] = None,
    workflow: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """按提示、名称/路径、契约/节点模型文件名推断模型族。"""
    hint = str(model_hint or "").strip().lower()
    if hint:
        mapped = MODEL_ALIASES.get(hint, MODEL_ALIASES.get(hint.replace("_", "-"), hint))
        if mapped:
            return {"model_id": mapped, "label": MODEL_FAMILY_LABELS.get(mapped, mapped), "confidence": 1.0, "reason": "清单显式模型"}

    # 名称/路径优先：社区作者命名通常带模型名，比节点猜测准（H3 Image / H3 Video 要分开）
    for source_label, text in (("名称", name), ("路径", str(path_text or "").replace("\\", "/"))):
        if not text:
            continue
        # "MiniMax H3 Image to Video" / i2v 属于 H3 视频模型，而不是 H3 Image 图像模型
        if re.search(r"(?i)minimax[-_ ]?h3", text) and re.search(r"(?i)(image[-_ ]?to[-_ ]?video|\bi2v\b|图生视频)", text):
            return {
                "model_id": "minimax-h3-local",
                "label": MODEL_FAMILY_LABELS["minimax-h3-local"],
                "confidence": 0.95,
                "reason": f"{source_label}命中 H3 图生视频关键词",
            }
        for pattern, model_id in _MODEL_RULES:
            m = pattern.search(text)
            if m:
                return {
                    "model_id": model_id,
                    "label": MODEL_FAMILY_LABELS.get(model_id, model_id),
                    "confidence": 0.92,
                    "reason": f"{source_label}命中「{m.group(0)}」",
                }

    # 工作流里加载的模型文件名（兼容作者偷懒没在标题写模型）
    try:
        nodes = [(k, v) for k, v in (workflow or {}).items() if isinstance(v, dict) and v.get("class_type")]
        model_names: List[str] = []
        for _nid, node in nodes:
            inputs = node.get("inputs") or {}
            if isinstance(inputs, dict):
                for key, value in inputs.items():
                    if key in ("ckpt_name", "unet_name", "model_name", "clip_name", "vae_name", "lora_name") and isinstance(value, str):
                        model_names.append(value)
        if model_names:
            joined = " ".join(model_names)
            for pattern, model_id in _MODEL_RULES:
                m = pattern.search(joined)
                if m:
                    return {
                        "model_id": model_id,
                        "label": MODEL_FAMILY_LABELS.get(model_id, model_id),
                        "confidence": 0.85,
                        "reason": f"模型文件名命中「{m.group(0)}」",
                    }
    except Exception:  # noqa: BLE001
        pass

    guess = str((contract or {}).get("model_id_guess") or "").strip().lower()
    if guess and guess not in ("custom", "unknown"):
        mapped = MODEL_ALIASES.get(guess, guess)
        if mapped in MODEL_FAMILY_LABELS:
            return {
                "model_id": mapped,
                "label": MODEL_FAMILY_LABELS.get(mapped, mapped),
                "confidence": 0.75,
                "reason": "合同分析推断",
            }
    return {"model_id": "custom", "label": MODEL_FAMILY_LABELS["custom"], "confidence": 0.3, "reason": "未识别到具体模型族，归入通用/自定义"}


def _required_models_from_workflow(workflow: Dict[str, Any], raw: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
    """把工作流里的模型加载节点整理成柚绘模板的 required_models 结构。

    除节点 inputs 外，还从原始 UI 的 widgets_values 里捞一遍模型文件名，
    避免自定义节点没进控件映射表时漏掉权重依赖。
    """
    out: List[Dict[str, Any]] = []
    seen: set = set()

    def _add(category: str, filename: str) -> None:
        fname = str(filename or "").strip()
        key = fname.replace("\\", "/").split("/")[-1].lower()
        if not fname or key in seen:
            return
        seen.add(key)
        out.append({
            "name": fname,
            "filename": fname,
            "path": f"{category}/{fname}" if category else fname,
            "comfyui_dir": category,
            "directory": f"models/{category}" if category else "models",
            "type": category or "model",
            "required": True,
        })

    if isinstance(workflow, dict) and _collect_models is not None:
        nodes = [(str(k), v) for k, v in workflow.items() if isinstance(v, dict) and v.get("class_type")]
        if nodes:
            try:
                grouped = _collect_models(nodes)
            except Exception:  # noqa: BLE001
                grouped = {}
            for category, names in (grouped or {}).items():
                for filename in names or []:
                    _add(str(category or ""), str(filename))

    # 兜底：原始 UI 里 widgets_values 带模型扩展名的字符串
    if isinstance(raw, dict):
        model_exts = (".safetensors", ".gguf", ".ckpt", ".pt", ".pth", ".bin", ".onnx")
        for node in raw.get("nodes") or []:
            if not isinstance(node, dict):
                continue
            widget_values = node.get("widgets_values")
            if isinstance(widget_values, list):
                for value in widget_values:
                    if isinstance(value, str) and value.lower().endswith(model_exts):
                        _add("", value)
    return out


def build_community_target_id(entry: Dict[str, Any], classification: Dict[str, Any]) -> str:
    author_slug = entry.get("author_slug") or slugify(entry.get("author") or "community", "community")
    model_id = classification.get("model_id") or "custom"
    category = classification.get("category") or "other"
    slug = entry.get("slug") or slugify(entry.get("name") or entry.get("repo_path") or "workflow", "workflow")
    return f"community/{author_slug}/{model_id}/{category}/{slug}"


def _normalize_template_source(raw: Dict[str, Any], entry: Dict[str, Any]) -> Dict[str, Any]:
    """柚绘模板格式的归一化：保留上游字段，仅补齐标准元数据并刷新契约。"""
    template = copy.deepcopy(raw)
    if not isinstance(template.get("workflow"), dict) or not template["workflow"]:
        raise AdapterError("模板缺少有效的 workflow 字段")
    workflow = template["workflow"]
    # 有些作者导出成 {workflow: {nodes:[...]}} 包装的 UI 格式，统一转 API
    if isinstance(workflow.get("nodes"), list):
        from core.workflow_contract import _normalize_workflow  # type: ignore[attr-defined]
        workflow, _warnings = _normalize_workflow(workflow)
        template["workflow"] = workflow
    contract = analyze(workflow, template)
    template["contract"] = contract
    template["executable"] = bool(contract.get("executable"))
    template["blocked_reason"] = (contract.get("blocked_reason") or [])[:8]
    template.setdefault("name", entry.get("name") or humanize_name(entry.get("repo_path") or entry.get("id")))
    template.setdefault("description", entry.get("description") or "")
    template.setdefault("version", str(entry.get("version") or "1.0.0"))
    template.setdefault("param_mapping", contract.get("param_mapping") or {})
    template.setdefault("output_mapping", contract.get("output_mapping") or {})
    if not template.get("required_models"):
        template["required_models"] = _required_models_from_workflow(workflow, raw)
    template.setdefault("tier", contract.get("tier", "standard"))
    template.setdefault("tier_source", "auto")
    template.setdefault("tier_reason", contract.get("tier_reason") or [])
    template.setdefault("purpose", contract.get("purpose", "基础生成"))
    raw_cat = str(template.get("category") or "").strip()
    if raw_cat:
        # 旧模板里有 expand / 短剧标准 / video 等自定义分类，保留原值，只统一中文别名
        template["category"] = CATEGORY_ALIASES.get(raw_cat, raw_cat)
    else:
        template["category"] = normalize_category(entry.get("category"))
    template["category_label"] = CATEGORY_LABELS.get(template["category"], template["category"])
    return template


def _fallback_category_from_contract(contract: Dict[str, Any], workflow: Dict[str, Any]) -> Optional[str]:
    """名称/路径/清单都没给分类时的兜底：按输出类型 + 是否含图片/视频输入推断。"""
    output_type = str(((contract or {}).get("output_mapping") or {}).get("type") or "").strip().lower()
    class_names = [str(v.get("class_type") or "") for v in (workflow or {}).values() if isinstance(v, dict)]
    has_image_input = any("LoadImage" in c or "LoadVideo" in c or "VHS_LoadVideo" in c for c in class_names)
    if output_type == "video":
        return "i2v" if has_image_input else "t2v"
    if output_type == "image":
        return "edit" if has_image_input else "t2i"
    if output_type == "audio":
        return "music"
    return None


def _ensure_prompt_mapping(template: Dict[str, Any]) -> None:
    """契约没识别出提示词入口时，从文本编码节点里补一个 prompt 映射。

    社区作者常用自定义编码节点（如 TextEncodeQwenImage21），
    节点 inputs.prompt / inputs.text 就是提示词，不补的话生成时改不到正文。
    """
    mapping = template.get("param_mapping")
    if not isinstance(mapping, dict):
        mapping = {}
        template["param_mapping"] = mapping
    if mapping.get("prompt"):
        return
    workflow = template.get("workflow") or {}
    for node_id, node in workflow.items():
        if not isinstance(node, dict):
            continue
        cls = str(node.get("class_type") or "")
        low = cls.lower()
        if "textencode" not in low and "prompt" not in low and "text" not in low:
            continue
        inputs = node.get("inputs") or {}
        for field in ("prompt", "text", "positive_prompt"):
            value = inputs.get(field)
            if isinstance(value, str) and value.strip():
                mapping["prompt"] = {"match": {"node": str(node_id)}, "field": f"inputs.{field}"}
                return


def normalize_template(raw: Dict[str, Any], entry: Dict[str, Any]) -> Dict[str, Any]:
    """嫁接层主入口：把任意上游文件归一化成可入库的柚绘模板。"""
    if not isinstance(raw, dict):
        raise AdapterError("上游文件不是 JSON 对象")
    declared_format = detect_format(raw, entry.get("format"))
    source_name = entry.get("name") or humanize_name(entry.get("repo_path") or entry.get("id") or "workflow")
    path_text = " ".join(
        str(entry.get(k) or "")
        for k in ("repo_path", "upstream_path", "id")
    )

    if declared_format == "youhui-template":
        template = _normalize_template_source(raw, entry)
        classification = classify_category(
            name=str(template.get("name") or source_name),
            path_text=path_text,
            category_hint=entry.get("category") or template.get("category"),
            tags=template.get("tags"),
        )
        model_cls = classify_model_family(
            name=str(template.get("name") or source_name),
            path_text=path_text,
            model_hint=entry.get("model_id") or template.get("model_id"),
            contract=template.get("contract"),
            workflow=template.get("workflow"),
        )
        if template.get("category"):
            existing_cat = str(template.get("category")).strip()
            template["category"] = existing_cat if existing_cat not in CATEGORY_LABELS and existing_cat not in CATEGORY_ALIASES else CATEGORY_ALIASES.get(existing_cat, existing_cat)
        else:
            template["category"] = classification["category"]
        template["category_label"] = CATEGORY_LABELS.get(template["category"], template["category"])
        template.setdefault("model_id", model_cls["model_id"])
        template.setdefault("author", entry.get("author") or "")
        template.setdefault("source", entry.get("source") or template.get("source") or "")
        template.setdefault("source_url", entry.get("source_url") or template.get("source_url") or "")
        template.setdefault("license", entry.get("license") or template.get("license") or "")
        template["updatable"] = True
        if not template.get("id"):
            template["id"] = entry.get("id") or ""
        return template

    # 原始 ComfyUI 工作流（UI / API 均可，build_template 内部会转换并归位控件）
    preview = build_template(
        name=source_name,
        raw_workflow=raw,
        source_name=str(entry.get("repo_path") or ""),
        category=entry.get("category") or "",
        model_id=entry.get("model_id") or None,
        description=str(entry.get("description") or ""),
    )
    workflow = preview.get("workflow") or {}
    contract = preview.get("contract") or analyze(workflow)
    classification = classify_category(
        name=source_name,
        path_text=path_text,
        category_hint=entry.get("category"),
        tags=entry.get("tags"),
    )
    category = classification["category"]
    if category == "other":
        inferred = _fallback_category_from_contract(contract, workflow)
        if inferred:
            category = inferred
            classification = {
                "category": inferred,
                "label": CATEGORY_LABELS.get(inferred, inferred),
                "confidence": 0.55,
                "reason": "名称未命中关键词，按输出类型与输入媒体推断",
            }
    model_cls = classify_model_family(
        name=source_name,
        path_text=path_text,
        model_hint=entry.get("model_id"),
        contract=contract,
        workflow=workflow,
    )
    model_id = model_cls["model_id"]
    author = str(entry.get("author") or entry.get("author_slug") or "社区作者").strip()
    tags: List[str] = []
    for raw_tag in list(preview.get("tags") or []) + list(entry.get("tags") or []) + [
        category,
        CATEGORY_LABELS.get(category, category),
        model_id,
        MODEL_FAMILY_LABELS.get(model_id, model_id),
    ]:
        tag = str(raw_tag or "").strip()
        if tag and tag not in tags:
            tags.append(tag)
    if author and author not in tags:
        tags.append(author)

    target_id = build_community_target_id(entry, {"model_id": model_id, "category": category})
    template: Dict[str, Any] = {
        "id": target_id,
        "name": source_name,
        "description": str(entry.get("description") or f"来自 {author} 的社区工作流（自动嫁接，按名称分类）"),
        "model_id": model_id,
        "model_label": MODEL_FAMILY_LABELS.get(model_id, model_id),
        "category": category,
        "category_label": CATEGORY_LABELS.get(category, category),
        "tags": tags,
        "version": str(entry.get("version") or "1.0.0"),
        "source": str(entry.get("source") or f"{author} / {entry.get('name') or source_name}"),
        "source_url": str(entry.get("source_url") or ""),
        "source_date": str(entry.get("source_date") or ""),
        "author": author,
        "license": str(entry.get("license") or ""),
        "upstream_repo": str(entry.get("upstream_repo") or ""),
        "upstream_path": str(entry.get("upstream_path") or entry.get("repo_path") or ""),
        "format_source": "comfyui-workflow",
        "community": True,
        "updatable": True,
        "workflow": workflow,
        "param_mapping": preview.get("param_mapping") or contract.get("param_mapping") or {},
        "output_mapping": preview.get("output_mapping") or contract.get("output_mapping") or {},
        "required_models": _required_models_from_workflow(workflow, raw),
        "contract": contract,
        "executable": bool(contract.get("executable")),
        "blocked_reason": (contract.get("blocked_reason") or [])[:8],
        "tier": preview.get("tier", contract.get("tier", "standard")),
        "tier_reason": preview.get("tier_reason", contract.get("tier_reason") or []),
        "tier_source": "auto",
        "purpose": preview.get("purpose", contract.get("purpose", "基础生成")),
        "notes": "由社区工作流自动嫁接生成；分类依据：" + classification.get("reason", "") + "；" + model_cls.get("reason", ""),
        "classification": {
            "category": category,
            "category_label": CATEGORY_LABELS.get(category, category),
            "category_confidence": classification.get("confidence", 0.0),
            "category_reason": classification.get("reason", ""),
            "model_id": model_id,
            "model_label": MODEL_FAMILY_LABELS.get(model_id, model_id),
            "model_confidence": model_cls.get("confidence", 0.0),
            "model_reason": model_cls.get("reason", ""),
        },
    }
    _ensure_prompt_mapping(template)
    # 同步契约里的模型猜测，便于其他消费方一致
    if isinstance(template["contract"], dict):
        template["contract"] = dict(template["contract"])
        template["contract"]["model_id_guess"] = model_id
    return template