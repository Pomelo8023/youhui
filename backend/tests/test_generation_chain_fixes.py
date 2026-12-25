# -*- coding: utf-8 -*-
"""生成链路修复的回归测试

覆盖三个曾经会"生成成功却用不了"的坑：
1. 项目流水线把 /result 的嵌套结构拍平（否则每次成功都被判失败重试 3 次）
2. 合成能解析 /data/... 这类本机相对地址
3. 静帧/上传图按 app_root 读取（打包后不是 _internal）
"""

import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))


class _FakeResponse:
    def __init__(self, payload):
        self._payload = payload
        self.ok = True
        self.status_code = 200

    def json(self):
        return self._payload


def test_poll_job_flattens_nested_result(monkeypatch):
    from modules.short_drama import project_pipeline as pp

    def fake_get(url, **_kwargs):
        if url.endswith("/status"):
            return _FakeResponse({"status": "completed"})
        return _FakeResponse({
            "success": True,
            "job_id": "job-1",
            "result": {
                "type": "video",
                "url": "/generate/file?filename=a.mp4",
                "local_path": r"C:\tmp\a.mp4",
            },
        })

    monkeypatch.setattr(pp.requests, "get", fake_get)
    out = pp._poll_job("job-1")

    assert out["status"] == "completed"
    assert out["video_path"] == r"C:\tmp\a.mp4"
    assert out["local_path"] == r"C:\tmp\a.mp4"


def test_poll_job_reports_failure_when_result_empty(monkeypatch):
    from modules.short_drama import project_pipeline as pp

    def fake_get(url, **_kwargs):
        if url.endswith("/status"):
            return _FakeResponse({"status": "completed"})
        return _FakeResponse({"success": False, "error": "输出为空"})

    monkeypatch.setattr(pp.requests, "get", fake_get)
    out = pp._poll_job("job-2")

    assert out["status"] == "failed"
    assert "输出为空" in out["error"]


def test_materialize_resolves_static_path_from_app_root(tmp_path, monkeypatch):
    from api import video_compose as vc

    still = tmp_path / "data" / "stills" / "a.png"
    still.parent.mkdir(parents=True)
    still.write_bytes(b"png")

    monkeypatch.setattr(vc, "app_root", lambda: tmp_path)
    monkeypatch.setattr(vc, "_BACKEND_ROOT", tmp_path / "_none")

    assert vc._materialize_sources(["/data/stills/a.png"]) == [str(still)]


def test_comfy_media_reads_static_path_from_app_root(tmp_path, monkeypatch):
    from utils import comfy_media

    still = tmp_path / "data" / "stills" / "b.png"
    still.parent.mkdir(parents=True)
    still.write_bytes(b"png")

    monkeypatch.setattr(comfy_media, "app_root", lambda: tmp_path)
    monkeypatch.setattr(comfy_media, "BACKEND_ROOT", tmp_path / "_none")

    data, ext = comfy_media._read_local("/data/stills/b.png")
    assert data == b"png"
    assert ext == ".png"


def test_extract_accepts_unknown_output_key(monkeypatch):
    """自定义保存节点（XB_SaveVideo）键名不固定时也要能取到产物"""
    from workflow_engine.workflow_engine import OutputExtractor

    extractor = OutputExtractor({"type": "video", "match": {"type": "XB_SaveVideo"}})
    monkeypatch.setattr(extractor, "_locate_output_file", lambda *a, **k: r"C:\tmp\a.mp4")

    result = extractor.extract(
        {
            "outputs": {
                "199": {"some_custom_key": [{"filename": "a.mp4", "subfolder": "youhui", "type": "output"}]}
            },
            "prompt": [1, "pid", {"199": {"class_type": "XB_SaveVideo"}}],
        },
        "pid",
    )

    assert result["success"] is True
    assert result["local_path"] == r"C:\tmp\a.mp4"
    assert "filename=a.mp4" in result["url"]
