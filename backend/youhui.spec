# -*- mode: python -*-
"""PyInstaller spec for 柚绘 - onedir 优化版"""

block_cipher = None
project_root = os.path.abspath(".")

from PyInstaller.utils.hooks import collect_submodules

# 自动收集后端所有子模块，避免漏打包导致 "Could not import module" 类启动失败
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

a = Analysis(
    ['exe_entry.py'],
    pathex=[project_root],
    binaries=[],
    datas=[
        ('../dist', 'dist'),
        # 安全：不再把明文 agnes_key_pool.json 打进分发包，由用户在设置页自填
        ('workflow_engine/workflow_templates', 'workflow_engine/workflow_templates'),
    ],
    hiddenimports=[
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
        'api',
        'api.health',
        'api.models',
        'api.generation',
        'api.workflows',
        'api.video',
        'api.websocket',
        'api.advanced',
        'api.creative',
        'api.upload',
        'api.model_management',
        'api.custom_adapters',
        'api.ai_assistant',
        'api.agnes',
        'api.key_pool',
        'api.script_intel',
        'api.video_compose',
        'api.seed',
        'api.visual_review',
        'api.shot_versions',
        'api.character_sheet',
        'api.character_memory',
        'api.script_splitter',
        'api.tts',
        'api.pipeline',
        'api.prompt_templates',
        'api.sse',
        'api.kling',
        'core.middleware',
        'workflow_engine.workflow_engine',
        'workflow_engine.workflow_manager',
        'adapters.model_adapters',
        'adapters.cloud_client',
        'utils.security',
        'utils.key_pool',
        'utils.logger',
        'utils.config',
        'utils.upload_security',
    ] + _auto,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='柚绘',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='柚绘',
)


