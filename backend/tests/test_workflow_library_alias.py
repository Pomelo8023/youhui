# -*- coding: utf-8 -*-
"""工作流目录 / 老规格重定向的守门测试"""
import os
import sys

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from modules.workflow_library.catalog import (  # noqa: E402
    WorkflowCatalog,
    resolve_template_alias,
)

TEMPLATE_DIR = os.path.join(BACKEND_DIR, "workflow_engine", "workflow_templates")


def test_every_spec_points_to_existing_template():
    catalog = WorkflowCatalog().load_defaults()
    missing = [
        (spec.id, spec.workflow_file)
        for spec in catalog.list_all()
        if spec.workflow_file and not os.path.isfile(
            os.path.join(TEMPLATE_DIR, spec.workflow_file.replace("/", os.sep))
        )
    ]
    assert missing == []


def test_legacy_paths_are_redirected():
    assert resolve_template_alias("qwen-image/t2i/qwen2512_t2i_2step.json") == (
        "qwen-image/t2i/qwen2512_01.json"
    )
    assert resolve_template_alias("anima/t2i/anima_t2i_basic.json") == "anima/t2i/anima_01.json"
    assert resolve_template_alias("flux2/faceswap/flux2_faceswap.json") == (
        "flux2/faceswap/flux2_08.json"
    )
    assert resolve_template_alias("z-image/t2i/zimage_18style.json") == (
        "z-image/style/zimage_07.json"
    )


def test_dropped_paths_resolve_to_none():
    assert resolve_template_alias("ltx/face_lock/ltx23_face_lock.json") is None
    assert resolve_template_alias("minimax-music/song_creation.json") is None
    # 没登记过的路径原样返回
    assert resolve_template_alias("qwen-image/t2i/qwen2512_01.json") == (
        "qwen-image/t2i/qwen2512_01.json"
    )


def test_catalog_covers_new_models():
    catalog = WorkflowCatalog().load_defaults()
    model_ids = {spec.model_id for spec in catalog.list_all()}
    for model_id in ("qwen-image", "flux2", "flux3", "z-image", "minimax-image",
                     "moss-image", "yue2", "relayvsr", "seethrough", "minimax-music"):
        assert model_id in model_ids

    specs = catalog.list_all()
    assert len(specs) >= 140
