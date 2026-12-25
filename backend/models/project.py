# -*- coding: utf-8 -*-
"""
柚绘 - 短剧项目数据模型
一个项目 = 剧本 + 角色表 + 分镜列表 + 成片产物
SQLite 持久化在 data/projects.db
"""
import json
import time
import uuid
import sqlite3
import logging
from pathlib import Path
from dataclasses import dataclass, field, asdict
from typing import Optional, List, Dict, Any

from core.runtime_paths import writable_dir

logger = logging.getLogger(__name__)

# 打包后 __file__ 在 _MEIPASS 临时目录，数据库必须落盘到 exe 同级，否则重启即丢
DATA_DIR = writable_dir("data")
PROJECTS_DB = DATA_DIR / "projects.db"


# ============================================================
# 数据模型
# ============================================================

@dataclass
class ProjectCharacter:
    """项目里的角色（从剧本提取或手动添加）"""
    name: str
    appearance: str = ""
    clothing: str = ""
    voice_id: str = ""
    reference_image: str = ""
    role_type: str = "supporting"
    # LoRA 角色锁定
    lora_path: str = ""           # LoRA 文件路径（ComfyUI models/loras/ 下）
    lora_weight: float = 0.7      # 生成时加载权重 0.6-0.8
    lora_status: str = "none"     # none / training / ready / failed
    reference_images: List[str] = field(default_factory=list)  # 训练参考图路径
    # 全生命周期管理
    age: str = ""                 # 角色年龄描述（如"25岁"、"少年"、"老年"）
    appearance_changes: str = ""  # 外貌变化（如"第3集起受伤留疤"）
    clothing_changes: str = ""    # 服装变化（如"第5集换战袍"）
    backstory: str = ""           # 人物小传（驱动表情/语气）

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class ProjectShot:
    """一个分镜镜头"""
    index: int
    title: str = ""
    prompt: str = ""
    dialogue: str = ""
    characters: List[str] = field(default_factory=list)
    scene: str = ""
    duration: int = 5
    # 运行时状态
    status: str = "pending"          # pending / generating / completed / failed / skipped
    video_path: str = ""
    audio_path: str = ""
    first_frame: str = ""            # 首帧图路径
    last_frame: str = ""              # 尾帧图路径
    still_url: str = ""               # 静帧图（先静帧后开拍产物，/data/stills/xxx.png）
    still_confirmed: bool = False     # 用户确认过这帧才允许开拍
    pose_reference: str = ""         # 姿态参考图（OpenPose/IC-LoRA 联合控制）
    error: str = ""
    seed: int = -1
    generated_at: float = 0.0

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class Project:
    """短剧项目"""
    project_id: str
    name: str
    script: str = ""
    status: str = "draft"            # draft / splitting / ready / running / completed / failed
    characters: List[Dict[str, Any]] = field(default_factory=list)
    shots: List[Dict[str, Any]] = field(default_factory=list)
    model_id: str = "minimax-h3"
    workflow_id: str = ""
    aspect_ratio: str = "16:9"
    enable_tts: bool = True
    enable_chain: bool = True        # 首尾帧接力
    output_video: str = ""
    notes: str = ""                  # 警告/错误信息（前端展示用）
    created_at: float = 0.0
    updated_at: float = 0.0
    # 统一存储：drama = 短剧流水线；creative = 创作页项目
    kind: str = "drama"
    # 创作页独有字段（description/type/scenes/settings/versions…）统一放这里，避免再加一堆列
    extra: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return asdict(self)


# ============================================================
# 存储层
# ============================================================

def _get_conn() -> sqlite3.Connection:
    # 批量生成时多个请求会同时读写，加超时避免 "database is locked" 直接失败
    conn = sqlite3.connect(str(PROJECTS_DB), timeout=15)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    """建表（如果不存在）+ 迁移新列"""
    conn = _get_conn()
    try:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=NORMAL")
    except sqlite3.Error:
        pass
    conn.execute("""
        CREATE TABLE IF NOT EXISTS projects (
            project_id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            script TEXT DEFAULT '',
            status TEXT DEFAULT 'draft',
            characters TEXT DEFAULT '[]',
            shots TEXT DEFAULT '[]',
            model_id TEXT DEFAULT 'minimax-h3',
            workflow_id TEXT DEFAULT '',
            aspect_ratio TEXT DEFAULT '16:9',
            enable_tts INTEGER DEFAULT 1,
            enable_chain INTEGER DEFAULT 1,
            output_video TEXT DEFAULT '',
            notes TEXT DEFAULT '',
            created_at REAL DEFAULT 0,
            updated_at REAL DEFAULT 0,
            kind TEXT DEFAULT 'drama',
            extra TEXT DEFAULT '{}'
        )
    """)
    # 迁移：老库加 notes 列
    cols = [r[1] for r in conn.execute("PRAGMA table_info(projects)").fetchall()]
    if "notes" not in cols:
        conn.execute("ALTER TABLE projects ADD COLUMN notes TEXT DEFAULT ''")
        logger.info("projects.db 迁移：加 notes 列")
    # 统一存储：老库补 kind / extra
    if "kind" not in cols:
        conn.execute("ALTER TABLE projects ADD COLUMN kind TEXT DEFAULT 'drama'")
        logger.info("projects.db 迁移：加 kind 列")
    if "extra" not in cols:
        conn.execute("ALTER TABLE projects ADD COLUMN extra TEXT DEFAULT '{}'")
        logger.info("projects.db 迁移：加 extra 列")
    conn.commit()
    conn.close()
    logger.info("projects.db 初始化完成")


def create_project(
    name: str,
    script: str = "",
    model_id: str = "minimax-h3",
    kind: str = "drama",
    extra: Optional[Dict[str, Any]] = None,
    project_id: Optional[str] = None,
    characters: Optional[List[Dict[str, Any]]] = None,
    shots: Optional[List[Dict[str, Any]]] = None,
    created_at: Optional[float] = None,
) -> Project:
    pid = project_id or f"proj_{uuid.uuid4().hex[:12]}"
    now = time.time()
    p = Project(
        project_id=pid,
        name=name,
        script=script,
        model_id=model_id,
        characters=characters or [],
        shots=shots or [],
        kind=kind,
        extra=extra or {},
        created_at=created_at or now,
        updated_at=now,
    )
    conn = _get_conn()
    conn.execute("""
        INSERT INTO projects (project_id, name, script, status, characters, shots,
            model_id, aspect_ratio, enable_tts, enable_chain, output_video, notes,
            created_at, updated_at, kind, extra)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
    """, (
        p.project_id, p.name, p.script, p.status,
        json.dumps(p.characters, ensure_ascii=False),
        json.dumps(p.shots, ensure_ascii=False),
        p.model_id, p.aspect_ratio, p.enable_tts, p.enable_chain,
        p.output_video, p.notes, p.created_at, p.updated_at,
        p.kind, json.dumps(p.extra, ensure_ascii=False),
    ))
    conn.commit()
    conn.close()
    logger.info("项目创建: %s (%s, kind=%s)", p.name, p.project_id, p.kind)
    return p


def get_project(project_id: str, kind: Optional[str] = None) -> Optional[Project]:
    conn = _get_conn()
    row = conn.execute("SELECT * FROM projects WHERE project_id=?", (project_id,)).fetchone()
    conn.close()
    if not row:
        return None
    d = dict(row)
    if kind and d.get("kind", "drama") != kind:
        return None
    d["characters"] = json.loads(d["characters"])
    d["shots"] = json.loads(d["shots"])
    d["enable_tts"] = bool(d["enable_tts"])
    d["enable_chain"] = bool(d["enable_chain"])
    try:
        d["extra"] = json.loads(d.get("extra") or "{}")
    except (TypeError, ValueError):
        d["extra"] = {}
    return Project(**d)


def list_projects(kind: Optional[str] = None) -> List[Dict[str, Any]]:
    conn = _get_conn()
    if kind:
        rows = conn.execute(
            "SELECT project_id, name, status, model_id, created_at, updated_at, kind "
            "FROM projects WHERE kind=? ORDER BY updated_at DESC",
            (kind,),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT project_id, name, status, model_id, created_at, updated_at, kind "
            "FROM projects ORDER BY updated_at DESC"
        ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def _decode_json(raw: Any, fallback: Any) -> Any:
    try:
        value = json.loads(raw or "")
    except (TypeError, ValueError):
        return fallback
    return value if isinstance(value, type(fallback)) else fallback


def list_projects_with_stats(kind: Optional[str] = None) -> List[Dict[str, Any]]:
    """列表页专用：一条 SQL 取齐计数与 extra

    以前调用方先查列表、再逐个 get_project() 拿详情，项目一多就是 N+1；
    列表只需要计数，没必要把整份 shots 反序列化再反序列化一遍。
    """
    sql = (
        "SELECT project_id, name, status, model_id, created_at, updated_at, kind, "
        "characters, shots, extra FROM projects"
    )
    args: tuple = ()
    if kind:
        sql += " WHERE kind=?"
        args = (kind,)
    sql += " ORDER BY updated_at DESC"

    conn = _get_conn()
    rows = conn.execute(sql, args).fetchall()
    conn.close()

    result: List[Dict[str, Any]] = []
    for row in rows:
        d = dict(row)
        d["character_count"] = len(_decode_json(d.pop("characters", "[]"), []))
        d["shot_count"] = len(_decode_json(d.pop("shots", "[]"), []))
        d["extra"] = _decode_json(d.get("extra"), {})
        result.append(d)
    return result


def save_project(p: Project, touch: bool = True):
    if touch:
        p.updated_at = time.time()
    conn = _get_conn()
    conn.execute("""
        UPDATE projects SET name=?, script=?, status=?, characters=?, shots=?,
            model_id=?, workflow_id=?, aspect_ratio=?, enable_tts=?, enable_chain=?,
            output_video=?, notes=?, updated_at=?, kind=?, extra=?
        WHERE project_id=?
    """, (
        p.name, p.script, p.status,
        json.dumps(p.characters, ensure_ascii=False),
        json.dumps(p.shots, ensure_ascii=False),
        p.model_id, p.workflow_id, p.aspect_ratio, p.enable_tts, p.enable_chain,
        p.output_video, p.notes, p.updated_at, p.kind,
        json.dumps(p.extra, ensure_ascii=False),
        p.project_id,
    ))
    conn.commit()
    conn.close()


def delete_project(project_id: str, kind: Optional[str] = None) -> bool:
    if kind:
        existing = get_project(project_id, kind=kind)
        if not existing:
            return False
    conn = _get_conn()
    conn.execute("DELETE FROM projects WHERE project_id=?", (project_id,))
    conn.commit()
    conn.close()
    return True


# 启动时初始化
init_db()
