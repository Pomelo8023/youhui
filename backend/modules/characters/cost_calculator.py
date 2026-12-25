# -*- coding: utf-8 -*-
"""
柚绘 - 成本计算器
借鉴ArcReel cost_calculator.py
生成前预估API费用，按秒数/分辨率/参考图数计算。
"""
from __future__ import annotations
import logging
from typing import Dict, List, Optional, Any
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)

# 定价表（单位：美元）
# Agnes Video 2.5 Flash: 限时免费，但保留刊例价用于预估
VIDEO_PRICING = {
    "720P": {"per_second": 0.025, "per_input_second": 0.025},
}

# Agnes Image 2.5 Flash 定价
IMAGE_PRICING = {
    "1K": 0.010,
    "2K": 0.018,
    "3K": 0.021,
    "4K": 0.024,
}

# 参考图超额单价（前3张免费）
EXTRA_REFERENCE_IMAGE_COST = 0.003
FREE_REFERENCE_IMAGES = 3

# Agnes Text 3.0 Flash 定价
TEXT_PRICING = {
    "input_per_million": 0.05,
    "output_per_million": 0.15,
    "cached_input_per_million": 0.005,
}


@dataclass
class CostEstimate:
    """成本预估结果"""
    video_cost: float = 0.0
    image_cost: float = 0.0
    text_cost: float = 0.0
    total_cost: float = 0.0
    breakdown: Dict[str, Any] = field(default_factory=dict)
    is_free: bool = True  # 当前限时免费
    currency: str = "USD"

    def to_dict(self) -> dict:
        return {
            "video_cost": round(self.video_cost, 4),
            "image_cost": round(self.image_cost, 4),
            "text_cost": round(self.text_cost, 4),
            "total_cost": round(self.total_cost, 4),
            "breakdown": self.breakdown,
            "is_free": self.is_free,
            "currency": self.currency,
            "note": "Agnes当前限时免费，以下为刊例价预估" if self.is_free else "",
        }


class CostCalculator:
    """成本计算器"""

    def __init__(self):
        self.is_free_period = True  # Agnes当前限时免费

    def estimate_video(
        self,
        seconds: int = 5,
        resolution: str = "720P",
        reference_images: int = 0,
        input_video_seconds: int = 0,
    ) -> Dict[str, Any]:
        """
        预估单次视频生成成本。

        公式：输出秒数×分辨率单价 + 输入视频秒数×单价 + max(0,参考图数-免费数)×超额单价
        """
        pricing = VIDEO_PRICING.get(resolution, VIDEO_PRICING["720P"])
        output_cost = seconds * pricing["per_second"]
        input_cost = input_video_seconds * pricing["per_input_second"]
        extra_ref_cost = max(0, reference_images - FREE_REFERENCE_IMAGES) * EXTRA_REFERENCE_IMAGE_COST
        total = output_cost + input_cost + extra_ref_cost

        return {
            "seconds": seconds,
            "resolution": resolution,
            "reference_images": reference_images,
            "output_cost": round(output_cost, 4),
            "input_cost": round(input_cost, 4),
            "extra_reference_cost": round(extra_ref_cost, 4),
            "total": round(total, 4),
        }

    def estimate_image(
        self,
        count: int = 1,
        size: str = "2K",
        reference_images: int = 0,
    ) -> Dict[str, Any]:
        """预估图片生成成本"""
        per_image = IMAGE_PRICING.get(size, IMAGE_PRICING["2K"])
        base_cost = count * per_image
        extra_ref_cost = max(0, reference_images - FREE_REFERENCE_IMAGES) * EXTRA_REFERENCE_IMAGE_COST * count
        total = base_cost + extra_ref_cost
        return {
            "count": count,
            "size": size,
            "per_image": per_image,
            "base_cost": round(base_cost, 4),
            "extra_reference_cost": round(extra_ref_cost, 4),
            "total": round(total, 4),
        }

    def estimate_text(
        self,
        input_tokens: int = 0,
        output_tokens: int = 0,
        cached_input_tokens: int = 0,
    ) -> Dict[str, Any]:
        """预估文本生成成本"""
        input_cost = (input_tokens / 1_000_000) * TEXT_PRICING["input_per_million"]
        output_cost = (output_tokens / 1_000_000) * TEXT_PRICING["output_per_million"]
        cached_cost = (cached_input_tokens / 1_000_000) * TEXT_PRICING["cached_input_per_million"]
        total = input_cost + output_cost + cached_cost
        return {
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "input_cost": round(input_cost, 6),
            "output_cost": round(output_cost, 6),
            "cached_cost": round(cached_cost, 6),
            "total": round(total, 6),
        }

    def estimate_batch_videos(
        self,
        shots: List[Dict[str, Any]],
    ) -> CostEstimate:
        """
        预估批量视频生成总成本（一键出片前调用）。
        shots: [{seconds, resolution, reference_images}, ...]
        """
        estimate = CostEstimate(is_free=self.is_free_period)
        video_details = []
        total_video = 0.0

        for i, shot in enumerate(shots):
            detail = self.estimate_video(
                seconds=shot.get("seconds", 5),
                resolution=shot.get("resolution", "720P"),
                reference_images=shot.get("reference_images", 0),
                input_video_seconds=shot.get("input_video_seconds", 0),
            )
            video_details.append({"shot": i + 1, **detail})
            total_video += detail["total"]

        estimate.video_cost = total_video
        estimate.breakdown["videos"] = video_details
        estimate.breakdown["video_count"] = len(shots)
        estimate.total_cost = total_video
        return estimate

    def estimate_one_click_production(
        self,
        shot_count: int = 10,
        seconds_per_shot: int = 5,
        character_count: int = 3,
        reference_images_per_shot: int = 2,
    ) -> CostEstimate:
        """
        预估一键出片全流程成本：
        - 角色参考图生成（每角色3张）
        - 分镜视频生成
        - 文本处理（剧本解析/提示词优化）
        """
        estimate = CostEstimate(is_free=self.is_free_period)

        # 1. 角色参考图（每角色3张，2K）
        image_detail = self.estimate_image(
            count=character_count * 3,
            size="2K",
        )
        estimate.image_cost = image_detail["total"]

        # 2. 分镜视频
        video_detail = self.estimate_video(
            seconds=shot_count * seconds_per_shot,
            resolution="720P",
            reference_images=reference_images_per_shot,
        )
        estimate.video_cost = video_detail["total"]

        # 3. 文本处理（估算：剧本解析+提示词优化，约5000输入+2000输出）
        text_detail = self.estimate_text(
            input_tokens=5000,
            output_tokens=2000,
        )
        estimate.text_cost = text_detail["total"]

        estimate.total_cost = estimate.video_cost + estimate.image_cost + estimate.text_cost
        estimate.breakdown = {
            "character_references": image_detail,
            "shot_videos": {
                "count": shot_count,
                "seconds_per_shot": seconds_per_shot,
                "total_seconds": shot_count * seconds_per_shot,
                **video_detail,
            },
            "text_processing": text_detail,
        }
        return estimate


# 全局单例
_calculator: Optional[CostCalculator] = None

def get_cost_calculator() -> CostCalculator:
    global _calculator
    if _calculator is None:
        _calculator = CostCalculator()
    return _calculator
