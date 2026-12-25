# -*- coding: utf-8 -*-
"""把 YZ金鱼 的 UI 工作流转成柚绘模板（一次性脚本，产物是 workflow_templates/minimax-h3/ref2va/ 下的 JSON）"""

import json
import os
import sys

BACKEND = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BACKEND)

from workflow_engine.ui_to_api import convert_ui_to_api  # noqa: E402

SRC = os.path.join(os.path.dirname(BACKEND), "examples", "workflows", "YZ金鱼-MiniMax_H3_终极篇-文武双全v2.json")
OUT_DIR = os.path.join(BACKEND, "workflow_engine", "workflow_templates", "minimax-h3", "ref2va")
OUT = os.path.join(OUT_DIR, "minimax_h3_jinyu_wenwu_ref2va.json")

ui = json.load(open(SRC, encoding="utf-8"))
res = convert_ui_to_api(ui)
print("转换节点数:", len(res.workflow), "丢弃:", len(res.dropped), "警告:", len(res.warnings))
for w in res.warnings[:10]:
    print("  !", w)

# 收集模型依赖
models = []
for node in res.workflow.values():
    ct = node["class_type"]
    inp = node["inputs"]
    if ct == "UNETLoader" and inp.get("unet_name"):
        models.append({"type": "diffusion", "filename": inp["unet_name"], "directory": "models/diffusion_models", "required": True})
    elif ct == "CLIPLoader" and inp.get("clip_name"):
        models.append({"type": "clip", "filename": inp["clip_name"], "directory": "models/text_encoders", "required": True})
    elif ct == "VAELoader" and inp.get("vae_name"):
        models.append({"type": "vae", "filename": inp["vae_name"], "directory": "models/vae", "required": True})
    elif ct == "LoraLoaderModelOnly" and inp.get("lora_name"):
        models.append({"type": "lora", "filename": inp["lora_name"], "directory": "models/loras", "required": False})

# 找加载节点，做参考素材映射
images, audios, videos = [], [], []
for node_id, node in res.workflow.items():
    if node["class_type"] == "LoadImage":
        images.append(node_id)
    elif node["class_type"] == "LoadAudio":
        audios.append(node_id)
    elif node["class_type"] == "VHS_LoadVideo":
        videos.append(node_id)

# 按画布上的分组顺序固定映射（参考图像1..9 / 音频1..3 / 视频1..3）
IMG_ORDER = ["51", "49", "50", "43", "19", "23", "199", "200", "201"]
AUDIO_ORDER = ["48", "14", "15"]
VIDEO_ORDER = ["27", "25", "26"]

param_mapping = {
    # 提示词由 Text 节点喂给条件编码
    "prompt": {"match": {"node": "263", "type": "Text"}, "field": "inputs.text"},
    # 时长（秒）经 ComfyMathExpression 换算成 H3 需要的帧数
    "duration": {"match": {"node": "259", "type": "PrimitiveFloat"}, "field": "inputs.value"},
    "seed": {"match": {"node": "397", "type": "SelfLiftH3Sampler"}, "field": "inputs.seed"},
}
for idx, nid in enumerate([i for i in IMG_ORDER if i in res.workflow], start=1):
    param_mapping[f"ref_image_{idx}"] = {"match": {"node": nid, "type": "LoadImage"}, "field": "inputs.image", "type": "image_path"}
for idx, nid in enumerate([i for i in AUDIO_ORDER if i in res.workflow], start=1):
    param_mapping[f"ref_audio_{idx}"] = {"match": {"node": nid, "type": "LoadAudio"}, "field": "inputs.audio"}
for idx, nid in enumerate([i for i in VIDEO_ORDER if i in res.workflow], start=1):
    param_mapping[f"ref_video_{idx}"] = {"match": {"node": nid, "type": "VHS_LoadVideo"}, "field": "inputs.video"}

template = {
    "name": "MiniMax H3 参考图生视频_文武双全（金鱼）",
    "description": (
        "金鱼分享的 MiniMax H3 综合参考工作流精简版：9 张参考图 + 3 段参考视频 + 3 段参考音频，"
        "6 个动作/速度 LoRA，SelfLift 高清二次采样，输出带音频的 mp4。"
        "原文件 101 个节点，转换时去掉了注释、预览、Reroute 与 Set/Get 中转，只留真正参与计算的节点。"
    ),
    "model_id": "minimax-h3-local",
    "category": "参考图生视频",
    "tags": ["Ref2VA", "参考图", "参考视频", "参考音频", "动作控制", "金鱼", "转换"],
    "version": "1.0.0",
    "optimal_params": {"resolution": "768原生", "duration": 5, "steps": 8, "sampler": "selflift"},
    "workflow": res.workflow,
    "param_mapping": param_mapping,
    "output_mapping": {
        "type": "video",
        "match": {"type": "VHS_VideoCombine"},
        "note": "视频输出在 ComfyUI 的 output 目录下，文件名前缀 YZ_H3_",
    },
    "notes": {
        "source": "YZ金鱼-MiniMax_H3_终极篇-文武双全v2.json（UI 格式，101 节点）",
        "conversion": "由 workflow_engine/ui_to_api.py 自动转换，转换后节点数 %d" % len(res.workflow),
        "required_nodes": [
            "MiniMaxH3ReferenceToVideo", "SelfLiftH3Sampler", "MiniMaxH3SigmaShift",
            "ModelAttentionBackend", "BlockSparseAttention", "MiniMaxChunkFeedForward",
            "MiniMaxLowVRAMAttention", "ModelPreviewOverrideKJ", "GoohaiUniversalSlider",
            "ResolutionSelector", "ComfyMathExpression", "VHS_VideoCombine", "VHS_LoadVideo",
            "GetNode/SetNode（ComfyUI-KJNodes，转换后已不需要）",
        ],
        "use_case": "多参考素材的动作/剧情短片：角色图锁形象，参考视频控动作，参考音频控口型与节奏",
        "warning": "首次使用前请在 ComfyUI 里手动跑通原版工作流，确认自定义节点与模型齐全",
    },
    "required_models": models,
}

os.makedirs(OUT_DIR, exist_ok=True)
with open(OUT, "w", encoding="utf-8") as f:
    json.dump(template, f, ensure_ascii=False, indent=2)
print("已写入:", OUT)
print("参考图节点:", images)
print("模型依赖:", [m["filename"] for m in models])
