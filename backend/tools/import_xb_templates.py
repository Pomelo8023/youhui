# -*- coding: utf-8 -*-
r"""
把机智罗 XB_ToolBox 的最新工作流批量导入柚绘模板库。

用法（在 backend 目录下）：
    & "..\python_env\python.exe" tools\import_xb_templates.py --index %TEMP%\xb_index.json
    & "..\python_env\python.exe" tools\import_xb_templates.py --index ... --only qwen2512_01,flux2_03
    & "..\python_env\python.exe" tools\import_xb_templates.py --index ... --dry-run

做的事：
1. 读上游 index.zh.json，逐个下载 data/<name>.json（本机 SSL 证书链有问题，用 curl -k）
2. 用 ui_to_api 把 UI 格式转成 API 格式（含子图展开）
3. 做结构体检：节点必须具名、class_type 不能是 UUID
4. 按上游分类写进 workflow_templates/<模型>/<模式>/<上游名>.json
5. 打印每个文件的节点数、参数、输出，失败项单独列出

契约 / 档位 / param_mapping 不在这里写，导完跑 tools\build_contracts.py 统一补。
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from typing import Any, Dict, List, Optional, Tuple

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from workflow_engine.ui_to_api import convert_ui_to_api  # noqa: E402
from workflow_engine.widget_normalizer import has_positional_widgets, normalize  # noqa: E402

TEMPLATE_DIR = os.path.join(BACKEND_DIR, "workflow_engine", "workflow_templates")
RAW_BASE = "https://raw.githubusercontent.com/wjluoxiao/XB_ToolBox/main/jzl_workflows/data"

# 上游分类 -> (模型目录, 标签)
CATEGORY_MODEL = {
    "Anima": ("anima", "anima"),
    "Boogu-image": ("boogu", "boogu"),
    "Flux-2": ("flux2", "flux2"),
    "Flux-3": ("flux3", "flux3"),
    "Krea-2": ("krea2", "krea2"),
    "MiniMax-H3": ("minimax-h3", "minimax-h3"),
    "MiniMax-Music": ("minimax-music", "minimax-music"),
    "MiniMax-image": ("minimax-image", "minimax-image"),
    "Moss-image": ("moss-image", "moss-image"),
    "Qwen-image-2.1": ("qwen-image-2.1", "qwen-image"),
    "Qwen-image-2511": ("qwen-image-2511", "qwen-image"),
    "Qwen-image-2512": ("qwen-image", "qwen-image"),
    "RelayVSR": ("relayvsr", "relayvsr"),
    "SeeThrough": ("seethrough", "seethrough"),
    "YuE2": ("yue2", "yue2"),
    "Z-image": ("z-image", "z-image"),
}

# 标题关键词 -> 模式目录（按顺序匹配，先到先得）
MODE_RULES: List[Tuple[str, str]] = [
    ("歌曲翻唱", "cover"),
    ("歌曲创作", "music"),
    ("视频放大", "upscale"),
    ("图层拆解", "layer"),
    ("人物替换", "swap"),
    ("视频全能编辑", "edit"),
    ("多参考", "ref2va"),
    ("ref2va", "ref2va"),
    ("fl2va", "fl2va"),
    ("文图生视频", "fl2va"),
    ("文生视频", "t2v"),
    ("局部重绘", "inpaint"),
    ("换脸", "faceswap"),
    ("图片扩展", "expand"),
    ("图像扩展", "expand"),
    ("全景", "panorama"),
    ("96视角", "view"),
    ("单视角", "view"),
    ("多角度", "view"),
    ("多Lora", "lora"),
    ("控制生图", "control"),
    ("控制文生图", "control"),
    ("姿态控制", "control"),
    ("多模态控制", "control"),
    ("18风格", "style"),
    ("十种风格", "style"),
    ("风格复刻", "style"),
    ("多图编辑", "edit"),
    ("双图编辑", "edit"),
    ("三图编辑", "edit"),
    ("单图编辑", "edit"),
    ("图片编辑", "edit"),
    ("图生图", "i2i"),
    ("手绘生图", "t2i"),
    ("文生图", "t2i"),
]

# 二次采样版本单独标一下，文件名里也带 2pass
TWO_PASS_HINTS = ("二次采样", "SelfLift")


def pick_mode(title: str) -> str:
    for key, mode in MODE_RULES:
        if key in title:
            return mode
    return "misc"


def download(name: str, cache_dir: str) -> Optional[str]:
    path = os.path.join(cache_dir, f"{name}.json")
    if os.path.isfile(path) and os.path.getsize(path) > 500:
        return path
    url = f"{RAW_BASE}/{name}.json"
    proc = subprocess.run(
        ["curl.exe", "-k", "-L", "-s", "-o", path, url],
        capture_output=True,
    )
    if proc.returncode != 0 or not os.path.isfile(path) or os.path.getsize(path) < 500:
        return None
    return path


def structure_ok(workflow: Dict[str, Any]) -> Tuple[bool, str]:
    if not isinstance(workflow, dict) or not workflow:
        return False, "空工作流"
    for nid, node in workflow.items():
        if not isinstance(node, dict):
            return False, f"节点 {nid} 不是 dict"
        cls = node.get("class_type")
        if not cls:
            return False, f"节点 {nid} 缺 class_type"
        if len(str(cls)) == 36 and str(cls).count("-") == 4:
            return False, f"节点 {nid} class_type 是 UUID"
        if not isinstance(node.get("inputs"), dict):
            return False, f"节点 {nid} inputs 不是 dict"
    return True, ""


MODEL_KEYS = {
    "UNETLoader": ("unet_name", "diffusion_models"),
    "CheckpointLoaderSimple": ("ckpt_name", "checkpoints"),
    "CLIPLoader": ("clip_name", "text_encoders"),
    "DualCLIPLoader": ("clip_name1", "text_encoders"),
    "VAELoader": ("vae_name", "vae"),
    "LoraLoaderModelOnly": ("lora_name", "loras"),
    "LoraLoader": ("lora_name", "loras"),
}


def collect_models(workflow: Dict[str, Any]) -> List[Dict[str, str]]:
    found: Dict[str, Dict[str, str]] = {}
    for node in workflow.values():
        cls = node.get("class_type")
        spec = MODEL_KEYS.get(cls)
        if not spec:
            continue
        field, comfy_dir = spec
        value = (node.get("inputs") or {}).get(field)
        if isinstance(value, str) and value and value not in found:
            found[value] = {
                "name": os.path.basename(value.replace("\\", "/")),
                "path": value,
                "comfyui_dir": comfy_dir,
                "node_type": cls,
                "source": "机智罗 XB_ToolBox",
                "url": "",
                "size_gb": 0,
            }
    return list(found.values())


def build_template(meta: Dict[str, Any], workflow: Dict[str, Any], model_id: str,
                   category: str, source_url: str) -> Dict[str, Any]:
    title = meta.get("title") or meta.get("name")
    desc = meta.get("description") or title
    return {
        "name": meta["name"],
        "description": desc,
        "model_id": model_id,
        "category": category,
        "tags": list(meta.get("tags") or []) + [model_id],
        "version": "1.0.0",
        "source": f"机智罗 XB_ToolBox / {title}",
        "source_url": source_url,
        "source_date": meta.get("date"),
        "optimal_params": {},
        "workflow": workflow,
        "param_mapping": {},
        "output_mapping": {},
        "required_models": collect_models(workflow),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--index", required=True, help="本地 index.zh.json 路径")
    parser.add_argument("--only", default="", help="只导这几个上游 name，逗号分隔")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    with open(args.index, encoding="utf-8") as f:
        index = json.load(f)
    only = {x.strip() for x in args.only.split(",") if x.strip()}

    cache_dir = os.path.join(tempfile.gettempdir(), "xb_workflows")
    os.makedirs(cache_dir, exist_ok=True)

    written: List[str] = []
    skipped: List[str] = []
    failed: List[str] = []

    for cat in index:
        cat_title = cat.get("title")
        mapping = CATEGORY_MODEL.get(cat_title)
        if not mapping:
            skipped.append(f"{cat_title}: 未配置模型目录")
            continue
        model_dir, model_id = mapping

        for meta in cat.get("templates") or []:
            name = meta.get("name")
            if only and name not in only:
                continue
            title = meta.get("title") or name
            mode = pick_mode(title)
            if any(h in title for h in TWO_PASS_HINTS):
                mode = f"{mode}_2pass"

            rel = f"{model_dir}/{mode}/{name}.json"
            out_path = os.path.join(TEMPLATE_DIR, rel.replace("/", os.sep))

            raw_path = download(name, cache_dir)
            if not raw_path:
                failed.append(f"{name}: 下载失败")
                continue

            try:
                with open(raw_path, encoding="utf-8") as f:
                    ui = json.load(f)
            except Exception as exc:
                failed.append(f"{name}: 读取失败 {exc}")
                continue

            result = convert_ui_to_api(ui)
            if not result:
                failed.append(f"{name}: 转换失败 {result.warnings[:3]}")
                continue

            workflow = result.workflow
            if has_positional_widgets(workflow):
                workflow, norm_warnings, moved = normalize(workflow)
                positional = has_positional_widgets(workflow)
                if positional:
                    failed.append(f"{name}: 仍有位置式控件未归位（需要 ComfyUI object_info）")
                    continue

            ok, why = structure_ok(workflow)
            if not ok:
                failed.append(f"{name}: 结构不合格 {why}")
                continue

            template = build_template(
                meta, workflow, model_id, mode, f"{RAW_BASE}/{name}.json"
            )

            if not args.dry_run:
                os.makedirs(os.path.dirname(out_path), exist_ok=True)
                with open(out_path, "w", encoding="utf-8") as f:
                    json.dump(template, f, ensure_ascii=False, indent=2)

            written.append(f"{rel}  nodes={len(workflow)} models={len(template['required_models'])}")

    print(f"导入 {len(written)} 个，跳过 {len(skipped)} 个，失败 {len(failed)} 个")
    for line in written:
        print("  +", line)
    for line in skipped:
        print("  ~", line)
    for line in failed:
        print("  !", line)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
