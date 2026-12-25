# -*- coding: utf-8 -*-
"""
柚绘 - 剧本智能提取API
一键完成：剧本输入 → 角色卡提取 → 参考图生成 → 分镜绑定
"""
import logging
from typing import Optional, List, Dict, Any
from fastapi import APIRouter, HTTPException
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from modules.characters.character_extractor import get_character_extractor, CharacterExtractor
from modules.characters.llm_client import build_client, LLMError
from modules.characters.reference_generator import get_reference_generator
from modules.characters.shot_binder import get_shot_binder
from modules.characters.consistency_injector import get_consistency_injector
from modules.characters.voice_manager import get_voice_manager
from modules.characters.face_consistency import get_face_consistency_checker
from modules.characters.prompt_builder import get_h3_prompt_builder, CharacterState
from modules.characters.frame_relay import get_frame_relay_manager
from modules.characters.script_consistency_checker import get_script_consistency_checker
from modules.characters.reference_numbering import get_reference_numbering
from modules.characters.turnaround_sheet import get_turnaround_generator
from modules.characters.voice_binding import get_voice_binding_manager
from modules.characters.style_templates import get_style_library
from modules.characters.cost_calculator import get_cost_calculator
from modules.characters.script_importer import get_script_importer
from modules.characters.jianying_exporter import get_jianying_exporter
from modules.characters.asset_fingerprints import get_asset_fingerprint_system
from modules.characters.script_validator import get_script_validator
from modules.characters.generation_admission import get_generation_admission
from modules.characters.prompt_rules import get_prompt_rules
from modules.characters.grid_layout import get_grid_generator
from modules.characters.episode_planner import get_episode_planner
from modules.characters.presentation_bundle import get_presentation_exporter
from modules.characters.director_desk import get_director_desk
from modules.characters.memory_system import get_memory

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/script-intel", tags=["剧本智能提取"])


class ExtractRequest(BaseModel):
    script_text: str = Field(..., description="剧本/小说文本", min_length=10)
    auto_generate_references: bool = Field(False, description="是否自动生成角色参考图")
    angles: Optional[List[str]] = Field(None, description="生成角度：front/side/half")


class GenerateReferencesRequest(BaseModel):
    characters: List[Dict[str, Any]] = Field(..., description="角色卡列表")
    angles: Optional[List[str]] = Field(None, description="生成角度")


class BindRequest(BaseModel):
    shots: List[Dict[str, Any]] = Field(..., description="分镜列表")
    characters: List[Dict[str, Any]] = Field(..., description="角色卡列表")
    scenes: List[Dict[str, Any]] = Field(default_factory=list, description="场景卡列表")
    props: List[Dict[str, Any]] = Field(default_factory=list, description="道具卡列表")


class InjectConsistencyRequest(BaseModel):
    """一致性注入请求"""
    prompt: str = Field(..., description="原始提示词")
    characters: List[Dict[str, Any]] = Field(default_factory=list, description="出场角色卡")
    scene: Optional[Dict[str, Any]] = Field(None, description="场景卡")
    props: List[Dict[str, Any]] = Field(default_factory=list, description="道具卡")
    backend: str = Field("auto", description="后端类型: auto/agnes/comfyui")


class OneClickRequest(BaseModel):
    """一键成片请求"""
    shots: List[Dict[str, Any]] = Field(..., description="分镜列表")
    generate_references: bool = Field(True, description="是否生成角色参考图")
    match_voices: bool = Field(True, description="是否自动匹配音色")
    auto_bind: bool = Field(True, description="是否自动绑定分镜")
    angles: Optional[List[str]] = Field(None, description="参考图角度")


class FullPipelineRequest(BaseModel):
    """全流程请求：提取+生成+绑定"""
    script_text: str = Field(..., description="剧本/小说文本")
    shots: Optional[List[Dict[str, Any]]] = Field(None, description="已有分镜（不提供则只提取不绑定）")
    generate_references: bool = Field(True, description="是否生成参考图")
    angles: Optional[List[str]] = Field(None, description="生成角度")


class AnalyzeRequest(BaseModel):
    """剧本分析的统一入口：云端主、本地副，前端只需要发文本。"""
    text: str = Field(..., description="剧本正文")
    provider: str = Field("auto", description="auto / cloud / local")
    base_url: str = Field("", description="OpenAI 兼容地址，local 默认 Ollama")
    api_key: str = Field("", description="云端密钥，本地留空")
    model: str = Field("", description="模型名，local 默认 qwen2.5:7b")
    auto_generate_references: bool = Field(False, description="是否顺带生成参考图")


def _provider_chain(provider: str) -> list:
    """auto = 云端优先、本地兜底；显式指定只试那一个。"""
    if provider in ("cloud", "local"):
        return [provider]
    return ["cloud", "local"]


@router.post("/analyze")
async def analyze_script(request: AnalyzeRequest):
    """
    一个按钮背后的接口：返回统一结构的角色/场景/道具草稿。

    约定：
    - 结果永远是草稿（draft=True），由前端确认后才入素材库
    - 全部 provider 都失败时退到正则兜底，degraded=True 并给出原因
    """
    if not (request.text or "").strip():
        raise HTTPException(status_code=400, detail="剧本是空的")

    errors = []
    for name in _provider_chain(request.provider):
        try:
            client, used = build_client(
                name,
                base_url=request.base_url,
                api_key=request.api_key,
                model=request.model,
            )
            extractor = CharacterExtractor(llm_client=client)
            # LLM 调用是同步 httpx（最长 120s），丢线程池，别把事件循环卡死
            result = await run_in_threadpool(extractor.extract, request.text)
            if not result.characters:
                raise LLMError("模型没有识别出角色")
        except Exception as e:  # 单个 provider 失败不影响下一个
            logger.warning("分析 provider=%s 失败: %s", name, e)
            errors.append(f"{name}: {e}")
            continue

        data = result.to_dict()
        if request.auto_generate_references and result.characters:
            generator = get_reference_generator()
            refs = await run_in_threadpool(
                generator.generate_for_all, data["characters"], None
            )
            for char in data["characters"]:
                if char["name"] in refs:
                    char["reference_images"] = refs[char["name"]]

        return {
            "success": True,
            "provider_used": used,
            "degraded": False,
            "draft": True,
            "data": data,
        }

    # 全军覆没：正则兜底，只给角色名
    extractor = CharacterExtractor(llm_client=None)
    fallback = await run_in_threadpool(extractor.extract_with_fallback, request.text)
    return {
        "success": True,
        "provider_used": "regex",
        "degraded": True,
        "draft": True,
        "message": "只在本地规则下识别到角色名，外貌/声音描述需要自己补：" + "；".join(errors[-2:]),
        "data": fallback.to_dict(),
    }


@router.post("/extract")
async def extract_characters(request: ExtractRequest):
    """从剧本中提取角色卡、场景卡、道具卡"""
    try:
        extractor = get_character_extractor()
        result = await run_in_threadpool(extractor.extract_with_fallback, request.script_text)

        response = result.to_dict()

        # 如果要求自动生成参考图
        if request.auto_generate_references and result.characters:
            generator = get_reference_generator()
            char_dicts = [c.to_dict() for c in result.characters]
            all_refs = await run_in_threadpool(
                generator.generate_for_all, char_dicts, request.angles
            )
            # 把参考图路径写回角色卡
            for char in response["characters"]:
                name = char["name"]
                if name in all_refs:
                    char["reference_images"] = [
                        (r.image_url or r.image_path) for r in all_refs[name] if r.success
                    ]

        return {"success": True, "data": response}
    except Exception as e:
        logger.error(f"角色提取失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"提取失败: {str(e)}")


@router.post("/generate-references")
async def generate_references(request: GenerateReferencesRequest):
    """为角色卡生成参考图"""
    try:
        generator = get_reference_generator()
        all_refs = await run_in_threadpool(
            generator.generate_for_all, request.characters, request.angles
        )

        # 格式化结果
        result = {}
        for name, refs in all_refs.items():
            result[name] = [
                {
                    "angle": r.angle,
                    "angle_name": r.angle_name,
                    "image_path": r.image_path,
                    "image_url": r.image_url,
                    "success": r.success,
                    "error": r.error,
                }
                for r in refs
            ]
        return {"success": True, "data": result}
    except Exception as e:
        logger.error(f"生成参考图失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"生成失败: {str(e)}")


@router.post("/bind-shots")
async def bind_shots(request: BindRequest):
    """将角色/场景/道具与分镜绑定，生成一致性锁定的分镜"""
    try:
        binder = get_shot_binder()
        bound = binder.bind(request.shots, request.characters, request.scenes, request.props)
        return {
            "success": True,
            "data": {
                "shots": [b.to_dict() for b in bound],
                "total": len(bound),
            }
        }
    except Exception as e:
        logger.error(f"分镜绑定失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"绑定失败: {str(e)}")


@router.post("/inject-consistency")
async def inject_consistency(request: InjectConsistencyRequest):
    """
    一致性注入：把角色参考图、场景参考图注入到生成参数中。
    返回增强后的提示词、参考图列表、生成模式。
    """
    try:
        injector = get_consistency_injector()
        result = injector.inject(
            prompt=request.prompt,
            characters=request.characters,
            scene=request.scene,
            props=request.props,
            backend=request.backend,
        )
        return {"success": True, "data": result.to_dict()}
    except Exception as e:
        logger.error(f"一致性注入失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"注入失败: {str(e)}")


@router.get("/voices")
async def list_voices(gender: Optional[str] = None):
    """列出可用音色"""
    try:
        manager = get_voice_manager()
        voices = manager.list_voices(gender)
        return {"success": True, "data": [v.to_dict() for v in voices]}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


class MatchVoicesRequest(BaseModel):
    characters: List[Dict[str, Any]] = Field(default_factory=list)


@router.post("/match-voices")
async def match_voices(request: MatchVoicesRequest):
    """为所有角色自动匹配音色"""
    try:
        manager = get_voice_manager()
        result = manager.assign_voices_to_all(request.characters)
        return {"success": True, "data": result}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


class CheckConsistencyRequest(BaseModel):
    shots: List[Dict[str, Any]] = Field(default_factory=list)
    characters: List[Dict[str, Any]] = Field(default_factory=list)
    generated_images_dir: Optional[str] = None
    threshold: float = 0.65


@router.post("/check-consistency")
async def check_consistency(request: CheckConsistencyRequest):
    """校验生成视频的角色脸一致性"""
    try:
        checker = get_face_consistency_checker()
        checker.threshold = request.threshold
        results = checker.check_all(request.shots, request.characters, request.generated_images_dir)
        failed = checker.get_failed_shots(results)
        return {
            "success": True,
            "data": {
                "results": [r.to_dict() for r in results],
                "total": len(results),
                "passed": len([r for r in results if r.passed]),
                "failed": len(failed),
                "failed_shot_ids": failed,
            }
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/full-pipeline")
async def full_pipeline(request: FullPipelineRequest):
    """
    全流程一键处理：
    1. 从剧本提取角色/场景/道具
    2. 生成角色参考图
    3. 与分镜绑定（如果提供了分镜）
    """
    try:
        # 1. 提取
        extractor = get_character_extractor()
        extraction = await run_in_threadpool(
            extractor.extract_with_fallback, request.script_text
        )
        char_dicts = [c.to_dict() for c in extraction.characters]
        scene_dicts = [s.to_dict() for s in extraction.scenes]
        prop_dicts = [p.to_dict() for p in extraction.props]

        # 2. 生成参考图
        if request.generate_references and char_dicts:
            generator = get_reference_generator()
            all_refs = await run_in_threadpool(
                generator.generate_for_all, char_dicts, request.angles
            )
            for char in char_dicts:
                name = char["name"]
                if name in all_refs:
                    char["reference_images"] = [
                        (r.image_url or r.image_path) for r in all_refs[name] if r.success
                    ]

        # 3. 绑定分镜
        bound_shots = []
        if request.shots:
            binder = get_shot_binder()
            bound = binder.bind(request.shots, char_dicts, scene_dicts, prop_dicts)
            bound_shots = [b.to_dict() for b in bound]

        return {
            "success": True,
            "data": {
                "summary": extraction.summary,
                "characters": char_dicts,
                "scenes": scene_dicts,
                "props": prop_dicts,
                "bound_shots": bound_shots,
            }
        }
    except Exception as e:
        logger.error(f"全流程处理失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"处理失败: {str(e)}")


@router.post("/one-click")
async def one_click_production(request: OneClickRequest):
    """
    一键成片：自动完成 提取角色→生成参考图→匹配音色→绑定分镜 全流程。
    返回处理后的角色和分镜，前端可直接触发批量生成。
    """
    try:
        steps = []
        steps.append({"step": "collect_script", "status": "running"})

        # 1. 收集剧本文本
        script_text = "\n".join([
            (s.get("prompt", "") or "") + " " + (s.get("dialogue", "") or "")
            for s in request.shots
        ])
        if not script_text.strip():
            raise HTTPException(status_code=400, detail="分镜内容为空，请先添加分镜")

        # 2. 提取角色/场景/道具
        steps.append({"step": "extract_characters", "status": "running"})
        extractor = get_character_extractor()
        extraction = await run_in_threadpool(
            extractor.extract_with_fallback, script_text
        )
        char_dicts = [c.to_dict() for c in extraction.characters]
        scene_dicts = [s.to_dict() for s in extraction.scenes]
        prop_dicts = [p.to_dict() for p in extraction.props]
        steps[-1]["status"] = "done"
        steps[-1]["count"] = len(char_dicts)

        if not char_dicts:
            return {
                "success": False,
                "detail": "未提取到角色，请检查剧本内容是否包含角色对话或描述",
                "data": {"steps": steps, "characters": [], "shots": []}
            }

        # 3. 生成角色参考图
        if request.generate_references:
            steps.append({"step": "generate_references", "status": "running"})
            try:
                generator = get_reference_generator()
                all_refs = await run_in_threadpool(
                    generator.generate_for_all, char_dicts, request.angles
                )
                for char in char_dicts:
                    name = char["name"]
                    if name in all_refs:
                        char["reference_images"] = [
                            (r.image_url or r.image_path) for r in all_refs[name] if r.success
                        ]
                steps[-1]["status"] = "done"
                steps[-1]["count"] = sum(len(v) for v in all_refs.values())
            except Exception as e:
                logger.warning(f"生成参考图失败（不影响后续）: {e}")
                steps[-1]["status"] = "skipped"
                steps[-1]["error"] = str(e)

        # 4. 匹配音色
        if request.match_voices:
            steps.append({"step": "match_voices", "status": "running"})
            try:
                voice_manager = get_voice_manager()
                voice_manager.assign_voices_to_all(char_dicts)
                steps[-1]["status"] = "done"
            except Exception as e:
                logger.warning(f"匹配音色失败（不影响后续）: {e}")
                steps[-1]["status"] = "skipped"

        # 5. 绑定分镜
        bound_shots = []
        if request.auto_bind:
            steps.append({"step": "bind_shots", "status": "running"})
            binder = get_shot_binder()
            bound = binder.bind(request.shots, char_dicts, scene_dicts, prop_dicts)
            bound_shots = [b.to_dict() for b in bound]
            steps[-1]["status"] = "done"
            steps[-1]["count"] = len(bound_shots)

        steps.append({"step": "ready_to_generate", "status": "done"})

        return {
            "success": True,
            "data": {
                "summary": extraction.summary,
                "characters": char_dicts,
                "scenes": scene_dicts,
                "props": prop_dicts,
                "bound_shots": bound_shots,
                "steps": steps,
                "message": f"一键预处理完成：{len(char_dicts)}个角色，{len(bound_shots)}个分镜已绑定，可以开始生成"
            }
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"一键成片失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"一键成片失败: {str(e)}")


class BuildPromptRequest(BaseModel):
    """七层提示词构建请求"""
    shot_number: int = 1
    characters: List[Dict[str, Any]] = Field(default_factory=list)
    raw_prompt: str = ""
    dialogue: str = ""
    scene_name: str = ""
    location: str = ""
    action: str = ""
    camera_movement: str = ""
    emotion: str = ""
    continuity_in: str = ""
    close_state: str = ""
    must_hold: List[str] = Field(default_factory=list)
    changes_here: List[str] = Field(default_factory=list)
    must_not_appear: List[str] = Field(default_factory=list)
    props: List[str] = Field(default_factory=list)
    output_format: str = Field("h3", description="h3/simple")


@router.post("/build-prompt")
async def build_h3_prompt(request: BuildPromptRequest):
    """构建H3七层提示词"""
    try:
        builder = get_h3_prompt_builder()
        characters = [
            CharacterState(
                name=c.get("name", ""),
                identity=c.get("identity", c.get("appearance", "")),
                hairstyle=c.get("hairstyle", ""),
                clothing=c.get("clothing", ""),
                appearance=c.get("appearance", ""),
                has_reference=bool(c.get("reference_images") or c.get("reference_image")),
                picture_index=c.get("picture_index", 0),
            )
            for c in request.characters
        ]
        prompt = builder.build_shot_prompt(
            shot_number=request.shot_number,
            characters=characters,
            raw_prompt=request.raw_prompt,
            dialogue=request.dialogue,
            scene_name=request.scene_name,
            location=request.location,
            action=request.action,
            camera_movement=request.camera_movement,
            emotion=request.emotion,
            continuity_in=request.continuity_in,
            close_state=request.close_state,
            must_hold=request.must_hold,
            changes_here=request.changes_here,
            must_not_appear=request.must_not_appear,
            props=request.props,
        )
        if request.output_format == "simple":
            text = prompt.to_simple_text()
        else:
            text = prompt.to_text()
        return {
            "success": True,
            "data": {
                "prompt": text,
                "layers": {
                    "asset_state": prompt.asset_state,
                    "space_quantity": prompt.space_quantity,
                    "action_causality": prompt.action_causality,
                    "camera_constraint": prompt.camera_constraint,
                    "light_sound": prompt.light_sound,
                    "continuity": prompt.continuity,
                    "dialogue_lock": prompt.dialogue_lock,
                },
                "negative_prompt": prompt.negative_prompt,
            }
        }
    except Exception as e:
        logger.error(f"提示词构建失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


class CaptureEndFrameRequest(BaseModel):
    """提取尾帧请求"""
    shot_id: str
    video_path: str
    output_path: str = ""


@router.post("/capture-end-frame")
async def capture_end_frame(request: CaptureEndFrameRequest):
    """从视频中提取尾帧快照"""
    try:
        manager = get_frame_relay_manager()
        manager.register_shot(request.shot_id)
        frame = await run_in_threadpool(
            manager.capture_end_frame,
            request.shot_id,
            request.video_path,
            request.output_path,
        )
        return {"success": frame.extracted, "data": frame.to_dict()}
    except Exception as e:
        logger.error(f"尾帧提取失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/frame-relay-status")
async def frame_relay_status():
    """获取帧中继状态"""
    try:
        manager = get_frame_relay_manager()
        return {"success": True, "data": manager.get_stats()}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


class KeyframeParamsRequest(BaseModel):
    """获取关键帧参数请求"""
    shot_id: str
    use_prev_as_first: bool = True
    use_next_as_last: bool = False


@router.post("/get-keyframe-params")
async def get_keyframe_params(request: KeyframeParamsRequest):
    """获取Agnes keyframe模式参数（帧中继）"""
    try:
        manager = get_frame_relay_manager()
        params = manager.build_keyframe_params(
            request.shot_id,
            use_prev_as_first=request.use_prev_as_first,
            use_next_as_last=request.use_next_as_last,
        )
        return {"success": True, "data": params}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


class CheckScriptConsistencyRequest(BaseModel):
    """剧本一致性检查请求"""
    script_text: str = ""
    shots: List[Dict[str, Any]] = Field(default_factory=list)
    known_characters: List[str] = Field(default_factory=list)


@router.post("/check-script-consistency")
async def check_script_consistency(request: CheckScriptConsistencyRequest):
    """语义级剧本一致性检查（角色混淆/代词指代/名称漂移）"""
    try:
        checker = get_script_consistency_checker()
        if request.shots:
            result = await run_in_threadpool(
                checker.check_shots, request.shots, request.known_characters
            )
        else:
            result = await run_in_threadpool(
                checker.check, request.script_text, request.known_characters
            )
        return {"success": True, "data": result.to_dict()}
    except Exception as e:
        logger.error(f"一致性检查失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


class NumberReferencesRequest(BaseModel):
    """参考图自动编号请求"""
    characters: List[Dict[str, Any]] = Field(default_factory=list)
    scenes: List[Dict[str, Any]] = Field(default_factory=list)
    props: List[Dict[str, Any]] = Field(default_factory=list)
    previous_storyboard_url: str = ""
    base_prompt: str = ""


@router.post("/number-references")
async def number_references(request: NumberReferencesRequest):
    """参考图自动编号：把角色/场景/道具映射为 Picture N"""
    try:
        numbering = get_reference_numbering()
        slots, warnings = numbering.build_slots(
            characters=request.characters,
            scenes=request.scenes,
            props=request.props,
            previous_storyboard_url=request.previous_storyboard_url,
        )
        result = {
            "slots": [s.to_dict() for s in slots],
            "image_urls": numbering.get_image_urls(slots),
            "declaration": numbering.render_declaration(slots),
            "warnings": warnings,
        }
        if request.base_prompt:
            result["prompt_with_refs"] = numbering.render_prompt_with_refs(request.base_prompt, slots)
        return {"success": True, "data": result}
    except Exception as e:
        logger.error(f"参考图编号失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


class GenerateCharacterSheetRequest(BaseModel):
    """生成角色转向参考表请求"""
    character_name: str
    appearance: str = ""
    clothing: str = ""
    style: str = "anime style, clean lineart, cel shading"


@router.post("/generate-character-sheet")
async def generate_character_sheet(request: GenerateCharacterSheetRequest):
    """生成角色5视角转向参考表"""
    try:
        generator = get_turnaround_generator()
        sheet = await run_in_threadpool(
            generator.generate_character_sheet,
            request.character_name,
            request.appearance,
            request.clothing,
            request.style,
        )
        return {"success": sheet.success, "data": sheet.to_dict()}
    except Exception as e:
        logger.error(f"角色参考表生成失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


class GenerateSceneSheetRequest(BaseModel):
    """生成场景环绕参考表请求"""
    scene_name: str
    description: str = ""
    style: str = "cinematic, realistic, detailed environment"


@router.post("/generate-scene-sheet")
async def generate_scene_sheet(request: GenerateSceneSheetRequest):
    """生成场景5视角环绕参考表"""
    try:
        generator = get_turnaround_generator()
        sheet = await run_in_threadpool(
            generator.generate_scene_sheet,
            request.scene_name,
            request.description,
            request.style,
        )
        return {"success": sheet.success, "data": sheet.to_dict()}
    except Exception as e:
        logger.error(f"场景参考表生成失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/voice-binding/status")
async def voice_binding_status():
    """获取角色声音绑定状态"""
    try:
        manager = get_voice_binding_manager()
        return {"success": True, "data": manager.get_status()}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


class SetVoiceBindingModeRequest(BaseModel):
    mode: str = "prompt"


@router.post("/voice-binding/set-mode")
async def set_voice_binding_mode(request: SetVoiceBindingModeRequest):
    """设置角色声音绑定模式（prompt/reference_audio）"""
    try:
        manager = get_voice_binding_manager()
        ok = manager.set_mode(request.mode)
        if not ok:
            raise HTTPException(status_code=400, detail=f"无效模式: {request.mode}")
        return {"success": True, "data": manager.get_status()}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


class BindCharacterAudioRequest(BaseModel):
    character_name: str
    audio_path: str


@router.post("/voice-binding/bind-audio")
async def bind_character_audio(request: BindCharacterAudioRequest):
    """绑定角色参考音频（reference_audio模式）"""
    try:
        manager = get_voice_binding_manager()
        manager.bind_character_audio(request.character_name, request.audio_path)
        return {"success": True, "data": manager.get_status()}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


class GetVoiceParamsRequest(BaseModel):
    character_names: List[str] = Field(default_factory=list)


@router.post("/voice-binding/get-params")
async def get_voice_params(request: GetVoiceParamsRequest):
    """获取生成参数中的声音相关字段"""
    try:
        manager = get_voice_binding_manager()
        params = manager.get_generation_params(request.character_names)
        return {"success": True, "data": params}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/styles")
async def list_styles():
    """列出所有可用艺术风格"""
    try:
        library = get_style_library()
        return {"success": True, "data": {"styles": library.list_styles(), "current": library.current_style_id}}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


class SetStyleRequest(BaseModel):
    style_id: str


@router.post("/styles/set")
async def set_style(request: SetStyleRequest):
    """设置当前艺术风格"""
    try:
        library = get_style_library()
        ok = library.set_current_style(request.style_id)
        if not ok:
            raise HTTPException(status_code=400, detail=f"无效风格: {request.style_id}")
        return {"success": True, "data": {"current": library.current_style_id}}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


class EstimateCostRequest(BaseModel):
    shot_count: int = 10
    seconds_per_shot: int = 5
    character_count: int = 3
    reference_images_per_shot: int = 2


@router.post("/estimate-cost")
async def estimate_cost(request: EstimateCostRequest):
    """预估一键出片成本"""
    try:
        calc = get_cost_calculator()
        estimate = calc.estimate_one_click_production(
            shot_count=request.shot_count,
            seconds_per_shot=request.seconds_per_shot,
            character_count=request.character_count,
            reference_images_per_shot=request.reference_images_per_shot,
        )
        return {"success": True, "data": estimate.to_dict()}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


class ImportScriptRequest(BaseModel):
    text: str = ""
    file_path: str = ""


@router.post("/import-script")
async def import_script(request: ImportScriptRequest):
    """导入剧本（文本或文件路径）"""
    try:
        importer = get_script_importer()
        if request.file_path:
            result = importer.import_file(request.file_path)
        else:
            result = importer.import_text(request.text)
        return {"success": result.success, "data": result.to_dict()}
    except Exception as e:
        logger.error(f"剧本导入失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


class ExportJianyingRequest(BaseModel):
    clips: List[Dict[str, Any]] = Field(default_factory=list)
    draft_name: str = "柚绘导出"


@router.post("/export-jianying")
async def export_jianying(request: ExportJianyingRequest):
    """导出剪映草稿"""
    try:
        exporter = get_jianying_exporter()
        result = exporter.export_draft(
            clips=request.clips,
            draft_name=request.draft_name,
        )
        return result
    except Exception as e:
        logger.error(f"剪映导出失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/asset-fingerprints/scan")
async def scan_asset_fingerprints():
    """扫描资产指纹"""
    try:
        system = get_asset_fingerprint_system()
        system.scan()
        return {"success": True, "data": system.get_stats()}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/asset-fingerprints/list")
async def list_assets(asset_type: str = ""):
    """列出资产"""
    try:
        system = get_asset_fingerprint_system()
        return {"success": True, "data": {"assets": system.list_assets(asset_type), "stats": system.get_stats()}}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


class ValidateScriptRequest(BaseModel):
    shots: List[Dict[str, Any]] = Field(default_factory=list)
    text: str = ""


@router.post("/validate-script")
async def validate_script(request: ValidateScriptRequest):
    """验证剧本结构"""
    try:
        validator = get_script_validator()
        if request.shots:
            result = validator.validate_shots(request.shots)
        else:
            result = validator.validate_script_text(request.text)
        return {"success": True, "data": result.to_dict()}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


class CheckAdmissionRequest(BaseModel):
    prompt: str = ""
    reference_count: int = 0
    duration: int = 5
    resolution: str = "720P"
    batch: bool = False
    shot_count: int = 1


@router.post("/check-admission")
async def check_admission(request: CheckAdmissionRequest):
    """生成前准入检查"""
    try:
        admission = get_generation_admission()
        if request.batch:
            result = admission.check_before_batch(shot_count=request.shot_count)
        else:
            result = admission.check_before_generate(
                prompt=request.prompt,
                reference_count=request.reference_count,
                duration=request.duration,
                resolution=request.resolution,
            )
        return {"success": True, "data": result.to_dict()}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


class ApplyPromptRulesRequest(BaseModel):
    prompt: str
    character_name: str = ""
    appearance: str = ""
    duration: int = 5


@router.post("/apply-prompt-rules")
async def apply_prompt_rules(request: ApplyPromptRulesRequest):
    """应用提示词规则"""
    try:
        rules = get_prompt_rules()
        result = rules.apply_all_rules(
            prompt=request.prompt,
            character_name=request.character_name,
            appearance=request.appearance,
            duration=request.duration,
        )
        return {"success": True, "data": result.to_dict()}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


class CreateGridRequest(BaseModel):
    name: str
    image_paths: List[str] = Field(default_factory=list)
    labels: List[str] = Field(default_factory=list)
    cols: int = 3
    type: str = "character"  # character / scene


@router.post("/create-grid")
async def create_grid(request: CreateGridRequest):
    """创建网格参考表"""
    try:
        generator = get_grid_generator()
        if request.type == "scene":
            result = generator.create_scene_sheet(request.name, request.image_paths, request.labels)
        else:
            result = generator.create_character_sheet(request.name, request.image_paths, request.labels, request.cols)
        return {"success": result.success, "data": result.to_dict()}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ========== P3: 剧集规划 ==========
class CreateEpisodeRequest(BaseModel):
    title: str
    episode_number: int = 1
    target_duration: float = 120.0
    budget: float = 0.0


@router.post("/episodes/create")
async def create_episode(request: CreateEpisodeRequest):
    """创建剧集"""
    try:
        planner = get_episode_planner()
        ep = planner.create_episode(request.title, request.episode_number, request.target_duration, request.budget)
        return {"success": True, "data": ep.to_dict()}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/episodes/list")
async def list_episodes():
    """列出所有剧集"""
    try:
        planner = get_episode_planner()
        return {"success": True, "data": [e.to_dict() for e in planner.list_episodes()]}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/episodes/{episode_id}")
async def get_episode(episode_id: str):
    """获取剧集详情"""
    try:
        planner = get_episode_planner()
        summary = planner.get_episode_summary(episode_id)
        if not summary:
            raise HTTPException(status_code=404, detail="剧集不存在")
        return {"success": True, "data": summary}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/episodes/{episode_id}/ledger")
async def get_episode_ledger(episode_id: str):
    """获取剧集账本"""
    try:
        planner = get_episode_planner()
        entries = planner.get_ledger(episode_id)
        return {"success": True, "data": [e.to_dict() for e in entries]}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/project/summary")
async def get_project_summary():
    """获取项目整体摘要"""
    try:
        planner = get_episode_planner()
        return {"success": True, "data": planner.get_project_summary()}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ========== P3: 演示包导出 ==========
class CreateBundleRequest(BaseModel):
    name: str = "柚绘演示包"
    video_path: str = ""
    shots: List[Dict[str, Any]] = Field(default_factory=list)
    characters: List[Dict[str, Any]] = Field(default_factory=list)
    scenes: List[Dict[str, Any]] = Field(default_factory=list)


@router.post("/presentation-bundle/create")
async def create_presentation_bundle(request: CreateBundleRequest):
    """创建演示包"""
    try:
        exporter = get_presentation_exporter()
        bundle = exporter.create_bundle(
            name=request.name,
            video_path=request.video_path,
            shots=request.shots,
            characters=request.characters,
            scenes=request.scenes,
        )
        return {"success": bundle.file_count > 0, "data": bundle.to_dict()}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/presentation-bundle/list")
async def list_presentation_bundles():
    """列出演示包"""
    try:
        exporter = get_presentation_exporter()
        return {"success": True, "data": exporter.list_bundles()}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ========== P3: 导演工作台 ==========
class CreateDeskProjectRequest(BaseModel):
    name: str
    global_direction: str = ""


@router.post("/director-desk/create")
async def create_desk_project(request: CreateDeskProjectRequest):
    """创建导演工作台项目"""
    try:
        desk = get_director_desk()
        proj = desk.create_project(request.name, request.global_direction)
        return {"success": True, "data": proj.to_dict()}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/director-desk/list")
async def list_desk_projects():
    """列出导演工作台项目"""
    try:
        desk = get_director_desk()
        return {"success": True, "data": desk.list_projects()}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/director-desk/{project_id}")
async def get_desk_project(project_id: str):
    """获取导演工作台项目"""
    try:
        desk = get_director_desk()
        proj = desk.get_project(project_id)
        if not proj:
            raise HTTPException(status_code=404, detail="项目不存在")
        return {"success": True, "data": proj.to_dict()}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


class AddDeskShotRequest(BaseModel):
    project_id: str
    title: str
    start: float
    duration: float = 5.0
    description: str = ""
    source_path: str = ""


@router.post("/director-desk/add-shot")
async def add_desk_shot(request: AddDeskShotRequest):
    """添加镜头到时间线"""
    try:
        desk = get_director_desk()
        item = desk.add_shot(
            request.project_id, request.title, request.start,
            request.duration, request.description, request.source_path
        )
        if not item:
            raise HTTPException(status_code=404, detail="项目不存在")
        return {"success": True, "data": item.to_dict()}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/director-desk/{project_id}/auto-arrange")
async def auto_arrange_shots(project_id: str):
    """自动排列镜头"""
    try:
        desk = get_director_desk()
        result = desk.auto_arrange_shots(project_id)
        return {"success": result}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ========== P3: 三级记忆 ==========
class MemorySetRequest(BaseModel):
    key: str
    value: Any
    level: str = "short_term"
    tags: List[str] = Field(default_factory=list)
    project_id: str = "default"


@router.post("/memory/set")
async def memory_set(request: MemorySetRequest):
    """写入记忆"""
    try:
        mem = get_memory(request.project_id)
        item = mem.set(request.key, request.value, request.level, request.tags)
        return {"success": True, "data": item.to_dict()}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


class MemoryGetRequest(BaseModel):
    key: str
    project_id: str = "default"


@router.post("/memory/get")
async def memory_get(request: MemoryGetRequest):
    """读取记忆"""
    try:
        mem = get_memory(request.project_id)
        value = mem.get(request.key)
        return {"success": True, "data": {"key": request.key, "value": value}}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/memory/stats")
async def memory_stats(project_id: str = "default"):
    """获取记忆统计"""
    try:
        mem = get_memory(project_id)
        return {"success": True, "data": mem.get_stats()}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/memory/search")
async def memory_search(keyword: str, project_id: str = "default"):
    """搜索记忆"""
    try:
        mem = get_memory(project_id)
        results = mem.search(keyword)
        return {"success": True, "data": [item.to_dict() for item in results]}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
