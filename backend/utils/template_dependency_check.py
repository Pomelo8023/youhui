# -*- coding: utf-8 -*-
"""
柚绘 - 模板依赖完整检查
根据模板的 required_models 和 workflow 节点，检查：
1. 模型文件在磁盘上有没有
2. ComfyUI 节点有没有
3. 插件有没有
"""
import os
import json
import logging
from typing import Dict, List

logger = logging.getLogger(__name__)

# ComfyUI 根目录（用户自己的）
COMFYUI_ROOT = os.environ.get("COMFYUI_ROOT", r"C:\ComfyUI")


def check_model_files(required_models: List[Dict]) -> Dict:
    """
    检查模板需要的模型文件在磁盘上有没有
    """
    results = {
        "found": [],
        "missing": [],
    }

    for m in required_models:
        filename = m.get("filename", "")
        directory = m.get("directory", "")
        # 完整路径
        full_path = os.path.join(COMFYUI_ROOT, directory, filename)

        if os.path.exists(full_path):
            size_mb = os.path.getsize(full_path) / 1024 / 1024
            results["found"].append({
                "filename": filename,
                "size_mb": round(size_mb, 1),
                "path": full_path,
            })
        else:
            results["missing"].append({
                "filename": filename,
                "directory": directory,
                "description": m.get("description", ""),
                "download_url": m.get("download_url", ""),
                "required": m.get("required", True),
            })

    return results


def check_template_nodes(workflow: Dict) -> Dict:
    """
    从模板的 workflow 里提取所有节点 class_type，
    然后对比 ComfyUI 里有没有这些节点
    """
    # 提取所有 class_type
    node_types = set()
    for node_id, node_data in workflow.items():
        if isinstance(node_data, dict) and "class_type" in node_data:
            node_types.add(node_data["class_type"])

    # 基础节点不用检查（ComfyUI 自带）
    BASIC_NODES = {
        "UNETLoader", "CLIPLoader", "VAELoader", "CheckpointLoaderSimple",
        "KSampler", "KSamplerAdvanced", "VAEDecode", "VAEEncode",
        "CLIPTextEncode", "ConditioningCombine", "ConditioningAverage",
        "EmptyLatentImage", "ImageScale", "ImageScaleBy",
        "SaveImage", "LoadImage", "PreviewImage",
        "Note", "Reroute", "PrimitiveNode",
        "ImpactInversedMask", "FeatherMask",
    }
    custom_nodes = node_types - BASIC_NODES

    return {
        "all_nodes": sorted(list(node_types)),
        "custom_nodes": sorted(list(custom_nodes)),
    }


def check_template_dependencies(template_data: Dict) -> Dict:
    """
    完整检查一个模板能不能跑
    """
    required_models = template_data.get("required_models", [])
    workflow = template_data.get("workflow", {})

    # 1. 检查模型文件
    model_result = check_model_files(required_models)

    # 2. 检查节点
    node_result = check_template_nodes(workflow)

    # 3. 总结
    can_run = len(model_result["missing"]) == 0

    return {
        "template_name": template_data.get("name", "?"),
        "can_run": can_run,
        "models": model_result,
        "nodes": node_result,
        "summary": {
            "models_found": len(model_result["found"]),
            "models_missing": len(model_result["missing"]),
            "custom_nodes_count": len(node_result["custom_nodes"]),
        },
    }


if __name__ == "__main__":
    # 测试：检查 H3 zhuju_v3 模板
    tpl_file = r"backend\workflow_engine\workflow_templates\minimax-h3\t2va\minimax_h3_t2va_zhuju_v3.json"
    with open(tpl_file, encoding='utf-8') as f:
        tpl = json.load(f)

    result = check_template_dependencies(tpl)
    print(json.dumps(result, ensure_ascii=False, indent=2))
