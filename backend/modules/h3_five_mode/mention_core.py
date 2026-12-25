# -*- coding: utf-8 -*-
"""
柚绘 - H3语义化@素材引用核心
纯逻辑模块：不依赖 ComfyUI、torch 或项目内部基础设施，可独立单元测试。

将用户输入中的 @主角身份、@场景环境 等语义化引用
编译为 H3 标准标签 <Picture 1>、<Video 1>、<Audio 1>。

参考 LtoJ manga_studio_nodes/mention_core.py 设计。
"""

import logging
import re
from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import Dict, List, Mapping, Optional, Pattern, Tuple

logger = logging.getLogger(__name__)


# ============================================================
# 语义化角色定义（9种图片 + 3种视频 + 3种音频）
# ============================================================

IMAGE_ROLES: Tuple[str, ...] = (
    "主角身份",
    "配角/对手",
    "场景环境",
    "服装造型",
    "关键道具",
    "表情状态",
    "画风材质",
    "光影色调",
    "分镜图/N宫格",
)

VIDEO_ROLES: Tuple[str, ...] = (
    "动作与节奏",
    "运镜与剪辑",
    "人物动作",
)

AUDIO_ROLES: Tuple[str, ...] = (
    "主角声线",
    "配角/对手声线",
    "旁白/第三角色声线",
)

# 角色别名（用户可能输入的变体 -> 标准角色名）
ROLE_ALIASES: Dict[str, str] = {
    # 图片角色别名
    "主角": "主角身份",
    "主角图": "主角身份",
    "人物": "主角身份",
    "角色": "主角身份",
    "配角": "配角/对手",
    "对手": "配角/对手",
    "反派": "配角/对手",
    "场景": "场景环境",
    "背景": "场景环境",
    "环境": "场景环境",
    "服装": "服装造型",
    "造型": "服装造型",
    "穿搭": "服装造型",
    "道具": "关键道具",
    "物品": "关键道具",
    "表情": "表情状态",
    "情绪": "表情状态",
    "画风": "画风材质",
    "风格": "画风材质",
    "材质": "画风材质",
    "光影": "光影色调",
    "色调": "光影色调",
    "灯光": "光影色调",
    "分镜": "分镜图/N宫格",
    "N宫格": "分镜图/N宫格",
    "九宫格": "分镜图/N宫格",
    # 视频角色别名
    "动作": "动作与节奏",
    "节奏": "动作与节奏",
    "运镜": "运镜与剪辑",
    "剪辑": "运镜与剪辑",
    "人物动作": "人物动作",
    # 音频角色别名
    "主角声音": "主角声线",
    "主角音": "主角声线",
    "配音": "主角声线",
    "配角声音": "配角/对手声线",
    "旁白": "旁白/第三角色声线",
    "解说": "旁白/第三角色声线",
}

# H3标签模式
REFERENCE_TOKEN_PATTERN: Pattern[str] = re.compile(r"<(?:Picture|Video|Audio)\s+\d+>")

# @引用字符模式（中文、英文、数字、点、横杠）
_MENTION_CHARACTER: Pattern[str] = re.compile(r"[\w\u3400-\u9fff.\-／/]", re.UNICODE)


# ============================================================
# 数据结构
# ============================================================

@dataclass(frozen=True)
class MentionIssue:
    """未解析的@引用问题"""
    raw: str
    start: int
    end: int
    suggestion: str = ""

    def render(self) -> str:
        location = f"字符{self.start + 1}-{max(self.start + 1, self.end)}"
        if self.suggestion:
            return f"{self.raw}（{location}，可能已改名为{self.suggestion}）"
        return f"{self.raw}（{location}）"


class MentionResolutionError(ValueError):
    """未解析引用错误，带机器可读的位置信息"""

    def __init__(self, message: str, issues: Tuple[MentionIssue, ...]):
        super().__init__(message)
        self.issues = issues


@dataclass(frozen=True)
class MentionCompileResult:
    """@引用编译结果"""
    text: str                      # 编译后的文本（@角色 -> <Picture N>）
    used_aliases: Tuple[str, ...]  # 使用的别名列表
    used_roles: Tuple[str, ...]    # 使用的标准角色列表
    reference_map: Dict[str, str]  # 别名 -> H3标签 的映射


# ============================================================
# 核心函数
# ============================================================

def build_reference_map(
    image_refs: Optional[List[dict]] = None,
    video_refs: Optional[List[dict]] = None,
    audio_refs: Optional[List[dict]] = None,
) -> Dict[str, str]:
    """
    根据已连接的参考素材构建 @别名 -> H3标签 的映射。

    参数:
        image_refs: 图片参考列表，每项为 {"role": "主角身份", "index": 1}
                    或 {"role": "主角身份", "path": "xxx.jpg"}
        video_refs: 视频参考列表，格式同上
        audio_refs: 音频参考列表，格式同上

    返回:
        别名到H3标签的映射，如 {"@主角身份": "<Picture 1>", "@场景环境": "<Picture 2>"}
    """
    alias_map: Dict[str, str] = {}

    def _add_refs(refs: Optional[List[dict]], media_type: str, roles: Tuple[str, ...]):
        if not refs:
            return
        for idx, ref in enumerate(refs, 1):
            role = ref.get("role", "") if isinstance(ref, dict) else str(ref)
            if not role:
                continue
            # 标准化角色名
            standard_role = ROLE_ALIASES.get(role, role)
            if standard_role not in roles:
                logger.warning(f"未知的{media_type}角色: {role}，跳过")
                continue
            token = f"<{media_type} {idx}>"
            # 标准角色名作为别名
            alias_map[f"@{standard_role}"] = token
            # 原始角色名也作为别名（如果不同）
            if role != standard_role:
                alias_map[f"@{role}"] = token
            # 注册 ROLE_ALIASES 中所有映射到该标准角色的别名
            for alias_name, mapped_role in ROLE_ALIASES.items():
                if mapped_role == standard_role:
                    alias_key = f"@{alias_name}"
                    if alias_key not in alias_map:
                        alias_map[alias_key] = token

    _add_refs(image_refs, "Picture", IMAGE_ROLES)
    _add_refs(video_refs, "Video", VIDEO_ROLES)
    _add_refs(audio_refs, "Audio", AUDIO_ROLES)

    return alias_map


def _normalise_aliases(
    alias_to_token: Mapping[str, str],
    token_pattern: Pattern[str],
    noun: str,
) -> Dict[str, str]:
    """校验并标准化别名映射"""
    normalised: Dict[str, str] = {}
    for raw_alias, raw_token in alias_to_token.items():
        alias = str(raw_alias or "").strip()
        token = str(raw_token or "").strip()
        if not alias.startswith("@") or len(alias) < 2:
            raise ValueError(f"{noun}别名必须以@开头：{alias}")
        if not token_pattern.fullmatch(token):
            raise ValueError(f"{noun}别名目标不是有效H3标签：{token}")
        normalised[alias] = token
    return normalised


def _raw_unknown_mention(text: str, start: int) -> Tuple[str, int]:
    """提取未知@引用的原始文本"""
    end = start + 1
    while end < len(text) and _MENTION_CHARACTER.fullmatch(text[end]):
        end += 1
    return text[start:end], end


def _best_suggestion(raw: str, aliases: Tuple[str, ...]) -> Tuple[str, float]:
    """模糊匹配最相似的别名"""
    best_alias = ""
    best_score = 0.0
    for alias in aliases:
        candidate = raw[: len(alias)]
        score = SequenceMatcher(None, candidate.casefold(), alias.casefold()).ratio()
        if score > best_score:
            best_alias = alias
            best_score = score
    return best_alias, best_score


def compile_connected_mentions(
    text: str,
    alias_to_token: Mapping[str, str],
    *,
    token_pattern: Pattern[str] = REFERENCE_TOKEN_PATTERN,
    noun: str = "素材",
    unavailable_message: str = "以下@素材没有连接或已经被禁止，亦可能已改名",
) -> Tuple[str, Tuple[str, ...]]:
    """
    编译@引用：扫描文本中的每个@，只消费已知别名。

    参数:
        text: 原始文本
        alias_to_token: 别名 -> H3标签 的映射
        token_pattern: H3标签正则模式
        noun: 素材类型名称（用于错误信息）
        unavailable_message: 未找到时的错误前缀

    返回:
        (编译后的文本, 使用的别名列表)

    抛出:
        MentionResolutionError: 存在未解析的@引用时
    """
    source = str(text or "")
    aliases = _normalise_aliases(alias_to_token, token_pattern, noun)
    ordered = tuple(sorted(aliases, key=len, reverse=True))
    used: List[str] = []
    issues: List[MentionIssue] = []
    output: List[str] = []
    cursor = 0

    while cursor < len(source):
        if source[cursor] != "@":
            output.append(source[cursor])
            cursor += 1
            continue

        matched = next((alias for alias in ordered if source.startswith(alias, cursor)), "")
        if matched:
            output.append(aliases[matched])
            if matched not in used:
                used.append(matched)
            cursor += len(matched)
            continue

        raw, end = _raw_unknown_mention(source, cursor)
        nearest_alias, similarity = _best_suggestion(raw, ordered)
        suggestion = nearest_alias if similarity >= 0.58 else ""
        issue_end = min(end, cursor + len(nearest_alias)) if nearest_alias else end
        issue_raw = source[cursor:issue_end]
        issues.append(MentionIssue(issue_raw, cursor, issue_end, suggestion))
        output.append(source[cursor:end])
        cursor = end

    if issues:
        available = "、".join(ordered) or "无"
        details = "、".join(issue.render() for issue in issues)
        raise MentionResolutionError(
            f"{unavailable_message}：{details}。当前可用：{available}",
            tuple(issues),
        )

    return "".join(output), tuple(used)


def compile_mentions_safe(
    text: str,
    alias_to_token: Mapping[str, str],
    **kwargs,
) -> MentionCompileResult:
    """
    安全编译@引用，不抛异常，返回编译结果。

    与 compile_connected_mentions 的区别：
    - 未解析的@引用保留原文，不抛异常
    - 返回完整的 MentionCompileResult 结构

    参数:
        text: 原始文本
        alias_to_token: 别名 -> H3标签 的映射
        **kwargs: 传递给 compile_connected_mentions 的额外参数

    返回:
        MentionCompileResult
    """
    source = str(text or "")
    aliases = _normalise_aliases(
        alias_to_token,
        kwargs.get("token_pattern", REFERENCE_TOKEN_PATTERN),
        kwargs.get("noun", "素材"),
    )
    ordered = tuple(sorted(aliases, key=len, reverse=True))
    used: List[str] = []
    output: List[str] = []
    cursor = 0

    while cursor < len(source):
        if source[cursor] != "@":
            output.append(source[cursor])
            cursor += 1
            continue

        matched = next((alias for alias in ordered if source.startswith(alias, cursor)), "")
        if matched:
            output.append(aliases[matched])
            if matched not in used:
                used.append(matched)
            cursor += len(matched)
            continue

        # 未匹配的@引用：保留原文
        raw, end = _raw_unknown_mention(source, cursor)
        output.append(source[cursor:end])
        cursor = end

    compiled_text = "".join(output)

    # 计算使用的标准角色
    used_roles = []
    for alias in used:
        role_name = alias.lstrip("@")
        standard = ROLE_ALIASES.get(role_name, role_name)
        if standard not in used_roles:
            used_roles.append(standard)

    return MentionCompileResult(
        text=compiled_text,
        used_aliases=tuple(used),
        used_roles=tuple(used_roles),
        reference_map=dict(aliases),
    )


def list_available_roles(media_type: str = "all") -> List[dict]:
    """
    列出可用的语义化角色。

    参数:
        media_type: "image" / "video" / "audio" / "all"

    返回:
        角色列表，每项为 {"role": "主角身份", "aliases": ["主角", "主角图", ...]}
    """
    result = []

    def _roles(roles: Tuple[str, ...], mtype: str):
        for role in roles:
            aliases = [k for k, v in ROLE_ALIASES.items() if v == role]
            result.append({
                "role": role,
                "media_type": mtype,
                "aliases": aliases,
                "example": f"@{role}",
            })

    if media_type in ("image", "all"):
        _roles(IMAGE_ROLES, "image")
    if media_type in ("video", "all"):
        _roles(VIDEO_ROLES, "video")
    if media_type in ("audio", "all"):
        _roles(AUDIO_ROLES, "audio")

    return result


def validate_mentions(
    text: str,
    alias_to_token: Mapping[str, str],
) -> Tuple[bool, List[str]]:
    """
    验证文本中的@引用是否都能解析。

    返回:
        (是否全部有效, 警告/错误列表)
    """
    warnings = []
    try:
        compile_connected_mentions(text, alias_to_token)
        return True, []
    except MentionResolutionError as e:
        for issue in e.issues:
            if issue.suggestion:
                warnings.append(f"未解析的引用 {issue.raw}，是否想输入 {issue.suggestion}？")
            else:
                warnings.append(f"未解析的引用 {issue.raw}")
        return False, warnings
