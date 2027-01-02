# -*- coding: utf-8 -*-
"""
柚绘 - 工作流自动适配器
核心方法论：先看环境有什么，再选能跑的工作流
不是代码写什么就装什么，而是环境有什么就用什么

通用层：按 model_id 从模板库读取所有可执行模板 + 模板 io，按参数/素材/意图打分，
结合当前 ComfyUI 节点与显存自动降级；不再只认 MiniMax H3 的固定三个模板。
"""
import logging
import requests
from typing import Dict, List, Optional

logger = logging.getLogger(__name__)

COMFYUI_URL = "http://127.0.0.1:8188"

_MODEL_ALIASES = {
    "minimax-h3": "minimax-h3-local",
}


def _base_url() -> str:
    """ComfyUI 地址以自动发现的结果为准，常量只当兜底"""
    try:
        from utils import get_config

        url = (getattr(get_config(), "comfyui_url", "") or "").strip()
        if url:
            return url.rstrip("/")
    except Exception:  # noqa: BLE001 - 配置读不到就用默认
        pass
    return COMFYUI_URL

# MiniMax H3 的兜底优先级（模板库不可用 / 离线时使用，从最快到最基础）
TEMPLATE_PRIORITY = [
    "minimax-h3/t2va/minimax_h3_t2va_turbo_v4",      # 最快：4步+Turbo LoRA
    "minimax-h3/t2va/minimax_h3_t2va_zhuju_v3",      # 加速：SageAttention
    "minimax-h3/t2va/minimax_h3_t2va_standard",      # 基础：什么插件都不用
]

# 每个模板需要的额外节点（非必需的标准节点；通用模板优先读模板自身声明）
TEMPLATE_REQUIRED_NODES = {
    "minimax-h3/t2va/minimax_h3_t2va_turbo_v4": ["PatchSageAttentionKj"],
    "minimax-h3/t2va/minimax_h3_t2va_zhuju_v3": ["PatchSageAttentionKj", "easy clearCacheAll"],
    "minimax-h3/t2va/minimax_h3_t2va_standard": [],
}


def get_available_nodes() -> set:
    """获取 ComfyUI 所有可用节点"""
    try:
        r = requests.get(f"{_base_url()}/object_info", timeout=5)
        if r.status_code == 200:
            data = r.json()
            if isinstance(data, dict):
                return set(data.keys())
    except Exception as exc:  # noqa: BLE001 - 连不上就按"没有额外节点"处理
        logger.debug("读取 ComfyUI 节点列表失败: %s", exc)
    return set()


def get_vram_gb() -> float:
    """获取显存大小（GB）"""
    try:
        r = requests.get(f"{_base_url()}/system_stats", timeout=3)
        if r.status_code == 200:
            data = r.json()
            devices = data.get("devices", []) if isinstance(data, dict) else []
            if devices:
                vram = devices[0].get("vram_total", 0) or 0
                return vram / (1024 ** 3)
    except Exception as exc:  # noqa: BLE001
        logger.debug("读取显存信息失败: %s", exc)
    return 0.0


def is_low_vram() -> bool:
    """是否是低显存（< 10GB）"""
    vram = get_vram_gb()
    return 0 < vram < 10


def _template_required_nodes(template_id: str, template: Optional[Dict] = None) -> List[str]:
    required = list(TEMPLATE_REQUIRED_NODES.get(template_id, []) or [])
    if not template:
        return required
    for key in ("required_nodes", "requires_nodes", "extra_nodes"):
        value = template.get(key)
        if isinstance(value, list):
            required.extend(str(v) for v in value if v and str(v) not in required)
    requirements = template.get("requirements")
    if isinstance(requirements, dict):
        nodes = requirements.get("nodes")
        if isinstance(nodes, list):
            required.extend(str(v) for v in nodes if v and str(v) not in required)
    if isinstance(requirements, list):
        # requirements 里形如 "node:PatchSageAttentionKj" 也认
        for item in requirements:
            if isinstance(item, str) and item.startswith("node:"):
                name = item.split(":", 1)[1].strip()
                if name and name not in required:
                    required.append(name)
    return required


def check_template_compatible(template_path: str, available_nodes: set,
                              template: Optional[Dict] = None) -> bool:
    """检查模板是否能在当前环境跑（显式声明的额外节点必须都有）"""
    if not available_nodes:
        # 拿不到节点列表时无从判断，不误伤，交给执行前 preflight
        return True
    if template is None:
        try:
            from workflow_engine.workflow_manager import get_workflow_manager

            template = get_workflow_manager().get_template(template_path)
        except Exception:  # noqa: BLE001
            template = None
    required = _template_required_nodes(template_path, template)
    for node in required:
        if node not in available_nodes:
            return False
    return True


def _template_min_vram(template: Dict) -> float:
    """模板自身声明的显存门槛（requirements.vram_gb / min_vram_gb / contract.vram_gb）"""
    for source in (template, template.get("requirements"), template.get("contract")):
        if isinstance(source, dict):
            for key in ("min_vram_gb", "vram_gb", "vram_required_gb"):
                try:
                    value = float(source.get(key) or 0)
                except (TypeError, ValueError):
                    value = 0
                if value > 0:
                    return value
    return 0.0


def _legacy_h3_select(available: set, low_vram: bool) -> str:
    priority = [t for t in TEMPLATE_PRIORITY if not (low_vram and "turbo_v4" in t)] or TEMPLATE_PRIORITY
    if not available:
        return priority[-1]
    for template in priority:
        if check_template_compatible(template, available):
            return template
    return priority[-1]


def auto_select_template(model_id: Optional[str] = None,
                         params: Optional[Dict] = None,
                         available_nodes: Optional[set] = None,
                         vram_gb: Optional[float] = None,
                         low_vram: Optional[bool] = None) -> str:
    """
    自动选择能跑的工作流（通用模型模板库版）：
      1. 取该 model_id 下所有可执行模板及其 io
      2. 用 io.score(params) + 意图加分 + 模板档位/成本评分
      3. 过滤缺少额外节点的模板；低显存跳过 turbo/高显存模板
      4. 返回得分最高的模板 id；模板库没有时回退 H3 固定优先级

    model_id 不传时默认 minimax-h3-local，兼容旧调用。
    """
    mid = _MODEL_ALIASES.get(str(model_id or "").strip(), str(model_id or "").strip() or "minimax-h3-local")
    p = dict(params or {})

    if available_nodes is None:
        available = get_available_nodes()
    else:
        available = set(available_nodes)
    if vram_gb is None:
        vram = get_vram_gb() if available else 0.0
    else:
        vram = float(vram_gb or 0)
    if low_vram is None:
        low_vram = 0 < vram < 10

    # H3 离线且没给参数：保持旧行为，返回最基础模板，避免未在线时挑到冷门模板
    if not available and mid in ("minimax-h3-local", "minimax-h3") and not p:
        return _legacy_h3_select(available, bool(low_vram))

    try:
        from workflow_engine.template_runner import TemplateRunner, _intent_bonus

        runner = TemplateRunner(mid)
        candidates = runner.candidates()
    except Exception as exc:  # noqa: BLE001
        logger.debug("读取模板库失败，回退固定优先级: %s", exc)
        candidates = []

    if candidates:
        priority_index = {tid: idx for idx, tid in enumerate(TEMPLATE_PRIORITY)}
        scored: List[tuple] = []
        fallback_scored: List[tuple] = []
        for tid, template, io in candidates:
            score = io.score(p)
            if score <= -1000:
                continue
            score += _intent_bonus(tid, io.intent(p))
            if tid in priority_index:
                score += (len(TEMPLATE_PRIORITY) - priority_index[tid]) * 3
            tier = str(template.get("tier") or "standard")
            tier_penalty = 0 if tier == "standard" else (1 if tier in ("fast", "high_quality") else 0)
            item = (score, -tier_penalty, tid, template)
            fallback_scored.append(item)

            compatible = check_template_compatible(tid, available, template) if available else True
            min_vram = _template_min_vram(template)
            fits_vram = not (low_vram and (min_vram > max(vram or 10, 1) or
                                            ("turbo" in tid.lower() and min_vram <= 0)))
            if compatible and fits_vram:
                scored.append(item)
            else:
                logger.debug("跳过不兼容模板 %s（节点=%s, 显存门槛=%.1f）", tid, compatible, min_vram)

        pool = scored or fallback_scored
        if pool:
            pool.sort(key=lambda x: (x[0], x[1], x[2]), reverse=True)
            chosen = pool[0][2]
            logger.info("自动选择模板: %s（model=%s）", chosen, mid)
            return chosen

    # 模板库没有该模型：H3 走固定优先级兜底，其它模型返回空串
    if mid in ("minimax-h3-local", "minimax-h3"):
        return _legacy_h3_select(available, bool(low_vram))
    logger.warning("模型 %s 没有可用模板", mid)
    return ""


if __name__ == "__main__":
    print("自动选择模板:", auto_select_template())
