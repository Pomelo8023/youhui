# -*- coding: utf-8 -*-
"""
柚绘 - 项目管理与模板库服务
包含：项目管理、版本控制、模板库、批量导出
"""

from utils.logger import get_logger
logger = get_logger("services.project_manager")


import os
import re
import json
import time
import zipfile
import shutil
from typing import Optional, List, Dict, Any
from dataclasses import dataclass, field
from datetime import datetime

from core.runtime_paths import writable_dir
from models import project as project_store

# 模板/项目 ID 会直接拼进文件名。只挡 "/" 不够：Windows 上 "\" 同样能穿越，
# 所以统一用白名单（中英文、数字、下划线、短横线、点），并要求不含 ".."。
_SAFE_ID_RE = re.compile(r"^[\w\u4e00-\u9fa5.-]{1,80}$")


def is_safe_id(value: str) -> bool:
    """判断 ID 能否安全地当文件名用"""
    text = str(value or "").strip()
    return bool(_SAFE_ID_RE.match(text)) and ".." not in text


@dataclass
class Project:
    """项目"""
    id: str
    name: str
    description: str = ""
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)
    type: str = "drama"  # drama / comic
    shots: List[Dict[str, Any]] = field(default_factory=list)
    characters: List[Dict[str, Any]] = field(default_factory=list)
    scenes: List[Dict[str, Any]] = field(default_factory=list)
    settings: Dict[str, Any] = field(default_factory=dict)
    versions: List[Dict[str, Any]] = field(default_factory=list)


@dataclass
class Template:
    """模板"""
    id: str
    name: str
    description: str = ""
    category: str = "general"  # general / drama / comic / style
    thumbnail: str = ""
    created_at: float = field(default_factory=time.time)
    shots: List[Dict[str, Any]] = field(default_factory=list)
    characters: List[Dict[str, Any]] = field(default_factory=list)
    scenes: List[Dict[str, Any]] = field(default_factory=list)
    settings: Dict[str, Any] = field(default_factory=dict)
    tags: List[str] = field(default_factory=list)


class ProjectManager:
    """项目管理器"""
    
    def __init__(self, projects_dir: Optional[str] = None):
        if projects_dir is None:
            # 打包后 __file__ 在临时目录，创作项目必须落 exe 同级
            projects_dir = str(writable_dir("data/projects"))
        # 保留旧 JSON 目录：只用于一次性导入和删除时同步清理，不再作为主存储
        self.projects_dir = projects_dir
        os.makedirs(projects_dir, exist_ok=True)
        self._import_legacy_json()

    def _get_project_path(self, project_id: str) -> str:
        if not is_safe_id(project_id):
            raise ValueError("非法项目 ID")
        return os.path.join(self.projects_dir, f'{project_id}.json')

    def _to_service(self, rec) -> Project:
        """SQLite 记录 → 创作页 Project"""
        extra = rec.extra or {}
        return Project(
            id=rec.project_id,
            name=rec.name,
            description=extra.get("description", ""),
            created_at=rec.created_at,
            updated_at=rec.updated_at,
            type=extra.get("type", "drama"),
            shots=rec.shots or [],
            characters=rec.characters or [],
            scenes=extra.get("scenes", []),
            settings=extra.get("settings", {}),
            versions=extra.get("versions", []),
        )

    def _import_legacy_json(self) -> None:
        """把旧 data/projects/*.json 一次性导入 SQLite；文件保留作只读备份。

        以 id 是否已存在判断，天然幂等；导入失败只记日志，不影响启动。
        """
        try:
            filenames = [f for f in os.listdir(self.projects_dir) if f.endswith('.json')]
        except OSError as e:
            logger.warning(f"[ProjectManager] 扫描旧项目失败: {e}")
            return
        imported = 0
        for filename in filenames:
            path = os.path.join(self.projects_dir, filename)
            try:
                with open(path, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                pid = str(data.get("id") or filename[:-5])
                if not pid or project_store.get_project(pid):
                    continue
                extra = {
                    "description": data.get("description", ""),
                    "type": data.get("type", "drama"),
                    "scenes": data.get("scenes", []),
                    "settings": data.get("settings", {}),
                    "versions": data.get("versions", []),
                }
                rec = project_store.create_project(
                    name=data.get("name", "未命名项目"),
                    kind="creative",
                    project_id=pid,
                    extra=extra,
                    characters=data.get("characters", []),
                    shots=data.get("shots", []),
                    created_at=data.get("created_at"),
                )
                rec.updated_at = float(data.get("updated_at") or rec.updated_at)
                project_store.save_project(rec, touch=False)
                imported += 1
            except Exception as e:  # noqa: BLE001
                logger.warning(f"[ProjectManager] 导入旧项目失败 {filename}: {e}")
        if imported:
            logger.info(f"[ProjectManager] 已从旧 JSON 导入 {imported} 个项目到 projects.db")

    def create_project(self, name: str, project_type: str = "drama", description: str = "") -> Project:
        """创建项目（统一写入 SQLite，kind=creative）"""
        rec = project_store.create_project(
            name=name,
            kind="creative",
            extra={
                "description": description,
                "type": project_type,
                "scenes": [],
                "settings": {},
                "versions": [],
            },
        )
        return self._to_service(rec)

    def save_project(self, project: Project) -> bool:
        """保存项目"""
        project.updated_at = time.time()
        return self._save_project(project)

    def _save_project(self, project: Project) -> bool:
        try:
            rec = project_store.get_project(project.id, kind="creative")
            if rec is None:
                rec = project_store.create_project(
                    name=project.name,
                    kind="creative",
                    project_id=project.id,
                    created_at=project.created_at,
                )
            rec.name = project.name
            rec.shots = project.shots or []
            rec.characters = project.characters or []
            # 版本历史只由 create_version/restore_version 维护：
            # 页面拿着旧对象保存时不能把刚建的版本覆盖掉
            existing_versions = (rec.extra or {}).get("versions", [])
            rec.extra = {
                "description": project.description,
                "type": project.type,
                "scenes": project.scenes,
                "settings": project.settings,
                "versions": project.versions or existing_versions,
            }
            rec.created_at = project.created_at
            rec.updated_at = project.updated_at
            project_store.save_project(rec, touch=False)
            return True
        except Exception as e:
            logger.error(f"[ProjectManager] 保存项目失败: {e}")
            return False

    def load_project(self, project_id: str) -> Optional[Project]:
        """加载项目（只取创作页项目，避免串到短剧项目）"""
        try:
            rec = project_store.get_project(project_id, kind="creative")
            return self._to_service(rec) if rec else None
        except Exception as e:
            logger.error(f"[ProjectManager] 加载项目失败: {e}")
            return None

    def list_projects(self) -> List[Dict[str, Any]]:
        """列出所有创作项目（一次 SQL 取齐计数，避免逐条回查）"""
        projects = []
        try:
            for row in project_store.list_projects_with_stats(kind="creative"):
                extra = row.get("extra") or {}
                projects.append({
                    "id": row["project_id"],
                    "name": row["name"],
                    "description": extra.get("description", ""),
                    "type": extra.get("type", "drama"),
                    "created_at": row["created_at"],
                    "updated_at": row["updated_at"],
                    "shot_count": row.get("shot_count", 0),
                    "character_count": row.get("character_count", 0),
                })
            projects.sort(key=lambda x: x.get('updated_at', 0), reverse=True)
        except Exception as e:
            logger.error(f"[ProjectManager] 列出项目失败: {e}")
        return projects

    def delete_project(self, project_id: str) -> bool:
        """删除项目（同时清掉旧 JSON，防止下次启动又被导入）"""
        if not is_safe_id(project_id):
            logger.warning(f"[ProjectManager] 拒绝非法项目 ID 删除请求: {project_id!r}")
            return False
        try:
            path = self._get_project_path(project_id)
            if os.path.exists(path):
                os.remove(path)
            deleted = project_store.delete_project(project_id, kind="creative")
            try:
                from models.canvas import delete_canvas
                delete_canvas(project_id)
            except Exception as canvas_err:  # noqa: BLE001
                logger.warning(f"[ProjectManager] 清理项目画布失败: {canvas_err}")
            return deleted
        except Exception as e:
            logger.error(f"[ProjectManager] 删除项目失败: {e}")
            return False
    
    def create_version(self, project_id: str, version_name: str = "") -> bool:
        """创建项目版本（快照）"""
        project = self.load_project(project_id)
        if not project:
            return False
        
        version = {
            "name": version_name or f"v{len(project.versions) + 1}",
            "created_at": time.time(),
            "snapshot": {
                "shots": project.shots.copy(),
                "characters": project.characters.copy(),
                "scenes": project.scenes.copy(),
                "settings": project.settings.copy()
            }
        }
        project.versions.append(version)
        return self._save_project(project)
    
    def restore_version(self, project_id: str, version_index: int) -> bool:
        """恢复项目版本"""
        project = self.load_project(project_id)
        if not project or version_index >= len(project.versions):
            return False
        
        version = project.versions[version_index]
        snapshot = version.get('snapshot', {})
        project.shots = snapshot.get('shots', [])
        project.characters = snapshot.get('characters', [])
        project.scenes = snapshot.get('scenes', [])
        project.settings = snapshot.get('settings', {})
        return self._save_project(project)


class TemplateLibrary:
    """模板库"""
    
    def __init__(self, templates_dir: Optional[str] = None):
        if templates_dir is None:
            from core.runtime_paths import project_templates_dir
            templates_dir = str(project_templates_dir())
        self.templates_dir = templates_dir
        os.makedirs(templates_dir, exist_ok=True)
        self._init_default_templates()
    
    def _init_default_templates(self):
        """初始化默认模板"""
        # 检查是否已有模板
        existing = os.listdir(self.templates_dir)
        if existing:
            return
        
        # 创建几个默认模板
        default_templates = [
            {
                "id": "template_cinematic_opening",
                "name": "电影感开场",
                "description": "经典电影开场模板，全景→中景→特写",
                "category": "style",
                "tags": ["电影感", "开场", "经典"],
                "shots": [
                    {"index": 1, "shotSize": "全景", "prompt": "宏大的场景全景，建立世界观", "duration": 5},
                    {"index": 2, "shotSize": "中景", "prompt": "主角出场，中景展示", "duration": 5},
                    {"index": 3, "shotSize": "特写", "prompt": "主角面部特写，表情细节", "duration": 3}
                ]
            },
            {
                "id": "template_dialogue_scene",
                "name": "对话场景",
                "description": "两人对话场景模板，正反打镜头",
                "category": "drama",
                "tags": ["对话", "正反打", "短剧"],
                "shots": [
                    {"index": 1, "shotSize": "中景", "prompt": "两人对话场景，中景展示双方", "duration": 5},
                    {"index": 2, "shotSize": "近景", "prompt": "角色A说话，近景", "duration": 3},
                    {"index": 3, "shotSize": "近景", "prompt": "角色B回应，近景", "duration": 3}
                ]
            },
            {
                "id": "template_action_sequence",
                "name": "动作序列",
                "description": "动作场景模板，快速剪辑节奏",
                "category": "style",
                "tags": ["动作", "快节奏", "打斗"],
                "shots": [
                    {"index": 1, "shotSize": "全景", "prompt": "动作场景全景", "duration": 3},
                    {"index": 2, "shotSize": "中景", "prompt": "动作中景", "duration": 2},
                    {"index": 3, "shotSize": "特写", "prompt": "关键动作特写", "duration": 2},
                    {"index": 4, "shotSize": "全景", "prompt": "动作结果全景", "duration": 3}
                ]
            }
        ]
        
        for t in default_templates:
            path = os.path.join(self.templates_dir, f"{t['id']}.json")
            with open(path, 'w', encoding='utf-8') as f:
                json.dump(t, f, ensure_ascii=False, indent=2)
    
    def list_templates(self, category: Optional[str] = None) -> List[Dict[str, Any]]:
        """列出所有模板"""
        templates = []
        try:
            for filename in os.listdir(self.templates_dir):
                if filename.endswith('.json'):
                    path = os.path.join(self.templates_dir, filename)
                    with open(path, 'r', encoding='utf-8') as f:
                        data = json.load(f)
                    if category and data.get('category') != category:
                        continue
                    templates.append({
                        "id": data.get('id', ''),
                        "name": data.get('name', ''),
                        "description": data.get('description', ''),
                        "category": data.get('category', 'general'),
                        "tags": data.get('tags', []),
                        "created_at": data.get('created_at', 0),
                        "shot_count": len(data.get('shots', []))
                    })
        except Exception as e:
            logger.error(f"[TemplateLibrary] 列出模板失败: {e}")
        return templates
    
    def get_template(self, template_id: str) -> Optional[Dict[str, Any]]:
        """获取模板详情"""
        if not is_safe_id(template_id):
            logger.warning(f"[TemplateLibrary] 非法模板ID: {template_id!r}")
            return None
        try:
            path = os.path.join(self.templates_dir, f'{template_id}.json')
            if not os.path.exists(path):
                return None
            with open(path, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception as e:
            logger.error(f"[TemplateLibrary] 获取模板失败: {e}")
            return None
    
    def create_template_from_project(self, name: str, project: Project, category: str = "general") -> bool:
        """从项目创建模板"""
        try:
            template_id = f"template_{int(time.time())}_{os.urandom(4).hex()}"
            template = {
                "id": template_id,
                "name": name,
                "description": f"从项目 {project.name} 创建",
                "category": category,
                "created_at": time.time(),
                "shots": project.shots,
                "characters": project.characters,
                "scenes": project.scenes,
                "settings": project.settings,
                "tags": []
            }
            path = os.path.join(self.templates_dir, f'{template_id}.json')
            with open(path, 'w', encoding='utf-8') as f:
                json.dump(template, f, ensure_ascii=False, indent=2)
            return True
        except Exception as e:
            logger.error(f"[TemplateLibrary] 创建模板失败: {e}")
            return False


class BatchExporter:
    """批量导出器"""
    
    def __init__(self, output_dir: Optional[str] = None):
        if output_dir is None:
            output_dir = str(writable_dir("data/exports"))
        self.output_dir = output_dir
        os.makedirs(output_dir, exist_ok=True)
    
    def export_project_as_zip(
        self,
        project: Project,
        include_videos: bool = False
    ) -> Optional[str]:
        """导出项目为ZIP包"""
        try:
            import re as _re
            export_id = f"export_{int(time.time())}"
            safe_proj_name = _re.sub(r'[\\/:*?"<>|\x00]', '_', str(project.name or 'project')).strip('.') or 'project'
            zip_path = os.path.join(self.output_dir, f'{safe_proj_name}_{export_id}.zip')
            
            with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zf:
                # 项目JSON
                project_data = {
                    "id": project.id,
                    "name": project.name,
                    "description": project.description,
                    "type": project.type,
                    "created_at": project.created_at,
                    "updated_at": project.updated_at,
                    "shots": project.shots,
                    "characters": project.characters,
                    "scenes": project.scenes,
                    "settings": project.settings
                }
                zf.writestr('project.json', json.dumps(project_data, ensure_ascii=False, indent=2))
                
                # 分镜脚本
                storyboard = self._generate_storyboard_text(project)
                zf.writestr('storyboard.txt', storyboard)
                
                # 视频文件（可选）
                if include_videos:
                    for shot in project.shots:
                        video_path = shot.get('outputPath', '')
                        if video_path and os.path.exists(video_path):
                            arcname = f"videos/shot_{shot.get('index', 0)}.mp4"
                            zf.write(video_path, arcname)
            
            return zip_path
        except Exception as e:
            logger.error(f"[BatchExporter] 导出ZIP失败: {e}")
            return None
    
    def _generate_storyboard_text(self, project: Project) -> str:
        """生成分镜脚本文本"""
        lines = [
            f"项目名称：{project.name}",
            f"项目类型：{project.type}",
            f"分镜数量：{len(project.shots)}",
            f"创建时间：{datetime.fromtimestamp(project.created_at).strftime('%Y-%m-%d %H:%M:%S')}",
            "",
            "=" * 50,
            ""
        ]
        
        for shot in project.shots:
            lines.append(f"【镜头 {shot.get('index', 0)}】")
            lines.append(f"景别：{shot.get('shotSize', '未指定')}")
            lines.append(f"时长：{shot.get('duration', 5)}秒")
            lines.append(f"画面描述：{shot.get('prompt', '')}")
            if shot.get('dialogue'):
                lines.append(f"台词：{shot.get('dialogue', '')}")
            lines.append("")
        
        return "\n".join(lines)
    
    def export_videos_batch(
        self,
        video_paths: List[str],
        output_name: str = "batch_export"
    ) -> Optional[str]:
        """批量导出视频为ZIP"""
        try:
            import re as _re
            safe_out_name = _re.sub(r'[\\/:*?"<>|\x00]', '_', str(output_name or 'batch_export')).strip('.') or 'batch_export'
            zip_path = os.path.join(self.output_dir, f'{safe_out_name}_{int(time.time())}.zip')
            with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zf:
                for i, video_path in enumerate(video_paths):
                    if os.path.exists(video_path):
                        arcname = f"video_{i+1:03d}.mp4"
                        zf.write(video_path, arcname)
            return zip_path
        except Exception as e:
            logger.error(f"[BatchExporter] 批量导出视频失败: {e}")
            return None


# 全局实例
_project_manager = None
_template_library = None
_batch_exporter = None

def get_project_manager() -> ProjectManager:
    global _project_manager
    if _project_manager is None:
        _project_manager = ProjectManager()
    return _project_manager

def get_template_library() -> TemplateLibrary:
    global _template_library
    if _template_library is None:
        _template_library = TemplateLibrary()
    return _template_library

def get_batch_exporter() -> BatchExporter:
    global _batch_exporter
    if _batch_exporter is None:
        _batch_exporter = BatchExporter()
    return _batch_exporter
