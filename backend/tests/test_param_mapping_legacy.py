# -*- coding: utf-8 -*-
"""老格式 param_mapping（node_id + 裸字段名）的兼容"""
import os
import sys

import pytest

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from workflow_engine.workflow_engine import (  # noqa: E402
    ParamInjector,
    normalize_param_mapping,
)


def _workflow():
    return {
        "1": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": "a.safetensors"}},
        "2": {
            "class_type": "CLIPTextEncode",
            "inputs": {"_widgets_values": ["旧提示词"], "clip": ["1", 1]},
        },
        "7": {
            "class_type": "KSampler",
            "inputs": {"_widgets_values": [42, "fixed", 30, 6.0, "euler", "simple"], "model": ["1", 0]},
        },
    }


def test_legacy_mapping_is_normalized():
    rule = normalize_param_mapping({"node_id": "2", "node_type": "CLIPTextEncode", "field": "text"})
    assert rule["match"] == {"node": "2", "type": "CLIPTextEncode"}
    assert rule["field"] == "inputs.text"

    rule2 = normalize_param_mapping({"match": {"node": "2"}, "field": "inputs.text"})
    assert rule2["field"] == "inputs.text"


def test_legacy_mapping_injects_into_right_node():
    injector = ParamInjector(
        {
            "prompt": {"node_id": "2", "node_type": "CLIPTextEncode", "field": "text"},
            "seed": {"node_id": "7", "node_type": "KSampler", "field": "noise_seed", "apply": "set_seed"},
        }
    )
    wf = injector.inject(_workflow(), {"prompt": "新提示词", "seed": 123})
    assert wf["2"]["inputs"]["text"] == "新提示词"
    # 不能塞到节点根上，也不能污染第一个节点
    assert "text" not in wf["2"]
    assert "text" not in wf["1"]
    assert wf["7"]["inputs"]["seed" if "seed" in wf["7"]["inputs"] else "noise_seed"] == 123


def test_missing_node_does_not_raise():
    injector = ParamInjector({"prompt": {"node_id": "999", "field": "text"}})
    wf = injector.inject(_workflow(), {"prompt": "x"})
    assert wf["2"]["inputs"].get("text") is None


def test_converter_mapping_still_works():
    injector = ParamInjector(
        {"seed": {"match": {"node": "7"}, "field": "inputs.noise_seed", "apply": "set_seed"}}
    )
    wf = injector.inject(_workflow(), {"seed": 7})
    node = wf["7"]["inputs"]
    assert 7 in (node.get("seed"), node.get("noise_seed"))
