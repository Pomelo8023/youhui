# -*- coding: utf-8 -*-
"""项目流水线 / 角色库 / 工作流删除 的接口契约测试

覆盖本轮修掉的问题：
- PUT /projects/{id} 剧本能保存（之前前端"自动保存"是空实现）
- GET/POST /workflows/characters 不再 500（之前依赖不存在的模块）
- POST /upload/delete 能删工作流、拒绝越界路径
"""
import os
import sys
import json

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi.testclient import TestClient
from main import app


@pytest.fixture
def client():
    return TestClient(app, raise_server_exceptions=False)


class TestProjectUpdate:
    def test_create_then_update_script(self, client):
        created = client.post("/projects", json={"name": "单元测试项目", "script": ""})
        assert created.status_code == 200
        pid = created.json()["project"]["project_id"]

        res = client.put(f"/projects/{pid}", json={"script": "第一场，雨夜。"})
        assert res.status_code == 200
        assert res.json()["project"]["script"] == "第一场，雨夜。"

        got = client.get(f"/projects/{pid}").json()["project"]
        assert got["script"] == "第一场，雨夜。"

        client.delete(f"/projects/{pid}")

    def test_update_missing_project(self, client):
        res = client.put("/projects/not_exist_id", json={"script": "x"})
        assert res.status_code == 404


class TestCharacterLibrary:
    def test_create_and_list(self, client):
        name = "pytest角色_临时"
        created = client.post("/workflows/characters", json={"name": name, "appearance": "短发"})
        assert created.status_code == 200
        assert created.json()["success"] is True

        listed = client.get("/workflows/characters")
        assert listed.status_code == 200
        body = listed.json()
        assert body["success"] is True
        assert any(c["name"] == name for c in body["characters"])
        assert body["stats"]["total"] >= 1

        from modules.characters.character_library import get_character_library
        assert get_character_library().delete(name) is True


class TestWorkflowDelete:
    def test_reject_missing_path(self, client):
        res = client.post("/upload/delete", json={})
        assert res.status_code == 200
        assert res.json()["success"] is False

    def test_reject_traversal(self, client):
        res = client.post("/upload/delete", json={"path": "../../../main.py"})
        assert res.status_code == 200
        assert res.json()["success"] is False

    def test_reject_non_json(self, client):
        res = client.post("/upload/delete", json={"path": "a.txt"})
        assert res.status_code == 200
        assert res.json()["success"] is False


class TestUnknownPathNotSwallowedBySPA:
    def test_unknown_path_returns_404_not_html(self, client):
        res = client.get("/this-path-does-not-exist-xyz")
        assert res.status_code == 404
        assert "text/html" not in res.headers.get("content-type", "")
