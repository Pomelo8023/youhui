# -*- mode: python ; coding: utf-8 -*-
"""柚绘后端打包配置（onefile，PyInstaller）——Tauri 内嵌用

在 backend 目录执行：
    python -m PyInstaller backend.spec --distpath ../build_pyi --workpath ../build_pyi/work
产物：build_pyi/backend.exe，复制到 src-tauri/resources/backend.exe

入口用 main.py（不是 exe_entry.py）：exe_entry 会自动开浏览器、自动挑端口，
而 Tauri 需要它老老实实监听自己传进来的 --host/--port。
"""
import os

from PyInstaller.utils.hooks import collect_submodules

project_root = os.path.abspath(".")

# 和后端其他 spec 保持一致：动态 import（适配器/插件/路由）靠静态分析抓不全，
# 漏一个就是运行期 "No module named xxx"，所以整包收集
_auto = (
    collect_submodules('api')
    + collect_submodules('utils')
    + collect_submodules('adapters')
    + collect_submodules('core')
    + collect_submodules('modules')
    + collect_submodules('repositories')
    + collect_submodules('services')
    + collect_submodules('domain')
    + collect_submodules('workflow_engine')
    + ['yuhui_app']
)

def _walk_pkg_modules(rel_dir: str) -> list:
    """按文件系统遍历子包 .py（collect_submodules 对无 __init__.py 的父目录会返回 0）"""
    found = []
    base = os.path.join(project_root, rel_dir)
    for root, _dirs, files in os.walk(base):
        for fn in files:
            if not fn.endswith('.py'):
                continue
            rel = os.path.relpath(os.path.join(root, fn), project_root)
            parts = rel[:-3].replace('\\', '/').split('/')
            if parts[-1] == '__init__':
                parts = parts[:-1]
            if parts:
                found.append('.'.join(parts))
    return found


# h3_five_mode / workflow_library 下都是纯逻辑模块；collect_submodules 因上层无 __init__.py 漏收集，
# 导致打包后 api/workflows.py 报 "No module named 'h3_five_mode'"（线上实测 500）。
_extra_pure_modules = (
    _walk_pkg_modules('modules/h3_five_mode')
    + _walk_pkg_modules('modules/workflow_library')
    + ['h3_frame_math']
)

hiddenimports = sorted(set(_auto + _extra_pure_modules + [
    'uvicorn',
    'uvicorn.logging',
    'uvicorn.loops',
    'uvicorn.loops.auto',
    'uvicorn.protocols',
    'uvicorn.protocols.http',
    'uvicorn.protocols.http.auto',
    'uvicorn.protocols.http.h11_impl',
    'uvicorn.protocols.websockets',
    'uvicorn.protocols.websockets.auto',
    'uvicorn.lifespan',
    'uvicorn.lifespan.on',
    'fastapi',
    'starlette',
    'pydantic',
    'anyio',
    'websocket',
    'segno',
]))

# 可选资源：文件不存在就别塞进 datas，否则打包直接报错。
# 注意：绝不打包 config.json，避免把本机配置、访问令牌和密钥带进 EXE。
_optional_datas = [
    ('../dist', 'dist'),
    ('data/templates', 'data/templates'),
]
datas = [(src, dst) for src, dst in _optional_datas if os.path.exists(src)]
datas.append(('workflow_engine/workflow_templates', 'workflow_engine/workflow_templates'))

a = Analysis(
    ['main.py'],
    pathex=[project_root],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    # torch 只在 cloud_client 的可选抽帧分支里出现，后端进程不依赖它；不排除会触发 PyInstaller 巨型依赖分析
    excludes=['tkinter', 'matplotlib', 'PyQt5', 'PySide6', 'pytest', 'torch', 'torchvision', 'torchaudio', 'transformers', 'tensorflow', 'scipy', 'onnxruntime'],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='backend',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)