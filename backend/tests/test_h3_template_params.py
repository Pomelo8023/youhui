# -*- coding: utf-8 -*-
"""H3 标准模板与入参翻译：模板必须是平铺 API 图，参考图/首尾帧要能落到入参上"""

import json
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from adapters.model_adapters import MiniMaxH3LocalAdapter  # noqa: E402
from utils import comfy_media  # noqa: E402
from workflow_engine.workflow_manager import get_workflow_manager  # noqa: E402

TEMPLATES = [
    MiniMaxH3LocalAdapter.TEMPLATE_REF2VA,
    MiniMaxH3LocalAdapter.TEMPLATE_REF2VA_2CAI,
    MiniMaxH3LocalAdapter.TEMPLATE_REF2VA_SELFLIFT,
    MiniMaxH3LocalAdapter.TEMPLATE_FL2VA_FIRST,
    MiniMaxH3LocalAdapter.TEMPLATE_FL2VA,
]


@pytest.mark.parametrize("template_id", TEMPLATES)
def test_standard_template_is_flat_api(template_id):
    template = get_workflow_manager().get_template(template_id)
    assert template, f"模板没被加载: {template_id}"

    api = template["workflow"]
    assert isinstance(api, dict) and api

    for node_id, node in api.items():
        assert isinstance(node.get("inputs"), dict), f"{node_id} 还是位置数组"
        class_type = str(node.get("class_type", ""))
        assert len(class_type) != 36 or class_type.count("-") != 4, f"{node_id} 还是子图 UUID"

    for param, mapping in template["param_mapping"].items():
        node_id = mapping["match"].get("node")
        assert node_id in api, f"{param} 指向了不存在的节点 {node_id}"

    assert template["output_mapping"]["match"]["type"] == "XB_SaveVideo"


def test_media_settings_is_blank_by_default():
    template = get_workflow_manager().get_template(MiniMaxH3LocalAdapter.TEMPLATE_REF2VA)
    loader_id = template["param_mapping"]["media_settings"]["match"]["node"]
    data = json.loads(template["workflow"][loader_id]["inputs"]["media_settings"])
    assert all(not image["path"] for image in data["images"])
    assert len(data["images"]) == 9


def test_pick_template_follows_shot_mode():
    adapter = MiniMaxH3LocalAdapter({"use_template_mode": True})
    assert adapter._pick_template_id({"ref_images": ["a.png"]}) == adapter.TEMPLATE_REF2VA
    assert adapter._pick_template_id({"ref_images": ["a.png"], "extra_params": {"second_pass": True}}) \
        == adapter.TEMPLATE_REF2VA_2CAI
    assert adapter._pick_template_id({"first_frame": "a.png"}) == adapter.TEMPLATE_FL2VA_FIRST
    assert adapter._pick_template_id({"first_frame": "a.png", "last_frame": "b.png"}) == adapter.TEMPLATE_FL2VA
    assert adapter._pick_template_id({"prompt": "只有文本"}) is None


def test_prepare_ref2va_uploads_images(monkeypatch):
    calls = {}

    def fake_upload_images(url, values, limit=9):
        calls["url"] = url
        calls["values"] = list(values)
        return ["youhui/a.png", "youhui/b.png"]

    monkeypatch.setattr(comfy_media, "upload_images", fake_upload_images)
    adapter = MiniMaxH3LocalAdapter({"use_template_mode": True})
    params = adapter._prepare_template_params(
        {"prompt": "p", "resolution": "720p", "duration": 5, "ref_images": ["data:image/png;base64,AAA", "b.png"]},
        adapter.TEMPLATE_REF2VA,
        "http://127.0.0.1:8188",
    )
    assert calls["url"] == "http://127.0.0.1:8188"
    assert params["width"] == 768 and params["height"] == 1344
    assert params["length"] == 124
    media = json.loads(params["media_settings"])
    assert [img["path"] for img in media["images"][:2]] == ["youhui/a.png", "youhui/b.png"]
    assert media["images"][2]["enabled"] is False


def test_prepare_fl2va_uploads_frames(monkeypatch):
    monkeypatch.setattr(comfy_media, "upload_image", lambda url, value, filename="": f"youhui/{value}")
    adapter = MiniMaxH3LocalAdapter({"use_template_mode": True})
    params = adapter._prepare_template_params(
        {"prompt": "p", "first_frame": "first.png", "last_frame": "last.png"},
        adapter.TEMPLATE_FL2VA,
        "http://127.0.0.1:8188",
    )
    assert params["first_frame_image"] == "youhui/first.png"
    assert params["last_frame_image"] == "youhui/last.png"


def test_seed_injection_keeps_node_inputs_clean():
    from workflow_engine.workflow_engine import ParamInjector

    template = get_workflow_manager().get_template(MiniMaxH3LocalAdapter.TEMPLATE_REF2VA)
    node_id = template["param_mapping"]["seed"]["match"]["node"]
    injected = ParamInjector(template["param_mapping"]).inject(template["workflow"], {"seed": 42})
    assert injected[node_id]["inputs"]["noise_seed"] == 42
    assert "seed" not in injected[node_id]["inputs"]


def test_fl2va_first_drops_optional_last_frame():
    """单首帧模板必须断开尾帧，否则会去读上游作者的示例图"""
    template = get_workflow_manager().get_template(MiniMaxH3LocalAdapter.TEMPLATE_FL2VA_FIRST)
    api = template["workflow"]
    node = api[template["param_mapping"]["prompt"]["match"]["node"]]
    assert "last_frame" not in node["inputs"]
    images = [n for n in api.values() if n["class_type"] == "LoadImage"]
    assert len(images) == 1


def test_duration_and_size_are_comfy_friendly():
    assert comfy_media.duration_to_frames(5) == 124
    assert comfy_media.duration_to_frames(4) == 100
    assert comfy_media.resolution_to_size("720p") == (768, 1344)
    assert comfy_media.resolution_to_size("1080p") == (1088, 1920)
