# -*- coding: utf-8 -*-
"""工作流仓库自动更新 + 嫁接分类层测试（不联网）。"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parents[1]
PROJECT_ROOT = BACKEND_DIR.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from workflow_engine.updater import (  # noqa: E402
    FetchError,
    HttpResponse,
    UrllibFetcher,
    WorkflowUpdater,
    classify_category,
    classify_model_family,
    is_safe_template_path,
    normalize_template,
    sha256_bytes,
)
from workflow_engine.updater.adapter import _ensure_prompt_mapping  # noqa: E402
from workflow_engine.updater.http_client import ensure_http_url  # noqa: E402
from workflow_engine.updater.validator import validate_entry_basic  # noqa: E402


def _workflow_raw(ckpt: str = "model.safetensors", prompt: str = "a cat") -> dict:
    return {
        "1": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": ckpt}},
        "2": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["1", 0]}},
        "3": {"class_type": "EmptyLatentImage", "inputs": {"width": 512, "height": 512, "batch_size": 1}},
        "4": {"class_type": "KSampler", "inputs": {
            "seed": 1, "steps": 20, "cfg": 7, "sampler_name": "euler", "scheduler": "normal",
            "model": ["1", 0], "positive": ["2", 0], "negative": ["2", 0], "latent_image": ["3", 0],
        }},
        "5": {"class_type": "VAEDecode", "inputs": {"samples": ["4", 0], "vae": ["1", 2]}},
        "6": {"class_type": "SaveImage", "inputs": {"images": ["5", 0], "filename_prefix": "x"}},
    }


def _raw_bytes(**kwargs) -> bytes:
    return json.dumps(_workflow_raw(**kwargs), ensure_ascii=False).encode("utf-8")


class FakeHttp:
    def __init__(self, routes: dict):
        self.routes = routes
        self.calls: list = []

    def get(self, url: str, *, headers=None, timeout: float = 8.0, max_bytes: int = 2 * 1024 * 1024):
        self.calls.append((url, dict(headers or {})))
        if url not in self.routes:
            raise FetchError(f"HTTP 404: {url}")
        value = self.routes[url]
        if callable(value):
            value = value(dict(headers or {}))
        if isinstance(value, HttpResponse):
            return value
        return HttpResponse(status=200, body=value, headers={"etag": '"v1"'}, url=url)


MANIFEST_URL = "https://example.test/workflows/manifest.json"
BASE = "https://example.test/"


def _manifest(entries: list, app_min_version: str = "1.0.0") -> bytes:
    payload = {
        "schema_version": 1,
        "generated_at": "2026-12-29T00:00:00Z",
        "app_min_version": app_min_version,
        "source": {"repo": "test/repo", "branch": "main", "raw_base": BASE},
        "templates": entries,
    }
    return json.dumps(payload, ensure_ascii=False).encode("utf-8")


def _entry(tid: str, repo_path: str, raw: bytes, version: str = "1.0.0", **extra) -> dict:
    entry = {
        "id": tid,
        "name": extra.pop("name", "Demo 文生图"),
        "version": version,
        "format": "comfyui-workflow",
        "repo_path": repo_path,
        "sha256": sha256_bytes(raw),
        "size": len(raw),
        "author": "tester",
        "license": "MIT",
    }
    entry.update(extra)
    return entry


def _make_updater(tmp_path: Path, routes: dict, *, comfy_models: list | None = None) -> WorkflowUpdater:
    comfy_base = tmp_path / "comfyui"
    models_dir = comfy_base / "ComfyUI" / "models" / "checkpoints"
    models_dir.mkdir(parents=True, exist_ok=True)
    for name in (comfy_models if comfy_models is not None else ["model.safetensors"]):
        (models_dir / name).write_bytes(b"fake-weight")
    return WorkflowUpdater(
        templates_dir=str(tmp_path / "templates"),
        state_dir=str(tmp_path / "state"),
        manifest_url=MANIFEST_URL,
        manifest_mirrors=[],
        template_bases=[BASE],
        comfyui_url="",
        comfyui_base_dir=str(comfy_base),
        app_version="2.2.0",
        http=FakeHttp(routes),
        now_fn=lambda: routes.get("__now__", 1_800_000_000.0),
    )


def test_adapter_classifies_by_name_and_model_family():
    assert classify_category(name="Qwen-Image 2.1 GGUF 图片编辑")["category"] == "edit"
    assert classify_category(name="MiniMax H3 视频超分放大")["category"] == "upscale"
    assert classify_category(name="文生视频_minimax_h3_t2v")["category"] == "t2v"
    assert classify_category(name="basic-workflow-v03", path_text="basics/building-up")["category"] == "other"

    h3_video = classify_model_family(
        name="MiniMax H3 视频超分放大",
        path_text="minimax-h3/workflows/04-upscale.json",
    )
    assert h3_video["model_id"] == "minimax-h3-local"
    h3_image = classify_model_family(
        name="MiniMax H3 Image 图片编辑",
        path_text="image_minimax_h3_image_edit.json",
    )
    assert h3_image["model_id"] == "minimax-image"
    h3_i2v = classify_model_family(
        name="MiniMax H3 Image to Video",
        path_text="video_minimax_h3_i2v.json",
    )
    assert h3_i2v["model_id"] == "minimax-h3-local"


def test_adapter_safe_paths_and_community_sources_are_valid():
    assert is_safe_template_path("community/alesha-pro/qwen-image/t2i/demo")
    for bad in ("../evil", "/abs/path", "C:/win", "a/../b", ".hidden/x", "a//b"):
        assert not is_safe_template_path(bad)

    sources = json.loads((PROJECT_ROOT / "workflows" / "community" / "sources.json").read_text(encoding="utf-8"))
    authors = {e["author"] for e in sources["entries"]}
    assert len(authors) >= 3, "应包含多个不同作者"
    for item in sources["entries"]:
        raw = json.loads((PROJECT_ROOT / item["repo_path"]).read_text(encoding="utf-8-sig"))
        template = normalize_template(raw, item)
        assert template["id"] == item["id"]
        assert template["executable"] is True, item["id"]
        assert template["param_mapping"].get("prompt") or "upscale" in item["id"], f"缺提示词入口: {item['id']}"
        assert item["author"] == template["author"]
        assert item["license"] == "MIT"


def test_adapter_prompt_fallback_for_custom_text_encode_node():
    template = {
        "workflow": {
            "4": {"class_type": "TextEncodeQwenImage21", "inputs": {"prompt": "hello", "negative_prompt": ""}},
        },
        "param_mapping": {},
    }
    _ensure_prompt_mapping(template)
    assert template["param_mapping"]["prompt"] == {"match": {"node": "4"}, "field": "inputs.prompt"}


def test_auto_install_normalizes_and_classifies_community_workflow(tmp_path):
    raw = _raw_bytes()
    manifest = _manifest([_entry("community/tester/custom/t2i/demo", "workflows/demo.json", raw)])
    updater = _make_updater(tmp_path, {MANIFEST_URL: manifest, BASE + "workflows/demo.json": raw})

    result = updater.check(trigger="manual", apply=True)
    assert result["success"] is True
    assert result["updated"] and result["updated"][0]["action"] == "install"
    target = tmp_path / "templates" / "community/tester/custom/t2i/demo.json"
    assert target.is_file()
    data = json.loads(target.read_text(encoding="utf-8"))
    assert data["id"] == "community/tester/custom/t2i/demo"
    assert data["category"] == "t2i"
    assert data["category_label"] == "文生图"
    assert data["author"] == "tester"
    assert data["param_mapping"]["prompt"]["field"] == "inputs.text"
    assert data["required_models"][0]["filename"] == "model.safetensors"
    status = updater.status()
    assert status["installed_count"] == 1
    assert updater._state["last_transaction"]["entries"][0]["action"] == "install"


def test_manifest_304_cache_skips_redownload(tmp_path):
    raw = _raw_bytes()
    manifest = _manifest([_entry("community/tester/custom/t2i/demo", "workflows/demo.json", raw)])

    def manifest_route(headers):
        if headers.get("If-None-Match") == '"v1"':
            return HttpResponse(status=304, headers={"etag": '"v1"'}, url=MANIFEST_URL)
        return HttpResponse(status=200, body=manifest, headers={"etag": '"v1"'}, url=MANIFEST_URL)

    routes = {MANIFEST_URL: manifest_route, BASE + "workflows/demo.json": raw}
    updater = _make_updater(tmp_path, routes)
    first = updater.check(trigger="manual", apply=True)
    assert first["success"] and first["updated"]
    routes["__now__"] = 1_800_000_100.0
    second = updater.check(trigger="manual", apply=True)
    assert second["success"] is True
    assert second["manifest"]["unchanged_304"] is True
    template_calls = [u for u, _ in updater.http.calls if u.endswith("workflows/demo.json")]
    assert len(template_calls) == 1


def test_user_modified_template_is_never_overwritten(tmp_path):
    v1 = _raw_bytes(prompt="v1")
    manifest1 = _manifest([_entry("community/tester/custom/t2i/demo", "workflows/demo.json", v1, "1.0.0")])
    routes = {MANIFEST_URL: manifest1, BASE + "workflows/demo.json": v1}
    updater = _make_updater(tmp_path, routes)
    assert updater.check(trigger="manual", apply=True)["updated"]
    target = tmp_path / "templates/community/tester/custom/t2i/demo.json"
    original_text = target.read_text(encoding="utf-8")
    user_text = original_text.replace('"text": "v1"', '"text": "my own prompt"')
    assert user_text != original_text
    target.write_text(user_text, encoding="utf-8")

    v2 = _raw_bytes(prompt="v2")
    manifest2 = _manifest([_entry("community/tester/custom/t2i/demo", "workflows/demo.json", v2, "1.0.1")])
    routes[MANIFEST_URL] = manifest2
    routes[BASE + "workflows/demo.json"] = v2
    result = updater.check(trigger="manual", apply=True)
    assert any(s.get("reason") == "user_modified" for s in result["skipped"])
    assert target.read_text(encoding="utf-8") == user_text


def test_missing_dependency_is_pending_then_auto_applied_when_model_appears(tmp_path):
    raw = _raw_bytes()
    manifest = _manifest([_entry("community/tester/custom/t2i/demo", "workflows/demo.json", raw)])
    updater = _make_updater(tmp_path, {MANIFEST_URL: manifest, BASE + "workflows/demo.json": raw}, comfy_models=[])
    first = updater.check(trigger="manual", apply=True)
    assert first["updated"] == []
    assert first["pending"] and first["pending"][0]["reason"] == "missing_dependencies"
    assert "model.safetensors" in first["pending"][0]["missing_models"]
    target = tmp_path / "templates/community/tester/custom/t2i/demo.json"
    assert not target.exists()

    model_path = tmp_path / "comfyui/ComfyUI/models/checkpoints/model.safetensors"
    model_path.write_bytes(b"now-present")
    second = updater.check(trigger="manual", apply=True)
    assert second["updated"] and second["updated"][0]["action"] == "install"
    assert target.is_file()


def test_min_app_version_pending_and_bad_sha_rejected(tmp_path):
    raw = _raw_bytes()
    high = _entry("community/tester/custom/t2i/future", "workflows/future.json", raw, min_app_version="9.0.0")
    good = _raw_bytes(prompt="good")
    bad = _entry("community/tester/custom/t2i/bad", "workflows/bad.json", good)
    bad["sha256"] = "0" * 64
    manifest = _manifest([high, bad])
    routes = {
        MANIFEST_URL: manifest,
        BASE + "workflows/future.json": raw,
        BASE + "workflows/bad.json": good,
    }
    updater = _make_updater(tmp_path, routes)
    result = updater.check(trigger="manual", apply=True)
    assert result["updated"] == []
    assert any(p["reason"] == "app_version" for p in result["pending"])
    assert any(f["id"].endswith("/bad") for f in result["failed"])
    assert not (tmp_path / "templates/community/tester/custom/t2i/bad.json").exists()


def test_update_then_rollback_and_hold_prevents_reapply(tmp_path):
    v1 = _raw_bytes(prompt="v1")
    manifest1 = _manifest([_entry("community/tester/custom/t2i/demo", "workflows/demo.json", v1, "1.0.0")])
    routes = {MANIFEST_URL: manifest1, BASE + "workflows/demo.json": v1}
    updater = _make_updater(tmp_path, routes)
    assert updater.check(trigger="manual", apply=True)["updated"]
    target = tmp_path / "templates/community/tester/custom/t2i/demo.json"
    old_bytes = target.read_bytes()

    v2 = _raw_bytes(prompt="v2")
    manifest2 = _manifest([_entry("community/tester/custom/t2i/demo", "workflows/demo.json", v2, "1.0.1")])
    routes[MANIFEST_URL] = manifest2
    routes[BASE + "workflows/demo.json"] = v2
    second = updater.check(trigger="manual", apply=True)
    assert second["updated"] and second["updated"][0]["action"] == "update"
    new_bytes = target.read_bytes()
    assert new_bytes != old_bytes

    rb = updater.rollback("community/tester/custom/t2i/demo")
    assert rb.get("success") is True
    assert target.read_bytes() == old_bytes
    assert updater._state["holds"]["community/tester/custom/t2i/demo"]["hold_version"] == "1.0.1"

    third = updater.check(trigger="manual", apply=True)
    assert any(s.get("reason") == "rolled_back" for s in third["skipped"])
    assert target.read_bytes() == old_bytes

    v3 = _raw_bytes(prompt="v3")
    manifest3 = _manifest([_entry("community/tester/custom/t2i/demo", "workflows/demo.json", v3, "1.0.2")])
    routes[MANIFEST_URL] = manifest3
    routes[BASE + "workflows/demo.json"] = v3
    fourth = updater.check(trigger="manual", apply=True)
    assert fourth["updated"]
    assert json.loads(target.read_text(encoding="utf-8"))["workflow"]["2"]["inputs"]["text"] == "v3"


def test_repo_manifest_is_valid_and_every_file_matches_sha256():
    from workflow_engine.updater import validate_manifest_schema

    manifest = json.loads((PROJECT_ROOT / "workflows" / "manifest.json").read_text(encoding="utf-8"))
    validate_manifest_schema(manifest)
    community = [e for e in manifest["templates"] if str(e["id"]).startswith("community/")]
    assert len(community) >= 5
    assert len({e.get("author") for e in community}) >= 3
    for entry in manifest["templates"]:
        path = PROJECT_ROOT / entry["repo_path"]
        assert path.is_file(), entry["repo_path"]
        assert sha256_bytes(path.read_bytes()) == entry["sha256"], entry["id"]
        if entry["id"].startswith("community/"):
            assert is_safe_template_path(entry["id"])
            assert entry.get("license") == "MIT"


def test_full_rollback_consumes_backup_records(tmp_path):
    v1 = _raw_bytes(prompt="v1")
    manifest1 = _manifest([_entry("community/tester/custom/t2i/demo", "workflows/demo.json", v1, "1.0.0")])
    routes = {MANIFEST_URL: manifest1, BASE + "workflows/demo.json": v1}
    updater = _make_updater(tmp_path, routes)
    assert updater.check(trigger="manual", apply=True)["updated"]
    target = tmp_path / "templates/community/tester/custom/t2i/demo.json"
    old_bytes = target.read_bytes()

    v2 = _raw_bytes(prompt="v2")
    routes[MANIFEST_URL] = _manifest([_entry("community/tester/custom/t2i/demo", "workflows/demo.json", v2, "1.0.1")])
    routes[BASE + "workflows/demo.json"] = v2
    assert updater.check(trigger="manual", apply=True)["updated"]
    assert updater.status()["rollback_available"]

    rb = updater.rollback()
    assert rb.get("success") is True
    assert target.read_bytes() == old_bytes
    assert updater.status()["rollback_available"] == []


def test_startup_check_runs_again_after_cooldown(tmp_path):
    manifest = _manifest([])
    routes = {MANIFEST_URL: manifest, "__now__": 1_800_000_000.0}
    updater = _make_updater(tmp_path, routes)
    assert updater.check(trigger="foreground", apply=True)["success"] is True
    routes["__now__"] = 1_800_000_001.0
    assert updater.wait_for_initial_check().get("skipped") is True
    routes["__now__"] = 1_800_000_100.0
    assert updater.wait_for_initial_check()["success"] is True


def test_foreground_cooldown_and_backoff(tmp_path):
    manifest = _manifest([])
    routes = {MANIFEST_URL: manifest, "__now__": 1_800_000_000.0}
    updater = _make_updater(tmp_path, routes)
    first = updater.check(trigger="startup", apply=True)
    assert first["success"] is True
    second = updater.check(trigger="foreground", apply=True)
    assert second.get("skipped") is True and second.get("reason") == "cooldown"
    routes["__now__"] = 1_800_000_020.0
    third = updater.check(trigger="foreground", apply=True)
    assert third["success"] is True

    # 清单拉取失败：首次退避 10 分钟，不立即重试
    routes.pop(MANIFEST_URL)
    routes["__now__"] = 1_800_000_100.0
    failed = updater.check(trigger="foreground", apply=True)
    assert failed["success"] is False and failed["fail_count"] == 1
    assert failed["retry_in_seconds"] == 600
    routes["__now__"] = 1_800_000_200.0
    backed_off = updater.check(trigger="foreground", apply=True)
    assert backed_off.get("skipped") is True and backed_off.get("reason") == "backoff"

def test_manifest_etag_cache_survives_mirror_winner(tmp_path):
    raw = _raw_bytes()
    manifest = _manifest([_entry("community/tester/custom/t2i/demo", "workflows/demo.json", raw)])
    primary = "https://primary.test/workflows/manifest.json"
    mirror = "https://mirror.test/workflows/manifest.json"

    def primary_route(headers):
        raise FetchError("primary unavailable")

    def mirror_route(headers):
        if headers.get("If-None-Match") == '"v1"':
            return HttpResponse(status=304, headers={"etag": '"v1"'}, url=mirror)
        return HttpResponse(status=200, body=manifest, headers={"etag": '"v1"'}, url=mirror)

    comfy_base = tmp_path / "comfyui"
    models_dir = comfy_base / "ComfyUI" / "models" / "checkpoints"
    models_dir.mkdir(parents=True, exist_ok=True)
    (models_dir / "model.safetensors").write_bytes(b"fake-weight")
    routes = {primary: primary_route, mirror: mirror_route, BASE + "workflows/demo.json": raw}
    updater = WorkflowUpdater(
        templates_dir=str(tmp_path / "templates"),
        state_dir=str(tmp_path / "state"),
        manifest_url=primary,
        manifest_mirrors=[mirror],
        template_bases=[BASE],
        comfyui_url="",
        comfyui_base_dir=str(comfy_base),
        app_version="2.2.0",
        http=FakeHttp(routes),
    )
    first = updater.check(trigger="manual", apply=True, force=True)
    assert first["success"] is True and first["updated"]
    assert updater._state["manifest_url"] == mirror

    second = updater.check(trigger="manual", apply=True, force=True)
    assert second["success"] is True
    assert second["manifest"]["unchanged_304"] is True
    mirror_calls = [h for u, h in updater.http.calls if u == mirror]
    assert any(h.get("If-None-Match") == '"v1"' for h in mirror_calls)


def test_auto_apply_disabled_lists_available_then_manual_apply(tmp_path):
    raw = _raw_bytes()
    manifest = _manifest([_entry("community/tester/custom/t2i/demo", "workflows/demo.json", raw)])
    updater = _make_updater(tmp_path, {MANIFEST_URL: manifest, BASE + "workflows/demo.json": raw})
    updater.set_preferences(auto_apply=False)

    first = updater.check(trigger="manual", force=True)
    assert first["success"] is True
    assert first["updated"] == []
    assert first["available"] and first["available"][0]["id"] == "community/tester/custom/t2i/demo"
    assert first["available"][0]["category_label"] == "文生图"
    target = tmp_path / "templates/community/tester/custom/t2i/demo.json"
    assert not target.exists()
    status = updater.status()
    assert len(status["last_result"]["available"]) == 1

    second = updater.check(trigger="manual", apply=True, force=True)
    assert second["updated"] and target.is_file()
    assert second["available"] == []


def test_single_rollback_preserves_rest_of_batch(tmp_path):
    id1 = "community/tester/custom/t2i/demo1"
    id2 = "community/tester/custom/t2i/demo2"
    p1, p2 = "workflows/demo1.json", "workflows/demo2.json"
    raw1, raw2 = _raw_bytes(prompt="a1"), _raw_bytes(prompt="b1")
    manifest1 = _manifest([_entry(id1, p1, raw1), _entry(id2, p2, raw2)])
    routes = {MANIFEST_URL: manifest1, BASE + p1: raw1, BASE + p2: raw2}
    updater = _make_updater(tmp_path, routes)
    assert len(updater.check(trigger="manual", apply=True, force=True)["updated"]) == 2
    t1 = tmp_path / "templates" / (id1 + ".json")
    t2 = tmp_path / "templates" / (id2 + ".json")
    old1, old2 = t1.read_bytes(), t2.read_bytes()

    new1, new2 = _raw_bytes(prompt="a2"), _raw_bytes(prompt="b2")
    routes[MANIFEST_URL] = _manifest([
        _entry(id1, p1, new1, "1.0.1"),
        _entry(id2, p2, new2, "1.0.1"),
    ])
    routes[BASE + p1] = new1
    routes[BASE + p2] = new2
    assert len(updater.check(trigger="manual", apply=True, force=True)["updated"]) == 2
    assert t1.read_bytes() != old1 and t2.read_bytes() != old2

    rb = updater.rollback(id1)
    assert rb.get("success") is True
    assert t1.read_bytes() == old1
    assert t2.read_bytes() != old2
    status = updater.status()
    assert [item["id"] for item in status["recent_updates"]] == [id2]
    assert [item["id"] for item in updater._state["last_transaction"]["entries"]] == [id2]

    rb_all = updater.rollback()
    assert rb_all.get("success") is True
    assert t2.read_bytes() == old2
    assert updater.status()["recent_updates"] == []
    assert updater._state["last_transaction"] is None


def test_full_rollback_prevalidates_all_backups(tmp_path):
    id1 = "community/tester/custom/t2i/demo1"
    id2 = "community/tester/custom/t2i/demo2"
    p1, p2 = "workflows/demo1.json", "workflows/demo2.json"
    raw1, raw2 = _raw_bytes(prompt="a1"), _raw_bytes(prompt="b1")
    routes = {
        MANIFEST_URL: _manifest([_entry(id1, p1, raw1), _entry(id2, p2, raw2)]),
        BASE + p1: raw1,
        BASE + p2: raw2,
    }
    updater = _make_updater(tmp_path, routes)
    assert len(updater.check(trigger="manual", apply=True, force=True)["updated"]) == 2
    t1 = tmp_path / "templates" / (id1 + ".json")
    t2 = tmp_path / "templates" / (id2 + ".json")

    new1, new2 = _raw_bytes(prompt="a2"), _raw_bytes(prompt="b2")
    routes[MANIFEST_URL] = _manifest([
        _entry(id1, p1, new1, "1.0.1"),
        _entry(id2, p2, new2, "1.0.1"),
    ])
    routes[BASE + p1] = new1
    routes[BASE + p2] = new2
    assert len(updater.check(trigger="manual", apply=True, force=True)["updated"]) == 2
    v2_1, v2_2 = t1.read_bytes(), t2.read_bytes()

    # 删掉第二个模板的备份文件，整批回滚必须在动手前就拒绝，不能只回滚一半
    backup_rel = updater._state["backups"][id2][0]["path"]
    updater._resolve_state_path(backup_rel).unlink()
    rb = updater.rollback()
    assert rb.get("success") is False
    assert t1.read_bytes() == v2_1
    assert t2.read_bytes() == v2_2
    assert len(updater._state["last_transaction"]["entries"]) == 2
    assert updater._state["templates"][id1]["version"] == "1.0.1"
    assert updater._state["templates"][id2]["version"] == "1.0.1"


def test_rollback_write_failure_restores_files_and_state(tmp_path, monkeypatch):
    import workflow_engine.updater.core as core_mod

    id1 = "community/tester/custom/t2i/demo1"
    id2 = "community/tester/custom/t2i/demo2"
    p1, p2 = "workflows/demo1.json", "workflows/demo2.json"
    raw1, raw2 = _raw_bytes(prompt="a1"), _raw_bytes(prompt="b1")
    routes = {
        MANIFEST_URL: _manifest([_entry(id1, p1, raw1), _entry(id2, p2, raw2)]),
        BASE + p1: raw1,
        BASE + p2: raw2,
    }
    updater = _make_updater(tmp_path, routes)
    assert len(updater.check(trigger="manual", apply=True, force=True)["updated"]) == 2
    t1 = tmp_path / "templates" / (id1 + ".json")
    t2 = tmp_path / "templates" / (id2 + ".json")

    new1, new2 = _raw_bytes(prompt="a2"), _raw_bytes(prompt="b2")
    routes[MANIFEST_URL] = _manifest([
        _entry(id1, p1, new1, "1.0.1"),
        _entry(id2, p2, new2, "1.0.1"),
    ])
    routes[BASE + p1] = new1
    routes[BASE + p2] = new2
    assert len(updater.check(trigger="manual", apply=True, force=True)["updated"]) == 2
    v2_1, v2_2 = t1.read_bytes(), t2.read_bytes()

    real_write = core_mod.atomic_write_bytes
    failed_once = {"done": False}

    def flaky_write(path, data):
        if str(path).endswith("demo1.json") and not failed_once["done"]:
            failed_once["done"] = True
            raise OSError("simulated disk full")
        return real_write(path, data)

    monkeypatch.setattr(core_mod, "atomic_write_bytes", flaky_write)
    rb = updater.rollback()
    assert rb.get("success") is False
    # demo2 已经先恢复成功，失败后必须把 demo2 也还原回更新后的版本，状态保持不变
    assert t1.read_bytes() == v2_1
    assert t2.read_bytes() == v2_2
    assert updater._state["templates"][id1]["version"] == "1.0.1"
    assert updater._state["templates"][id2]["version"] == "1.0.1"
    assert len(updater._state["last_transaction"]["entries"]) == 2


SUB_URL = "https://custom.test/sub/workflows/manifest.json"
SUB_BASE = "https://custom.test/sub/workflows/"


def _custom_manifest(entries: list, *, source: dict | None = None, app_min_version: str = "1.0.0") -> bytes:
    payload = {
        "schema_version": 1,
        "generated_at": "2026-12-29T01:00:00Z",
        "app_min_version": app_min_version,
        "templates": entries,
    }
    if source is not None:
        payload["source"] = source
    return json.dumps(payload, ensure_ascii=False).encode("utf-8")


def test_custom_subscription_works_when_official_source_fails(tmp_path):
    raw = _raw_bytes(prompt="custom")
    manifest = _custom_manifest([
        _entry("custom/tester/t2i/demo", "demo.json", raw, name="订阅文生图"),
    ])
    # 官方源不可用，自定义源仍应独立完成预检、下载并安装
    routes = {SUB_URL: manifest, SUB_BASE + "demo.json": raw}
    updater = _make_updater(tmp_path, routes)

    added = updater.add_subscription(SUB_URL)
    assert added["preview"]["success"] is True
    assert added["preview"]["template_count"] == 1
    sub = added["subscription"]
    assert sub["enabled"] is True
    assert sub["name"] == "custom.test"

    result = updater.check(trigger="manual", apply=True, force=True)
    assert result["success"] is True
    assert result["updated"] and result["updated"][0]["action"] == "install"
    assert any(e["source"] == "官方仓库" for e in result["source_errors"])
    target = tmp_path / "templates/custom/tester/t2i/demo.json"
    assert target.is_file()
    assert not any(u == BASE + "demo.json" for u, _ in updater.http.calls), "自定义源不应回落到官方模板地址"
    status = updater.status()
    assert status["subscriptions"][0]["template_count"] == 1
    assert status["subscriptions"][0]["last_error"] is None
    assert updater._state["templates"]["custom/tester/t2i/demo"]["subscription_id"] == sub["id"]


def test_custom_subscription_uses_declared_base_disable_and_remove_keeps_installed(tmp_path):
    raw = _raw_bytes(prompt="from-cdn")
    base = "https://cdn.custom.test/files/"
    manifest = _custom_manifest(
        [_entry("custom/tester/t2i/demo", "pack/demo.json", raw, name="CDN 文生图")],
        source={"repo": "custom-author/pack", "raw_base": base},
    )
    official = _manifest([])
    routes = {MANIFEST_URL: official, SUB_URL: manifest, base + "pack/demo.json": raw}
    updater = _make_updater(tmp_path, routes)

    added = updater.add_subscription(SUB_URL, name="我的订阅")
    assert added["subscription"]["name"] == "我的订阅"
    with pytest.raises(ValueError):
        updater.add_subscription(SUB_URL)
    with pytest.raises(ValueError):
        updater.add_subscription("file:///tmp/manifest.json")
    with pytest.raises(ValueError):
        updater.add_subscription("https://user:pass@example.test/manifest.json")

    sub_id = added["subscription"]["id"]
    updated = updater.update_subscription(sub_id, enabled=False)
    assert updated and updated["enabled"] is False
    first = updater.check(trigger="manual", apply=True, force=True)
    assert first["success"] is True and first["updated"] == []
    target = tmp_path / "templates/custom/tester/t2i/demo.json"
    assert not target.exists()

    updater.update_subscription(sub_id, enabled=True)
    second = updater.check(trigger="manual", apply=True, force=True)
    assert second["success"] is True and second["updated"]
    assert target.is_file()

    assert updater.remove_subscription(sub_id) is True
    assert updater.status()["subscriptions"] == []
    assert target.is_file(), "移除订阅源不应删除已安装模板"


def test_custom_subscription_error_is_saved_then_recovers(tmp_path):
    official = _manifest([])
    raw = _raw_bytes(prompt="recovered")
    manifest = _custom_manifest([_entry("custom/tester/t2i/demo", "demo.json", raw)])
    routes = {MANIFEST_URL: official, SUB_URL: b"not-json", SUB_BASE + "demo.json": raw}
    updater = _make_updater(tmp_path, routes)

    added = updater.add_subscription(SUB_URL)
    assert added["preview"]["success"] is False
    assert added["subscription"]["last_error"]
    sub_id = added["subscription"]["id"]
    # 拉取失败也保留订阅，后续修复链接内容后自动恢复
    routes[SUB_URL] = manifest
    result = updater.check(trigger="manual", apply=True, force=True)
    assert result["success"] is True
    assert result["updated"]
    sub = updater.status()["subscriptions"][0]
    assert sub["last_error"] is None
    assert sub["template_count"] == 1


def test_custom_subscription_etag_cache(tmp_path):
    raw = _raw_bytes(prompt="cached")
    sub_entry = _entry("custom/tester/t2i/demo", "demo.json", raw)
    sub_manifest = _custom_manifest([sub_entry])
    official = _manifest([])
    seen_304 = {"value": False}

    def sub_route(headers):
        if headers.get("If-None-Match") == '"v1"':
            seen_304["value"] = True
            return HttpResponse(status=304, headers={"etag": '"v1"'}, url=SUB_URL)
        return HttpResponse(status=200, body=sub_manifest, headers={"etag": '"v1"'}, url=SUB_URL)

    routes = {MANIFEST_URL: official, SUB_URL: sub_route, SUB_BASE + "demo.json": raw}
    updater = _make_updater(tmp_path, routes)
    added = updater.add_subscription(SUB_URL)
    assert added["preview"]["success"] is True

    result = updater.check(trigger="manual", apply=True, force=True)
    assert result["success"] is True
    assert seen_304["value"] is True
    assert result["updated"] and result["updated"][0]["id"] == "custom/tester/t2i/demo"


def test_custom_subscription_root_manifest_url_derives_root_base(tmp_path):
    sub_url = "https://root-custom.test?manifest=1"
    raw = _raw_bytes(prompt="root")
    manifest = _custom_manifest([_entry("custom/root/demo", "demo.json", raw)])
    routes = {
        MANIFEST_URL: _manifest([]),
        sub_url: manifest,
        "https://root-custom.test/demo.json": raw,
    }
    updater = _make_updater(tmp_path, routes)
    added = updater.add_subscription(sub_url)
    assert added["preview"]["success"] is True
    result = updater.check(trigger="manual", apply=True, force=True)
    assert result["updated"]
    data = json.loads((tmp_path / "templates/custom/root/demo.json").read_text(encoding="utf-8"))
    assert data["workflow"]["2"]["inputs"]["text"] == "root"


def test_custom_subscription_id_collision_does_not_override_official(tmp_path):
    tid = "custom/tester/t2i/demo"
    official_raw = _raw_bytes(prompt="official")
    custom_raw = _raw_bytes(prompt="custom")
    routes = {
        MANIFEST_URL: _manifest([_entry(tid, "demo.json", official_raw)]),
        BASE + "demo.json": official_raw,
        SUB_URL: _custom_manifest([_entry(tid, "demo.json", custom_raw)]),
        SUB_BASE + "demo.json": custom_raw,
    }
    updater = _make_updater(tmp_path, routes)
    updater.add_subscription(SUB_URL)

    result = updater.check(trigger="manual", apply=True, force=True)
    assert result["success"] is True
    assert any("ID 冲突" in str(item.get("error") or "") for item in result["failed"])
    target = tmp_path / "templates" / (tid + ".json")
    data = json.loads(target.read_text(encoding="utf-8"))
    assert data["workflow"]["2"]["inputs"]["text"] == "official"


def test_download_urls_reject_non_http_schemes(tmp_path):
    raw = _raw_bytes(prompt="safe-url")
    entry = _entry(
        "community/tester/t2i/safe",
        "safe.json",
        raw,
        urls=[
            "file:///C:/Windows/win.ini",
            "ftp://example.test/safe.json",
            "https://mirror.example.test/safe.json",
        ],
    )
    routes = {
        MANIFEST_URL: _manifest([entry]),
        BASE + "safe.json": raw,
        "https://mirror.example.test/safe.json": raw,
    }
    updater = _make_updater(tmp_path, routes)

    urls = updater._template_urls(entry, _manifest([entry]))
    assert "https://mirror.example.test/safe.json" in urls
    assert all(url.startswith(("http://", "https://")) for url in urls)
    assert not any(url.startswith(("file://", "ftp://")) for url in urls)

    result = updater.check(trigger="manual", apply=True, force=True)
    assert result["success"] is True
    assert result["updated"]
    called = [url for url, _headers in updater.http.calls]
    assert all(url.startswith(("http://", "https://")) for url in called)
    assert not any("win.ini" in url for url in called)


def test_urllib_fetcher_rejects_non_http_urls_without_network():
    for bad in (
        "file:///C:/Windows/win.ini",
        "ftp://example.test/a.json",
        "https://user:pass@example.test/a.json",
        "https:///missing-host",
        "http://[::1",
    ):
        with pytest.raises(FetchError):
            ensure_http_url(bad)
        with pytest.raises(FetchError):
            UrllibFetcher().get(bad, timeout=0.1)


def test_validate_entry_basic_rejects_malformed_min_app_version():
    entry = {
        "id": "community/tester/t2i/demo",
        "repo_path": "demo.json",
        "sha256": "a" * 64,
        "format": "comfyui-workflow",
        "version": "1.0.0",
        "min_app_version": "v2.0",
    }
    errors = validate_entry_basic(entry, manifest={"app_min_version": "1.0.0"})
    assert any("min_app_version" in err for err in errors)


def test_apply_planned_failure_restores_files_and_full_state(tmp_path, monkeypatch):
    import workflow_engine.updater.core as core_mod

    id1 = "community/tester/custom/t2i/demo1"
    id2 = "community/tester/custom/t2i/demo2"
    p1, p2 = "workflows/demo1.json", "workflows/demo2.json"
    raw1_v1 = _raw_bytes(prompt="v1-one")
    raw2_v1 = _raw_bytes(prompt="v1-two")
    raw1_v2 = _raw_bytes(prompt="v2-one")
    raw2_v2 = _raw_bytes(prompt="v2-two")
    routes = {
        MANIFEST_URL: _manifest([
            _entry(id1, p1, raw1_v1, version="1.0.0"),
            _entry(id2, p2, raw2_v1, version="1.0.0"),
        ]),
        BASE + p1: raw1_v1,
        BASE + p2: raw2_v1,
    }
    updater = _make_updater(tmp_path, routes)
    first = updater.check(trigger="manual", apply=True, force=True)
    assert len(first["updated"]) == 2
    t1 = tmp_path / "templates" / (id1 + ".json")
    t2 = tmp_path / "templates" / (id2 + ".json")
    assert t1.is_file() and t2.is_file()
    v1_t1, v1_t2 = t1.read_bytes(), t2.read_bytes()

    routes[MANIFEST_URL] = _manifest([
        _entry(id1, p1, raw1_v2, version="2.0.0"),
        _entry(id2, p2, raw2_v2, version="2.0.0"),
    ])
    routes[BASE + p1] = raw1_v2
    routes[BASE + p2] = raw2_v2

    real_write = core_mod.atomic_write_bytes
    failed_once = {"done": False}

    def flaky_write(path, data):
        if not failed_once["done"] and str(path).replace("\\", "/").endswith("/templates/" + id2 + ".json"):
            failed_once["done"] = True
            raise OSError("simulated disk full")
        return real_write(path, data)

    monkeypatch.setattr(core_mod, "atomic_write_bytes", flaky_write)
    second = updater.check(trigger="manual", apply=True, force=True)
    assert second["updated"] == []
    assert second["failed"]
    assert t1.read_bytes() == v1_t1
    assert t2.read_bytes() == v1_t2
    assert updater._state["templates"][id1]["version"] == "1.0.0"
    assert updater._state["templates"][id2]["version"] == "1.0.0"
    disk_state = json.loads((tmp_path / "state" / "state.json").read_text(encoding="utf-8"))
    assert disk_state["templates"][id1]["version"] == "1.0.0"
    assert disk_state["templates"][id2]["version"] == "1.0.0"
    assert list((tmp_path / "state" / "backups").rglob("*.json")) == []
