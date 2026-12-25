# -*- coding: utf-8 -*-
"""
柚绘 - 任务队列单元测试
测试GPUTaskQueue、QueueTask、TaskPriority、TaskStatus
"""

import pytest
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from utils.task_queue import (
    GPUTaskQueue,
    QueueTask,
    TaskPriority,
    TaskStatus,
    get_task_queue,
)


class TestTaskStatus:
    """测试任务状态常量"""
    
    def test_task_status_has_values(self):
        """任务状态有值"""
        assert hasattr(TaskStatus, "PENDING")
        assert hasattr(TaskStatus, "RUNNING")
        assert hasattr(TaskStatus, "COMPLETED")
        assert hasattr(TaskStatus, "FAILED")
        assert hasattr(TaskStatus, "CANCELLED")
    
    def test_task_status_are_strings(self):
        """任务状态都是字符串"""
        assert isinstance(TaskStatus.PENDING.value, str)
        assert isinstance(TaskStatus.RUNNING.value, str)
        assert isinstance(TaskStatus.COMPLETED.value, str)


class TestTaskPriority:
    """测试任务优先级常量"""
    
    def test_task_priority_has_values(self):
        """任务优先级有值"""
        assert hasattr(TaskPriority, "LOW")
        assert hasattr(TaskPriority, "NORMAL")
        assert hasattr(TaskPriority, "HIGH")
        assert hasattr(TaskPriority, "URGENT")
    
    def test_task_priority_are_ints(self):
        """任务优先级都是整数"""
        assert isinstance(TaskPriority.LOW.value, int)
        assert isinstance(TaskPriority.NORMAL.value, int)
        assert isinstance(TaskPriority.HIGH.value, int)
        assert isinstance(TaskPriority.URGENT.value, int)
    
    def test_task_priority_order(self):
        """任务优先级顺序正确"""
        assert TaskPriority.LOW.value < TaskPriority.NORMAL.value
        assert TaskPriority.NORMAL.value < TaskPriority.HIGH.value
        assert TaskPriority.HIGH.value < TaskPriority.URGENT.value


class TestQueueTask:
    """测试队列任务"""
    
    def test_queue_task_can_create(self):
        """队列任务可以创建"""
        task = QueueTask(
            job_id="test_001",
            model_id="test-model",
            params={"prompt": "test"},
            priority=TaskPriority.NORMAL
        )
        assert task is not None
        assert task.job_id == "test_001"
        assert task.model_id == "test-model"
        assert task.priority == TaskPriority.NORMAL
        assert task.status == TaskStatus.PENDING
    
    def test_queue_task_has_required_fields(self):
        """队列任务有必填字段"""
        task = QueueTask(
            job_id="test_002",
            model_id="test-model",
            params={}
        )
        assert hasattr(task, "job_id")
        assert hasattr(task, "model_id")
        assert hasattr(task, "params")
        assert hasattr(task, "status")
        assert hasattr(task, "priority")
        assert hasattr(task, "created_at")
        assert hasattr(task, "progress")
        assert hasattr(task, "message")
    
    def test_queue_task_default_status(self):
        """队列任务默认状态是pending"""
        task = QueueTask(job_id="test_003", model_id="test", params={})
        assert task.status == TaskStatus.PENDING
    
    def test_queue_task_default_priority(self):
        """队列任务默认优先级是normal"""
        task = QueueTask(job_id="test_004", model_id="test", params={})
        assert task.priority == TaskPriority.NORMAL
    
    def test_queue_task_default_progress(self):
        """队列任务默认进度是0"""
        task = QueueTask(job_id="test_005", model_id="test", params={})
        assert task.progress == 0


class TestGPUTaskQueue:
    """测试GPU任务队列"""
    
    def test_task_queue_can_instantiate(self):
        """任务队列可以实例化"""
        queue = GPUTaskQueue()
        assert queue is not None
    
    def test_task_queue_has_submit_method(self):
        """任务队列有submit方法"""
        assert hasattr(GPUTaskQueue, "submit")
    
    def test_task_queue_has_get_task_method(self):
        """任务队列有get_task方法"""
        assert hasattr(GPUTaskQueue, "get_task")
    
    def test_task_queue_has_get_all_tasks_method(self):
        """任务队列有get_all_tasks方法"""
        assert hasattr(GPUTaskQueue, "get_all_tasks")
    
    def test_task_queue_has_cancel_task_method(self):
        """任务队列有cancel_task方法"""
        assert hasattr(GPUTaskQueue, "cancel_task")
    
    def test_task_queue_has_get_stats_method(self):
        """任务队列有get_stats方法"""
        assert hasattr(GPUTaskQueue, "get_stats")
    
    def test_task_queue_has_start_method(self):
        """任务队列有start方法"""
        assert hasattr(GPUTaskQueue, "start")
    
    def test_task_queue_has_stop_method(self):
        """任务队列有stop方法"""
        assert hasattr(GPUTaskQueue, "stop")
    
    def test_task_queue_has_clear_completed_method(self):
        """任务队列有clear_completed方法"""
        assert hasattr(GPUTaskQueue, "clear_completed")
    
    def test_submit_method_exists(self):
        """submit方法存在且可调用"""
        assert callable(GPUTaskQueue.submit)
    
    def test_get_task_method_exists(self):
        """get_task方法存在且可调用"""
        assert callable(GPUTaskQueue.get_task)
    
    def test_get_all_tasks_method_exists(self):
        """get_all_tasks方法存在且可调用"""
        assert callable(GPUTaskQueue.get_all_tasks)
    
    def test_get_all_tasks_returns_list(self):
        """get_all_tasks返回列表"""
        queue = GPUTaskQueue()
        tasks = queue.get_all_tasks()
        assert isinstance(tasks, list)
    
    def test_get_stats(self):
        """测试获取统计信息"""
        queue = GPUTaskQueue()
        stats = queue.get_stats()
        assert stats is not None
        assert isinstance(stats, dict)


class TestGetTaskQueue:
    """测试获取全局任务队列"""
    
    def test_get_task_queue_returns_instance(self):
        """get_task_queue返回实例"""
        queue = get_task_queue()
        assert queue is not None
        assert isinstance(queue, GPUTaskQueue)
    
    def test_get_task_queue_is_singleton(self):
        """get_task_queue是单例"""
        queue1 = get_task_queue()
        queue2 = get_task_queue()
        assert queue1 is queue2


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
