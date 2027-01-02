# -*- coding: utf-8 -*-
"""通用自动适配层回归测试：配置存储、云端协议、模板自动选择、注册表联动。"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from adapters.model_adapters import (
    GenericCloudAdapter,
    GenericLocalAdapter,
    ModelRegistry,
    normalize_capability,
    register_custom_models,
)


@pytest.fixture(autouse=True)
def _restore_custom_registry():
    yield
    try:
        register_custom_models()
    except Exception:
        pass


class _FakeResponse:
    def __init__(self, payload=None, status_code=200, text="", headers=None):
        self._payload = payload
        self.status_code = status_code
        self.content = json.dumps(payload).encode("utf-8") if payload is not None else b""
        self.text = text or (json.dumps(payload) if payload is not None else "")
        self.headers = headers or {}

    def json(self):
        if self._payload is None:
            raise ValueError("no json")
        return self._payload


# ---------- 配置存储安全 ----------

def test_model_config_store_blocks_path_traversal(tmp_path, monkeypatch):
    import services.model_config_store as store_mod
    from services.model_config_store import ModelConfigStore

    monkeypatch.setattr(store_mod, "MODEL_CONFIG_DIR", str(tmp_path))
    monkeypatch.setattr(ModelConfigStore, "_notify_changed", staticmethod(lambda **kw: None))
    store = ModelConfigStore()

    with pytest.raises(ValueError):
        store.add_model({"id": "../evil", "name": "evil", "type": "local"})
    with pytest.raises(ValueError):
        store.add_model({"id": "..", "name": "evil", "type": "local"})

    store.add_model({"id": "safe-model", "name": "安全模型", "type": "cloud", "api_base": "https://api.example.com/v1"})
    assert (tmp_path / "safe-model.json").is_file()

    with pytest.raises(ValueError):
        store.update_model("safe-model", {"id": "renamed"})

    info = store.save_version("safe-model", "v1")
    vid = info["version_id"]
    with pytest.raises(ValueError):
        store.restore_version("safe-model", "../../evil")
    with pytest.raises(ValueError):
        store.get_version("safe-model", "..\\evil")
    with pytest.raises(ValueError):
        store.delete_model("../evil")

    store.delete_model("safe-model")
    assert not (tmp_path / "safe-model.json").exists()
    assert store.list_models() == []


def test_model_config_store_loads_only_valid_ids(tmp_path, monkeypatch):
    import services.model_config_store as store_mod
    from services.model_config_store import ModelConfigStore

    (tmp_path / "ok.json").write_text(json.dumps({"id": "ok", "name": "OK", "type": "local"}), encoding="utf-8")
    (tmp_path / "bad.json").write_text(json.dumps({"id": "../bad", "name": "BAD"}), encoding="utf-8")
    monkeypatch.setattr(store_mod, "MODEL_CONFIG_DIR", str(tmp_path))
    store = ModelConfigStore()
    assert [m["id"] for m in store.list_models()] == ["ok"]


# ---------- 用户配置 -> 注册表 / ModelService 联动 ----------

def test_custom_configs_register_and_sync_to_model_service(monkeypatch):
    fake_configs = [
        {
            "id": "my-local-video",
            "name": "我的本地视频",
            "type": "local",
            "enabled": True,
            "capability": {
                "params": {"prompt": {"type": "string", "required": True, "label": "描述"}},
                "output_type": "video",
                "supported_modes": ["text"],
            },
        },
        {
            "id": "my-cloud-image",
            "name": "我的云端图片",
            "type": "cloud",
            "enabled": True,
            "api_base": "https://api.example.com/v1",
            "capability": {
                "params": {"prompt": {"type": "string", "required": True}},
                "output_type": "image",
                "supported_modes": ["text"],
            },
        },
        {"id": "disabled-model", "name": "停用模型", "type": "cloud", "enabled": False},
    ]

    class _FakeStore:
        def list_models(self):
            return fake_configs

    import services.model_config_store as store_mod
    import services.model_service as svc_mod

    monkeypatch.setattr(store_mod, "model_config_store", _FakeStore())
    assert "my-local-video" in register_custom_models()
    assert isinstance(ModelRegistry.get("my-local-video"), GenericLocalAdapter)
    assert isinstance(ModelRegistry.get("my-cloud-image"), GenericCloudAdapter)
    assert "disabled-model" not in ModelRegistry.list_all()

    service = svc_mod.ModelService()
    assert service.get_model("my-local-video") is not None
    cloud = service.get_model("my-cloud-image")
    assert cloud is not None and cloud.capability.output_type == "image"
    assert service.get_model("disabled-model") is None

    # 更新/停用后 refresh 能反映变化
    fake_configs[1]["enabled"] = False
    fake_configs[1]["name"] = "改名也没用（已停用）"
    service.refresh()
    assert service.get_model("my-cloud-image") is None


def test_is_local_model_uses_registry_config():
    from adapters.model_registry import is_local_model

    ModelRegistry.register("tmp-local-x", GenericLocalAdapter,
                           {"model_id": "tmp-local-x", "type": "local"}, source="custom")
    ModelRegistry.register("tmp-cloud-x", GenericCloudAdapter,
                           {"model_id": "tmp-cloud-x", "type": "cloud"}, source="custom")
    try:
        assert is_local_model("tmp-local-x") is True
        assert is_local_model("tmp-cloud-x") is False
    finally:
        ModelRegistry.unregister("tmp-local-x", source="custom")
        ModelRegistry.unregister("tmp-cloud-x", source="custom")


# ---------- 能力归一化 ----------

def test_normalize_capability_merges_and_infers_modes():
    base = {
        "name": "基础",
        "params": {"prompt": {"type": "string", "required": True}, "steps": {"type": "int", "default": 12}},
        "output_type": "video",
        "output_format": "mp4",
        "has_audio": True,
        "supported_modes": ["text"],
    }
    caps = normalize_capability(
        {"params": {"prompt": {"type": "string", "required": True, "label": "描述"}}, "output_type": "image"},
        "demo", "local", base=base,
    )
    assert caps["output_type"] == "image"
    assert caps["output"] == {"type": "image", "format": "mp4", "has_audio": True}
    assert set(caps["params"]) == {"prompt", "steps"}
    assert caps["params"]["prompt"]["label"] == "描述"

    inferred = normalize_capability({
        "params": {
            "prompt": {"type": "string"},
            "first_frame": {"type": "image"},
            "last_frame": {"type": "image"},
            "ref_images": {"type": "image_list"},
        }
    }, "m", "local")
    assert "image" in inferred["supported_modes"]
    assert "first_last" in inferred["supported_modes"]
    assert "reference" in inferred["supported_modes"]


def test_generic_cloud_blocks_private_network():
    adapter = GenericCloudAdapter({
        "model_id": "priv-cloud",
        "type": "cloud",
        "api_base": "http://127.0.0.1:8188/v1",
        "api_key": "k",
        "capability": {"params": {"prompt": {"type": "string", "required": True}}},
    })
    res = adapter.generate({"prompt": "cat"})
    assert res["success"] is False
    assert "不安全" in res["error"]


def test_generic_cloud_blocks_redirect_to_private_network(monkeypatch):
    import utils.security as sec

    calls = []

    def fake_request(method, url, headers=None, json=None, timeout=None, **kwargs):
        calls.append((method, url, kwargs))
        return _FakeResponse(None, status_code=302, headers={"Location": "http://127.0.0.1:9999/admin"})

    monkeypatch.setattr("adapters.model_adapters.requests.request", fake_request)
    monkeypatch.setattr(sec, "is_public_http_url", lambda u, *a, **k: not str(u).startswith("http://127.0.0.1"))
    adapter = GenericCloudAdapter({
        "model_id": "redirect-cloud",
        "type": "cloud",
        "api_base": "https://api.example.com",
        "api_key": "k",
        "capability": {"params": {"prompt": {"type": "string", "required": True}}},
    })
    res = adapter.generate({"prompt": "cat"})
    assert res["success"] is False
    assert "不安全" in res["error"]
    assert len(calls) == 1  # 拦截在第二跳请求发出之前
    assert calls[0][2].get("allow_redirects") is False


def test_generic_cloud_rejects_unsafe_result_url_scheme():
    adapter = GenericCloudAdapter({"model_id": "scheme-cloud", "type": "cloud", "api_base": "https://api.example.com"})
    assert adapter._extract_result_url({"url": "file:///C:/Windows/win.ini"}) == ""
    assert adapter._extract_result_url({"url": "javascript:alert(1)"}) == ""
    assert adapter._extract_result_url({"url": "https://cdn.example.com/a.mp4"}) == "https://cdn.example.com/a.mp4"


def test_generic_local_static_capability_merges_template_derived(monkeypatch):
    adapter = GenericLocalAdapter({"model_id": "minimax-h3-local", "type": "local"})
    monkeypatch.setattr(adapter, "_derived_capability", lambda: {
        "params": {"new_dynamic_param": {"type": "string", "label": "动态参数"}},
        "output_type": "video",
        "output_format": "mp4",
        "has_audio": True,
    })
    caps = adapter.get_capabilities()
    assert "new_dynamic_param" in caps["params"]


# ---------- 通用云端协议 ----------

def test_generic_cloud_async_submit_poll_result(monkeypatch):
    calls = []
    responses = [
        _FakeResponse({"task_id": "remote-1"}),
        _FakeResponse({"status": "running", "progress": 0.5}),
        _FakeResponse({"status": "succeeded", "result": {"url": "https://cdn.example.com/out.mp4"}}),
    ]

    def fake_request(method, url, headers=None, json=None, timeout=None, **kwargs):
        calls.append((method, url, json))
        return responses.pop(0)

    monkeypatch.setattr(GenericCloudAdapter, "_validate_url", lambda self, url: url)
    monkeypatch.setattr("adapters.model_adapters.requests.request", fake_request)

    adapter = GenericCloudAdapter({
        "model_id": "my-video",
        "model": "my-video-v1",
        "type": "cloud",
        "api_base": "https://api.example.com/v1",
        "api_key": "sk-test",
        "protocol": "generic",
        "submit_path": "/generate",
        "status_path": "/tasks/{id}",
        "param_mapping": {"prompt": "input.prompt", "duration": "input.duration"},
        "capability": {
            "params": {
                "prompt": {"type": "string", "required": True},
                "duration": {"type": "int", "default": 5},
            },
            "output_type": "video",
        },
    })
    submitted = adapter.generate({"prompt": "一只猫", "duration": 6})
    assert submitted["success"] is True
    assert submitted["job_id"]
    assert calls[0][0] == "POST"
    assert calls[0][1] == "https://api.example.com/v1/generate"
    assert calls[0][2]["input"]["prompt"] == "一只猫"
    assert calls[0][2]["input"]["duration"] == 6
    assert calls[0][2]["model"] == "my-video-v1"

    job_id = submitted["job_id"]
    first = adapter.get_status(job_id)
    assert first["status"] == "running"
    assert first["progress"] == 50

    second = adapter.get_status(job_id)
    assert second["status"] == "completed"
    result = adapter.get_result(job_id)
    assert result["success"] is True
    assert result["url"] == "https://cdn.example.com/out.mp4"
    assert result["type"] == "video"


def test_generic_cloud_openai_images_auto_protocol(monkeypatch):
    calls = []

    def fake_request(method, url, headers=None, json=None, timeout=None, **kwargs):
        calls.append((method, url, json))
        return _FakeResponse({"data": [{"url": "https://cdn.example.com/a.png"}]})

    monkeypatch.setattr(GenericCloudAdapter, "_validate_url", lambda self, url: url)
    monkeypatch.setattr("adapters.model_adapters.requests.request", fake_request)

    adapter = GenericCloudAdapter({
        "model_id": "my-image",
        "model": "image-v1",
        "type": "cloud",
        "api_base": "https://api.example.com/v1",
        "api_key": "sk-test",
        "capability": {
            "params": {
                "prompt": {"type": "string", "required": True},
                "resolution": {"type": "string"},
            },
            "output_type": "image",
        },
    })
    res = adapter.generate({"prompt": "sunset", "resolution": "1024x1024"})
    assert res["success"] is True
    assert calls[0][1] == "https://api.example.com/v1/images/generations"
    assert calls[0][2]["size"] == "1024x1024"
    assert "resolution" not in calls[0][2]
    result = adapter.get_result(res["job_id"])
    assert result["type"] == "image"
    assert result["url"] == "https://cdn.example.com/a.png"


def test_generic_cloud_unknown_status_paths_fail_clearly(monkeypatch):
    def fake_request(method, url, headers=None, json=None, timeout=None, **kwargs):
        if method == "POST":
            return _FakeResponse({"taskId": "abc"})
        return _FakeResponse({}, status_code=404, text="not found")

    monkeypatch.setattr(GenericCloudAdapter, "_validate_url", lambda self, url: url)
    monkeypatch.setattr("adapters.model_adapters.requests.request", fake_request)

    adapter = GenericCloudAdapter({
        "model_id": "bad-status",
        "type": "cloud",
        "api_base": "https://api.example.com",
        "api_key": "k",
        "capability": {"params": {"prompt": {"type": "string", "required": True}}, "output_type": "video"},
    })
    submitted = adapter.generate({"prompt": "x"})
    status = adapter.get_status(submitted["job_id"])
    assert status["status"] == "failed"
    assert "状态查询接口不存在" in status["error"]


# ---------- 工作流自动选择 ----------

def test_auto_select_template_generic_model_from_library(monkeypatch):
    import utils.workflow_adapter as wa

    monkeypatch.setattr(wa, "get_available_nodes", lambda: set())
    monkeypatch.setattr(wa, "get_vram_gb", lambda: 0.0)
    chosen = wa.auto_select_template(
        model_id="flux2",
        params={"prompt": "a cat", "output_type": "image"},
        available_nodes=set(),
        vram_gb=24,
        low_vram=False,
    )
    assert chosen
    assert chosen.startswith("flux2/")


def test_auto_select_template_skips_missing_declared_nodes(monkeypatch):
    import utils.workflow_adapter as wa

    monkeypatch.setattr(wa, "get_available_nodes", lambda: {"StandardNode"})
    monkeypatch.setattr(wa, "get_vram_gb", lambda: 24.0)
    template = {"required_nodes": ["PatchSageAttentionKj"]}
    assert wa.check_template_compatible("demo/tpl", {"StandardNode"}, template) is False
    assert wa.check_template_compatible("demo/tpl", {"StandardNode", "PatchSageAttentionKj"}, template) is True


def test_auto_select_template_h3_offline_keeps_standard(monkeypatch):
    import utils.workflow_adapter as wa

    monkeypatch.setattr(wa, "get_available_nodes", lambda: set())
    monkeypatch.setattr(wa, "get_vram_gb", lambda: 0.0)
    assert wa.auto_select_template() == wa.TEMPLATE_PRIORITY[-1]


def test_template_runner_default_template_id_bonus(monkeypatch):
    from workflow_engine.template_io import TemplateIO
    from workflow_engine.template_runner import TemplateRunner

    class _FakeManager:
        def get_template(self, tid):
            return {"id": tid, "workflow": {}}

    candidates = [
        ("m/a", {"id": "m/a", "workflow": {}}, TemplateIO(prompt=True, output="video", size=True, seed=True, steps=True)),
        ("m/b", {"id": "m/b", "workflow": {}}, TemplateIO(prompt=True, output="video", size=True, seed=True, steps=True)),
    ]
    runner = TemplateRunner("m", template_ids=["m/a", "m/b"], default_template_id="m/b")
    monkeypatch.setattr(runner, "candidates", lambda: candidates)
    monkeypatch.setattr(runner, "_manager", lambda: _FakeManager())
    chosen, _tpl = runner.resolve({"prompt": "hello"})
    assert chosen == "m/b"
