# -*- coding: utf-8 -*-
"""
纯逻辑模块：不依赖 ComfyUI、torch 或项目内部基础设施，可独立单元测试。
柚绘 - H3提示词编译器
融合Pomelo-H3-Pro的h3_five_mode_core.py核心逻辑
将中文导演输入编译为H3标准提示词格式
"""

import logging
logger = logging.getLogger(__name__)
import re
from typing import Optional, Dict, Any, List, Tuple
from .camera_mapping import (
    map_camera_movement,
    map_shot_size,
    map_camera_speed,
    map_camera_angle,
)


class H3PromptCompiler:
    """H3提示词编译器"""

    def __init__(self):
        self.dialogue_pattern = re.compile(r"(?:台词|说)\s*[:：]\s*(?P<line>[^\r\n]+)")
        self.narration_pattern = re.compile(r"(?:旁白|画外音|解说)\s*[:：]\s*(?P<line>[^\r\n]+)")
        self.mention_pattern = re.compile(r"@[\w\u4e00-\u9fff.-]+")
        self.reference_token_pattern = re.compile(r"<(?:Picture|Video|Audio)\s+\d+>")

    def compile(
        self,
        prompt: str,
        mode: str = "T2VA",
        input_mode: str = "standard",
        camera_movement: str = "",
        shot_size: str = "",
        camera_speed: str = "",
        camera_angle: str = "",
        dialogue: str = "",
        narration: str = "",
        duration: float = 5.0,
        ref_images: Optional[List[str]] = None,
    ) -> Tuple[str, Dict[str, Any]]:
        """
        编译提示词

        返回: (编译后的提示词, 元数据)
        """
        metadata = {
            "mode": mode,
            "input_mode": input_mode,
            "original_prompt": prompt,
            "compiled_prompt": "",
            "warnings": [],
            "shot_count": 1,
        }

        # 高级直通模式：直接使用用户输入
        if input_mode == "passthrough":
            metadata["compiled_prompt"] = prompt
            return prompt, metadata

        # 时间轴分镜模式：多镜头时间轴编译
        if input_mode == "timeline":
            timeline_prompt, timeline_meta = self._compile_timeline(
                prompt=prompt,
                duration=duration,
                camera_movement=camera_movement,
                shot_size=shot_size,
                dialogue=dialogue,
                narration=narration,
            )
            metadata.update(timeline_meta)
            metadata["compiled_prompt"] = timeline_prompt
            return timeline_prompt, metadata

        # 标准导演模式：结构化编译
        compiled_parts = []

        # 1. 主体描述
        if prompt:
            compiled_parts.append(self._clean_text(prompt))

        # 2. 景别
        if shot_size and shot_size != "未指定":
            mapped_shot = map_shot_size(shot_size)
            compiled_parts.append(f"景别：{shot_size}（{mapped_shot}）")

        # 3. 运镜
        if camera_movement and camera_movement != "无":
            mapped_camera = map_camera_movement(camera_movement)
            speed_part = ""
            if camera_speed:
                mapped_speed = map_camera_speed(camera_speed)
                speed_part = f"，速度：{camera_speed}（{mapped_speed}）"
            compiled_parts.append(f"运镜：{camera_movement}（{mapped_camera}）{speed_part}")

        # 4. 视角
        if camera_angle and camera_angle != "未指定":
            mapped_angle = map_camera_angle(camera_angle)
            compiled_parts.append(f"视角：{camera_angle}（{mapped_angle}）")

        # 5. 台词
        if dialogue:
            compiled_dialogue = self._compile_dialogue(dialogue)
            compiled_parts.append(compiled_dialogue)

        # 6. 旁白
        if narration:
            compiled_narration = self._compile_narration(narration)
            compiled_parts.append(compiled_narration)

        # 7. 时长
        compiled_parts.append(f"时长：{duration}秒")

        # 8. 参考图（Ref2VA模式）
        if mode == "Ref2VA" and ref_images:
            for i, ref_img in enumerate(ref_images, 1):
                compiled_parts.append(f"参考图{i}：<Picture {i}>")

        # 组合提示词
        compiled_prompt = "\n".join(compiled_parts)
        metadata["compiled_prompt"] = compiled_prompt

        return compiled_prompt, metadata

    def _compile_timeline(
        self,
        prompt: str,
        duration: float = 5.0,
        camera_movement: str = "",
        shot_size: str = "",
        dialogue: str = "",
        narration: str = "",
    ):
        """
        编译时间轴分镜模式。

        支持两种输入格式：
        1. 多行格式（每行一个镜头，可选时间前缀）：
           00:00 镜头1描述
           00:03 镜头2描述
        2. 分隔符格式（用 --- 分隔镜头）：
           镜头1描述
           ---
           镜头2描述

        输出H3标准格式：
           [Shot 1] At 00:00.000，镜头1描述
           [Shot 2] At 00:03.000，镜头2描述
        """
        metadata = {"shot_count": 0, "shots": []}
        text = self._clean_text(prompt)
        if not text:
            return "", metadata

        shots = self._parse_timeline_shots(text, duration)
        metadata["shot_count"] = len(shots)
        metadata["shots"] = shots

        if not shots:
            return text, metadata

        compiled_lines = []
        for i, shot in enumerate(shots, 1):
            time_str = self._format_shot_time(shot.get("start", 0.0))
            desc = shot.get("description", "")
            extra = []
            if i == 1:
                if shot_size and shot_size != "未指定":
                    extra.append(f"景别：{shot_size}")
                if camera_movement and camera_movement != "无":
                    extra.append(f"运镜：{camera_movement}")
            extra_str = f"，{'，'.join(extra)}" if extra else ""
            compiled_lines.append(f"[Shot {i}] At {time_str}，{desc}{extra_str}")

        if dialogue:
            compiled_lines.append(self._compile_dialogue(dialogue))
        if narration:
            compiled_lines.append(self._compile_narration(narration))

        return "\n".join(compiled_lines), metadata

    def _parse_timeline_shots(self, text: str, total_duration: float):
        """解析时间轴文本为镜头列表"""
        shots = []

        # 方式1: 用 --- 分隔
        if "---" in text:
            parts = [p.strip() for p in text.split("---") if p.strip()]
            per_shot = total_duration / max(len(parts), 1)
            for i, part in enumerate(parts):
                shots.append({
                    "index": i + 1,
                    "start": round(i * per_shot, 2),
                    "description": part,
                })
            return shots

        # 方式2: 逐行解析，支持时间前缀
        # 时间前缀格式: MM:SS / MM:SS.mmm / Ns / N秒，后接空格或冒号分隔描述
        lines = [line.strip() for line in text.split("\n") if line.strip()]
        # 匹配行首的时间前缀，后面跟空格/冒号/逗号/横杠
        time_pattern = re.compile(
            r"^(?:(\d{1,2}):(\d{2})(?:\.(\d{1,3}))?|(\d+(?:\.\d+)?)\s*(?:s|秒)?)\s*[：:,，\-\s]+\s*(.+)$"
        )

        current_time = 0.0
        for line in lines:
            match = time_pattern.match(line)
            if match:
                if match.group(1):  # MM:SS 格式
                    minutes = int(match.group(1))
                    seconds = int(match.group(2))
                    millis = int(match.group(3) or 0)
                    start = minutes * 60 + seconds + millis / 1000.0
                else:  # 秒数格式
                    start = float(match.group(4))
                description = match.group(5).strip()
                current_time = start
            else:
                start = current_time
                description = line

            if description:
                shots.append({
                    "index": len(shots) + 1,
                    "start": round(start, 2),
                    "description": description,
                })

        return shots

    def _format_shot_time(self, seconds: float) -> str:
        """格式化镜头时间为 MM:SS.mmm"""
        millis = max(0, round(float(seconds) * 1000))
        minutes, remainder = divmod(millis, 60_000)
        whole_seconds, ms = divmod(remainder, 1000)
        return f"{minutes:02d}:{whole_seconds:02d}.{ms:03d}"

    def _clean_text(self, text: str) -> str:
        """清理文本"""
        return str(text or "").strip()

    def _compile_dialogue(self, dialogue: str) -> str:
        """编译台词"""
        text = self._clean_text(dialogue)
        # 去除引号
        quote_pairs = (("“", "”"), ("「", "」"), ("『", "』"), ('"', '"'))
        for left, right in quote_pairs:
            if len(text) >= 2 and text.startswith(left) and text.endswith(right):
                text = text[len(left):-len(right)].strip()
                break

        # 检测语言
        language = self._detect_language(text)

        # 添加标点
        if text and text[-1] not in "。！？!?.":
            text += "。" if language == "Chinese" else "."

        return f"台词：<d>[{language}]{text}</d>"

    def _compile_narration(self, narration: str) -> str:
        """编译旁白"""
        text = self._clean_text(narration)
        language = self._detect_language(text)

        # 添加标点
        if text and text[-1] not in "。！？!?.":
            text += "。" if language == "Chinese" else "."

        return (
            f"旁白说，<d>[{language}]{text}</d>；"
            "画面中可见人物保持闭口，不做口型，声音来自画外。"
        )

    def _detect_language(self, text: str) -> str:
        """检测语言"""
        # 日文
        if re.search(r"[\u3040-\u30ff]", text):
            return "Japanese"
        # 韩文
        if re.search(r"[\uac00-\ud7af]", text):
            return "Korean"
        # 英文/中文判断
        latin = len(re.findall(r"[A-Za-z]", text))
        cjk = len(re.findall(r"[\u3400-\u9fff]", text))
        if latin >= 2 and latin > cjk:
            return "English"
        return "Chinese"

    def compile_mentions(
        self,
        text: str,
        alias_to_token: Dict[str, str],
    ) -> Tuple[str, List[str]]:
        """
        编译@提及

        返回: (编译后的文本, 使用的别名列表)
        """
        used_aliases = []
        result = text

        for alias, token in alias_to_token.items():
            if alias in result:
                result = result.replace(alias, token)
                used_aliases.append(alias)

        return result, used_aliases

    def validate_prompt(self, prompt: str, mode: str) -> Tuple[bool, List[str]]:
        """
        验证提示词

        返回: (是否有效, 警告列表)
        """
        warnings = []

        if not prompt or not prompt.strip():
            warnings.append("提示词为空")
            return False, warnings

        if len(prompt) > 2000:
            warnings.append(f"提示词过长（{len(prompt)}字符），建议不超过2000字符")

        # 模式特定验证
        if mode == "I2VA" and "<Picture 1>" not in prompt:
            warnings.append("I2VA模式建议包含首帧参考图")

        if mode == "FL2VA" and ("<Picture 1>" not in prompt or "<Picture 2>" not in prompt):
            warnings.append("FL2VA模式需要首帧和尾帧参考图")

        if mode == "Ref2VA" and "<Picture" not in prompt:
            warnings.append("Ref2VA模式建议包含参考图")

        return len(warnings) == 0, warnings

    # ============================================================
    # 紧凑结构化编译（借鉴 LtoJ build_compact_h3_prompt）
    # ============================================================

    # 提示词策略
    PROMPT_STRATEGIES = (
        "自动：镜头描述优先，空白时用自由提示词",
        "结构化＋自由补充",
        "只用自由提示词",
    )

    def compile_compact(
        self,
        shot_description: str = "",
        dialogue_audio: str = "",
        constraints: str = "",
        shot_size: str = "自动/未指定",
        camera_movement: str = "自动/未指定",
        camera_speed: str = "自动/未指定",
        motion_strength: str = "自动/未指定",
        n_grid: str = "不使用N宫格",
        grid_order: str = "从左到右、从上到下",
        free_prompt: str = "",
        strategy: str = "自动：镜头描述优先，空白时用自由提示词",
        alias_to_token: dict = None,
        token_to_role: dict = None,
    ):
        """
        紧凑结构化H3提示词编译（LtoJ风格）。

        输出格式:
            【已连接参考图】<Picture 1>：主角身份；<Picture 2>：场景环境
            请将以下要求生成一段连续、自然、可交付的漫剧视频。
            【镜头内容】@主角身份在雨中奔跑
            【对白与声音】<d>[Chinese]快跑！</d>
            【稳定性约束】人物复制、肢体变形
            【镜头语言】景别：中景；运镜：缓慢推近；动作幅度：自然

        参数:
            shot_description: 镜头描述（支持@引用）
            dialogue_audio: 对白、环境声或音乐
            constraints: 不希望出现的内容
            shot_size/camera_movement/camera_speed/motion_strength: 镜头控制
            n_grid/grid_order: N宫格分镜图
            free_prompt: 自由提示词
            strategy: 提示词采用策略
            alias_to_token: @别名 -> <Picture N> 映射
            token_to_role: <Picture N> -> 角色名 映射

        返回:
            (最终提示词, 编译报告dict)
        """
        alias_to_token = alias_to_token or {}
        token_to_role = token_to_role or {}

        # 校验策略
        if strategy not in self.PROMPT_STRATEGIES:
            raise ValueError(f"不支持的提示词策略：{strategy}")

        description = str(shot_description or "").strip()
        audio = str(dialogue_audio or "").strip()
        negative = str(constraints or "").strip()
        free_text = str(free_prompt or "").strip()

        # 收集非自动的镜头控制项
        selected_controls = tuple(
            (label, value)
            for label, value in (
                ("景别", shot_size),
                ("运镜", camera_movement),
                ("镜头速度", camera_speed),
                ("动作幅度", motion_strength),
            )
            if value and value != "自动/未指定"
        )
        structured_used = bool(description or audio or negative or selected_controls)
        structured_used = structured_used or n_grid != "不使用N宫格"

        # 根据策略决定主体
        if strategy == "只用自由提示词":
            if not free_text:
                raise ValueError('当前选择了「只用自由提示词」，请填写自由提示词')
            body = free_text
            source = "只用自由提示词"
            structured_used = False
            free_used = True
        elif not structured_used:
            if not free_text:
                raise ValueError("镜头描述与自由提示词均为空，请至少填写一种")
            body = free_text
            source = "镜头描述为空，已自动使用自由提示词"
            free_used = True
        else:
            sections = ["请将以下要求生成一段连续、自然、可交付的漫剧视频。"]
            if description:
                sections.append(f"【镜头内容】{description}")
            if audio:
                sections.append(f"【对白与声音】{audio}")
            if negative:
                sections.append(f"【稳定性约束】{negative}")
            if selected_controls:
                sections.append(
                    "【镜头语言】" + "；".join(f"{label}：{value}" for label, value in selected_controls)
                )
            free_used = strategy == "结构化＋自由补充" and bool(free_text)
            if free_used:
                sections.append(f"【自由补充】{free_text}")
            body = "\n".join(sections)
            source = "简化镜头描述＋下拉控制" + ("＋自由补充" if free_used else "")

        # N宫格处理
        grid_picture = None
        if n_grid != "不使用N宫格":
            grid_token = alias_to_token.get("@分镜图") or alias_to_token.get("@分镜图/N宫格")
            if not grid_token:
                raise ValueError("启用N宫格时，请先连接名为 @分镜图 的参考图")
            panel_count = int(n_grid.replace("宫格", ""))
            grid_picture = grid_token
            grid_instruction = (
                f"【N宫格分镜执行】{grid_token} 是一张包含 {panel_count} 个镜头的复合分镜图，"
                f'按「{grid_order}」依次执行并补全画格间动作。最终视频不得出现宫格边框、拼贴或分屏，'
                "不得重排、重复或跳过画格。"
            )
            body = f"{body}\n{grid_instruction}"

        # 编译@引用
        from .mention_core import compile_connected_mentions
        try:
            compiled_body, used_aliases = compile_connected_mentions(body, alias_to_token)
        except Exception:
            compiled_body = body
            used_aliases = ()

        # 参考图头
        ordered_tokens = sorted(
            token_to_role.keys(),
            key=lambda t: int(re.search(r"\d+", t).group()) if re.search(r"\d+", t) else 0,
        )
        if ordered_tokens:
            reference_header = "【已连接参考图】" + "；".join(
                f"{token}：{token_to_role[token]}" for token in ordered_tokens
            )
            prompt = f"{reference_header}\n{compiled_body}"
        else:
            prompt = compiled_body

        # 图片映射审计
        audit = self._audit_picture_mapping(prompt, list(token_to_role.keys()))

        report = {
            "source": source,
            "structured_used": structured_used,
            "free_prompt_used": free_used,
            "n_grid": n_grid,
            "grid_picture": grid_picture,
            "mention_aliases": used_aliases,
            "audit_ok": audit["ok"],
            "audit_warnings": audit["warnings"],
            "prompt_length": len(prompt),
        }
        return prompt, report

    def _audit_picture_mapping(self, prompt: str, connected_tokens: list) -> dict:
        """
        图片映射审计：检查提示词中引用的Picture编号是否都已连接。

        返回: {"ok": bool, "warnings": list, "referenced": list, "connected": list}
        """
        referenced = set(re.findall(r"<Picture\s+(\d+)>", prompt))
        connected = set()
        for token in connected_tokens:
            m = re.search(r"\d+", token)
            if m:
                connected.add(m.group())

        missing = referenced - connected
        warnings = []
        if missing:
            warnings.append(f"提示词引用了未连接的参考图: {', '.join(sorted(missing, key=int))}")

        return {
            "ok": len(missing) == 0,
            "warnings": warnings,
            "referenced": sorted(referenced, key=int),
            "connected": sorted(connected, key=int),
        }

