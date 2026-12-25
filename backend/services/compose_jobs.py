# -*- coding: utf-8 -*-
"""
柚绘 - 视频合成任务中心

原来 /video-compose/compose 是同步阻塞接口：一个长视频合成会把请求挂住十几分钟，
用户既看不到进度，也没法取消，关掉前端 ffmpeg 还在后台跑。

这里把合成改成「提交任务 → 轮询状态 → 可取消」：
- 提交立刻返回 job_id
- 后台线程执行，实时回写进度
- 支持取消：立刻杀掉 ffmpeg 进程
- 并发上限可配（默认 1 个，避免本地机器被同时合成拖爆）
- 任务记录保留最近 N 个，自动清理旧记录
"""

from __future__ import annotations

import threading
import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Dict, List, Optional

from utils.logger import get_logger

logger = get_logger("services.compose_jobs")


class JobState(str, Enum):
    """统一任务状态（前后端共用同一套枚举）"""
    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"

    @classmethod
    def is_final(cls, state: str) -> bool:
        return state in (cls.SUCCEEDED.value, cls.FAILED.value, cls.CANCELLED.value)


@dataclass
class ComposeJob:
    job_id: str
    state: str = JobState.QUEUED.value
    progress: float = 0.0
    message: str = "排队中"
    created_at: float = field(default_factory=time.time)
    started_at: Optional[float] = None
    finished_at: Optional[float] = None
    output_path: str = ""
    error: str = ""
    warnings: List[str] = field(default_factory=list)
    result: Dict[str, Any] = field(default_factory=dict)
    cancel_event: threading.Event = field(default_factory=threading.Event, repr=False)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "job_id": self.job_id,
            "state": self.state,
            "progress": round(self.progress, 1),
            "message": self.message,
            "created_at": self.created_at,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "duration": round((self.finished_at or time.time()) - self.started_at, 2)
            if self.started_at else 0,
            "output_path": self.output_path,
            "error": self.error,
            "warnings": self.warnings,
            "result": self.result,
            "cancellable": not JobState.is_final(self.state),
        }


class ComposeJobCenter:
    """合成任务中心（进程内单例）"""

    def __init__(self, max_concurrent: int = 1, keep_finished: int = 50):
        self._jobs: Dict[str, ComposeJob] = {}
        self._lock = threading.Lock()
        self._slots = threading.Semaphore(max_concurrent)
        self.max_concurrent = max_concurrent
        self.keep_finished = keep_finished

    # ---------- 提交 ----------
    def submit(
        self,
        runner: Callable[[ComposeJob], Dict[str, Any]],
        title: str = "视频合成",
    ) -> ComposeJob:
        """
        runner 在后台线程里被调用，签名 (job) -> dict 结果。
        runner 内部应通过 job.cancel_event / self.update() 汇报进度。
        """
        job = ComposeJob(job_id=uuid.uuid4().hex[:12], message=f"{title}：排队中")
        with self._lock:
            self._jobs[job.job_id] = job
            self._prune_locked()

        thread = threading.Thread(
            target=self._run, args=(job, runner, title), daemon=True,
            name=f"compose-{job.job_id}",
        )
        thread.start()
        logger.info(f"[ComposeJobs] 提交任务 {job.job_id}（{title}）")
        return job

    def _run(self, job: ComposeJob, runner: Callable[[ComposeJob], Dict[str, Any]], title: str) -> None:
        # 等并发槽；等待期间仍然可以被取消
        while not self._slots.acquire(timeout=0.5):
            if job.cancel_event.is_set():
                job.state = JobState.CANCELLED.value
                job.message = "已取消（排队中）"
                job.finished_at = time.time()
                return

        try:
            if job.cancel_event.is_set():
                job.state = JobState.CANCELLED.value
                job.message = "已取消（启动前）"
                job.finished_at = time.time()
                return

            job.state = JobState.RUNNING.value
            job.started_at = time.time()
            job.message = f"{title}中"
            result = runner(job) or {}

            if job.cancel_event.is_set():
                job.state = JobState.CANCELLED.value
                job.message = "已取消"
            elif result.get("success"):
                job.state = JobState.SUCCEEDED.value
                job.progress = 100.0
                job.message = result.get("message") or "合成完成"
            else:
                job.state = JobState.FAILED.value
                job.error = result.get("error") or "合成失败"
                job.message = job.error
            job.result = result
            job.output_path = result.get("output_path", "")
            job.warnings = result.get("warnings") or []
            if result.get("duration") and not job.result.get("elapsed"):
                job.result["elapsed"] = round(time.time() - (job.started_at or time.time()), 2)

        except Exception as e:  # noqa: BLE001
            logger.error(f"[ComposeJobs] 任务 {job.job_id} 异常: {e}", exc_info=True)
            job.state = JobState.FAILED.value
            job.error = str(e)
            job.message = f"合成异常：{e}"
        finally:
            job.finished_at = time.time()
            self._slots.release()

    # ---------- 查询 / 取消 ----------
    def get(self, job_id: str) -> Optional[ComposeJob]:
        return self._jobs.get(job_id)

    def list(self, limit: int = 30) -> List[ComposeJob]:
        jobs = sorted(self._jobs.values(), key=lambda j: j.created_at, reverse=True)
        return jobs[:limit]

    def update(self, job_id: str, progress: Optional[float] = None, message: Optional[str] = None) -> None:
        job = self._jobs.get(job_id)
        if not job:
            return
        if progress is not None:
            job.progress = max(0.0, min(99.9, progress))
        if message is not None:
            job.message = message

    def cancel(self, job_id: str) -> bool:
        job = self._jobs.get(job_id)
        if not job or JobState.is_final(job.state):
            return False
        job.cancel_event.set()
        job.message = "正在取消…"
        logger.info(f"[ComposeJobs] 请求取消 {job_id}")
        return True

    def stats(self) -> Dict[str, Any]:
        jobs = list(self._jobs.values())
        count = lambda s: len([j for j in jobs if j.state == s])  # noqa: E731
        return {
            "total": len(jobs),
            "queued": count(JobState.QUEUED.value),
            "running": count(JobState.RUNNING.value),
            "succeeded": count(JobState.SUCCEEDED.value),
            "failed": count(JobState.FAILED.value),
            "cancelled": count(JobState.CANCELLED.value),
            "max_concurrent": self.max_concurrent,
        }

    # ---------- 内部 ----------
    def _prune_locked(self) -> None:
        finished = [j for j in self._jobs.values() if JobState.is_final(j.state)]
        if len(finished) <= self.keep_finished:
            return
        finished.sort(key=lambda j: j.finished_at or j.created_at)
        for job in finished[: len(finished) - self.keep_finished]:
            self._jobs.pop(job.job_id, None)


_center: Optional[ComposeJobCenter] = None


def get_compose_job_center() -> ComposeJobCenter:
    global _center
    if _center is None:
        from utils import get_config
        try:
            concurrent = max(1, int(getattr(get_config(), "max_concurrent_local", 1) or 1))
        except Exception:  # noqa: BLE001
            concurrent = 1
        _center = ComposeJobCenter(max_concurrent=concurrent)
    return _center
