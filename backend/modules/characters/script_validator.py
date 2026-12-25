# -*- coding: utf-8 -*-
"""
柚绘 - 剧本结构验证器
借鉴ArcReel script_structure_validator.py
检查剧本是否有完整的场景/角色/对话结构，缺什么补什么。
"""
from __future__ import annotations
import re
import logging
from typing import List, Dict, Optional, Any, Tuple
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)


@dataclass
class StructureIssue:
    """结构问题"""
    level: str  # error / warning / info
    category: str  # scene / character / dialogue / pacing
    message: str
    suggestion: str = ""
    location: str = ""  # 位置描述

    def to_dict(self) -> dict:
        return {
            "level": self.level,
            "category": self.category,
            "message": self.message,
            "suggestion": self.suggestion,
            "location": self.location,
        }


@dataclass
class StructureValidationResult:
    """验证结果"""
    valid: bool = True
    issues: List[StructureIssue] = field(default_factory=list)
    stats: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "valid": self.valid,
            "issue_count": len(self.issues),
            "error_count": sum(1 for i in self.issues if i.level == "error"),
            "warning_count": sum(1 for i in self.issues if i.level == "warning"),
            "issues": [i.to_dict() for i in self.issues],
            "stats": self.stats,
        }


class ScriptStructureValidator:
    """剧本结构验证器"""

    def validate_shots(self, shots: List[Dict[str, Any]]) -> StructureValidationResult:
        """验证分镜列表的结构完整性"""
        result = StructureValidationResult()
        all_characters = set()
        scenes = set()
        empty_prompts = 0
        short_prompts = 0
        no_dialogue = 0
        no_characters = 0

        for i, shot in enumerate(shots):
            shot_num = i + 1
            prompt = (shot.get("prompt") or "").strip()
            dialogue = (shot.get("dialogue") or "").strip()
            char_ids = shot.get("characterIds") or []
            scene = shot.get("scene") or ""

            # 检查空提示词
            if not prompt:
                result.issues.append(StructureIssue(
                    level="error",
                    category="scene",
                    message=f"镜头{shot_num}没有画面描述",
                    suggestion="请填写该镜头的画面描述",
                    location=f"镜头{shot_num}",
                ))
                empty_prompts += 1
            elif len(prompt) < 10:
                result.issues.append(StructureIssue(
                    level="warning",
                    category="scene",
                    message=f"镜头{shot_num}画面描述过短（{len(prompt)}字）",
                    suggestion="建议添加更多细节，至少20字以上",
                    location=f"镜头{shot_num}",
                ))
                short_prompts += 1

            # 检查角色
            if not char_ids:
                no_characters += 1
            else:
                all_characters.update(char_ids)

            # 检查场景
            if scene:
                scenes.add(scene)

            # 检查对话（非必须，但连续无对话可能有问题）
            if not dialogue:
                no_dialogue += 1

        # 统计
        result.stats = {
            "total_shots": len(shots),
            "empty_prompts": empty_prompts,
            "short_prompts": short_prompts,
            "shots_without_characters": no_characters,
            "shots_without_dialogue": no_dialogue,
            "unique_characters": len(all_characters),
            "unique_scenes": len(scenes),
        }

        # 全局检查
        if len(shots) == 0:
            result.issues.append(StructureIssue(
                level="error",
                category="scene",
                message="没有分镜",
                suggestion="请添加至少一个分镜",
            ))

        if len(all_characters) == 0 and len(shots) > 0:
            result.issues.append(StructureIssue(
                level="warning",
                category="character",
                message="所有镜头都没有绑定角色",
                suggestion="建议为镜头绑定出场角色，以保证角色一致性",
            ))

        if no_dialogue == len(shots) and len(shots) > 2:
            result.issues.append(StructureIssue(
                level="info",
                category="dialogue",
                message="所有镜头都没有对话",
                suggestion="如果是短剧，建议添加对话内容",
            ))

        # 检查节奏（镜头时长分布）
        durations = [s.get("duration", 5) for s in shots]
        if durations:
            avg_duration = sum(durations) / len(durations)
            if avg_duration < 3:
                result.issues.append(StructureIssue(
                    level="warning",
                    category="pacing",
                    message=f"平均镜头时长过短（{avg_duration:.1f}秒）",
                    suggestion="短剧建议每镜3-8秒，过短可能导致节奏过快",
                ))
            elif avg_duration > 10:
                result.issues.append(StructureIssue(
                    level="warning",
                    category="pacing",
                    message=f"平均镜头时长过长（{avg_duration:.1f}秒）",
                    suggestion="单镜过长可能导致视觉疲劳，建议拆分",
                ))

        result.valid = all(i.level != "error" for i in result.issues)
        return result

    def validate_script_text(self, text: str) -> StructureValidationResult:
        """验证原始剧本文本"""
        result = StructureValidationResult()
        if not text or not text.strip():
            result.issues.append(StructureIssue(
                level="error",
                category="scene",
                message="剧本为空",
                suggestion="请输入剧本内容",
            ))
            result.valid = False
            return result

        lines = [l.strip() for l in text.split('\n') if l.strip()]
        stats = {
            "total_lines": len(lines),
            "total_chars": len(text),
        }

        # 检测场景标题
        scene_pattern = re.compile(r'^(INT\.|EXT\.|场景\d+|第\d+场|\d+[\.、])', re.IGNORECASE)
        scene_count = sum(1 for l in lines if scene_pattern.match(l))
        stats["scene_count"] = scene_count

        # 检测对话
        dialogue_pattern = re.compile(r'^[^\s：:]{1,10}[：:]')
        dialogue_count = sum(1 for l in lines if dialogue_pattern.match(l))
        stats["dialogue_count"] = dialogue_count

        if scene_count == 0:
            result.issues.append(StructureIssue(
                level="warning",
                category="scene",
                message="未检测到明确的场景分隔",
                suggestion="建议使用'INT. 地点 - 日'或'场景1：地点'格式分隔场景",
            ))

        if dialogue_count == 0:
            result.issues.append(StructureIssue(
                level="info",
                category="dialogue",
                message="未检测到对话",
                suggestion="如果有对话，使用'角色名：台词'格式",
            ))

        if len(text) < 100:
            result.issues.append(StructureIssue(
                level="warning",
                category="scene",
                message="剧本内容过短",
                suggestion="建议提供更详细的剧本内容",
            ))

        result.stats = stats
        result.valid = all(i.level != "error" for i in result.issues)
        return result


# 全局单例
_validator: Optional[ScriptStructureValidator] = None

def get_script_validator() -> ScriptStructureValidator:
    global _validator
    if _validator is None:
        _validator = ScriptStructureValidator()
    return _validator
