# -*- coding: utf-8 -*-
"""本轮加固的回归：模板 ID、输出目录校验、/models/list 兼容结构"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from api.system import _validate_output_dir
from workflow_engine.workflow_manager import is_safe_template_id


def test_template_id_accepts_chinese_and_normal_chars():
    assert is_safe_template_id("custom_123")
    assert is_safe_template_id("我的模板-v2.1")
    assert is_safe_template_id("a" * 80)


def test_template_id_rejects_traversal_and_separators():
    for bad in ("../evil", "..\\evil", "a/b", "a\\b", "", "x" * 81, "模板/../x"):
        assert not is_safe_template_id(bad), bad


def test_output_dir_rejects_parent():
    for bad in ("..", "../data", "data/../../windows"):
        with pytest.raises(HTTPException):
            _validate_output_dir(bad, "output_dir")


def test_output_dir_rejects_drive_root():
    import os

    if os.name != "nt":
        pytest.skip("仅 Windows 有盘符根目录")
    with pytest.raises(HTTPException):
        _validate_output_dir("C:\\", "output_dir")


def test_output_dir_rejects_windows_system_dir():
    import os

    system_root = os.environ.get("SystemRoot")
    if not system_root:
        pytest.skip("非 Windows 环境")
    with pytest.raises(HTTPException):
        _validate_output_dir(os.path.join(system_root, "System32"), "temp_dir")


def test_output_dir_allows_relative_defaults():
    # 历史配置默认就是 output/temp，不能被校验误伤
    _validate_output_dir("output", "output_dir")
    _validate_output_dir("data/temp", "temp_dir")


def test_models_list_compat_shape():
    from main import app

    client = TestClient(app)
    res = client.get("/models/list")
    assert res.status_code == 200
    body = res.json()
    assert body["success"] is True
    assert isinstance(body["models"], list)
    assert body["total"] == len(body["models"])
    assert isinstance(body["capabilities"], dict)
    if body["models"]:
        first_id = body["models"][0]["id"]
        assert first_id in body["capabilities"]


# ============================================================
# 路径穿越：模板详情 / 产物代理
# ============================================================

def test_template_library_rejects_backslash_traversal(tmp_path):
    """此前 /creative/templates/..\\..\\config 能读出 config.json"""
    from services.project_manager import TemplateLibrary

    lib = TemplateLibrary(templates_dir=str(tmp_path))
    assert lib.get_template("..\\..\\config") is None
    assert lib.get_template("../config") is None
    assert lib.get_template("..") is None


def test_creative_template_api_blocks_traversal():
    from main import app

    client = TestClient(app, client=("127.0.0.1", 50000))
    for path in ("/creative/templates/..%5C..%5Cconfig", "/creative/templates/..%2F..%2Fconfig"):
        res = client.get(path)
        assert res.status_code == 404, (path, res.status_code, res.text[:120])
        assert "app_name" not in res.text


def test_generate_file_rejects_sibling_prefix_bypass(tmp_path, monkeypatch):
    """此前 ../output_x/x 能读到 output 同级目录（str.startswith 前缀误判）"""
    from api import generation

    out_dir = tmp_path / "output"
    out_dir.mkdir()
    sibling = tmp_path / "output_x"
    sibling.mkdir()
    secret = sibling / "secret.txt"
    secret.write_text("SECRET", encoding="utf-8")

    from workflow_engine.workflow_engine import OutputExtractor

    monkeypatch.setattr(
        OutputExtractor, "resolve_comfyui_output_dir",
        staticmethod(lambda: str(out_dir)),
    )
    from core.config import get_config

    cfg = get_config()
    monkeypatch.setattr(cfg, "output_dir", str(out_dir), raising=False)

    from main import app

    client = TestClient(app, client=("127.0.0.1", 50000))
    res = client.get(
        "/generate/file",
        params={"filename": "../output_x/secret.txt", "subfolder": "", "type": "output"},
    )
    assert res.status_code == 400, res.text[:120]


def test_generate_file_serves_file_inside_output(tmp_path, monkeypatch):
    from workflow_engine.workflow_engine import OutputExtractor

    out_dir = tmp_path / "output"
    out_dir.mkdir()
    (out_dir / "ok.txt").write_text("OK", encoding="utf-8")

    monkeypatch.setattr(
        OutputExtractor, "resolve_comfyui_output_dir",
        staticmethod(lambda: str(out_dir)),
    )

    from main import app

    client = TestClient(app, client=("127.0.0.1", 50000))
    res = client.get(
        "/generate/file",
        params={"filename": "ok.txt", "subfolder": "", "type": "output"},
    )
    assert res.status_code == 200
    assert res.text == "OK"


def test_list_projects_with_stats_counts_without_n_plus_one():
    from models import project as project_store

    rec = project_store.create_project(
        name="统计测试",
        kind="creative",
        shots=[{"index": 1}, {"index": 2}],
        characters=[{"name": "A"}],
        extra={"description": "d", "type": "comic"},
    )
    try:
        row = next(
            r for r in project_store.list_projects_with_stats(kind="creative")
            if r["project_id"] == rec.project_id
        )
        assert row["shot_count"] == 2
        assert row["character_count"] == 1
        assert row["extra"]["description"] == "d"
        assert "shots" not in row and "characters" not in row
    finally:
        project_store.delete_project(rec.project_id)


def test_main_parses_tauri_listen_args():
    """Tauri 用 --host/--port 拉起后端，main.py 必须认这两个参数"""
    from main import _parse_listen_args

    assert _parse_listen_args(["--host", "0.0.0.0", "--port", "8123"]) == ("0.0.0.0", 8123)
    assert _parse_listen_args(["--port=9001"]) == (None, 9001)
    assert _parse_listen_args(["--host=127.0.0.1"]) == ("127.0.0.1", None)
    # 参数缺失/非法时退回配置，不能把 int() 异常带出去
    assert _parse_listen_args(["--port", "abc"]) == (None, None)
    assert _parse_listen_args(["--port"]) == (None, None)
    assert _parse_listen_args([]) == (None, None)


def test_docs_requires_api_key_when_configured(monkeypatch):
    """以前 /docs 直接绕过 API Key 校验，等于把接口清单公开"""
    from core.config import get_config
    from main import app

    monkeypatch.setattr(get_config(), "api_key", "secret-key", raising=False)
    client = TestClient(app, client=("127.0.0.1", 50000))

    assert client.get("/docs").status_code == 401
    assert client.get("/openapi.json").status_code == 401
    assert client.get("/health").status_code == 200
    ok = client.get("/docs", headers={"X-API-Key": "secret-key"})
    assert ok.status_code in (200, 404)  # 取决于是否暴露 docs 页面


def test_localhost_is_not_rate_limited(monkeypatch):
    """桌面端高频轮询不该被自己的限流打中"""
    from utils import security

    monkeypatch.setattr(
        security, "_rate_limiter", security.RateLimiter(max_requests=1), raising=False
    )
    from main import app

    client = TestClient(app, client=("127.0.0.1", 50000))
    for _ in range(3):
        assert client.get("/models/list").status_code == 200


def test_resolve_listen_syncs_effective_host_into_config(monkeypatch):
    """Tauri 只绑 127.0.0.1 时，/connect-info 不能再声称局域网已开启"""
    from core.config import get_config
    from main import _resolve_listen

    cfg = get_config()
    monkeypatch.setattr(cfg, "host", "0.0.0.0")
    monkeypatch.setattr(cfg, "port", 8001)

    host, port = _resolve_listen(["--host", "127.0.0.1", "--port", "8123"])
    assert (host, port) == ("127.0.0.1", 8123)
    assert cfg.host == "127.0.0.1"
    assert cfg.port == 8123

    # 没传参数时沿用（已同步过的）配置
    assert _resolve_listen([]) == ("127.0.0.1", 8123)


def test_connect_info_lan_flag_follows_effective_host(monkeypatch):
    from core.config import get_config
    from main import app

    cfg = get_config()
    monkeypatch.setattr(cfg, "host", "127.0.0.1")
    client = TestClient(app, client=("127.0.0.1", 50000))
    assert client.get("/connect-info").json()["lan_enabled"] is False

    monkeypatch.setattr(cfg, "host", "0.0.0.0")
    assert client.get("/connect-info").json()["lan_enabled"] is True


def test_creative_version_create_and_storyboard_parse_accept_plain_request():
    """create_version / storyboard parse 曾对 Starlette Request 调 model_dump_json() 必 500"""
    from main import app

    client = TestClient(app, client=("127.0.0.1", 50000))
    created = client.post(
        "/creative/projects/create",
        json={"name": "regression-proj", "type": "drama", "description": ""},
    )
    assert created.status_code == 200
    pid = (created.json().get("data") or {}).get("id")
    assert pid
    try:
        ver = client.post(f"/creative/projects/{pid}/versions/create", json={"name": "v1"})
        assert ver.status_code == 200
        assert ver.json().get("success") is True

        # 不带 llm_response 时应为业务 400，而不是 AttributeError 500
        bad = client.post("/creative/storyboard/parse", json={})
        assert bad.status_code == 400
        ok = client.post(
            "/creative/storyboard/parse",
            json={"llm_response": "1. 镜头一：主角走进房间"},
        )
        assert ok.status_code == 200
    finally:
        client.delete(f"/creative/projects/{pid}")


def test_sse_send_accepts_plain_request():
    from main import app

    client = TestClient(app, client=("127.0.0.1", 50000))
    resp = client.post("/sse/send", json={"event": "ping", "data": {"hello": 1}})
    assert resp.status_code == 200
    assert resp.json().get("success") is True
