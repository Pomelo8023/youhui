# -*- coding: utf-8 -*-
"""AI 助手接口的测试：重点盯住 LLM 响应解析（曾经把 httpx 响应当 pydantic 模型用，导致永远「生成失败」）"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import httpx
import pytest
from fastapi.testclient import TestClient

from api import ai_assistant as mod
from main import app


class _FakeResponse:
    def __init__(self, payload, status_code=200):
        self._payload = payload
        self.status_code = status_code
        self.text = str(payload)

    def json(self):
        return self._payload


class _FakeClient:
    """替身 AsyncClient：直接返回预设的 OpenAI 风格响应"""

    def __init__(self, payload, status_code=200):
        self._payload = payload
        self._status_code = status_code

    def __call__(self, *args, **kwargs):
        return self

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False

    async def post(self, *args, **kwargs):
        return _FakeResponse(self._payload, self._status_code)


class _FakePool:
    def get_current_key(self):
        return ""


@pytest.fixture()
def client(monkeypatch):
    monkeypatch.setattr(mod, "get_key_pool", lambda: _FakePool())
    return TestClient(app)


@pytest.mark.asyncio
async def test_call_llm_reads_content_from_json(monkeypatch):
    """正常返回：应该拿到 choices[0].message.content，而不是抛 AttributeError"""
    fake = _FakeClient({"choices": [{"message": {"content": "你好呀"}}]})
    monkeypatch.setattr(httpx, "AsyncClient", fake)
    monkeypatch.setattr(mod, "get_key_pool", lambda: _FakePool())

    out = await mod._call_llm([{"role": "user", "content": "你好"}])
    assert out == "你好呀"


@pytest.mark.asyncio
async def test_call_llm_handles_empty_choices(monkeypatch):
    """上游返回空 choices 时给空串，不要炸"""
    fake = _FakeClient({"choices": []})
    monkeypatch.setattr(httpx, "AsyncClient", fake)
    monkeypatch.setattr(mod, "get_key_pool", lambda: _FakePool())

    assert await mod._call_llm([{"role": "user", "content": "你好"}]) == ""


def test_chat_endpoint_returns_content(client, monkeypatch):
    async def fake_call(messages, temperature=0.7, max_tokens=None, retry_index=0):
        return "林晚：你好"

    monkeypatch.setattr(mod, "_call_llm", fake_call)

    resp = client.post("/ai-assistant/chat", json={"messages": [{"role": "user", "content": "你好"}]})
    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True
    assert body["data"]["content"] == "林晚：你好"
