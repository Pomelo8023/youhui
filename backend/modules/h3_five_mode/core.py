# -*- coding: utf-8 -*-
"""
纯逻辑模块：不依赖 ComfyUI、torch 或项目内部基础设施，可独立单元测试。
柚绘 - H3五种模式核心逻辑
融合Pomelo-H3-Pro的h3_five_mode_core.py核心逻辑
"""

import logging
logger = logging.getLogger(__name__)
from enum import Enum
from dataclasses import dataclass
from typing import Optional, Dict, Any, List, Tuple
from .prompt_compiler import H3PromptCompiler
from .camera_mapping import (
    H3_MODES,
    H3_INPUT_MODES,
    get_mode_info,
    get_input_mode_info,
)


class H3Mode(str, Enum):
    """H3五种模式"""
    T2VA = "T2VA"       # 文生视频
    I2VA = "I2VA"       # 图生视频
    FL2VA = "FL2VA"     # 首尾帧生视频
    L2VA = "L2VA"       # 尾帧生视频
    Ref2VA = "Ref2VA"   # 参考图生视频


class H3InputMode(str, Enum):
    """H3输入模式"""
    STANDARD = "standard"        # 标准导演
    TIMELINE = "timeline"        # 时间轴分镜
    PASSTHROUGH = "passthrough"  # 高级直通


@dataclass
class H3PromptResult:
    """H3提示词编译结果"""
    prompt: str
    mode: str
    input_mode: str
    structure: str
    shot_count: int
    metadata: Dict[str, Any]
    warnings: Tuple[str, ...] = ()

    def render(self) -> str:
        """渲染为可读文本"""
        lines = [
            f"H3模式：{self.mode}",
            f"填写方式：{self.input_mode}",
            f"输出结构：{self.structure}",
            f"镜头数量：{self.shot_count}",
        ]
        if self.warnings:
            lines.extend(f"提醒：{warning}" for warning in self.warnings)
        else:
            lines.append("检查：通过")
        return "\n".join(lines)


class H3FiveModeCore:
    """H3五种模式核心处理器"""

    def __init__(self):
        self.compiler = H3PromptCompiler()

    def compile_prompt(
        self,
        prompt: str,
        mode: str = "T2VA",
        input_mode: str = "standard",
        **kwargs,
    ) -> H3PromptResult:
        """
        编译提示词

        参数:
            prompt: 原始提示词
            mode: H3模式（T2VA/I2VA/FL2VA/L2VA/Ref2VA）
            input_mode: 输入模式（standard/timeline/passthrough）
            **kwargs: 其他参数（camera_movement, shot_size, dialogue等）

        返回:
            H3PromptResult: 编译结果
        """
        # 验证模式
        if mode not in H3_MODES:
            raise ValueError(f"不支持的H3模式：{mode}，支持的模式：{list(H3_MODES.keys())}")

        # 验证输入模式
        if input_mode not in H3_INPUT_MODES:
            raise ValueError(f"不支持的输入模式：{input_mode}，支持的模式：{list(H3_INPUT_MODES.keys())}")

        # 编译提示词
        compiled_prompt, metadata = self.compiler.compile(
            prompt=prompt,
            mode=mode,
            input_mode=input_mode,
            **kwargs,
        )

        # 验证提示词
        is_valid, warnings = self.compiler.validate_prompt(compiled_prompt, mode)
        metadata["valid"] = is_valid

        # 确定输出结构
        structure = self._get_structure(mode, input_mode)

        return H3PromptResult(
            prompt=compiled_prompt,
            mode=mode,
            input_mode=input_mode,
            structure=structure,
            shot_count=metadata.get("shot_count", 1),
            metadata=metadata,
            warnings=tuple(warnings),
        )

    def _get_structure(self, mode: str, input_mode: str) -> str:
        """获取输出结构描述"""
        mode_info = get_mode_info(mode)
        input_mode_info = get_input_mode_info(input_mode)

        parts = []
        if mode_info:
            parts.append(mode_info.get("name", mode))
        if input_mode_info:
            parts.append(input_mode_info.get("name", input_mode))

        return " + ".join(parts) if parts else mode

    def get_supported_modes(self) -> List[Dict[str, Any]]:
        """获取支持的模式列表"""
        return [
            {
                "id": mode,
                "name": info.get("name", mode),
                "description": info.get("description", ""),
                "required_inputs": info.get("required_inputs", []),
                "optional_inputs": info.get("optional_inputs", []),
            }
            for mode, info in H3_MODES.items()
        ]

    def get_supported_input_modes(self) -> List[Dict[str, Any]]:
        """获取支持的输入模式列表"""
        return [
            {
                "id": mode,
                "name": info.get("name", mode),
                "description": info.get("description", ""),
            }
            for mode, info in H3_INPUT_MODES.items()
        ]

    def detect_mode_from_inputs(self, inputs: Dict[str, Any]) -> str:
        """
        根据输入自动检测模式

        规则:
            - 有ref_images -> Ref2VA
            - 有first_frame和last_frame -> FL2VA
            - 只有last_frame -> L2VA
            - 只有first_frame -> I2VA
            - 只有prompt -> T2VA
        """
        if inputs.get("ref_images"):
            return "Ref2VA"
        if inputs.get("first_frame") and inputs.get("last_frame"):
            return "FL2VA"
        if inputs.get("last_frame"):
            return "L2VA"
        if inputs.get("first_frame"):
            return "I2VA"
        return "T2VA"

    def build_workflow_params(
        self,
        prompt: str,
        mode: str = "T2VA",
        width: int = 1344,
        height: int = 768,
        length_frames: int = 124,
        seed: int = -1,
        first_frame: Optional[str] = None,
        last_frame: Optional[str] = None,
        ref_images: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """
        构建工作流参数

        返回:
            工作流参数字典
        """
        params = {
            "prompt": prompt,
            "width": width,
            "height": height,
            "length": length_frames,
            "seed": seed,
            "mode": mode,
        }

        # 根据模式添加特定参数
        if mode in ["I2VA", "FL2VA"] and first_frame:
            params["first_frame"] = first_frame

        if mode in ["FL2VA", "L2VA"] and last_frame:
            params["last_frame"] = last_frame

        if mode == "Ref2VA" and ref_images:
            params["ref_images"] = ref_images

        return params
