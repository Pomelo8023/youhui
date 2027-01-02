# -*- coding: utf-8 -*-
"""
柚绘 - 项目画布持久化

画布与项目分表保存，只存布局、连线和视口，不复制 Shot 业务数据。
SQLite 延迟建表，避免开发环境单独导入时依赖项目数据层初始化顺序。
"""

from __future__ import annotations

import json
import sqlite3
import time
from typing import Any, Dict, Optional, Tuple

from models.project import PROJECTS_DB


class RevisionConflict(Exception):
    """乐观锁冲突：客户端持有的 revision 已经不是最新版本。"""

    def __init__(self, current_revision: int):
        super().__init__(f"画布版本冲突，当前版本为 {current_revision}")
        self.current_revision = current_revision


def _get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(str(PROJECTS_DB), timeout=15)
    conn.row_factory = sqlite3.Row
    return conn


def init_canvas_db() -> None:
    conn = _get_conn()
    try:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS project_canvases (
                project_id TEXT NOT NULL,
                episode INTEGER NOT NULL,
                document TEXT NOT NULL,
                revision INTEGER NOT NULL DEFAULT 1,
                updated_at REAL NOT NULL,
                PRIMARY KEY (project_id, episode)
            )
        """)
        conn.commit()
    finally:
        conn.close()


def _row_to_document(row: sqlite3.Row) -> Dict[str, Any]:
    try:
        document = json.loads(row["document"] or "{}")
    except (TypeError, ValueError):
        document = {}
    if not isinstance(document, dict):
        document = {}
    document["revision"] = int(row["revision"])
    document["updatedAt"] = float(row["updated_at"])
    return document


def get_canvas(project_id: str, episode: int) -> Optional[Dict[str, Any]]:
    init_canvas_db()
    conn = _get_conn()
    try:
        row = conn.execute(
            "SELECT document, revision, updated_at FROM project_canvases WHERE project_id=? AND episode=?",
            (project_id, int(episode)),
        ).fetchone()
        return _row_to_document(row) if row else None
    finally:
        conn.close()


def save_canvas(
    project_id: str,
    episode: int,
    document: Dict[str, Any],
    expected_revision: Optional[int] = None,
) -> Dict[str, Any]:
    """保存画布文档，返回包含最新 revision/updatedAt 的文档。

    expected_revision:
      - None: 不做乐观锁校验（仅用于内部/测试初始化）
      - 0: 只允许首次创建
      - >0: 必须与数据库当前 revision 一致
    """
    init_canvas_db()
    now = time.time()
    clean = dict(document)
    clean.pop("revision", None)
    clean.pop("updatedAt", None)
    clean["projectId"] = project_id
    clean["episode"] = int(episode)
    payload = json.dumps(clean, ensure_ascii=False, separators=(",", ":"))

    conn = _get_conn()
    try:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute(
            "SELECT revision FROM project_canvases WHERE project_id=? AND episode=?",
            (project_id, int(episode)),
        ).fetchone()
        if row is None:
            if expected_revision not in (None, 0):
                raise RevisionConflict(0)
            new_revision = 1
            conn.execute(
                "INSERT INTO project_canvases (project_id, episode, document, revision, updated_at) VALUES (?,?,?,?,?)",
                (project_id, int(episode), payload, new_revision, now),
            )
        else:
            current = int(row["revision"])
            if expected_revision is not None and int(expected_revision) != current:
                raise RevisionConflict(current)
            new_revision = current + 1
            conn.execute(
                "UPDATE project_canvases SET document=?, revision=?, updated_at=? WHERE project_id=? AND episode=?",
                (payload, new_revision, now, project_id, int(episode)),
            )
        conn.commit()
        clean["revision"] = new_revision
        clean["updatedAt"] = now
        return clean
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def delete_canvas(project_id: str, episode: Optional[int] = None) -> int:
    """删除一个项目的全部画布，或只删某一集。返回删除行数。"""
    init_canvas_db()
    conn = _get_conn()
    try:
        if episode is None:
            cursor = conn.execute("DELETE FROM project_canvases WHERE project_id=?", (project_id,))
        else:
            cursor = conn.execute(
                "DELETE FROM project_canvases WHERE project_id=? AND episode=?",
                (project_id, int(episode)),
            )
        conn.commit()
        return int(cursor.rowcount or 0)
    finally:
        conn.close()
