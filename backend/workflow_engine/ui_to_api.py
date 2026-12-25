# -*- coding: utf-8 -*-
"""
把 ComfyUI「界面格式」(UI, 带 nodes/links 的那份 JSON) 转换成「API 格式」
({node_id: {class_type, inputs}})，方便直接 POST /prompt。

为什么需要：
- ComfyUI 里 Ctrl+S 存出来的、以及网上分享的绝大多数工作流都是 UI 格式，
  后端提交必须用 API 格式，否则 /prompt 会直接报错。
- UI 格式里混着 Note / Reroute / SetNode / GetNode 这类"排版用"节点，
  转换时要把它们消掉，并把连线接回真正的上游。
"""

from __future__ import annotations

import copy
from typing import Any, Dict, List, Optional, Tuple

# 只是画布上用来整理线路的节点，不进 API
VIRTUAL_TYPES = {"Reroute", "SetNode", "GetNode"}
# 注释 / 预览 / 纯占位节点，转换时直接丢掉
DROP_TYPES = {
    "Note", "MarkdownNote", "PreviewImage", "PreviewAudio", "PreviewVideo",
    "ShowText|pysssss", "easy showAnything", "忽略多组孤海",
    # rgthree 的对比视图只是画布上看图用的，带临时 url 控件，进 API 只会报错
    "Image Comparer (rgthree)", "Image Comparer",
}
# 种子类控件后面常跟一个"生成后控制"字符串，转换时要跳过
SEED_CONTROL_VALUES = {"fixed", "randomize", "increment", "decrement"}
SEED_NAMES = {"seed", "noise_seed"}


class ConversionResult:
    def __init__(self, workflow: Dict[str, Any], warnings: List[str], dropped: List[str]):
        self.workflow = workflow
        self.warnings = warnings
        self.dropped = dropped

    def __bool__(self) -> bool:
        return bool(self.workflow)


def _declared_widget_names(node: Dict[str, Any]) -> List[str]:
    names: List[str] = []
    for entry in node.get("inputs") or []:
        if not isinstance(entry, dict) or "widget" not in entry:
            continue
        name = (entry.get("widget") or {}).get("name") or entry.get("name")
        if name and name != "upload":
            names.append(name)
    return names


def _map_widget_values(node: Dict[str, Any]) -> Dict[str, Any]:
    """把 widgets_values 变成 {名字: 值}"""
    named = node.get("widgets_values_named")
    if isinstance(named, dict) and named:
        return dict(named)

    values = node.get("widgets_values")
    if isinstance(values, dict):
        return dict(values)
    if not isinstance(values, list):
        return {}

    names = _declared_widget_names(node)
    result: Dict[str, Any] = {}
    vi = 0
    for name in names:
        if vi >= len(values):
            break
        result[name] = values[vi]
        vi += 1
        # seed + 生成后控制 是两项
        if name in SEED_NAMES and vi < len(values):
            if isinstance(values[vi], str) and values[vi] in SEED_CONTROL_VALUES:
                vi += 1
    return result


def _normalize_links(raw_links: Any) -> Dict[int, Dict[str, Any]]:
    """把两种连线格式（[id, origin, slot, target, slot, type] / dict）统一成 dict"""
    result: Dict[int, Dict[str, Any]] = {}
    for item in raw_links or []:
        if isinstance(item, list) and len(item) >= 5:
            try:
                link_id = int(item[0])
            except (TypeError, ValueError):
                continue
            result[link_id] = {
                "id": link_id,
                "origin_id": item[1],
                "origin_slot": int(item[2] or 0),
                "target_id": item[3],
                "target_slot": int(item[4] or 0),
                "type": item[5] if len(item) > 5 else "",
            }
        elif isinstance(item, dict) and item.get("id") is not None:
            try:
                link_id = int(item["id"])
            except (TypeError, ValueError):
                continue
            result[link_id] = {
                "id": link_id,
                "origin_id": item.get("origin_id"),
                "origin_slot": int(item.get("origin_slot") or 0),
                "target_id": item.get("target_id"),
                "target_slot": int(item.get("target_slot") or 0),
                "type": item.get("type") or "",
            }
    return result


def _bind_input(nodes_by_id: Dict[Any, Dict[str, Any]], target_id: Any, slot: int, link_id: int) -> None:
    """把上游连线写回目标节点对应输入槽，供后续 UI→API 解析使用"""
    node = nodes_by_id.get(target_id)
    if not node:
        return
    entries = node.get("inputs") or []
    if 0 <= slot < len(entries) and isinstance(entries[slot], dict):
        entries[slot]["link"] = link_id


def _clear_input_link(nodes_by_id: Dict[Any, Dict[str, Any]], target_id: Any, slot: int) -> None:
    """子图输入改用控件值时，清掉内部残留的旧连线 id，否则转换时会误报连线无法解析"""
    node = nodes_by_id.get(target_id)
    if not node:
        return
    entries = node.get("inputs") or []
    if 0 <= slot < len(entries) and isinstance(entries[slot], dict):
        entries[slot]["link"] = None


def _apply_input_override(node: Optional[Dict[str, Any]], slot: int, value: Any) -> bool:
    """子图实例上用控件给的值，落到内部节点对应输入上"""
    if not node:
        return False
    entries = node.get("inputs") or []
    name = None
    if 0 <= slot < len(entries) and isinstance(entries[slot], dict):
        name = entries[slot].get("name") or (entries[slot].get("widget") or {}).get("name")
    if not name:
        return False
    node.setdefault("_input_overrides", {})[name] = value
    return True


def expand_subgraphs(ui_workflow: Dict[str, Any]) -> Tuple[Dict[str, Any], List[str]]:
    """
    把工作流里的子图实例（class_type 是 UUID 的那种）展开成平铺节点。

    ComfyUI 的 /prompt 只接受平铺的 API 图，子图是前端概念；以前直接把
    子图当普通节点转换，提交时必然报 unknown node type。这里按子图定义
    把内部节点搬进主图，并把三个方向的连线接回去：
      1. 主图 → 子图输入槽    → 内部真正消费这个输入的节点
      2. 子图内部节点之间     → 换个不冲突的 id，连线照搬
      3. 子图输出槽 → 主图    → 内部真正产出这个输出的节点
    子图上用控件给的值（没有连线的那种，比如 prompt）会作为内部节点的
    输入覆盖值一起带下去。
    """
    subgraphs: Dict[str, Dict[str, Any]] = {}
    for sub in (ui_workflow.get("definitions") or {}).get("subgraphs") or []:
        if isinstance(sub, dict) and sub.get("id"):
            subgraphs[str(sub["id"])] = sub

    if not subgraphs:
        return ui_workflow, []

    nodes: List[Dict[str, Any]] = [copy.deepcopy(n) for n in ui_workflow.get("nodes") or [] if isinstance(n, dict)]
    links = _normalize_links(ui_workflow.get("links"))
    warnings: List[str] = []

    next_node_id = max([n["id"] for n in nodes if isinstance(n.get("id"), int)] + [0]) + 1
    next_link_id = max(list(links.keys()) + [0]) + 1

    guard = 0
    while guard < 64:
        guard += 1
        instances = [n for n in nodes if str(n.get("type")) in subgraphs]
        if not instances:
            break

        inst = instances[0]
        inst_id = inst.get("id")
        sub = subgraphs[str(inst.get("type"))]
        sub_inputs = sub.get("inputs") or []
        inst_inputs = inst.get("inputs") or []
        named = inst.get("widgets_values_named") if isinstance(inst.get("widgets_values_named"), dict) else {}
        values = inst.get("widgets_values")

        nodes.remove(inst)

        def slot_binding(idx: int) -> Tuple[str, Any]:
            """子图第 idx 个输入在主图上的来源：连线 / 控件值 / 无"""
            if idx < len(inst_inputs) and isinstance(inst_inputs[idx], dict):
                entry = inst_inputs[idx]
                if entry.get("link") is not None:
                    return "link", entry["link"]
                name = entry.get("name")
                if name in named:
                    return "value", named[name]
            name = sub_inputs[idx].get("name") if idx < len(sub_inputs) else None
            if name and name in named:
                return "value", named[name]
            if isinstance(values, list) and idx < len(values):
                return "value", values[idx]
            return "none", None

        # 1. 把子图内部节点搬进主图，分配不冲突的 id
        id_map: Dict[str, Any] = {}
        for inner in sub.get("nodes") or []:
            inner_id = inner.get("id")
            if str(inner_id) in ("-10", "-20"):
                continue
            new_node = copy.deepcopy(inner)
            new_node["id"] = next_node_id
            next_node_id += 1
            id_map[str(inner_id)] = new_node["id"]
            nodes.append(new_node)

        nodes_by_id = {n.get("id"): n for n in nodes}

        # 2. 子图输入在主图上的实际来源，先记下来再改连线
        feeds: Dict[int, Tuple[Any, int]] = {}
        for link in links.values():
            if link["target_id"] == inst_id:
                feeds[int(link["target_slot"])] = (link["origin_id"], int(link["origin_slot"]))

        inner_links = _normalize_links(sub.get("links"))
        input_binding: Dict[int, Tuple[Any, int]] = {}
        out_source: Dict[int, Tuple[str, Any, int]] = {}

        for link in inner_links.values():
            origin_id = str(link["origin_id"])
            target_id = str(link["target_id"])

            if target_id == "-20":  # 子图输出
                if origin_id == "-10":
                    out_source[int(link["target_slot"])] = ("input", int(link["origin_slot"]), 0)
                elif origin_id in id_map:
                    out_source[int(link["target_slot"])] = ("node", id_map[origin_id], int(link["origin_slot"]))
                continue

            if target_id not in id_map:
                continue

            if origin_id == "-10":  # 子图输入 → 内部节点
                idx = int(link["origin_slot"])
                target_slot = int(link["target_slot"])
                input_binding[idx] = (id_map[target_id], target_slot)
                kind, value = slot_binding(idx)
                if kind != "link":
                    _clear_input_link(nodes_by_id, id_map[target_id], target_slot)
                if kind == "value" and not _apply_input_override(nodes_by_id.get(id_map[target_id]), target_slot, value):
                    warnings.append(f"子图 {inst_id} 的输入 {idx} 无法写进内部节点，已跳过")
            elif origin_id in id_map:  # 内部节点之间
                new_id = next_link_id
                next_link_id += 1
                links[new_id] = {
                    "id": new_id,
                    "origin_id": id_map[origin_id],
                    "origin_slot": int(link["origin_slot"]),
                    "target_id": id_map[target_id],
                    "target_slot": int(link["target_slot"]),
                    "type": link.get("type", ""),
                }
                _bind_input(nodes_by_id, id_map[target_id], int(link["target_slot"]), new_id)

        # 3. 主图上连到子图实例的线，改接到内部节点
        for link_id, link in list(links.items()):
            if link["target_id"] == inst_id:
                idx = int(link["target_slot"])
                if idx in input_binding:
                    inner_id, inner_slot = input_binding[idx]
                    link["target_id"] = inner_id
                    link["target_slot"] = inner_slot
                    _bind_input(nodes_by_id, inner_id, inner_slot, link_id)
                else:
                    links.pop(link_id, None)
                    warnings.append(f"子图 {inst_id} 的输入 {idx} 在内部没有对应节点，连线已断开")

        # 4. 从子图实例出去的线，改成内部真正的产出节点
        for link_id, link in list(links.items()):
            if link["origin_id"] != inst_id:
                continue
            slot = int(link["origin_slot"])
            source = out_source.get(slot)
            if source and source[0] == "node" and source[1] is not None:
                link["origin_id"] = source[1]
                link["origin_slot"] = source[2]
            elif source and source[0] == "input" and source[1] in feeds:
                link["origin_id"], link["origin_slot"] = feeds[source[1]]
            else:
                links.pop(link_id, None)
                warnings.append(f"子图 {inst_id} 的输出 {slot} 在内部没有来源，连线已断开")

    flattened = dict(ui_workflow)
    flattened["nodes"] = nodes
    flattened["links"] = [
        [link["id"], link["origin_id"], link["origin_slot"], link["target_id"], link["target_slot"], link.get("type", "")]
        for link in links.values()
    ]
    flattened.pop("definitions", None)
    return flattened, warnings


def convert_ui_to_api(ui_workflow: Dict[str, Any]) -> ConversionResult:
    """UI 格式 → API 格式。失败时返回的 workflow 为空字典，warnings 里写明原因。"""
    warnings: List[str] = []
    dropped: List[str] = []

    if not isinstance(ui_workflow, dict):
        return ConversionResult({}, ["输入不是 JSON 对象"], dropped)

    expanded, expand_warnings = expand_subgraphs(ui_workflow)
    warnings.extend(expand_warnings)
    ui_workflow = expanded

    nodes = ui_workflow.get("nodes")
    if not isinstance(nodes, list) or not nodes:
        return ConversionResult({}, ["没有 nodes 字段，可能已经是 API 格式"], dropped)

    by_id: Dict[str, Dict[str, Any]] = {}
    for node in nodes:
        if isinstance(node, dict) and node.get("id") is not None:
            by_id[str(node["id"])] = node

    links: Dict[int, Tuple[str, int]] = {}
    for link in ui_workflow.get("links") or []:
        if isinstance(link, list) and len(link) >= 5:
            link_id, origin_id, origin_slot = link[0], str(link[1]), link[2]
            links[link_id] = (origin_id, int(origin_slot or 0))

    # SetNode 的名字 -> 上游连线
    set_links: Dict[str, int] = {}
    for node in nodes:
        if not isinstance(node, dict) or node.get("type") != "SetNode":
            continue
        values = node.get("widgets_values")
        name = values[0] if isinstance(values, list) and values else ""
        entry = next((i for i in (node.get("inputs") or []) if isinstance(i, dict) and i.get("link") is not None), None)
        if isinstance(name, str) and name and entry:
            set_links[name] = entry["link"]

    def resolve(link_id: Any, depth: int = 0) -> Optional[List[Any]]:
        """把一条连线解析成 [上游节点id, 输出槽位]，自动穿过 Reroute / Set / Get"""
        if depth > 32 or link_id is None:
            return None
        origin = links.get(link_id)
        if not origin:
            return None
        origin_id, slot = origin
        node = by_id.get(origin_id)
        if not node:
            return None
        node_type = node.get("type")

        if node_type == "Reroute":
            inner = next((i for i in (node.get("inputs") or []) if isinstance(i, dict) and i.get("link") is not None), None)
            return resolve(inner["link"], depth + 1) if inner else None

        if node_type == "SetNode":
            inner = next((i for i in (node.get("inputs") or []) if isinstance(i, dict) and i.get("link") is not None), None)
            return resolve(inner["link"], depth + 1) if inner else None

        if node_type == "GetNode":
            values = node.get("widgets_values")
            name = values[0] if isinstance(values, list) and values else ""
            return resolve(set_links.get(name), depth + 1) if name else None

        return [origin_id, slot]

    api: Dict[str, Any] = {}
    for node_id, node in by_id.items():
        node_type = node.get("type")
        if not node_type:
            continue
        if node_type in VIRTUAL_TYPES:
            dropped.append(f"{node_id}:{node_type}")
            continue
        if node_type in DROP_TYPES:
            dropped.append(f"{node_id}:{node_type}")
            continue
        if not node.get("outputs") and not node.get("widgets_values") and not node.get("inputs"):
            dropped.append(f"{node_id}:{node_type}")
            continue

        inputs = _map_widget_values(node)
        # 子图实例上用控件给的值（展开时收集），优先覆盖内部节点的默认值
        if isinstance(node.get("_input_overrides"), dict):
            inputs.update(node["_input_overrides"])
        # 纯前端的伪控件，API 格式里不认，带了会被 ComfyUI 判成非法输入
        for junk in ("upload", "control_after_generate"):
            inputs.pop(junk, None)
        # 老版导出的 UI JSON 没写控件名，只有位置数组：先原样带着，
        # 交给 widget_normalizer 按节点类型的内置表归位，别把参数丢掉
        if not inputs and isinstance(node.get("widgets_values"), list) and node["widgets_values"]:
            inputs["_widgets_values"] = list(node["widgets_values"])
        for entry in node.get("inputs") or []:
            if not isinstance(entry, dict):
                continue
            name = entry.get("name")
            link_id = entry.get("link")
            if not name or link_id is None:
                continue
            resolved = resolve(link_id)
            if resolved is None:
                warnings.append(f"节点 {node_id}({node_type}) 的输入 {name} 连线无法解析，已忽略")
                continue
            inputs[name] = resolved

        meta_title = node.get("title") or node_type
        api[node_id] = {
            "class_type": node_type,
            "inputs": inputs,
            "_meta": {"title": meta_title},
        }

    if not api:
        warnings.append("转换后没有任何节点")

    # 检查悬空引用：inputs 里指向了被丢掉的节点
    for node_id, node in api.items():
        for key, value in list((node.get("inputs") or {}).items()):
            if key == "_widgets_values":
                continue
            if isinstance(value, list) and len(value) == 2 and isinstance(value[0], str) and isinstance(value[1], int):
                if value[0] not in api:
                    warnings.append(f"节点 {node_id}({node['class_type']}) 的输入 {key} 指向了已丢弃的节点 {value[0]}")
                    node["inputs"].pop(key, None)

    return ConversionResult(api, warnings, dropped)
