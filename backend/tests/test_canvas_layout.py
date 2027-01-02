# -*- coding: utf-8 -*-
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from services.canvas_layout import (
    ASSET_NODE_HEIGHT,
    ASSET_NODE_WIDTH,
    SHOT_NODE_HEIGHT,
    SHOT_NODE_WIDTH,
    auto_layout_document,
)


def _shot(shot_id, index, episode=1, **extra):
    shot = {"id": shot_id, "index": index, "episode": episode, "title": shot_id}
    shot.update(extra)
    return shot


def test_auto_layout_grid_and_preserved_assets():
    shots = [_shot(f"s{i}", i) for i in range(5)]
    existing = {
        "id": "canvas_p1_1",
        "title": "旧画布",
        "revision": 3,
        "viewport": {"x": 12, "y": 34, "zoom": 1.5},
        "nodes": [
            {"id": "shot:old", "type": "shot", "position": {"x": 999, "y": 999}, "data": {"shotId": "old"}},
            {"id": "asset:scene:sc1", "type": "asset", "position": {"x": 300, "y": -100}, "data": {"assetType": "scene", "assetId": "sc1"}},
            {"id": "asset:character:c1", "type": "asset", "position": {"x": 0, "y": -200}, "data": {"assetType": "character", "assetId": "c1"}},
        ],
    }
    doc = auto_layout_document("p1", 1, shots, existing=existing, title="项目名")

    assert doc["schemaVersion"] == 1
    assert doc["id"] == "canvas_p1_1"
    assert doc["title"] == "旧画布"
    assert doc["viewport"] == {"x": 12.0, "y": 34.0, "zoom": 1.5}

    assets = [n for n in doc["nodes"] if n["type"] == "asset"]
    shot_nodes = [n for n in doc["nodes"] if n["type"] == "shot"]
    assert [n["id"] for n in assets] == ["asset:character:c1", "asset:scene:sc1"]
    assert all(n["position"]["y"] == -240.0 for n in assets)
    assert assets[0]["position"]["x"] == 0.0
    assert assets[1]["position"]["x"] == ASSET_NODE_WIDTH + 40
    assert all(n["width"] == ASSET_NODE_WIDTH and n["height"] == ASSET_NODE_HEIGHT for n in assets)

    assert [n["id"] for n in shot_nodes] == [f"shot:s{i}" for i in range(5)]
    assert shot_nodes[0]["position"] == {"x": 0.0, "y": 0.0}
    assert shot_nodes[3]["position"] == {"x": 3 * (SHOT_NODE_WIDTH + 90), "y": 0.0}
    assert shot_nodes[4]["position"] == {"x": 0.0, "y": SHOT_NODE_HEIGHT + 80}
    assert all(n["width"] == SHOT_NODE_WIDTH and n["height"] == SHOT_NODE_HEIGHT for n in shot_nodes)


def test_auto_layout_derives_sequence_and_reference_edges():
    shots = [
        _shot("s1", 0, characterIds=["c1"], sceneId="sc1", propIds=["p1"]),
        _shot("s2", 1),
    ]
    existing = {
        "nodes": [
            {"id": "asset:character:c1", "type": "asset", "position": {"x": 0, "y": -240}, "data": {"assetType": "character", "assetId": "c1"}},
            {"id": "asset:scene:sc1", "type": "asset", "position": {"x": 260, "y": -240}, "data": {"assetType": "scene", "assetId": "sc1"}},
            # p1 没有放到画布上，不应该画参考线
        ],
        "edges": [{"id": "old", "source": "a", "target": "b"}],
    }
    doc = auto_layout_document("p1", 1, shots, existing=existing)
    edge_ids = [e["id"] for e in doc["edges"]]
    assert edge_ids == [
        "seq:shot:s1->shot:s2",
        "ref:asset:character:c1->shot:s1",
        "ref:asset:scene:sc1->shot:s1",
    ]
    ref_edge = doc["edges"][1]
    assert ref_edge["data"] == {"relation": "reference", "assetType": "character", "assetId": "c1"}
    assert ref_edge["sourceHandle"] == "out" and ref_edge["targetHandle"] == "in"


def test_auto_layout_empty_shots_only_keeps_assets():
    doc = auto_layout_document("p1", 2, [], existing={"nodes": [
        {"id": "asset:prop:p1", "type": "asset", "position": {"x": 0, "y": 0}, "data": {"assetType": "prop", "assetId": "p1"}},
    ]})
    assert [n["id"] for n in doc["nodes"]] == ["asset:prop:p1"]
    assert doc["edges"] == []
    assert doc["id"] == "canvas_p1_2"
