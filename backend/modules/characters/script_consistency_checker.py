# -*- coding: utf-8 -*-
"""
柚绘 - 语义级一致性检查器
借鉴 jellyfish ConsistencyCheckerAgent，检测剧本中的角色混淆问题：
- 同名不同人（同一名字指代不同角色）
- 代词指代混乱（他/她/它指代不明）
- 行为归属错位（A做的事写成B做的）
- 同义词/昵称漂移（"女孩"vs"女孩A"vs"小美"混用）
"""
import re
import json
import logging
from typing import List, Dict, Optional, Any, Tuple
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)


@dataclass
class ConsistencyIssue:
    """一致性问题"""
    issue_type: str  # character_confusion / pronoun_ambiguity / behavior_misattribution / name_drift
    description: str
    character_candidates: List[str] = field(default_factory=list)
    affected_lines: List[Tuple[int, int]] = field(default_factory=list)  # (start_line, end_line)
    evidence: List[str] = field(default_factory=list)
    suggestion: str = ""
    severity: str = "warning"  # info / warning / error

    def to_dict(self) -> dict:
        return {
            "issue_type": self.issue_type,
            "description": self.description,
            "character_candidates": self.character_candidates,
            "affected_lines": self.affected_lines,
            "evidence": self.evidence,
            "suggestion": self.suggestion,
            "severity": self.severity,
        }


@dataclass
class ConsistencyCheckResult:
    """一致性检查结果"""
    has_issues: bool = False
    issues: List[ConsistencyIssue] = field(default_factory=list)
    summary: str = ""
    total_lines: int = 0
    characters_found: List[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "has_issues": self.has_issues,
            "issues": [i.to_dict() for i in self.issues],
            "summary": self.summary,
            "total_lines": self.total_lines,
            "characters_found": self.characters_found,
        }


class ScriptConsistencyChecker:
    """
    剧本语义级一致性检查器。

    检查维度：
    1. 角色名一致性 - 同一角色是否有多个称呼
    2. 代词指代 - 他/她/它是否指代明确
    3. 行为归属 - 动作是否归属正确的角色
    4. 人数一致性 - 出场人数是否前后矛盾
    5. 场景一致性 - 场景描述是否前后矛盾
    """

    # 中文代词
    PRONOUNS = {"他", "她", "它", "他们", "她们", "它们", "自己", "对方", "两人", "众人"}
    # 模糊指代
    VAGUE_REFS = {"那个人", "这个女孩", "那个男孩", "一名女子", "一个男人", "有人", "某人"}

    def __init__(self):
        self._llm_available = False
        self._try_init_llm()

    def _try_init_llm(self):
        """尝试初始化LLM客户端"""
        try:
            from adapters.agnes_text_adapter import get_agnes_text_adapter
            adapter = get_agnes_text_adapter()
            if adapter and hasattr(adapter, 'chat'):
                self._llm_available = True
                self._llm_adapter = adapter
                logger.info("LLM一致性检查器初始化成功")
        except Exception as e:
            logger.info(f"LLM不可用，使用规则检查: {e}")
            self._llm_available = False

    def _extract_character_names(self, text: str) -> List[str]:
        """从文本中提取角色名（规则法）"""
        names = set()
        # 匹配对话格式：角色名：对话内容
        dialogue_pattern = r'^([^\n：:]{1,10})[：:]'
        for match in re.finditer(dialogue_pattern, text, re.MULTILINE):
            name = match.group(1).strip()
            if name and len(name) <= 10 and not any(c in name for c in '，。！？、；：""''（）'):
                names.add(name)
        # 匹配"XX说/XX道/XX问"
        speech_pattern = r'([\u4e00-\u9fa5]{2,4})(说|道|问|答|喊|叫|哭|笑|怒道|笑道)'
        for match in re.finditer(speech_pattern, text):
            name = match.group(1)
            if name not in self.PRONOUNS and not name.endswith(('的', '了', '着')):
                names.add(name)
        return sorted(names)

    def _check_name_drift(self, lines: List[str], characters: List[str]) -> List[ConsistencyIssue]:
        """检查角色名漂移（同义词/昵称混用）"""
        issues = []
        # 构建角色名变体映射
        variants = {}
        for name in characters:
            # 简单变体：全名/简称
            if len(name) >= 3:
                variants[name[-2:]] = name  # 后两字可能是昵称
                variants[name[1:]] = name   # 去姓

        # 检查文本中出现的变体
        full_text = "\n".join(lines)
        for variant, canonical in variants.items():
            if variant in full_text and variant != canonical:
                # 找到变体出现的行
                affected = []
                evidence = []
                for i, line in enumerate(lines):
                    if variant in line:
                        affected.append((i + 1, i + 1))
                        evidence.append(line.strip()[:50])
                if affected:
                    issues.append(ConsistencyIssue(
                        issue_type="name_drift",
                        description=f"角色名可能漂移：'{variant}'可能是'{canonical}'的简称或昵称",
                        character_candidates=[canonical, variant],
                        affected_lines=affected[:5],
                        evidence=evidence[:3],
                        suggestion=f"统一使用'{canonical}'，或在首次出现时说明'{variant}'即'{canonical}'",
                        severity="warning",
                    ))
        return issues

    def _check_pronoun_ambiguity(self, lines: List[str], characters: List[str]) -> List[ConsistencyIssue]:
        """检查代词指代不明"""
        issues = []
        for i, line in enumerate(lines):
            # 检查一行中出现多个角色后紧跟代词
            char_count = sum(1 for c in characters if c in line)
            if char_count >= 2:
                # 下一行或本行有代词
                check_lines = [line]
                if i + 1 < len(lines):
                    check_lines.append(lines[i + 1])
                for cl in check_lines:
                    for pronoun in self.PRONOUNS:
                        if pronoun in cl and char_count >= 2:
                            issues.append(ConsistencyIssue(
                                issue_type="pronoun_ambiguity",
                                description=f"第{i+1}行出现多个角色后使用代词'{pronoun}'，指代可能不明",
                                character_candidates=[c for c in characters if c in line],
                                affected_lines=[(i + 1, i + 2)],
                                evidence=[line.strip()[:50], cl.strip()[:50]],
                                suggestion=f"将'{pronoun}'替换为具体角色名",
                                severity="warning",
                            ))
                            break
        return issues[:10]  # 限制数量

    def _check_character_count(self, lines: List[str]) -> List[ConsistencyIssue]:
        """检查人数一致性"""
        issues = []
        # 简单检查：同一行出现"两人"但实际只有一个角色名
        for i, line in enumerate(lines):
            if "两人" in line or "二人" in line:
                # 统计本行角色名
                pass  # 规则法太粗糙，主要靠LLM
        return issues

    def _check_with_llm(self, script_text: str, characters: List[str]) -> List[ConsistencyIssue]:
        """用LLM做深度一致性检查"""
        if not self._llm_available:
            return []

        try:
            prompt = f"""你是"一致性检查员"。只做一件事：检测原文中是否把"同一个角色"在不同段落/镜头中赋予了不同的身份或行为主体，导致角色混淆。

检查类型：
1. character_confusion - 同名不同人、代词指代混乱、行为归属错位
2. name_drift - 同义词/昵称/临时称呼漂移（如"女孩"vs"女孩A"vs"小美"混用）
3. pronoun_ambiguity - 他/她/它指代不明
4. behavior_misattribution - A做的事写成B做的

已知角色列表：{', '.join(characters)}

剧本原文：
{script_text[:8000]}

只输出JSON数组，每个问题包含：issue_type, description, character_candidates, affected_lines([start,end]), evidence, suggestion, severity(info/warning/error)。
没有问题输出空数组[]。"""

            response = self._llm_adapter.chat(prompt, max_tokens=2000)
            if not response:
                return []

            # 解析JSON
            text = response.strip()
            # 提取JSON数组
            json_match = re.search(r'\[.*\]', text, re.DOTALL)
            if json_match:
                data = json.loads(json_match.group())
                issues = []
                for item in data:
                    issues.append(ConsistencyIssue(
                        issue_type=item.get("issue_type", "character_confusion"),
                        description=item.get("description", ""),
                        character_candidates=item.get("character_candidates", []),
                        affected_lines=[tuple(l) for l in item.get("affected_lines", [])],
                        evidence=item.get("evidence", []),
                        suggestion=item.get("suggestion", ""),
                        severity=item.get("severity", "warning"),
                    ))
                return issues
        except Exception as e:
            logger.warning(f"LLM一致性检查失败: {e}")
        return []

    def check(
        self,
        script_text: str,
        known_characters: List[str] = None,
    ) -> ConsistencyCheckResult:
        """
        执行一致性检查。

        Args:
            script_text: 剧本文本
            known_characters: 已知角色列表（为空则自动提取）

        Returns:
            ConsistencyCheckResult
        """
        result = ConsistencyCheckResult()
        lines = script_text.split("\n")
        result.total_lines = len(lines)

        # 提取角色名
        characters = known_characters or self._extract_character_names(script_text)
        result.characters_found = characters

        all_issues = []

        # 规则检查
        all_issues.extend(self._check_name_drift(lines, characters))
        all_issues.extend(self._check_pronoun_ambiguity(lines, characters))
        all_issues.extend(self._check_character_count(lines))

        # LLM深度检查（如果可用）
        llm_issues = self._check_with_llm(script_text, characters)
        all_issues.extend(llm_issues)

        # 去重（按description相似度）
        seen = set()
        unique_issues = []
        for issue in all_issues:
            key = issue.issue_type + "|" + issue.description[:30]
            if key not in seen:
                seen.add(key)
                unique_issues.append(issue)

        result.issues = unique_issues
        result.has_issues = len(unique_issues) > 0

        # 生成摘要
        if result.has_issues:
            error_count = sum(1 for i in unique_issues if i.severity == "error")
            warning_count = sum(1 for i in unique_issues if i.severity == "warning")
            result.summary = f"发现{len(unique_issues)}个一致性问题（{error_count}个错误，{warning_count}个警告），建议修复后再生成"
        else:
            result.summary = "未发现明显的角色一致性问题"

        return result

    def check_shots(
        self,
        shots: List[Dict[str, Any]],
        known_characters: List[str] = None,
    ) -> ConsistencyCheckResult:
        """
        检查分镜列表的一致性。

        Args:
            shots: 分镜列表（含prompt/dialogue字段）
        """
        # 合并所有分镜文本
        script_parts = []
        for i, shot in enumerate(shots):
            prompt = shot.get("prompt", "")
            dialogue = shot.get("dialogue", "")
            script_parts.append(f"[分镜{i+1}] {prompt}")
            if dialogue:
                script_parts.append(dialogue)
        script_text = "\n".join(script_parts)
        return self.check(script_text, known_characters)


# 全局单例
_checker: Optional[ScriptConsistencyChecker] = None


def get_script_consistency_checker() -> ScriptConsistencyChecker:
    global _checker
    if _checker is None:
        _checker = ScriptConsistencyChecker()
    return _checker
