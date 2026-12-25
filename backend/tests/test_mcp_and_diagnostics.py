# -*- coding: utf-8 -*-
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi import FastAPI
from fastapi.testclient import TestClient

from api import mcp as mcp_api
from core import diagnostics, preflight


def _mcp_client(monkeypatch):
    monkeypatch.setattr(mcp_api, "get_access_token", lambda: "test-token")
    app = FastAPI()
    app.include_router(mcp_api.router)
    return TestClient(app)


def test_mcp_requires_bearer_token(monkeypatch):
    client = _mcp_client(monkeypatch)
    resp = client.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
    assert resp.status_code == 401
    ok = client.post(
        "/mcp",
        headers={"Authorization": "Bearer test-token"},
        json={"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
    )
    assert ok.status_code == 200
    assert ok.json()["result"]["serverInfo"]["name"] == "youhui-workstation"


def test_mcp_rejects_browser_origin(monkeypatch):
    client = _mcp_client(monkeypatch)
    resp = client.post(
        "/mcp",
        headers={"Authorization": "Bearer test-token", "Origin": "https://evil.example"},
        json={"jsonrpc": "2.0", "id": 1, "method": "ping"},
    )
    assert resp.status_code == 403


def test_mcp_tools_list_and_unknown_tool(monkeypatch):
    client = _mcp_client(monkeypatch)
    headers = {"Authorization": "Bearer test-token"}
    listed = client.post("/mcp", headers=headers, json={"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    names = {t["name"] for t in listed.json()["result"]["tools"]}
    assert {
        "get_health", "diagnose_environment", "list_projects", "get_project",
        "create_project", "split_project", "submit_generation", "list_tasks",
        "get_task", "cancel_task",
    }.issubset(names)

    called = client.post(
        "/mcp", headers=headers,
        json={"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "nope", "arguments": {}}},
    )
    result = called.json()["result"]
    assert result["isError"] is True
    assert "未知工具" in result["content"][0]["text"]


def test_mcp_notification_returns_202(monkeypatch):
    client = _mcp_client(monkeypatch)
    resp = client.post(
        "/mcp",
        headers={"Authorization": "Bearer test-token"},
        json={"jsonrpc": "2.0", "method": "notifications/initialized"},
    )
    assert resp.status_code == 202


def test_mcp_project_tools_use_creative_endpoints(monkeypatch):
    import asyncio

    calls = []

    def fake_http(method, path, payload=None, timeout=30.0):
        calls.append((method, path, payload))
        if path == "/creative/projects":
            return {"success": True, "data": [{"id": "p1", "name": "测试项目"}]}
        if path == "/creative/projects/create":
            return {"success": True, "data": {"id": "p2", "name": "新项目"}}
        return {"success": True}

    monkeypatch.setattr(mcp_api, "_local_http", fake_http)
    listed = asyncio.run(mcp_api._call_tool("list_projects", {}))
    assert listed["data"][0]["id"] == "p1"
    assert calls[-1] == ("GET", "/creative/projects", None)

    got = asyncio.run(mcp_api._call_tool("get_project", {"project_id": "p1"}))
    assert got["success"] is True
    assert calls[-1] == ("GET", "/creative/projects/p1", None)

    made = asyncio.run(
        mcp_api._call_tool("create_project", {"name": "新项目", "script": "第一场：雨夜街头。"})
    )
    assert made["project"]["id"] == "p2"
    paths = [c[1] for c in calls]
    assert "/creative/projects/create" in paths
    assert "/creative/projects/save" in paths
    save_payload = [c[2] for c in calls if c[1] == "/creative/projects/save"][-1]
    assert save_payload["settings"]["__mobileState"]["script"] == "第一场：雨夜街头。"


def test_mcp_split_project_generates_and_saves_shots(monkeypatch):
    import asyncio

    calls = []

    def fake_http(method, path, payload=None, timeout=30.0):
        calls.append((method, path, payload))
        if path == "/creative/projects/p1":
            return {
                "success": True,
                "data": {
                    "id": "p1", "name": "测试项目", "description": "",
                    "settings": {"__mobileState": {"script": "第一场：雨夜街头，主角撑伞走来。"}},
                },
            }
        if path == "/creative/storyboard/generate":
            return {
                "success": True,
                "data": {"shots": [
                    {"index": 0, "prompt": "雨夜街头，主角撑伞走来", "duration": 5,
                     "shot_type": "全景", "camera_angle": "平视", "camera_movement": "推", "characters": ["主角"]},
                ]},
            }
        return {"success": True}

    monkeypatch.setattr(mcp_api, "_local_http", fake_http)
    res = asyncio.run(mcp_api._call_tool("split_project", {"project_id": "p1", "max_shots": 3}))
    assert res["success"] is True
    assert res["count"] == 1
    assert res["shots"][0]["prompt"] == "雨夜街头，主角撑伞走来"
    assert res["shots"][0]["shotSize"] == "全景"
    save_payload = [c[2] for c in calls if c[1] == "/creative/projects/save"][-1]
    assert len(save_payload["shots"]) == 1
    assert save_payload["settings"]["__mobileState"]["script"].startswith("第一场")


def test_diagnostics_report_includes_system_and_models():
    result = {
        "ready": True,
        "summary": "环境就绪",
        "checks": {
            "system": {"status": "ok", "message": "内存可用 8000 MB", "hint": ""},
            "models": {"status": "warn", "message": "未发现主模型", "hint": "检查模型目录"},
        },
    }
    report = diagnostics.format_report(result)
    assert "系统资源" in report
    assert "模型盘点" in report
    assert "检查模型目录" in report


def test_check_models_finds_weights(tmp_path, monkeypatch):
    models = tmp_path / "models" / "checkpoints"
    models.mkdir(parents=True)
    (models / "demo.safetensors").write_bytes(b"x")
    # 让函数不依赖真实 ComfyUI 目录
    monkeypatch.setattr(diagnostics, "_find_comfyui_dir", lambda explicit="": tmp_path)
    res = diagnostics.check_models("ignored")
    assert res["status"] == "ok"
    assert res["counts"]["主模型"] == 1


def test_generation_preflight_cloud_skips_comfyui(monkeypatch):
    called = {"n": 0}

    def boom(*_a, **_k):
        called["n"] += 1
        return {"status": "error", "message": "offline"}

    monkeypatch.setattr("core.diagnostics.check_comfyui", boom)
    res = preflight.generation_preflight("http://127.0.0.1:1", "480p", 5, "minimax-h3-cloud")
    assert res["ready"] is True
    assert called["n"] == 0


def test_generation_preflight_blocks_when_comfyui_offline(monkeypatch):
    monkeypatch.setattr(
        "core.diagnostics.check_comfyui",
        lambda *a, **k: {"status": "error", "message": "ComfyUI 未启动", "hint": "先启动 ComfyUI"},
    )
    res = preflight.generation_preflight("http://127.0.0.1:1", "480p", 5, "minimax-h3-local")
    assert res["ready"] is False
    assert res["blockers"]
    assert "ComfyUI" in res["blockers"][0]