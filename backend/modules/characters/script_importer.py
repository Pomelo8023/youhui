# -*- coding: utf-8 -*-
"""
柚绘 - 多格式剧本导入
借鉴ArcReel source_loader
支持txt/docx/pdf直接导入解析为分镜。
"""
from __future__ import annotations
import logging
import re
from pathlib import Path
from typing import List, Dict, Optional, Any, Tuple
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)


@dataclass
class ImportedScene:
    """导入的场景"""
    scene_number: int
    title: str = ""
    location: str = ""
    time_of_day: str = ""
    description: str = ""
    dialogue: str = ""
    characters: List[str] = field(default_factory=list)
    raw_text: str = ""

    def to_dict(self) -> dict:
        return {
            "scene_number": self.scene_number,
            "title": self.title,
            "location": self.location,
            "time_of_day": self.time_of_day,
            "description": self.description,
            "dialogue": self.dialogue,
            "characters": self.characters,
            "raw_text": self.raw_text,
        }


@dataclass
class ImportResult:
    """导入结果"""
    success: bool = False
    format: str = ""
    scenes: List[ImportedScene] = field(default_factory=list)
    characters: List[str] = field(default_factory=list)
    raw_text: str = ""
    error: str = ""
    warnings: List[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "success": self.success,
            "format": self.format,
            "scenes": [s.to_dict() for s in self.scenes],
            "characters": self.characters,
            "scene_count": len(self.scenes),
            "character_count": len(self.characters),
            "error": self.error,
            "warnings": self.warnings,
        }


class ScriptImporter:
    """多格式剧本导入器"""

    # 场景标题正则（支持多种格式）
    SCENE_HEADERS = [
        # 标准剧本格式：INT. 教室 - 日
        re.compile(r'^(INT\.|EXT\.|INT/EXT\.)\s+(.+?)\s*[-–—]\s*(.+)$', re.IGNORECASE),
        # 中文格式：场景1 教室 日
        re.compile(r'^场景\s*(\d+)\s*[：:]\s*(.+?)(?:\s+[日天夜晚])?$'),
        # 数字格式：1. 教室
        re.compile(r'^(\d+)[\.、]\s*(.+)$'),
        # 第N场
        re.compile(r'^第\s*(\d+)\s*场\s*[：:]?\s*(.*)$'),
    ]

    # 对话格式：角色名：台词
    DIALOGUE_PATTERN = re.compile(r'^([^\s：:]{1,20})[：:]\s*(.+)$')

    def import_file(self, file_path: str) -> ImportResult:
        """从文件导入剧本"""
        path = Path(file_path)
        if not path.exists():
            return ImportResult(success=False, error=f"文件不存在: {file_path}")

        ext = path.suffix.lower()
        try:
            if ext == ".txt":
                text = path.read_text(encoding="utf-8", errors="replace")
                return self.parse_text(text, "txt")
            elif ext == ".md":
                text = path.read_text(encoding="utf-8", errors="replace")
                return self.parse_text(text, "markdown")
            elif ext == ".docx":
                text = self._read_docx(path)
                return self.parse_text(text, "docx")
            elif ext == ".pdf":
                text = self._read_pdf(path)
                return self.parse_text(text, "pdf")
            else:
                return ImportResult(success=False, error=f"不支持的格式: {ext}")
        except Exception as e:
            logger.error(f"剧本导入失败: {e}", exc_info=True)
            return ImportResult(success=False, error=str(e))

    def import_text(self, text: str) -> ImportResult:
        """从文本导入"""
        return self.parse_text(text, "text")

    def parse_text(self, text: str, fmt: str = "text") -> ImportResult:
        """解析剧本文本为场景列表"""
        result = ImportResult(success=True, format=fmt, raw_text=text)
        if not text or not text.strip():
            result.success = False
            result.error = "文本为空"
            return result

        lines = text.split('\n')
        scenes: List[ImportedScene] = []
        current_scene: Optional[ImportedScene] = None
        all_characters = set()

        for line in lines:
            line = line.strip()
            if not line:
                continue

            # 检测场景标题
            scene_match = self._match_scene_header(line)
            if scene_match:
                # 保存上一个场景
                if current_scene:
                    scenes.append(current_scene)
                current_scene = ImportedScene(
                    scene_number=len(scenes) + 1,
                    title=scene_match.get("title", ""),
                    location=scene_match.get("location", ""),
                    time_of_day=scene_match.get("time_of_day", ""),
                )
                continue

            # 如果还没有场景，创建一个默认场景
            if current_scene is None:
                current_scene = ImportedScene(scene_number=1, title="场景1")

            # 检测对话
            dialogue_match = self.DIALOGUE_PATTERN.match(line)
            if dialogue_match and len(dialogue_match.group(1)) <= 10:
                char_name = dialogue_match.group(1).strip()
                dialogue = dialogue_match.group(2).strip()
                if current_scene.dialogue:
                    current_scene.dialogue += f"\n{char_name}：{dialogue}"
                else:
                    current_scene.dialogue = f"{char_name}：{dialogue}"
                all_characters.add(char_name)
                if char_name not in current_scene.characters:
                    current_scene.characters.append(char_name)
            else:
                # 描述/动作
                if current_scene.description:
                    current_scene.description += f" {line}"
                else:
                    current_scene.description = line

            current_scene.raw_text += line + "\n"

        # 保存最后一个场景
        if current_scene:
            scenes.append(current_scene)

        result.scenes = scenes
        result.characters = sorted(all_characters)

        if not scenes:
            result.warnings.append("未检测到明确的场景分隔，将全文作为单个场景")

        return result

    def _match_scene_header(self, line: str) -> Optional[Dict[str, str]]:
        """匹配场景标题"""
        for pattern in self.SCENE_HEADERS:
            m = pattern.match(line)
            if m:
                groups = m.groups()
                if len(groups) >= 3:
                    return {
                        "title": f"{groups[0]} {groups[1]}",
                        "location": groups[1],
                        "time_of_day": groups[2],
                    }
                elif len(groups) == 2:
                    return {
                        "title": groups[1],
                        "location": groups[1],
                    }
        return None

    def _read_docx(self, path: Path) -> str:
        """读取docx文件"""
        try:
            from docx import Document
            doc = Document(str(path))
            return "\n".join(p.text for p in doc.paragraphs)
        except ImportError:
            # 尝试用zipfile读取xml
            import zipfile
            import xml.etree.ElementTree as ET
            with zipfile.ZipFile(path) as z:
                xml_content = z.read("word/document.xml")
            root = ET.fromstring(xml_content)
            ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
            texts = []
            for p in root.iter("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}p"):
                para_text = "".join(t.text or "" for t in p.iter("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}t"))
                texts.append(para_text)
            return "\n".join(texts)

    def _read_pdf(self, path: Path) -> str:
        """读取pdf文件"""
        try:
            import PyPDF2
            with open(path, "rb") as f:
                reader = PyPDF2.PdfReader(f)
                return "\n".join(page.extract_text() or "" for page in reader.pages)
        except ImportError:
            try:
                import pdfplumber
                with pdfplumber.open(str(path)) as pdf:
                    return "\n".join(page.extract_text() or "" for page in pdf.pages)
            except ImportError:
                raise RuntimeError("需要安装python-docx或PyPDF2/pdfplumber来读取docx/pdf文件")


# 全局单例
_importer: Optional[ScriptImporter] = None

def get_script_importer() -> ScriptImporter:
    global _importer
    if _importer is None:
        _importer = ScriptImporter()
    return _importer
