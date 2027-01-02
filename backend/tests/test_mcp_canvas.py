# -*- coding: utf-8 -*-
import asyncio
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from api import mcp as mcp_api


def test_mcp_canvas_tools_are_listed():
    names = {tool["name"] for tool in mcp_api.TOOLS}
    assert {"get_canvas", "save_canvas", "auto_layout_canvas"}.issubset(names)


def test_get_canvas_uses_canvas_endpoint(monkeypatch):
    calls = []

    def fake_http(method, path, payload=None, timeout=30.0):
        calls.append((method, path, payload))
        return {"success": True, "data": {"revision": 2, "nodes": [], "edges": []}}

    monkeypatch.setattr(mcp_api, "_local_http", fake_http)
    res = asyncio.run(mcp_api._call_tool("get_canvas", {"project_id": "p1", "episode": 2}))
    assert res["data"]["revision"] == 2
    assert calls == [("GET", "/creative/projects/p1/canvas?episode=2", None)]


def test_save_canvas_normalizes_nodes_edges_and_reads_revision(monkeypatch):
    calls = []

    def fake_http(method, path, payload=None, timeout=30.0):
        calls.append((method, path, payload))
        if method == "GET" and path.startswith("/creative/projects/p1/canvas"):
            return {"success": True, "data": {"revision": 3, "id": "canvas_p1_1", "title": "旧标题"}}
        if method == "PUT" and path.startswith("/creative/projects/p1/canvas"):
            return {"success": True, "data": {"revision": 4, **payload}}
        raise AssertionError((method, path))

    monkeypatch.setattr(mcp_api, "_local_http", fake_http)
    result = asyncio.run(mcp_api._call_tool("save_canvas", {
        "project_id": "p1",
        "nodes": [
            {"id": "shot:s1", "position": {"x": 10, "y": 20}},
            {"id": "asset:character:c1", "type": "asset", "position": {"x": 0, "y": -240}},
        ],
        "edges": [
            {"source": "asset:character:c1", "target": "shot:s1", "data": {"relation": "reference"}},
        ],
    }))
    assert result["data"]["revision"] == 4
    put_path, payload = calls[-1][1], calls[-1][2]
    assert put_path == "/creative/projects/p1/canvas?episode=1"
    assert payload["expectedRevision"] == 3
    assert payload["title"] == "旧标题"
    assert payload["id"] == "canvas_p1_1"
    shot_node, asset_node = payload["nodes"]
    assert shot_node["type"] == "shot"
    assert shot_node["data"] == {"shotId": "s1"}
    assert shot_node["width"] == 340 and shot_node["height"] == 300
    assert asset_node["type"] == "asset"
    assert asset_node["data"] == {"assetType": "character", "assetId": "c1"}
    assert asset_node["width"] == 220 and asset_node["height"] == 168
    assert payload["edges"][0]["id"] == "edge:asset:character:c1->shot:s1:0"
    assert payload["edges"][0]["data"] == {"relation": "reference"}


def test_save_canvas_respects_explicit_revision_without_get(monkeypatch):
    calls = []

    def fake_http(method, path, payload=None, timeout=30.0):
        calls.append((method, path, payload))
        return {"success": True, "data": {"revision": 5}}

    monkeypatch.setattr(mcp_api, "_local_http", fake_http)
    asyncio.run(mcp_api._call_tool("save_canvas", {
        "project_id": "p1",
        "episode": 2,
        "expected_revision": 4,
        "nodes": [],
        "edges": [],
    }))
    assert len(calls) == 1
    assert calls[0][0] == "PUT"
    assert calls[0][1] == "/creative/projects/p1/canvas?episode=2"
    assert calls[0][2]["expectedRevision"] == 4


def test_auto_layout_canvas_filters_episode_and_keeps_assets(monkeypatch):
    calls = []

    def fake_http(method, path, payload=None, timeout=30.0):
        calls.append((method, path, payload))
        if method == "GET" and path == "/creative/projects/p1/canvas?episode=1":
            return {"success": True, "data": {
                "revision": 2,
                "viewport": {"x": 5, "y": 6, "zoom": 1.2},
                "nodes": [
                    {"id": "asset:character:c1", "type": "asset", "position": {"x": 100, "y": 100}, "data": {"assetType": "character", "assetId": "c1"}},
                    {"id": "shot:legacy", "type": "shot", "position": {"x": 0, "y": 0}, "data": {"shotId": "legacy"}},
                ],
            }}
        if path == "/creative/projects/p1":
            return {"success": True, "data": {
                "id": "p1", "name": "测试项目",
                "shots": [
                    {"id": "s1", "index": 0, "episode": 1, "characterIds": ["c1"]},
                    {"id": "s2", "index": 1, "episode": 2},
                ],
            }}
        if method == "PUT" and path == "/creative/projects/p1/canvas?episode=1":
            return {"success": True, "data": {"revision": 3, **payload}}
        raise AssertionError((method, path))

    monkeypatch.setattr(mcp_api, "_local_http", fake_http)
    res = asyncio.run(mcp_api._call_tool("auto_layout_canvas", {"project_id": "p1", "episode": 1}))
    saved = res["data"]
    assert saved["revision"] == 3
    assert saved["viewport"] == {"x": 5.0, "y": 6.0, "zoom": 1.2}
    assert [n["id"] for n in saved["nodes"]] == ["asset:character:c1", "shot:s1"]
    assert [e["id"] for e in saved["edges"]] == ["ref:asset:character:c1->shot:s1"]
    assert saved["expectedRevision"] == 2


def test_canvas_tools_validate_ids_and_episode():
    with pytest.raises(mcp_api.ToolError):
        asyncio.run(mcp_api._call_tool("get_canvas", {"project_id": "../x"}))
    with pytest.raises(mcp_api.ToolError):
        asyncio.run(mcp_api._call_tool("get_canvas", {"project_id": "p1?x=1"}))
    with pytest.raises(mcp_api.ToolError):
        asyncio.run(mcp_api._call_tool("get_canvas", {"project_id": "p1", "episode": 0}))
    with pytest.raises(mcp_api.ToolError):
        asyncio.run(mcp_api._call_tool("save_canvas", {"project_id": "p1", "nodes": "bad", "edges": []}))
