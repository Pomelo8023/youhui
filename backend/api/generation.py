# -*- coding: utf-8 -*-
"""
柚绘 - 生成任务API
包含生成任务提交、状态查询、结果获取、任务管理、任务队列
"""

import asyncio
import re
import time
import uuid
from pathlib import Path
from typing import Optional, Dict, Any
from fastapi import APIRouter, HTTPException, BackgroundTasks, Query
from pydantic import BaseModel, Field, field_validator
from starlette.concurrency import run_in_threadpool

from adapters.model_registry import get_model_registry, is_local_model, resolve_model_id
from utils import (
    PomeloError,
    ErrorCode,
    ErrorCategory,
    get_logger,
    get_config,
    get_task_storage,
    get_task_queue,
    TaskPriority,
    get_connection_manager,
    broadcast_task_progress,
    broadcast_task_status_change,
    broadcast_task_completed,
    broadcast_task_failed,
)

router = APIRouter(tags=["生成任务"])

config = get_config()
logger = get_logger("api-generation", config.log_level)


# ==================== 数据模型 ====================

_SAFE_EXTRA_KEY_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_-]{0,48}$")
_RESERVED_EXTRA_KEYS = {
    "prompt", "resolution", "duration", "steps", "seed", "workflow_id",
    "model_id", "first_frame", "last_frame", "ref_images", "engine",
}


class GenerateRequest(BaseModel):
    model_id: str = Field(min_length=1, max_length=100)
    prompt: str = Field(min_length=1, max_length=20000)
    resolution: Optional[str] = Field(default="768原生", max_length=64)
    duration: Optional[int] = Field(default=5, ge=1, le=120)
    steps: Optional[int] = Field(default=12, ge=1, le=200)
    seed: Optional[int] = Field(default=-1, ge=-1, le=2**63 - 1)
    first_frame: Optional[str] = Field(default=None, max_length=4096)
    last_frame: Optional[str] = Field(default=None, max_length=4096)
    ref_images: Optional[list] = Field(default=None, max_length=16)
    workflow_id: Optional[str] = Field(default=None, max_length=128)
    extra_params: Optional[Dict[str, Any]] = None

    @field_validator("prompt")
    @classmethod
    def _prompt_not_blank(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("prompt 不能为空")
        return value

    @field_validator("ref_images")
    @classmethod
    def _ref_images_safe(cls, value):
        if value is None:
            return value
        for item in value:
            if not isinstance(item, str) or len(item) > 4096:
                raise ValueError("ref_images 只允许长度不超过 4096 的字符串路径")
        return value

    @field_validator("extra_params")
    @classmethod
    def _extra_params_safe(cls, value):
        if value is None:
            return value
        if len(value) > 30:
            raise ValueError("extra_params 参数过多（最多 30 个）")
        cleaned: Dict[str, Any] = {}
        for key, val in value.items():
            if not isinstance(key, str) or not _SAFE_EXTRA_KEY_RE.match(key):
                raise ValueError(f"extra_params 含非法参数名: {key!r}")
            if key.lower() in _RESERVED_EXTRA_KEYS:
                raise ValueError(f"extra_params 不允许覆盖核心参数: {key}")
            if isinstance(val, (dict, list)):
                raise ValueError(f"extra_params.{key} 只允许标量值")
            if isinstance(val, str) and len(val) > 2000:
                raise ValueError(f"extra_params.{key} 文本过长")
            cleaned[key] = val
        return cleaned


# ==================== 生成任务 ====================

async def _submit_via_task_queue(model_id: str, params: Dict[str, Any], adapter, is_local: bool) -> Dict[str, Any]:
    """通过全局 GPUTaskQueue 提交任务，真正应用 max_concurrent_* / max_queue_size 配置。

    队列 worker 持有本地/云端并发信号量；这里等待"提交完成"事件（不是整段视频生成完成），
    因此不会让 HTTP 请求一直挂到出片，同时避免并发提交打爆 ComfyUI/云端配额。
    """
    from utils.task_queue import TaskPriority

    queue = get_task_queue()
    await queue.start()

    done = asyncio.Event()
    holder: Dict[str, Any] = {}

    async def execute(p: Dict[str, Any]):
        try:
            job = await run_in_threadpool(adapter.generate, p)
            # 本地瞬时故障（ComfyUI 重启/连接抖动）重试一次
            if is_local and not job.get("success"):
                err_text = (job.get("error") or "").lower()
                transient = any(k in err_text for k in ("connection", "refused", "timeout", "timed out", "断开", "未就绪", "actively refused"))
                if transient:
                    logger.warning(f"提交失败，疑似瞬时故障，清理显存后重试一次: {job.get('error')}")
                    try:
                        from core.preflight import free_comfyui_memory
                        free_comfyui_memory(get_config().comfyui_url)
                    except Exception:  # noqa: BLE001
                        pass
                    await asyncio.sleep(2)
                    job = await run_in_threadpool(adapter.generate, p)
            holder["job"] = job
            return job
        except Exception as exc:  # noqa: BLE001
            holder["error"] = str(exc)
            raise
        finally:
            done.set()

    try:
        await queue.submit(
            job_id=f"pending-{uuid.uuid4().hex}",
            model_id=model_id,
            params=params,
            priority=TaskPriority.NORMAL,
            execute_func=execute,
        )
    except Exception as exc:  # noqa: BLE001
        raise PomeloError(
            code=ErrorCode.MODEL_GENERATION_FAILED,
            message=f"任务队列已满或不可用: {exc}",
            category=ErrorCategory.RETRYABLE,
            status_code=503,
        )

    await done.wait()
    if holder.get("error"):
        raise PomeloError(
            code=ErrorCode.MODEL_GENERATION_FAILED,
            message=f"生成失败: {holder['error']}",
            category=ErrorCategory.RETRYABLE,
            status_code=500,
        )
    job = holder.get("job")
    if not isinstance(job, dict):
        raise PomeloError(
            code=ErrorCode.MODEL_GENERATION_FAILED,
            message="生成失败: 适配器未返回有效结果",
            category=ErrorCategory.RETRYABLE,
            status_code=500,
        )
    return job


@router.post("/generate")
async def generate_video(request: GenerateRequest, background_tasks: BackgroundTasks):
    """提交视频生成任务"""
    try:
        logger.info(f"生成任务请求: model={request.model_id}, prompt={request.prompt[:50]}...")

        # 获取模型适配器（老前端/老配置里写的是 minimax-h3，映射到本地 H3 适配器）
        from workflow_engine.workflow_manager import MODEL_ID_ALIASES
        model_id = resolve_model_id(MODEL_ID_ALIASES.get(request.model_id, request.model_id))
        registry = get_model_registry()
        adapter = registry.get_adapter(model_id)
        if not adapter:
            raise PomeloError(
                code=ErrorCode.MODEL_NOT_FOUND,
                message=f"模型不存在: {request.model_id}",
                category=ErrorCategory.NON_RETRYABLE,
                status_code=404
            )

        # 构建生成参数
        # 全局种子防漂移：若用户未显式指定 seed，自动从项目级 global_seed 推导
        from utils.seed_manager import resolve_seed
        effective_seed = resolve_seed(request.seed if request.seed and request.seed >= 0 else None, shot_index=0)
        safe_extras = dict(request.extra_params or {})
        params = {
            "prompt": request.prompt,
            "resolution": request.resolution,
            "duration": request.duration,
            "steps": request.steps,
            "seed": effective_seed if effective_seed is not None else -1,
            "first_frame": request.first_frame,
            "last_frame": request.last_frame,
            "ref_images": request.ref_images or [],
            "workflow_id": request.workflow_id,
        }
        # extra_params 已在模型中过滤，禁止覆盖核心字段；同时保留嵌套副本供模板读取
        params.update(safe_extras)
        params["extra_params"] = safe_extras

        # 引擎类型只由模型配置/适配器/模板来源决定，不能由请求里的 extra_params.engine 伪造
        is_local = is_local_model(model_id)

        # 本地模型先做一次 ComfyUI 连通性预检：连不上就直接告诉用户，
        # 而不是排进队列后等半天再报一个看不懂的 connection refused
        if is_local:
            try:
                from core.diagnostics import check_comfyui
                pre = await asyncio.to_thread(check_comfyui, get_config().comfyui_url, timeout=2.0)
                if pre["status"] == "error":
                    # 地址可能过期（用户换了端口/第一次启动）——现扫一次再决定，
                    # 别让用户为"没点过扫描"买单
                    try:
                        from utils.comfyui_discovery import discover
                        got = await asyncio.to_thread(discover, deep=False, timeout=1.2)
                        if got.get("found"):
                            pre = await asyncio.to_thread(check_comfyui, got["url"], timeout=2.0)
                    except Exception as de:  # noqa: BLE001 - 扫描失败不影响原有报错
                        logger.debug(f"生成前自动扫描跳过: {de}")
                if pre["status"] == "error":
                    raise PomeloError(
                        code=ErrorCode.MODEL_GENERATION_FAILED,
                        message=f"ComfyUI 未就绪：{pre['message']}。{pre.get('hint', '')}",
                        category=ErrorCategory.RETRYABLE,
                        status_code=503,
                    )
            except PomeloError:
                raise
            except Exception as e:  # noqa: BLE001 - 预检失败不阻断云端/测试场景
                logger.debug(f"ComfyUI 预检跳过: {e}")

            # 显存自适应：按可用显存判断这次分辨率/时长跑不跑得动
            try:
                from core.preflight import check_vram_for_request
                vram = await asyncio.to_thread(
                    check_vram_for_request, get_config().comfyui_url, params["resolution"], params["duration"]
                )
                auto_downgrade = bool((request.extra_params or {}).get("auto_downgrade"))
                if vram.get("level") == "block":
                    if auto_downgrade and vram.get("recommend"):
                        params["resolution"] = vram["recommend"]["resolution"]
                        params["duration"] = vram["recommend"]["duration"]
                        logger.info(f"显存不足，已自动降档为 {params['resolution']} / {params['duration']}s")
                    else:
                        raise PomeloError(
                            code=ErrorCode.INVALID_PARAMS,
                            message=vram["message"],
                            category=ErrorCategory.RETRYABLE,
                            status_code=422,
                        )
                elif vram.get("level") == "warn":
                    logger.warning(f"显存偏紧: {vram['message']}")
            except PomeloError:
                raise
            except Exception as e:  # noqa: BLE001
                logger.debug(f"显存预检跳过: {e}")

        # 上传素材 + 提交工作流都是同步 HTTP，放线程里跑，经任务队列按并发上限调度
        job = await _submit_via_task_queue(model_id, params, adapter, is_local)
        
        # 检查是否成功
        if not job.get("success", False):
            error_msg = job.get("error", "生成失败")
            logger.error(f"生成任务失败: {error_msg}")
            raise PomeloError(
                code=ErrorCode.MODEL_GENERATION_FAILED,
                message=f"生成失败: {error_msg}",
                category=ErrorCategory.RETRYABLE,
                status_code=500
            )

        # 保存任务到存储（队列任务已由 worker 记录，真实 job_id 进入状态轮询）
        storage = get_task_storage()
        storage.save_task(
            job_id=job["job_id"],
            model_id=model_id,
            params=params,
            status=job.get("status", "pending")
        )

        # 后台任务：轮询任务状态
        background_tasks.add_task(poll_task_status, job["job_id"], model_id)

        logger.info(f"生成任务已提交: job_id={job['job_id']}")

        return {
            "success": True,
            "job_id": job["job_id"],
            "status": job.get("status", "pending"),
            "model_id": model_id,
            "message": "任务已提交，正在排队等待生成"
        }

    except PomeloError:
        raise
    except Exception as e:
        logger.error(f"生成任务失败: {e}", exc_info=True)
        raise PomeloError(
            code=ErrorCode.UNKNOWN_ERROR,
            message=f"生成任务失败: {str(e)}",
            category=ErrorCategory.NON_RETRYABLE,
            status_code=500
        )


def _note_finished() -> None:
    """任务结束后累计计数，够阈值就清理一次 ComfyUI history"""
    try:
        from core.preflight import note_task_finished
        note_task_finished(get_config().comfyui_url)
    except Exception:  # noqa: BLE001
        pass


def _release_gpu_if_local(model_id: str) -> None:
    """本地任务失败/取消后让 ComfyUI 卸载模型、回收显存

    不释放的话，上一轮失败占着的显存会一直留着；下一次提交会被
    "显存不足（当前可用 854MB）"这种自身预检挡回去，看起来像模型坏了。
    """
    try:
        if not is_local_model(model_id):
            return
        from core.preflight import free_comfyui_memory
        if free_comfyui_memory(get_config().comfyui_url):
            logger.info(f"已释放 ComfyUI 显存（任务结束: {model_id}）")
    except Exception as e:  # noqa: BLE001
        logger.debug(f"释放显存失败（忽略）: {e}")


async def poll_task_status(job_id: str, model_id: str):
    """后台轮询任务状态"""
    try:
        registry = get_model_registry()
        adapter = registry.get_adapter(model_id)
        if not adapter:
            return

        storage = get_task_storage()
        started_at = time.time()
        timeout = max(60, int(getattr(config, "task_timeout", 3600) or 3600))
        # 卡死看门狗：进度长时间不动就提示"可能卡住"，但由用户决定继续等还是取消
        stall_timeout = max(60, int(getattr(config, "stall_timeout", 600) or 600))
        interval = 2.0
        last_progress: Optional[float] = None
        last_change_at = time.time()
        stall_reported = False

        while True:
            # 用户取消 / 已被其他地方改状态，立即停止轮询
            task_row = storage.get_task(job_id) or {}
            if task_row.get("status") in ("cancelled", "completed", "failed"):
                break

            try:
                status = adapter.get_status(job_id)
                current_status = status.get("status", "unknown")
                progress = status.get("progress", 0) or 0
                stage = status.get("stage", "") or ""

                if current_status in ["completed", "success"]:
                    result = adapter.get_result(job_id)
                    if result.get("success"):
                        storage.update_task(job_id, {
                            "status": "completed", "progress": 100,
                            "message": "生成完成", "result": result,
                        })
                        await broadcast_task_completed(job_id, result)
                        logger.info(f"任务完成: {job_id}")
                        _note_finished()
                    else:
                        err = result.get("error") or "结果获取失败"
                        storage.update_task(job_id, {"status": "failed", "error": err})
                        await broadcast_task_failed(job_id, err)
                        logger.error(f"任务完成但取结果失败: {job_id}, error={err}")
                        _release_gpu_if_local(model_id)
                        _note_finished()
                    break

                if current_status in ["failed", "error", "cancelled"]:
                    error = status.get("error") or ("任务已取消" if current_status == "cancelled" else "未知错误")
                    final = "cancelled" if current_status == "cancelled" else "failed"
                    storage.update_task(job_id, {"status": final, "error": error})
                    await broadcast_task_failed(job_id, error)
                    logger.error(f"任务失败: {job_id}, error={error}")
                    _release_gpu_if_local(model_id)
                    _note_finished()
                    break

                # 普通进度更新（同时落库，刷新页面也能看到最新状态）
                if progress != last_progress:
                    last_progress = progress
                    last_change_at = time.time()
                    stall_reported = False

                stage_text = stage
                if time.time() - last_change_at > stall_timeout:
                    minutes = int((time.time() - last_change_at) // 60)
                    stage_text = f"{stage}（进度已 {minutes} 分钟无变化，可能卡住，可继续等待或取消）"
                    if not stall_reported:
                        stall_reported = True
                        logger.warning(f"任务疑似卡住: {job_id}, 已 {minutes} 分钟无进度变化")

                storage.update_task(job_id, {
                    "status": current_status, "progress": int(progress), "message": stage_text,
                })
                await broadcast_task_progress(job_id, progress, {**status, "stage": stage_text})

            except Exception as e:  # noqa: BLE001
                logger.error(f"轮询任务状态失败: {job_id}, error={e}")

            if time.time() - started_at > timeout:
                msg = f"生成超时（超过 {timeout} 秒）"
                storage.update_task(job_id, {"status": "failed", "error": msg})
                await broadcast_task_failed(job_id, msg)
                logger.error(f"任务超时: {job_id}")
                _release_gpu_if_local(model_id)
                break

            await asyncio.sleep(interval)

    except Exception as e:  # noqa: BLE001
        logger.error(f"轮询任务异常: {job_id}, error={e}", exc_info=True)


@router.get("/generate/{job_id}/status")
async def get_generation_status(job_id: str, model_id: Optional[str] = Query(None)):
    """获取生成任务状态"""
    try:
        # 如果没有指定model_id，从存储中查找
        if not model_id:
            storage = get_task_storage()
            task = storage.get_task(job_id)
            if task:
                model_id = task.get("model_id")

        if not model_id:
            raise PomeloError(
                code=ErrorCode.INVALID_PARAMS,
                message="缺少model_id参数",
                category=ErrorCategory.NON_RETRYABLE,
                status_code=400
            )

        registry = get_model_registry()
        from workflow_engine.workflow_manager import MODEL_ID_ALIASES
        model_id = resolve_model_id(MODEL_ID_ALIASES.get(model_id, model_id)) if model_id else model_id
        adapter = registry.get_adapter(model_id) if model_id else None
        if not adapter:
            raise PomeloError(
                code=ErrorCode.MODEL_NOT_FOUND,
                message=f"模型不存在: {model_id}",
                category=ErrorCategory.NON_RETRYABLE,
                status_code=404
            )

        status = adapter.get_status(job_id)

        # 进程重启后适配器内存里的任务已丢失，此时回落到数据库里的持久状态，
        # 否则前端会看到"任务不存在"，但任务其实已经跑完/失败了
        if status.get("error") == "任务不存在":
            task = get_task_storage().get_task(job_id)
            if task:
                return {
                    "success": True,
                    "job_id": job_id,
                    "status": task.get("status", "unknown"),
                    "progress": task.get("progress", 0),
                    "message": task.get("message", "") or task.get("error", ""),
                    "stage": task.get("message", ""),
                    "error": task.get("error", ""),
                    "source": "storage",
                }

        # 扁平化返回结构，兼容前端期望的格式
        return {
            "success": True,
            "job_id": job_id,
            "status": status.get("status", "unknown"),
            "progress": status.get("progress", 0),
            "message": status.get("stage", status.get("message", "")),
            "stage": status.get("stage", ""),
            "error": status.get("error", "")
        }

    except PomeloError:
        raise
    except Exception as e:
        logger.error(f"获取任务状态失败: {e}", exc_info=True)
        raise PomeloError(
            code=ErrorCode.UNKNOWN_ERROR,
            message=f"获取任务状态失败: {str(e)}",
            category=ErrorCategory.NON_RETRYABLE,
            status_code=500
        )


@router.get("/generate/{job_id}/result")
async def get_generation_result(job_id: str, model_id: Optional[str] = Query(None)):
    """获取生成任务结果"""
    try:
        # 如果没有指定model_id，从存储中查找
        if not model_id:
            storage = get_task_storage()
            task = storage.get_task(job_id)
            if task:
                model_id = task.get("model_id")

        if not model_id:
            raise PomeloError(
                code=ErrorCode.INVALID_PARAMS,
                message="缺少model_id参数",
                category=ErrorCategory.NON_RETRYABLE,
                status_code=400
            )

        registry = get_model_registry()
        model_id = resolve_model_id(model_id)
        adapter = registry.get_adapter(model_id)
        if not adapter:
            raise PomeloError(
                code=ErrorCode.MODEL_NOT_FOUND,
                message=f"模型不存在: {model_id}",
                category=ErrorCategory.NON_RETRYABLE,
                status_code=404
            )

        result = adapter.get_result(job_id)

        # 适配器内存丢失时用数据库里的结果兜底
        if not result or not result.get("success"):
            stored = get_task_storage().get_task(job_id) or {}
            if stored.get("result"):
                result = stored["result"]

        return {
            "success": True,
            "job_id": job_id,
            "result": result
        }

    except PomeloError:
        raise
    except Exception as e:
        logger.error(f"获取任务结果失败: {e}", exc_info=True)
        raise PomeloError(
            code=ErrorCode.UNKNOWN_ERROR,
            message=f"获取任务结果失败: {str(e)}",
            category=ErrorCategory.NON_RETRYABLE,
            status_code=500
        )


# ==================== 任务管理 ====================

@router.get("/tasks/list")
async def list_tasks(
    status: Optional[str] = Query(None),
    model_id: Optional[str] = Query(None),
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0)
):
    """列出所有任务"""
    try:
        storage = get_task_storage()
        tasks = storage.list_tasks(status=status, model_id=model_id, limit=limit, offset=offset)
        total = storage.count_tasks(status=status, model_id=model_id)
        return {
            "success": True,
            "tasks": tasks,
            "total": total,
            "limit": limit,
            "offset": offset
        }
    except Exception as e:
        logger.error(f"列出任务失败: {e}", exc_info=True)
        raise PomeloError(
            code=ErrorCode.UNKNOWN_ERROR,
            message=f"列出任务失败: {str(e)}",
            category=ErrorCategory.NON_RETRYABLE,
            status_code=500
        )


@router.get("/tasks/{job_id}")
async def get_task(job_id: str):
    """获取指定任务详情"""
    try:
        storage = get_task_storage()
        task = storage.get_task(job_id)
        if not task:
            raise PomeloError(
                code=ErrorCode.TASK_NOT_FOUND,
                message=f"任务不存在: {job_id}",
                category=ErrorCategory.NON_RETRYABLE,
                status_code=404
            )
        return {
            "success": True,
            "task": task
        }
    except PomeloError:
        raise
    except Exception as e:
        logger.error(f"获取任务详情失败: {e}", exc_info=True)
        raise PomeloError(
            code=ErrorCode.UNKNOWN_ERROR,
            message=f"获取任务详情失败: {str(e)}",
            category=ErrorCategory.NON_RETRYABLE,
            status_code=500
        )


@router.delete("/tasks/{job_id}")
async def delete_task(job_id: str):
    """删除指定任务"""
    try:
        storage = get_task_storage()
        success = storage.delete_task(job_id)
        if not success:
            raise PomeloError(
                code=ErrorCode.TASK_NOT_FOUND,
                message=f"任务不存在: {job_id}",
                category=ErrorCategory.NON_RETRYABLE,
                status_code=404
            )
        return {
            "success": True,
            "message": "任务已删除",
            "job_id": job_id
        }
    except PomeloError:
        raise
    except Exception as e:
        logger.error(f"删除任务失败: {e}", exc_info=True)
        raise PomeloError(
            code=ErrorCode.UNKNOWN_ERROR,
            message=f"删除任务失败: {str(e)}",
            category=ErrorCategory.NON_RETRYABLE,
            status_code=500
        )


@router.post("/tasks/clear-completed")
async def clear_completed_tasks():
    """清除所有已完成的任务"""
    try:
        storage = get_task_storage()
        count = storage.clear_completed_tasks()
        return {
            "success": True,
            "message": f"已清除 {count} 个已完成任务",
            "cleared_count": count
        }
    except Exception as e:
        logger.error(f"清除已完成任务失败: {e}", exc_info=True)
        raise PomeloError(
            code=ErrorCode.UNKNOWN_ERROR,
            message=f"清除已完成任务失败: {str(e)}",
            category=ErrorCategory.NON_RETRYABLE,
            status_code=500
        )


# ==================== 任务队列 ====================

@router.get("/queue/stats")
async def get_queue_stats():
    """获取任务队列统计信息"""
    try:
        task_queue = get_task_queue()
        stats = task_queue.get_stats()
        return {
            "success": True,
            "stats": stats
        }
    except Exception as e:
        logger.error(f"获取队列统计失败: {e}", exc_info=True)
        raise PomeloError(
            code=ErrorCode.UNKNOWN_ERROR,
            message=f"获取队列统计失败: {str(e)}",
            category=ErrorCategory.NON_RETRYABLE,
            status_code=500
        )


@router.post("/queue/{job_id}/cancel")
async def cancel_task(job_id: str, model_id: Optional[str] = Query(None)):
    """
    取消任务。

    之前只查 GPU 任务队列，但 /generate 根本不往队列里塞任务，
    所以取消永远返回 404。现在按三条链路依次尝试：
    1) 任务队列（排队中的）
    2) 模型适配器 → ComfyUI（/queue 删除 + /interrupt 中断）
    3) 数据库状态兜底，至少让前端不再卡在"生成中"
    """
    try:
        storage = get_task_storage()
        task = storage.get_task(job_id) or {}
        if not task:
            raise PomeloError(
                code=ErrorCode.TASK_NOT_FOUND,
                message=f"任务不存在: {job_id}",
                category=ErrorCategory.NON_RETRYABLE,
                status_code=404
            )
        if task.get("status") in ("completed", "failed", "cancelled"):
            return {"success": False, "message": f"任务已结束（{task.get('status')}）", "job_id": job_id}

        cancelled = False
        details = []

        # 1) 队列里的任务
        try:
            if get_task_queue().cancel_task(job_id):
                cancelled = True
                details.append("已从任务队列移除")
        except Exception as e:  # noqa: BLE001
            logger.debug(f"队列取消失败（可忽略）: {e}")

        # 2) 无论队列是否命中，都要通知 ComfyUI 停掉 GPU 上的任务，
        #    否则界面上取消了，显卡还在白烧
        mid = resolve_model_id(model_id or task.get("model_id"))
        try:
            adapter = get_model_registry().get_adapter(mid) if mid else None
            if adapter and hasattr(adapter, "cancel"):
                res = adapter.cancel(job_id)
                if res.get("success"):
                    cancelled = True
                    details.append(res.get("detail", "已通知 ComfyUI 取消"))
        except Exception as e:  # noqa: BLE001
            logger.warning(f"适配器取消失败: {e}")

        detail = "；".join(d for d in details if d)

        # 3) 状态兜底：即使 ComfyUI 已经跑完，也让前端不再显示生成中
        storage.update_task(job_id, {"status": "cancelled", "message": "已取消"})
        try:
            await broadcast_task_status_change(job_id, "cancelled", {"reason": detail or "用户取消"})
        except Exception:  # noqa: BLE001
            pass

        return {
            "success": True,
            "message": "任务已取消" + (f"（{detail}）" if detail else "（已标记取消）"),
            "job_id": job_id
        }
    except PomeloError:
        raise
    except Exception as e:  # noqa: BLE001
        logger.error(f"取消任务失败: {e}", exc_info=True)
        raise PomeloError(
            code=ErrorCode.UNKNOWN_ERROR,
            message=f"取消任务失败: {str(e)}",
            category=ErrorCategory.NON_RETRYABLE,
            status_code=500
        )


# ==================== 结果文件代理 ====================

@router.get("/generate/file")
async def serve_generated_file(
    filename: str = Query(...),
    subfolder: str = Query(""),
    type: str = Query("output"),
    base: Optional[str] = Query(None, description="ComfyUI 地址，可选"),
):
    """
    代理 ComfyUI 的输出文件。

    前端直接访问 http://127.0.0.1:8188/view 会被跨域/端口限制挡住，
    这里在后端读本地文件返回，路径做了目录穿越校验。
    """
    from fastapi.responses import FileResponse
    from workflow_engine.workflow_engine import OutputExtractor

    def _safe_join(base: Path, name: str, sub: str) -> Path:
        """把相对路径拼到 base 下，并确保结果仍在 base 内

        不能用 str.startswith：`output_x` 也以 `output` 开头，
        拼出 `../output_x/secret.txt` 就能绕过前缀检查读到别的目录。
        Python 3.9+ 用 Path.is_relative_to，边界判断才是按路径段做的。
        """
        base = base.resolve()
        path = (base / sub / name).resolve() if sub else (base / name).resolve()
        if path != base and not path.is_relative_to(base):
            raise HTTPException(status_code=400, detail="非法文件路径")
        return path

    bases = [Path(OutputExtractor.resolve_comfyui_output_dir()).resolve()]
    # 产物兜底会下载到柚绘自己的 output（自动拉起 ComfyUI 时也写这里），
    # 只查 ComfyUI 的 output 会导致"视频明明在、预览 404"
    try:
        from core.runtime_paths import app_root
        out = Path(get_config().output_dir or "output")
        if not out.is_absolute():
            out = app_root() / out
        own = out.resolve()
        if own not in bases:
            bases.append(own)
    except Exception as exc:  # noqa: BLE001 - 兜底目录拿不到不影响主路径
        logger.debug(f"附加产物目录失败: {exc}")

    for base in bases:
        candidate = _safe_join(base, filename, subfolder)
        if candidate.is_file():
            return FileResponse(str(candidate))

    raise HTTPException(status_code=404, detail=f"文件不存在: {filename}")

