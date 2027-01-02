# -*- coding: utf-8 -*-
"""
柚绘 - 无限画布 API

画布只负责保存节点位置、连线、视口，不复制项目里的分镜内容。
前端把当前项目分镜映射成 Shot 节点，节点里只存 shotId。
"""

from __future__ import annotations

import json
from typing import Any, Dict, List, Literal, Optional

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, model_validator
from starlette.concurrency import run_in_threadpool

from models.canvas import RevisionConflict, delete_canvas, get_canvas, save_canvas
from services.project_manager import is_safe_id

router = APIRouter(prefix="/creative", tags=["无限画布"])

MAX_NODES = 500
MAX_EDGES = 1000
MAX_DOCUMENT_BYTES = 1_500_000


class CanvasViewportModel(BaseModel):
    model_config = ConfigDict(extra="forbid")
    x: float = Field(default=0, ge=-10_000_000, le=10_000_000)
    y: float = Field(default=0, ge=-10_000_000, le=10_000_000)
    zoom: float = Field(default=1, ge=0.1, le=4)


class CanvasPositionModel(BaseModel):
    model_config = ConfigDict(extra="forbid")
    x: float = Field(ge=-10_000_000, le=10_000_000)
    y: float = Field(ge=-10_000_000, le=10_000_000)


class CanvasNodeModel(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(min_length=1, max_length=120, pattern=r"^[A-Za-z0-9_.:-]+$")
    type: str = Field(min_length=1, max_length=32, pattern=r"^[a-z][a-z0-9_-]*$")
    position: CanvasPositionModel
    width: float = Field(default=340, ge=80, le=2000)
    height: float = Field(default=300, ge=50, le=2000)
    data: Dict[str, Any] = Field(default_factory=dict)


class CanvasEdgeModel(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(min_length=1, max_length=200, pattern=r"^[A-Za-z0-9_.:>-]+$")
    source: str = Field(min_length=1, max_length=120)
    target: str = Field(min_length=1, max_length=120)
    sourceHandle: Optional[str] = Field(default=None, max_length=64)
    targetHandle: Optional[str] = Field(default=None, max_length=64)
    type: Optional[str] = Field(default=None, max_length=32)
    label: Optional[str] = Field(default=None, max_length=80)
    animated: Optional[bool] = None
    data: Dict[str, Any] = Field(default_factory=dict)


class CanvasSaveRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    schemaVersion: Literal[1] = 1
    id: str = Field(default="", max_length=120)
    projectId: str = Field(default="", max_length=80)
    episode: int = Field(default=1, ge=1, le=9999)
    title: str = Field(default="项目画布", max_length=120)
    viewport: CanvasViewportModel = Field(default_factory=CanvasViewportModel)
    nodes: List[CanvasNodeModel] = Field(default_factory=list, max_length=MAX_NODES)
    edges: List[CanvasEdgeModel] = Field(default_factory=list, max_length=MAX_EDGES)
    revision: Optional[int] = Field(default=None, ge=0)
    updatedAt: Optional[float] = None
    expectedRevision: Optional[int] = Field(default=None, ge=0)

    @model_validator(mode="after")
    def validate_graph(self) -> "CanvasSaveRequest":
        node_ids = [node.id for node in self.nodes]
        if len(node_ids) != len(set(node_ids)):
            raise ValueError("节点 id 不能重复")
        node_id_set = set(node_ids)

        edge_ids = [edge.id for edge in self.edges]
        if len(edge_ids) != len(set(edge_ids)):
            raise ValueError("连线 id 不能重复")
        for edge in self.edges:
            if edge.source not in node_id_set or edge.target not in node_id_set:
                raise ValueError(f"连线 {edge.id} 指向了不存在的节点")
            if edge.source == edge.target:
                raise ValueError(f"连线 {edge.id} 不能连接自身")
        return self


@router.get("/projects/{project_id}/canvas")
async def get_project_canvas(
    project_id: str,
    episode: int = Query(default=1, ge=1, le=9999),
):
    """读取项目某一集的画布；还没有画布时返回 data=None。"""
    if not is_safe_id(project_id):
        raise HTTPException(status_code=400, detail="非法项目 ID")
    document = await run_in_threadpool(get_canvas, project_id, episode)
    return {"success": True, "data": document}


@router.put("/projects/{project_id}/canvas")
async def put_project_canvas(
    project_id: str,
    request: CanvasSaveRequest,
    episode: int = Query(default=1, ge=1, le=9999),
):
    """保存项目某一集的画布，带乐观锁 revision 避免覆盖较新的画布。"""
    if not is_safe_id(project_id):
        raise HTTPException(status_code=400, detail="非法项目 ID")
    if request.episode != episode:
        raise HTTPException(status_code=400, detail="请求体 episode 与查询参数不一致")

    document = request.model_dump(exclude={"expectedRevision"})
    document["projectId"] = project_id
    document["episode"] = episode
    document["id"] = request.id or f"canvas_{project_id}_{episode}"
    document["title"] = request.title or "项目画布"

    try:
        encoded_size = len(json.dumps(document, ensure_ascii=False).encode("utf-8"))
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="画布内容包含不可序列化的数据")
    if encoded_size > MAX_DOCUMENT_BYTES:
        raise HTTPException(status_code=413, detail="画布文档过大，请减少节点数据")

    try:
        saved = await run_in_threadpool(
            save_canvas,
            project_id,
            episode,
            document,
            request.expectedRevision,
        )
    except RevisionConflict as exc:
        raise HTTPException(
            status_code=409,
            detail={
                "message": str(exc),
                "currentRevision": exc.current_revision,
            },
        )
    return {"success": True, "data": saved}


@router.delete("/projects/{project_id}/canvas")
async def delete_project_canvas(
    project_id: str,
    episode: Optional[int] = Query(default=None, ge=1, le=9999),
):
    """删除项目画布；不传 episode 时删除该项目全部画布。"""
    if not is_safe_id(project_id):
        raise HTTPException(status_code=400, detail="非法项目 ID")
    deleted = await run_in_threadpool(delete_canvas, project_id, episode)
    return {"success": True, "deleted": deleted}
