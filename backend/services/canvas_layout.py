# -*- coding: utf-8 -*-
"""
柚绘 - 画布自动排布（后端 / MCP 复用）

与前端 src/canvas/ops.ts 的排布规则保持一致：
- 分镜节点：四列网格
- 素材节点：统一排在分镜区上方一行，保留已有素材节点与顺序
- 顺序连线跟随分镜顺序，参考连线跟随 Shot 的绑定字段 + 已放置的素材节点
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

SHOT_NODE_WIDTH = 340
SHOT_NODE_HEIGHT = 300
ASSET_NODE_WIDTH = 220
ASSET_NODE_HEIGHT = 168
CANVAS_COLUMNS = 4
CANVAS_GAP_X = 90
CANVAS_GAP_Y = 80
ASSET_GAP_X = 40
ASSET_ROW_Y = -(ASSET_NODE_HEIGHT + 72)


def shot_node_id(shot_id: str) -> str:
    return f"shot:{shot_id}"


def asset_node_id(asset_type: str, asset_id: str) -> str:
    return f"asset:{asset_type}:{asset_id}"


def layout_position(index: int) -> Tuple[float, float]:
    safe = max(0, int(index))
    return (
        float((safe % CANVAS_COLUMNS) * (SHOT_NODE_WIDTH + CANVAS_GAP_X)),
        float((safe // CANVAS_COLUMNS) * (SHOT_NODE_HEIGHT + CANVAS_GAP_Y)),
    )


def _clean_shots(shots: Any) -> List[Dict[str, Any]]:
    if not isinstance(shots, list):
        return []
    return [shot for shot in shots if isinstance(shot, dict) and shot.get("id")]


def _shot_nodes(shots: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    nodes: List[Dict[str, Any]] = []
    for index, shot in enumerate(shots):
        x, y = layout_position(index)
        nodes.append({
            "id": shot_node_id(str(shot.get("id"))),
            "type": "shot",
            "position": {"x": x, "y": y},
            "width": SHOT_NODE_WIDTH,
            "height": SHOT_NODE_HEIGHT,
            "data": {"shotId": str(shot.get("id"))},
        })
    return nodes


def _asset_nodes(existing: Optional[Dict[str, Any]]) -> List[Dict[str, Any]]:
    if not isinstance(existing, dict):
        return []
    raw_nodes = existing.get("nodes")
    if not isinstance(raw_nodes, list):
        return []
    assets: List[Dict[str, Any]] = []
    for node in raw_nodes:
        if not isinstance(node, dict):
            continue
        if node.get("type") == "shot" or not isinstance(node.get("id"), str):
            continue
        data = node.get("data") if isinstance(node.get("data"), dict) else {}
        assets.append({
            "id": node["id"],
            "type": str(node.get("type") or "asset"),
            "position": {"x": 0, "y": ASSET_ROW_Y},
            "width": ASSET_NODE_WIDTH,
            "height": ASSET_NODE_HEIGHT,
            "data": data,
        })
    # 保留用户已有素材顺序：按原来的 y、x、id 排
    raw_positions = {
        node.get("id"): node.get("position")
        for node in raw_nodes
        if isinstance(node, dict) and isinstance(node.get("id"), str)
    }

    def sort_key(node: Dict[str, Any]) -> Tuple[float, float, str]:
        pos = raw_positions.get(node["id"])
        if not isinstance(pos, dict):
            return (0.0, 0.0, node["id"])
        try:
            return (float(pos.get("y") or 0), float(pos.get("x") or 0), node["id"])
        except (TypeError, ValueError):
            return (0.0, 0.0, node["id"])

    assets.sort(key=sort_key)
    for index, node in enumerate(assets):
        node["position"] = {
            "x": float(index * (ASSET_NODE_WIDTH + ASSET_GAP_X)),
            "y": float(ASSET_ROW_Y),
        }
    return assets


def _sequence_edges(shots: List[Dict[str, Any]], node_ids: set) -> List[Dict[str, Any]]:
    edges: List[Dict[str, Any]] = []
    for index in range(1, len(shots)):
        source_id = shot_node_id(str(shots[index - 1].get("id")))
        target_id = shot_node_id(str(shots[index].get("id")))
        if source_id not in node_ids or target_id not in node_ids:
            continue
        edges.append({
            "id": f"seq:{source_id}->{target_id}",
            "source": source_id,
            "target": target_id,
            "sourceHandle": "out",
            "targetHandle": "in",
            "type": "smoothstep",
            "data": {"relation": "sequence"},
        })
    return edges


def _reference_edges(
    assets: List[Dict[str, Any]],
    shots: List[Dict[str, Any]],
    node_ids: set,
) -> List[Dict[str, Any]]:
    asset_keys = set()
    for node in assets:
        data = node.get("data") or {}
        asset_type = str(data.get("assetType") or "")
        asset_id = str(data.get("assetId") or "")
        if asset_type and asset_id:
            asset_keys.add(f"{asset_type}:{asset_id}")

    edges: List[Dict[str, Any]] = []
    seen = set()

    def push(asset_type: str, asset_id: str, shot_id: str) -> None:
        source_id = asset_node_id(asset_type, asset_id)
        target_id = shot_node_id(shot_id)
        if source_id not in node_ids or target_id not in node_ids:
            return
        if f"{asset_type}:{asset_id}" not in asset_keys:
            return
        edge_id = f"ref:{source_id}->{target_id}"
        if edge_id in seen:
            return
        seen.add(edge_id)
        edges.append({
            "id": edge_id,
            "source": source_id,
            "target": target_id,
            "sourceHandle": "out",
            "targetHandle": "in",
            "type": "smoothstep",
            "data": {"relation": "reference", "assetType": asset_type, "assetId": asset_id},
        })

    for shot in shots:
        shot_id = str(shot.get("id"))
        char_ids = shot.get("characterIds")
        if isinstance(char_ids, list):
            for char_id in char_ids:
                push("character", str(char_id), shot_id)
        scene_id = shot.get("sceneId")
        if scene_id:
            push("scene", str(scene_id), shot_id)
        prop_ids = shot.get("propIds")
        if isinstance(prop_ids, list):
            for prop_id in prop_ids:
                push("prop", str(prop_id), shot_id)
    return edges


def auto_layout_document(
    project_id: str,
    episode: int,
    shots: Any,
    existing: Optional[Dict[str, Any]] = None,
    title: str = "项目画布",
) -> Dict[str, Any]:
    """按当前分镜生成一份自动排布后的画布保存请求体。"""
    clean_shots = _clean_shots(shots)
    assets = _asset_nodes(existing)
    shot_nodes = _shot_nodes(clean_shots)
    nodes = [*assets, *shot_nodes]
    node_ids = {node["id"] for node in nodes}
    edges = [
        *_sequence_edges(clean_shots, node_ids),
        *_reference_edges(assets, clean_shots, node_ids),
    ]

    viewport = {"x": 0, "y": 0, "zoom": 1}
    if isinstance(existing, dict) and isinstance(existing.get("viewport"), dict):
        raw_viewport = existing["viewport"]
        try:
            viewport = {
                "x": float(raw_viewport.get("x") or 0),
                "y": float(raw_viewport.get("y") or 0),
                "zoom": float(raw_viewport.get("zoom") or 1),
            }
        except (TypeError, ValueError):
            pass

    clean_title = str((existing or {}).get("title") or title or "项目画布")[:120]
    return {
        "schemaVersion": 1,
        "id": str((existing or {}).get("id") or f"canvas_{project_id}_{episode}")[:120],
        "projectId": project_id,
        "episode": int(episode),
        "title": clean_title,
        "viewport": viewport,
        "nodes": nodes,
        "edges": edges,
    }
