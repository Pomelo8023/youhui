# -*- coding: utf-8 -*-
"""
P1-2: 参考图总线

把多张参考图打包成一个总线对象传输，避免ComfyUI里十几根连线。
支持角色/场景/道具分类，支持槽位映射。
"""

import json
import logging
from dataclasses import dataclass, field, asdict
from typing import List, Dict, Optional, Any

logger = logging.getLogger(__name__)


# ============================================================
# 参考图类型
# ============================================================

REF_TYPES = ("character", "scene", "prop", "style", "pose", "expression")

REF_TYPE_LABELS = {
    "character": "角色",
    "scene": "场景",
    "prop": "道具",
    "style": "风格",
    "pose": "姿势",
    "expression": "表情",
}


@dataclass
class ReferenceImage:
    """单张参考图"""
    ref_id: str
    name: str
    path: str
    ref_type: str = "character"  # character / scene / prop / style / pose / expression
    slot: str = ""  # 角色A / 场景B 等
    weight: float = 1.0  # 参考权重 0-1
    description: str = ""
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ReferenceBus:
    """参考图总线（打包多张参考图）"""
    bus_id: str = ""
    references: List[ReferenceImage] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)

    def add(self, ref: ReferenceImage):
        """添加参考图"""
        self.references.append(ref)

    def remove(self, ref_id: str) -> bool:
        """移除参考图"""
        for i, r in enumerate(self.references):
            if r.ref_id == ref_id:
                self.references.pop(i)
                return True
        return False

    def get_by_type(self, ref_type: str) -> List[ReferenceImage]:
        """按类型获取"""
        return [r for r in self.references if r.ref_type == ref_type]

    def get_by_slot(self, slot: str) -> Optional[ReferenceImage]:
        """按槽位获取"""
        for r in self.references:
            if r.slot == slot:
                return r
        return None

    def get_paths(self) -> List[str]:
        """获取所有图片路径"""
        return [r.path for r in self.references]

    def get_slot_map(self) -> Dict[str, str]:
        """获取槽位->路径映射"""
        return {r.slot: r.path for r in self.references if r.slot}

    def to_dict(self) -> dict:
        return {
            "bus_id": self.bus_id,
            "references": [asdict(r) for r in self.references],
            "metadata": self.metadata,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "ReferenceBus":
        refs = [ReferenceImage(**r) for r in data.get("references", [])]
        return cls(
            bus_id=data.get("bus_id", ""),
            references=refs,
            metadata=data.get("metadata", {}),
        )

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False)

    @classmethod
    def from_json(cls, json_str: str) -> "ReferenceBus":
        return cls.from_dict(json.loads(json_str))

    def stats(self) -> Dict[str, int]:
        """统计"""
        result = {"total": len(self.references)}
        for t in REF_TYPES:
            result[t] = len(self.get_by_type(t))
        return result


# ============================================================
# 总线打包/解包
# ============================================================

def pack_references(
    images: List[Dict],
    bus_id: str = "",
    auto_slot: bool = True,
) -> ReferenceBus:
    """
    打包参考图为总线

    Args:
        images: [{"name": "", "path": "", "type": "character", "weight": 1.0}, ...]
        bus_id: 总线ID
        auto_slot: 是否自动分配槽位（角色A/B/C...）
    """
    bus = ReferenceBus(bus_id=bus_id)
    slot_counters: Dict[str, int] = {}

    for i, img in enumerate(images):
        ref_type = img.get("type", "character")
        slot = img.get("slot", "")

        # 自动分配槽位
        if auto_slot and not slot:
            idx = slot_counters.get(ref_type, 0)
            slot_letter = chr(ord("A") + idx)
            type_label = REF_TYPE_LABELS.get(ref_type, ref_type)
            slot = f"{type_label}{slot_letter}"
            slot_counters[ref_type] = idx + 1

        ref = ReferenceImage(
            ref_id=img.get("ref_id", f"ref_{i}"),
            name=img.get("name", f"参考图{i+1}"),
            path=img["path"],
            ref_type=ref_type,
            slot=slot,
            weight=float(img.get("weight", 1.0)),
            description=img.get("description", ""),
            metadata=img.get("metadata", {}),
        )
        bus.add(ref)

    return bus


def unpack_references(bus: ReferenceBus) -> Dict[str, Any]:
    """
    解包总线为工作流可用的格式

    Returns:
        {
            "paths": [path1, path2, ...],
            "slot_map": {"角色A": path1, "场景B": path2},
            "by_type": {"character": [ref1, ref2], "scene": [...]},
            "weights": [1.0, 0.8, ...],
        }
    """
    return {
        "paths": bus.get_paths(),
        "slot_map": bus.get_slot_map(),
        "by_type": {t: [asdict(r) for r in bus.get_by_type(t)] for t in REF_TYPES},
        "weights": [r.weight for r in bus.references],
        "count": len(bus.references),
    }


def merge_buses(buses: List[ReferenceBus]) -> ReferenceBus:
    """合并多个总线"""
    merged = ReferenceBus(bus_id="merged")
    seen_ids = set()
    for bus in buses:
        for ref in bus.references:
            if ref.ref_id not in seen_ids:
                merged.add(ref)
                seen_ids.add(ref.ref_id)
    return merged


# ============================================================
# 工作流节点映射
# ============================================================

def build_workflow_ref_inputs(bus: ReferenceBus, max_refs: int = 8) -> Dict[str, Any]:
    """
    构建工作流节点的参考图输入（适配H3 Ref2VA等节点）

    Args:
        bus: 参考图总线
        max_refs: 最大参考图数量

    Returns:
        可以直接传入工作流节点inputs的字典
    """
    refs = bus.references[:max_refs]
    inputs = {}

    for i, ref in enumerate(refs):
        inputs[f"reference_image_{i+1}"] = ref.path
        inputs[f"reference_weight_{i+1}"] = ref.weight

    inputs["reference_count"] = len(refs)
    inputs["reference_slots"] = bus.get_slot_map()

    return inputs


def validate_references(bus: ReferenceBus) -> Dict[str, Any]:
    """验证参考图（文件是否存在、权重是否合理）"""
    import os
    issues = []
    valid = 0

    for ref in bus.references:
        if not ref.path or not os.path.exists(ref.path):
            issues.append(f"{ref.name}: 文件不存在 ({ref.path})")
        elif not (0.0 <= ref.weight <= 1.0):
            issues.append(f"{ref.name}: 权重{ref.weight}超出0-1范围")
        else:
            valid += 1

    return {
        "valid": len(issues) == 0,
        "valid_count": valid,
        "total_count": len(bus.references),
        "issues": issues,
    }
