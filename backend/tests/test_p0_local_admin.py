# -*- coding: utf-8 -*-
"""P0 回归：Docker 外的高危管理操作仅本机确认可用，插件不自动 pip，上传不执行代码，旧模型格式默认禁用。"""
import json
import sys
import zipfile
from io import BytesIO
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


TOKEN = "p0_local_admin_test_token_0123456789"
TOKEN_HDR = {"X-Youhui-Token": TOKEN}
ADMIN_HDR = {"X-Youhui-Admin-Confirm": "1"}


@pytest.fixture
def isolated_app(tmp_path, monkeypatch):
    import core.access_token as at
    from main import app

    cfg = tmp_path / "config.json"
    cfg.write_text(json.dumps({"access_token": TOKEN}), encoding="utf-8")
    monkeypatch.setattr(at, "config_path", lambda: cfg)
    monkeypatch.setattr(at, "_cached_token", None)
    monkeypatch.setattr(at, "_cached_mtime", None)
    return app


@pytest.fixture
def clients(isolated_app):
    local = TestClient(isolated_app, client=("127.0.0.1", 50000), base_url="http://127.0.0.1:8001")
    lan = TestClient(isolated_app, client=("192.168.1.50", 50000), base_url="http://192.168.1.50:8001")
    return local, lan


def _plugin_zip(requirements: bytes = b"demo==1.0\n") -> bytes:
    buf = BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("demo_plugin/__init__.py", "x = 1\n")
        zf.writestr("demo_plugin/requirements.txt", requirements)
    return buf.getvalue()


def test_plugin_upload_requires_local_admin_and_never_runs_pip(tmp_path, monkeypatch, clients):
    local, lan = clients
    import api.upload as up

    temp_dir = tmp_path / "temp"
    temp_dir.mkdir()
    monkeypatch.setattr(up, "CUSTOM_NODES_DIR", tmp_path / "custom_nodes")
    monkeypatch.setattr(up, "writable_dir", lambda _rel: temp_dir)

    def _fail_pip(*args, **kwargs):
        raise AssertionError("插件上传不应自动执行 pip/subprocess")

    monkeypatch.setattr("subprocess.run", _fail_pip)

    payload = _plugin_zip()
    files = {"file": ("demo_plugin.zip", payload, "application/zip")}
    data = {"auto_install_deps": "true"}

    # 已配对局域网设备即使在表单里要求装依赖也不能调用
    r_lan = lan.post("/upload/plugin", files=files, data=data, headers={**TOKEN_HDR, **ADMIN_HDR})
    assert r_lan.status_code == 403
    assert not (up.CUSTOM_NODES_DIR / "demo_plugin").exists()

    # 本机未二次确认也拒绝
    r_no_confirm = local.post("/upload/plugin", files=files, data=data)
    assert r_no_confirm.status_code == 403

    # 本机确认后安装插件，但绝不执行 pip；requirements.txt 保留给用户手动处理
    r_ok = local.post("/upload/plugin", files=files, data=data, headers=ADMIN_HDR)
    assert r_ok.status_code == 200, r_ok.text
    body = r_ok.json()
    assert body["success"] is True
    assert body["data"]["deps_installed"] is False
    assert "手动处理" in body["message"] or "手动安装" in body["message"]
    assert (up.CUSTOM_NODES_DIR / "demo_plugin" / "__init__.py").is_file()
    assert (up.CUSTOM_NODES_DIR / "demo_plugin" / "requirements.txt").is_file()


def test_custom_adapter_upload_does_not_execute_code(tmp_path, monkeypatch, clients):
    local, lan = clients
    import api.custom_adapters as ca

    ca_dir = tmp_path / "custom_adapters"
    ca_dir.mkdir()
    monkeypatch.setattr(ca, "CUSTOM_ADAPTERS_DIR", ca_dir)

    sentinel = tmp_path / "executed.txt"
    code = f"from pathlib import Path\nPath({str(sentinel)!r}).write_text('pwned')\n".encode()

    r_lan = lan.post(
        "/custom-adapters/upload",
        files={"file": ("adapter.py", code, "text/x-python")},
        data={"adapter_id": "evil_lan"},
        headers={**TOKEN_HDR, **ADMIN_HDR},
    )
    assert r_lan.status_code == 403

    r_ok = local.post(
        "/custom-adapters/upload",
        files={"file": ("adapter.py", code, "text/x-python")},
        data={"adapter_id": "local_only"},
        headers=ADMIN_HDR,
    )
    assert r_ok.status_code == 200, r_ok.text
    assert (ca_dir / "local_only" / "adapter.py").is_file()
    assert not sentinel.exists(), "上传适配器时不得执行其模块级代码"


def test_model_upload_local_only_and_legacy_formats_disabled(tmp_path, monkeypatch, clients):
    local, lan = clients
    import api.upload as up

    models_dir = tmp_path / "models"
    models_dir.mkdir()
    monkeypatch.setattr(up, "MODELS_DIR", models_dir)
    monkeypatch.setattr(up, "config", up.config.model_copy(update={"allow_legacy_model_formats": False}))

    # 局域网设备即使带配对令牌和确认头也不能写入模型目录
    r_lan = lan.post(
        "/upload/model",
        files={"file": ("safe.safetensors", b"fake", "application/octet-stream")},
        data={"model_type": "checkpoint"},
        headers={**TOKEN_HDR, **ADMIN_HDR},
    )
    assert r_lan.status_code == 403
    assert not (models_dir / "checkpoints" / "safe.safetensors").exists()

    # 默认拒绝旧式 pickle/ckpt/pt/pkl 等格式
    for name in ("legacy.ckpt", "legacy.pkl", "legacy.pt"):
        r_legacy = local.post(
            "/upload/model",
            files={"file": (name, b"fake", "application/octet-stream")},
            data={"model_type": "checkpoint"},
            headers=ADMIN_HDR,
        )
        assert r_legacy.status_code == 200
        assert r_legacy.json()["success"] is False
        assert "禁止上传" in r_legacy.json()["message"]

    # 安全格式在本机确认后可上传
    r_safe = local.post(
        "/upload/model",
        files={"file": ("safe.safetensors", b"fake", "application/octet-stream")},
        data={"model_type": "checkpoint"},
        headers=ADMIN_HDR,
    )
    assert r_safe.status_code == 200, r_safe.text
    assert r_safe.json()["success"] is True
    assert (models_dir / "checkpoints" / "safe.safetensors").is_file()