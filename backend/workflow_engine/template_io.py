# -*- coding: utf-8 -*-
"""
柚绘 - 模板 IO 声明（通用适配层的"数据契约"）

以前"这个模板认什么参数"是写在适配器代码里的 if/elif 分支，
所以只长得出 H3 一根枝。现在把这件事下沉到数据：

    io = {
      "prompt": True, "seed": True, "steps": True, "size": True, "frames": True,
      "ref_images": 9, "first_frame": False, "last_frame": False,
      "media": "h3_bus",          # none / h3_bus / image_list / frame_pair
      "output": "video",
    }

可以写进模板 JSON 的 "io" 字段；没写就按 param_mapping + 节点类型现场推导。
适配器只读 io，不再认识具体模型。
"""

from __future__ import annotations

import logging
import re
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional, Tuple

log = logging.getLogger(__name__)

PROMPT_KEYS = ("prompt", "text", "positive_prompt", "positive")
NEGATIVE_KEYS = ("negative_prompt", "negative", "negative_text")
SEED_KEYS = ("seed", "noise_seed")
STEPS_KEYS = ("steps",)
SIZE_KEYS = ("width", "height")
FRAME_KEYS = ("length", "frames", "num_frames", "video_length")
DURATION_KEYS = ("duration", "seconds")

_REF_KEY_RE = re.compile(r"^(?:ref_image|reference_image|image)_?(\d+)$")

_VIDEO_OUT_TYPES = {
    "SaveVideo", "SaveAnimatedWEBP", "VHS_VideoCombine", "CreateVideo",
    "XB_SaveVideo", "XB_BatchVideoMerge", "XB_LongVideoVSRUpscale", "JZL_SaveVideo",
    "JZL_SeeThrough_Output", "SaveWEBM",
}
_AUDIO_OUT_TYPES = {"SaveAudio", "SaveAudioMP3", "SaveAudioOpus", "PreviewAudio"}
_IMAGE_OUT_TYPES = {"SaveImage", "PreviewImage"}


@dataclass
class TemplateIO:
    """一个模板对外的能力声明"""

    prompt: bool = False
    negative_prompt: bool = False
    seed: bool = False
    steps: bool = False
    size: bool = False
    frames: bool = False
    duration: bool = False
    # 帧率：0 表示沿用默认换算（24fps + 4 帧，兼容既有模板）；
    # >0 时按 秒数 × fps 精确换算（如 AnimateDiff 8fps），最少 min_frames 帧。
    fps: float = 0.0
    min_frames: int = 0
    ref_images: int = 0
    first_frame: bool = False
    last_frame: bool = False
    media: str = "none"
    output: str = "video"
    # 模板里有必填的素材节点（视频/图片/音频），但用户没给素材时它会跑空
    requires_input: bool = False
    required_models: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, raw: Optional[Dict[str, Any]]) -> "TemplateIO":
        if not isinstance(raw, dict):
            return cls()
        known = {k: v for k, v in raw.items() if k in cls.__dataclass_fields__}
        return cls(**known)

    # ---------- 选择 / 校验 ----------
    def missing_support(self, params: Dict[str, Any]) -> List[str]:
        """用户给了素材但模板接不住的地方，返回人话说明"""
        problems: List[str] = []
        refs = [r for r in (params.get("ref_images") or []) if isinstance(r, str) and r.strip()]
        if refs and self.ref_images <= 0:
            problems.append("这个模板不支持参考图")
        elif self.ref_images and len(refs) > self.ref_images:
            problems.append(f"这个模板最多接 {self.ref_images} 张参考图，收到 {len(refs)} 张")
        if params.get("first_frame") and not self.first_frame:
            problems.append("这个模板不支持首帧")
        if params.get("last_frame") and not self.last_frame:
            problems.append("这个模板不支持尾帧")
        if params.get("prompt") and not self.prompt:
            problems.append("这个模板没有提示词入口")
        return problems

    def score(self, params: Dict[str, Any]) -> int:
        """按参数匹配度打分：越贴合越高，接不住的直接 -1000"""
        if self.missing_support(params):
            return -1000
        score = 0
        refs = [r for r in (params.get("ref_images") or []) if isinstance(r, str) and r.strip()]
        first = params.get("first_frame")
        last = params.get("last_frame")

        # 素材类的活（换脸/视频编辑/动作迁移）用户没给素材就基本跑不出东西
        if self.requires_input and not (refs or first or last):
            score -= 200
        # 模板的主要入口就是参考图，但用户没给 → 基本没意义
        if self.ref_images and not refs and not first:
            score -= 120

        if refs:
            score += 30
        if first:
            score += 25
        if last:
            score += 25
        if params.get("prompt") and self.prompt:
            score += 10
        if params.get("duration") and (self.frames or self.duration):
            score += 5
        if params.get("resolution") and self.size:
            score += 5

        # 按意图挑模式：纯文本别选换脸/编辑模板（具体由 TemplateRunner 按模板路径判）
        want_output = str((params.get("extra_params") or {}).get("output")
                          or params.get("output_type") or "").lower()
        if want_output in ("video", "image", "audio") and self.output != want_output:
            score -= 150
        return score

    def intent(self, params: Dict[str, Any]) -> str:
        refs = [r for r in (params.get("ref_images") or []) if isinstance(r, str) and r.strip()]
        if refs:
            return "ref"
        if params.get("first_frame") or params.get("last_frame"):
            return "first"
        return "text"

    def capabilities(self) -> Dict[str, Any]:
        """给前端渲染用的参数声明（无 MODEL_CAPABILITIES 时兜底）"""
        params: Dict[str, Any] = {}
        if self.prompt:
            params["prompt"] = {"type": "string", "required": True, "label": "画面描述", "max_length": 3000}
        if self.size:
            options = (["1024x1024", "768x1344", "1344x768"] if self.output == "image"
                       else ["480p", "720p", "1080P高质"])
            params["resolution"] = {"type": "select", "required": False, "label": "分辨率",
                                    "options": options,
                                    "default": "1024x1024" if self.output == "image" else "720p"}
        if self.frames or self.duration:
            params["duration"] = {"type": "int", "required": False, "label": "时长(秒)",
                                  "min": 3, "max": 12, "default": 5}
        if self.seed:
            params["seed"] = {"type": "int", "required": False, "label": "随机种子", "default": -1}
        if self.steps:
            params["steps"] = {"type": "int", "required": False, "label": "采样步数",
                               "min": 1, "max": 50, "default": 12}
        if self.first_frame:
            params["first_frame"] = {"type": "image", "required": False, "label": "首帧参考图"}
        if self.last_frame:
            params["last_frame"] = {"type": "image", "required": False, "label": "尾帧参考图"}
        if self.ref_images:
            params["ref_images"] = {"type": "image_list", "required": False,
                                    "label": "参考图列表", "max_count": self.ref_images}
        return {"params": params, "output": {"type": self.output}}


def _mapping_keys(template: Dict[str, Any]) -> set:
    mapping = template.get("param_mapping") or {}
    return {str(k) for k in mapping.keys()} if isinstance(mapping, dict) else set()


def _node_classes(template: Dict[str, Any]) -> List[str]:
    workflow = template.get("workflow") or {}
    if not isinstance(workflow, dict):
        return []
    return [str((node or {}).get("class_type") or "") for node in workflow.values() if isinstance(node, dict)]


def _any_key(keys: set, candidates: Tuple[str, ...]) -> bool:
    return any(c in keys for c in candidates)


def derive_io(template: Dict[str, Any]) -> TemplateIO:
    """按模板自身推导 IO；模板里显式写了 io 就以它为准（只覆盖写了的字段）"""
    keys = _mapping_keys(template)
    classes = _node_classes(template)

    ref_max = 0
    for key in keys:
        match = _REF_KEY_RE.match(key)
        if match:
            ref_max = max(ref_max, int(match.group(1)))

    has_image_loader = any("LoadImage" in c or "LoadVideo" in c for c in classes)
    has_media_bus = "media_settings" in keys
    first_frame = "first_frame_image" in keys or "first_frame" in keys
    last_frame = "last_frame_image" in keys or "last_frame" in keys

    if has_media_bus:
        media = "h3_bus"
        ref_max = max(ref_max, 9)
    elif first_frame or last_frame:
        media = "frame_pair"
    elif ref_max or (has_image_loader and ("image" in keys or "input_image" in keys)):
        media = "image_list"
        ref_max = max(ref_max, 1)
    else:
        media = "none"

    # 只有一个图片入口的模板（i2v / 图生图）本质是"首帧"，要按首帧对待，
    # 否则用户传了首帧会被判成"不支持首帧"
    image_loaders = sum(1 for c in classes if "LoadImage" in c)
    if media == "image_list" and ref_max <= 1 and image_loaders == 1 and not first_frame:
        first_frame = True

    # 首尾帧模板（fl2v 这类）：两个图片入口按"开始帧 / 结束帧"喂
    template_id = str(template.get("id") or "").lower()
    frame_slots = sorted(k for k in keys if k == "image" or k.endswith("_image"))
    if not first_frame and len(frame_slots) >= 2 and ("fl2v" in template_id or "first_last" in template_id):
        first_frame = True
        last_frame = True
        media = "frame_pair"

    output = "video"
    if any(c in _AUDIO_OUT_TYPES for c in classes) and not any(c in _VIDEO_OUT_TYPES for c in classes):
        output = "audio"
    elif any(c in _VIDEO_OUT_TYPES for c in classes):
        output = "video"
    elif any(c in _IMAGE_OUT_TYPES for c in classes):
        output = "image"

    io = TemplateIO(
        prompt=_any_key(keys, PROMPT_KEYS),
        negative_prompt=_any_key(keys, NEGATIVE_KEYS),
        seed=_any_key(keys, SEED_KEYS),
        steps=_any_key(keys, STEPS_KEYS),
        size=all(k in keys for k in SIZE_KEYS),
        frames=_any_key(keys, FRAME_KEYS),
        duration=_any_key(keys, DURATION_KEYS),
        ref_images=ref_max,
        first_frame=first_frame,
        last_frame=last_frame,
        media=media,
        output=output,
        requires_input=False,
        required_models=_derive_required_models(template),
    )

    # 模板自带素材节点（LoadVideo/额外的 LoadImage）而参数里没有对应入口 → 必须用户给素材
    media_nodes = sum(1 for c in classes if ("LoadImage" in c or "LoadVideo" in c
                                             or "VHS_LoadVideo" in c or "LoadAudio" in c))
    fillable = io.ref_images + int(io.first_frame) + int(io.last_frame)
    if media_nodes > fillable and not has_media_bus:
        io.requires_input = True

    declared = template.get("io")
    if isinstance(declared, dict):
        for key, value in declared.items():
            if key in io.__dataclass_fields__ and value is not None:
                setattr(io, key, value)
    return io


# ----------------------------------------------------------------------
# 素材编码：把"镜头的参考图/首尾帧"翻译成具体模板认的入参
# ----------------------------------------------------------------------
def encode_media(io: TemplateIO, params: Dict[str, Any], comfyui_url: str,
                 mapping_keys: Optional[set] = None) -> Tuple[Dict[str, Any], List[str]]:
    """返回 (要合并进参数的字典, 说明/告警)"""
    extra: Dict[str, Any] = {}
    notes: List[str] = []
    keys = mapping_keys or set()

    refs = [r for r in (params.get("ref_images") or []) if isinstance(r, str) and r.strip()]
    first = params.get("first_frame")
    last = params.get("last_frame")

    if io.media == "h3_bus" and refs:
        from utils.comfy_media import build_media_settings, upload_images

        # 上传失败必须抛出：静默放过会拿空素材去跑，产出对不上的片子
        names = upload_images(comfyui_url, refs, limit=io.ref_images or 9)
        if not names:
            raise RuntimeError("参考图上传后没有拿到文件名")
        extra["media_settings"] = build_media_settings(names)
        notes.append(f"参考图上传 {len(names)}/{len(refs)} 张")

    elif io.media == "image_list":
        from utils.comfy_media import upload_image, upload_images

        if refs:
            names = upload_images(comfyui_url, refs, limit=io.ref_images or len(refs))
            for index, name in enumerate(names, start=1):
                for candidate in (f"ref_image_{index}", f"reference_image_{index}", f"image_{index}"):
                    if candidate in keys:
                        extra[candidate] = name
                        break
                else:
                    if index == 1 and "image" in keys:
                        extra["image"] = name
            notes.append(f"参考图上传 {len(names)}/{len(refs)} 张")
        elif first:
            # 单图入口的模板：首帧就喂给它
            for key in ("first_frame_image", "image", "input_image"):
                if key in keys:
                    extra[key] = upload_image(comfyui_url, first)
                    break

    elif io.media == "frame_pair":
        from utils.comfy_media import upload_image

        # 老模板没有 first_frame_image 这种具名入口，就落到它的两个图片槽上
        first_key = "first_frame_image" if "first_frame_image" in keys else (
            "ref_image_1" if "ref_image_1" in keys else ("image" if "image" in keys else ""))
        last_key = "last_frame_image" if "last_frame_image" in keys else (
            "ref_image_2" if "ref_image_2" in keys else "")

        if first and io.first_frame and first_key:
            extra[first_key] = upload_image(comfyui_url, first)
        elif not first and refs and io.ref_images > 0 and first_key:
            # 轻量图生视频模板没有角色一致性的参考图能力时，允许把第 1 张
            # 参考图当成视频起始帧兜底（有确认过的静帧时优先用静帧）。
            extra[first_key] = upload_image(comfyui_url, refs[0])
            notes.append(f"未提供首帧，已使用第 1 张参考图作为起始帧（共收到 {len(refs)} 张，其余忽略）")
        if last and io.last_frame and last_key:
            extra[last_key] = upload_image(comfyui_url, last)

    return extra, notes


# ----------------------------------------------------------------------
# 参数映射补全
# ----------------------------------------------------------------------
# 上游导进来的老模板（wan2.2 / ltx 这批）param_mapping 只有 loader 名和 prompt，
# 没有 width/height/steps/seed/length，用户的"分辨率/时长/步数"就会被静默忽略。
# API 格式里这些输入名是语义化的，按名字补一条映射是确定的，不属于"瞎猜控件顺序"。
_INPUT_ALIASES = {
    "seed": ("noise_seed", "seed"),
    "steps": ("steps",),
    "length": ("length", "num_frames", "video_length"),
    "cfg": ("cfg",),
}


def _iter_nodes(workflow: Dict[str, Any]):
    for node_id, node in (workflow or {}).items():
        if isinstance(node, dict):
            yield str(node_id), node


def supplement_mapping(workflow: Dict[str, Any],
                       mapping: Optional[Dict[str, Any]] = None,
                       wanted: Tuple[str, ...] = ("seed", "steps", "width", "height", "length"),
                       ) -> Dict[str, Any]:
    """给缺失的语义参数补映射条目（已有的绝不覆盖）"""
    result: Dict[str, Any] = dict(mapping or {})
    nodes = list(_iter_nodes(workflow))

    for key in wanted:
        if result.get(key):
            continue

        if key in ("width", "height"):
            # 宽高要落在同一个节点上，否则改了一个另一个还是默认值
            for node_id, node in nodes:
                inputs = node.get("inputs") or {}
                if "width" in inputs and "height" in inputs:
                    if not result.get("width"):
                        result["width"] = {"match": {"node": node_id}, "field": "inputs.width"}
                    if not result.get("height"):
                        result["height"] = {"match": {"node": node_id}, "field": "inputs.height"}
                    break
            continue

        for node_id, node in nodes:
            inputs = node.get("inputs") or {}
            hit = ""
            for name in _INPUT_ALIASES.get(key, ()):
                value = inputs.get(name)
                # 连线（[节点, 槽位]）不是控件值
                if name in inputs and not isinstance(value, list):
                    hit = name
                    break
            if hit:
                result[key] = {"match": {"node": node_id}, "field": f"inputs.{hit}"}
                break

    return result


def _derive_required_models(template: Dict[str, Any]) -> List[str]:
    """模板需要的模型文件：先看自己声明的，再退回契约分析出来的清单"""
    names = read_required_models(template)
    if names:
        return names
    contract = template.get("contract") or {}
    requirements = contract.get("requirements") or {}
    models = requirements.get("models") or []
    out: List[str] = []
    for entry in models if isinstance(models, list) else []:
        text = str(entry or "").strip()
        if text and text not in out:
            out.append(text)
    return out


def read_required_models(template: Dict[str, Any]) -> List[str]:
    """模板里声明的模型文件清单（兼容 {type, filename, ...} 这种富结构）"""
    models = template.get("required_models") or []
    if isinstance(models, dict):
        models = list(models.values())
    if not isinstance(models, list):
        return []
    names: List[str] = []
    for entry in models:
        if isinstance(entry, dict):
            name = str(entry.get("filename") or entry.get("name") or entry.get("file") or "")
        else:
            name = str(entry or "")
        name = name.strip()
        if name and name not in names:
            names.append(name)
    return names
