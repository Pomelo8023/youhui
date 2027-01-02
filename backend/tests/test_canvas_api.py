# -*- coding: utf-8 -*-
"""无限画布 API：保存、读取、乐观锁、校验与清理。"""

import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest
from fastapi.testclient import TestClient

from main import app


def _document(project_id: str, episode: int = 1, x: float = 0):
    return {
        "schemaVersion": 1,
        "id": f"canvas_{project_id}_{episode}",
        "projectId": project_id,
        "episode": episode,
        "title": "第 1 集画布",
        "viewport": {"x": 0, "y": 0, "zoom": 1},
        "nodes": [
            {
                "id": "shot:s1",
                "type": "shot",
                "position": {"x": x, "y": 0},
                "width": 340,
                "height": 300,
                "data": {"shotId": "s1"},
            },
            {
                "id": "shot:s2",
                "type": "shot",
                "position": {"x": x + 430, "y": 0},
                "width": 340,
                "height": 300,
                "data": {"shotId": "s2"},
            },
        ],
        "edges": [
            {
                "id": "seq:shot:s1->shot:s2",
                "source": "shot:s1",
                "target": "shot:s2",
                "type": "smoothstep",
                "data": {"relation": "sequence"},
            }
        ],
    }


@pytest.fixture
def client():
    return TestClient(app, client=("127.0.0.1", 50000))


def test_canvas_roundtrip_and_revision(client):
    pid = f"canvas_test_{uuid.uuid4().hex[:10]}"
    try:
        empty = client.get(f"/creative/projects/{pid}/canvas", params={"episode": 1})
        assert empty.status_code == 200
        assert empty.json()["data"] is None

        first = client.put(
            f"/creative/projects/{pid}/canvas",
            params={"episode": 1},
            json={**_document(pid), "expectedRevision": 0},
        )
        assert first.status_code == 200, first.text
        saved = first.json()["data"]
        assert saved["revision"] == 1
        assert saved["projectId"] == pid
        assert saved["nodes"][0]["data"]["shotId"] == "s1"

        loaded = client.get(f"/creative/projects/{pid}/canvas", params={"episode": 1})
        assert loaded.status_code == 200
        assert loaded.json()["data"]["revision"] == 1
        assert loaded.json()["data"]["edges"][0]["source"] == "shot:s1"

        second = client.put(
            f"/creative/projects/{pid}/canvas",
            params={"episode": 1},
            json={**_document(pid, x=100), "expectedRevision": 1},
        )
        assert second.status_code == 200, second.text
        assert second.json()["data"]["revision"] == 2
        assert second.json()["data"]["nodes"][0]["position"]["x"] == 100

        stale = client.put(
            f"/creative/projects/{pid}/canvas",
            params={"episode": 1},
            json={**_document(pid, x=999), "expectedRevision": 1},
        )
        assert stale.status_code == 409
        assert stale.json()["detail"]["currentRevision"] == 2
    finally:
        client.delete(f"/creative/projects/{pid}/canvas")


def test_canvas_is_isolated_by_episode(client):
    pid = f"canvas_ep_{uuid.uuid4().hex[:10]}"
    try:
        doc1 = _document(pid, episode=1)
        doc2 = _document(pid, episode=2, x=50)
        assert client.put(f"/creative/projects/{pid}/canvas", params={"episode": 1}, json=doc1).status_code == 200
        assert client.put(f"/creative/projects/{pid}/canvas", params={"episode": 2}, json=doc2).status_code == 200

        got1 = client.get(f"/creative/projects/{pid}/canvas", params={"episode": 1}).json()["data"]
        got2 = client.get(f"/creative/projects/{pid}/canvas", params={"episode": 2}).json()["data"]
        assert got1["nodes"][0]["position"]["x"] == 0
        assert got2["nodes"][0]["position"]["x"] == 50
    finally:
        client.delete(f"/creative/projects/{pid}/canvas")


def test_canvas_rejects_unsafe_or_invalid_graph(client):
    bad_id = client.get("/creative/projects/..%2Fevil/canvas")
    assert bad_id.status_code in (400, 404)

    pid = f"canvas_bad_{uuid.uuid4().hex[:10]}"
    bad_edge = _document(pid)
    bad_edge["edges"][0]["target"] = "shot:missing"
    res = client.put(f"/creative/projects/{pid}/canvas", json=bad_edge)
    assert res.status_code == 422

    dup = _document(pid)
    dup["nodes"].append(dict(dup["nodes"][0]))
    res = client.put(f"/creative/projects/{pid}/canvas", json=dup)
    assert res.status_code == 422

    mismatch = client.put(
        f"/creative/projects/{pid}/canvas",
        params={"episode": 2},
        json=_document(pid, episode=1),
    )
    assert mismatch.status_code == 400


def test_canvas_delete_all(client):
    pid = f"canvas_del_{uuid.uuid4().hex[:10]}"
    assert client.put(f"/creative/projects/{pid}/canvas", params={"episode": 1}, json=_document(pid)).status_code == 200
    assert client.put(f"/creative/projects/{pid}/canvas", params={"episode": 2}, json=_document(pid, episode=2)).status_code == 200
    deleted = client.delete(f"/creative/projects/{pid}/canvas")
    assert deleted.status_code == 200
    assert deleted.json()["deleted"] == 2
    assert client.get(f"/creative/projects/{pid}/canvas", params={"episode": 1}).json()["data"] is None
