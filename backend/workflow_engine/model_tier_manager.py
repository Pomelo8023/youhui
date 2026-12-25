# -*- coding: utf-8 -*-
"""
柚绘 - 模型三档管理器
根据模型名和质量档位，自动找到对应的工作流模板
"""
import os
import json
import logging
from typing import Dict, Optional

logger = logging.getLogger(__name__)

TIERS_FILE = os.path.join(os.path.dirname(__file__), "model_tiers.json")


class ModelTierManager:
    """模型三档管理器"""

    def __init__(self):
        self._tiers = self._load_tiers()

    def _load_tiers(self) -> Dict:
        """加载三档配置"""
        try:
            with open(TIERS_FILE, encoding='utf-8') as f:
                return json.load(f)
        except Exception as e:
            logger.warning(f"加载三档配置失败: {e}")
            return {}

    def get_template_path(self, model: str, mode: str, tier: str) -> Optional[str]:
        """
        根据模型、模式、档位，找到工作流文件路径

        提示：model_tiers.json 里写死的文件名是历史数据，现在真正的档位来自
        每个模板自己的 tier 字段（由 core.workflow_contract 按成本指标算出）。
        这里先查老表，查不到就按 tier 字段现实扫一遍，避免老表过期就找不到模板。

        参数:
            model: 模型名（minimax-h3 / wan2.2 / ltx / ...）
            mode: 生成模式（t2v / i2v / t2i / t2va / ...）
            tier: 质量档位（fast / standard / high_quality）

        返回:
            工作流文件的完整路径，找不到返回 None
        """
        model_config = self._tiers.get(model, {})
        mode_config = model_config.get(mode, {})
        filename = mode_config.get(tier)

        # 拼接完整路径
        tpl_root = os.path.join(os.path.dirname(__file__), "workflow_templates")

        if filename and not str(filename).startswith("待导入"):
            full_path = os.path.join(tpl_root, model, mode, filename)
            if os.path.exists(full_path):
                return full_path
            logger.warning(f"工作流文件不存在: {full_path}")

        return self._scan_by_tier(tpl_root, model, mode, tier)

    def _scan_by_tier(self, tpl_root: str, model: str, mode: str, tier: str) -> Optional[str]:
        """按模板里的 tier 字段实扫，兜底老表缺项的情况"""
        mode_dir = os.path.join(tpl_root, model, mode)
        if not os.path.isdir(mode_dir):
            return None
        candidates = []
        for name in sorted(os.listdir(mode_dir)):
            if not name.endswith(".json"):
                continue
            path = os.path.join(mode_dir, name)
            try:
                with open(path, encoding="utf-8") as f:
                    data = json.load(f)
            except Exception:
                continue
            if data.get("tier") == tier and data.get("executable", True):
                candidates.append(path)
        if not candidates:
            logger.warning(f"找不到 {model}/{mode}/{tier} 对应的工作流")
            return None
        return candidates[0]

    def list_models(self) -> Dict:
        """列出所有有三档的模型（只列目录里真有模板的模式）"""
        tpl_root = os.path.join(os.path.dirname(__file__), "workflow_templates")
        result = {}
        for model, config in self._tiers.items():
            if model.startswith("_") or not isinstance(config, dict):
                continue
            modes = []
            for mode, tiers in config.items():
                if not isinstance(tiers, dict):
                    continue
                mode_dir = os.path.join(tpl_root, model, mode)
                if os.path.isdir(mode_dir) and any(n.endswith(".json") for n in os.listdir(mode_dir)):
                    modes.append(mode)
            if modes:
                result[model] = modes
        return result


if __name__ == "__main__":
    mgr = ModelTierManager()

    # 测试
    print("=== 有三档的模型 ===")
    for model, modes in mgr.list_models().items():
        print(f"  {model}: {modes}")

    print("\n=== 测试查找 ===")
    tests = [
        ("minimax-h3", "t2va", "fast"),
        ("minimax-h3", "t2va", "standard"),
        ("minimax-h3", "t2va", "high_quality"),
        ("wan2.2", "t2v", "fast"),
        ("ltx", "t2v", "high_quality"),
    ]

    for model, mode, tier in tests:
        path = mgr.get_template_path(model, mode, tier)
        print(f"  {model}/{mode}/{tier} → {path}")
