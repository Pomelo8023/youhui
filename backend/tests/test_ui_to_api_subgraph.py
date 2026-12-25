# -*- coding: utf-8 -*-
"""子图展开：UI 格式里的子图实例要变成平铺节点，否则提交 ComfyUI 必报 unknown node type"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from workflow_engine.ui_to_api import convert_ui_to_api


def _ui_with_subgraph():
    return {
        "nodes": [
            {
                "id": 1,
                "type": "sub-1",
                "inputs": [
                    {"name": "prompt", "link": None, "widget": {"name": "prompt"}},
                    {"name": "image", "link": 12},
                ],
                "outputs": [{"name": "IMAGE", "links": [13]}],
                "widgets_values": ["hello from widget"],
            },
            {"id": 2, "type": "LoadImage", "inputs": [], "outputs": [{"name": "IMAGE", "links": [12]}],
             "widgets_values": ["ref.png", "image"]},
            {"id": 3, "type": "ImageScale", "inputs": [{"name": "image", "link": 13}], "outputs": [], "widgets_values": ["nearest", 512, 512, "disabled"]},
        ],
        "links": [
            [12, 2, 0, 1, 1, "IMAGE"],
            [13, 1, 0, 3, 0, "IMAGE"],
        ],
        "definitions": {
            "subgraphs": [
                {
                    "id": "sub-1",
                    "name": "编码",
                    "inputs": [{"name": "prompt", "type": "STRING"}, {"name": "image", "type": "IMAGE"}],
                    "outputs": [{"name": "IMAGE", "type": "IMAGE"}],
                    "nodes": [
                        {
                            "id": 10,
                            "type": "CLIPTextEncode",
                            "inputs": [{"name": "text", "link": 201, "widget": {"name": "text"}},
                                       {"name": "clip", "link": None}],
                            "outputs": [{"name": "CONDITIONING", "links": []}],
                            "widgets_values": ["default prompt"],
                        },
                        {
                            "id": 11,
                            "type": "SaveImage",
                            "inputs": [{"name": "images", "link": 202}],
                            "outputs": [],
                            "widgets_values": ["out"],
                        },
                    ],
                    "links": [
                        [201, -10, 0, 10, 0, "STRING"],
                        [202, -10, 1, 11, 0, "IMAGE"],
                        [203, 11, 0, -20, 0, "IMAGE"],
                    ],
                }
            ]
        },
    }


def test_subgraph_is_flattened_and_prompt_injected():
    result = convert_ui_to_api(_ui_with_subgraph())
    api = result.workflow

    assert not result.warnings, result.warnings
    types = [node["class_type"] for node in api.values()]
    assert "sub-1" not in types
    assert set(types) >= {"CLIPTextEncode", "SaveImage", "LoadImage", "ImageScale"}

    text_node = next(n for n in api.values() if n["class_type"] == "CLIPTextEncode")
    assert text_node["inputs"]["text"] == "hello from widget"

    load_node_id = next(k for k, n in api.items() if n["class_type"] == "LoadImage")
    save_node = next(n for n in api.values() if n["class_type"] == "SaveImage")
    assert save_node["inputs"]["images"] == [load_node_id, 0]

    save_node_id = next(k for k, n in api.items() if n["class_type"] == "SaveImage")
    preview = next(n for n in api.values() if n["class_type"] == "ImageScale")
    assert preview["inputs"]["image"] == [save_node_id, 0]


def test_without_subgraphs_passthrough():
    plain = {
        "nodes": [
            {"id": 1, "type": "SaveImage", "inputs": [{"name": "images", "link": None}], "outputs": [],
             "widgets_values": ["x"]},
        ],
        "links": [],
    }
    result = convert_ui_to_api(plain)
    assert result.workflow["1"]["class_type"] == "SaveImage"
    assert result.warnings == []

