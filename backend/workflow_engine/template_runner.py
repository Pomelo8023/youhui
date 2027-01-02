# -*- coding: utf-8 -*-
"""
柚绘 - 通用模板执行器

一个模型能不能跑，不取决于适配器写了多少 if/elif，而取决于：
  1. 库里有它的模板（model_id 对得上）
  2. 模板声明了 io（认不认提示词/参考图/首尾帧/尺寸/时长）
  3. 参数按 io 翻译成模板入参，注入，提交，取回结果

这个类只做上面四件事。加新模型 = 加模板（+可选 io 覆盖），不改代码。
"""

from __future__ import annotations

import logging
import random
from typing import Any, Dict, List, Optional, Tuple

from workflow_engine.template_io import TemplateIO, derive_io, encode_media

log = logging.getLogger(__name__)

TIER_ORDER = {"fast": 0, "standard": 1, "high_quality": 2}

# 按用户给的素材判断"这一镜想干什么"，再给路径名对得上的模板加分
INTENT_KEYWORDS = {
    "text": ("t2i", "t2v", "text", "basic", "turbo", "fast", "simple"),
    "first": ("i2v", "fl2v", "first", "keyframe", "flf", "last"),
    "ref": ("ref", "edit", "swap", "style", "lora", "control", "character", "view", "expand"),
}
TEXT_UNFRIENDLY = ("swap", "faceswap", "edit", "expand", "view", "style", "lora", "control",
                   "character", "relight", "seethrough")


def _intent_bonus(template_id: str, intent: str) -> int:
    path = (template_id or "").lower()
    bonus = 40 if any(k in path for k in INTENT_KEYWORDS.get(intent, ())) else 0
    # 柚绘自己校过的标准模板优先于上游原样导入的
    if "youhui" in path:
        bonus += 15
    if intent == "ref" and any(k in path for k in ("edit", "ref", "swap")):
        bonus += 20
    if intent == "text" and any(k in path for k in TEXT_UNFRIENDLY):
        bonus -= 40
    return bonus


class TemplateResolutionError(RuntimeError):
    """找不到能接住这组参数的模板"""


class TemplateRunner:
    def __init__(self, model_id: str, comfyui_url: str = "",
                 template_ids: Optional[List[str]] = None,
                 default_template_id: str = ""):
        self.model_id = model_id
        self.comfyui_url = comfyui_url
        self._template_ids = template_ids
        self.default_template_id = str(default_template_id or "")

    # ------------------------------------------------------------------
    # 模板索引
    # ------------------------------------------------------------------
    def _manager(self):
        from workflow_engine.workflow_manager import get_workflow_manager
        return get_workflow_manager()

    def candidates(self) -> List[Tuple[str, Dict[str, Any], TemplateIO]]:
        """该模型下所有可执行模板 + 各自 io"""
        manager = self._manager()
        out: List[Tuple[str, Dict[str, Any], TemplateIO]] = []
        if self._template_ids:
            for tid in self._template_ids:
                template = manager.get_template(tid)
                if template:
                    patched, io, _mapping = self._effective(template)
                    out.append((tid, patched, io))
            return out

        for item in manager.list_templates():
            tid = item.get("id") or ""
            # 目录归属也算：历史模板有 model_id 写成 minimax-h3-local 但放在 minimax-h3/ 下的
            if item.get("model_id") != self.model_id and not tid.startswith(f"{self.model_id}/"):
                continue
            if not item.get("executable", True):
                continue
            template = manager.get_template(tid)
            if not template:
                continue
            _patched, io, _mapping = self._effective(template)
            out.append((tid, _patched, io))
        return out

    def resolve(self, params: Dict[str, Any]) -> Tuple[str, Dict[str, Any]]:
        """按参数选最贴合的模板"""
        explicit = params.get("workflow_id")
        if explicit:
            template = self._manager().get_template(str(explicit))
            if not template:
                raise TemplateResolutionError(f"模板不存在: {explicit}")
            if template.get("executable") is False:
                reason = (template.get("blocked_reason") or ["工作流连线不完整"])[0]
                raise TemplateResolutionError(f"模板 {explicit} 不能执行：{reason}")
            return str(explicit), template

        candidates = self.candidates()
        if not candidates:
            raise TemplateResolutionError(
                f"模型 {self.model_id} 下没有可执行的模板（检查 workflow_templates/{self.model_id}/）"
            )

        extra = params.get("extra_params") or {}
        want_tier = str(extra.get("tier") or extra.get("quality") or "").lower()

        scored: List[Tuple[int, int, float, str, Dict[str, Any]]] = []
        for tid, template, io in candidates:
            score = io.score(params)
            if score <= -1000:
                continue
            score += _intent_bonus(tid, io.intent(params))
            if self.default_template_id and tid == self.default_template_id:
                score += 35
            tier = str(template.get("tier") or "standard")
            if want_tier in TIER_ORDER:
                tier_penalty = abs(TIER_ORDER.get(tier, 1) - TIER_ORDER[want_tier])
            else:
                # 没点名档位就默认标准档，别一上来给用户最贵的那档
                tier_penalty = abs(TIER_ORDER.get(tier, 1) - TIER_ORDER["standard"]) // 2
            cost = float(((template.get("contract") or {}).get("cost") or {}).get("score", 0) or 0)
            scored.append((score, -tier_penalty, -cost, tid, template))

        if not scored:
            reasons = sorted({reason for _tid, _tpl, io in candidates for reason in io.missing_support(params)})
            detail = "；".join(reasons) if reasons else "没有模板能接住这组参数"
            raise TemplateResolutionError(f"模型 {self.model_id} 无法生成：{detail}")

        scored.sort(reverse=True)
        best_score, _tp, _cost, tid, template = scored[0]
        if best_score <= -100:
            io = derive_io(template)
            need = []
            if io.ref_images:
                need.append("参考图")
            if io.first_frame:
                need.append("首帧")
            if io.last_frame:
                need.append("尾帧")
            raise TemplateResolutionError(
                f"模型 {self.model_id} 的模板都需要{('、'.join(need) or '素材')}才能跑，这次没给"
            )
        log.info("[TemplateRunner] %s 选中模板 %s (匹配分 %d)", self.model_id, tid, best_score)
        return tid, template

    # ------------------------------------------------------------------
    # 参数翻译
    # ------------------------------------------------------------------
    def _effective(self, template: Dict[str, Any]) -> Tuple[Dict[str, Any], TemplateIO, Dict[str, Any]]:
        """补齐映射后的 (模板, io, 映射)；老模板缺 width/steps 这类入口时分辨得出来

        老家族模板（wan2.2 / ltx）还是位置式控件，得先归位成具名输入，
        才能按名字补映射、按名字注入；ComfyUI 不在线时归位不生效，行为和以前一致。
        """
        from workflow_engine.template_io import supplement_mapping

        workflow = template.get("workflow") or {}
        original_mapping = template.get("param_mapping") or {}
        declared_io = template.get("io") if isinstance(template.get("io"), dict) else {}
        wanted: List[str] = []
        if declared_io.get("seed") is not False:
            wanted.append("seed")
        if declared_io.get("steps") is not False:
            wanted.append("steps")
        if declared_io.get("size") is not False:
            wanted.extend(["width", "height"])
        if declared_io.get("frames") is not False and declared_io.get("duration") is not False:
            wanted.append("length")
        mapping = supplement_mapping(workflow, original_mapping, wanted=tuple(wanted))
        patched = dict(template)
        if mapping != original_mapping:
            patched["param_mapping"] = mapping
        return patched, derive_io(patched), mapping

    def _normalize_workflow(self, template: Dict[str, Any]) -> Dict[str, Any]:
        """位置式控件先归位；拿不到控件表就原样返回（由执行器再兜一次）"""
        from workflow_engine.widget_normalizer import has_positional_widgets, normalize

        workflow = template.get("workflow") or {}
        if not has_positional_widgets(workflow):
            return workflow
        try:
            from workflow_engine.widget_schema import ComfySchemaProvider

            fixed, warns, _count = normalize(workflow, schema_provider=ComfySchemaProvider(self.comfyui_url))
            for item in warns[:3]:
                log.debug("[TemplateRunner] 控件归位: %s", item)
            return fixed
        except Exception as exc:  # noqa: BLE001
            log.debug("[TemplateRunner] 控件归位跳过: %s", exc)
            return workflow

    def prepare(self, template: Dict[str, Any], params: Dict[str, Any]) -> Tuple[Dict[str, Any], List[str]]:
        from utils.comfy_media import duration_to_frames

        template, io, mapping = self._effective(template)
        prepared = dict(params)
        notes: List[str] = []

        if io.size:
            width, height = self._target_size(prepared)
            prepared["width"] = width
            prepared["height"] = height
        if io.frames:
            duration = float(prepared.get("duration") or 5)
            if io.fps and float(io.fps) > 0:
                # 模板显式声明帧率：按 秒数 × fps 精确换算（4 帧对齐），
                # 不走 24fps+4 的默认换算，避免轻量视频模型帧数爆炸。
                frames = int(round(duration * float(io.fps) / 4.0)) * 4
                frames = max(4, int(io.min_frames or 16), frames)
            else:
                frames = duration_to_frames(duration)
            prepared["length"] = frames
            prepared["frames"] = frames
        if io.duration:
            prepared["duration"] = int(prepared.get("duration") or 5)
        if prepared.get("seed") in (None, -1):
            prepared["seed"] = random.randint(0, 2 ** 31 - 1)

        try:
            extra, media_notes = encode_media(io, prepared, self.comfyui_url, set(mapping))
        except Exception as exc:  # noqa: BLE001
            # 素材传不上去就别提交：否则跑出来的是一镜"没有参考"的废片
            raise TemplateResolutionError(f"素材上传失败：{exc}") from exc
        prepared.update(extra)
        notes.extend(media_notes)
        for note in notes:
            log.info("[TemplateRunner] %s", note)
        return prepared, notes

    @staticmethod
    def _target_size(params: Dict[str, Any]) -> Tuple[int, int]:
        """宽高：显式给了就用；否则按 resolution + 画幅换算"""
        from utils.comfy_media import resolution_to_size

        width, height = params.get("width"), params.get("height")
        if isinstance(width, int) and isinstance(height, int) and width > 0 and height > 0:
            return width, height

        aspect = str(params.get("aspect_ratio")
                     or (params.get("extra_params") or {}).get("aspect_ratio") or "").lower()
        if "1:1" in aspect or aspect in ("square", "方形"):
            side = resolution_to_size(params.get("resolution"))[0]
            return side, side
        # 默认竖屏（短剧），16:9 / 4:3 / 3:2 走横屏
        portrait = not any(key in aspect for key in ("16:9", "4:3", "3:2", "21:9", "landscape"))
        return resolution_to_size(params.get("resolution"), portrait=portrait)

    # ------------------------------------------------------------------
    # 执行
    # ------------------------------------------------------------------
    def submit(self, params: Dict[str, Any], progress_callback=None) -> Dict[str, Any]:
        """提交到 ComfyUI；返回 ok/error/template_id/prompt_id/executor/output_mapping/notes"""
        try:
            template_id, template = self.resolve(params)
        except TemplateResolutionError as exc:
            return {"ok": False, "error": str(exc)}

        # 位置式控件先归位，后面的"按名字补映射/注入"才有落点
        normalized = self._normalize_workflow(template)
        template = {**template, "workflow": normalized}

        try:
            prepared, notes = self.prepare(template, params)
        except TemplateResolutionError as exc:
            return {"ok": False, "error": str(exc), "template_id": template_id}
        except Exception as exc:  # noqa: BLE001
            log.error("[TemplateRunner] 参数准备失败: %s", exc)
            return {"ok": False, "error": f"参数准备失败：{exc}", "template_id": template_id}

        try:
            from core.config import get_config
            from core.preflight import preflight_template

            cfg = get_config()
            check = preflight_template(template, cfg.comfyui_url, cfg.comfyui_path or "")
            if not check.get("ok"):
                return {"ok": False, "error": check.get("message") or "工作流预检未通过",
                        "template_id": template_id}
        except Exception as exc:  # noqa: BLE001
            log.debug("[TemplateRunner] 预检跳过: %s", exc)

        try:
            from workflow_engine.workflow_engine import LocalWorkflowExecutor, ParamInjector

            template, _io, mapping = self._effective(template)
            injector = ParamInjector(mapping)
            workflow = injector.inject(template.get("workflow") or {}, prepared)
            executor = LocalWorkflowExecutor(self.comfyui_url)
            result = executor.submit(workflow)
        except Exception as exc:  # noqa: BLE001
            log.error("[TemplateRunner] 提交失败: %s", exc)
            return {"ok": False, "error": str(exc), "template_id": template_id}

        if not result.get("success"):
            return {"ok": False, "error": result.get("error") or "提交失败", "template_id": template_id}

        return {
            "ok": True,
            "error": "",
            "template_id": template_id,
            "prompt_id": result.get("prompt_id", ""),
            "executor": executor,
            "output_mapping": template.get("output_mapping") or {},
            "params": prepared,
            "notes": notes,
        }


STATUS_MAP = {
    "success": "completed",
    "completed": "completed",
    "error": "failed",
    "failed": "failed",
    "cancelled": "cancelled",
    "waiting": "queued",
    "generating": "running",
    "running": "running",
}


def map_status(raw: str) -> str:
    return STATUS_MAP.get(str(raw or ""), str(raw or "running"))
