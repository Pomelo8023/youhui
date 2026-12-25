# -*- coding: utf-8 -*-
"""
把机智罗新一代 MiniMax-H3 的「界面格式」工作流，转成柚绘能直接提交的标准模板。

为什么需要这个脚本：
- 上游发的是 UI 格式（nodes/links + 子图定义），ComfyUI 的 /prompt 只吃平铺 API 格式；
- 参数散在子图实例的控件里，没有名字映射就没法把提示词/参考图塞进去；
- 生成一次标准模板后，运行时只做参数注入，不需要每次重新展开。

用法（在 backend 目录下）：
    python tools/build_h3_templates.py

输入：tools/h3_upstream/minimaxh3_0X.json
输出：workflow_engine/workflow_templates/minimax-h3/{ref2va,fl2va}/youhui_*.json
"""

from __future__ import annotations

import json
import os
import sys
from typing import Any, Dict, List, Optional

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BACKEND_DIR)

from workflow_engine.ui_to_api import convert_ui_to_api  # noqa: E402

UPSTREAM_DIR = os.path.join(BACKEND_DIR, "tools", "h3_upstream")
TEMPLATE_DIR = os.path.join(BACKEND_DIR, "workflow_engine", "workflow_templates", "minimax-h3")

SOURCE_TAG = "youhui-h3-v8"


def _blank_media(value: Any, count_images: int = 9, count_audio: int = 3, count_video: int = 3) -> str:
    """模板里自带的示例素材路径在别人机器上不存在，统一清空并禁用"""
    try:
        data = json.loads(value) if isinstance(value, str) and value else {}
    except (TypeError, ValueError):
        data = {}
    images = [{"path": "", "enabled": False} for _ in range(count_images)]
    audios = [{"path": "", "enabled": False, "start": 0, "duration": 0} for _ in range(count_audio)]
    videos = [
        {"path": "", "enabled": False, "force_rate": 16, "skip": 0, "width": 0, "height": 0, "cap": 16}
        for _ in range(count_video)
    ]
    data.setdefault("version", 1)
    data["images"] = images
    data["audios"] = audios
    data["videos"] = videos
    data.setdefault("auto_save", True)
    data.setdefault("align_mode", "text")
    return json.dumps(data, ensure_ascii=False)


def _find(api: Dict[str, Any], class_type: str) -> List[str]:
    return [nid for nid, node in api.items() if node.get("class_type") == class_type]


def _one(api: Dict[str, Any], class_type: str, warning: List[str]) -> Optional[str]:
    ids = _find(api, class_type)
    if not ids:
        warning.append(f"缺少节点 {class_type}")
        return None
    if len(ids) > 1:
        warning.append(f"{class_type} 有 {len(ids)} 个，取第一个 {ids[0]}")
    return ids[0]


def _main_scheduler(api: Dict[str, Any]) -> Optional[str]:
    """二采工作流里有两个调度器，主采样那一个是 denoise=1 的"""
    for nid, node in api.items():
        if node.get("class_type") != "BasicScheduler":
            continue
        inputs = node.get("inputs") or {}
        if inputs.get("denoise") in (1, 1.0):
            return nid
    return _find(api, "BasicScheduler")[0] if _find(api, "BasicScheduler") else None


def _load(name: str) -> Dict[str, Any]:
    path = os.path.join(UPSTREAM_DIR, name)
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _build(name: str, cfg: Dict[str, Any]) -> Dict[str, Any]:
    warnings: List[str] = []
    result = convert_ui_to_api(_load(cfg["upstream"]))
    api = result.workflow
    warnings.extend(result.warnings)

    for nid, node in api.items():
        if isinstance(node.get("inputs"), list):
            raise RuntimeError(f"{name}: 节点 {nid} 仍是位置数组，转换失败")
        if "-" in str(node.get("class_type", ""))[:36] and len(str(node.get("class_type"))) == 36:
            raise RuntimeError(f"{name}: 节点 {nid} 还是子图 UUID，展开失败")

    param_mapping: Dict[str, Any] = {}

    prompt_node = _one(api, cfg["prompt_class"], warnings)
    if prompt_node:
        api[prompt_node]["inputs"]["prompt"] = ""
        param_mapping["prompt"] = {"match": {"node": prompt_node}, "field": "inputs.prompt"}
        for key in ("width", "height", "length"):
            param_mapping[key] = {"match": {"node": prompt_node}, "field": f"inputs.{key}"}

    seed_node = _one(api, "RandomNoise", warnings)
    if seed_node:
        param_mapping["seed"] = {"match": {"node": seed_node}, "field": "inputs.noise_seed", "apply": "set_seed"}
        api[seed_node]["inputs"].pop("control_after_generate", None)

    steps_node = _main_scheduler(api)
    if steps_node:
        param_mapping["steps"] = {"match": {"node": steps_node}, "field": "inputs.steps", "apply": "set_steps"}
        api[steps_node]["inputs"]["steps"] = cfg.get("steps", 8)

    media_node = _one(api, "JZL_MiniMaxH3MediaLoader", warnings) if cfg.get("expect_media") else None
    if media_node:
        api[media_node]["inputs"]["media_settings"] = _blank_media(api[media_node]["inputs"].get("media_settings"))
        param_mapping["media_settings"] = {"match": {"node": media_node}, "field": "inputs.media_settings"}

    for image_key, class_name in (("first_frame_image", "LoadImage"),):
        if not cfg.get("first_last_frame"):
            continue
        ids = sorted(_find(api, class_name), key=lambda x: int(x) if str(x).isdigit() else 0)
        need = 1 if cfg.get("single_first_frame") else 2
        if len(ids) >= need:
            param_mapping["first_frame_image"] = {"match": {"node": ids[0]}, "field": "inputs.image"}
            api[ids[0]]["inputs"]["image"] = ""
            if need == 2:
                param_mapping["last_frame_image"] = {"match": {"node": ids[1]}, "field": "inputs.image"}
                api[ids[1]]["inputs"]["image"] = ""
            else:
                # 单首帧模板：尾帧是可选输入，留着会去读别人的示例图，直接断开并清掉多余 LoadImage
                if prompt_node and "last_frame" in (api[prompt_node].get("inputs") or {}):
                    api[prompt_node]["inputs"].pop("last_frame", None)
                for extra_id in ids[1:]:
                    api.pop(extra_id, None)
        else:
            warnings.append(f"首帧模板里 LoadImage 数量不足（{len(ids)}）")

    save_node = _one(api, "XB_SaveVideo", warnings)
    if save_node:
        api[save_node]["inputs"]["filename_prefix"] = cfg["prefix"]
        api[save_node]["inputs"]["autoplay"] = False

    template = {
        "id": cfg["id"],
        "name": cfg["title"],
        "model_id": "minimax-h3",
        "category": cfg.get("category", "短剧标准"),
        "source": SOURCE_TAG,
        "description": cfg["description"],
        "nodes_count": len(api),
        "workflow": api,
        "param_mapping": param_mapping,
        "output_mapping": {
            "type": "video",
            "match": {"type": "XB_SaveVideo"},
            "field": "outputs.video",
        },
        "tier": "standard",
        "tier_source": SOURCE_TAG,
        "tier_reason": "上游 V8 结构，本地适配层校验过参数与输出",
        "tier_confidence": 0.9,
        "purpose": cfg["purpose"],
        "contract": {"inputs": list(param_mapping), "output": "video"},
        "executable": True,
        "blocked_reason": [],
        "notes": cfg.get("notes", ""),
        "required_models": cfg.get("required_models", []),
    }
    if warnings:
        template["build_warnings"] = warnings

    out_dir = os.path.join(TEMPLATE_DIR, cfg["subdir"])
    os.makedirs(out_dir, exist_ok=True)
    out_path = os.path.join(out_dir, cfg["id"].split("/")[-1] + ".json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(template, f, ensure_ascii=False, indent=2)

    print(f"{name}: nodes={len(api)} params={list(param_mapping)} warnings={warnings}")
    return template


SPECS = [
    {
        "name": "ref2va",
        "upstream": "minimaxh3_05.json",
        "id": "minimax-h3/ref2va/youhui_h3_ref2va_v8",
        "title": "柚绘标准 · MiniMax-H3 V8 多参考单镜",
        "subdir": "ref2va",
        "prompt_class": "JZL_MiniMaxH3ReferenceToVideo2",
        "expect_media": True,
        "prefix": "youhui/h3/ref2va",
        "description": "H3 V8 ref2va：9 图 / 3 音频 / 3 视频参考总线，8 步加速，单镜一次采样",
        "purpose": "短剧单镜生成（多参考、音色可选）",
        "required_models": [
            "MiniMax-H3/minimax_h3_hybrid_fl2va_ref2va_b20-49-int8.safetensors",
            "MiniMax-H3/minimax_h3_ref2v_turbo_8step_v1.1_768p_comfyui_bf16.safetensors",
        ],
    },
    {
        "name": "ref2va_2cai",
        "upstream": "minimaxh3_06.json",
        "id": "minimax-h3/ref2va/youhui_h3_ref2va_v8_2cai",
        "title": "柚绘标准 · MiniMax-H3 V8 多参考单镜（二采）",
        "subdir": "ref2va",
        "prompt_class": "JZL_MiniMaxH3ReferenceToVideo2",
        "expect_media": True,
        "prefix": "youhui/h3/ref2va_2cai",
        "description": "H3 V8 ref2va + 常规二采：latent 放大后再采一次，画面更稳，耗时约 1.6 倍",
        "purpose": "短剧单镜生成（高质量，二次采样）",
        "required_models": [
            "MiniMax-H3/minimax_h3_hybrid_fl2va_ref2va_b20-49-int8.safetensors",
            "MiniMax-H3/minimax_h3_ref2v_turbo_8step_v1.1_768p_comfyui_bf16.safetensors",
            "MiniMax-H3/minimax_h3_latent_upscaler_3d_conv_v1_bf16.safetensors",
        ],
    },
    {
        "name": "ref2va_selflift",
        "upstream": "minimaxh3_07.json",
        "id": "minimax-h3/ref2va/youhui_h3_ref2va_v8_selflift",
        "title": "柚绘标准 · MiniMax-H3 V8 多参考单镜（SelfLift）",
        "subdir": "ref2va",
        "prompt_class": "JZL_MiniMaxH3ReferenceToVideo2",
        "expect_media": True,
        "prefix": "youhui/h3/ref2va_selflift",
        "description": "H3 V8 ref2va + SelfLift 二次采样：单节点二采，显存占用低于常规二采",
        "purpose": "短剧单镜生成（省显存的二采）",
        "required_models": [
            "MiniMax-H3/minimax_h3_hybrid_fl2va_ref2va_b20-49-int8.safetensors",
            "MiniMax-H3/minimax_h3_ref2v_turbo_8step_v1.1_768p_comfyui_bf16.safetensors",
            "MiniMax-H3/minimax_h3_latent_upscaler_3d_conv_v1_bf16.safetensors",
        ],
    },
    {
        "name": "fl2va_first",
        "upstream": "minimaxh3_02.json",
        "id": "minimax-h3/fl2va/youhui_h3_fl2va_v8_first",
        "title": "柚绘标准 · MiniMax-H3 V8 首帧",
        "subdir": "fl2va",
        "prompt_class": "MiniMaxH3ImageToVideo",
        "prefix": "youhui/h3/fl2va_first",
        "description": "H3 V8 fl2va：单张首帧 + 提示词，用于镜头接续（尾帧由下一镜首帧保证）",
        "purpose": "短剧首帧生成（镜头接续）",
        "first_last_frame": True,
        "single_first_frame": True,
        "required_models": [
            "MiniMax-H3/minimax_h3_hybrid_fl2va_ref2va_b20-49-int8.safetensors",
            "MiniMax-H3/minimax_h3_fl2v_turbo_8step_v1.1_768p_comfyui_bf16.safetensors",
        ],
    },
    {
        "name": "fl2va",
        "upstream": "minimaxh3_03.json",
        "id": "minimax-h3/fl2va/youhui_h3_fl2va_v8",
        "title": "柚绘标准 · MiniMax-H3 V8 首尾帧",
        "subdir": "fl2va",
        "prompt_class": "JZL_MiniMaxH3ImageToVideoDual",
        "prefix": "youhui/h3/fl2va",
        "description": "H3 V8 fl2va：首帧 + 尾帧 + 提示词，适合镜头衔接和转场",
        "purpose": "短剧首尾帧生成（镜头衔接）",
        "first_last_frame": True,
        "required_models": [
            "MiniMax-H3/minimax_h3_hybrid_fl2va_ref2va_b20-49-int8.safetensors",
            "MiniMax-H3/minimax_h3_fl2v_turbo_8step_v1.1_768p_comfyui_bf16.safetensors",
        ],
    },
]


def main() -> int:
    os.makedirs(UPSTREAM_DIR, exist_ok=True)
    built = []
    for spec in SPECS:
        if not os.path.exists(os.path.join(UPSTREAM_DIR, spec["upstream"])):
            print(f"跳过 {spec['name']}：缺少 {spec['upstream']}")
            continue
        built.append(_build(spec["name"], spec))
    print(f"完成 {len(built)} 个模板 -> {TEMPLATE_DIR}")
    return 0 if built else 1


if __name__ == "__main__":
    raise SystemExit(main())


