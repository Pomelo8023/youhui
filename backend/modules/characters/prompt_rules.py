# -*- coding: utf-8 -*-
"""
柚绘 - 提示词规则集
借鉴ArcReel prompt_rules/ + comfyui-auto-drama console/rules/
可复用的提示词规则：角色外观规则、节奏规则、H3润色规则。
"""
from __future__ import annotations
import re
import logging
from typing import List, Dict, Optional, Any, Tuple
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)


@dataclass
class PromptRuleResult:
    """规则应用结果"""
    original_prompt: str
    optimized_prompt: str
    rules_applied: List[str] = field(default_factory=list)
    issues_found: List[str] = field(default_factory=list)
    suggestions: List[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "original_prompt": self.original_prompt,
            "optimized_prompt": self.optimized_prompt,
            "rules_applied": self.rules_applied,
            "issues_found": self.issues_found,
            "suggestions": self.suggestions,
        }


class PromptRules:
    """提示词规则集"""

    # 常见的模糊词汇（需要具体化）
    VAGUE_WORDS = {
        "一些": "具体数量的",
        "很多": "大量",
        "一点": "少量",
        "非常": "极",
        "比较": "略",
        "好像": "仿佛",
        "可能": "似乎",
        "东西": "物品",
        "样子": "模样",
    }

    # 摄影机运动术语
    CAMERA_MOVEMENTS = [
        "推镜头", "拉镜头", "摇镜头", "移镜头", "跟镜头",
        "升降镜头", "旋转镜头", "环绕镜头", "固定镜头", "手持镜头",
        "zoom in", "zoom out", "pan", "tilt", "dolly", "tracking",
    ]

    # 光照术语
    LIGHTING_TERMS = [
        "自然光", "侧光", "逆光", "顶光", "底光", "轮廓光",
        "柔光", "硬光", "黄金时刻", "蓝调时刻", "霓虹光",
    ]

    def apply_character_appearance_rule(
        self,
        prompt: str,
        character_name: str = "",
        appearance: str = "",
    ) -> PromptRuleResult:
        """
        角色外观规则：确保角色外观描述精确、可复现。
        借鉴ArcReel prompt_rules/asset_appearance.py
        """
        result = PromptRuleResult(original_prompt=prompt, optimized_prompt=prompt)

        # 检查是否有角色名但缺少外观描述
        if character_name and character_name in prompt:
            if not appearance:
                result.issues_found.append(f"角色「{character_name}」缺少外观描述")
                result.suggestions.append(f"建议为「{character_name}」添加详细外观描述（发型/服装/体型/特征）")
            else:
                # 注入外观描述
                if appearance not in prompt:
                    result.optimized_prompt = prompt.replace(
                        character_name,
                        f"{character_name}（{appearance}）",
                        1
                    )
                    result.rules_applied.append("character_appearance_injection")

        # 检查模糊词汇
        for vague, specific in self.VAGUE_WORDS.items():
            if vague in result.optimized_prompt:
                result.issues_found.append(f"使用了模糊词汇「{vague}」")
                result.suggestions.append(f"建议将「{vague}」替换为更具体的描述")

        return result

    def apply_pacing_rule(
        self,
        prompt: str,
        duration: int = 5,
    ) -> PromptRuleResult:
        """
        节奏规则：确保提示词与时长匹配。
        借鉴ArcReel prompt_rules/episode_pacing.py
        """
        result = PromptRuleResult(original_prompt=prompt, optimized_prompt=prompt)

        # 短时长不应有太多动作
        action_count = len(re.findall(r'[，。！？]', prompt))
        if duration <= 5 and action_count > 5:
            result.issues_found.append(f"5秒内描述了{action_count}个动作/场景，可能过于密集")
            result.suggestions.append("短镜头建议聚焦1-2个核心动作")

        # 长时长应有足够内容
        if duration >= 10 and len(prompt) < 50:
            result.issues_found.append(f"10秒镜头提示词过短（{len(prompt)}字）")
            result.suggestions.append("长镜头建议添加更多细节描述和动作变化")

        # 检查是否有摄影机运动描述
        has_camera = any(m in prompt for m in self.CAMERA_MOVEMENTS)
        if not has_camera and duration >= 5:
            result.suggestions.append("建议添加摄影机运动描述（推/拉/摇/移/跟）")

        return result

    def apply_h3_polish_rule(self, prompt: str) -> PromptRuleResult:
        """
        H3润色规则：MiniMax H3提示词优化。
        借鉴comfyui-auto-drama console/rules/h3_polish.md
        """
        result = PromptRuleResult(original_prompt=prompt, optimized_prompt=prompt)
        optimized = prompt

        # 1. 确保有主体描述
        if not re.search(r'[一个一位一名]', optimized) and not re.search(r'[\u4e00-\u9fa5]{2,4}(站|坐|走|跑|看)', optimized):
            result.suggestions.append("建议明确主体（一个/一位+角色描述）")

        # 2. 确保有环境/场景描述
        has_env = any(w in optimized for w in ["在", "背景", "场景", "环境", "房间", "街道", "森林", "城市"])
        if not has_env:
            result.suggestions.append("建议添加环境/场景描述")

        # 3. 确保有光照描述
        has_light = any(w in optimized for w in self.LIGHTING_TERMS + ["光", "灯", "阳光", "月光"])
        if not has_light:
            result.suggestions.append("建议添加光照描述（自然光/侧光/逆光等）")

        # 4. 确保有风格描述
        has_style = any(w in optimized for w in ["风格", "质感", "写实", "动漫", "电影", "cinematic", "anime"])
        if not has_style:
            result.suggestions.append("建议添加风格/质感描述")

        # 5. 负面提示词建议
        result.suggestions.append("建议添加负面提示词：低质量、模糊、变形、多余手指")

        result.rules_applied.append("h3_polish")
        return result

    def apply_all_rules(
        self,
        prompt: str,
        character_name: str = "",
        appearance: str = "",
        duration: int = 5,
    ) -> PromptRuleResult:
        """应用所有规则"""
        result = PromptRuleResult(original_prompt=prompt, optimized_prompt=prompt)

        # 角色外观规则
        char_result = self.apply_character_appearance_rule(prompt, character_name, appearance)
        result.optimized_prompt = char_result.optimized_prompt
        result.rules_applied.extend(char_result.rules_applied)
        result.issues_found.extend(char_result.issues_found)
        result.suggestions.extend(char_result.suggestions)

        # 节奏规则
        pacing_result = self.apply_pacing_rule(result.optimized_prompt, duration)
        result.issues_found.extend(pacing_result.issues_found)
        result.suggestions.extend(pacing_result.suggestions)

        # H3润色规则
        h3_result = self.apply_h3_polish_rule(result.optimized_prompt)
        result.rules_applied.extend(h3_result.rules_applied)
        result.issues_found.extend(h3_result.issues_found)
        result.suggestions.extend(h3_result.suggestions)

        # 去重
        result.issues_found = list(dict.fromkeys(result.issues_found))
        result.suggestions = list(dict.fromkeys(result.suggestions))
        result.rules_applied = list(dict.fromkeys(result.rules_applied))

        return result


# 全局单例
_rules: Optional[PromptRules] = None

def get_prompt_rules() -> PromptRules:
    global _rules
    if _rules is None:
        _rules = PromptRules()
    return _rules
