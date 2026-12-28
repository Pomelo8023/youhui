# -*- coding: utf-8 -*-
"""
柚绘 - 控件归位（widget normalizer）

ComfyUI 的 API 格式要求每个控件都是**具名输入**：
    "13": {"class_type": "KSampler", "inputs": {"seed": 1, "steps": 9, ...}}

但工程里有一批模板是从 UI 直接导出的，控件值变成了**位置数组**：
    "13": {"class_type": "KSampler", "inputs": {"_widgets_values": [1, "randomize", 9, 1, ...]}}

这种工作流一发 /prompt 就会报 "Required input is missing: seed/steps"，
看起来像是"模板坏了"，其实是控件没归位。本模块用一张内置表把它们按位置
还原成具名输入；表里没有的节点类型原样保留并给出告警，不瞎猜。
"""

from __future__ import annotations

import copy
from typing import Any, Callable, Dict, List, Optional, Tuple

# 列表里 None 表示这个位置是"生成后控制"之类的伪控件，要丢掉
WIDGET_SCHEMAS: Dict[str, List[Optional[str]]] = {
    "KSampler": ["seed", None, "steps", "cfg", "sampler_name", "scheduler", "denoise"],
    "KSamplerAdvanced": [
        "add_noise", "noise_seed", None, "steps", "cfg", "sampler_name",
        "scheduler", "start_at_step", "end_at_step", "return_with_leftover_noise",
    ],
    "RandomNoise": ["noise_seed", None],
    "CLIPTextEncode": ["text"],
    "CLIPTextEncodeSDXL": ["width", "height", "crop_w", "crop_h", "target_width", "target_height", "text_g", "text_l"],
    "TextEncodeQwenImageEdit": ["prompt"],
    "CheckpointLoaderSimple": ["ckpt_name"],
    "UNETLoader": ["unet_name", "weight_dtype"],
    "CLIPLoader": ["clip_name", "type", "device"],
    "DualCLIPLoader": ["clip_name1", "clip_name2", "type"],
    "VAELoader": ["vae_name"],
    # 社区常见加载器（ComfyUI-GGUF / 多卡分发节点）：不补表的话 UI 转 API 后
    # 模型名会被丢掉，依赖检查就看不到真正的权重文件
    "UnetLoaderGGUF": ["unet_name"],
    # 社区 Qwen-Image 2.1 编码节点：widgets_values 顺序为 prompt, negative_prompt, resolution
    "TextEncodeQwenImage21": ["prompt", "negative_prompt", "resolution"],
    "CLIPLoaderGGUF": ["clip_name", "type"],
    "DualCLIPLoaderGGUF": ["clip_name1", "clip_name2", "type"],
    "UnetLoaderDisTorch2MultiGPU": ["unet_name", "weight_dtype"],
    "CLIPLoaderDisTorch2MultiGPU": ["clip_name", "type", "device"],
    "VAELoaderMultiGPU": ["vae_name"],
    "LoraLoader": ["lora_name", "strength_model", "strength_clip"],
    "LoraLoaderModelOnly": ["lora_name", "strength_model"],
    "LoraLoaderGGUF": ["lora_name", "strength_model"],
    "EmptyLatentImage": ["width", "height", "batch_size"],
    "EmptySD3LatentImage": ["width", "height", "batch_size"],
    "EmptyHunyuanLatentVideo": ["width", "height", "length", "batch_size"],
    "EmptyMiniMaxH3LatentVideo": ["width", "height", "length", "batch_size"],
    "LoadImage": ["image", None],
    "SaveImage": ["filename_prefix"],
    "PreviewImage": [],
    "SaveVideo": ["filename_prefix", "format", "codec"],
    "SaveAnimatedWEBP": ["filename_prefix", "fps", "lossless", "quality", "method"],
    "VHS_VideoCombine": ["frame_rate", "loop_count", "filename_prefix", "format", "pingpong", "save_output"],
    "VHS_LoadVideo": ["video", None],
    "LoadAudio": ["audio"],
    "ImageScale": ["upscale_method", "width", "height", "crop"],
    "ImageScaleBy": ["upscale_method", "scale_by"],
    "ModelSamplingAuraFlow": ["shift"],
    "ModelSamplingSD3": ["shift"],
    "CLIPSetLastLayer": ["stop_at_clip_layer"],
    "KSamplerSelect": ["sampler_name"],
    "BasicScheduler": ["scheduler", "steps", "denoise"],
    "PrimitiveInt": ["value"],
    "PrimitiveFloat": ["value"],
    "PrimitiveString": ["value"],
    "PrimitiveStringMultiline": ["value"],
    "INTConstant": ["value"],
    "FLOATConstant": ["value"],
    "String Literal": ["value"],
    "EmptyLatentAudio": ["seconds"],
    "RepeatImageBatch": ["amount"],
    "LatentUpscale": ["upscale_method", "width", "height", "crop"],
}

# 这些位置上的值永远是伪控件，无论表里怎么写都跳过
PSEUDO_WIDGET_VALUES = {"fixed", "randomize", "increment", "decrement", "image", "video", "audio"}


def _widget_list(node: Dict[str, Any]) -> Tuple[Optional[List[Any]], Dict[str, Any]]:
    """取出位置数组，同时返回要写回的 inputs 字典"""
    inputs = node.get("inputs")

    # 变体 A：inputs 本身就是位置数组（这种导出连字段名都没有）
    if isinstance(inputs, list):
        node["inputs"] = {}
        return inputs, node["inputs"]

    if not isinstance(inputs, dict):
        inputs = {}
        node["inputs"] = inputs
    values = inputs.get("_widgets_values")
    if isinstance(values, list):
        return values, inputs
    values = node.get("_widgets_values")
    if isinstance(values, list):
        return values, inputs
    return None, inputs


def normalize(workflow: Dict[str, Any], schema_provider: Optional[Callable[[str], Optional[List[Optional[str]]]]] = None) -> Tuple[Dict[str, Any], List[str], int]:
    """
    把位置数组控件还原成具名输入。

    schema_provider: 内置表没有的节点类型，用它可以再问一次（通常是 ComfyUI 的
    /object_info）。返回 None 表示也没有，则原样保留并告警。

    返回 (新工作流, 告警列表, 归位的节点数)。
    原工作流不会被修改。
    """
    warnings: List[str] = []
    if not isinstance(workflow, dict):
        return workflow, ["工作流不是字典"], 0

    result = copy.deepcopy(workflow)
    normalized_nodes = 0

    for node_id, node in result.items():
        if not isinstance(node, dict):
            continue
        values, inputs = _widget_list(node)
        if values is None:
            continue

        cls = str(node.get("class_type") or "")
        schema = WIDGET_SCHEMAS.get(cls)
        if schema is None and schema_provider is not None:
            try:
                schema = schema_provider(cls)
            except Exception as exc:  # noqa: BLE001
                warnings.append(f"节点 {node_id}({cls}) 控件表查询失败: {exc}")

        if schema is None:
            warnings.append(f"节点 {node_id}({cls}) 使用位置式控件，但没有内置映射表，保持原样")
            # 位置数组不能进提交体：ComfyUI 会回 "invalid input"，
            # 把真正缺的输入名（Required input is missing: xxx）盖掉
            _strip_widgets(node, inputs)
            continue

        # 已经具名的输入不动；按位置补缺失的
        vi = 0
        assigned = 0
        for name in schema:
            if vi >= len(values):
                break
            raw = values[vi]
            vi += 1
            if name is None:
                continue
            if name in inputs and inputs[name] not in (None, "", []):
                continue
            inputs[name] = raw
            assigned += 1

        # 位置比表长的（老版本节点加过控件）只告警，不硬塞
        if vi < len(values):
            warnings.append(
                f"节点 {node_id}({cls}) 有 {len(values) - vi} 个控件超出内置映射表，已忽略"
            )

        _strip_widgets(node, inputs)

        if assigned:
            normalized_nodes += 1

    return result, warnings, normalized_nodes


def _strip_widgets(node: Dict[str, Any], inputs: Dict[str, Any]) -> None:
    """把 _widgets_values 从节点/inputs 里清掉（API 格式不认这个键）"""
    inputs.pop("_widgets_values", None)
    node.pop("_widgets_values", None)


def has_positional_widgets(workflow: Dict[str, Any]) -> bool:
    """快速判断一份工作流是否带位置式控件"""
    if not isinstance(workflow, dict):
        return False
    for node in workflow.values():
        if not isinstance(node, dict):
            continue
        inputs = node.get("inputs")
        if isinstance(inputs, dict) and isinstance(inputs.get("_widgets_values"), list):
            return True
        if isinstance(node.get("_widgets_values"), list):
            return True
    return False
