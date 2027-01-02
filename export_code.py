# -*- coding: utf-8 -*-
"""导出前后端源码为文本包（路径自动跟随脚本位置，输出目录可用 YOUHUI_EXPORT_DIR 覆盖）"""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = Path(os.environ.get("YOUHUI_EXPORT_DIR") or (ROOT.parent / f"{ROOT.name}_代码导出"))

# 只导出代码文件，不导出工作流模板
FRONTEND_DIRS = ["src", "public"]
FRONTEND_FILES = ["package.json", "vite.config.ts", "tsconfig.json", "index.html"]

BACKEND_DIRS = ["api", "adapters", "core", "models", "modules", "utils", "domain", "configs", "services"]
BACKEND_FILES = ["main.py", "requirements.txt", "exe_entry.py"]

OTHER_FILES = ["README.md", ".gitignore", "config.json", "youhui.spec"]
OTHER_DIRS = ["src-tauri"]

IGNORE_DIRS = {
    "node_modules", "__pycache__", ".git", "dist", "build", "logs", "temp", "output", "data",
    "storage", "python_env", ".pytest_cache", "compat", "workflow_templates", "tests",
    "comfyui", "build_pyi", ".package_stage", "AI审计源码包", "target",
}
IGNORE_EXT = {
    ".pyc", ".pyo", ".exe", ".dll", ".so", ".png", ".jpg", ".jpeg", ".gif",
    ".mp4", ".mp3", ".wav", ".zip", ".7z", ".rar", ".lock",
}

# 额外排除 modules 下的纯 JSON 模板目录
SKIP_SUBDIRS = {"characters", "h3_five_mode", "workflow_library", "assets"}


def should_skip(path: Path) -> bool:
    parts = path.parts
    if any(d in parts for d in IGNORE_DIRS):
        return True
    if any(d in parts for d in SKIP_SUBDIRS):
        return True
    if path.suffix in IGNORE_EXT:
        return True
    try:
        # 排除大 JSON 模板文件（超过 5KB 的 JSON 多半是工作流）
        if path.suffix == ".json" and path.stat().st_size > 5120:
            return True
    except OSError:
        return True
    return False


def collect_files(base: Path, rel_dirs: list, rel_files: list) -> list:
    files = []
    for d in rel_dirs:
        p = base / d
        if not p.exists():
            continue
        for f in p.rglob("*"):
            if f.is_file() and not should_skip(f):
                files.append(f)
    for f in rel_files:
        p = base / f
        if p.exists() and p.is_file():
            files.append(p)
    return files


def tree(base: Path, prefix="", max_depth=3) -> str:
    lines = []
    entries = sorted(
        [e for e in base.iterdir() if e.name not in IGNORE_DIRS],
        key=lambda x: (x.is_file(), x.name),
    )
    for i, e in enumerate(entries):
        connector = "└── " if i == len(entries) - 1 else "├── "
        lines.append(prefix + connector + e.name)
        if e.is_dir() and max_depth > 0:
            extension = "    " if i == len(entries) - 1 else "│   "
            lines.append(tree(e, prefix + extension, max_depth - 1))
    return "\n".join(lines)


def export_to_txt(files: list, out_path: Path, label: str, rel_base: Path = None):
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(f"# ===== {label} 代码导出 =====\n\n")
        f.write(f"文件总数: {len(files)}\n\n")
        for i, fp in enumerate(files):
            rel = fp.relative_to(rel_base if rel_base else ROOT)
            f.write(f"\n{'=' * 60}\n")
            f.write(f"### 文件 {i + 1}/{len(files)}: {rel}\n")
            f.write(f"{'=' * 60}\n\n")
            try:
                f.write(fp.read_text(encoding="utf-8", errors="replace"))
            except Exception as exc:  # noqa: BLE001
                f.write(f"[读取失败: {exc}]")
            f.write("\n")
    size_mb = out_path.stat().st_size / 1024 / 1024
    print(f"[OK] {label}: {out_path.name} ({len(files)} 个文件, {size_mb:.2f} MB)")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    print("生成目录树...")
    (OUT / "目录树.txt").write_text(tree(ROOT, max_depth=3), encoding="utf-8")
    print("[OK] 目录树.txt")

    print("收集前端文件...")
    export_to_txt(collect_files(ROOT, FRONTEND_DIRS, FRONTEND_FILES), OUT / "1_前端代码.txt", "前端 (Vue/Vite)")

    print("收集后端文件...")
    be_base = ROOT / "backend"
    export_to_txt(collect_files(be_base, BACKEND_DIRS, BACKEND_FILES), OUT / "2_后端代码.txt", "后端 (FastAPI)", rel_base=be_base)

    print("收集其他文件...")
    export_to_txt(collect_files(ROOT, OTHER_DIRS, OTHER_FILES), OUT / "3_其他配置.txt", "其他配置 (Tauri/打包/README)")

    print(f"\n===== 完成 =====\n输出目录: {OUT}")


if __name__ == "__main__":
    main()
