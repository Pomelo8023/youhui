# -*- coding: utf-8 -*-
"""提交前体检（显存档位 / 工作流预检 / history 清理）测试"""

import json
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core import preflight  # noqa: E402


def test_estimate_need_scales_with_resolution_and_duration():
    assert preflight.estimate_need_mb("480p", 5) < preflight.estimate_need_mb("720p", 5)
    assert preflight.estimate_need_mb("720p", 5) < preflight.estimate_need_mb("1080p", 5)
    assert preflight.estimate_need_mb("720p", 10) > preflight.estimate_need_mb("720p", 5)


def test_normalize_resolution_accepts_common_forms():
    assert preflight._normalize_resolution("768原生") == "480p"
    assert preflight._normalize_resolution("720P") == "720p"
    assert preflight._normalize_resolution("1080p 高清") == "1080p"


def test_capacity_offline_when_comfyui_down():
    cap = preflight.comfyui_capacity("http://127.0.0.1:59999", timeout=0.5)
    assert cap["status"] in ("offline", "unknown")
    assert cap["tier"] == "unknown"


class _StatsHandler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        body = json.dumps({
            "system": {"os": "nt"},
            "devices": [{"name": "FakeGPU", "vram_total": 24 * 1024 ** 3, "vram_free": 8 * 1024 ** 3}],
        }).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def _serve():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), _StatsHandler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def test_capacity_tier_from_free_vram():
    srv = _serve()
    port = srv.server_address[1]
    try:
        cap = preflight.comfyui_capacity(f"http://127.0.0.1:{port}")
        assert cap["status"] == "ok"
        # 8163MB 可用 -> mid 档，推荐 480p
        assert cap["tier"] == "mid"
        assert cap["recommend"]["resolution"] == "480p"

        # 8G 可用跑 720p/10s 应判显存不足
        check = preflight.check_vram_for_request(f"http://127.0.0.1:{port}", "720p", 10)
        assert check["ok"] is False and check["level"] == "block"
        assert "显存不足" in check["message"]

        # 同显存跑 480p/3s 应通过
        ok = preflight.check_vram_for_request(f"http://127.0.0.1:{port}", "480p", 3)
        assert ok["ok"] is True
    finally:
        srv.shutdown()


def test_preflight_template_reports_missing_models(monkeypatch):
    preflight.clear_validate_cache()
    template = {"id": "tpl-missing", "workflow": {"1": {"class_type": "LoadImage", "inputs": {}}}}

    monkeypatch.setattr(
        "core.diagnostics.validate_workflow",
        lambda wf, comfyui_url=None, comfyui_base_dir=None: {
            "ok": False,
            "issues": [],
            "missing_models": {"checkpoints": ["wan2.2_ti2v_5B_fp16.safetensors"]},
            "nodes": 1,
        },
    )
    res = preflight.preflight_template(template, "http://127.0.0.1:8188")
    assert res["ok"] is False
    assert "wan2.2_ti2v_5B_fp16.safetensors" in res["message"]


def test_preflight_template_caches_result(monkeypatch):
    preflight.clear_validate_cache()
    calls = {"n": 0}

    def fake(*args, **kwargs):
        calls["n"] += 1
        return {"ok": True, "issues": [], "missing_models": {}, "nodes": 1}

    monkeypatch.setattr("core.diagnostics.validate_workflow", fake)
    template = {"id": "tpl-cache", "workflow": {"1": {"class_type": "KSampler", "inputs": {}}}}
    preflight.preflight_template(template, "http://127.0.0.1:8188")
    preflight.preflight_template(template, "http://127.0.0.1:8188")
    assert calls["n"] == 1


def test_preflight_template_reports_unknown_nodes(monkeypatch):
    preflight.clear_validate_cache()
    monkeypatch.setattr(
        "core.diagnostics.validate_workflow",
        lambda *a, **k: {
            "ok": False,
            "issues": [{"level": "error", "code": "unknown_node", "message": "ComfyUI 不认识节点「VHS_VideoCombine」"}],
            "missing_models": {},
            "nodes": 1,
        },
    )
    res = preflight.preflight_template({"id": "tpl-node"}, "http://127.0.0.1:8188")
    assert res["ok"] is False
    assert "VHS_VideoCombine" in res["message"]
