# -*- coding: utf-8 -*-
"""
纯逻辑模块：不依赖 ComfyUI、torch 或项目内部基础设施，可独立单元测试。
柚绘 - H3推理加速配置模块

集成 TE-Speed-MiniMaxH3 和 SolAttn_triton 加速方案，
提供不同显存/速度档位的配置推荐。

参考 TE-Speed-MiniMaxH3 3.2 和 ComfyUI-SolAttn_triton 设计。
"""

import logging
from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Any, Optional, Tuple

logger = logging.getLogger(__name__)


class AccelerationMode(str, Enum):
    """加速模式"""
    DISABLED = "disabled"           # 不加速
    STANDARD = "standard"           # 标准加速（20步左右）
    STEP4_LORA = "step4_lora"       # 4步LoRA专用加速
    STEP8_LORA = "step8_lora"       # 8步LoRA专用加速
    SOL_ATTN = "sol_attn"           # SolAttn Triton注意力优化
    TE_PLUS_SOL = "te_plus_sol"     # TE-Speed + SolAttn 叠加


class GPUProfile(str, Enum):
    """GPU配置档"""
    AUTO = "auto"
    RTX_4090_24G = "rtx_4090_24g"
    RTX_4090D_24G = "rtx_4090d_24g"
    RTX_4090D_48G = "rtx_4090d_48g"
    RTX_5090_32G = "rtx_5090_32g"
    RTX_3090_24G = "rtx_3090_24g"
    RTX_4070_12G = "rtx_4070_12g"
    LOW_VRAM = "low_vram"           # 8GB及以下


@dataclass
class AccelerationConfig:
    """加速配置"""
    mode: AccelerationMode = AccelerationMode.DISABLED
    gpu_profile: GPUProfile = GPUProfile.AUTO
    te_speed_enabled: bool = False
    sol_attn_enabled: bool = False
    te_speed_device: str = "auto"           # auto/cpu/cuda
    te_speed_cache_strategy: str = "auto"   # auto/long_video/standard
    sol_attn_mode: str = "auto"             # auto/fp16/bf16
    steps: int = 12
    lora_name: str = ""                     # 4步/8步LoRA文件名
    lora_strength: float = 1.0
    long_video_cache: bool = True           # 10s以上自动启用缓存
    cpu_residual_chunked: bool = True       # CPU residual分块传输
    block_prefetch: bool = True             # 适配新版ComfyUI block prefetch

    def to_dict(self) -> Dict[str, Any]:
        return {
            "mode": self.mode.value,
            "gpu_profile": self.gpu_profile.value,
            "te_speed_enabled": self.te_speed_enabled,
            "sol_attn_enabled": self.sol_attn_enabled,
            "te_speed_device": self.te_speed_device,
            "te_speed_cache_strategy": self.te_speed_cache_strategy,
            "sol_attn_mode": self.sol_attn_mode,
            "steps": self.steps,
            "lora_name": self.lora_name,
            "lora_strength": self.lora_strength,
            "long_video_cache": self.long_video_cache,
            "cpu_residual_chunked": self.cpu_residual_chunked,
            "block_prefetch": self.block_prefetch,
        }


# 推荐配置档
RECOMMENDED_PROFILES: Dict[str, AccelerationConfig] = {
    "质量优先": AccelerationConfig(
        mode=AccelerationMode.STANDARD,
        gpu_profile=GPUProfile.RTX_4090D_24G,
        te_speed_enabled=True,
        sol_attn_enabled=True,
        steps=20,
        lora_name="",
        lora_strength=0.0,
    ),
    "均衡推荐": AccelerationConfig(
        mode=AccelerationMode.TE_PLUS_SOL,
        gpu_profile=GPUProfile.AUTO,
        te_speed_enabled=True,
        sol_attn_enabled=True,
        steps=12,
        lora_name="",
        lora_strength=0.0,
    ),
    "极速4步": AccelerationConfig(
        mode=AccelerationMode.STEP4_LORA,
        gpu_profile=GPUProfile.AUTO,
        te_speed_enabled=True,
        sol_attn_enabled=True,
        steps=4,
        lora_name="minimax_h3_fl2v_turbo_4step_v0.1_comfy.safetensors",
        lora_strength=0.75,
    ),
    "快速8步": AccelerationConfig(
        mode=AccelerationMode.STEP8_LORA,
        gpu_profile=GPUProfile.AUTO,
        te_speed_enabled=True,
        sol_attn_enabled=True,
        steps=8,
        lora_name="minimax_h3_fl2v_turbo_8step_v1.0_comfyui_bf16.safetensors",
        lora_strength=1.0,
    ),
    "低显存": AccelerationConfig(
        mode=AccelerationMode.SOL_ATTN,
        gpu_profile=GPUProfile.LOW_VRAM,
        te_speed_enabled=False,
        sol_attn_enabled=True,
        steps=10,
        lora_name="",
        lora_strength=0.0,
        te_speed_device="cpu",
    ),
    "不加速": AccelerationConfig(
        mode=AccelerationMode.DISABLED,
        gpu_profile=GPUProfile.AUTO,
        te_speed_enabled=False,
        sol_attn_enabled=False,
        steps=20,
    ),
}

# 速度提升估算（相对于不加速的20步基准）
SPEED_ESTIMATES: Dict[str, Dict[str, Any]] = {
    "disabled": {"speedup": "1.0x", "quality_impact": "无", "vram_saving": "无"},
    "standard": {"speedup": "1.3-1.5x", "quality_impact": "极小", "vram_saving": "约10%"},
    "step4_lora": {"speedup": "3.5-4.5x", "quality_impact": "轻微", "vram_saving": "约30%"},
    "step8_lora": {"speedup": "2.0-2.5x", "quality_impact": "极小", "vram_saving": "约20%"},
    "sol_attn": {"speedup": "1.2-1.4x", "quality_impact": "无", "vram_saving": "约15%"},
    "te_plus_sol": {"speedup": "1.5-1.8x", "quality_impact": "极小", "vram_saving": "约25%"},
}

# 必需的ComfyUI自定义节点
REQUIRED_CUSTOM_NODES: Dict[str, List[str]] = {
    "te_speed": ["TE-Speed-MiniMaxH3"],
    "sol_attn": ["ComfyUI-SolAttn_triton"],
    "step4_lora": ["TE-Speed-MiniMaxH3", "ComfyUI-SolAttn_triton"],
    "step8_lora": ["TE-Speed-MiniMaxH3", "ComfyUI-SolAttn_triton"],
    "te_plus_sol": ["TE-Speed-MiniMaxH3", "ComfyUI-SolAttn_triton"],
}

# 4步/8步LoRA模型下载地址
LORA_MODEL_URLS: Dict[str, str] = {
    "minimax_h3_fl2v_turbo_4step_v0.1_comfy.safetensors":
        "https://huggingface.co/Comfy-Org/MiniMax-H3/resolve/main/loras/minimax_h3_fl2v_turbo_4step_v0.1_comfy.safetensors",
    "minimax_h3_fl2v_turbo_8step_v1.0_comfyui_bf16.safetensors":
        "https://huggingface.co/Comfy-Org/MiniMax-H3/resolve/main/loras/minimax_h3_fl2v_turbo_8step_v1.0_comfyui_bf16.safetensors",
}


class AccelerationManager:
    """加速配置管理器"""

    def __init__(self, gpu_profile: GPUProfile = GPUProfile.AUTO):
        self.gpu_profile = gpu_profile

    def get_recommended_config(
        self,
        quality_priority: str = "balanced",
        duration_seconds: float = 5.0,
    ) -> AccelerationConfig:
        """
        根据质量优先级和视频时长获取推荐配置。

        参数:
            quality_priority: quality(质量优先)/balanced(均衡推荐)/speed(速度优先)
            duration_seconds: 视频时长（秒），超过10s自动启用长视频缓存
        """
        if quality_priority == "quality":
            config = RECOMMENDED_PROFILES["质量优先"]
        elif quality_priority == "speed":
            config = RECOMMENDED_PROFILES["极速4步"]
        else:
            config = RECOMMENDED_PROFILES["均衡推荐"]

        # 长视频自动启用缓存
        if duration_seconds > 10:
            config.long_video_cache = True

        return config

    def list_profiles(self) -> List[Dict[str, Any]]:
        """列出所有推荐配置档"""
        result = []
        for name, config in RECOMMENDED_PROFILES.items():
            estimate = SPEED_ESTIMATES.get(config.mode.value, {})
            result.append({
                "name": name,
                "mode": config.mode.value,
                "steps": config.steps,
                "te_speed": config.te_speed_enabled,
                "sol_attn": config.sol_attn_enabled,
                "speedup": estimate.get("speedup", "未知"),
                "quality_impact": estimate.get("quality_impact", "未知"),
                "vram_saving": estimate.get("vram_saving", "未知"),
                "requires_lora": bool(config.lora_name),
                "lora_name": config.lora_name,
            })
        return result

    def get_required_nodes(self, mode: str) -> List[str]:
        """获取指定加速模式需要安装的自定义节点"""
        return REQUIRED_CUSTOM_NODES.get(mode, [])

    def estimate_speedup(self, mode: str) -> Dict[str, str]:
        """估算加速效果"""
        return SPEED_ESTIMATES.get(mode, SPEED_ESTIMATES["disabled"])

    def validate_config(self, config: AccelerationConfig) -> Tuple[bool, List[str]]:
        """
        验证加速配置的合理性。

        返回: (是否有效, 警告列表)
        """
        warnings = []

        # 4步模式必须配4步LoRA
        if config.mode == AccelerationMode.STEP4_LORA and not config.lora_name:
            warnings.append("4步加速模式需要加载4步蒸馏LoRA")

        # 8步模式必须配8步LoRA
        if config.mode == AccelerationMode.STEP8_LORA and not config.lora_name:
            warnings.append("8步加速模式需要加载8步蒸馏LoRA")

        # 步数与模式匹配检查
        if config.mode == AccelerationMode.STEP4_LORA and config.steps > 10:
            warnings.append(f"4步模式建议步数<=10，当前 {config.steps} 步会自动回退到标准加速策略")

        if config.mode == AccelerationMode.STEP8_LORA and config.steps > 10:
            warnings.append(f"8步模式建议步数<=10，当前 {config.steps} 步会自动回退到标准加速策略")

        # LoRA强度范围
        if config.lora_strength < 0 or config.lora_strength > 2:
            warnings.append(f"LoRA强度 {config.lora_strength} 超出合理范围 (0-2)")

        return len(warnings) == 0, warnings

    def build_workflow_overrides(
        self, config: AccelerationConfig
    ) -> Dict[str, Any]:
        """
        构建工作流参数覆盖项，用于注入到ComfyUI工作流。

        返回: 需要修改的节点参数覆盖字典
        """
        overrides: Dict[str, Any] = {
            "steps": config.steps,
        }

        if config.lora_name:
            overrides["lora"] = {
                "name": config.lora_name,
                "strength": config.lora_strength,
            }

        if config.te_speed_enabled:
            overrides["te_speed"] = {
                "device": config.te_speed_device,
                "cache_strategy": config.te_speed_cache_strategy,
                "long_video_cache": config.long_video_cache,
                "cpu_residual_chunked": config.cpu_residual_chunked,
                "block_prefetch": config.block_prefetch,
            }

        if config.sol_attn_enabled:
            overrides["sol_attn"] = {
                "mode": config.sol_attn_mode,
            }

        return overrides
