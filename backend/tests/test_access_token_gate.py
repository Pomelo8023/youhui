# -*- coding: utf-8 -*-
"""局域网配对令牌：闸门 + 换 cookie + 换码"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from core.access_token import (
    COOKIE_NAME,
    get_access_token,
    regenerate_access_token,
    verify_access_token,
)


def _app() -> FastAPI:
    """用真应用，才能测到 /auth/session、/connect-info 的真实行为"""
    from main import app
    return app


def test_token_persists():
    first = get_access_token()
    assert first and verify_access_token(first)
    assert get_access_token() == first
    assert not verify_access_token("wrong")
    assert not verify_access_token("")


def test_regenerate_invalidates_old(tmp_path, monkeypatch):
    """隔离到临时 config.json，避免跑测试把真实配对令牌换掉"""
    import core.access_token as at

    cfg = tmp_path / "config.json"
    cfg.write_text('{"access_token": "old_test_token_abc"}', encoding="utf-8")
    monkeypatch.setattr(at, "config_path", lambda: cfg)
    monkeypatch.setattr(at, "_cached_token", None)
    monkeypatch.setattr(at, "_cached_mtime", None)

    old = get_access_token()
    new = regenerate_access_token()
    assert new and new != old
    assert verify_access_token(new)
    assert not verify_access_token(old)


def test_local_host_passes_without_token():
    client = TestClient(_app(), client=("127.0.0.1", 50000))
    assert client.get("/projects").status_code == 200


def test_lan_blocked_without_token():
    client = TestClient(_app(), client=("192.168.1.50", 50000))
    res = client.get("/projects")
    assert res.status_code == 401
    assert res.json()["need_pair"] is True


def test_lan_open_paths_ok():
    client = TestClient(_app(), client=("192.168.1.50", 50000))
    assert client.get("/health").status_code == 200
    assert client.get("/connect-info").status_code == 200


def test_lan_with_query_token_ok():
    client = TestClient(_app(), client=("192.168.1.50", 50000))
    token = get_access_token()
    assert client.get(f"/projects?t={token}").status_code == 200


def test_lan_with_header_token_ok():
    client = TestClient(_app(), client=("192.168.1.50", 50000))
    token = get_access_token()
    assert client.get("/projects", headers={"X-Youhui-Token": token}).status_code == 200


def test_session_exchanges_token_for_cookie():
    client = TestClient(_app(), client=("192.168.1.50", 50000))
    token = get_access_token()
    res = client.get(f"/auth/session?t={token}")
    assert res.status_code == 200
    assert res.cookies.get(COOKIE_NAME)
    # 拿 cookie 再访问，不再需要 ?t=
    assert client.get("/projects").status_code == 200


def test_session_rejects_bad_token():
    client = TestClient(_app(), client=("192.168.1.50", 50000))
    res = client.get("/auth/session?t=nope")
    assert res.status_code == 401
    assert not res.cookies.get(COOKIE_NAME)


@pytest.mark.parametrize("host", ["::1", "localhost", "testclient"])
def test_loopback_variants_pass(host):
    client = TestClient(_app(), client=(host, 50000))
    assert client.get("/projects").status_code == 200

