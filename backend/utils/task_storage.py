# -*- coding: utf-8 -*-
"""
柚绘 - 任务持久化模块
使用SQLite存储任务历史，支持服务重启后恢复任务状态
"""

from utils.logger import get_logger
logger = get_logger("utils.task_storage")


import os
import json
import sqlite3
from datetime import datetime
from typing import Optional, List, Dict, Any
from contextlib import contextmanager

from core.runtime_paths import writable_dir


class TaskStorage:
    """任务存储类（SQLite）"""
    
    def __init__(self, db_path: Optional[str] = None):
        if db_path is None:
            # 打包后 __file__ 指向临时解包目录，任务库会随进程退出被删
            db_path = str(writable_dir("data") / "tasks.db")
        
        self.db_path = db_path
        self._init_db()
    
    @contextmanager
    def _get_conn(self):
        """获取数据库连接"""
        conn = sqlite3.connect(self.db_path, timeout=15)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        except Exception as e:
            conn.rollback()
            raise e
        finally:
            conn.close()
    
    def _init_db(self):
        """初始化数据库表"""
        with self._get_conn() as conn:
            try:
                conn.execute("PRAGMA journal_mode=WAL")
                conn.execute("PRAGMA synchronous=NORMAL")
            except sqlite3.Error:
                pass
            conn.execute('''
                CREATE TABLE IF NOT EXISTS tasks (
                    job_id TEXT PRIMARY KEY,
                    model_id TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'pending',
                    progress INTEGER DEFAULT 0,
                    message TEXT DEFAULT '',
                    params TEXT DEFAULT '{}',
                    result TEXT DEFAULT NULL,
                    error TEXT DEFAULT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            
            # 创建索引
            conn.execute('CREATE INDEX IF NOT EXISTS idx_tasks_status ON tasks(status)')
            conn.execute('CREATE INDEX IF NOT EXISTS idx_tasks_model ON tasks(model_id)')
            conn.execute('CREATE INDEX IF NOT EXISTS idx_tasks_created ON tasks(created_at)')
            # 复合索引：优化活跃任务查询（WHERE status IN (...) ORDER BY created_at DESC）
            conn.execute('CREATE INDEX IF NOT EXISTS idx_tasks_status_created ON tasks(status, created_at)')
            # 复合索引：优化按模型+状态查询
            conn.execute('CREATE INDEX IF NOT EXISTS idx_tasks_model_status ON tasks(model_id, status)')
    
    def save_task(self, job_id: str, model_id: str, params: Dict[str, Any], status: str = 'pending'):
        """保存新任务"""
        with self._get_conn() as conn:
            conn.execute('''
                INSERT OR REPLACE INTO tasks (job_id, model_id, status, progress, message, params, created_at, updated_at)
                VALUES (?, ?, ?, 0, '', ?, ?, ?)
            ''', (
                job_id,
                model_id,
                status,
                json.dumps(params, ensure_ascii=False),
                datetime.now().isoformat(),
                datetime.now().isoformat()
            ))
    
    def update_task_status(self, job_id: str, status: str, progress: int = 0, message: str = ''):
        """更新任务状态"""
        with self._get_conn() as conn:
            conn.execute('''
                UPDATE tasks SET status = ?, progress = ?, message = ?, updated_at = ?
                WHERE job_id = ?
            ''', (status, progress, message, datetime.now().isoformat(), job_id))
    
    def update_task_result(self, job_id: str, result: Dict[str, Any]):
        """更新任务结果"""
        with self._get_conn() as conn:
            conn.execute('''
                UPDATE tasks SET result = ?, status = 'completed', progress = 100, updated_at = ?
                WHERE job_id = ?
            ''', (json.dumps(result, ensure_ascii=False), datetime.now().isoformat(), job_id))
    
    def update_task_error(self, job_id: str, error: str):
        """更新任务错误"""
        with self._get_conn() as conn:
            conn.execute('''
                UPDATE tasks SET error = ?, status = 'failed', updated_at = ?
                WHERE job_id = ?
            ''', (error, datetime.now().isoformat(), job_id))
    
    def get_task(self, job_id: str) -> Optional[Dict[str, Any]]:
        """获取任务信息"""
        with self._get_conn() as conn:
            row = conn.execute('SELECT * FROM tasks WHERE job_id = ?', (job_id,)).fetchone()
            if row is None:
                return None
            
            task = dict(row)
            # 解析JSON字段
            if task.get('params'):
                task['params'] = json.loads(task['params'])
            if task.get('result'):
                task['result'] = json.loads(task['result'])
            return task
    
    def get_running_tasks(self) -> List[Dict[str, Any]]:
        """获取进行中的任务（用于服务重启后恢复）"""
        with self._get_conn() as conn:
            rows = conn.execute('''
                SELECT * FROM tasks 
                WHERE status IN ('pending', 'running', 'generating')
                ORDER BY created_at ASC
            ''').fetchall()
            
            tasks = []
            for row in rows:
                task = dict(row)
                if task.get('params'):
                    task['params'] = json.loads(task['params'])
                tasks.append(task)
            return tasks
    
    def mark_stale_tasks_failed(self, message: str = "服务重启，任务已中断") -> int:
        """
        把上次进程崩溃/退出时残留的进行中任务标记为失败。

        服务重启后 GPU 上的任务已经不存在，若不清理，前端会一直显示
        "生成中"，用户既不能重试也不能取消，只能干等。
        """
        with self._get_conn() as conn:
            cur = conn.execute('''
                UPDATE tasks
                SET status = 'failed',
                    message = ?,
                    error = ?,
                    updated_at = ?
                WHERE status IN ('pending', 'running', 'generating')
            ''', (message, message, datetime.now().isoformat()))
            conn.commit()
            count = cur.rowcount or 0
        return count

    def _build_filter(self, status: Optional[str], model_id: Optional[str]):
        clauses, params = [], []
        if status:
            clauses.append("status = ?")
            params.append(status)
        if model_id:
            clauses.append("model_id = ?")
            params.append(model_id)
        where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
        return where, params

    def list_tasks(
        self,
        status: Optional[str] = None,
        model_id: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> List[Dict[str, Any]]:
        """按状态/模型分页列出任务（新的在前）"""
        where, params = self._build_filter(status, model_id)
        with self._get_conn() as conn:
            rows = conn.execute(
                f'SELECT * FROM tasks{where} ORDER BY created_at DESC LIMIT ? OFFSET ?',
                (*params, limit, offset),
            ).fetchall()

        tasks = []
        for row in rows:
            task = dict(row)
            for key in ('params', 'result'):
                if task.get(key):
                    try:
                        task[key] = json.loads(task[key])
                    except (TypeError, ValueError):
                        pass
            tasks.append(task)
        return tasks

    def count_tasks(self, status: Optional[str] = None, model_id: Optional[str] = None) -> int:
        """统计符合条件的任务总数"""
        where, params = self._build_filter(status, model_id)
        with self._get_conn() as conn:
            return conn.execute(f'SELECT COUNT(*) FROM tasks{where}', params).fetchone()[0]

    def get_task_history(self, limit: int = 50, offset: int = 0) -> List[Dict[str, Any]]:
        """获取任务历史记录"""
        with self._get_conn() as conn:
            rows = conn.execute('''
                SELECT * FROM tasks 
                ORDER BY created_at DESC
                LIMIT ? OFFSET ?
            ''', (limit, offset)).fetchall()
            
            tasks = []
            for row in rows:
                task = dict(row)
                if task.get('params'):
                    task['params'] = json.loads(task['params'])
                if task.get('result'):
                    task['result'] = json.loads(task['result'])
                tasks.append(task)
            return tasks
    
    def get_task_stats(self) -> Dict[str, Any]:
        """获取任务统计"""
        with self._get_conn() as conn:
            total = conn.execute('SELECT COUNT(*) FROM tasks').fetchone()[0]
            completed = conn.execute("SELECT COUNT(*) FROM tasks WHERE status = 'completed'").fetchone()[0]
            failed = conn.execute("SELECT COUNT(*) FROM tasks WHERE status = 'failed'").fetchone()[0]
            running = conn.execute("SELECT COUNT(*) FROM tasks WHERE status IN ('pending', 'running', 'generating')").fetchone()[0]
            
            return {
                "total": total,
                "completed": completed,
                "failed": failed,
                "running": running,
                "success_rate": round(completed / total * 100, 2) if total > 0 else 0
            }
    
    def clear_completed_tasks(self, days: int = 7) -> int:
        """清理已完成的任务（默认保留7天）"""
        with self._get_conn() as conn:
            cursor = conn.execute('''
                DELETE FROM tasks 
                WHERE status = 'completed' 
                AND created_at < datetime('now', ?)
            ''', (f'-{days} days',))
            return cursor.rowcount
    
    def delete_task(self, job_id: str) -> bool:
        """删除任务"""
        with self._get_conn() as conn:
            cursor = conn.execute('DELETE FROM tasks WHERE job_id = ?', (job_id,))
            return cursor.rowcount > 0



    def update_task(self, job_id: str, updates: Dict[str, Any]):
        """通用更新任务方法（支持任意字段更新）"""
        if not updates:
            return
        set_clauses = []
        values = []
        for key, value in updates.items():
            if key in ('status', 'progress', 'message', 'params', 'model_id', 'result', 'error'):
                set_clauses.append(f'{key} = ?')
                if key in ('params', 'result'):
                    values.append(json.dumps(value, ensure_ascii=False) if not isinstance(value, str) else value)
                else:
                    values.append(value)
        if not set_clauses:
            return
        set_clauses.append('updated_at = ?')
        values.append(datetime.now().isoformat())
        values.append(job_id)
        with self._get_conn() as conn:
            conn.execute(f'UPDATE tasks SET {", ".join(set_clauses)} WHERE job_id = ?', tuple(values))
# 全局存储实例
_storage: Optional[TaskStorage] = None


def get_task_storage() -> TaskStorage:
    """获取全局任务存储实例"""
    global _storage
    if _storage is None:
        _storage = TaskStorage()
    return _storage

