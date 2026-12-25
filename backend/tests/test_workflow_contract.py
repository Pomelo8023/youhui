# -*- coding: utf-8 -*-
"""通用工作流交接层 / 控件归位的测试"""
import os
import sys

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from core.workflow_contract import analyze, build_template, decide_tier  # noqa: E402
from workflow_engine.widget_normalizer import normalize  # noqa: E402


def _text2video_workflow():
    return {
        "1": {"class_type": "CLIPTextEncode", "inputs": {"text": "一只猫在弹钢琴"}},
        "2": {"class_type": "CLIPTextEncode", "inputs": {"text": "模糊, 低质量"}},
        "3": {
            "class_type": "EmptyLatentVideo",
            "inputs": {"width": 832, "height": 480, "length": 49, "batch_size": 1},
        },
        "4": {"class_type": "KSampler", "inputs": {}},
        "5": {"class_type": "SaveImage", "inputs": {"filename_prefix": "out"}},
    }


def _wire(wf):
    """把 KSampler 的连线接好，模拟一份正常可执行的工作流"""
    wf["4"]["inputs"] = {
        "model": ["9", 0],
        "positive": ["1", 0],
        "negative": ["2", 0],
        "latent_image": ["3", 0],
        "seed": 123,
        "steps": 4,
        "cfg": 1.0,
    }
    wf["9"] = {"class_type": "UNETLoader", "inputs": {"unet_name": "wan2.2_t2v.safetensors"}}
    return wf


def test_prompt_and_sampling_inference():
    contract = analyze(_wire(_text2video_workflow()))
    assert contract["ok"] and contract["executable"] is True

    by_name = {item["name"]: item for item in contract["inputs"]}
    assert by_name["prompt"]["target"]["node"] == "1"
    assert by_name["prompt"]["target"]["field"] == "inputs.text"
    assert by_name["negative_prompt"]["target"]["node"] == "2"
    assert by_name["steps"]["target"]["node"] == "4"
    assert by_name["width"]["target"]["node"] == "3"

    assert contract["cost"]["steps"] == 4
    assert contract["cost"]["resolution"] == "832x480"
    assert contract["tier"] == "fast"
    assert contract["output_mapping"]["match"]["type"] == "SaveImage"
    assert "wan2.2_t2v.safetensors" in contract["requirements"]["models"]


def test_dead_workflow_is_marked_not_executable():
    wf = _text2video_workflow()  # KSampler 没有连线
    contract = analyze(wf)
    assert contract["executable"] is False
    assert any("连线" in reason for reason in contract["blocked_reason"])


def test_positional_widgets_are_normalized():
    workflow = {
        "1": {
            "class_type": "KSampler",
            "inputs": {
                "_widgets_values": [42, "randomize", 20, 1.0, "euler", "normal", 1.0],
                "model": ["2", 0],
                "positive": ["3", 0],
                "negative": ["4", 0],
                "latent_image": ["5", 0],
            },
        },
        "2": {"class_type": "UNETLoader", "inputs": ["wan.safetensors", "default"]},
        "3": {"class_type": "CLIPTextEncode", "inputs": ["正向提示词"]},
        "4": {"class_type": "CLIPTextEncode", "inputs": ["负向"]},
        "5": {"class_type": "EmptySD3LatentImage", "inputs": [1024, 1024, 1]},
        "6": {"class_type": "SaveImage", "inputs": ["x"]},
    }

    normalized, warnings, count = normalize(workflow)
    sampler_inputs = normalized["1"]["inputs"]
    assert "_widgets_values" not in sampler_inputs
    assert sampler_inputs["seed"] == 42
    assert sampler_inputs["steps"] == 20
    assert sampler_inputs["sampler_name"] == "euler"
    assert normalized["2"]["inputs"]["unet_name"] == "wan.safetensors"
    assert normalized["3"]["inputs"]["text"] == "正向提示词"
    assert count >= 4

    contract = analyze(workflow)
    assert contract["cost"]["steps"] == 20
    assert contract["cost"]["resolution"] == "1024x1024"


def test_two_pass_heavy_is_high_quality():
    cost = {
        "steps": 12,
        "total_steps": 24,
        "sampler_count": 2,
        "pixels": 1280 * 720,
        "frames": 240,
        "lora_count": 2,
        "has_upscale": False,
    }
    tier, reasons, _confidence = decide_tier(cost)
    assert tier == "high_quality"
    assert any("二次采样" in reason for reason in reasons)


def test_two_pass_light_is_standard_not_high():
    """4+4 步的两段式不算重活，不该被误判成高画质"""
    cost = {
        "steps": 4,
        "total_steps": 8,
        "sampler_count": 2,
        "pixels": 832 * 480,
        "frames": 49,
        "lora_count": 0,
        "has_upscale": False,
    }
    tier, _reasons, _confidence = decide_tier(cost)
    assert tier == "standard"


def test_multiple_loadimage_get_distinct_targets():
    workflow = _wire(_text2video_workflow())
    workflow["11"] = {"class_type": "LoadImage", "inputs": {"image": "a.png"}}
    workflow["12"] = {"class_type": "LoadImage", "inputs": {"image": "b.png"}}

    template = build_template("参考图测试", workflow)
    mapping = template["param_mapping"]
    assert mapping["ref_image_1"]["match"]["node"] == "11"
    assert mapping["ref_image_2"]["match"]["node"] == "12"
    assert mapping["ref_image_1"]["apply"] == "set_image"
    # 低置信度的项要标出来，但不阻断
    flagged = [item["name"] for item in template["contract"]["inputs"] if item["needs_confirm"]]
    assert "ref_image_1" in flagged


def test_ui_format_is_converted():
    ui = {
        "nodes": [
            {"id": 1, "type": "CLIPTextEncode", "inputs": [], "outputs": [{"links": [1]}],
             "widgets_values": ["雪山下的小镇"]},
            {"id": 2, "type": "EmptyLatentImage", "inputs": [], "outputs": [{"links": [2]}],
             "widgets_values": [512, 512, 1]},
            {"id": 3, "type": "KSampler",
             "inputs": [{"name": "positive", "link": 1}, {"name": "latent_image", "link": 2}],
             "outputs": [{"links": [3]}], "widgets_values": [7, "fixed", 8, 1.0, "euler", "normal", 1.0]},
            {"id": 4, "type": "SaveImage", "inputs": [{"name": "images", "link": 3}],
             "outputs": [], "widgets_values": ["out"]},
        ],
        "links": [[1, 1, 0, 3, 0, "CONDITIONING"], [2, 2, 0, 3, 1, "LATENT"], [3, 3, 0, 4, 0, "IMAGE"]],
    }
    contract = analyze(ui)
    assert contract["ok"] is True
    assert contract["cost"]["steps"] == 8
    assert contract["cost"]["resolution"] == "512x512"
    by_name = {item["name"]: item for item in contract["inputs"]}
    assert by_name["prompt"]["target"]["node"] == "1"

def test_xb_savevideo_counts_as_output():
    """XB 工具箱的落盘节点要被当成输出，否则好模板会被误判成不可执行"""
    wf = _wire(_text2video_workflow())
    wf["5"] = {"class_type": "XB_SaveVideo", "inputs": {"filename_prefix": "youhui/h3"}}
    contract = analyze(wf)
    assert contract["executable"] is True
    assert contract["output_mapping"]["type"] == "video"

    wf2 = _wire(_text2video_workflow())
    wf2["5"] = {"class_type": "XB_BatchVideoMerge", "inputs": {"filename_prefix": "youhui/merge"}}
    assert analyze(wf2)["output_mapping"]["type"] == "video"
