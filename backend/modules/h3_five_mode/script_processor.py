# -*- coding: utf-8 -*-
"""
P0-4 + P1-1: 编剧链 + 四合一镜头分发器 + 导演管道

剧本拆解为分镜，每个镜头输出4路：H3提示词/场景调度/视频调度/音频调度。
导演管道统一打包多模态数据传输。
"""

import re
import json
import logging
from dataclasses import dataclass, field, asdict
from typing import List, Dict, Optional, Tuple, Any

logger = logging.getLogger(__name__)


# ============================================================
# 导演管道（多模态数据统一传输）
# ============================================================

@dataclass
class DirectorPipe:
    """导演管道：统一打包视频/音频/参考图/提示词"""
    pipe_id: str = ""
    h3_prompt: str = ""
    scene_instruction: str = ""
    video_dispatch: str = ""
    audio_dispatch: str = ""
    references: Dict[str, str] = field(default_factory=dict)  # 槽位->文件路径
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "DirectorPipe":
        return cls(**{k: v for k, v in data.items() if k in cls.__dataclass_fields__})


# ============================================================
# 镜头数据结构
# ============================================================

@dataclass
class Shot:
    """单个镜头"""
    shot_index: int
    raw_text: str = ""
    h3_prompt: str = ""
    scene_instruction: str = ""
    video_dispatch: str = ""
    audio_dispatch: str = ""
    slots: Dict[str, str] = field(default_factory=dict)  # 场景A/角色A/道具A -> 资产名
    duration: float = 5.0
    camera: str = ""
    resolution: str = ""


@dataclass
class ScriptParseResult:
    """剧本解析结果"""
    shots: List[Shot] = field(default_factory=list)
    raw_blocks: List[str] = field(default_factory=list)
    total_duration: float = 0.0


# ============================================================
# 剧本解析器
# ============================================================

# 镜头标记格式：[SHOT_START]...[SHOT_END]
SHOT_PATTERN = re.compile(r"\[SHOT_START\](.*?)\[SHOT_END\]", re.DOTALL)

# 四合一格式标记
SECTION_PATTERNS = {
    "h3_prompt": re.compile(r"(?:H3提示词|提示词|prompt)[:：]\s*(.*?)(?=\n(?:场景|视频|音频|$))", re.DOTALL | re.IGNORECASE),
    "scene": re.compile(r"(?:场景调度|场景|scene)[:：]\s*(.*?)(?=\n(?:H3|视频|音频|$))", re.DOTALL | re.IGNORECASE),
    "video": re.compile(r"(?:视频调度|视频|video)[:：]\s*(.*?)(?=\n(?:H3|场景|音频|$))", re.DOTALL | re.IGNORECASE),
    "audio": re.compile(r"(?:音频调度|音频|audio)[:：]\s*(.*?)(?=\n(?:H3|场景|视频|$))", re.DOTALL | re.IGNORECASE),
}

# 槽位映射：场景A~H / 角色A~H / 道具A~H
SLOT_PATTERN = re.compile(r"(场景|角色|道具)([A-H])[:：]\s*(.+?)(?=\n|$)")


def parse_script(script_text: str) -> ScriptParseResult:
    """
    解析剧本，支持两种格式：
    1. [SHOT_START]...[SHOT_END] 标记格式（LLM输出）
    2. 纯文本按空行分段
    """
    result = ScriptParseResult()

    # 尝试SHOT标记格式
    blocks = SHOT_PATTERN.findall(script_text or "")

    # 如果没有标记，按空行分段
    if not blocks:
        blocks = [b.strip() for b in re.split(r"\n\s*\n", script_text or "") if b.strip()]

    result.raw_blocks = blocks

    for i, block in enumerate(blocks):
        shot = Shot(shot_index=i, raw_text=block.strip())

        # 提取四合一
        for key, pattern in SECTION_PATTERNS.items():
            m = pattern.search(block)
            if m:
                text = m.group(1).strip()
                if key == "h3_prompt":
                    shot.h3_prompt = text
                elif key == "scene":
                    shot.scene_instruction = text
                elif key == "video":
                    shot.video_dispatch = text
                elif key == "audio":
                    shot.audio_dispatch = text

        # 提取槽位映射
        for m in SLOT_PATTERN.finditer(block):
            slot_type, slot_letter, asset_name = m.groups()
            shot.slots[f"{slot_type}{slot_letter}"] = asset_name.strip()

        # 如果没有提取到H3提示词，用整块文本
        if not shot.h3_prompt:
            shot.h3_prompt = block.strip()

        result.shots.append(shot)
        result.total_duration += shot.duration

    return result


def format_shot_output(shot: Shot) -> Tuple[str, str, str, str]:
    """输出四路调度（兼容JZL格式）"""
    return (
        shot.h3_prompt,
        shot.scene_instruction or json.dumps({"slots": list(shot.slots.keys())}, ensure_ascii=False),
        shot.video_dispatch,
        shot.audio_dispatch,
    )


def build_director_pipe(shot: Shot, references: Optional[Dict[str, str]] = None) -> DirectorPipe:
    """从镜头构建导演管道"""
    return DirectorPipe(
        pipe_id=f"shot_{shot.shot_index}",
        h3_prompt=shot.h3_prompt,
        scene_instruction=shot.scene_instruction,
        video_dispatch=shot.video_dispatch,
        audio_dispatch=shot.audio_dispatch,
        references=references or {},
        metadata={"shot_index": shot.shot_index, "duration": shot.duration, "slots": shot.slots},
    )


# ============================================================
# 编剧链（LLM prompt构建）
# ============================================================

def build_script_processor_prompt(
    story: str,
    style: str = "cinematic",
    shot_count: int = 5,
    duration_per_shot: float = 5.0,
) -> str:
    """
    构建发给LLM的剧本拆解请求。
    返回LLM的user_prompt，项目有LLM客户端时调用。
    """
    return f"""你是一个专业的短剧编剧和分镜导演。请将以下故事拆解为{shot_count}个镜头。

故事：
{story}

要求：
1. 每个镜头用 [SHOT_START] 和 [SHOT_END] 包裹
2. 每个镜头内包含四部分：
   - H3提示词：详细的画面描述（主体/动作/场景/光影/运镜），100-200字
   - 场景调度：使用的场景槽位（场景A/B/C...）
   - 视频调度：分辨率/时长/帧率
   - 音频调度：对白/旁白/音效/音乐
3. 风格：{style}
4. 每个镜头约{duration_per_shot}秒
5. 保持角色和场景一致性

输出格式示例：
[SHOT_START]
H3提示词：一个穿着黑色风衣的女子站在雨夜的霓虹街道上，中景镜头，缓慢推镜...
场景调度：场景A=雨夜街道
视频调度：分辨率=832x480, 时长=5秒, 帧率=24fps
音频调度：对白=..., 音效=雨声, 音乐=紧张悬疑
[SHOT_END]"""


def rebuild_scene_fallback(shot_num: int) -> str:
    """LLM未输出场景调度时的兜底"""
    return json.dumps({"slots": [], "note": f"镜头{shot_num}未检测到场景调度，请手动补线"}, ensure_ascii=False)


# ============================================================
# 批量处理
# ============================================================

def parse_and_dispatch(script_text: str) -> List[Dict]:
    """解析剧本并输出所有镜头的四路调度"""
    result = parse_script(script_text)
    output = []
    for shot in result.shots:
        h3, scene, video, audio = format_shot_output(shot)
        output.append({
            "shot_index": shot.shot_index,
            "h3_prompt": h3,
            "scene_instruction": scene,
            "video_dispatch": video,
            "audio_dispatch": audio,
            "slots": shot.slots,
            "duration": shot.duration,
        })
    return output
