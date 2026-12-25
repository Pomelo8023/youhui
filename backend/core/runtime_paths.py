# -*- coding: utf-8 -*-
"""运行时资源路径

开发时资源就在 backend/ 下；打包成 exe 后 PyInstaller 会把数据解到临时目录
（_MEIPASS），那个目录退出即删，往里写东西（比如导入工作流模板）重启就丢。
所以凡是"既要读内置资源、又会被用户写入"的目录，都统一走这里：
落盘在 exe 同级目录，首次启动从内嵌资源播种（只补缺失文件，不覆盖用户改动）。
"""

import shutil
import sys
from pathlib import Path


def is_frozen() -> bool:
    """是否为 PyInstaller 打包运行"""
    return bool(getattr(sys, "frozen", False))


def app_root() -> Path:
    """可写根目录：打包后是 exe 所在目录，开发时是 backend/"""
    if is_frozen():
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def bundle_root() -> Path:
    """内嵌只读资源根目录：打包后是 _MEIPASS，开发时同 app_root"""
    if is_frozen():
        return Path(getattr(sys, "_MEIPASS", app_root()))
    return app_root()


def _seed_missing(src: Path, dst: Path) -> None:
    if not src.is_dir():
        return
    for item in src.rglob("*"):
        if item.is_dir():
            continue
        out = dst / item.relative_to(src)
        if out.exists():
            continue
        out.parent.mkdir(parents=True, exist_ok=True)
        try:
            shutil.copy2(item, out)
        except OSError:
            # 单个文件复制失败不该拖垮启动
            pass


def writable_dir(rel_path: str) -> Path:
    """返回可写资源目录（相对 backend 根），必要时从内嵌资源播种"""
    target = app_root() / rel_path
    if is_frozen():
        _seed_missing(bundle_root() / rel_path, target)
    target.mkdir(parents=True, exist_ok=True)
    return target


def workflow_templates_dir() -> Path:
    """工作流模板目录（用户导入的模板要能长期保存）"""
    return writable_dir("workflow_engine/workflow_templates")


def project_templates_dir() -> Path:
    """项目模板目录"""
    return writable_dir("data/templates")


def config_path() -> Path:
    """config.json 的落盘位置

    打包后 config.json 若留在 _MEIPASS 就是只读且一次性的，
    改端口/ComfyUI 路径全都保存不了。这里落到 exe 同级，首次从内嵌配置播种。
    """
    target = app_root() / "config.json"
    if is_frozen() and not target.exists():
        src = bundle_root() / "config.json"
        if src.is_file():
            try:
                shutil.copy2(src, target)
            except OSError:
                pass
    return target
