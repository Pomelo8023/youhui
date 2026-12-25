# -*- coding: utf-8 -*-
r"""
柚绘 - 一次性给全库模板补契约 / 档位（跑批工具）

用法（在 backend 目录下）：
    & "..\python_env\python.exe" tools\build_contracts.py --dry-run
    & "..\python_env\python.exe" tools\build_contracts.py

做的事：
1. 读每个模板 JSON 的 workflow，跑 core.workflow_contract.analyze 生成契约
2. 没手动定档的（manual_tier 为空）用契约算出来的档位覆盖 tier
3. 已声明的 param_mapping 不覆盖，只补缺失的推断项
4. 契约写回同一份 JSON（保持其它字段不变）
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from typing import Any, Dict, List

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from core.workflow_contract import analyze  # noqa: E402

TEMPLATE_DIR = os.path.join(BACKEND_DIR, "workflow_engine", "workflow_templates")


def iter_template_files(root: str) -> List[str]:
    files: List[str] = []
    for base, _dirs, names in os.walk(root):
        for name in names:
            if name.endswith(".json"):
                files.append(os.path.join(base, name))
    return sorted(files)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--template-dir", default=TEMPLATE_DIR)
    args = parser.parse_args()

    files = iter_template_files(args.template_dir)
    if args.limit:
        files = files[: args.limit]

    tier_count: Dict[str, int] = {}
    changed = 0
    executable_count = 0
    failed: List[str] = []

    for path in files:
        rel = os.path.relpath(path, args.template_dir).replace(os.sep, "/")
        try:
            with open(path, encoding="utf-8") as f:
                template: Dict[str, Any] = json.load(f)
        except Exception as exc:
            failed.append(f"{rel}: 读取失败 {exc}")
            continue

        workflow = template.get("workflow")
        if not isinstance(workflow, dict) or not workflow:
            failed.append(f"{rel}: 没有 workflow")
            continue

        contract = analyze(workflow, template)
        if not contract.get("ok"):
            failed.append(f"{rel}: 解析失败 {contract.get('warnings')}")
            continue

        manual_tier = template.get("manual_tier")
        if manual_tier in ("fast", "standard", "high_quality"):
            template["tier"] = manual_tier
            template["tier_source"] = "manual"
        else:
            template["tier"] = contract["tier"]
            template["tier_source"] = "auto"

        template["tier_reason"] = contract["tier_reason"]
        template["tier_confidence"] = contract["tier_confidence"]
        template["purpose"] = template.get("purpose") or contract["purpose"]
        template["contract"] = contract
        template["executable"] = contract["executable"]
        template["blocked_reason"] = contract["blocked_reason"][:5]

        # 只补缺失的映射，不动已声明/已修正的
        existing_mapping = template.get("param_mapping") or {}
        merged = dict(existing_mapping)
        for key, value in (contract.get("param_mapping") or {}).items():
            if key not in merged:
                merged[key] = value
        template["param_mapping"] = merged

        if not template.get("output_mapping") and contract.get("output_mapping"):
            template["output_mapping"] = contract["output_mapping"]

        tier_count[template["tier"]] = tier_count.get(template["tier"], 0) + 1
        if template["executable"]:
            executable_count += 1

        if not args.dry_run:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(template, f, ensure_ascii=False, indent=2)
            changed += 1

    print(f"模板总数: {len(files)}")
    print(f"档位分布: {tier_count}")
    print(f"可执行: {executable_count}  需修复: {sum(tier_count.values()) - executable_count}")
    print(f"{'【dry-run】' if args.dry_run else '已写入'}: {0 if args.dry_run else changed}")
    if failed:
        print(f"失败 {len(failed)} 个:")
        for item in failed[:20]:
            print("  -", item)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
