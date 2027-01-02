# -*- coding: utf-8 -*-
"""
柚绘 - GPU并发控制模块
提供任务队列、并发控制、优先级管理
"""

from utils.logger import get_logger
logger = get_logger("utils.task_queue")


import asyncio
import time
from enum import Enum
from typing import Optional, Dict, Any, Callable, List
from dataclasses import dataclass, field
from datetime import datetime


class TaskPriority(int, Enum):
    """任务优先级"""
    LOW = 0
    NORMAL = 1
    HIGH = 2
    URGENT = 3


class TaskStatus(str, Enum):
    """任务状态"""
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


@dataclass
class QueueTask:
    """队列任务"""
    job_id: str
    model_id: str
    params: Dict[str, Any]
    priority: TaskPriority = TaskPriority.NORMAL
    status: TaskStatus = TaskStatus.PENDING
    created_at: float = field(default_factory=time.time)
    started_at: Optional[float] = None
    completed_at: Optional[float] = None
    result: Optional[Dict[str, Any]] = None
    error: Optional[str] = None
    progress: int = 0
    message: str = ""
    
    def duration(self) -> float:
        """任务执行时长"""
        if self.started_at is None:
            return 0
        end = self.completed_at or time.time()
        return round(end - self.started_at, 2)


def _is_cloud_model(model_id: str) -> bool:
    """优先按模型配置判断本地/云端，配置缺失时退回 ID 约定"""
    try:
        from configs.model_configs import MODEL_CONFIGS
        cfg = MODEL_CONFIGS.get(model_id) or {}
        if cfg.get("type"):
            return str(cfg.get("type")).lower() == "cloud"
    except Exception:
        pass
    return "cloud" in (model_id or "")


class GPUTaskQueue:
    """GPU任务队列（并发控制）"""
    
    def __init__(
        self,
        max_concurrent_local: int = 1,
        max_concurrent_cloud: int = 3,
        max_queue_size: int = 100
    ):
        self.max_concurrent_local = max_concurrent_local
        self.max_concurrent_cloud = max_concurrent_cloud
        self.max_queue_size = max_queue_size

        self._queue: asyncio.PriorityQueue = asyncio.PriorityQueue(maxsize=max_queue_size)
        self._tasks: Dict[str, QueueTask] = {}
        self._lock = asyncio.Lock()
        # 用信号量做并发闸，替代"取出→睡1秒→塞回"的空转
        self._sem_local = asyncio.Semaphore(max_concurrent_local)
        self._sem_cloud = asyncio.Semaphore(max_concurrent_cloud)
        self._worker_task: Optional[asyncio.Task] = None
        self._callbacks: Dict[str, Callable] = {}
        self._last_cleanup = time.time()
        self._submit_seq = 0
    
    def register_callback(self, event: str, callback: Callable):
        """注册事件回调"""
        self._callbacks[event] = callback
    
    def _emit(self, event: str, **kwargs):
        """触发事件"""
        if event in self._callbacks:
            try:
                self._callbacks[event](**kwargs)
            except Exception as e:
                logger.error(f"[TaskQueue] 回调执行失败: {e}")
    
    async def start(self):
        """启动工作线程"""
        if self._worker_task is None or self._worker_task.done():
            self._worker_task = asyncio.create_task(self._worker())
            logger.info("[TaskQueue] 任务队列已启动")
    
    async def stop(self):
        """停止工作线程"""
        if self._worker_task:
            self._worker_task.cancel()
            self._worker_task = None
            logger.info("[TaskQueue] 任务队列已停止")
    
    async def submit(
        self,
        job_id: str,
        model_id: str,
        params: Dict[str, Any],
        priority: TaskPriority = TaskPriority.NORMAL,
        execute_func: Optional[Callable] = None
    ) -> QueueTask:
        """提交任务"""
        # 检查队列是否已满
        if self._queue.qsize() >= self.max_queue_size:
            raise Exception("任务队列已满，请稍后再试")
        
        # 创建任务
        task = QueueTask(
            job_id=job_id,
            model_id=model_id,
            params=params,
            priority=priority
        )
        self._tasks[job_id] = task
        
        # 加入队列（优先级取反，因为PriorityQueue是最小堆；序号避免时间戳并列时比较 callable）
        self._submit_seq += 1
        await self._queue.put((-priority.value, time.time(), self._submit_seq, job_id, execute_func))
        
        self._emit('task_submitted', task=task)
        return task
    
    async def _worker(self):
        """工作线程：用信号量等并发槽位，不再空转重排队"""
        while True:
            try:
                # 从队列获取任务
                priority, timestamp, seq, job_id, execute_func = await self._queue.get()

                task = self._tasks.get(job_id)
                if task is None:
                    self._queue.task_done()
                    continue

                # 检查是否被取消
                if task.status == TaskStatus.CANCELLED:
                    self._queue.task_done()
                    continue

                # 选信号量：云端 vs 本地
                is_cloud = _is_cloud_model(task.model_id)
                sem = self._sem_cloud if is_cloud else self._sem_local

                # 等一个并发槽位（阻塞在这里，而不是睡1秒重排队）
                await sem.acquire()

                task.status = TaskStatus.RUNNING
                task.started_at = time.time()
                self._emit('task_started', task=task)

                try:
                    if execute_func:
                        result = await execute_func(task.params)
                        if task.status == TaskStatus.CANCELLED:
                            # 取消发生在执行期间：保留 cancelled 状态，避免 worker 完成后又覆盖成 completed
                            task.result = None
                        else:
                            task.result = result
                            task.status = TaskStatus.COMPLETED
                            task.progress = 100
                            task.message = "生成完成"
                            self._emit('task_completed', task=task)

                except Exception as e:
                    if task.status != TaskStatus.CANCELLED:
                        task.error = str(e)
                        task.status = TaskStatus.FAILED
                        task.message = f"生成失败: {e}"
                    self._emit('task_failed', task=task, error=e)

                finally:
                    task.completed_at = time.time()
                    sem.release()
                    self._queue.task_done()
                    # 每 60 秒自动清理一次已结束任务，避免 dict 只进不出
                    if time.time() - self._last_cleanup > 60:
                        self.clear_completed()
                        self._last_cleanup = time.time()

            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"[TaskQueue] 工作线程错误: {e}")
                await asyncio.sleep(1)
    
    async def cancel_task(self, job_id: str) -> bool:
        """取消任务：本地标记 cancelled，并通知 ComfyUI 中断 GPU 上的生成"""
        task = self._tasks.get(job_id)
        if task is None:
            return False

        if task.status in (TaskStatus.COMPLETED, TaskStatus.FAILED, TaskStatus.CANCELLED):
            return False

        task.status = TaskStatus.CANCELLED
        task.message = "任务已取消"
        self._emit('task_cancelled', task=task)

        # 正在跑的本地任务，通知 ComfyUI /interrupt，否则 GPU 白烧
        if not _is_cloud_model(task.model_id):
            def _interrupt_comfyui() -> None:
                import urllib.request
                from utils import get_config
                cfg = get_config()
                req = urllib.request.Request(
                    f"{cfg.comfyui_url}/interrupt",
                    data=b'{}',
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                urllib.request.urlopen(req, timeout=5)

            try:
                await asyncio.to_thread(_interrupt_comfyui)
                logger.info(f"[TaskQueue] 已通知 ComfyUI 中断任务 {job_id}")
            except Exception as e:
                logger.warning(f"[TaskQueue] 通知 ComfyUI 中断失败: {e}")

        return True
    
    def get_task(self, job_id: str) -> Optional[QueueTask]:
        """获取任务"""
        return self._tasks.get(job_id)
    
    def get_all_tasks(self) -> List[QueueTask]:
        """获取所有任务"""
        return list(self._tasks.values())
    
    def get_stats(self) -> Dict[str, Any]:
        """获取队列统计"""
        tasks = list(self._tasks.values())
        running_local = len([t for t in tasks if t.status == TaskStatus.RUNNING and not _is_cloud_model(t.model_id)])
        running_cloud = len([t for t in tasks if t.status == TaskStatus.RUNNING and _is_cloud_model(t.model_id)])
        return {
            "queue_size": self._queue.qsize(),
            "max_queue_size": self.max_queue_size,
            "running_local": running_local,
            "running_cloud": running_cloud,
            "max_concurrent_local": self.max_concurrent_local,
            "max_concurrent_cloud": self.max_concurrent_cloud,
            "total_tasks": len(tasks),
            "pending": len([t for t in tasks if t.status == TaskStatus.PENDING]),
            "running": len([t for t in tasks if t.status == TaskStatus.RUNNING]),
            "completed": len([t for t in tasks if t.status == TaskStatus.COMPLETED]),
            "failed": len([t for t in tasks if t.status == TaskStatus.FAILED]),
            "cancelled": len([t for t in tasks if t.status == TaskStatus.CANCELLED])
        }
    
    def clear_completed(self):
        """清理已完成的任务"""
        completed_ids = [
            job_id for job_id, task in self._tasks.items()
            if task.status in (TaskStatus.COMPLETED, TaskStatus.FAILED, TaskStatus.CANCELLED)
        ]
        for job_id in completed_ids:
            del self._tasks[job_id]
        return len(completed_ids)


# 全局队列实例
_queue: Optional[GPUTaskQueue] = None


_queue_loop = None


def get_task_queue() -> GPUTaskQueue:
    """获取全局任务队列实例（并发/队列上限来自运行配置）

    事件循环变化（测试/热重载）时自动重建，避免信号量绑定到已关闭的 loop。
    """
    global _queue, _queue_loop
    try:
        current_loop = asyncio.get_running_loop()
    except RuntimeError:
        current_loop = None
    if _queue is not None and _queue_loop is not None and current_loop is not _queue_loop:
        _queue = None
    if _queue is None:
        try:
            from core.config import get_config
            cfg = get_config()
            local_max = max(1, int(getattr(cfg, "max_concurrent_local", 1) or 1))
            cloud_max = max(1, int(getattr(cfg, "max_concurrent_cloud", 3) or 3))
            queue_max = max(1, int(getattr(cfg, "max_queue_size", 100) or 100))
            _queue = GPUTaskQueue(local_max, cloud_max, queue_max)
        except Exception:
            _queue = GPUTaskQueue()
    _queue_loop = current_loop
    return _queue


def reset_task_queue() -> None:
    """重置全局队列（测试或热更新并发配置时使用）"""
    global _queue, _queue_loop
    _queue = None
    _queue_loop = None
