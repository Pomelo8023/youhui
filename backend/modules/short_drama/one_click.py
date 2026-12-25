# -*- coding: utf-8 -*-
"""
柚绘 - 一键成片编排器
整合短剧项目批量生成、首尾帧传递、自动拼接、生成清单。

设计原则：
- 纯编排逻辑，不直接依赖ComfyUI
- 生成动作通过回调函数注入（generate_shot_callback）
- 可独立单元测试
- 参考 LtoJ BalancedGenerator + GenerationManifest 设计
"""

import time
import logging
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional, Dict, Any, List, Callable, Tuple

logger = logging.getLogger(__name__)


class OneClickStatus(str, Enum):
    """一键成片状态"""
    PENDING = "pending"
    PREPARING = "preparing"
    GENERATING = "generating"
    CONCATENATING = "concatenating"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class ShotGenerationMode(str, Enum):
    """镜头生成模式"""
    INDEPENDENT = "independent"       # 独立生成（每镜头单独）
    CHAIN_FIRST_LAST = "chain_fl"     # 链式首尾帧传递（上一镜头尾帧=下一镜头首帧）
    CHAIN_LAST_ONLY = "chain_last"    # 链式仅尾帧传递


@dataclass
class ShotGenerationResult:
    """单个镜头生成结果"""
    shot_index: int
    shot_id: str
    status: str  # completed/failed/skipped
    video_path: Optional[str] = None
    first_frame_path: Optional[str] = None
    last_frame_path: Optional[str] = None
    duration_seconds: float = 0.0
    seed: int = -1
    error: Optional[str] = None
    started_at: float = 0.0
    finished_at: float = 0.0
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class GenerationManifest:
    """生成清单（记录每次一键成片的完整参数与结果）"""
    manifest_id: str
    project_name: str
    created_at: float
    finished_at: float = 0.0
    status: str = "pending"
    total_shots: int = 0
    completed_shots: int = 0
    failed_shots: int = 0
    total_duration_seconds: float = 0.0
    generation_mode: str = "independent"
    model_id: str = ""
    workflow_id: str = ""
    output_video_path: Optional[str] = None
    shot_results: List[ShotGenerationResult] = field(default_factory=list)
    parameters: Dict[str, Any] = field(default_factory=dict)
    errors: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "manifest_id": self.manifest_id,
            "project_name": self.project_name,
            "created_at": self.created_at,
            "finished_at": self.finished_at,
            "status": self.status,
            "total_shots": self.total_shots,
            "completed_shots": self.completed_shots,
            "failed_shots": self.failed_shots,
            "total_duration_seconds": self.total_duration_seconds,
            "generation_mode": self.generation_mode,
            "model_id": self.model_id,
            "workflow_id": self.workflow_id,
            "output_video_path": self.output_video_path,
            "shot_results": [
                {
                    "shot_index": r.shot_index,
                    "shot_id": r.shot_id,
                    "status": r.status,
                    "video_path": r.video_path,
                    "duration_seconds": r.duration_seconds,
                    "seed": r.seed,
                    "error": r.error,
                }
                for r in self.shot_results
            ],
            "parameters": self.parameters,
            "errors": self.errors,
        }

    def render_summary(self) -> str:
        """渲染人类可读的摘要"""
        lines = [
            f"项目：{self.project_name}",
            f"状态：{self.status}",
            f"镜头：{self.completed_shots}/{self.total_shots} 成功，{self.failed_shots} 失败",
            f"总时长：{self.total_duration_seconds:.1f}秒",
            f"生成模式：{self.generation_mode}",
            f"模型：{self.model_id}",
        ]
        if self.output_video_path:
            lines.append(f"输出：{self.output_video_path}")
        if self.errors:
            lines.append(f"错误：{len(self.errors)}个")
            for err in self.errors[:3]:
                lines.append(f"  - {err}")
        return "\n".join(lines)


@dataclass
class OneClickConfig:
    """一键成片配置"""
    project_name: str = "未命名项目"
    model_id: str = "minimax-h3-local"
    workflow_id: Optional[str] = None
    generation_mode: ShotGenerationMode = ShotGenerationMode.INDEPENDENT
    auto_concat: bool = True
    concat_output_path: Optional[str] = None
    continue_on_error: bool = True
    max_retries_per_shot: int = 1
    pass_last_frame: bool = True  # 链式模式下传递尾帧
    pass_first_frame: bool = False
    default_duration: float = 5.0
    quality_priority: str = "balanced"  # quality/balanced/speed


class OneClickOrchestrator:
    """
    一键成片编排器。

    用法:
        orchestrator = OneClickOrchestrator(config)
        orchestrator.set_generate_callback(my_generate_func)
        orchestrator.set_concat_callback(my_concat_func)
        manifest = orchestrator.run(shots)

    回调函数签名:
        generate_shot(shot_data, index, prev_result, config) -> ShotGenerationResult
        concat_videos(video_paths, output_path) -> str (output path)
    """

    def __init__(self, config: Optional[OneClickConfig] = None):
        self.config = config or OneClickConfig()
        self._generate_callback: Optional[Callable] = None
        self._concat_callback: Optional[Callable] = None
        self._progress_callback: Optional[Callable[[int, int, str], None]] = None
        self._cancelled = False
        self.status = OneClickStatus.PENDING

    def set_generate_callback(self, callback: Callable):
        """设置单镜头生成回调"""
        self._generate_callback = callback

    def set_concat_callback(self, callback: Callable):
        """设置视频拼接回调"""
        self._concat_callback = callback

    def set_progress_callback(self, callback: Callable[[int, int, str], None]):
        """设置进度回调 (completed, total, message)"""
        self._progress_callback = callback

    def cancel(self):
        """取消生成"""
        self._cancelled = True
        self.status = OneClickStatus.CANCELLED

    def run(self, shots: List[Dict[str, Any]]) -> GenerationManifest:
        """
        执行一键成片。

        参数:
            shots: 镜头列表，每项为 {"prompt":..., "dialogue":..., "duration":..., ...}

        返回:
            GenerationManifest
        """
        if not self._generate_callback:
            raise ValueError("请先设置 generate_shot 回调函数")

        import uuid
        manifest = GenerationManifest(
            manifest_id=f"oc_{int(time.time()*1000)}_{uuid.uuid4().hex[:8]}",
            project_name=self.config.project_name,
            created_at=time.time(),
            total_shots=len(shots),
            generation_mode=self.config.generation_mode.value,
            model_id=self.config.model_id,
            workflow_id=self.config.workflow_id or "",
            parameters={
                "auto_concat": self.config.auto_concat,
                "continue_on_error": self.config.continue_on_error,
                "max_retries": self.config.max_retries_per_shot,
                "quality_priority": self.config.quality_priority,
            },
        )

        if not shots:
            manifest.status = "failed"
            manifest.errors.append("没有镜头可生成")
            manifest.finished_at = time.time()
            return manifest

        self.status = OneClickStatus.PREPARING
        self._report_progress(0, len(shots), "准备生成...")

        # 预处理：补全默认参数
        prepared_shots = self._prepare_shots(shots)

        # 逐镜头生成
        self.status = OneClickStatus.GENERATING
        prev_result: Optional[ShotGenerationResult] = None

        for i, shot_data in enumerate(prepared_shots):
            if self._cancelled:
                manifest.status = "cancelled"
                break

            self._report_progress(i, len(shots), f"生成镜头 {i+1}/{len(shots)}")

            result = self._generate_single_shot(
                shot_data=shot_data,
                index=i,
                prev_result=prev_result,
                manifest=manifest,
            )
            manifest.shot_results.append(result)

            if result.status == "completed":
                manifest.completed_shots += 1
                manifest.total_duration_seconds += result.duration_seconds
                prev_result = result
            else:
                manifest.failed_shots += 1
                if result.error:
                    manifest.errors.append(f"镜头{i+1}: {result.error}")
                if not self.config.continue_on_error:
                    manifest.status = "failed"
                    break
                # 出错时不传递帧到下一镜头
                prev_result = None

        # 拼接
        if (
            self.config.auto_concat
            and manifest.completed_shots > 0
            and not self._cancelled
        ):
            self.status = OneClickStatus.CONCATENATING
            self._report_progress(len(shots), len(shots), "拼接视频...")
            manifest = self._concatenate(manifest)

        # 完成
        if manifest.status not in ("failed", "cancelled"):
            manifest.status = "completed" if manifest.failed_shots == 0 else "partial"

        manifest.finished_at = time.time()
        self.status = OneClickStatus.COMPLETED if manifest.status == "completed" else OneClickStatus.FAILED
        self._report_progress(len(shots), len(shots), f"完成：{manifest.completed_shots}/{len(shots)}")

        return manifest

    def _prepare_shots(self, shots: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """预处理镜头，补全默认参数"""
        prepared = []
        for i, shot in enumerate(shots):
            data = dict(shot)
            data.setdefault("index", i + 1)
            data.setdefault("duration", self.config.default_duration)
            data.setdefault("prompt", "")
            data.setdefault("dialogue", "")
            data.setdefault("camera_movement", "")
            data.setdefault("shot_size", "")
            prepared.append(data)
        return prepared

    def _generate_single_shot(
        self,
        shot_data: Dict[str, Any],
        index: int,
        prev_result: Optional[ShotGenerationResult],
        manifest: GenerationManifest,
    ) -> ShotGenerationResult:
        """生成单个镜头（含重试逻辑）"""
        result = ShotGenerationResult(
            shot_index=index + 1,
            shot_id=shot_data.get("id", f"shot_{index+1}"),
            status="failed",
            started_at=time.time(),
        )

        # 链式模式：注入上一镜头的帧
        if (
            self.config.generation_mode != ShotGenerationMode.INDEPENDENT
            and prev_result
            and prev_result.status == "completed"
        ):
            if self.config.pass_last_frame and prev_result.last_frame_path:
                shot_data["first_frame"] = prev_result.last_frame_path
            if self.config.pass_first_frame and prev_result.first_frame_path:
                shot_data["prev_first_frame"] = prev_result.first_frame_path

        # 重试
        last_error = None
        for attempt in range(self.config.max_retries_per_shot + 1):
            try:
                gen_result = self._generate_callback(
                    shot_data=shot_data,
                    index=index,
                    prev_result=prev_result,
                    config=self.config,
                )
                if isinstance(gen_result, ShotGenerationResult):
                    result = gen_result
                elif isinstance(gen_result, dict):
                    result = ShotGenerationResult(
                        shot_index=index + 1,
                        shot_id=shot_data.get("id", f"shot_{index+1}"),
                        status=gen_result.get("status", "completed"),
                        video_path=gen_result.get("video_path"),
                        first_frame_path=gen_result.get("first_frame_path"),
                        last_frame_path=gen_result.get("last_frame_path"),
                        duration_seconds=float(gen_result.get("duration_seconds", shot_data.get("duration", 5.0))),
                        seed=gen_result.get("seed", -1),
                        error=gen_result.get("error"),
                        started_at=result.started_at,
                        finished_at=time.time(),
                        metadata=gen_result.get("metadata", {}),
                    )
                else:
                    result.status = "completed"
                    result.video_path = str(gen_result)
                    result.duration_seconds = shot_data.get("duration", 5.0)

                result.finished_at = time.time()
                if result.status == "completed":
                    return result
                last_error = result.error or "生成失败"

            except Exception as e:
                last_error = str(e)
                logger.warning(f"镜头{index+1} 第{attempt+1}次尝试失败: {e}")

        result.status = "failed"
        result.error = last_error or "未知错误"
        result.finished_at = time.time()
        return result

    def _concatenate(self, manifest: GenerationManifest) -> GenerationManifest:
        """拼接成功的镜头"""
        video_paths = [
            r.video_path
            for r in manifest.shot_results
            if r.status == "completed" and r.video_path
        ]

        if not video_paths:
            manifest.errors.append("没有可拼接的视频")
            return manifest

        if not self._concat_callback:
            manifest.errors.append("未设置拼接回调，跳过拼接")
            return manifest

        try:
            output_path = self.config.concat_output_path or f"output_{manifest.manifest_id}.mp4"
            result_path = self._concat_callback(video_paths, output_path)
            manifest.output_video_path = result_path or output_path
        except Exception as e:
            manifest.errors.append(f"拼接失败: {e}")

        return manifest

    def _report_progress(self, completed: int, total: int, message: str):
        if self._progress_callback:
            try:
                self._progress_callback(completed, total, message)
            except Exception:
                pass

    def dry_run(self, shots: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        预演模式：不实际生成，只返回计划。

        返回: {"total_shots": N, "estimated_duration": X, "mode": ..., "shots": [...]}
        """
        prepared = self._prepare_shots(shots)
        total_duration = sum(s.get("duration", self.config.default_duration) for s in prepared)
        return {
            "project_name": self.config.project_name,
            "total_shots": len(prepared),
            "estimated_duration_seconds": total_duration,
            "generation_mode": self.config.generation_mode.value,
            "model_id": self.config.model_id,
            "auto_concat": self.config.auto_concat,
            "shots": [
                {"index": s["index"], "prompt": s.get("prompt", "")[:50], "duration": s.get("duration")}
                for s in prepared
            ],
            "warnings": self._validate(prepared),
        }

    def _validate(self, shots: List[Dict[str, Any]]) -> List[str]:
        """预演验证"""
        warnings = []
        for i, shot in enumerate(shots):
            if not shot.get("prompt"):
                warnings.append(f"镜头{i+1}: 提示词为空")
            dur = shot.get("duration", 0)
            if dur < 2:
                warnings.append(f"镜头{i+1}: 时长过短({dur}s)，建议至少2秒")
            if dur > 15:
                warnings.append(f"镜头{i+1}: 时长过长({dur}s)，H3建议不超过15秒")
        if self.config.generation_mode != ShotGenerationMode.INDEPENDENT and len(shots) < 2:
            warnings.append("链式生成模式需要至少2个镜头")
        return warnings
