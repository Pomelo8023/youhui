# -*- coding: utf-8 -*-
"""柚绘全面安全体检脚本（从任意目录运行，不再硬编码本机路径）"""
import ast
import glob
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BACKEND = ROOT / "backend"


def _iter_py_files():
    skip_dirs = {"node_modules", "__pycache__", "site-packages", "python_env", "comfyui", ".venv", "venv", "dist", "build"}
    for path in BACKEND.rglob("*.py"):
        if any(part in skip_dirs for part in path.parts):
            continue
        yield path


def run_audit() -> list:
    issues = []
    py_files = list(_iter_py_files())

    print("=" * 60)
    print(f"1. Python 语法检查（{len(py_files)} 个文件）")
    print("=" * 60)
    syntax_errors = 0
    for path in py_files:
        try:
            src = path.read_text(encoding="utf-8-sig")
            ast.parse(src)
        except SyntaxError as exc:
            issues.append(("语法错误", str(path.relative_to(BACKEND)), str(exc)))
            syntax_errors += 1
        except (OSError, UnicodeDecodeError):
            continue
    print(f"  语法错误: {syntax_errors}")

    print("\n" + "=" * 60)
    print("2. 硬编码密钥检查")
    print("=" * 60)
    key_patterns = [
        (r"sk-[a-zA-Z0-9]{20,}", "API Key"),
        (r'api_key\s*=\s*["\'][a-zA-Z0-9]{20,}["\']', "硬编码 api_key"),
        (r'password\s*=\s*["\'][^"\']{6,}["\']', "硬编码 password"),
        (r'secret\s*=\s*["\'][^"\']{8,}["\']', "硬编码 secret"),
    ]
    hardcoded = 0
    for path in py_files:
        rel = str(path.relative_to(BACKEND)).lower()
        if "test" in rel or "example" in rel:
            continue
        try:
            content = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for pat, desc in key_patterns:
            matches = re.findall(pat, content)
            if matches:
                issues.append(("硬编码密钥", str(path.relative_to(BACKEND)), desc))
                hardcoded += 1
                break
    print(f"  可疑硬编码密钥: {hardcoded}")

    print("\n" + "=" * 60)
    print("3. 裸 except / eval / exec 检查")
    print("=" * 60)
    bare_except = eval_risk = 0
    for path in py_files:
        rel = str(path.relative_to(BACKEND)).lower()
        if "test" in rel:
            continue
        try:
            content = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for i, line in enumerate(content.splitlines(), 1):
            if re.match(r"\s*except\s*:", line):
                issues.append(("裸 except", str(path.relative_to(BACKEND)), f"行 {i}"))
                bare_except += 1
        if re.search(r"(?<![\w.])(eval|exec)\s*\(", content):
            issues.append(("eval/exec", str(path.relative_to(BACKEND)), "动态执行代码"))
            eval_risk += 1
    print(f"  裸 except: {bare_except}，eval/exec: {eval_risk}")

    print("\n" + "=" * 60)
    print("4. SQL 拼接 / 过宽 CORS / 工作流 JSON")
    print("=" * 60)
    sql_risk = cors_issue = bad_json = 0
    for path in py_files:
        try:
            content = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        if re.search(r'execute\s*\(\s*["\'][^"\']*["\']\s*%', content):
            issues.append(("SQL 注入风险", str(path.relative_to(BACKEND)), "字符串 % 拼接 SQL"))
            sql_risk += 1
        if "allow_origins" in content and "allow_origins" in content and re.search(r"allow_origins\s*=\s*\[\s*[\"']\*[\"']", content):
            issues.append(("CORS 过宽", str(path.relative_to(BACKEND)), "allow_origins 含 *"))
            cors_issue += 1

    wf_root = BACKEND / "workflow_engine" / "workflow_templates"
    wf_files = list(wf_root.rglob("*.json")) if wf_root.is_dir() else []
    for path in wf_files:
        try:
            json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            issues.append(("JSON 损坏", str(path.relative_to(BACKEND)), "无法解析"))
            bad_json += 1
    print(f"  SQL 风险: {sql_risk}，CORS 风险: {cors_issue}，损坏模板: {bad_json}/{len(wf_files)}")

    print("\n" + "=" * 60)
    print("汇总")
    print("=" * 60)
    print(f"总问题数: {len(issues)}")
    by_type = {}
    for t, _f, _d in issues:
        by_type[t] = by_type.get(t, 0) + 1
    for t, c in sorted(by_type.items(), key=lambda x: -x[1]):
        print(f"  {t}: {c}")
    for t, f, d in issues[:20]:
        print(f"  [{t}] {f}: {d}")
    return issues


if __name__ == "__main__":
    os.chdir(BACKEND)
    sys.exit(1 if run_audit() else 0)
