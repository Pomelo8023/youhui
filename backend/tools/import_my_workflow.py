# -*- coding: utf-8 -*-
r"""
把任意 ComfyUI 工作流变成柚绘可用模板。

支持两种输入：
  - UI 格式（ComfyUI 里"导出"的那份，有 nodes / links）
  - API 格式（"Save (API Format)" 导出的，节点是 id -> {class_type, inputs}）

用法（在 backend 目录）：
    & "..\python_env\python.exe" tools\import_my_workflow.py 我的工作流.json
    & "...\python.exe" tools\import_my_workflow.py x.json --model wan2.2 --mode i2v --name 我的图生视频
    & "...\python.exe" tools\import_my_workflow.py x.json --dry-run

落盘位置：workflow_templates/<model>/<mode>/<name>.json
之后它会自动出现在模板库、模型列表和生成链路里（不需要改代码）。
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from typing import Any, Dict, List, Optional

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

TEMPLATE_DIR = os.path.join(BACKEND_DIR, "workflow_engine", "workflow_templates")


def _slug(text: str, fallback: str = "template") -> str:
    text = (text or "").strip()
    text = re.sub(r"[\s/\\:*?\"<>|]+", "_", text)
    # 点号要保留：模型目录叫 wan2.2 / sd3.5，不能变成 wan22
    text = re.sub(r"[^\w\u4e00-\u9fa5.\-]+", "", text)
    return text.strip(".") [:60] or fallback


def _load_source(path: str) -> Dict[str, Any]:
    with open(path, encoding="utf-8-sig") as f:
        data = json.load(f)
    if not isinstance(data, dict):
        raise ValueError("JSON 顶层不是对象")
    return data


def _to_api(data: Dict[str, Any]) -> tuple:
    """返回 (api_workflow, notes)"""
    notes: List[str] = []
    # 已经是 API 格式：键是节点 id，值是 {class_type, inputs}
    sample = next((v for v in data.values() if isinstance(v, dict)), None)
    if sample and "class_type" in sample:
        return {str(k): v for k, v in data.items() if isinstance(v, dict)}, ["输入是 API 格式，直接使用"]

    if isinstance(data.get("prompt"), dict):
        return {str(k): v for k, v in data["prompt"].items() if isinstance(v, dict)}, ["读取 wrapper.prompt"]

    # 柚绘自己的模板文件（{workflow, param_mapping, ...}），照搬 workflow 与映射
    inner = data.get("workflow")
    if isinstance(inner, dict) and any(isinstance(v, dict) and v.get("class_type") for v in inner.values()):
        return {str(k): v for k, v in inner.items() if isinstance(v, dict)}, ["输入是柚绘模板，复用其中的 workflow"]

    if "nodes" not in data:
        raise ValueError("既不是 UI 格式（缺 nodes）也不是 API 格式（节点缺 class_type），"
                         "请在 ComfyUI 里用「Save (API Format)」重新导出")

    from workflow_engine.ui_to_api import convert_ui_to_api, expand_subgraphs

    ui = data
    if any(node.get("type") in ("NewSubgraph", "Subgraph") for node in data.get("nodes") or []):
        ui, sub_notes = expand_subgraphs(data)
        notes.extend(sub_notes or [])
    result = convert_ui_to_api(ui)
    notes.extend(getattr(result, "warnings", []) or [])
    workflow = getattr(result, "workflow", None) or {}
    if not workflow:
        raise ValueError("转换后没有节点，可能是空工作流或节点全被丢弃")
    return {str(k): v for k, v in workflow.items()}, notes


def _fill_contract(template: Dict[str, Any]) -> Dict[str, Any]:
    """补契约、档位、映射、可执行标记（与 build_contracts 同源）"""
    from core.workflow_contract import analyze

    contract = analyze(template["workflow"], template)
    template["contract"] = contract
    template.setdefault("tier", contract.get("tier", "standard"))
    template["tier_source"] = template.get("tier_source") or "auto"
    template["tier_reason"] = contract.get("tier_reason", [])
    template["tier_confidence"] = contract.get("tier_confidence", "")
    template["purpose"] = template.get("purpose") or contract.get("purpose") or "基础生成"
    template["executable"] = contract.get("executable", True)
    template["blocked_reason"] = (contract.get("blocked_reason") or [])[:5]

    merged = dict(template.get("param_mapping") or {})
    for key, value in (contract.get("param_mapping") or {}).items():
        merged.setdefault(key, value)
    template["param_mapping"] = merged
    if not template.get("output_mapping") and contract.get("output_mapping"):
        template["output_mapping"] = contract["output_mapping"]
    return contract


def _required_models(workflow: Dict[str, Any]) -> List[str]:
    """从 Loader 节点的控件值里抽依赖的模型文件"""
    keys = {
        "ckpt_name", "unet_name", "clip_name", "clip_name1", "clip_name2", "clip_name3",
        "vae_name", "lora_name", "lora_01", "lora_02", "lora_03", "control_net_name",
        "upscale_model", "model_name", "audio_encoder_name",
    }
    models: List[str] = []
    for node in workflow.values():
        if not isinstance(node, dict):
            continue
        for key, value in (node.get("inputs") or {}).items():
            if key in keys and isinstance(value, str) and value and value not in models:
                models.append(value)
    return models


def import_workflow(path: str, model: str = "custom", mode: str = "edit",
                    name: str = "", dry_run: bool = False, force: bool = False) -> Dict[str, Any]:
    data = _load_source(path)
    workflow, notes = _to_api(data)

    stem = os.path.splitext(os.path.basename(path))[0]
    template_id_name = _slug(name or stem)
    model_dir = _slug(model, "custom")
    mode_dir = _slug(mode, "edit")

    template: Dict[str, Any] = {
        "id": f"{model_dir}/{mode_dir}/{template_id_name}",
        "name": name or stem,
        "model_id": model_dir,
        "category": mode_dir,
        "source": "imported",
        "description": f"从 {os.path.basename(path)} 导入",
        "workflow": workflow,
        "nodes_count": len(workflow),
        "version": "1.0.0",
    }
    # 源文件自带映射/io 的（例如直接再导一个柚绘模板）先保留，缺的再由契约补齐
    if isinstance(data.get("param_mapping"), dict) and data["param_mapping"]:
        template["param_mapping"] = data["param_mapping"]
    if isinstance(data.get("output_mapping"), dict) and data["output_mapping"]:
        template["output_mapping"] = data["output_mapping"]
    _fill_contract(template)

    from workflow_engine.template_io import derive_io

    io = derive_io(template)
    template["io"] = io.to_dict()
    template["required_models"] = _required_models(workflow)

    target_dir = os.path.join(TEMPLATE_DIR, model_dir, mode_dir)
    target_path = os.path.join(target_dir, f"{template_id_name}.json")
    exists = os.path.isfile(target_path)

    result = {
        "ok": True,
        "template_id": template["id"],
        "target": target_path,
        "nodes": len(workflow),
        "executable": template["executable"],
        "blocked_reason": template["blocked_reason"],
        "io": template["io"],
        "required_models": template["required_models"],
        "notes": notes,
        "overwrote": exists,
        "written": False,
    }

    if exists and not force:
        result["ok"] = False
        result["error"] = f"模板已存在：{target_path}（加 --force 覆盖）"
        return result

    if dry_run:
        return result

    os.makedirs(target_dir, exist_ok=True)
    with open(target_path, "w", encoding="utf-8") as f:
        json.dump(template, f, ensure_ascii=False, indent=2)
    result["written"] = True
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description="导入 ComfyUI 工作流到柚绘模板库")
    parser.add_argument("input", help="工作流 JSON 路径（UI 或 API 格式）")
    parser.add_argument("--model", default="custom", help="模型目录名，如 wan2.2 / qwen-image")
    parser.add_argument("--mode", default="edit", help="模式目录名，如 t2v / i2v / edit")
    parser.add_argument("--name", default="", help="模板名（默认取文件名）")
    parser.add_argument("--dry-run", action="store_true", help="只检查不落盘")
    parser.add_argument("--force", action="store_true", help="覆盖同名模板")
    args = parser.parse_args()

    if not os.path.isfile(args.input):
        print(f"文件不存在: {args.input}")
        return 2

    try:
        result = import_workflow(args.input, args.model, args.mode, args.name,
                                 dry_run=args.dry_run, force=args.force)
    except Exception as exc:  # noqa: BLE001
        print(f"导入失败: {exc}")
        return 1

    if not result.get("ok"):
        print(result.get("error"))
        return 1

    io = result["io"]
    print(f"模板 id      : {result['template_id']}")
    print(f"节点数       : {result['nodes']}")
    print(f"可执行       : {'是' if result['executable'] else '否'}")
    if result["blocked_reason"]:
        for reason in result["blocked_reason"]:
            print(f"  ! {reason}")
    print(f"io           : prompt={io['prompt']} seed={io['seed']} size={io['size']} "
          f"frames={io['frames']} refs={io['ref_images']} "
          f"first={io['first_frame']} last={io['last_frame']} media={io['media']} out={io['output']}")
    if result["required_models"]:
        print(f"依赖模型     : {len(result['required_models'])} 个")
        for item in result["required_models"][:8]:
            print(f"  - {item}")
    if result["notes"]:
        print("转换说明     :")
        for note in result["notes"][:8]:
            print(f"  - {note}")
    print(f"{'[dry-run] ' if args.dry_run else ''}{'已写入' if result['written'] else '未写入'}: {result['target']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
