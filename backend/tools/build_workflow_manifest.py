# -*- coding: utf-8 -*-
"""生成柚绘工作流仓库清单 workflows/manifest.json。

来源：
1. 内置模板：backend/workflow_engine/workflow_templates/ 下所有模板（repo_path 指向仓库真实路径）；
2. 社区收录：workflows/community/sources.json 登记的 MIT 作者原始工作流，
   生成前会走一遍嫁接层 + 校验，不合规直接报错，避免把坏工作流发出去。

重复执行时，内容变了的条目会自动递增 patch 版本，并把上一版 SHA 记为 base_sha256，
供客户端判断「本地是否被用户改过」。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

BACKEND_DIR = Path(__file__).resolve().parents[1]
PROJECT_ROOT = BACKEND_DIR.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from workflow_engine.updater.adapter import (  # noqa: E402
    CATEGORY_LABELS,
    MODEL_FAMILY_LABELS,
    normalize_template,
)
from workflow_engine.updater.validator import (  # noqa: E402
    sha256_bytes,
    validate_normalized_template,
)

REPO = "Pomelo8023/youhui"
BRANCH = "main"
MANIFEST_PATH = "workflows/manifest.json"
TEMPLATES_DIR = BACKEND_DIR / "workflow_engine" / "workflow_templates"
SOURCES_FILE = PROJECT_ROOT / "workflows" / "community" / "sources.json"
MANIFEST_FILE = PROJECT_ROOT / MANIFEST_PATH


def _read_json(path: Path) -> Any:
    with open(path, "r", encoding="utf-8-sig") as f:
        return json.load(f)


def _bump_patch(version: str) -> str:
    nums = [int(n) for n in re.findall(r"\d+", str(version or ""))[:3]]
    while len(nums) < 3:
        nums.append(0)
    nums[2] += 1
    return ".".join(str(n) for n in nums)


def _version_key(value: Any) -> tuple:
    parts = [int(p) for p in re.findall(r"\d+", str(value or ""))[:6]]
    return tuple(parts) if parts else (0,)


def _is_newer(a: str, b: str) -> bool:
    ka, kb = list(_version_key(a)), list(_version_key(b))
    n = max(len(ka), len(kb))
    ka += [0] * (n - len(ka))
    kb += [0] * (n - len(kb))
    return tuple(ka) > tuple(kb)


def _app_version() -> str:
    try:
        from core.version import __version__
        if __version__:
            return str(__version__)
    except Exception:  # noqa: BLE001
        pass
    return "2.2.0"


def _previous_entries(manifest_path: Path) -> Dict[str, Dict[str, Any]]:
    if not manifest_path.is_file():
        return {}
    try:
        old = _read_json(manifest_path)
    except Exception:  # noqa: BLE001
        return {}
    out: Dict[str, Dict[str, Any]] = {}
    for item in old.get("templates") or []:
        if isinstance(item, dict) and item.get("id"):
            out[str(item["id"])] = item
    return out


def _apply_versioning(entry: Dict[str, Any], data: bytes, previous: Dict[str, Any]) -> Dict[str, Any]:
    sha = sha256_bytes(data)
    entry["sha256"] = sha
    entry["size"] = len(data)
    prev = previous.get(entry["id"])
    if prev and prev.get("repo_path") == entry.get("repo_path"):
        declared = str(entry.get("version") or "1.0.0")
        prev_version = str(prev.get("version") or "1.0.0")
        if sha != prev.get("sha256"):
            # 只有内容真的变了才记录上一版 SHA 并递增版本，保证重复生成清单是幂等的
            entry["base_sha256"] = str(prev.get("sha256") or "")
            if not _is_newer(declared, prev_version):
                entry["version"] = _bump_patch(prev_version)
                entry["changelog"] = entry.get("changelog") or "工作流内容更新"
    return entry


def _build_builtin_entries(previous: Dict[str, Dict[str, Any]]) -> List[Dict[str, Any]]:
    entries: List[Dict[str, Any]] = []
    if not TEMPLATES_DIR.is_dir():
        return entries
    base_prefix = "backend/workflow_engine/workflow_templates"
    for root, dirs, files in os.walk(TEMPLATES_DIR):
        # 顶层 community/ 是自动更新运行时安装目录，清单中的社区条目由 sources.json 统一登记，
        # 不能把已安装副本再次当内置模板扫描，否则会出现重复 id。
        dirs[:] = sorted(
            d for d in dirs
            if d != "_archive"
            and not d.startswith(".")
            and not (Path(root) == TEMPLATES_DIR and d == "community")
        )
        for filename in sorted(files):
            if not filename.endswith(".json") or filename == "model_manifest.json":
                continue
            path = Path(root) / filename
            try:
                data = path.read_bytes()
                raw = json.loads(data.decode("utf-8-sig"))
            except Exception:  # noqa: BLE001
                continue
            if not isinstance(raw, dict) or not isinstance(raw.get("workflow"), dict) or not raw["workflow"]:
                continue
            rel = path.relative_to(TEMPLATES_DIR).as_posix()
            tid = rel[:-5]
            raw_cat = str(raw.get("category") or "").strip() or "other"
            entry: Dict[str, Any] = {
                "id": tid,
                "name": str(raw.get("name") or tid),
                "version": str(raw.get("version") or "1.0.0"),
                "format": "youhui-template",
                "repo_path": f"{base_prefix}/{rel}",
                "author": str(raw.get("author") or "柚绘内置"),
                "author_slug": str(raw.get("author_slug") or "youhui"),
                "source": str(raw.get("source") or "youhui-official"),
                "source_url": str(raw.get("source_url") or ""),
                "license": str(raw.get("license") or ""),
                "model_id": str(raw.get("model_id") or tid.split("/")[0]),
                "category": raw_cat,
                "category_label": CATEGORY_LABELS.get(raw_cat, raw_cat),
                "description": str(raw.get("description") or "")[:500],
                "tags": list(raw.get("tags") or []),
            }
            entries.append(_apply_versioning(entry, data, previous))
    return entries


def _build_community_entries(previous: Dict[str, Dict[str, Any]], sources_path: Path) -> List[Dict[str, Any]]:
    entries: List[Dict[str, Any]] = []
    if not sources_path.is_file():
        return entries
    sources = _read_json(sources_path)
    for item in sources.get("entries") or []:
        if not isinstance(item, dict):
            continue
        rel_path = str(item.get("repo_path") or "").replace("\\", "/").lstrip("/")
        if not rel_path or ".." in rel_path.split("/"):
            raise SystemExit(f"社区工作流 repo_path 不合法: {rel_path!r}")
        file_path = PROJECT_ROOT / rel_path
        if not file_path.is_file():
            raise SystemExit(f"社区工作流文件不存在: {rel_path}")
        data = file_path.read_bytes()
        raw = json.loads(data.decode("utf-8-sig"))
        entry = dict(item)
        entry.setdefault("format", "comfyui-workflow")
        entry.setdefault("version", "1.0.0")
        template = normalize_template(raw, entry)
        template["id"] = str(entry.get("id") or template.get("id") or "")
        check = validate_normalized_template(template, entry)
        if not check.get("ok"):
            raise SystemExit(f"社区工作流未通过嫁接层校验 [{entry.get('id')}]: {check.get('error')}")
        category = str(template.get("category") or "other")
        model_id = str(template.get("model_id") or "custom")
        entry.update({
            "name": str(template.get("name") or entry.get("name") or entry["id"]),
            "description": str(template.get("description") or entry.get("description") or "")[:500],
            "model_id": model_id,
            "model_label": MODEL_FAMILY_LABELS.get(model_id, model_id),
            "category": category,
            "category_label": CATEGORY_LABELS.get(category, category),
            "tags": list(template.get("tags") or entry.get("tags") or []),
            "author": str(entry.get("author") or template.get("author") or ""),
            "author_slug": str(entry.get("author_slug") or ""),
            "source": str(template.get("source") or entry.get("source") or ""),
            "source_url": str(entry.get("source_url") or template.get("source_url") or ""),
            "license": str(entry.get("license") or template.get("license") or ""),
        })
        entries.append(_apply_versioning(entry, data, previous))
    return entries


def build_manifest(
    *,
    templates_dir: Optional[Path] = None,
    sources_file: Optional[Path] = None,
    manifest_path: Optional[Path] = None,
    generated_at: Optional[str] = None,
) -> Dict[str, Any]:
    global TEMPLATES_DIR
    if templates_dir is not None:
        TEMPLATES_DIR = Path(templates_dir)
    previous = _previous_entries(Path(manifest_path) if manifest_path else MANIFEST_FILE)
    entries = _build_builtin_entries(previous)
    entries.extend(_build_community_entries(previous, Path(sources_file) if sources_file else SOURCES_FILE))
    entries.sort(key=lambda e: str(e.get("id") or ""))
    raw_base = f"https://raw.githubusercontent.com/{REPO}/{BRANCH}/"
    manifest: Dict[str, Any] = {
        "schema_version": 1,
        "generated_at": generated_at or datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "app_min_version": _app_version(),
        "source": {
            "repo": REPO,
            "branch": BRANCH,
            "manifest_path": MANIFEST_PATH,
            "raw_base": raw_base,
            "mirrors": [
                f"https://cdn.jsdelivr.net/gh/{REPO}@{BRANCH}/",
                f"https://github.com/{REPO}/raw/refs/heads/{BRANCH}/",
            ],
        },
        "templates": entries,
    }
    return manifest


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="生成 workflows/manifest.json")
    parser.add_argument("--out", default=str(MANIFEST_FILE), help="输出 manifest 路径")
    parser.add_argument("--sources", default=str(SOURCES_FILE), help="社区工作流登记文件")
    parser.add_argument("--check", action="store_true", help="只校验清单是否最新，不写入")
    args = parser.parse_args(argv)

    out_path = Path(args.out)
    generated_at = None
    if args.check and out_path.is_file():
        try:
            generated_at = _read_json(out_path).get("generated_at")
        except Exception:  # noqa: BLE001
            generated_at = None
    manifest = build_manifest(sources_file=Path(args.sources), manifest_path=out_path, generated_at=generated_at)
    text = json.dumps(manifest, ensure_ascii=False, indent=2) + "\n"
    if args.check:
        if not out_path.is_file() or out_path.read_text(encoding="utf-8") != text:
            print("manifest.json 不是最新，请运行 python backend/tools/build_workflow_manifest.py")
            return 1
        print(f"manifest.json 已是最新，共 {len(manifest['templates'])} 条")
        return 0
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = out_path.with_suffix(out_path.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8", newline="\n")
    os.replace(tmp, out_path)
    builtin = sum(1 for e in manifest["templates"] if e.get("format") == "youhui-template")
    community = len(manifest["templates"]) - builtin
    print(f"已生成 {out_path}：共 {len(manifest['templates'])} 条（内置 {builtin}，社区 {community}）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
