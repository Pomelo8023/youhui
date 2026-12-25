# -*- coding: utf-8 -*-
"""
柚绘 - 任务存储单元测试
测试TaskStorage、get_task_storage
"""

import pytest
import sys
import os
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from utils.task_storage import TaskStorage, get_task_storage


class TestTaskStorage:
    """测试任务存储"""
    
    def test_task_storage_can_instantiate(self):
        """任务存储可以实例化"""
        with tempfile.TemporaryDirectory() as tmpdir:
            storage = TaskStorage(db_path=os.path.join(tmpdir, "test.db"))
            assert storage is not None
    
    def test_task_storage_has_save_task_method(self):
        """任务存储有save_task方法"""
        assert hasattr(TaskStorage, "save_task")
    
    def test_task_storage_has_get_task_method(self):
        """任务存储有get_task方法"""
        assert hasattr(TaskStorage, "get_task")
    
    def test_task_storage_has_delete_task_method(self):
        """任务存储有delete_task方法"""
        assert hasattr(TaskStorage, "delete_task")
    
    def test_task_storage_has_update_task_method(self):
        """任务存储有update_task方法"""
        assert hasattr(TaskStorage, "update_task")
    
    def test_task_storage_has_update_task_status_method(self):
        """任务存储有update_task_status方法"""
        assert hasattr(TaskStorage, "update_task_status")
    
    def test_task_storage_has_update_task_result_method(self):
        """任务存储有update_task_result方法"""
        assert hasattr(TaskStorage, "update_task_result")
    
    def test_task_storage_has_update_task_error_method(self):
        """任务存储有update_task_error方法"""
        assert hasattr(TaskStorage, "update_task_error")
    
    def test_task_storage_has_get_task_history_method(self):
        """任务存储有get_task_history方法"""
        assert hasattr(TaskStorage, "get_task_history")
    
    def test_task_storage_has_get_running_tasks_method(self):
        """任务存储有get_running_tasks方法"""
        assert hasattr(TaskStorage, "get_running_tasks")
    
    def test_task_storage_has_get_task_stats_method(self):
        """任务存储有get_task_stats方法"""
        assert hasattr(TaskStorage, "get_task_stats")
    
    def test_task_storage_has_clear_completed_tasks_method(self):
        """任务存储有clear_completed_tasks方法"""
        assert hasattr(TaskStorage, "clear_completed_tasks")
    
    def test_save_and_get_task(self):
        """测试保存和获取任务"""
        with tempfile.TemporaryDirectory() as tmpdir:
            storage = TaskStorage(db_path=os.path.join(tmpdir, "test.db"))
            job_id = "test_save_001"
            storage.save_task(
                job_id=job_id,
                model_id="test-model",
                params={"prompt": "test prompt"}
            )
            storage.update_task_status(job_id, "completed")
            loaded = storage.get_task(job_id)
            assert loaded is not None
            assert loaded.get("model_id") == "test-model"
            assert loaded.get("status") == "completed"
    
    def test_update_task_status(self):
        """测试更新任务状态"""
        with tempfile.TemporaryDirectory() as tmpdir:
            storage = TaskStorage(db_path=os.path.join(tmpdir, "test.db"))
            job_id = "test_job_001"
            storage.save_task(job_id=job_id, model_id="test", params={})
            storage.update_task_status(job_id, "running", progress=50)
            updated = storage.get_task(job_id)
            assert updated.get("status") == "running"
            assert updated.get("progress") == 50
    
    def test_delete_task(self):
        """测试删除任务"""
        with tempfile.TemporaryDirectory() as tmpdir:
            storage = TaskStorage(db_path=os.path.join(tmpdir, "test.db"))
            job_id = "test_job_001"
            storage.save_task(job_id=job_id, model_id="test", params={})
            assert storage.get_task(job_id) is not None
            storage.delete_task(job_id)
            assert storage.get_task(job_id) is None
    
    def test_get_task_history(self):
        """测试获取任务历史"""
        with tempfile.TemporaryDirectory() as tmpdir:
            storage = TaskStorage(db_path=os.path.join(tmpdir, "test.db"))
            storage.save_task(job_id="test_hist_001", model_id="test", params={})
            storage.save_task(job_id="test_hist_002", model_id="test", params={})
            history = storage.get_task_history(limit=10)
            assert len(history) >= 2
    
    def test_get_task_stats(self):
        """测试获取任务统计"""
        with tempfile.TemporaryDirectory() as tmpdir:
            storage = TaskStorage(db_path=os.path.join(tmpdir, "test.db"))
            storage.save_task(job_id="test_stats_001", model_id="test", params={})
            stats = storage.get_task_stats()
            assert stats is not None
            assert isinstance(stats, dict)
    
    def test_persistence_across_instances(self):
        """测试跨实例持久化"""
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = os.path.join(tmpdir, "test.db")
            storage1 = TaskStorage(db_path=db_path)
            job_id = "test_persist_001"
            storage1.save_task(job_id=job_id, model_id="test", params={})
            
            storage2 = TaskStorage(db_path=db_path)
            loaded = storage2.get_task(job_id)
            assert loaded is not None
            assert loaded.get("model_id") == "test"


class TestGetTaskStorage:
    """测试获取全局任务存储"""
    
    def test_get_task_storage_returns_instance(self):
        """get_task_storage返回实例"""
        storage = get_task_storage()
        assert storage is not None
        assert isinstance(storage, TaskStorage)
    
    def test_get_task_storage_is_singleton(self):
        """get_task_storage是单例"""
        storage1 = get_task_storage()
        storage2 = get_task_storage()
        assert storage1 is storage2


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
