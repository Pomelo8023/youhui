# -*- coding: utf-8 -*-
"""UI 格式工作流 → API 格式转换器测试"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from workflow_engine.ui_to_api import convert_ui_to_api  # noqa: E402
from workflow_engine.workflow_engine import ParamInjector  # noqa: E402


def _ui(nodes, links):
    return {"nodes": nodes, "links": links}


def _node(nid, ntype, inputs=None, outputs=None, widgets=None, named=None, title=None):
    node = {"id": nid, "type": ntype, "inputs": inputs or [], "outputs": outputs or []}
    if widgets is not None:
        node["widgets_values"] = widgets
    if named is not None:
        node["widgets_values_named"] = named
    if title:
        node["title"] = title
    return node


def test_convert_drops_notes_and_keeps_widget_values():
    ui = _ui(
        [
            _node(1, "UNETLoader", inputs=[
                {"name": "unet_name", "type": "COMBO", "widget": {"name": "unet_name"}},
                {"name": "weight_dtype", "type": "COMBO", "widget": {"name": "weight_dtype"}},
            ], widgets=["model.safetensors", "default"]),
            _node(2, "Note", widgets=["随便写点什么"]),
        ],
        [],
    )
    res = convert_ui_to_api(ui)
    assert res.workflow["1"]["inputs"] == {"unet_name": "model.safetensors", "weight_dtype": "default"}
    assert "2" not in res.workflow


def test_convert_resolves_reroute_and_set_get():
    # 5(LoadImage) -> 6(Reroute) -> 7(SetNode "图") -> 8(GetNode "图") -> 9(VAEDecode.images)
    ui = _ui(
        [
            _node(5, "LoadImage", inputs=[
                {"name": "image", "type": "COMBO", "widget": {"name": "image"}},
            ], outputs=[{"name": "IMAGE", "links": [100]}], widgets=["a.png", "image"]),
            _node(6, "Reroute", inputs=[{"name": "", "type": "*", "link": 100}],
                  outputs=[{"name": "", "type": "*", "links": [101]}]),
            _node(7, "SetNode", inputs=[{"name": "IMAGE", "type": "IMAGE", "link": 101}],
                  outputs=[], widgets=["图"]),
            _node(8, "GetNode", inputs=[], outputs=[{"name": "IMAGE", "type": "IMAGE", "links": [102]}],
                  widgets=["图"]),
            _node(9, "VAEDecode", inputs=[
                {"name": "samples", "type": "LATENT", "link": None},
                {"name": "vae", "type": "VAE", "link": None},
                {"name": "images", "type": "IMAGE", "link": 102},
            ]),
        ],
        [[100, 5, 0, 6, 0, "*"], [101, 6, 0, 7, 0, "*"], [102, 8, 0, 9, 2, "IMAGE"]],
    )
    res = convert_ui_to_api(ui)
    assert res.workflow["9"]["inputs"]["images"] == ["5", 0]
    assert "6" not in res.workflow and "7" not in res.workflow and "8" not in res.workflow


def test_convert_skips_seed_control_value():
    ui = _ui(
        [
            _node(3, "KSampler", inputs=[
                {"name": "seed", "type": "INT", "widget": {"name": "seed"}},
                {"name": "steps", "type": "INT", "widget": {"name": "steps"}},
            ], widgets=[42, "randomize", 20]),
        ],
        [],
    )
    res = convert_ui_to_api(ui)
    assert res.workflow["3"]["inputs"]["seed"] == 42
    assert res.workflow["3"]["inputs"]["steps"] == 20


def test_convert_prefers_named_widgets():
    ui = _ui(
        [
            _node(4, "MiniMaxChunkFeedForward", inputs=[
                {"name": "model", "type": "MODEL", "link": None},
            ], widgets=[2, 4096], named={"chunks": 2, "seq_threshold": 4096}),
        ],
        [],
    )
    res = convert_ui_to_api(ui)
    assert res.workflow["4"]["inputs"] == {"chunks": 2, "seq_threshold": 4096}


def test_param_injector_targets_node_by_id():
    workflow = {
        "11": {"class_type": "LoadImage", "inputs": {"image": "a.png"}},
        "22": {"class_type": "LoadImage", "inputs": {"image": "b.png"}},
    }
    injector = ParamInjector({
        "ref_image_1": {"match": {"node": "22", "type": "LoadImage"}, "field": "inputs.image"},
    })
    out = injector.inject(workflow, {"ref_image_1": "new.png"})
    assert out["22"]["inputs"]["image"] == "new.png"
    assert out["11"]["inputs"]["image"] == "a.png"
