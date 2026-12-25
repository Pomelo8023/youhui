# -*- coding: utf-8 -*-
"""2026-12 全面安全与去重审查回归测试"""
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def _app():
    from main import app
    return app


def _local_client() -> TestClient:
    return TestClient(_app(), client=("127.0.0.1", 51000))


def test_csrf_cross_origin_post_from_local_socket_blocked(tmp_path, monkeypatch):
    """恶意网页 Origin 打到本机 127.0.0.1 的写接口必须被拒绝，且不能真的换令牌"""
    import core.access_token as at

    cfg = tmp_path / "config.json"
    cfg.write_text('{"access_token": "csrf_keep_token_123"}', encoding="utf-8")
    monkeypatch.setattr(at, "config_path", lambda: cfg)
    monkeypatch.setattr(at, "_cached_token", None)
    monkeypatch.setattr(at, "_cached_mtime", None)

    client = _local_client()
    r = client.post("/auth/regenerate", headers={"Origin": "https://evil.example"})
    assert r.status_code == 403
    assert at.get_access_token() == "csrf_keep_token_123"
    assert "yh_token" not in r.headers.get("set-cookie", "")


def test_csrf_same_origin_lan_and_whitelisted_tauri_allowed(tmp_path, monkeypatch):
    import core.access_token as at

    cfg = tmp_path / "config.json"
    cfg.write_text('{"access_token": "csrf_keep_token_123"}', encoding="utf-8")
    monkeypatch.setattr(at, "config_path", lambda: cfg)
    monkeypatch.setattr(at, "_cached_token", None)
    monkeypatch.setattr(at, "_cached_mtime", None)

    client = _local_client()
    # 同源 LAN 地址（Host 与 Origin 一致）不被 CSRF 拦截（用非本机路由限制验证）
    r_same = client.post(
        "/auth/regenerate",
        headers={"Origin": "http://192.168.1.9:8001", "Host": "192.168.1.9:8001"},
    )
    assert r_same.status_code == 200
    assert "跨站写请求已被拦截" not in r_same.text
    # Tauri 壳白名单 Origin 可访问普通写接口
    r_tauri = client.post("/mcp", json={}, headers={"Origin": "http://tauri.localhost"})
    assert "跨站写请求已被拦截" not in r_tauri.text
    assert at.get_access_token() != "csrf_keep_token_123"  # 前面同源请求合法换过一次
    after = at.get_access_token()
    client.post("/mcp", json={}, headers={"Origin": "http://tauri.localhost"})
    assert at.get_access_token() == after


def test_auth_session_cookie_is_httponly():
    r = _local_client().get("/auth/session")
    assert r.status_code == 200
    assert "httponly" in r.headers.get("set-cookie", "").lower()


def test_regenerate_removed_from_open_paths_and_blocks_lan():
    from core.middleware import OPEN_PATHS

    assert "/auth/regenerate" not in OPEN_PATHS
    lan = TestClient(_app(), client=("192.168.1.50", 52000))
    r = lan.post("/auth/regenerate")
    assert r.status_code == 401


def test_websocket_rejects_untrusted_origin_on_local_socket():
    client = _local_client()
    with pytest.raises(WebSocketDisconnect) as exc_info:
        with client.websocket_connect("/ws", headers={"Origin": "https://evil.example"}):
            pass
    assert exc_info.value.code == 1008


def test_websocket_accepts_whitelisted_origin():
    client = _local_client()
    with client.websocket_connect("/ws", headers={"Origin": "http://tauri.localhost"}):
        pass


def test_align_h3_frame_count_deduplicated():
    from adapters.core import align_h3_frame_count as f1
    from modules.h3_five_mode.continuation import align_h3_frame_count as f2
    from h3_frame_math import align_h3_frame_count as single

    assert f1 is single and f2 is single
    assert f1(5) == 124 and f2(10) == f1(10)


def test_legacy_workflow_template_path_traversal_blocked(tmp_path):
    from workflow_engine.workflow_engine import WorkflowTemplateManager

    mgr = WorkflowTemplateManager(template_dir=str(tmp_path / "tpl"))
    assert mgr.save_template("../evil", {"nodes": {}}) is False
    assert mgr.load_template("../evil") is None
    assert not (tmp_path / "evil.json").exists()
    assert mgr.save_template("good_tpl", {"nodes": {}}) is True
    assert mgr.load_template("good_tpl") == {"nodes": {}}


def test_attachment_disposition_supports_chinese_and_no_header_injection():
    from api.mobile_sync import _attachment_disposition

    val = _attachment_disposition("成片-第1集.mp4")
    val.encode("latin-1")  # 之前直接 f-string 非 ASCII 会 UnicodeEncodeError
    assert "filename*=UTF-8''" in val and "%E6%88%90" in val
    assert "\r" not in val and "\n" not in val


def test_download_video_rejects_non_http_scheme_and_cleans_part(tmp_path, monkeypatch):
    import api.video_compose as vc

    monkeypatch.setattr(vc, "_COMPOSE_CACHE_DIR", tmp_path)
    with pytest.raises(ValueError):
        vc._download_video("file:///C:/Windows/win.ini")

    class FakeResp:
        headers = {}

        def raise_for_status(self):
            pass

        def iter_bytes(self, size):
            yield b"abcd"

    class FakeStream:
        def __enter__(self):
            return FakeResp()

        def __exit__(self, *args):
            return False

    monkeypatch.setattr(vc, "_MAX_VIDEO_DOWNLOAD_BYTES", 3)
    monkeypatch.setattr("httpx.stream", lambda *a, **k: FakeStream())
    with pytest.raises(ValueError):
        vc._download_video("https://example.com/a.mp4")
    assert list(tmp_path.glob("*.part")) == []
    assert list(tmp_path.glob("*.mp4")) == []


def test_rate_limiter_prunes_stale_clients():
    import time
    from utils.security import RateLimiter

    now = time.time()
    limiter = RateLimiter(max_requests=5, window_seconds=1)
    for i in range(600):
        limiter.requests[f"ip_{i}"] = [now - 100]
    limiter._prune(now, now - 1)
    assert len(limiter.requests) == 0
