# -*- coding: utf-8 -*-
"""
柚绘 - H3七层提示词构建器
借鉴 comfyui-auto-drama h3_expand.md 规范，按七层结构生成专业级提示词。
七层：资产与状态 / 空间与数量 / 动作因果 / 摄影机约束 / 光色材质与声音 / 连续性三栏 / 对话锁
"""
import re
import logging
from typing import List, Dict, Optional, Any, Tuple
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)


@dataclass
class CharacterState:
    """角色状态"""
    name: str
    identity: str = ""           # 身份描述
    hairstyle: str = ""          # 发型
    clothing: str = ""           # 服装
    appearance: str = ""         # 外貌
    has_reference: bool = False  # 是否有参考图
    picture_index: int = 0       # 参考图编号（Agnes模式）


@dataclass
class ShotPrompt:
    """分镜提示词（七层结构）"""
    shot_number: int = 1
    # 七层
    asset_state: str = ""           # 1.资产与状态
    space_quantity: str = ""        # 2.空间与数量
    action_causality: str = ""      # 3.动作因果
    camera_constraint: str = ""     # 4.摄影机约束
    light_sound: str = ""           # 5.光色材质与声音
    continuity: str = ""            # 6.连续性三栏
    dialogue_lock: str = ""         # 7.对话锁
    # 附加
    overall_soundscape: str = ""    # 环境音
    non_diegetic_music: str = "N/A" # 非剧情音乐
    negative_prompt: str = ""       # 负向约束

    def to_text(self) -> str:
        """转为H3三段式文本"""
        parts = []
        desc = f"integrated_multimodal_description: [Shot {self.shot_number}] "
        layers = []
        if self.asset_state:
            layers.append(self.asset_state)
        if self.space_quantity:
            layers.append(self.space_quantity)
        if self.action_causality:
            layers.append(self.action_causality)
        if self.camera_constraint:
            layers.append(self.camera_constraint)
        if self.light_sound:
            layers.append(self.light_sound)
        if self.continuity:
            layers.append(self.continuity)
        if self.dialogue_lock:
            layers.append(self.dialogue_lock)
        desc += "；".join(layers)
        parts.append(desc)
        if self.overall_soundscape:
            parts.append(f"overall_soundscape: {self.overall_soundscape}")
        parts.append(f"non_diegetic_music: {self.non_diegetic_music}")
        return "\n\n".join(parts)

    def to_simple_text(self) -> str:
        """转为简洁文本（非H3模型用）"""
        layers = []
        if self.asset_state:
            layers.append(self.asset_state)
        if self.space_quantity:
            layers.append(self.space_quantity)
        if self.action_causality:
            layers.append(self.action_causality)
        if self.camera_constraint:
            layers.append(self.camera_constraint)
        if self.light_sound:
            layers.append(self.light_sound)
        text = "；".join(layers)
        if self.dialogue_lock:
            text += f"。{self.dialogue_lock}"
        return text


class H3PromptBuilder:
    """H3七层提示词构建器"""

    # 摄影机运动类型
    CAMERA_MOVEMENTS = ["静态", "横摇", "纵摇", "推镜", "拉镜", "跟拍", "升降", "手持", "稳定器", "变焦"]
    # 景别
    CAMERA_SHOTS = ["大特写", "特写", "中近景", "中景", "中全景", "全景", "远景"]
    # 角度
    CAMERA_ANGLES = ["平视", "俯拍", "仰拍", "鸟瞰", "荷兰角", "过肩"]

    def __init__(self):
        self.voice_id_counter = 0
        self.voice_id_map: Dict[str, str] = {}

    def _get_voice_id(self, character_name: str) -> str:
        """获取角色稳定语音ID（S1/S2...）"""
        if character_name not in self.voice_id_map:
            self.voice_id_counter += 1
            self.voice_id_map[character_name] = f"S{self.voice_id_counter}"
        return self.voice_id_map[character_name]

    def build_asset_state(
        self,
        characters: List[CharacterState],
        scene_name: str = "",
        props: List[str] = None,
    ) -> str:
        """第一层：资产与状态"""
        parts = []
        if characters:
            count = len(characters)
            names = "、".join([c.name for c in characters])
            parts.append(f"画面中恰好有{count}名角色：{names}，各出现一次（精确人数正锁）")
            for c in characters:
                details = []
                if c.identity:
                    details.append(c.identity)
                if c.hairstyle:
                    details.append(f"发型{c.hairstyle}")
                if c.clothing:
                    details.append(f"身着{c.clothing}")
                if c.appearance:
                    details.append(c.appearance)
                if c.has_reference and c.picture_index > 0:
                    details.append(f"与<Picture {c.picture_index}>完全一致")
                    details.append("参考图仅继承人物身份/发型/服装，排除原图姿势、构图、背景、光线与色调")
                if details:
                    parts.append(f"{c.name}：{'，'.join(details)}")
        if scene_name:
            parts.append(f"场景：{scene_name}")
        if props:
            parts.append(f"道具：{'、'.join(props)}")
        return "；".join(parts)

    def build_space_quantity(
        self,
        location: str = "",
        foreground: str = "",
        midground: str = "",
        background: str = "",
        character_positions: Dict[str, str] = None,
        unique_props: List[str] = None,
    ) -> str:
        """第二层：空间与数量"""
        parts = []
        if location:
            parts.append(f"地点：{location}")
        if foreground or midground or background:
            space = []
            if foreground:
                space.append(f"前景{foreground}")
            if midground:
                space.append(f"中景{midground}")
            if background:
                space.append(f"背景{background}")
            parts.append("空间层次：" + "，".join(space))
        if character_positions:
            pos = "，".join([f"{k}位于{v}" for k, v in character_positions.items()])
            parts.append(f"角色站位：{pos}")
        parts.append("画面中只有这些主体，无背景人群、无倒影人物、无重复角色")
        return "；".join(parts)

    def build_action_causality(
        self,
        trigger: str = "",
        preparation: str = "",
        exertion: str = "",
        contact: str = "",
        reaction: str = "",
        settle: str = "",
        emotion: str = "",
    ) -> str:
        """第三层：动作因果"""
        sequence = []
        if trigger:
            sequence.append(f"触发{trigger}")
        if preparation:
            sequence.append(f"准备{preparation}")
        if exertion:
            sequence.append(f"发力{exertion}")
        if contact:
            sequence.append(f"接触{contact}")
        if reaction:
            sequence.append(f"反作用{reaction}")
        if settle:
            sequence.append(f"落定{settle}")
        action_text = "→".join(sequence) if sequence else ""
        parts = []
        if action_text:
            parts.append(f"动作：{action_text}")
        if emotion:
            # 情绪转可见表演
            parts.append(f"情绪外化：{emotion}（通过视线、呼吸、微停顿、重心变化表现，禁止抽象情绪词）")
        return "；".join(parts) if parts else ""

    def build_camera_constraint(
        self,
        start_composition: str = "",
        movement_type: str = "",
        movement_scale: str = "",
        movement_speed: str = "",
        end_composition: str = "",
        continuity_in: str = "",
        close_state: str = "",
    ) -> str:
        """第四层：摄影机约束"""
        parts = []
        camera = []
        if start_composition:
            camera.append(f"起点构图{start_composition}")
        if movement_type:
            move = movement_type
            if movement_scale:
                move += f"（{movement_scale}）"
            if movement_speed:
                move += f"，{movement_speed}"
            camera.append(f"主运动{move}")
        if end_composition:
            camera.append(f"终点构图{end_composition}")
        if camera:
            parts.append("摄影机：" + "，".join(camera))
        if continuity_in:
            parts.append(f"承接上段末帧：{continuity_in}（continuity in）")
        if close_state:
            parts.append(f"末帧：{close_state}（close_state，供下段衔接）")
        return "；".join(parts)

    def build_light_sound(
        self,
        light_source: str = "",
        light_direction: str = "",
        light_quality: str = "",
        color_tone: str = "",
        material_response: str = "",
    ) -> str:
        """第五层：光色材质与声音"""
        parts = []
        light = []
        if light_source:
            light.append(f"光源{light_source}")
        if light_direction:
            light.append(f"方向{light_direction}")
        if light_quality:
            light.append(f"软硬{light_quality}")
        if light:
            parts.append("光线：" + "，".join(light))
        if color_tone:
            parts.append(f"色调氛围：{color_tone}")
        if material_response:
            parts.append(f"材质响应：{material_response}")
        return "；".join(parts)

    def build_continuity(
        self,
        must_hold: List[str] = None,
        changes_here: List[str] = None,
        must_not_appear: List[str] = None,
    ) -> str:
        """第六层：连续性三栏"""
        parts = []
        if must_hold:
            parts.append(f"must_hold（保持）：{'、'.join(must_hold)}")
        if changes_here:
            parts.append(f"changes_here（本镜唯一变化）：{'、'.join(changes_here)}")
        if must_not_appear:
            parts.append(f"must_not_appear（禁止出现）：{'、'.join(must_not_appear)}")
        return "；".join(parts)

    def build_dialogue_lock(
        self,
        dialogues: List[Dict[str, str]],
    ) -> str:
        """第七层：对话锁
        dialogues: [{"speaker": "角色名", "text": "对话内容", "emotion": "语气", "time": "0-2秒"}]
        """
        if not dialogues:
            return ""
        parts = []
        for d in dialogues:
            speaker = d.get("speaker", "")
            text = d.get("text", "")
            emotion = d.get("emotion", "")
            time = d.get("time", "")
            voice_id = self._get_voice_id(speaker)
            # 说话人+动作神态放<d>外，<d>内只放纯对话
            if emotion:
                parts.append(f"{speaker}（{voice_id}）{emotion}说：<d>[Chinese] {text}</d>")
            else:
                parts.append(f"{speaker}（{voice_id}）：<d>[Chinese] {text}</d>")
            if time:
                parts.append(f"（{time}）")
        return "".join(parts)

    def build_negative_prompt(
        self,
        extra_negatives: List[str] = None,
    ) -> str:
        """构建负向约束（每镜3-5条最可能的问题）"""
        base = [
            "多余人物",
            "重复角色",
            "多手多脚",
            "服装突变",
            "身份漂移",
        ]
        if extra_negatives:
            base.extend(extra_negatives)
        # 去重，取前5条
        seen = set()
        result = []
        for item in base:
            if item not in seen:
                seen.add(item)
                result.append(item)
            if len(result) >= 5:
                break
        return "、".join(result)

    def build_shot_prompt(
        self,
        shot_number: int,
        characters: List[CharacterState],
        raw_prompt: str = "",
        dialogue: str = "",
        scene_name: str = "",
        location: str = "",
        action: str = "",
        camera_movement: str = "",
        emotion: str = "",
        continuity_in: str = "",
        close_state: str = "",
        must_hold: List[str] = None,
        changes_here: List[str] = None,
        must_not_appear: List[str] = None,
        props: List[str] = None,
    ) -> ShotPrompt:
        """
        构建完整的七层分镜提示词。

        Args:
            shot_number: 分镜编号
            characters: 出场角色状态列表
            raw_prompt: 原始画面描述（用于提取动作/场景信息）
            dialogue: 对话文本
            scene_name: 场景名
            location: 地点
            action: 动作描述
            camera_movement: 摄影机运动
            emotion: 情绪
            continuity_in: 承接上镜末帧描述
            close_state: 本镜末帧状态（供下镜衔接）
            must_hold: 必须保持的元素
            changes_here: 本镜唯一变化
            must_not_appear: 禁止出现的元素
            props: 道具列表
        """
        prompt = ShotPrompt(shot_number=shot_number)

        # 1. 资产与状态
        prompt.asset_state = self.build_asset_state(characters, scene_name, props)

        # 2. 空间与数量
        prompt.space_quantity = self.build_space_quantity(location=location or scene_name)

        # 3. 动作因果（从raw_prompt和action提取）
        action_text = action or raw_prompt
        if action_text:
            prompt.action_causality = self.build_action_causality(
                exertion=action_text,
                emotion=emotion,
            )

        # 4. 摄影机约束
        prompt.camera_constraint = self.build_camera_constraint(
            movement_type=camera_movement or "静态",
            continuity_in=continuity_in,
            close_state=close_state,
        )

        # 5. 光色材质（默认自然光照）
        prompt.light_sound = self.build_light_sound(
            light_source="自然光",
            light_quality="柔和",
        )

        # 6. 连续性三栏
        default_hold = ["角色身份", "人数", "服装", "唯一道具"]
        prompt.continuity = self.build_continuity(
            must_hold=must_hold or default_hold,
            changes_here=changes_here,
            must_not_appear=must_not_appear or ["多余人物", "重复角色"],
        )

        # 7. 对话锁
        if dialogue:
            # 简单解析对话：角色名：内容
            dialogues = []
            for line in dialogue.split("\n"):
                line = line.strip()
                if not line:
                    continue
                if "：" in line:
                    parts = line.split("：", 1)
                    dialogues.append({"speaker": parts[0].strip(), "text": parts[1].strip()})
                elif ":" in line:
                    parts = line.split(":", 1)
                    dialogues.append({"speaker": parts[0].strip(), "text": parts[1].strip()})
                else:
                    dialogues.append({"speaker": "旁白", "text": line})
            prompt.dialogue_lock = self.build_dialogue_lock(dialogues)

        # 环境音
        if scene_name:
            prompt.overall_soundscape = f"{scene_name}环境底噪，自然环境声"

        # 负向约束
        prompt.negative_prompt = self.build_negative_prompt(must_not_appear)

        return prompt

    def reset_voice_ids(self):
        """重置语音ID映射（新剧本开始时调用）"""
        self.voice_id_counter = 0
        self.voice_id_map = {}


# 全局单例
_builder: Optional[H3PromptBuilder] = None


def get_h3_prompt_builder() -> H3PromptBuilder:
    global _builder
    if _builder is None:
        _builder = H3PromptBuilder()
    return _builder
