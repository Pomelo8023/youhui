# -*- coding: utf-8 -*-
"""先静帧、后开拍：闸门与首帧转换"""
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from modules.short_drama.still_frame import gate_message, to_first_frame_value


def _project(shots):
    return SimpleNamespace(project_id="proj_test", shots=shots, characters=[], aspect_ratio="9:16")


def test_gate_passes_when_all_confirmed():
    p = _project([
        {"still_url": "/data/stills/a.png", "still_confirmed": True},
        {"first_frame": "/data/stills/b.png", "still_confirmed": True},
    ])
    assert gate_message(p, [0, 1]) is None


def test_gate_lists_unconfirmed_shots_one_based():
    p = _project([
        {"still_url": "/data/stills/a.png", "still_confirmed": True},
        {"still_url": "/data/stills/b.png", "still_confirmed": False},
        {},
    ])
    msg = gate_message(p, [0, 1, 2])
    assert msg and "镜头 2" in msg and "3" in msg


def test_gate_ignores_out_of_range():
    p = _project([{"still_confirmed": True, "still_url": "/a.png"}])
    assert gate_message(p, [0, 5]) is None


def test_first_frame_keeps_http_url():
    assert to_first_frame_value("https://cdn.example.com/a.png") == "https://cdn.example.com/a.png"


def test_first_frame_converts_local_file_to_data_uri():
    from core.runtime_paths import writable_dir

    target = writable_dir("data/stills") / "_test_frame.png"
    target.write_bytes(b"\x89PNG\r\n\x1a\nfake")
    try:
        value = to_first_frame_value("/data/stills/_test_frame.png")
        assert value and value.startswith("data:image/png;base64,")
    finally:
        target.unlink(missing_ok=True)


def test_first_frame_missing_file_returns_none():
    assert to_first_frame_value("/data/stills/not-exists.png") is None
    assert to_first_frame_value("") is None


def test_still_endpoint_rejects_empty_prompt():
    from fastapi.testclient import TestClient
    from main import app

    client = TestClient(app, client=("127.0.0.1", 50000))
    res = client.post("/still", json={"prompt": "  "})
    assert res.status_code == 400
