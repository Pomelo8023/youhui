# -*- coding: utf-8 -*-
"""
补充测试：种子管理、剧本拆解、缓存
"""
import json
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import utils.seed_manager as seed_manager
from utils.script_splitter import _load_key, split_script_to_shots


class TestSeedManager:
    def teardown_method(self):
        seed_manager.set_global_seed(None)

    def test_default_disabled(self):
        seed_manager.set_global_seed(None)
        assert seed_manager.get_global_seed() is None

    def test_set_and_get(self):
        assert seed_manager.set_global_seed(1234) == 1234
        assert seed_manager.get_global_seed() == 1234

    def test_set_none_returns_sentinel(self):
        seed_manager.set_global_seed(42)
        assert seed_manager.set_global_seed(None) == -1
        assert seed_manager.get_global_seed() is None

    def test_resolve_prefers_explicit_seed(self):
        seed_manager.set_global_seed(100)
        assert seed_manager.resolve_seed(999, shot_index=3) == 999

    def test_resolve_uses_global_plus_index(self):
        seed_manager.set_global_seed(100)
        assert seed_manager.resolve_seed(None, shot_index=5) == 105

    def test_resolve_wraps_to_int31(self):
        seed_manager.set_global_seed(0x7FFFFFFF)
        assert seed_manager.resolve_seed(None, shot_index=2) == 1

    def test_resolve_without_global_returns_none(self):
        seed_manager.set_global_seed(None)
        assert seed_manager.resolve_seed(None, shot_index=0) is None

    def test_random_seed_is_int31(self):
        for _ in range(20):
            value = seed_manager.random_seed()
            assert 0 <= value < (1 << 31)


class TestScriptSplitter:
    def test_load_key_from_env(self, monkeypatch):
        monkeypatch.setenv("AGNES_API_KEY", "sk-test")
        assert _load_key() == "sk-test"

    def test_load_key_from_pool(self, monkeypatch):
        monkeypatch.delenv("AGNES_API_KEY", raising=False)
        pool = MagicMock()
        pool.get_current_key.return_value = "sk-pool"
        # 现在统一走 key_pool，不再自己拼 backend 目录读文件
        with patch("utils.key_pool.get_key_pool", return_value=pool):
            assert _load_key() == "sk-pool"

    def test_load_key_missing_returns_none(self, monkeypatch):
        monkeypatch.delenv("AGNES_API_KEY", raising=False)
        with patch("utils.key_pool.get_key_pool", side_effect=RuntimeError("no pool")):
            assert _load_key() is None

    def test_split_without_key_fails_cleanly(self, monkeypatch):
        monkeypatch.delenv("AGNES_API_KEY", raising=False)
        with patch("utils.script_splitter._load_key", return_value=None):
            result = split_script_to_shots("一段小说")
        assert result["success"] is False
        assert "Key" in result["error"]

    def test_split_parses_plain_json(self):
        fake = MagicMock()
        fake.raise_for_status.return_value = None
        fake.json.return_value = {
            "choices": [{"message": {"content": json.dumps([{"title": "开场", "prompt": "雨夜街头"}])}}]
        }
        with patch("utils.script_splitter._load_key", return_value="sk-x"), patch(
            "utils.script_splitter.requests.post", return_value=fake
        ):
            result = split_script_to_shots("小说")
        assert result["success"] is True
        assert result["shots"][0]["title"] == "开场"

    def test_split_strips_code_fence(self):
        content = "```json\n" + json.dumps([{"title": "镜头1"}]) + "\n```"
        fake = MagicMock()
        fake.raise_for_status.return_value = None
        fake.json.return_value = {"choices": [{"message": {"content": content}}]}
        with patch("utils.script_splitter._load_key", return_value="sk-x"), patch(
            "utils.script_splitter.requests.post", return_value=fake
        ):
            result = split_script_to_shots("小说")
        assert result["success"] is True
        assert result["shots"] == [{"title": "镜头1"}]

    def test_split_wraps_single_object(self):
        fake = MagicMock()
        fake.raise_for_status.return_value = None
        fake.json.return_value = {"choices": [{"message": {"content": json.dumps({"title": "单镜头"})}}]}
        with patch("utils.script_splitter._load_key", return_value="sk-x"), patch(
            "utils.script_splitter.requests.post", return_value=fake
        ):
            result = split_script_to_shots("小说")
        assert result["success"] is True
        assert len(result["shots"]) == 1

    def test_split_reports_http_error(self):
        fake = MagicMock()
        fake.raise_for_status.side_effect = RuntimeError("502 Bad Gateway")
        with patch("utils.script_splitter._load_key", return_value="sk-x"), patch(
            "utils.script_splitter.requests.post", return_value=fake
        ):
            result = split_script_to_shots("小说")
        assert result["success"] is False
        assert "502" in result["error"]
