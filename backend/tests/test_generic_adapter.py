# -*- coding: utf-8 -*-
"""通用适配层：控件表、io 推导、模板选择、工作流导入"""

import json
import os
import sys

import pytest

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from workflow_engine.template_io import TemplateIO, derive_io, encode_media  # noqa: E402
from workflow_engine.template_runner import TemplateResolutionError, TemplateRunner  # noqa: E402
from workflow_engine.widget_normalizer import normalize  # noqa: E402
from workflow_engine.widget_schema import (  # noqa: E402
    build_schema_map,
    schema_from_object_info,
)

FAKE_OBJECT_INFO = {
    "WanImageToVideo": {
        "input": {
            "required": {
                "positive": ["CONDITIONING", {}],
                "negative": ["CONDITIONING", {}],
                "vae": ["VAE", {}],
                "width": ["INT", {"default": 832}],
                "height": ["INT", {"default": 480}],
                "length": ["INT", {"default": 81}],
                "batch_size": ["INT", {"default": 1}],
            },
            "optional": {"clip_vision_output": ["CLIP_VISION_OUTPUT", {}]},
        },
        "input_order": {
            "required": ["positive", "negative", "vae", "width", "height", "length", "batch_size"],
            "optional": ["clip_vision_output"],
        },
    },
    "XB_MasterParameter": {
        "input": {
            "required": {
                "seed": ["INT", {"default": 0}],
                "control_after_generate": [["fixed", "randomize"], {}],
                "steps": ["INT", {"default": 20}],
                "cfg": ["FLOAT", {"default": 6.0}],
            }
        }
    },
}


def test_schema_skips_link_inputs_and_pseudo_widgets():
    schema = schema_from_object_info(FAKE_OBJECT_INFO["WanImageToVideo"])
    assert schema == ["width", "height", "length", "batch_size"]

    master = schema_from_object_info(FAKE_OBJECT_INFO["XB_MasterParameter"])
    assert master == ["seed", None, "steps", "cfg"]


def test_normalize_uses_provider_for_unknown_nodes():
    workflow = {
        "5": {
            "class_type": "WanImageToVideo",
            "inputs": {"_widgets_values": [832, 480, 81, 1], "positive": ["1", 0]},
        }
    }
    schema_map = build_schema_map(FAKE_OBJECT_INFO)
    fixed, warnings, count = normalize(workflow, schema_provider=schema_map.get)
    assert fixed["5"]["inputs"]["width"] == 832
    assert fixed["5"]["inputs"]["length"] == 81
    assert "_widgets_values" not in fixed["5"]["inputs"]
    assert warnings == [] and count == 1

    # 没有 provider 时不瞎猜：位置值丢弃、明确告警，且不把 _widgets_values 带进提交体
    raw, warns, _ = normalize(workflow)
    assert any("没有内置映射表" in w for w in warns)
    assert "_widgets_values" not in raw["5"]["inputs"]


def test_io_from_h3_ref_template():
    from workflow_engine.workflow_manager import get_workflow_manager

    template = get_workflow_manager().get_template("minimax-h3/ref2va/youhui_h3_ref2va_v8")
    io = derive_io(template)
    assert io.prompt and io.seed and io.size and io.frames
    assert io.ref_images == 9
    assert io.media == "h3_bus"
    assert io.output == "video"


def test_io_from_fl2va_template():
    from workflow_engine.workflow_manager import get_workflow_manager

    template = get_workflow_manager().get_template("minimax-h3/fl2va/youhui_h3_fl2va_v8")
    io = derive_io(template)
    assert io.first_frame and io.last_frame
    assert io.media == "frame_pair"


def test_io_declared_override_wins():
    io = derive_io({"workflow": {}, "param_mapping": {}, "io": {"ref_images": 4, "media": "image_list"}})
    assert io.ref_images == 4 and io.media == "image_list"


def test_missing_support_is_human_readable():
    io = TemplateIO(prompt=True, ref_images=0)
    problems = io.missing_support({"prompt": "p", "ref_images": ["a.png"]})
    assert problems == ["这个模板不支持参考图"]
    assert io.score({"prompt": "p", "ref_images": ["a.png"]}) == -1000


def test_encode_media_image_list(monkeypatch):
    from utils import comfy_media

    monkeypatch.setattr(comfy_media, "upload_images", lambda url, values, limit=9: ["a.png"])
    io = TemplateIO(media="image_list", ref_images=2)
    extra, _notes = encode_media(io, {"ref_images": ["x.png"]}, "http://x", {"ref_image_1", "ref_image_2"})
    assert extra == {"ref_image_1": "a.png"}


def test_runner_prepares_size_and_frames():
    from workflow_engine.workflow_manager import get_workflow_manager

    runner = TemplateRunner("minimax-h3")
    template = get_workflow_manager().get_template("minimax-h3/ref2va/youhui_h3_ref2va_v8")
    prepared, _notes = runner.prepare(template, {"prompt": "p", "resolution": "720p",
                                                 "duration": 5, "seed": 7})
    assert prepared["width"] == 768 and prepared["height"] == 1344
    assert prepared["length"] == 124 and prepared["frames"] == 124
    assert prepared["seed"] == 7


def test_runner_picks_ref_template_and_rejects_unknown_model():
    runner = TemplateRunner("minimax-h3")
    tid, _template = runner.resolve({"prompt": "p", "ref_images": ["a.png"]})
    assert tid.startswith("minimax-h3/ref2va/")

    with pytest.raises(TemplateResolutionError):
        TemplateRunner("model-that-does-not-exist").resolve({"prompt": "p"})


def test_runner_reports_unsupported_media_instead_of_failing_silently():
    runner = TemplateRunner("minimax-h3", template_ids=["minimax-h3/t2va/minimax_h3_t2va_standard"])
    with pytest.raises(TemplateResolutionError) as exc:
        runner.resolve({"prompt": "p", "first_frame": "a.png", "last_frame": "b.png"})
    assert "首帧" in str(exc.value) or "尾帧" in str(exc.value)


def test_import_workflow_from_api_json(tmp_path, monkeypatch):
    import tools.import_my_workflow as importer

    monkeypatch.setattr(importer, "TEMPLATE_DIR", str(tmp_path / "templates"))
    api = {
        "1": {"class_type": "UNETLoader", "inputs": {"unet_name": "wan2.2/wan.safetensors", "weight_dtype": "default"}},
        "2": {"class_type": "CLIPTextEncode", "inputs": {"text": "old", "clip": ["1", 0]}},
        "3": {"class_type": "EmptyLatentImage", "inputs": {"width": 832, "height": 480, "batch_size": 1}},
        "4": {"class_type": "SaveImage", "inputs": {"filename_prefix": "youhui", "images": ["2", 0]}},
    }
    src = tmp_path / "my.json"
    src.write_text(json.dumps(api), encoding="utf-8")

    result = importer.import_workflow(str(src), model="wan2.2", mode="t2v", name="我的文生图")
    assert result["ok"] and result["written"]
    assert os.path.isfile(result["target"])

    saved = json.loads(open(result["target"], encoding="utf-8").read())
    assert saved["model_id"] == "wan2.2"
    assert saved["io"]["prompt"] is True
    assert saved["required_models"] == ["wan2.2/wan.safetensors"]
    assert saved["output_mapping"]["match"]["type"] == "SaveImage"

    # 同名再导要拦下来
    again = importer.import_workflow(str(src), model="wan2.2", mode="t2v", name="我的文生图")
    assert again["ok"] is False and "已存在" in again["error"]


def test_generic_adapter_end_to_end_with_stub_executor(monkeypatch):
    """通用适配器：选模板 → 上传素材 → 注入 → 提交 → 状态 → 结果"""
    import core.preflight as preflight
    from utils import comfy_media
    from workflow_engine import workflow_engine as we

    monkeypatch.setattr(preflight, "preflight_template", lambda *a, **k: {"ok": True})

    uploaded = {}

    def fake_upload_images(url, values, limit=9):
        uploaded["n"] = len(list(values))
        return ["youhui/ref1.png"]

    monkeypatch.setattr(comfy_media, "upload_images", fake_upload_images)

    captured = {}

    class FakeExecutor:
        def __init__(self, url=""):
            self.url = url

        def submit(self, workflow):
            captured["workflow"] = workflow
            return {"success": True, "prompt_id": "pid-1", "error": ""}

        def poll_status(self, prompt_id):
            return {"status": "success", "progress": 100, "stage": "done"}

        def get_result(self, prompt_id, output_mapping):
            return {"success": True, "type": "video", "url": "/v/1.mp4", "local_path": "/v/1.mp4"}

    monkeypatch.setattr(we, "LocalWorkflowExecutor", FakeExecutor)

    from adapters.model_adapters import GenericLocalAdapter

    adapter = GenericLocalAdapter({"model_id": "minimax-h3"})
    res = adapter.generate({"prompt": "雨夜霓虹", "ref_images": ["data:image/png;base64,AAA"],
                            "duration": 5, "resolution": "720p"})
    assert res["success"] and res["mode"] == "template"
    assert uploaded["n"] == 1

    workflow = captured["workflow"]
    # 提示词落在某个节点的 inputs.prompt 上
    assert any(isinstance(n.get("inputs", {}).get("prompt"), str)
               and n["inputs"]["prompt"] == "雨夜霓虹" for n in workflow.values())
    # 尺寸/帧数翻译成 ComfyUI 认的值
    assert any(n.get("inputs", {}).get("width") == 768 for n in workflow.values())
    assert any(n.get("inputs", {}).get("length") == 124 for n in workflow.values())

    status = adapter.get_status(res["job_id"])
    assert status["status"] == "completed"

    out = adapter.get_result(res["job_id"])
    assert out["success"] and out["url"] == "/v/1.mp4"


def test_generic_adapter_reports_missing_material(monkeypatch):
    import core.preflight as preflight
    from adapters.model_adapters import GenericLocalAdapter

    monkeypatch.setattr(preflight, "preflight_template", lambda *a, **k: {"ok": True})
    adapter = GenericLocalAdapter({"model_id": "flux2"})
    res = adapter.generate({"prompt": "纯文字"})
    assert res["success"] is False
    assert "参考图" in res["error"]

def test_resolution_and_aspect_translation():
    from utils.comfy_media import resolution_to_size

    # 前端实际会送 1080P高质 / 768原生 / WxH，以前会被静默降成 720p
    assert resolution_to_size("1080P高质") == (1088, 1920)
    assert resolution_to_size("768原生") == (768, 1344)
    assert resolution_to_size("720P") == (768, 1344)
    assert resolution_to_size("1344x768") == (1344, 768)
    assert resolution_to_size("1000x600") == (992, 608)
    assert resolution_to_size("720p", portrait=False) == (1344, 768)


def test_prepare_respects_aspect_and_explicit_size():
    from workflow_engine.template_runner import TemplateRunner

    runner = TemplateRunner("minimax-h3-local")
    from workflow_engine.workflow_manager import get_workflow_manager

    template = get_workflow_manager().get_template("minimax-h3/t2va/minimax_h3_t2va_simple")
    assert template
    prepared, _notes = runner.prepare(template, {"prompt": "x", "resolution": "720p",
                                                 "aspect_ratio": "16:9", "duration": 5})
    assert prepared["width"] == 1344 and prepared["height"] == 768

    prepared, _ = runner.prepare(template, {"prompt": "x", "width": 640, "height": 960})
    assert prepared["width"] == 640 and prepared["height"] == 960


def test_media_upload_failure_blocks_submit(monkeypatch):
    import core.preflight as preflight
    import utils.comfy_media as comfy_media
    from workflow_engine.template_runner import TemplateRunner

    monkeypatch.setattr(preflight, "preflight_template", lambda *a, **k: {"ok": True})

    def boom(*_a, **_k):
        raise RuntimeError("ComfyUI 没起")

    monkeypatch.setattr(comfy_media, "upload_images", boom)
    runner = TemplateRunner("minimax-h3-local", comfyui_url="http://127.0.0.1:8188")
    result = runner.submit({"prompt": "雨夜", "ref_images": ["data:image/png;base64,AAA"]})
    assert result["ok"] is False
    assert "素材上传失败" in result["error"]


def test_required_models_are_filenames():
    from workflow_engine.template_io import derive_io
    from workflow_engine.workflow_manager import get_workflow_manager

    template = get_workflow_manager().get_template("minimax-h3/t2va/minimax_h3_t2va_turbo_v4")
    io = derive_io(template)
    assert io.required_models
    assert all(isinstance(name, str) and not name.startswith("{") for name in io.required_models)


def test_explicit_template_must_be_executable():
    from workflow_engine.template_runner import TemplateResolutionError, TemplateRunner

    runner = TemplateRunner("minimax-h3-local")
    try:
        runner.resolve({"workflow_id": "不存在的模板", "prompt": "x"})
    except TemplateResolutionError as exc:
        assert "不存在" in str(exc)
    else:
        raise AssertionError("应当抛错")




def test_supplement_mapping_makes_size_injectable(monkeypatch):
    """wan2.2 老模板没有 width/height 映射，补全后用户选的分辨率要真的进工作流"""
    import core.preflight as preflight
    import workflow_engine.workflow_engine as we
    from workflow_engine.workflow_manager import get_workflow_manager

    monkeypatch.setattr(preflight, "preflight_template", lambda *a, **k: {"ok": True})
    captured = {}

    class FakeExecutor:
        def __init__(self, url=""):
            pass

        def submit(self, workflow):
            captured["workflow"] = workflow
            return {"success": True, "prompt_id": "pid-wan", "error": ""}

    monkeypatch.setattr(we, "LocalWorkflowExecutor", FakeExecutor)

    from workflow_engine.template_runner import TemplateRunner

    template = get_workflow_manager().get_template("wan2.2/t2v/wan22_t2v_4step")
    runner = TemplateRunner("wan2.2")
    result = runner.submit({"prompt": "雨夜街头", "resolution": "720p", "duration": 5})
    assert result["ok"], result.get("error")

    widths = [n.get("inputs", {}).get("width") for n in captured["workflow"].values()]
    heights = [n.get("inputs", {}).get("height") for n in captured["workflow"].values()]
    assert 768 in widths and 1344 in heights


def test_supplement_mapping_keeps_existing_entries():
    from workflow_engine.template_io import supplement_mapping

    workflow = {
        "1": {"class_type": "KSampler", "inputs": {"seed": 7, "steps": 20}},
        "2": {"class_type": "EmptyLatentImage", "inputs": {"width": 512, "height": 768}},
    }
    mapping = {"seed": {"match": {"node": "9"}, "field": "inputs.noise_seed"}}
    merged = supplement_mapping(workflow, mapping)
    assert merged["seed"] == mapping["seed"]          # 已有的不覆盖
    assert merged["steps"]["field"] == "inputs.steps"
    assert merged["width"]["match"]["node"] == "2"
    assert merged["height"]["match"]["node"] == "2"
