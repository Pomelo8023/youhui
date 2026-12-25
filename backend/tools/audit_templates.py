# -*- coding: utf-8 -*-
r"""
模板库自检：结构、可执行性、参数映射、档位、重复、引用。

用法（在 backend 目录下）：
    & "..\python_env\python.exe" tools\audit_templates.py
    & "..\python_env\python.exe" tools\audit_templates.py --strict

只读，不改任何文件。退出码 0 = 没有硬问题，1 = 有硬问题（--strict 时告警也算）。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from typing import Any, Dict, List

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

TEMPLATE_DIR = os.path.join(BACKEND_DIR, "workflow_engine", "workflow_templates")
UUID_LEN = 36

# 这两套参数全塞在一个自定义节点的内嵌 JSON 里（或根本没有文本入参），
# 注入点无法用 param_mapping 表达，属于人工操作型模板，不当作问题。
MANUAL_ONLY_TEMPLATES: Dict[str, str] = {
    "cosyvoice/tts/cosyvoice3_tts_sts.json": "多分支演示流，输入全是音频，无文本参数",
    "minimax-h3/edit/minimaxh3_09.json": "参数在 JZL_MiniMaxVideoEdit 的 manager_settings 内嵌 JSON 里",
}


def is_uuid(value: Any) -> bool:
    return isinstance(value, str) and len(value) == UUID_LEN and value.count("-") == 4


def _comfyui_url() -> str:
    try:
        from core.config import get_config
        return get_config().comfyui_url or "http://127.0.0.1:8188"
    except Exception:  # noqa: BLE001
        return "http://127.0.0.1:8188"


def iter_templates() -> List[str]:
    files: List[str] = []
    for base, dirs, names in os.walk(TEMPLATE_DIR):
        dirs[:] = [d for d in dirs if not d.startswith("_")]
        for name in names:
            if name.endswith(".json") and name != "model_manifest.json":
                files.append(os.path.join(base, name))
    return sorted(files)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--strict", action="store_true", help="把告警也当成失败")
    args = parser.parse_args()

    problems: List[str] = []
    warnings: List[str] = []
    by_hash: Dict[str, List[str]] = {}
    tiers: Dict[str, int] = {}
    manual: List[str] = []
    total_bytes = 0
    files = iter_templates()

    for path in files:
        rel = os.path.relpath(path, TEMPLATE_DIR).replace(os.sep, "/")
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
        except Exception as exc:
            problems.append(f"{rel}: JSON 读不了 {exc}")
            continue

        total_bytes += os.path.getsize(path)
        workflow = data.get("workflow")
        if not isinstance(workflow, dict) or not workflow:
            problems.append(f"{rel}: 没有 workflow")
            continue

        for nid, node in workflow.items():
            if not isinstance(node, dict):
                problems.append(f"{rel}: 节点 {nid} 不是 dict")
                continue
            cls = node.get("class_type")
            if not cls:
                problems.append(f"{rel}: 节点 {nid} 缺 class_type")
            elif is_uuid(cls):
                problems.append(f"{rel}: 节点 {nid} class_type 是 UUID")
            if not isinstance(node.get("inputs"), dict):
                problems.append(f"{rel}: 节点 {nid} inputs 不是具名字典")

        if data.get("executable") is False:
            problems.append(f"{rel}: 标记不可执行 {data.get('blocked_reason')}")

        # 位置式控件归位后再校验映射，否则老模板会全被误判
        norm_workflow = workflow
        norm_warnings: List[str] = []
        try:
            from workflow_engine.widget_normalizer import has_positional_widgets, normalize
            from workflow_engine.widget_schema import ComfySchemaProvider
            from workflow_engine.workflow_engine import normalize_param_mapping

            if has_positional_widgets(workflow):
                # ComfyUI 在线时能拉到 /object_info，自定义节点的控件顺序会被自动补齐
                _provider = ComfySchemaProvider(_comfyui_url())
                norm_workflow, norm_warnings, _ = normalize(workflow, schema_provider=_provider)
                for item in norm_warnings[:2]:
                    warnings.append(f"{rel}: {item}")
        except Exception as exc:  # noqa: BLE001
            warnings.append(f"{rel}: 控件归位失败 {exc}")

        mapping = data.get("param_mapping")
        if not mapping:
            if rel in MANUAL_ONLY_TEMPLATES:
                manual.append(f"{rel}: {MANUAL_ONLY_TEMPLATES[rel]}")
            else:
                warnings.append(f"{rel}: 没有 param_mapping，参数注入会失效")
        elif isinstance(mapping, dict):
            for param, rule in mapping.items():
                if not isinstance(rule, dict):
                    problems.append(f"{rel}: param_mapping.{param} 不是对象")
                    continue
                rule = normalize_param_mapping(rule)
                node_id = str((rule.get("match") or {}).get("node", ""))
                field = rule.get("field") or ""
                if not node_id:
                    warnings.append(f"{rel}: param_mapping.{param} 只能按类型/标题定位，多个同类节点时可能注入错")
                    continue
                if node_id not in norm_workflow:
                    problems.append(f"{rel}: param_mapping.{param} 指向不存在的节点 {node_id}")
                    continue
                if rule.get("apply"):
                    continue
                if field.startswith("inputs."):
                    key = field[len("inputs."):]
                    if key not in (norm_workflow[node_id].get("inputs") or {}):
                        # 模板在 ComfyUI 里仍能跑（用控件自带默认值），只是这个参数注不进去
                        warnings.append(
                            f"{rel}: 参数 {param} 的字段 {field} 在节点 {node_id} 不存在，会退回模板默认值"
                        )
        tier = data.get("tier")
        tiers[tier] = tiers.get(tier, 0) + 1
        if tier not in ("fast", "standard", "high_quality"):
            warnings.append(f"{rel}: 档位异常 {tier!r}")

        # 目录名和 model_id 要能对上（qwen-image-2511 这类带后缀的单独放行）
        model_dir = rel.split("/")[0]
        model_id = data.get("model_id")
        if model_id and not (model_id == model_dir or model_dir.startswith(model_id)
                             or model_id.startswith(model_dir)):
            warnings.append(f"{rel}: model_id {model_id!r} 与目录 {model_dir!r} 不一致")

        digest = hashlib.sha256(
            json.dumps(workflow, sort_keys=True, ensure_ascii=False).encode()
        ).hexdigest()
        by_hash.setdefault(digest, []).append(rel)

    for digest, group in by_hash.items():
        if len(group) > 1:
            problems.append(f"内容完全重复: {group}")

    # 档位表引用的文件必须存在
    tiers_path = os.path.join(BACKEND_DIR, "workflow_engine", "model_tiers.json")
    if os.path.isfile(tiers_path):
        with open(tiers_path, encoding="utf-8") as f:
            tier_cfg = json.load(f)
        for model, cfg in tier_cfg.items():
            if model.startswith("_") or not isinstance(cfg, dict):
                continue
            for mode, mapping in cfg.items():
                if not isinstance(mapping, dict):
                    continue
                for tier, name in mapping.items():
                    if not isinstance(name, str) or name.startswith("待导入"):
                        continue
                    if not os.path.isfile(os.path.join(TEMPLATE_DIR, model, mode, name)):
                        problems.append(f"model_tiers 指向不存在的模板: {model}/{mode}/{tier} -> {name}")

    print(f"模板 {len(files)} 个，{total_bytes / 1024 / 1024:.2f} MB")
    print(f"档位分布 {tiers}")
    print(f"硬问题 {len(problems)} 条，告警 {len(warnings)} 条")
    for item in problems[:30]:
        print("  ✗", item)
    for item in manual:
        print("  -", item)

    # 告警按模板聚合，别刷一屏
    grouped: Dict[str, List[str]] = {}
    for item in warnings:
        rel, _, detail = item.partition(": ")
        grouped.setdefault(rel, []).append(detail)
    for rel, details in list(grouped.items())[:12]:
        head = details[0] if len(details) == 1 else f"{details[0]} 等 {len(details)} 条"
        print("  !", f"{rel}: {head}")
    if len(grouped) > 12:
        print(f"  ! 另有 {len(grouped) - 12} 个模板有告警")

    return 1 if problems or (args.strict and warnings) else 0


if __name__ == "__main__":
    raise SystemExit(main())

