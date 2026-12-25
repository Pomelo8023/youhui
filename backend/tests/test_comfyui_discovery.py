# -*- coding: utf-8 -*-
"""ComfyUI 自动发现逻辑的单元测试

不联网：probe / 端口线索 / 目录扫描全部打桩，只验证"找的顺序、记住什么、状态怎么给"。
"""

import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))

from utils import comfyui_discovery as d  # noqa: E402


@pytest.fixture(autouse=True)
def isolated_state(tmp_path, monkeypatch):
    """记忆文件指到 tmp，别污染真实 data/"""
    monkeypatch.setattr(d, "_state_file", lambda: tmp_path / "comfyui_discovery.json")
    return tmp_path


def _fake_info(url="http://127.0.0.1:8188"):
    return {"url": url, "version": "0.3.40", "device_name": "NVIDIA GeForce RTX 4060 Ti",
            "vram_total_mb": 16380, "vram_free_mb": 15000}


def test_normalize_url_adds_scheme_and_strips_slash():
    assert d.normalize_url("127.0.0.1:8188/") == "http://127.0.0.1:8188"
    assert d.normalize_url("http://192.168.1.6:8188") == "http://192.168.1.6:8188"
    assert d.normalize_url("") == ""


def test_probe_rejects_non_comfy_json(monkeypatch):
    class FakeResp:
        status_code = 200

        def json(self):
            return {"hello": "world"}

    monkeypatch.setattr(d.requests, "get", lambda *a, **k: FakeResp())
    assert d.probe("http://127.0.0.1:8188") is None


def test_probe_accepts_system_stats(monkeypatch):
    class FakeResp:
        status_code = 200

        def json(self):
            return {"system": {"comfyui_version": "0.3.40"},
                    "devices": [{"name": "RTX 4060 Ti", "vram_total": 16 * 1024 ** 3,
                                 "vram_free": 15 * 1024 ** 3}]}

    monkeypatch.setattr(d.requests, "get", lambda *a, **k: FakeResp())
    info = d.probe("127.0.0.1:8188")
    assert info["url"] == "http://127.0.0.1:8188"
    assert info["version"] == "0.3.40"
    assert info["vram_total_mb"] == 16384


def test_discover_prefers_configured_url(monkeypatch):
    """配置里的地址能通就别再扫端口"""
    calls = []

    class FakeCfg:
        comfyui_url = "http://127.0.0.1:8188"
        comfyui_port = 8188
        comfyui_path = ""

    def fake_probe(url, timeout=2.0):
        calls.append(url)
        return _fake_info(url)

    monkeypatch.setattr(d, "get_config", lambda: FakeCfg())
    monkeypatch.setattr(d, "load_memory", lambda: {})
    monkeypatch.setattr(d, "probe", fake_probe)
    monkeypatch.setattr(d, "_python_listening_ports", lambda: (_ for _ in ()).throw(AssertionError("不该扫端口")))
    result = d.discover(deep=False)
    assert result["found"] is True
    assert calls == ["http://127.0.0.1:8188"]


def test_discover_falls_back_to_default_ports(monkeypatch):
    hits = {"http://127.0.0.1:8189"}

    def fake_probe(url, timeout=2.0):
        return _fake_info(url) if url in hits else None

    monkeypatch.setattr(d, "probe", fake_probe)
    monkeypatch.setattr(d, "_python_listening_ports", lambda: [])
    result = d.discover(deep=False)
    assert result["found"] is True
    assert result["url"] == "http://127.0.0.1:8189"


def test_discover_remembers_url_and_writes_config(monkeypatch):
    monkeypatch.setattr(d, "probe", lambda url, timeout=2.0: _fake_info(url.replace("8188", "8199")))
    monkeypatch.setattr(d, "_python_listening_ports", lambda: [])
    saved = {}

    class FakeCfg:
        comfyui_url = "http://127.0.0.1:8188"
        comfyui_port = 8188
        comfyui_path = ""

    monkeypatch.setattr(d, "get_config", lambda: FakeCfg())
    monkeypatch.setattr(d, "save_config", lambda cfg: saved.setdefault("ok", True))
    d.discover(deep=False)
    assert d.load_memory()["url"].endswith("8199")
    assert saved.get("ok") is True


def test_discover_reports_install_dir_without_service(monkeypatch):
    """目录找到了但没启动 → 返回 can_start，前端可以一键启动"""
    monkeypatch.setattr(d, "probe", lambda url, timeout=2.0: None)
    monkeypatch.setattr(d, "_python_listening_ports", lambda: [])
    monkeypatch.setattr(d, "find_install_dir", lambda budget=12.0: None)
    monkeypatch.setattr(d, "load_memory", lambda: {"path": str(BACKEND)})
    result = d.discover(deep=True)
    assert result["found"] is False
    assert result["can_start"] is True


def test_get_status_offline_when_path_exists(monkeypatch):
    class FakeCfg:
        comfyui_url = "http://127.0.0.1:8188"
        comfyui_path = str(BACKEND)

    monkeypatch.setattr(d, "get_config", lambda: FakeCfg())
    monkeypatch.setattr(d, "probe", lambda url, timeout=2.0: None)
    monkeypatch.setattr(d, "_START_STATE", {"starting": False, "since": 0, "pid": None, "message": ""},
                        raising=False)
    status = d.get_status()
    assert status["state"] == "offline"
    assert status["can_start"] is True


def test_get_status_missing_without_any_clue(monkeypatch):
    class FakeCfg:
        comfyui_url = ""
        comfyui_path = ""

    monkeypatch.setattr(d, "get_config", lambda: FakeCfg())
    monkeypatch.setattr(d, "load_memory", lambda: {})
    status = d.get_status()
    assert status["state"] == "missing"
    assert "自动扫描" in status["hint"]


def test_ports_from_bat_parses_port(monkeypatch, tmp_path):
    bat = tmp_path / "run_nvidia_gpu.bat"
    bat.write_text('.\\python_embeded\\python.exe -s ComfyUI\\main.py --port 8288 --output-directory "D:\\out"',
                   encoding="utf-8")
    ports, out = d._ports_from_bats(tmp_path)
    assert ports == [8288]
    assert out == "D:\\out"
