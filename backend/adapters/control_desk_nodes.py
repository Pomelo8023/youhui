"""Fully isolated single-node H3 unified control desk.

This module owns the unified desk's state, validation, native resolution
profiles and hidden ComfyUI graph.  It deliberately does not import the H3
automation/director-workbench modules.  Only the established low-level H3
five-mode runtime is bundled inside this extension under unique node IDs.
"""



from __future__ import annotations

from utils.logger import get_logger
logger = get_logger("adapters.control_desk_nodes")


import json
import math
from pathlib import Path, PurePosixPath
import secrets
from typing import Any, Mapping

import folder_paths
from comfy_api.latest import io
from comfy_execution.graph_utils import GraphBuilder

from .core import (
    ASPECT_RATIOS,
    CAMERA_MOVEMENT_CHOICES,
    CAMERA_SPEED_CHOICES,
    MOTION_STRENGTH_CHOICES,
    NATIVE_H3_SCHEDULERS,
    SHOT_SIZE_CHOICES,
    build_output_prefix,
    build_production_profile,
)


BRAND = "Pomelo 柚绘"
CATEGORY = "Pomelo 柚绘/H3一体化总控台"
CONTROL_DESK_SCHEMA = "pomelo-manga/control-desk-v1.0"
PRODUCT_VERSION = "3.1"
MODES = ("T2VA", "I2VA", "FL2VA", "L2VA", "Ref2VA")
MODEL_PROFILES = ("standard", "fl2va_turbo_8")
# 解码与精修选项的字面值必须与 h3_five_mode_nodes 保持一致；本模块刻意不反向导入运行时模块。
DESK_DECODE_CHOICES = ("分块解码（推荐低显存）", "整幅解码")
DESK_DEFAULT_DECODE = "分块解码（推荐低显存）"
DESK_REFINE_CHOICES = ("关闭（标准一遍出片）", "开启（尾部抛光更细腻）")
DESK_DEFAULT_REFINE = "关闭（标准一遍出片）"
RESOLUTIONS = ("360p", "480p", "720p", "1080p")
MIN_DURATION_SECONDS = 2.0
MAX_DURATION_SECONDS = 15.0
DURATION_STEP_SECONDS = 0.1
STEPS = (8, 10, 12, 15, 20)
MIN_REFERENCE_SECONDS = 2.0
MAX_REFERENCE_SECONDS = 15.0
MAX_REFERENCE_TOTAL_SECONDS = 15.0
MAX_REFERENCE_FILES = 12
INPUT_STYLE_TO_MODE = {
    "natural": "标准导演（推荐）",
    "timeline": "时间轴分镜",
    "passthrough": "高级直通（原样使用）",
}
MODE_DIRECTORS = {
    "T2VA": "Pomelo_UCD_H3T2VABalancedChineseDirector",
    "I2VA": "Pomelo_UCD_H3I2VABalancedChineseDirector",
    "FL2VA": "Pomelo_UCD_H3FL2VABalancedChineseDirector",
    "L2VA": "Pomelo_UCD_H3L2VABalancedChineseDirector",
    "Ref2VA": "Pomelo_UCD_H3Ref2VABalancedChineseDirector",
}
MODE_GENERATORS = {
    "T2VA": "Pomelo_UCD_H3T2VABalancedGenerator",
    "I2VA": "Pomelo_UCD_H3I2VABalancedGenerator",
    "FL2VA": "Pomelo_UCD_H3FL2VABalancedGenerator",
    "L2VA": "Pomelo_UCD_H3L2VABalancedGenerator",
    "Ref2VA": "Pomelo_UCD_H3Ref2VABalancedGenerator",
}
IMAGE_ROLES = (
    "主角身份",
    "配角/对手",
    "场景环境",
    "服装造型",
    "关键道具",
    "表情状态",
    "画风材质",
    "光影色调",
    "分镜图/N宫格",
)
VIDEO_ROLES = ("动作与节奏", "运镜与剪辑", "人物动作")
AUDIO_ROLES = ("主角声线", "配角/对手声线", "旁白/第三角色声线")


def _display(name: str) -> str:
    return f"Pomelo_{name} | {BRAND}"


def _resolve_generation_plan(value: Any) -> str:
    """Translate the control-desk label to the scheduler code used by H3."""
    selected = str(value or "")
    try:
        return NATIVE_H3_SCHEDULERS[selected]
    except KeyError as error:
        raise ValueError(f"一体化总控台不支持的生成策略：{selected or '空'}") from error


def _slot(role: str) -> dict[str, Any]:
    return {
        "filename": "",
        "enabled": False,
        "role": role,
        "include_audio": False,
        "duration_seconds": 0.0,
        "bound_image_alias": "",
    }


def _default_director() -> dict[str, Any]:
    return {
        "schema": "pomelo-unified-control-desk/director-v1.0",
        "mode": "Ref2VA",
        "input_style": "natural",
        "prompt_text": "",
        "camera": {
            "shot_size": SHOT_SIZE_CHOICES[0],
            "movement": CAMERA_MOVEMENT_CHOICES[0],
            "speed": CAMERA_SPEED_CHOICES[0],
            "motion_strength": "自然",
            "n_grid": "不使用N宫格",
            "grid_order": "从左到右、从上到下",
        },
        "sound": {"enabled": True, "environment": "", "music": "", "dialogue": ""},
        "negative": "人物复制、脸部漂移、肢体变形、道具重复、画面闪烁、字幕和水印",
        "advanced_supplement": "",
        "production": {
            "aspect_ratio": "16:9 横屏",
            "resolution": "480p",
            "duration_seconds": 5,
            "steps": 12,
            "seed": -1,
            "gpu_profile": "自动检测GPU",
            "model_profile": "standard",
            "reference_quality": "match",
            "scheduler": "官方基准（推荐先测）",
        },
        "shot": {"project": "未命名项目", "episode": 1, "scene": 1, "shot": 1, "take": 1},
    }


def default_unified_control_desk_state() -> dict[str, Any]:
    return {
        "schema": CONTROL_DESK_SCHEMA,
        "product_version": PRODUCT_VERSION,
        "director": _default_director(),
        "assets": {
            "images": [_slot(role) for role in IMAGE_ROLES],
            "videos": [_slot(role) for role in VIDEO_ROLES],
            "audios": [_slot(role) for role in AUDIO_ROLES],
            "first_frame": _slot("首帧"),
            "last_frame": _slot("尾帧"),
        },
        "runtime": {
            "acceleration": "自动（推荐）",
            "decode_strategy": DESK_DEFAULT_DECODE,
            "refine_pass": DESK_DEFAULT_REFINE,
        },
        "ui": {"active_asset_tab": "images", "advanced_open": False},
        "outputs": [],
    }


DEFAULT_CONTROL_DESK_STATE_JSON = json.dumps(
    default_unified_control_desk_state(), ensure_ascii=False, separators=(",", ":"), sort_keys=True
)


def _bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    return str(value or "").strip().lower() not in {"", "0", "false", "off", "no", "禁止", "关闭"}


def _mapping(value: Any) -> Mapping[str, Any]:
    if isinstance(value, Mapping):
        return value
    try:
        parsed = json.loads(str(value or ""))
    except (TypeError, ValueError) as error:
        raise ValueError("一体化总控台状态不是有效JSON") from error
    if not isinstance(parsed, Mapping):
        raise ValueError("一体化总控台状态必须是JSON对象")
    return parsed


def _choice(value: Any, choices: tuple[str, ...], default: str, label: str, *, strict: bool = True) -> str:
    selected = str(value or default)
    if selected not in choices:
        if strict:
            raise ValueError(f"一体化总控台不支持的{label}：{selected or '空'}")
        # 非严格模式：不匹配时自动返回默认值，以前端提示词为准
        return default
    return selected


def _positive_int(value: Any, default: int) -> int:
    try:
        return max(1, int(value))
    except (TypeError, ValueError):
        return default


def _safe_filename(value: Any, label: str, *, required: bool = False) -> str:
    raw = str(value or "").strip().replace("\\", "/")
    if not raw:
        if required:
            raise ValueError(f"{label}尚未上传")
        return ""
    path = PurePosixPath(raw)
    if path.is_absolute() or ".." in path.parts or Path(raw).drive:
        raise ValueError(f"{label}只能使用ComfyUI输入目录中的已上传文件")
    if not folder_paths.exists_annotated_filepath(raw):
        raise ValueError(f"{label}文件不存在或已经移动：{raw}")
    return raw


def _normalise_slots(value: Any, roles: tuple[str, ...], label: str) -> list[dict[str, Any]]:
    source = value if isinstance(value, list) else []
    result: list[dict[str, Any]] = []
    for index, role in enumerate(roles):
        raw = source[index] if index < len(source) and isinstance(source[index], Mapping) else {}
        enabled = _bool(raw.get("enabled"))
        filename = _safe_filename(raw.get("filename"), f"{label}{index + 1}", required=enabled)
        result.append(
            {
                "filename": filename,
                "enabled": enabled and bool(filename),
                "role": str(raw.get("role") or role),
                "include_audio": _bool(raw.get("include_audio")),
                "duration_seconds": max(0.0, float(raw.get("duration_seconds") or 0.0)),
            }
        )
    return result


def _normalise_frame(value: Any, label: str) -> dict[str, Any]:
    raw = value if isinstance(value, Mapping) else {}
    enabled = _bool(raw.get("enabled"))
    filename = _safe_filename(raw.get("filename"), label, required=enabled)
    return {"filename": filename, "enabled": enabled and bool(filename), "role": label}


def _validate_reference_durations(items: list[dict[str, Any]], label: str) -> None:
    enabled = [item for item in items if item["enabled"]]
    measured = [item["duration_seconds"] for item in enabled if item["duration_seconds"] > 0]
    for index, item in enumerate(enabled, start=1):
        duration = item["duration_seconds"]
        if duration and not MIN_REFERENCE_SECONDS <= duration <= MAX_REFERENCE_SECONDS:
            raise ValueError(f"{label}{index}时长为{duration:.2f}秒；H3要求每段为2到15秒")
    if measured and len(measured) == len(enabled) and sum(measured) > MAX_REFERENCE_TOTAL_SECONDS + 1e-6:
        raise ValueError(f"{label}总时长不能超过15秒，当前为{sum(measured):.2f}秒")


def parse_unified_control_desk_state(value: Any = None) -> dict[str, Any]:
    raw = _mapping(DEFAULT_CONTROL_DESK_STATE_JSON if value is None or value == "" else value)
    if str(raw.get("schema") or CONTROL_DESK_SCHEMA) != CONTROL_DESK_SCHEMA:
        raise ValueError(f"不支持的一体化总控台状态版本：{raw.get('schema')}")
    defaults = default_unified_control_desk_state()
    source_director = raw.get("director") if isinstance(raw.get("director"), Mapping) else {}
    source_production = source_director.get("production") if isinstance(source_director.get("production"), Mapping) else {}
    source_camera = source_director.get("camera") if isinstance(source_director.get("camera"), Mapping) else {}
    source_sound = source_director.get("sound") if isinstance(source_director.get("sound"), Mapping) else {}
    source_shot = source_director.get("shot") if isinstance(source_director.get("shot"), Mapping) else {}
    production_defaults = defaults["director"]["production"]
    camera_defaults = defaults["director"]["camera"]

    mode = _choice(source_director.get("mode"), MODES, "Ref2VA", "生成模式")
    resolution = _choice(
        source_production.get("resolution"), RESOLUTIONS, "480p", "分辨率档位"
    )
    duration_value = source_production.get("duration_seconds")
    if duration_value is None or duration_value == "":
        duration_value = 5
    try:
        duration = float(duration_value)
    except (TypeError, ValueError) as error:
        raise ValueError("视频时长必须是2到15秒之间的数字") from error
    steps = int(source_production.get("steps") or 12)
    if not math.isfinite(duration) or not MIN_DURATION_SECONDS <= duration <= MAX_DURATION_SECONDS:
        raise ValueError("视频时长必须位于2到15秒之间")
    duration = round(
        math.floor(duration / DURATION_STEP_SECONDS + 0.5) * DURATION_STEP_SECONDS,
        1,
    )
    if steps not in STEPS:
        raise ValueError(f"一体化总控台只支持{STEPS}步")
    aspect = _choice(
        source_production.get("aspect_ratio"), tuple(ASPECT_RATIOS), "16:9 横屏", "画面比例"
    )
    scheduler = _choice(
        source_production.get("scheduler"), tuple(NATIVE_H3_SCHEDULERS),
        "官方基准（推荐先测）", "生成策略"
    )
    model_profile = _choice(
        source_production.get("model_profile"), MODEL_PROFILES,
        "standard", "模型路线"
    )
    if model_profile == "fl2va_turbo_8" and mode == "Ref2VA":
        raise ValueError("H3 FL2VA 8步Turbo模型不支持多参模式；请切换文生、首帧、首尾帧或尾帧模式")
    prompt = str(source_director.get("prompt_text") or "").strip()
    if not prompt:
        raise ValueError("请填写镜头内容")

    camera = {
        "shot_size": _choice(
            source_camera.get("shot_size"), tuple(SHOT_SIZE_CHOICES), camera_defaults["shot_size"], "景别"
        ),
        "movement": _choice(
            source_camera.get("movement"), tuple(CAMERA_MOVEMENT_CHOICES), camera_defaults["movement"], "运镜", strict=False
        ),
        "speed": _choice(
            source_camera.get("speed"), tuple(CAMERA_SPEED_CHOICES), camera_defaults["speed"], "镜头速度"
        ),
        "motion_strength": _choice(
            source_camera.get("motion_strength"), tuple(MOTION_STRENGTH_CHOICES),
            camera_defaults["motion_strength"], "动作幅度"
        ),
        "n_grid": str(source_camera.get("n_grid") or camera_defaults["n_grid"]),
        "grid_order": str(source_camera.get("grid_order") or camera_defaults["grid_order"]),
    }
    director = {
        "mode": mode,
        "input_style": str(source_director.get("input_style") or "natural"),
        "prompt_text": prompt,
        "camera": camera,
        "sound": {
            "enabled": _bool(source_sound.get("enabled", True)),
            "environment": str(source_sound.get("environment") or ""),
            "music": str(source_sound.get("music") or ""),
        },
        "negative": str(source_director.get("negative") or defaults["director"]["negative"]),
        "advanced_supplement": str(source_director.get("advanced_supplement") or ""),
        "production": {
            "aspect_ratio": aspect,
            "resolution": resolution,
            "duration_seconds": duration,
            "steps": steps,
            "seed": int(source_production.get("seed", -1)),
            "gpu_profile": str(source_production.get("gpu_profile") or production_defaults["gpu_profile"]),
            "model_profile": model_profile,
            "reference_quality": str(source_production.get("reference_quality") or "match"),
            "scheduler": scheduler,
        },
        "shot": {
            "project": str(source_shot.get("project") or "未命名项目"),
            "episode": _positive_int(source_shot.get("episode"), 1),
            "scene": _positive_int(source_shot.get("scene"), 1),
            "shot": _positive_int(source_shot.get("shot"), 1),
            "take": _positive_int(source_shot.get("take"), 1),
        },
    }

    assets_raw = raw.get("assets") if isinstance(raw.get("assets"), Mapping) else {}
    images = _normalise_slots(assets_raw.get("images"), IMAGE_ROLES, "参考图")
    videos = _normalise_slots(assets_raw.get("videos"), VIDEO_ROLES, "参考视频")
    audios = _normalise_slots(assets_raw.get("audios"), AUDIO_ROLES, "参考声音")
    first = _normalise_frame(assets_raw.get("first_frame"), "首帧")
    last = _normalise_frame(assets_raw.get("last_frame"), "尾帧")
    _validate_reference_durations(videos, "参考视频")
    _validate_reference_durations(audios, "参考声音")
    references = [item for item in (*images, *videos, *audios) if item["enabled"]]
    if len(references) > MAX_REFERENCE_FILES:
        raise ValueError("H3多参模式的图片、视频和声音合计不能超过12个文件")
    if mode == "I2VA" and not first["enabled"]:
        raise ValueError("首帧模式需要在素材栏上传并启用首帧")
    if mode == "FL2VA" and (not first["enabled"] or not last["enabled"]):
        raise ValueError("首尾帧模式需要同时上传并启用首帧与尾帧")
    if mode == "L2VA" and not last["enabled"]:
        raise ValueError("尾帧模式需要在素材栏上传并启用尾帧")
    if mode == "Ref2VA" and not references:
        raise ValueError("多参模式至少需要上传并启用一项图片、视频或声音参考素材")

    runtime_raw = raw.get("runtime") if isinstance(raw.get("runtime"), Mapping) else {}
    acceleration = str(runtime_raw.get("acceleration") or "自动（推荐）")
    if acceleration not in {"自动（推荐）", "启用", "禁止"}:
        acceleration = "自动（推荐）"
    decode_strategy = str(runtime_raw.get("decode_strategy") or DESK_DEFAULT_DECODE)
    if decode_strategy not in DESK_DECODE_CHOICES:
        decode_strategy = DESK_DEFAULT_DECODE
    refine_pass = str(runtime_raw.get("refine_pass") or DESK_DEFAULT_REFINE)
    if refine_pass not in DESK_REFINE_CHOICES:
        refine_pass = DESK_DEFAULT_REFINE
    ui_raw = raw.get("ui") if isinstance(raw.get("ui"), Mapping) else {}
    return {
        "schema": CONTROL_DESK_SCHEMA,
        "product_version": PRODUCT_VERSION,
        "director": director,
        "assets": {
            "images": images,
            "videos": videos,
            "audios": audios,
            "first_frame": first,
            "last_frame": last,
        },
        "runtime": {
            "acceleration": acceleration,
            "decode_strategy": decode_strategy,
            "refine_pass": refine_pass,
        },
        "ui": {
            "active_asset_tab": str(ui_raw.get("active_asset_tab") or "images"),
            "advanced_open": _bool(ui_raw.get("advanced_open")),
        },
    }


def build_unified_control_desk_graph(state: Mapping[str, Any]) -> tuple[dict[str, Any], tuple[Any, ...]]:
    graph = GraphBuilder()

    def node(class_type: str, node_id: str, **inputs: Any):
        return graph.node(class_type, id=f"unified_{node_id}", **inputs)

    director_state = state["director"]
    production = director_state["production"]
    shot = director_state["shot"]
    mode = str(director_state["mode"])
    model_profile = str(production.get("model_profile") or "standard")
    effective_steps = 8 if model_profile == "fl2va_turbo_8" else int(production["steps"])
    profile = build_production_profile(
        gpu=str(production["gpu_profile"]),
        duration_seconds=float(production["duration_seconds"]),
        steps=effective_steps,
        aspect_ratio=str(production["aspect_ratio"]),
        resolution=str(production["resolution"]),
        ref_image_size=str(production["reference_quality"]),
    )
    prefix = build_output_prefix(
        str(shot["project"]), int(shot["episode"]), int(shot["scene"]),
        int(shot["shot"]), int(shot["take"]), profile.duration_seconds, profile.steps
    )

    reference_pack = None
    if mode == "Ref2VA":
        image_inputs: dict[str, Any] = {}
        for index, item in enumerate(state["assets"]["images"], start=1):
            if not item["enabled"]:
                continue
            upload = node(
                "Pomelo_UCD_ReferenceImageUpload", f"image_upload_{index}", image=item["filename"],
                alias="", enabled=True
            )
            image_inputs[f"picture_{index}"] = upload.out(0)
        image_manager = node("Pomelo_UCD_H3FiveImageReferenceManager", "image_manager", **image_inputs)

        video_inputs: dict[str, Any] = {}
        for index, item in enumerate(state["assets"]["videos"], start=1):
            if not item["enabled"]:
                continue
            upload = node(
                "Pomelo_UCD_H3ReferenceVideoUpload", f"video_upload_{index}", video=item["filename"],
                enabled=True, include_audio=bool(item["include_audio"]), role=item["role"]
            )
            video_inputs[f"video_{index}"] = upload.out(0)
        video_manager = node("Pomelo_UCD_H3VideoReferenceManager", "video_manager", **video_inputs)

        audio_inputs: dict[str, Any] = {}
        for index, item in enumerate(state["assets"]["audios"], start=1):
            if not item["enabled"]:
                continue
            upload = node(
                "Pomelo_UCD_ReferenceAudioUpload", f"audio_upload_{index}", audio=item["filename"],
                bound_subject_alias=""
            )
            audio_inputs[f"audio_{index}"] = upload.out(0)
        audio_manager = node(
            "Pomelo_UCD_ThreeReferenceAudioManager", "audio_manager",
            enabled="启用" if audio_inputs else "禁止", **audio_inputs
        )
        full_manager = node(
            "Pomelo_UCD_H3FullReferenceManager", "full_reference_manager",
            image_pack=image_manager.out(0), video_pack=video_manager.out(0), audio_pack=audio_manager.out(0)
        )
        reference_pack = full_manager.out(0)

    camera = director_state["camera"]
    sound = director_state["sound"]
    director_inputs: dict[str, Any] = {
        "duration_seconds": float(production["duration_seconds"]),
        "input_mode": INPUT_STYLE_TO_MODE.get(str(director_state.get("input_style")), "标准导演（推荐）"),
        "content": str(director_state["prompt_text"]),
        "overall_soundscape": str(sound.get("environment") or ""),
        "non_diegetic_music": str(sound.get("music") or ""),
        "constraints": str(director_state.get("negative") or ""),
        "advanced_supplement": str(director_state.get("advanced_supplement") or ""),
        "shot_size": str(camera["shot_size"]),
        "camera_movement": str(camera["movement"]),
        "camera_speed": str(camera["speed"]),
        "motion_strength": str(camera["motion_strength"]),
    }
    if mode == "Ref2VA":
        director_inputs.update(
            reference_pack=reference_pack,
            n_grid=str(camera.get("n_grid") or "不使用N宫格"),
            grid_order=str(camera.get("grid_order") or "从左到右、从上到下"),
        )
    director = node(MODE_DIRECTORS[mode], "prompt_director", **director_inputs)
    runtime = node(
        "Pomelo_UCD_H3RuntimeCore", "runtime", gpu_profile=str(production["gpu_profile"]),
        mode=mode, acceleration=state["runtime"]["acceleration"],
        inference_profile=model_profile,
        decode_strategy=str(state["runtime"].get("decode_strategy") or DESK_DEFAULT_DECODE),
        refine_pass=str(state["runtime"].get("refine_pass") or DESK_DEFAULT_REFINE),
    )

    generator_inputs: dict[str, Any] = {
        "runtime": runtime.out(0),
        "prompt": director.out(0),
        "width": int(profile.width),
        "height": int(profile.height),
        "length": int(profile.frames),
        "steps": int(profile.steps),
        "generation_plan": _resolve_generation_plan(production["scheduler"]),
        "filename_prefix": prefix,
        "seed": int(production["seed"]) if int(production["seed"]) >= 0 else secrets.randbits(64),
    }
    if mode in {"I2VA", "FL2VA"}:
        first = node(
            "Pomelo_UCD_H3KeyframeUpload", "first_frame_upload",
            image=state["assets"]["first_frame"]["filename"]
        )
        generator_inputs["first_frame"] = first.out(0)
    if mode in {"L2VA", "FL2VA"}:
        last = node(
            "Pomelo_UCD_H3KeyframeUpload", "last_frame_upload",
            image=state["assets"]["last_frame"]["filename"]
        )
        generator_inputs["last_frame"] = last.out(0)
    if mode == "Ref2VA":
        generator_inputs["reference_pack"] = reference_pack
        generator_inputs["reference_size"] = str(production["reference_quality"])

    generator = node(MODE_GENERATORS[mode], "generator", **generator_inputs)
    duration_trim = node(
        "Pomelo_UCD_H3DurationTrim", "duration_trim",
        images=generator.out(1), audio=generator.out(2),
        target_seconds=float(production["duration_seconds"]),
        generation_report=generator.out(3),
    )
    exporter = node(
        "Pomelo_UCD_H3QualityMasterExporter", "quality_master_exporter",
        images=duration_trim.out(0), audio=duration_trim.out(1), filename_prefix=prefix
    )
    return graph.finalize(), (
        exporter.out(0), duration_trim.out(0), duration_trim.out(1), duration_trim.out(2)
    )


class PomeloH3UnifiedControlDesk(io.ComfyNode):
    """The one public node for the independent H3 unified control desk."""

    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="Pomelo_H3UnifiedControlDesk",
            display_name=_display("H3一体化总控台"),
            category=CATEGORY,
            description="独立的一体化 H3 五模式工作台；状态、分辨率和执行图不依赖任何其他工作台。",
            search_aliases=["Pomelo总控台", "一体化导演台", "H3工作台"],
            inputs=[
                io.String.Input(
                    "ui_state", display_name="总控台状态（由界面保存）", multiline=True,
                    default=DEFAULT_CONTROL_DESK_STATE_JSON, advanced=True, socketless=True,
                    tooltip="只保存参数、相对输入文件名和相对输出记录，不保存媒体内容、密钥或绝对路径。"
                )
            ],
            outputs=[
                io.Video.Output(id="video", display_name="最终视频"),
                io.Image.Output(id="images", display_name="成片画面"),
                io.Audio.Output(id="audio", display_name="成片声音"),
                io.String.Output(id="report", display_name="生成报告"),
            ],
            is_output_node=True,
            not_idempotent=True,
            enable_expand=True,
        )

    @classmethod
    def execute(cls, ui_state: str = DEFAULT_CONTROL_DESK_STATE_JSON):
        state = parse_unified_control_desk_state(ui_state)
        graph, outputs = build_unified_control_desk_graph(state)
        return io.NodeOutput(*outputs, expand=graph)


UNIFIED_CONTROL_DESK_NODE_CLASSES = [PomeloH3UnifiedControlDesk]


__all__ = [
    "CONTROL_DESK_SCHEMA",
    "DEFAULT_CONTROL_DESK_STATE_JSON",
    "PRODUCT_VERSION",
    "MODEL_PROFILES",
    "RESOLUTIONS",
    "MIN_DURATION_SECONDS",
    "MAX_DURATION_SECONDS",
    "UNIFIED_CONTROL_DESK_NODE_CLASSES",
    "build_unified_control_desk_graph",
    "default_unified_control_desk_state",
    "parse_unified_control_desk_state",
]
