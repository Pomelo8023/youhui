# -*- coding: utf-8 -*-
"""
柚绘 - 工作流模板管理API
"""

from typing import Optional, Dict, Any, List
from fastapi import APIRouter
from pydantic import BaseModel

from workflow_engine.workflow_manager import get_workflow_manager
from utils import PomeloError, ErrorCode, ErrorCategory, get_logger, get_config

router = APIRouter(prefix="/workflows", tags=["工作流模板管理"])

config = get_config()
logger = get_logger("api-workflows", config.log_level)


class WorkflowImportRequest(BaseModel):
    template: Dict[str, Any]
    template_id: Optional[str] = None
    tier: Optional[str] = None  # 手动指定档位(turbo/balanced/high_quality)，不传则自动分类
    auto_classify: bool = True  # 是否自动分类


class PromptOptimizeRequest(BaseModel):
    prompt: str
    style: Optional[str] = None  # 风格模板ID
    use_llm: bool = False  # 是否使用LLM深度优化


class WorkflowTestRequest(BaseModel):
    test_params: Optional[Dict[str, Any]] = None


class WorkflowParseRequest(BaseModel):
    workflow: Dict[str, Any]
    name: Optional[str] = None
    source_file: Optional[str] = None
    category: Optional[str] = None
    model_id: Optional[str] = None
    tier: Optional[str] = None  # 人工覆盖档位
    save: bool = False  # 解析后直接入库


@router.get("")
async def list_workflows(model_id: Optional[str] = None, category: Optional[str] = None):
    """列出所有工作流模板"""
    try:
        manager = get_workflow_manager()
        templates = manager.list_templates(model_id=model_id, category=category)
        stats = manager.get_template_stats()
        return {
            "success": True,
            "templates": templates,
            "stats": stats,
            "total": len(templates)
        }
    except Exception as e:
        logger.error(f"列出工作流模板失败: {e}", exc_info=True)
        raise PomeloError(
            code=ErrorCode.UNKNOWN_ERROR,
            message=f"列出工作流模板失败: {str(e)}",
            category=ErrorCategory.NON_RETRYABLE,
            status_code=500
        )


@router.get("/stats")
async def get_workflow_stats():
    """获取工作流模板统计信息"""
    try:
        manager = get_workflow_manager()
        stats = manager.get_template_stats()
        return {
            "success": True,
            "stats": stats
        }
    except Exception as e:
        logger.error(f"获取工作流统计失败: {e}", exc_info=True)
        raise PomeloError(
            code=ErrorCode.UNKNOWN_ERROR,
            message=f"获取工作流统计失败: {str(e)}",
            category=ErrorCategory.NON_RETRYABLE,
            status_code=500
        )


@router.get("/structured")
async def get_structured_workflows():
    """
    获取结构化的工作流列表（按模型→模式→档位分组）
    三个档位：fast(快速) / standard(标准) / high_quality(高画质)
    前端可以直接渲染成"模式Tab + 档位按钮"的界面
    """
    try:
        manager = get_workflow_manager()
        structured = manager.get_structured_workflows()
        return {
            "success": True,
            "data": structured
        }
    except Exception as e:
        logger.error(f"获取结构化工作流失败: {e}", exc_info=True)
        raise PomeloError(
            code=ErrorCode.UNKNOWN_ERROR,
            message=f"获取结构化工作流失败: {str(e)}",
            category=ErrorCategory.NON_RETRYABLE,
            status_code=500
        )




@router.post("/parse")
async def parse_workflow(request: WorkflowParseRequest):
    """
    通用解析层入口：任何 ComfyUI 工作流（UI 格式 / API 格式 / 带位置式控件）进来，
    返回一份可直接使用的契约（提示词、参考素材、分辨率、时长、种子、输出、档位）。
    低置信度的项会标 needs_confirm，前端标黄但不禁用。
    """
    try:
        from core.workflow_contract import analyze, build_template

        contract = analyze(request.workflow)
        preview = build_template(
            name=request.name or request.source_file or "导入工作流",
            raw_workflow=request.workflow,
            source_name=request.source_file or "",
            category=request.category or "",
            model_id=request.model_id,
        )

        if request.tier in ("fast", "standard", "high_quality"):
            preview["manual_tier"] = request.tier
            preview["tier"] = request.tier
            preview["tier_source"] = "manual"

        result: Dict[str, Any] = {
            "success": True,
            "contract": contract,
            "template_preview": preview,
            "needs_confirm": [i["name"] for i in contract.get("inputs", []) if i.get("needs_confirm")],
            "executable": contract.get("executable"),
            "blocked_reason": contract.get("blocked_reason", []),
            "tier": preview.get("tier"),
            "tier_reason": preview.get("tier_reason", []),
            "warnings": contract.get("warnings", []),
        }

        if request.save:
            manager = get_workflow_manager()
            imported = manager.import_template(preview)
            if not imported.get("success"):
                raise PomeloError(
                    code=ErrorCode.INVALID_PARAMS,
                    message=imported.get("error", "入库失败"),
                    category=ErrorCategory.NON_RETRYABLE,
                    status_code=400,
                )
            result["import"] = imported

        return result
    except PomeloError:
        raise
    except Exception as e:
        logger.error(f"工作流解析失败: {e}", exc_info=True)
        raise PomeloError(
            code=ErrorCode.UNKNOWN_ERROR,
            message=f"工作流解析失败: {str(e)}",
            category=ErrorCategory.NON_RETRYABLE,
            status_code=500,
        )


@router.post("/{template_id:path}/test")
async def test_workflow(template_id: str, request: Optional[WorkflowTestRequest] = None):
    """测试工作流模板（先测试再自动加入）"""
    try:
        manager = get_workflow_manager()
        test_params = request.test_params if request else {}
        result = manager.test_template(template_id, test_params=test_params)
        return result
    except Exception as e:
        logger.error(f"测试工作流模板失败: {e}", exc_info=True)
        return {
            "success": False,
            "error": str(e),
            "template_id": template_id
        }


@router.post("/import")
async def import_workflow(request: WorkflowImportRequest):
    """导入新的工作流模板（支持自动档位分类）"""
    try:
        manager = get_workflow_manager()

        # 自动分类档位
        tier_info = None
        if request.auto_classify:
            try:
                from modules.workflow_library.catalog import classify_workflow_tier
                tier_info = classify_workflow_tier(request.template)
                # 如果用户没手动指定，用自动分类结果
                if not request.tier:
                    request.tier = tier_info["tier"]
            except Exception as e:
                logger.warning(f"工作流自动分类失败: {e}")

        # 在template中注入档位信息
        template = request.template
        if request.tier:
            if "workflow" in template:
                template["tier"] = request.tier
            else:
                template["tier"] = request.tier

        # 没带契约就现场生成一份，保证导入的模板也有档位、可执行性和待确认项
        if "contract" not in template and isinstance(template.get("workflow"), dict):
            try:
                from core.workflow_contract import analyze
                contract = analyze(template["workflow"], template)
                template["contract"] = contract
                template["executable"] = contract.get("executable", False)
                template["blocked_reason"] = (contract.get("blocked_reason") or [])[:5]
                template.setdefault("tier", contract.get("tier", "standard"))
                template.setdefault("tier_reason", contract.get("tier_reason", []))
                template.setdefault("tier_source", "auto")
                template.setdefault("purpose", contract.get("purpose", "基础生成"))
            except Exception as e:
                logger.warning(f"导入时契约解析失败: {e}")

        result = manager.import_template(template, template_id=request.template_id)
        if not result.get("success"):
            raise PomeloError(
                code=ErrorCode.INVALID_PARAMS,
                message=result.get("error", "导入失败"),
                category=ErrorCategory.NON_RETRYABLE,
                status_code=400
            )
        # 返回分类信息
        if tier_info:
            result["tier_classification"] = {
                "recommended_tier": tier_info["tier"],
                "confidence": tier_info["confidence"],
                "scores": tier_info["scores"],
                "features": tier_info["features"],
                "reason": tier_info["reason"],
                "used_tier": request.tier,
            }
        return result
    except PomeloError:
        raise
    except Exception as e:
        logger.error(f"导入工作流模板失败: {e}", exc_info=True)
        raise PomeloError(
            code=ErrorCode.UNKNOWN_ERROR,
            message=f"导入工作流模板失败: {str(e)}",
            category=ErrorCategory.NON_RETRYABLE,
            status_code=500
        )


@router.delete("/{template_id:path}")
async def delete_workflow(template_id: str):
    """删除工作流模板"""
    try:
        manager = get_workflow_manager()
        result = manager.delete_template(template_id)
        if not result.get("success"):
            raise PomeloError(
                code=ErrorCode.UNKNOWN_ERROR,
                message=result.get("error", "删除失败"),
                category=ErrorCategory.NON_RETRYABLE,
                status_code=500
            )
        return result
    except PomeloError:
        raise
    except Exception as e:
        logger.error(f"删除工作流模板失败: {e}", exc_info=True)
        raise PomeloError(
            code=ErrorCode.UNKNOWN_ERROR,
            message=f"删除工作流模板失败: {str(e)}",
            category=ErrorCategory.NON_RETRYABLE,
            status_code=500
        )


# ============================================================
# 工作流库 API（多模型工作流规格）
# ============================================================

@router.get("/library/models")
async def list_library_models():
    """列出工作流库中所有可用模型及其统计"""
    try:
        from modules.workflow_library import WorkflowCatalog
        catalog = WorkflowCatalog()
        catalog.load_defaults()
        models = catalog.list_models()
        tiers = catalog.get_tier_summary()
        return {
            "success": True,
            "models": models,
            "tiers": tiers,
            "total_models": len(models),
            "total_workflows": len(catalog.list_all()),
        }
    except Exception as e:
        logger.error(f"列出工作流库模型失败: {e}", exc_info=True)
        raise PomeloError(
            code=ErrorCode.UNKNOWN_ERROR,
            message=f"列出工作流库模型失败: {str(e)}",
            category=ErrorCategory.NON_RETRYABLE,
            status_code=500
        )


@router.get("/library/specs")
async def list_library_specs(
    model_id: Optional[str] = None,
    tier: Optional[str] = None,
    mode: Optional[str] = None,
):
    """列出工作流库中的工作流规格，支持按模型/档位/模式筛选"""
    try:
        from modules.workflow_library import WorkflowCatalog
        catalog = WorkflowCatalog()
        catalog.load_defaults()
        specs = catalog.find(model_id=model_id, tier=tier, mode=mode)
        return {
            "success": True,
            "specs": [s.to_dict() for s in specs],
            "total": len(specs),
        }
    except Exception as e:
        logger.error(f"列出工作流规格失败: {e}", exc_info=True)
        raise PomeloError(
            code=ErrorCode.UNKNOWN_ERROR,
            message=f"列出工作流规格失败: {str(e)}",
            category=ErrorCategory.NON_RETRYABLE,
            status_code=500
        )


@router.get("/library/recommend")
async def recommend_workflow(
    mode: str = "T2VA",
    vram_gb: float = 12.0,
    priority: str = "balanced",
    duration: float = 5.0,
    model_id: Optional[str] = None,
):
    """智能推荐工作流"""
    try:
        from modules.workflow_library import WorkflowCatalog
        catalog = WorkflowCatalog()
        catalog.load_defaults()

        # 如果指定了模型，先按模型筛选
        if model_id:
            candidates = catalog.find(model_id=model_id, mode=mode)
            if candidates:
                # 在指定模型内推荐
                from modules.workflow_library.catalog import WorkflowTier
                if priority == "speed":
                    candidates.sort(key=lambda s: (-s.speed_score, s.steps))
                elif priority == "quality":
                    candidates.sort(key=lambda s: (-s.quality_score, -s.stability_score))
                else:
                    candidates.sort(key=lambda s: -(s.quality_score + s.speed_score + s.stability_score) / 3)
                spec = candidates[0]
            else:
                spec = catalog.recommend(mode=mode, vram_gb=vram_gb, priority=priority, duration=duration)
        else:
            spec = catalog.recommend(mode=mode, vram_gb=vram_gb, priority=priority, duration=duration)

        return {
            "success": True,
            "recommended": spec.to_dict(),
            "reason": f"基于{priority}优先级、{vram_gb}GB显存、{duration}秒时长推荐",
        }
    except Exception as e:
        logger.error(f"推荐工作流失败: {e}", exc_info=True)
        raise PomeloError(
            code=ErrorCode.UNKNOWN_ERROR,
            message=f"推荐工作流失败: {str(e)}",
            category=ErrorCategory.NON_RETRYABLE,
            status_code=500
        )


# ============================================================
# 模型依赖与安装状态检查 API
# ============================================================

def _norm_deps(items) -> List[Dict[str, Any]]:
    """把 required_models 统一成 dict 列表。

    模板库里的 required_models 可能是文件名（str），也可能是
    {'type','filename',...} 结构，两种都要能返回给前端。
    """
    out: List[Dict[str, Any]] = []
    seen = set()
    for item in items or []:
        if isinstance(item, str):
            name = item
            dep: Dict[str, Any] = {"name": name, "filename": name,
                                   "comfyui_dir": "models", "size_gb": 0}
        elif isinstance(item, dict):
            name = item.get("name") or item.get("filename") or ""
            dep = {"comfyui_dir": item.get("comfyui_dir", "models"),
                   "size_gb": item.get("size_gb", 0), **item}
            dep.setdefault("name", name)
            dep.setdefault("filename", item.get("filename") or name)
        else:
            continue
        if not name or name in seen:
            continue
        seen.add(name)
        out.append(dep)
    return out


@router.get("/library/model-dependencies")
async def get_model_dependencies(spec_id: Optional[str] = None, model_id: Optional[str] = None):
    """获取工作流所需的模型依赖清单"""
    try:
        from modules.workflow_library import WorkflowCatalog
        catalog = WorkflowCatalog()
        catalog.load_defaults()

        if spec_id:
            spec = catalog.get(spec_id)
            if not spec:
                return {"success": False, "error": "工作流不存在", "spec_id": spec_id}
            deps = _norm_deps(spec.required_models)
        elif model_id:
            specs = catalog.find(model_id=model_id)
            deps = _norm_deps([m for s in specs for m in s.required_models])
        else:
            # 返回所有模型的依赖汇总
            deps = _norm_deps([m for s in catalog.list_all() for m in s.required_models])

        # 按ComfyUI目录分组
        by_dir = {}
        for m in deps:
            d = m.get("comfyui_dir", "models")
            by_dir.setdefault(d, []).append(m)

        total_size = sum(m.get("size_gb", 0) for m in deps)

        return {
            "success": True,
            "dependencies": deps,
            "by_directory": by_dir,
            "total_count": len(deps),
            "total_size_gb": round(total_size, 1),
        }
    except Exception as e:
        logger.error(f"获取模型依赖失败: {e}", exc_info=True)
        raise PomeloError(
            code=ErrorCode.UNKNOWN_ERROR,
            message=f"获取模型依赖失败: {str(e)}",
            category=ErrorCategory.NON_RETRYABLE,
            status_code=500
        )


@router.post("/library/check-installed")
async def check_installed_models(
    comfyui_path: str = "",
    spec_id: Optional[str] = None,
    model_id: Optional[str] = None,
):
    """检查模型是否已安装（扫描ComfyUI models目录）"""
    try:
        import os
        from modules.workflow_library import WorkflowCatalog
        catalog = WorkflowCatalog()
        catalog.load_defaults()

        # 获取依赖
        if spec_id:
            spec = catalog.get(spec_id)
            deps = _norm_deps(spec.required_models) if spec else []
        elif model_id:
            specs = catalog.find(model_id=model_id)
            deps = _norm_deps([m for s in specs for m in s.required_models])
        else:
            deps = _norm_deps([m for s in catalog.list_all() for m in s.required_models])

        # 确定ComfyUI models目录
        if not comfyui_path:
            # 尝试从配置获取
            try:
                from utils import get_config
                cfg = get_config()
                comfyui_path = getattr(cfg, "comfyui_path", "") or ""
            except Exception:
                pass

        if not comfyui_path:
            return {
                "success": False,
                "error": "未配置ComfyUI路径",
                "hint": "请在设置中配置ComfyUI安装路径，或传入comfyui_path参数",
            }

        models_dir = P(comfyui_path) / "models"
        if not models_dir.exists():
            return {
                "success": False,
                "error": "ComfyUI models目录不存在",
                "path": str(models_dir),
            }

        # 扫描已安装的模型
        installed = {}
        for root, dirs, files in os.walk(models_dir):
            for f in files:
                if f.endswith((".safetensors", ".ckpt", ".pt", ".pth", ".bin", ".gguf")):
                    installed[f.lower()] = os.path.join(root, f)

        # 检查每个依赖
        results = []
        installed_count = 0
        missing_count = 0
        for dep in deps:
            name_lower = dep["name"].lower()
            is_installed = name_lower in installed
            if is_installed:
                installed_count += 1
            else:
                missing_count += 1
            results.append({
                **dep,
                "installed": is_installed,
                "installed_path": installed.get(name_lower, ""),
            })

        return {
            "success": True,
            "comfyui_path": str(models_dir),
            "total": len(deps),
            "installed": installed_count,
            "missing": missing_count,
            "ready": missing_count == 0,
            "results": results,
        }
    except Exception as e:
        logger.error(f"检查模型安装状态失败: {e}", exc_info=True)
        raise PomeloError(
            code=ErrorCode.UNKNOWN_ERROR,
            message=f"检查模型安装状态失败: {str(e)}",
            category=ErrorCategory.NON_RETRYABLE,
            status_code=500
        )


@router.get("/library/model-manifest")
async def get_model_manifest():
    """获取完整模型依赖清单（含下载来源）"""
    try:
        import json
        from core.runtime_paths import workflow_templates_dir
        manifest_path = workflow_templates_dir() / "model_manifest.json"
        if manifest_path.exists():
            data = json.loads(manifest_path.read_text(encoding="utf-8"))
            return {"success": True, **data}
        return {"success": False, "error": "模型清单不存在"}
    except Exception as e:
        logger.error(f"获取模型清单失败: {e}", exc_info=True)
        raise PomeloError(
            code=ErrorCode.UNKNOWN_ERROR,
            message=f"获取模型清单失败: {str(e)}",
            category=ErrorCategory.NON_RETRYABLE,
            status_code=500
        )


@router.post("/classify-tier")
async def classify_workflow_tier_api(request: WorkflowImportRequest):
    """预览工作流的自动档位分类结果（不实际导入）"""
    try:
        from modules.workflow_library.catalog import classify_workflow_tier

        result = classify_workflow_tier(request.template)

        # 三档说明
        tier_descriptions = {
            "turbo": "极速档：步数少、分辨率低、量化模型，适合快速预览和批量生成",
            "balanced": "平衡档：适中步数和分辨率，兼顾质量和速度，日常使用首选",
            "high_quality": "高质量档：步数多、分辨率高、有二采/放大，适合最终成片",
        }

        return {
            "success": True,
            "recommended_tier": result["tier"],
            "confidence": result["confidence"],
            "scores": result["scores"],
            "features": result["features"],
            "reason": result["reason"],
            "tier_description": tier_descriptions.get(result["tier"], ""),
            "all_tiers": [
                {"id": "turbo", "name": "极速档", "description": tier_descriptions["turbo"]},
                {"id": "balanced", "name": "平衡档", "description": tier_descriptions["balanced"]},
                {"id": "high_quality", "name": "高质量档", "description": tier_descriptions["high_quality"]},
            ],
        }
    except Exception as e:
        logger.error(f"工作流分类失败: {e}", exc_info=True)
        raise PomeloError(
            code=ErrorCode.UNKNOWN_ERROR,
            message=f"工作流分类失败: {str(e)}",
            category=ErrorCategory.NON_RETRYABLE,
            status_code=500
        )


# ============================================================
# 提示词自动化优化 API
# ============================================================

@router.post("/prompt/score")
async def score_prompt_api(request: PromptOptimizeRequest):
    """提示词质量评分"""
    try:
        from modules.h3_five_mode.prompt_optimizer import score_prompt

        score = score_prompt(request.prompt)
        return {
            "success": True,
            "total": score.total,
            "grade": score.grade,
            "word_count": score.word_count,
            "dimensions": {
                "subject": {"score": score.subject, "max": 20, "label": "主体描述"},
                "camera": {"score": score.camera, "max": 15, "label": "镜头语言"},
                "lighting": {"score": score.lighting, "max": 15, "label": "光影效果"},
                "texture": {"score": score.texture, "max": 15, "label": "画面质感"},
                "action": {"score": score.action, "max": 15, "label": "动作动态"},
                "mood": {"score": score.mood, "max": 10, "label": "氛围情绪"},
                "structure": {"score": score.structure, "max": 10, "label": "结构完整"},
            },
        }
    except Exception as e:
        logger.error(f"提示词评分失败: {e}", exc_info=True)
        raise PomeloError(
            code=ErrorCode.UNKNOWN_ERROR,
            message=f"提示词评分失败: {str(e)}",
            category=ErrorCategory.NON_RETRYABLE,
            status_code=500
        )


@router.post("/prompt/optimize")
@router.post("/api/prompt-optimizer/optimize")  # 别名，兼容前端
async def optimize_prompt_api(request: PromptOptimizeRequest):
    """一键优化提示词（纯逻辑版，不依赖LLM）"""
    try:
        from modules.h3_five_mode.prompt_optimizer import optimize_prompt as do_optimize

        result = do_optimize(request.prompt, style=request.style)
        return {
            "success": True,
            "original": result.original,
            "optimized": result.optimized,
            "score_before": {
                "total": result.score_before.total,
                "grade": result.score_before.grade,
            },
            "score_after": {
                "total": result.score_after.total,
                "grade": result.score_after.grade,
            },
            "score_improvement": result.score_after.total - result.score_before.total,
            "suggestions": [
                {
                    "category": s.category,
                    "severity": s.severity,
                    "title": s.title,
                    "description": s.description,
                    "suggestion": s.suggestion,
                }
                for s in result.suggestions
            ],
            "negative_prompt": result.negative_prompt,
            "style_applied": result.style_applied,
            "changes": result.changes,
        }
    except Exception as e:
        logger.error(f"提示词优化失败: {e}", exc_info=True)
        raise PomeloError(
            code=ErrorCode.UNKNOWN_ERROR,
            message=f"提示词优化失败: {str(e)}",
            category=ErrorCategory.NON_RETRYABLE,
            status_code=500
        )


@router.get("/prompt/styles")
async def list_prompt_styles():
    """列出可用的提示词风格模板"""
    try:
        from modules.h3_five_mode.prompt_optimizer import list_styles
        return {
            "success": True,
            "styles": list_styles(),
        }
    except Exception as e:
        logger.error(f"获取风格列表失败: {e}", exc_info=True)
        raise PomeloError(
            code=ErrorCode.UNKNOWN_ERROR,
            message=f"获取风格列表失败: {str(e)}",
            category=ErrorCategory.NON_RETRYABLE,
            status_code=500
        )


@router.post("/prompt/compress")
async def compress_prompt_api(request: PromptOptimizeRequest):
    """压缩提示词"""
    try:
        from modules.h3_five_mode.prompt_optimizer import compress_prompt

        compressed = compress_prompt(request.prompt)
        return {
            "success": True,
            "original": request.prompt,
            "compressed": compressed,
            "original_length": len(request.prompt),
            "compressed_length": len(compressed),
            "ratio": round(len(compressed) / len(request.prompt), 2) if request.prompt else 0,
        }
    except Exception as e:
        logger.error(f"提示词压缩失败: {e}", exc_info=True)
        raise PomeloError(
            code=ErrorCode.UNKNOWN_ERROR,
            message=f"提示词压缩失败: {str(e)}",
            category=ErrorCategory.NON_RETRYABLE,
            status_code=500
        )


# ============================================================
# P0: 场景分类 + 缓存配置路由
# ============================================================

class SceneClassifyRequest(BaseModel):
    prompt: str
    use_llm: bool = False
    llm_response: Optional[str] = None


@router.post("/scene/classify")
async def classify_scene_api(request: SceneClassifyRequest):
    """场景分类 + 自动推荐缓存配置"""
    try:
        from modules.h3_five_mode.scene_classifier import classify_scene, list_profiles

        result = classify_scene(request.prompt, use_llm=request.use_llm, llm_response=request.llm_response)
        profile = None
        from modules.h3_five_mode.scene_classifier import get_profile_config
        profile = get_profile_config(result.recommended_profile)

        return {
            "success": True,
            "scene_class": result.scene_class,
            "speech_intensity": result.speech_intensity,
            "motion_intensity": result.motion_intensity,
            "camera_motion": result.camera_motion,
            "lip_sync_critical": result.lip_sync_critical,
            "audio_timing_sensitive": result.audio_timing_sensitive,
            "recommended_profile": result.recommended_profile,
            "profile_detail": profile,
            "confidence": result.confidence,
            "reason": result.reason,
            "all_profiles": list_profiles(),
        }
    except Exception as e:
        logger.error(f"场景分类失败: {e}", exc_info=True)
        raise PomeloError(code=ErrorCode.UNKNOWN_ERROR, message=str(e), category=ErrorCategory.NON_RETRYABLE, status_code=500)


# ============================================================
# P0: 交互式提示词审查
# ============================================================

@router.get("/prompt-review/pending")
async def get_pending_reviews():
    """获取待审查的提示词列表"""
    try:
        from modules.h3_five_mode.prompt_review import get_pending_reviews
        return {"success": True, "reviews": get_pending_reviews()}
    except Exception as e:
        logger.error(f"获取审查列表失败: {e}", exc_info=True)
        raise PomeloError(code=ErrorCode.UNKNOWN_ERROR, message=str(e), category=ErrorCategory.NON_RETRYABLE, status_code=500)


class PromptReviewSubmitRequest(BaseModel):
    review_id: str
    action: str  # approve / reject / modify
    modified_prompt: Optional[str] = None


@router.post("/prompt-review/submit")
async def submit_review_api(request: PromptReviewSubmitRequest):
    """提交提示词审查结果"""
    try:
        from modules.h3_five_mode.prompt_review import submit_prompt_review
        ok = submit_prompt_review(request.review_id, request.action, request.modified_prompt)
        return {"success": ok, "review_id": request.review_id, "action": request.action}
    except Exception as e:
        logger.error(f"提交审查失败: {e}", exc_info=True)
        raise PomeloError(code=ErrorCode.UNKNOWN_ERROR, message=str(e), category=ErrorCategory.NON_RETRYABLE, status_code=500)


# ============================================================
# P0: 编剧链 - 剧本拆解
# ============================================================

class ScriptParseRequest(BaseModel):
    script: str


@router.post("/script/parse")
async def parse_script_api(request: ScriptParseRequest):
    """解析剧本为分镜（四合一输出）"""
    try:
        from modules.h3_five_mode.script_processor import parse_and_dispatch
        shots = parse_and_dispatch(request.script)
        return {"success": True, "shots": shots, "total": len(shots)}
    except Exception as e:
        logger.error(f"剧本解析失败: {e}", exc_info=True)
        raise PomeloError(code=ErrorCode.UNKNOWN_ERROR, message=str(e), category=ErrorCategory.NON_RETRYABLE, status_code=500)


# ============================================================
# P1: 长视频 - 时间块规划
# ============================================================

class LongVideoPlanRequest(BaseModel):
    duration: float
    max_frames_per_chunk: int = 107
    overlap_frames: int = 5


@router.post("/long-video/plan")
async def plan_long_video_api(request: LongVideoPlanRequest):
    """规划长视频时间块分割"""
    try:
        from modules.h3_five_mode.long_video import plan_temporal_chunks, plan_sequential_audio, estimate_long_video_resources
        plan = plan_temporal_chunks(request.duration, request.max_frames_per_chunk, request.overlap_frames)
        audio_plan = plan_sequential_audio(request.duration)
        resources = estimate_long_video_resources(request.duration)
        return {
            "success": True,
            "total_frames": plan.total_frames,
            "total_duration": plan.total_duration,
            "chunk_count": len(plan.chunks),
            "chunks": [vars(c) for c in plan.chunks],
            "audio_chunks": len(audio_plan.chunks),
            "resources": resources,
        }
    except Exception as e:
        logger.error(f"长视频规划失败: {e}", exc_info=True)
        raise PomeloError(code=ErrorCode.UNKNOWN_ERROR, message=str(e), category=ErrorCategory.NON_RETRYABLE, status_code=500)


# ============================================================
# P1: 批量任务管理
# ============================================================

class BatchTaskRequest(BaseModel):
    project_name: str
    shot_index: int = 0
    prompt: str = ""
    model: str = ""
    workflow_id: str = ""
    params: Optional[dict] = None


@router.post("/batch/tasks")
async def add_batch_task_api(request: BatchTaskRequest):
    """添加批量任务"""
    try:
        from modules.batch.batch_console import get_batch_manager, BatchTask
        mgr = get_batch_manager()
        task = BatchTask(
            project_name=request.project_name,
            shot_index=request.shot_index,
            prompt=request.prompt,
            model=request.model,
            workflow_id=request.workflow_id,
            params=request.params or {},
        )
        task_id = mgr.add_task(task)
        return {"success": True, "task_id": task_id}
    except Exception as e:
        logger.error(f"添加批量任务失败: {e}", exc_info=True)
        raise PomeloError(code=ErrorCode.UNKNOWN_ERROR, message=str(e), category=ErrorCategory.NON_RETRYABLE, status_code=500)


@router.get("/batch/tasks")
async def list_batch_tasks_api(project_name: Optional[str] = None, status: Optional[str] = None):
    """列出批量任务"""
    try:
        from modules.batch.batch_console import get_batch_manager
        mgr = get_batch_manager()
        tasks = mgr.list_tasks(project_name=project_name, status=status)
        return {"success": True, "tasks": [vars(t) for t in tasks], "total": len(tasks)}
    except Exception as e:
        logger.error(f"列出批量任务失败: {e}", exc_info=True)
        raise PomeloError(code=ErrorCode.UNKNOWN_ERROR, message=str(e), category=ErrorCategory.NON_RETRYABLE, status_code=500)


@router.get("/batch/stats")
async def batch_stats_api(project_name: str):
    """批量任务统计"""
    try:
        from modules.batch.batch_console import get_batch_manager
        mgr = get_batch_manager()
        return {"success": True, "stats": mgr.get_project_stats(project_name)}
    except Exception as e:
        logger.error(f"批量统计失败: {e}", exc_info=True)
        raise PomeloError(code=ErrorCode.UNKNOWN_ERROR, message=str(e), category=ErrorCategory.NON_RETRYABLE, status_code=500)


# ============================================================
# P1: 角色库管理
# ============================================================

class CharacterRequest(BaseModel):
    name: str
    description: str = ""
    appearance: str = ""
    reference_images: Optional[list] = None
    voice: str = ""
    tags: Optional[list] = None


@router.post("/characters")
async def create_character_api(request: CharacterRequest):
    """创建角色"""
    try:
        from modules.characters.character_library import get_character_library
        lib = get_character_library()
        char = lib.create(
            name=request.name, description=request.description,
            appearance=request.appearance, reference_images=request.reference_images,
            voice=request.voice, tags=request.tags,
        )
        return {"success": True, "character": vars(char)}
    except Exception as e:
        logger.error(f"创建角色失败: {e}", exc_info=True)
        raise PomeloError(code=ErrorCode.UNKNOWN_ERROR, message=str(e), category=ErrorCategory.NON_RETRYABLE, status_code=500)


@router.get("/characters")
async def list_characters_api():
    """列出所有角色"""
    try:
        from modules.characters.character_library import get_character_library
        lib = get_character_library()
        chars = lib.list_all()
        return {"success": True, "characters": [vars(c) for c in chars], "stats": lib.stats()}
    except Exception as e:
        logger.error(f"列出角色失败: {e}", exc_info=True)
        raise PomeloError(code=ErrorCode.UNKNOWN_ERROR, message=str(e), category=ErrorCategory.NON_RETRYABLE, status_code=500)


# ============================================================
# P0: 全局资产管理器
# ============================================================

class AssetRequest(BaseModel):
    name: str
    asset_type: str
    file_path: str
    description: str = ""
    tags: Optional[list] = None
    slot_id: str = ""


@router.post("/assets")
async def register_asset_api(request: AssetRequest):
    """注册资产"""
    try:
        from modules.assets.asset_manager import get_asset_pool
        pool = get_asset_pool()
        asset = pool.register(
            name=request.name, asset_type=request.asset_type,
            file_path=request.file_path, description=request.description,
            tags=request.tags, slot_id=request.slot_id,
        )
        return {"success": True, "asset": vars(asset)}
    except Exception as e:
        logger.error(f"注册资产失败: {e}", exc_info=True)
        raise PomeloError(code=ErrorCode.UNKNOWN_ERROR, message=str(e), category=ErrorCategory.NON_RETRYABLE, status_code=500)


@router.get("/assets")
async def list_assets_api(asset_type: Optional[str] = None):
    """列出资产"""
    try:
        from modules.assets.asset_manager import get_asset_pool
        pool = get_asset_pool()
        if asset_type:
            assets = pool.list_by_type(asset_type)
        else:
            assets = pool.list_all()
        return {"success": True, "assets": [vars(a) for a in assets], "stats": pool.stats()}
    except Exception as e:
        logger.error(f"列出资产失败: {e}", exc_info=True)
        raise PomeloError(code=ErrorCode.UNKNOWN_ERROR, message=str(e), category=ErrorCategory.NON_RETRYABLE, status_code=500)


# ============================================================
# P2: 分辨率计算
# ============================================================

class ResolutionCalcRequest(BaseModel):
    source_width: int
    source_height: int
    target_megapixels: float = 0.4
    divisor: int = 16
    aspect: str = "source"


@router.post("/resolution/calculate")
async def calculate_resolution_api(request: ResolutionCalcRequest):
    """计算面积保持的分辨率"""
    try:
        from modules.h3_five_mode.resolution_calc import calculate_resolution, list_native_resolutions
        w, h = calculate_resolution(
            request.source_width, request.source_height,
            request.target_megapixels, request.divisor, request.aspect,
        )
        return {"success": True, "width": w, "height": h, "native_resolutions": list_native_resolutions()}
    except Exception as e:
        logger.error(f"分辨率计算失败: {e}", exc_info=True)
        raise PomeloError(code=ErrorCode.UNKNOWN_ERROR, message=str(e), category=ErrorCategory.NON_RETRYABLE, status_code=500)


@router.get("/{template_id:path}/check-models")
async def check_workflow_models(template_id: str, comfyui_base_dir: Optional[str] = None):
    """
    检测工作流模板需要的模型文件是否都存在
    返回每个模型的存在状态和缺失模型列表
    前端可以在用户选择工作流时自动检测，缺少模型时提示下载
    """
    try:
        manager = get_workflow_manager()
        result = manager.check_template_models(template_id, comfyui_base_dir=comfyui_base_dir)
        return result
    except Exception as e:
        logger.error(f"检测工作流模型失败: {e}", exc_info=True)
        return {
            "success": False,
            "error": str(e),
            "template_id": template_id
        }


@router.get("/{template_id:path}")
async def get_workflow(template_id: str):
    """获取指定工作流模板详情"""
    try:
        manager = get_workflow_manager()
        template = manager.get_template(template_id)
        if not template:
            raise PomeloError(
                code=ErrorCode.MODEL_NOT_FOUND,
                message=f"工作流模板不存在: {template_id}",
                category=ErrorCategory.NON_RETRYABLE,
                status_code=404
            )
        return {
            "success": True,
            "template": template
        }
    except PomeloError:
        raise
    except Exception as e:
        logger.error(f"获取工作流模板失败: {e}", exc_info=True)
        raise PomeloError(
            code=ErrorCode.UNKNOWN_ERROR,
            message=f"获取工作流模板失败: {str(e)}",
            category=ErrorCategory.NON_RETRYABLE,
            status_code=500
        )
