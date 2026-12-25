# -*- coding: utf-8 -*-
"""剧本分析的统一 LLM 客户端 + /script-intel/analyze 的测试"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from fastapi.testclient import TestClient

from modules.characters import llm_client as llm
from modules.characters.llm_client import (
    DEFAULT_LOCAL_BASE_URL,
    LLMError,
    OpenAICompatClient,
    build_client,
    resolve_local_defaults,
)


class _Resp:
    def __init__(self, status_code=200, payload=None, text=""):
        self.status_code = status_code
        self._payload = payload
        self.text = text or json.dumps(payload or {})

    def json(self):
        if self._payload is None:
            raise json.JSONDecodeError("x", "", 0)
        return self._payload


class _FakeHttpx:
    """替掉 httpx.Client，记录请求并返回预设响应"""

    def __init__(self, resp, record):
        self._resp = resp
        self._record = record

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def post(self, url, headers=None, json=None):
        self._record.append({"url": url, "headers": headers, "json": json})
        if isinstance(self._resp, Exception):
            raise self._resp
        return self._resp


def test_openai_client_requires_base_and_model():
    with pytest.raises(LLMError):
        OpenAICompatClient("", "m")
    with pytest.raises(LLMError):
        OpenAICompatClient("http://x/v1", "")


def test_openai_client_returns_content(monkeypatch):
    rec = []
    resp = _Resp(payload={"choices": [{"message": {"content": "{\"a\":1}"}}]})
    monkeypatch.setattr(llm.httpx, "Client", lambda timeout=None: _FakeHttpx(resp, rec))

    client = OpenAICompatClient("http://127.0.0.1:11434/v1", "qwen", api_key="k")
    out = client.chat([{"role": "user", "content": "hi"}])

    assert out == '{"a":1}'
    assert rec[0]["url"] == "http://127.0.0.1:11434/v1/chat/completions"
    assert rec[0]["headers"]["Authorization"] == "Bearer k"
    assert rec[0]["json"]["stream"] is False


def test_openai_client_http_error_is_readable(monkeypatch):
    monkeypatch.setattr(
        llm.httpx, "Client", lambda timeout=None: _FakeHttpx(_Resp(401, text="bad key"), [])
    )
    client = OpenAICompatClient("http://x/v1", "m")
    with pytest.raises(LLMError) as ei:
        client.chat([{"role": "user", "content": "hi"}])
    assert "401" in str(ei.value)


def test_openai_client_empty_choices(monkeypatch):
    monkeypatch.setattr(llm.httpx, "Client", lambda timeout=None: _FakeHttpx(_Resp(payload={}), []))
    client = OpenAICompatClient("http://x/v1", "m")
    with pytest.raises(LLMError):
        client.chat([{"role": "user", "content": "hi"}])


def test_local_defaults(monkeypatch):
    assert resolve_local_defaults() == (DEFAULT_LOCAL_BASE_URL, llm.DEFAULT_LOCAL_MODEL)
    assert resolve_local_defaults("http://127.0.0.1:1234/v1", "x") == (
        "http://127.0.0.1:1234/v1",
        "x",
    )


def test_build_client_local_uses_openai_compat():
    client, used = build_client("local", base_url="", model="")
    assert used == "local"
    assert isinstance(client, OpenAICompatClient)


def test_build_client_cloud_with_base_url():
    client, used = build_client("cloud", base_url="https://api.x.com/v1", model="m", api_key="k")
    assert used == "cloud"
    assert isinstance(client, OpenAICompatClient)
    assert client.model == "m"


def test_build_client_cloud_without_key_raises(monkeypatch):
    # 没有 base_url 时回落到 Agnes，没 key 应当直接报可读错误
    class _Pool:
        def get_current_key(self):
            return None

    monkeypatch.setattr("utils.key_pool.get_key_pool", lambda: _Pool(), raising=True)
    with pytest.raises(LLMError):
        build_client("cloud")


# ---------------------------------------------------------------
# /script-intel/analyze
# ---------------------------------------------------------------
@pytest.fixture()
def api():
    from main import app

    return TestClient(app)


def test_analyze_rejects_empty(api):
    r = api.post("/script-intel/analyze", json={"text": "   "})
    assert r.status_code == 400


def test_analyze_uses_client_result(api, monkeypatch):
    class _StubLLM:
        def chat(self, messages, max_tokens=4000):
            return json.dumps(
                {
                    "characters": [
                        {"name": "林晚", "appearance": "清瘦", "voice_description": "清冷"}
                    ],
                    "scenes": [{"name": "天台", "location": "楼顶"}],
                    "props": [],
                    "summary": "测试",
                }
            )

    monkeypatch.setattr(
        "api.script_intel.build_client", lambda *a, **k: (_StubLLM(), "cloud"), raising=True
    )
    r = api.post("/script-intel/analyze", json={"text": "林晚：你来了。", "provider": "cloud"})
    body = r.json()
    assert body["success"] is True
    assert body["draft"] is True
    assert body["provider_used"] == "cloud"
    assert body["degraded"] is False
    assert body["data"]["characters"][0]["name"] == "林晚"


def test_analyze_degrades_to_regex(api, monkeypatch):
    def boom(*a, **k):
        raise LLMError("连不上")

    monkeypatch.setattr("api.script_intel.build_client", boom, raising=True)
    r = api.post("/script-intel/analyze", json={"text": "林晚：你来了。\n顾深：嗯。"})
    body = r.json()
    assert body["provider_used"] == "regex"
    assert body["degraded"] is True
    names = {c["name"] for c in body["data"]["characters"]}
    assert {"林晚", "顾深"} <= names


def test_provider_chain():
    from api.script_intel import _provider_chain

    assert _provider_chain("auto") == ["cloud", "local"]
    assert _provider_chain("local") == ["local"]
    assert _provider_chain("cloud") == ["cloud"]


# ---------------------------------------------------------------
# 分析质量：废值清洗 + 提示词硬约束
# ---------------------------------------------------------------
def test_empty_words_are_stripped():
    from modules.characters.character_extractor import CharacterExtractor

    ex = CharacterExtractor(llm_client=None)
    raw = json.dumps(
        {
            "characters": [
                {"name": "林晚", "appearance": "未描述", "voice_description": "不详", "gender": "female"}
            ],
            "scenes": [{"name": "天台", "location": "未知", "time_of_day": "夜晚"}],
        }
    )
    result = ex._parse_response(raw)
    card = result.characters[0]
    assert card.appearance == ""
    assert card.voice_description == ""
    # 字段空了就必须标成「推断/待补」，前端才能提示
    assert card.inferred is True
    assert result.scenes[0].location == ""


def test_good_fields_keep_inferred_false():
    from modules.characters.character_extractor import CharacterExtractor

    ex = CharacterExtractor(llm_client=None)
    raw = json.dumps(
        {
            "characters": [
                {
                    "name": "林晚",
                    "appearance": "二十出头，黑色及肩直发，丹凤眼",
                    "voice_description": "女声，偏低偏冷",
                    "inferred": False,
                }
            ]
        }
    )
    card = ex._parse_response(raw).characters[0]
    assert card.inferred is False
    assert "丹凤眼" in card.appearance


def test_prompt_forbids_empty_fields():
    from modules.characters.character_extractor import CharacterExtractor

    prompt = CharacterExtractor(llm_client=None)._build_prompt("林晚：你来了。")
    assert "未描述" in prompt  # 明确列为禁止值
    assert "inferred" in prompt  # 要求标推断
    assert "景别" not in prompt  # 不越界到分镜
