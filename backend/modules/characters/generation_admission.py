# -*- coding: utf-8 -*-
"""
柚绘 - 生成准入检查
借鉴ArcReel generation_admission.py
生成前检查配额/密钥池状态/依赖资源，避免生成到一半失败。
"""
from __future__ import annotations
import os
import logging
from typing import List, Dict, Optional, Any, Tuple
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)


@dataclass
class AdmissionCheck:
    """单项检查结果"""
    name: str
    passed: bool
    level: str = "error"  # error / warning / info
    message: str = ""
    suggestion: str = ""

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "passed": self.passed,
            "level": self.level,
            "message": self.message,
            "suggestion": self.suggestion,
        }


@dataclass
class AdmissionResult:
    """准入检查结果"""
    allowed: bool = True
    checks: List[AdmissionCheck] = field(default_factory=list)
    blocking_reasons: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "allowed": self.allowed,
            "checks": [c.to_dict() for c in self.checks],
            "blocking_reasons": self.blocking_reasons,
            "warnings": self.warnings,
            "passed_count": sum(1 for c in self.checks if c.passed),
            "total_count": len(self.checks),
        }


class GenerationAdmission:
    """生成准入检查器"""

    def __init__(self):
        self.api_key_env = "AGNES_API_KEY"
        self.key_pool_file = os.path.join(
            os.path.dirname(os.path.dirname(os.path.dirname(__file__))),
            "agnes_key_pool.json"
        )

    def check_before_generate(
        self,
        prompt: str = "",
        has_reference_images: bool = False,
        reference_count: int = 0,
        duration: int = 5,
        resolution: str = "720P",
    ) -> AdmissionResult:
        """生成前全面检查"""
        result = AdmissionResult()

        # 1. 检查API密钥
        key_check = self._check_api_key()
        result.checks.append(key_check)
        if not key_check.passed:
            result.blocking_reasons.append(key_check.message)

        # 2. 检查提示词
        prompt_check = self._check_prompt(prompt)
        result.checks.append(prompt_check)
        if not prompt_check.passed:
            result.blocking_reasons.append(prompt_check.message)

        # 3. 检查参考图数量
        ref_check = self._check_reference_count(reference_count)
        result.checks.append(ref_check)
        if not ref_check.passed:
            result.blocking_reasons.append(ref_check.message)
        elif ref_check.level == "warning":
            result.warnings.append(ref_check.message)

        # 4. 检查时长
        duration_check = self._check_duration(duration)
        result.checks.append(duration_check)
        if not duration_check.passed:
            result.blocking_reasons.append(duration_check.message)

        # 5. 检查分辨率
        resolution_check = self._check_resolution(resolution)
        result.checks.append(resolution_check)
        if not resolution_check.passed:
            result.blocking_reasons.append(resolution_check.message)

        # 6. 检查ffmpeg（帧中继需要）
        ffmpeg_check = self._check_ffmpeg()
        result.checks.append(ffmpeg_check)
        if not ffmpeg_check.passed and ffmpeg_check.level == "warning":
            result.warnings.append(ffmpeg_check.message)

        result.allowed = len(result.blocking_reasons) == 0
        return result

    def check_before_batch(
        self,
        shot_count: int = 1,
        has_characters: bool = True,
        character_count: int = 0,
    ) -> AdmissionResult:
        """批量生成前检查"""
        result = AdmissionResult()

        # 基础检查
        basic = self.check_before_generate(prompt="placeholder")
        result.checks.extend(basic.checks)
        result.blocking_reasons.extend(basic.blocking_reasons)

        # 批量特有检查
        if shot_count == 0:
            result.checks.append(AdmissionCheck(
                name="batch_count",
                passed=False,
                message="没有待生成的镜头",
            ))
            result.blocking_reasons.append("没有待生成的镜头")
        elif shot_count > 20:
            result.checks.append(AdmissionCheck(
                name="batch_count",
                passed=True,
                level="warning",
                message=f"批量生成{shot_count}个镜头，可能需要较长时间",
                suggestion="建议分批生成，每批不超过10个",
            ))
            result.warnings.append(f"批量生成{shot_count}个镜头")

        if not has_characters and character_count == 0:
            result.checks.append(AdmissionCheck(
                name="characters",
                passed=True,
                level="warning",
                message="未绑定角色，可能影响角色一致性",
                suggestion="建议先提取角色并绑定到分镜",
            ))
            result.warnings.append("未绑定角色")

        result.allowed = len(result.blocking_reasons) == 0
        return result

    def _check_api_key(self) -> AdmissionCheck:
        """检查API密钥"""
        # 检查环境变量
        env_key = os.getenv(self.api_key_env, "")
        # 检查密钥池文件
        pool_exists = os.path.exists(self.key_pool_file)
        has_pool_keys = False
        if pool_exists:
            try:
                import json
                with open(self.key_pool_file, 'r') as f:
                    pool_data = json.load(f)
                has_pool_keys = len(pool_data.get("keys", [])) > 0
            except Exception:
                pass

        if env_key or has_pool_keys:
            return AdmissionCheck(
                name="api_key",
                passed=True,
                message=f"API密钥已配置{'（密钥池）' if has_pool_keys else '（环境变量）'}",
            )
        return AdmissionCheck(
            name="api_key",
            passed=False,
            message="未配置API密钥",
            suggestion="请在设置页面添加API密钥到密钥池，或设置AGNES_API_KEY环境变量",
        )

    def _check_prompt(self, prompt: str) -> AdmissionCheck:
        """检查提示词"""
        if not prompt or not prompt.strip():
            return AdmissionCheck(
                name="prompt",
                passed=False,
                message="提示词为空",
                suggestion="请填写画面描述",
            )
        if len(prompt.strip()) < 5:
            return AdmissionCheck(
                name="prompt",
                passed=False,
                level="warning",
                message="提示词过短",
                suggestion="建议至少10个字以上",
            )
        return AdmissionCheck(
            name="prompt",
            passed=True,
            message=f"提示词长度: {len(prompt.strip())}字",
        )

    def _check_reference_count(self, count: int) -> AdmissionCheck:
        """检查参考图数量（Agnes Flash最多5张）"""
        if count > 5:
            return AdmissionCheck(
                name="reference_count",
                passed=False,
                message=f"参考图数量超限（{count}张，最多5张）",
                suggestion="请减少参考图数量，或使用参考表拼接",
            )
        if count == 0:
            return AdmissionCheck(
                name="reference_count",
                passed=True,
                level="info",
                message="无参考图，纯文本生成",
            )
        return AdmissionCheck(
            name="reference_count",
            passed=True,
            message=f"参考图数量: {count}张",
        )

    def _check_duration(self, duration: int) -> AdmissionCheck:
        """检查时长（Agnes Flash 4-12秒）"""
        if duration < 4:
            return AdmissionCheck(
                name="duration",
                passed=False,
                message=f"时长过短（{duration}秒，最少4秒）",
                suggestion="Agnes Video 2.5 Flash支持4-12秒",
            )
        if duration > 12:
            return AdmissionCheck(
                name="duration",
                passed=False,
                message=f"时长过长（{duration}秒，最多12秒）",
                suggestion="Agnes Video 2.5 Flash支持4-12秒",
            )
        return AdmissionCheck(
            name="duration",
            passed=True,
            message=f"时长: {duration}秒",
        )

    def _check_resolution(self, resolution: str) -> AdmissionCheck:
        """检查分辨率"""
        valid = ["720P", "480P"]
        if resolution.upper() not in valid:
            return AdmissionCheck(
                name="resolution",
                passed=True,
                level="warning",
                message=f"分辨率{resolution}可能不被支持",
                suggestion=f"Agnes Video 2.5 Flash固定720P",
            )
        return AdmissionCheck(
            name="resolution",
            passed=True,
            message=f"分辨率: {resolution}",
        )

    def _check_ffmpeg(self) -> AdmissionCheck:
        """检查ffmpeg可用性"""
        try:
            import shutil
            if shutil.which("ffmpeg"):
                return AdmissionCheck(
                    name="ffmpeg",
                    passed=True,
                    message="ffmpeg已安装",
                )
        except Exception:
            pass
        return AdmissionCheck(
            name="ffmpeg",
            passed=True,
            level="warning",
            message="ffmpeg未安装，帧中继尾帧提取将不可用",
            suggestion="请安装ffmpeg以启用帧中继功能",
        )


# 全局单例
_admission: Optional[GenerationAdmission] = None

def get_generation_admission() -> GenerationAdmission:
    global _admission
    if _admission is None:
        _admission = GenerationAdmission()
    return _admission
