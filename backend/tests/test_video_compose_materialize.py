# -*- coding: utf-8 -*-
"""合成入口的素材本地化：云端 URL 不能直接丢给 FFmpeg"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from api import video_compose


def test_http_url_is_downloaded(monkeypatch):
    monkeypatch.setattr(video_compose, "_download_video", lambda url: "/cache/" + url.rsplit("/", 1)[-1])
    assert video_compose._materialize_sources(["https://cdn.example.com/a.mp4"]) == ["/cache/a.mp4"]


def test_download_failure_keeps_original_url(monkeypatch):
    def boom(url):
        raise RuntimeError("网络错误")

    monkeypatch.setattr(video_compose, "_download_video", boom)
    url = "https://cdn.example.com/b.mp4"
    assert video_compose._materialize_sources([url]) == [url]


def test_local_path_untouched(tmp_path):
    f = tmp_path / "x.mp4"
    f.write_bytes(b"0")
    assert video_compose._materialize_sources([str(f)]) == [str(f)]


def test_absolute_static_path_maps_to_backend_root(tmp_path, monkeypatch):
    monkeypatch.setattr(video_compose, "_BACKEND_ROOT", tmp_path)
    target = tmp_path / "data" / "videos" / "c.mp4"
    target.parent.mkdir(parents=True)
    target.write_bytes(b"0")
    assert video_compose._materialize_sources(["/data/videos/c.mp4"]) == [str(target)]
    assert os.path.exists(str(target))
