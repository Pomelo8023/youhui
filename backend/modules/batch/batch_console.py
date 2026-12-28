"""批量任务管理器（本地轻量实现）

用于「批量生产」面板的任务登记与统计：任务以 JSON 落盘，
重启后仍在。真正的执行由生成任务中心承担，这里只做队列登记。
"""
from __future__ import annotations

import json
import threading
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from core.runtime_paths import writable_dir

_DATA_DIR = writable_dir("data")
_STORE = _DATA_DIR / "batch_tasks.json"


@dataclass
class BatchTask:
    """一条批量任务"""

    project_name: str = ""
    shot_index: int = 0
    prompt: str = ""
    model: str = ""
    workflow_id: str = ""
    params: Dict[str, Any] = field(default_factory=dict)
    task_id: str = ""
    status: str = "pending"          # pending / running / done / failed
    error: str = ""
    created_at: str = ""

    def __post_init__(self) -> None:
        if not self.task_id:
            self.task_id = uuid.uuid4().hex[:12]
        if not self.created_at:
            self.created_at = datetime.now().isoformat(timespec="seconds")


class BatchManager:
    """线程安全的批量任务登记表"""

    def __init__(self, store: Path = _STORE) -> None:
        self._store = store
        self._lock = threading.Lock()

    # ---------- 持久化 ----------
    def _load(self) -> List[BatchTask]:
        if not self._store.is_file():
            return []
        try:
            raw = json.loads(self._store.read_text(encoding="utf-8") or "[]")
        except Exception:
            return []
        tasks: List[BatchTask] = []
        for item in raw if isinstance(raw, list) else []:
            if not isinstance(item, dict):
                continue
            allowed = {f for f in BatchTask.__dataclass_fields__}
            tasks.append(BatchTask(**{k: v for k, v in item.items() if k in allowed}))
        return tasks

    def _save(self, tasks: List[BatchTask]) -> None:
        self._store.parent.mkdir(parents=True, exist_ok=True)
        tmp = self._store.with_suffix(".tmp")
        tmp.write_text(
            json.dumps([asdict(t) for t in tasks], ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        tmp.replace(self._store)

    # ---------- 业务 ----------
    def add_task(self, task: BatchTask) -> str:
        with self._lock:
            tasks = self._load()
            tasks.append(task)
            self._save(tasks)
        return task.task_id

    def list_tasks(
        self,
        project_name: Optional[str] = None,
        status: Optional[str] = None,
    ) -> List[BatchTask]:
        tasks = self._load()
        if project_name:
            tasks = [t for t in tasks if t.project_name == project_name]
        if status:
            tasks = [t for t in tasks if t.status == status]
        return tasks

    def update_status(self, task_id: str, status: str, error: str = "") -> bool:
        with self._lock:
            tasks = self._load()
            for t in tasks:
                if t.task_id == task_id:
                    t.status = status
                    t.error = error
                    self._save(tasks)
                    return True
        return False

    def get_project_stats(self, project_name: str) -> Dict[str, Any]:
        tasks = self.list_tasks(project_name=project_name)
        stats: Dict[str, int] = {"total": len(tasks)}
        for t in tasks:
            stats[t.status] = stats.get(t.status, 0) + 1
        for key in ("pending", "running", "done", "failed"):
            stats.setdefault(key, 0)
        stats["progress"] = (
            round(stats["done"] / stats["total"] * 100, 1) if stats["total"] else 0.0
        )
        return stats


_manager: Optional[BatchManager] = None
_manager_lock = threading.Lock()


def get_batch_manager() -> BatchManager:
    """全局单例"""
    global _manager
    if _manager is None:
        with _manager_lock:
            if _manager is None:
                _manager = BatchManager()
    return _manager
