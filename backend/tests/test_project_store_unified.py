# -*- coding: utf-8 -*-
"""项目存储统一：创作项目走 SQLite（kind=creative），短剧项目互不串台"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest

from models import project as project_store
from services.project_manager import ProjectManager


@pytest.fixture
def manager(tmp_path):
    mgr = ProjectManager(projects_dir=str(tmp_path))
    yield mgr


def test_create_is_sqlite_and_hidden_from_drama(manager):
    project = manager.create_project("统一存储测试", "drama", "说明")
    try:
        rec = project_store.get_project(project.id)
        assert rec is not None
        assert rec.kind == "creative"
        assert rec.extra["description"] == "说明"

        drama_ids = [p["project_id"] for p in project_store.list_projects(kind="drama")]
        assert project.id not in drama_ids

        creative_ids = [p["id"] for p in manager.list_projects()]
        assert project.id in creative_ids
    finally:
        manager.delete_project(project.id)


def test_save_and_load_roundtrip(manager):
    project = manager.create_project("往返测试")
    try:
        project.description = "新说明"
        project.scenes = [{"name": "街道"}]
        project.settings = {"ratio": "9:16"}
        project.shots = [{"index": 1, "prompt": "雨夜"}]
        project.characters = [{"name": "林晚"}]
        assert manager.save_project(project)

        loaded = manager.load_project(project.id)
        assert loaded is not None
        assert loaded.description == "新说明"
        assert loaded.scenes == [{"name": "街道"}]
        assert loaded.settings == {"ratio": "9:16"}
        assert loaded.shots[0]["prompt"] == "雨夜"
        assert loaded.characters[0]["name"] == "林晚"
    finally:
        manager.delete_project(project.id)


def test_version_create_and_restore(manager):
    project = manager.create_project("版本测试")
    try:
        project.shots = [{"index": 1, "prompt": "第一版"}]
        assert manager.save_project(project)
        assert manager.create_version(project.id, "v1")

        project.shots = [{"index": 1, "prompt": "第二版"}]
        assert manager.save_project(project)

        assert manager.restore_version(project.id, 0)
        restored = manager.load_project(project.id)
        assert restored.shots[0]["prompt"] == "第一版"
        assert len(restored.versions) == 1
    finally:
        manager.delete_project(project.id)


def test_delete_removes_row(manager):
    project = manager.create_project("删除测试")
    assert manager.delete_project(project.id)
    assert project_store.get_project(project.id) is None
    assert manager.load_project(project.id) is None


def test_api_creative_and_drama_are_isolated():
    """接口级：创作项目不出现在短剧列表，反之亦然"""
    from fastapi.testclient import TestClient
    from main import app

    client = TestClient(app, client=("127.0.0.1", 50000))
    created = client.post(
        "/creative/projects/create",
        json={"name": "接口隔离测试", "type": "comic", "description": "d"},
    )
    assert created.status_code == 200, created.text
    project_id = created.json()["data"]["id"]
    try:
        creative = client.get("/creative/projects").json()["data"]
        assert any(p["id"] == project_id for p in creative)

        drama = client.get("/projects").json()
        drama_ids = [p["project_id"] for p in (drama.get("projects") or drama.get("data") or [])]
        assert project_id not in drama_ids

        saved = client.post(
            "/creative/projects/save",
            json={"id": project_id, "settings": {"ratio": "3:4"}, "shots": [{"index": 1}]},
        )
        assert saved.status_code == 200 and saved.json()["success"]

        detail = client.get(f"/creative/projects/{project_id}").json()["data"]
        assert detail["settings"] == {"ratio": "3:4"}
        assert detail["shots"] == [{"index": 1}]
    finally:
        assert client.delete(f"/creative/projects/{project_id}").json()["success"]


def test_legacy_json_import_is_idempotent(tmp_path):
    legacy_id = "project_legacy_import_test"
    data = {
        "id": legacy_id,
        "name": "旧 JSON 项目",
        "description": "从文件导入",
        "type": "comic",
        "created_at": 100.0,
        "updated_at": 200.0,
        "shots": [{"index": 1, "prompt": "旧分镜"}],
        "characters": [{"name": "旧角色"}],
        "scenes": [{"name": "旧场景"}],
        "settings": {"ratio": "1:1"},
        "versions": [],
    }
    path = tmp_path / f"{legacy_id}.json"
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

    first = ProjectManager(projects_dir=str(tmp_path))
    try:
        loaded = first.load_project(legacy_id)
        assert loaded is not None
        assert loaded.description == "从文件导入"
        assert loaded.type == "comic"
        assert loaded.shots[0]["prompt"] == "旧分镜"
        assert loaded.updated_at == 200.0
        # 旧文件保留，不被删除
        assert path.exists()

        # 再次构造不应重复导入
        ProjectManager(projects_dir=str(tmp_path))
        rows = [p for p in first.list_projects() if p["id"] == legacy_id]
        assert len(rows) == 1
    finally:
        first.delete_project(legacy_id)
    # 删除时同步清理旧 JSON，避免下次启动复活
    assert not path.exists()
