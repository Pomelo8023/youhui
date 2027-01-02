# -*- coding: utf-8 -*-
"""
柚绘 - 工作流模板管理器
支持工作流的列出、测试、导入、删除
"""

import os
import re
import json
import time
import logging
from typing import Dict, List, Optional, Any

log = logging.getLogger(__name__)

# 模板 ID 会直接拼进文件名，必须挡住 ../ 和路径分隔符
_TEMPLATE_ID_RE = re.compile(r"^[\w\u4e00-\u9fa5.-]{1,80}$")


def is_safe_template_id(template_id: str) -> bool:
    text = str(template_id or "").strip()
    return bool(_TEMPLATE_ID_RE.match(text)) and ".." not in text

# 目录/历史模板里的模型别名 → 适配器实际注册的 model_id
MODEL_ID_ALIASES = {
    "minimax-h3": "minimax-h3-local",
}


class WorkflowTemplateManager:
    """工作流模板管理器"""

    def __init__(self, template_dir: Optional[str] = None):
        if template_dir is None:
            # 走可写目录：打包后是 exe 同级（首次从 _internal 播种），
            # 否则用户导入的模板写进只读区、重启就看不见
            try:
                from core.runtime_paths import workflow_templates_dir

                template_dir = str(workflow_templates_dir())
            except Exception:  # noqa: BLE001 - 路径模块异常时退回旧行为
                engine_dir = os.path.dirname(os.path.abspath(__file__))
                template_dir = os.path.join(engine_dir, "workflow_templates")
        self.template_dir = template_dir
        self._templates: Dict[str, Dict[str, Any]] = {}
        self._load_all_templates()

    def _load_all_templates(self):
        """加载所有工作流模板（支持子文件夹递归扫描）"""
        if not os.path.exists(self.template_dir):
            os.makedirs(self.template_dir, exist_ok=True)
            return

        # 递归扫描所有子文件夹中的JSON文件
        for root, dirs, files in os.walk(self.template_dir):
            # _archive 是坏模板的归档区（连线丢失等），不参与列表
            dirs[:] = [d for d in dirs if not (root == self.template_dir and d == "_archive")]
            for filename in files:
                if not filename.endswith(".json"):
                    continue
                try:
                    filepath = os.path.join(root, filename)
                    # 计算相对路径，用于模板ID
                    rel_path = os.path.relpath(filepath, self.template_dir)
                    # 用相对路径（去掉扩展名）作为模板ID，避免不同子文件夹有同名文件
                    template_id = os.path.splitext(rel_path)[0].replace(os.sep, "/")
                    
                    with open(filepath, "r", encoding="utf-8") as f:
                        template = json.load(f)
                    # 目录里混着 model_manifest.json 这类索引文件，不是模板
                    if not isinstance(template, dict) or "workflow" not in template:
                        continue
                    template["id"] = template_id
                    template["filename"] = filename
                    template["filepath"] = filepath
                    template["category_path"] = os.path.dirname(rel_path).replace(os.sep, "/")
                    template["model_id"] = self._resolve_model_id(template, template_id)
                    self._templates[template_id] = template
                    log.info(f"加载工作流模板: {template_id} (来自: {rel_path})")
                except Exception as e:
                    log.error(f"加载工作流模板失败 {filename}: {e}")

    def reload(self) -> int:
        """重新扫描模板目录（自动更新写入新模板后调用），返回加载数量。"""
        self._templates = {}
        self._load_all_templates()
        return len(self._templates)

    def _resolve_model_id(self, template: Dict[str, Any], template_id: str) -> str:
        """统一模板归属的模型 ID。

        手工/自动导入的模板常把 model_id 漏写或写成目录名，导致通用适配器
        candidates() 匹配不到（例如 minimax-h3 的 8 个模板 vs minimax-h3-local）。
        规则：缺失就取一级目录；minimax-h3 归到 minimax-h3-local（本地跑的就是它）。
        """
        model_id = str(template.get("model_id") or "").strip()
        if not model_id:
            model_id = template_id.split("/")[0]
        return MODEL_ID_ALIASES.get(model_id, model_id)

    def _display_names(self) -> Dict[str, str]:
        """
        给重名模板算一个可区分的展示名。
        251 个模板里有 17 组同名（主要是 LTX / InfiniteTalk 的多版本），
        重名时在名字后面补上所在目录，仍然重名再补序号。
        """
        groups: Dict[str, List[str]] = {}
        for template_id, template in self._templates.items():
            name = (template.get("name") or template_id).strip()
            groups.setdefault(name, []).append(template_id)

        result: Dict[str, str] = {}
        for name, ids in groups.items():
            if len(ids) == 1:
                result[ids[0]] = name
                continue
            hints: Dict[str, int] = {}
            for template_id in sorted(ids):
                tpl = self._templates[template_id]
                category = (tpl.get("category_path") or "").replace("/", " / ")
                hint = category or os.path.splitext(tpl.get("filename") or "")[0]
                hints[hint] = hints.get(hint, 0) + 1
                suffix = f" · {hint}" if hint else ""
                if hints[hint] > 1:
                    suffix += f" ({hints[hint]})"
                result[template_id] = f"{name}{suffix}"
        return result

    def list_templates(self, model_id: Optional[str] = None, category: Optional[str] = None) -> List[Dict[str, Any]]:
        """列出所有工作流模板"""
        templates = []
        display_names = self._display_names()
        for template_id, template in self._templates.items():
            if model_id and template.get("model_id") != model_id:
                continue
            if category and template.get("category") != category:
                continue
            name = template.get("name", template_id)
            tier, tier_source, tier_reason, cost_score = self._template_tier(template_id)
            contract = self._contract_of(template_id)
            templates.append({
                "id": template.get("id", template_id),
                "name": name,
                "display_name": display_names.get(template_id, name),
                "description": template.get("description", ""),
                "model_id": template.get("model_id", ""),
                "category": template.get("category", ""),
                "tags": template.get("tags", []),
                "version": template.get("version", "1.0.0"),
                "optimal_params": template.get("optimal_params", {}),
                "node_count": len(template.get("workflow", {})),
                "tier": tier,
                "tier_source": tier_source,
                "tier_reason": tier_reason,
                "purpose": template.get("purpose") or contract.get("purpose") or "基础生成",
                "executable": self._is_executable(template_id),
                "blocked_reason": (self._blocked_reason(template_id) or [])[:3],
                "needs_review": contract.get("needs_review") or [],
                "cost_score": cost_score,
                "author": template.get("author") or "",
                "author_slug": template.get("author_slug") or "",
                "category_label": template.get("category_label") or template.get("category") or "",
                "source": template.get("source") or "",
                "source_url": template.get("source_url") or "",
                "license": template.get("license") or "",
                "community": bool(template.get("community") or template_id.startswith("community/")),
                "updatable": bool(template.get("updatable", template.get("source") == "youhui-official")),
            })
        return sorted(templates, key=lambda x: x.get("name", ""))

    def list_by_h3_mode(self, h3_mode: str, model_id: Optional[str] = None) -> List[Dict[str, Any]]:
        """按H3生成模式筛选工作流模板

        参数:
            h3_mode: H3模式（T2VA/I2VA/FL2VA/L2VA/Ref2VA）
            model_id: 可选，同时按模型ID筛选

        返回:
            支持该模式的模板列表
        """
        valid_modes = {"T2VA", "I2VA", "FL2VA", "L2VA", "Ref2VA"}
        # 大小写不敏感
        h3_mode = h3_mode.upper()
        if h3_mode not in valid_modes:
            log.warning(f"无效的H3模式: {h3_mode}，支持: {valid_modes}")
            return []

        templates = []
        display_names = self._display_names()
        for template_id, template in self._templates.items():
            # 检查模板的 supported_modes 或 h3_modes 字段
            supported = template.get("supported_modes") or template.get("h3_modes") or []
            # 如果模板没有声明支持的模式，检查category_path是否包含模式目录名
            if not supported:
                category_path = template.get("category_path", "").lower()
                mode_lower = h3_mode.lower()
                if mode_lower in category_path:
                    supported = [h3_mode]
                else:
                    # 没有声明且目录不匹配，跳过（避免误匹配）
                    continue

            if h3_mode not in supported:
                continue
            if model_id and template.get("model_id") != model_id:
                continue

            templates.append({
                "id": template.get("id", template_id),
                "name": template.get("name", template_id),
                "display_name": display_names.get(template_id, template.get("name", template_id)),
                "description": template.get("description", ""),
                "model_id": template.get("model_id", ""),
                "category": template.get("category", ""),
                "h3_modes": supported,
                "tags": template.get("tags", []),
                "version": template.get("version", "1.0.0"),
            })
        log.info(f"按H3模式 {h3_mode} 筛选到 {len(templates)} 个模板")
        return sorted(templates, key=lambda x: x.get("name", ""))

    # ------------------------------------------------------------------
    # 契约 / 档位
    # ------------------------------------------------------------------
    TIER_VALUES = ("fast", "standard", "high_quality")

    def _contract_of(self, template_id: str) -> Dict[str, Any]:
        """取模板契约（没有就现场算一份，不落盘）"""
        template = self._templates.get(template_id) or {}
        contract = template.get("contract")
        if isinstance(contract, dict) and contract.get("schema_version"):
            return contract
        try:
            from core.workflow_contract import analyze
            contract = analyze(template.get("workflow") or {}, template)
            template["contract"] = contract
            return contract
        except Exception as exc:  # noqa: BLE001
            log.warning("模板 %s 契约解析失败: %s", template_id, exc)
            return {}

    def _template_tier(self, template_id: str) -> tuple:
        """返回 (tier, 来源, 判定依据, 成本分)"""
        template = self._templates.get(template_id) or {}

        manual = template.get("manual_tier")
        if manual in self.TIER_VALUES:
            contract = self._contract_of(template_id)
            score = (contract.get("cost") or {}).get("score", 0)
            return manual, "manual", template.get("tier_reason") or [], score

        tier = template.get("tier")
        if tier in self.TIER_VALUES:
            contract = self._contract_of(template_id)
            score = (contract.get("cost") or {}).get("score", 0)
            return tier, template.get("tier_source") or "auto", template.get("tier_reason") or [], score

        contract = self._contract_of(template_id)
        return (
            contract.get("tier", "standard"),
            "computed",
            contract.get("tier_reason") or [],
            (contract.get("cost") or {}).get("score", 0),
        )

    def _is_executable(self, template_id: str) -> bool:
        """能不能真提交（连线是否完整）。没算过的现场分析。"""
        template = self._templates.get(template_id) or {}
        if "executable" in template:
            return bool(template["executable"])
        return bool(self._contract_of(template_id).get("executable"))

    def _blocked_reason(self, template_id: str) -> List[str]:
        template = self._templates.get(template_id) or {}
        if template.get("blocked_reason"):
            return list(template["blocked_reason"])
        return list(self._contract_of(template_id).get("blocked_reason") or [])

    def get_recommended_template(self, h3_mode: str, quality: str = "standard") -> Optional[Dict[str, Any]]:
        """获取指定模式的推荐模板

        档位来自模板契约（模板里的 tier 字段），不再靠文件名关键词猜。
        该档位没有可用模板时，退化到"该模式里成本最低的那条"，并标注出来，
        免得用户点"快速"却看到一条重工作流。
        """
        templates = self.list_by_h3_mode(h3_mode)
        templates = [t for t in templates if self._is_executable(t.get("id"))]
        if not templates:
            return None

        # 兼容老的档位名
        alias = {"turbo": "fast", "optimal": "standard"}
        wanted = alias.get(quality, quality)

        best = None
        for tpl in templates:
            tier, _source, _reason, score = self._template_tier(tpl.get("id"))
            if tier != wanted:
                continue
            if best is None or score < best[1]:
                best = (tpl, score)

        if best:
            return best[0]

        # 该档没有：给成本最低的，前端能看到 tier_fallback 标记
        scored = []
        for tpl in templates:
            _tier, _source, _reason, score = self._template_tier(tpl.get("id"))
            scored.append((tpl, score))
        scored.sort(key=lambda item: item[1])
        fallback = scored[0][0]
        fallback = dict(fallback)
        fallback["tier_fallback"] = True
        return fallback

    def get_template(self, template_id: str) -> Optional[Dict[str, Any]]:
        """获取指定工作流模板"""
        return self._templates.get(template_id)

    def get_template_workflow(self, template_id: str) -> Optional[Dict[str, Any]]:
        """获取指定工作流模板的workflow部分"""
        template = self._templates.get(template_id)
        if template:
            return template.get("workflow")
        return None

    def test_template(self, template_id: str, test_params: Optional[Dict[str, Any]] = None,
                      comfyui_url: str = "http://127.0.0.1:8188", timeout: int = 60) -> Dict[str, Any]:
        """
        测试工作流模板是否能正常提交到ComfyUI
        只测试提交，不等待生成完成
        """
        template = self._templates.get(template_id)
        if not template:
            return {"success": False, "error": f"工作流模板不存在: {template_id}"}

        try:
            import urllib.request
            import urllib.error

            # 注入测试参数
            workflow = template.get("workflow", {})
            if test_params:
                from workflow_engine import ParamInjector
                injector = ParamInjector(template.get("param_mapping", {}))
                workflow = injector.inject(workflow, test_params)

            # 提交到ComfyUI
            data = json.dumps({"prompt": workflow}).encode("utf-8")
            req = urllib.request.Request(
                f"{comfyui_url}/prompt",
                data=data,
                headers={"Content-Type": "application/json"},
                method="POST"
            )

            start_time = time.time()
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                result = json.loads(resp.read().decode("utf-8"))

            prompt_id = result.get("prompt_id")
            if not prompt_id:
                return {"success": False, "error": "ComfyUI未返回prompt_id", "detail": result}

            # 测试成功
            return {
                "success": True,
                "prompt_id": prompt_id,
                "template_id": template_id,
                "template_name": template.get("name"),
                "submit_time": round(time.time() - start_time, 2),
                "message": "工作流测试提交成功！任务已加入ComfyUI队列。"
            }

        except urllib.error.HTTPError as e:
            error_body = ""
            try:
                error_body = e.read().decode("utf-8")
            except (UnicodeDecodeError, AttributeError):
                pass
            return {
                "success": False,
                "error": f"HTTP错误 {e.code}",
                "detail": error_body,
                "template_id": template_id
            }
        except Exception as e:
            return {
                "success": False,
                "error": str(e),
                "template_id": template_id
            }

    def import_template(self, template_data: Dict[str, Any], template_id: Optional[str] = None) -> Dict[str, Any]:
        """
        导入新的工作流模板
        先验证格式，然后保存
        """
        try:
            # 验证必要字段
            if "workflow" not in template_data:
                return {"success": False, "error": "缺少workflow字段"}
            if "param_mapping" not in template_data:
                template_data["param_mapping"] = {}
            if "output_mapping" not in template_data:
                template_data["output_mapping"] = {}

            # 生成模板ID
            if not template_id:
                name = template_data.get("name", "workflow")
                template_id = f"custom_{int(time.time())}"

            template_id = str(template_id).strip()
            if not is_safe_template_id(template_id):
                return {"success": False, "error": "模板ID不合法（不能包含路径分隔符或 ..）"}

            # 保存模板
            template_data["id"] = template_id
            filename = f"{template_id}.json"
            filepath = os.path.join(self.template_dir, filename)

            with open(filepath, "w", encoding="utf-8") as f:
                json.dump(template_data, f, ensure_ascii=False, indent=2)

            # 加载到内存
            template_data["filename"] = filename
            self._templates[template_id] = template_data

            return {
                "success": True,
                "template_id": template_id,
                "name": template_data.get("name", template_id),
                "message": "工作流模板导入成功！"
            }

        except Exception as e:
            return {"success": False, "error": str(e)}

    def delete_template(self, template_id: str) -> Dict[str, Any]:
        """删除工作流模板"""
        try:
            if template_id not in self._templates:
                return {"success": False, "error": f"工作流模板不存在: {template_id}"}

            # 不允许删除内置模板
            if template_id.startswith("minimax_h3_"):
                return {"success": False, "error": "内置模板不允许删除"}

            filename = self._templates[template_id].get("filename", f"{template_id}.json")
            filepath = os.path.join(self.template_dir, filename)

            if os.path.exists(filepath):
                os.remove(filepath)

            del self._templates[template_id]

            return {"success": True, "message": "工作流模板删除成功！"}

        except Exception as e:
            return {"success": False, "error": str(e)}

    def get_template_stats(self) -> Dict[str, Any]:
        """获取工作流模板统计信息"""
        total = len(self._templates)
        by_model = {}
        by_category = {}

        for template in self._templates.values():
            model_id = template.get("model_id", "unknown")
            category = template.get("category", "未分类")
            by_model[model_id] = by_model.get(model_id, 0) + 1
            by_category[category] = by_category.get(category, 0) + 1

        return {
            "total": total,
            "by_model": by_model,
            "by_category": by_category,
        }

    def check_template_models(self, template_id: str, comfyui_base_dir: Optional[str] = None) -> Dict[str, Any]:
        """
        检测工作流模板需要的模型文件是否都存在
        返回每个模型的存在状态和缺失模型列表
        """
        template = self._templates.get(template_id)
        if not template:
            return {
                "success": False,
                "error": f"工作流模板不存在: {template_id}",
                "template_id": template_id
            }

        required_models = template.get("required_models", [])
        if not required_models:
            return {
                "success": True,
                "template_id": template_id,
                "template_name": template.get("name"),
                "total_models": 0,
                "available_count": 0,
                "missing_count": 0,
                "models": [],
                "all_available": True,
                "message": "该工作流不需要额外模型文件"
            }

        # 确定ComfyUI根目录
        if not comfyui_base_dir:
            # 尝试自动检测
            possible_dirs = [
                r"C:\AI\ComfyUI_windows_portable_nvidia\ComfyUI_windows_portable\ComfyUI",
                r"C:\ComfyUI\ComfyUI",
                os.path.join(os.path.expanduser("~"), "ComfyUI"),
            ]
            for d in possible_dirs:
                if os.path.exists(d):
                    comfyui_base_dir = d
                    break

        if not comfyui_base_dir or not os.path.exists(comfyui_base_dir):
            return {
                "success": False,
                "error": "无法确定ComfyUI根目录，请手动指定",
                "template_id": template_id
            }

        # 检测每个模型
        models_status = []
        available_count = 0
        missing_count = 0

        for model in required_models:
            model_dir = model.get("directory", "")
            filename = model.get("filename", "")

            # 构建完整路径
            # directory 格式如 "models/diffusion_models" 或 "models/loras/MiniMax-H3"
            full_dir = os.path.join(comfyui_base_dir, *model_dir.split("/"))
            full_path = os.path.join(full_dir, filename)

            exists = os.path.exists(full_path)
            file_size = os.path.getsize(full_path) if exists else 0
            size_mb = round(file_size / (1024 * 1024), 2) if exists else 0
            size_gb = round(file_size / (1024 * 1024 * 1024), 2) if exists else 0

            status = {
                "type": model.get("type"),
                "filename": filename,
                "directory": model_dir,
                "full_path": full_path,
                "description": model.get("description"),
                "required": model.get("required", True),
                "download_url": model.get("download_url", ""),
                "exists": exists,
                "size_mb": size_mb,
                "size_gb": size_gb
            }
            models_status.append(status)

            if exists:
                available_count += 1
            else:
                missing_count += 1

        all_available = missing_count == 0

        # 构建消息
        if all_available:
            message = f"所有 {available_count} 个模型文件都已就绪，可以直接使用"
        else:
            missing_names = [m["filename"] for m in models_status if not m["exists"]]
            message = f"缺少 {missing_count} 个模型文件：{', '.join(missing_names[:3])}"
            if len(missing_names) > 3:
                message += f" 等{len(missing_names)}个"

        return {
            "success": True,
            "template_id": template_id,
            "template_name": template.get("name"),
            "comfyui_base_dir": comfyui_base_dir,
            "total_models": len(required_models),
            "available_count": available_count,
            "missing_count": missing_count,
            "all_available": all_available,
            "models": models_status,
            "missing_models": [m for m in models_status if not m["exists"]],
            "message": message
        }

    def get_structured_workflows(self) -> Dict[str, Any]:
        """
        获取结构化的工作流列表（按模型→模式→档位分组）
        三个档位：fast(快速) / standard(标准) / high_quality(高画质)
        前端可以直接渲染成"模式Tab + 档位按钮"的界面
        """
        # 模式定义
        MODE_DEFINITIONS = {
            "t2va": {"label": "文生视频", "description": "输入文字生成视频", "requires_image": False},
            "i2va": {"label": "图生视频", "description": "上传首帧图片生成视频", "requires_image": True},
            "fl2va": {"label": "首尾帧", "description": "上传首帧和尾帧生成视频", "requires_image": True},
            "l2va": {"label": "尾帧生视频", "description": "上传尾帧图片反向生成视频", "requires_image": True},
            "ref2va": {"label": "参考图生视频", "description": "上传参考图保持角色/场景一致", "requires_image": True},
        }

        # 档位定义（三个档位）
        QUALITY_DEFINITIONS = {
            "fast": {
                "label": "快速",
                "icon": "⚡",
                "description": "8步采样，速度快，适合预览测试",
                "default_steps": 8
            },
            "standard": {
                "label": "标准",
                "icon": "⭐",
                "description": "12步采样，平衡质量和速度，日常推荐",
                "default_steps": 12
            },
            "high_quality": {
                "label": "高画质",
                "icon": "🎬",
                "description": "20步采样，最高质量，适合最终成片",
                "default_steps": 20
            }
        }

        # 档位识别：直接用契约算出来的 tier，不看文件名
        def detect_quality(template_id: str, template: Dict) -> str:
            tier, _source, _reason, _score = self._template_tier(template_id)
            return tier

        # 智能识别模式
        def detect_mode(template_id: str, template: Dict) -> str:
            tid = template_id.lower()
            # 从路径中提取模式：minimax-h3/t2va/xxx -> t2va
            parts = tid.split("/")
            if len(parts) >= 2:
                mode = parts[1]
                if mode in MODE_DEFINITIONS:
                    return mode

            # 从文件名识别
            filename = template.get("filename", "").lower()
            for mode in MODE_DEFINITIONS:
                if mode in filename:
                    return mode

            # 从category识别
            category = template.get("category", "").lower()
            if "文生" in category or "t2va" in category:
                return "t2va"
            if "图生" in category or "i2va" in category:
                return "i2va"
            if "首尾" in category or "fl2va" in category:
                return "fl2va"
            if "尾帧" in category or "l2va" in category:
                return "l2va"
            if "参考" in category or "ref2va" in category:
                return "ref2va"

            return "t2va"  # 默认文生视频

        # 按模型分组
        models: Dict[str, Any] = {}
        needs_repair: List[Dict[str, Any]] = []

        for template_id, template in self._templates.items():
            # 识别模型（从路径第一层）
            parts = template_id.split("/")
            model_key = parts[0] if parts else "unknown"

            # 识别模式和档位
            mode = detect_mode(template_id, template)

            # 连线断掉的模板不进档位槽，单独列出来，别让用户点了才发现跑不了
            if not self._is_executable(template_id):
                needs_repair.append({
                    "id": template_id,
                    "name": template.get("name", template_id),
                    "model_id": template.get("model_id", model_key),
                    "mode": mode,
                    "tier": self._template_tier(template_id)[0],
                    "reason": (self._blocked_reason(template_id) or ["未知"])[0],
                    "fix": "在 ComfyUI 里重新导出 API 格式（Save (API Format)），或用 /workflows/parse 重新导入",
                })
                continue

            quality, tier_source, tier_reason, cost_score = self._template_tier(template_id)
            contract = self._contract_of(template_id)

            # 初始化模型结构
            if model_key not in models:
                models[model_key] = {
                    "model_id": template.get("model_id", model_key),
                    "modes": {}
                }

            # 初始化模式结构
            if mode not in models[model_key]["modes"]:
                mode_def = MODE_DEFINITIONS.get(mode, {"label": mode, "description": "", "requires_image": False})
                models[model_key]["modes"][mode] = {
                    "id": mode,
                    "label": mode_def["label"],
                    "description": mode_def["description"],
                    "requires_image": mode_def["requires_image"],
                    "qualities": {}
                }

            # 初始化档位结构
            if quality not in models[model_key]["modes"][mode]["qualities"]:
                quality_def = QUALITY_DEFINITIONS[quality]
                models[model_key]["modes"][mode]["qualities"][quality] = {
                    "id": quality,
                    "label": quality_def["label"],
                    "icon": quality_def["icon"],
                    "description": quality_def["description"],
                    "available": False,
                    "workflow_id": None,
                    "steps": quality_def["default_steps"],
                    "node_count": 0
                }

            # 同一档位有多条时，留成本最低的那条（其余在候选里）
            q = models[model_key]["modes"][mode]["qualities"][quality]
            current_score = q.get("cost_score")
            if q["available"] and current_score is not None and current_score <= cost_score:
                q.setdefault("alternatives", []).append(template_id)
                continue

            if q["available"]:
                q.setdefault("alternatives", []).append(q["workflow_id"])

            q["available"] = True
            q["workflow_id"] = template_id
            q["node_count"] = len(template.get("workflow", {}))
            q["tier_source"] = tier_source
            q["tier_reason"] = tier_reason
            q["cost_score"] = cost_score
            cost = contract.get("cost") or {}
            if cost.get("steps"):
                q["steps"] = cost["steps"]
            elif "steps" in (template.get("optimal_params") or {}):
                q["steps"] = template["optimal_params"]["steps"]

        # 确保每个模式都有三个档位；空档给一个"最快可用"的兜底，并标明不是原生该档
        for model_key, model_data in models.items():
            for mode_key, mode_data in model_data["modes"].items():
                for quality_key, quality_def in QUALITY_DEFINITIONS.items():
                    if quality_key not in mode_data["qualities"]:
                        mode_data["qualities"][quality_key] = {
                            "id": quality_key,
                            "label": quality_def["label"],
                            "icon": quality_def["icon"],
                            "description": quality_def["description"],
                            "available": False,
                            "workflow_id": None,
                            "steps": quality_def["default_steps"],
                            "node_count": 0
                        }

                filled = [(k, v) for k, v in mode_data["qualities"].items() if v.get("available")]
                if not filled:
                    continue
                cheapest = min(filled, key=lambda item: item[1].get("cost_score") or 0)
                for quality_key, quality_def in QUALITY_DEFINITIONS.items():
                    slot = mode_data["qualities"][quality_key]
                    if slot.get("available"):
                        continue
                    slot["fallback_workflow_id"] = cheapest[1]["workflow_id"]
                    slot["fallback_tier"] = cheapest[0]

        return {
            "models": models,
            "quality_definitions": QUALITY_DEFINITIONS,
            "mode_definitions": MODE_DEFINITIONS,
            "total_workflows": len(self._templates),
            "executable_workflows": sum(1 for tid in self._templates if self._is_executable(tid)),
            "needs_repair": sorted(needs_repair, key=lambda item: item["name"]),
            "needs_repair_count": len(needs_repair),
        }

    # ---------- 兼容旧版 WorkflowTemplateManager 的读写接口 ----------
    def _template_file(self, template_name: str) -> Optional[str]:
        name = str(template_name or "").strip()
        if name.endswith(".json"):
            name = name[:-5]
        if not is_safe_template_id(name):
            log.warning("[WorkflowTemplateManager] 非法模板名: %r", template_name)
            return None
        base = os.path.realpath(self.template_dir)
        target = os.path.realpath(os.path.join(base, f"{name}.json"))
        try:
            if os.path.commonpath([base, target]) != base:
                return None
        except ValueError:
            return None
        return target

    def load_template(self, template_name: str) -> Optional[Dict[str, Any]]:
        """旧接口：按名称读取原始模板 JSON，保留原有字段结构。"""
        path = self._template_file(template_name)
        if not path or not os.path.isfile(path):
            return None
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            return data if isinstance(data, dict) else None
        except Exception as exc:  # noqa: BLE001
            log.error("[WorkflowTemplateManager] 读取模板失败 %s: %s", path, exc)
            return None

    def save_template(self, template_name: str, template: Dict[str, Any]) -> bool:
        """旧接口：按名称保存原始模板 JSON（原子写入，路径受限于模板目录）。"""
        path = self._template_file(template_name)
        if not path or not isinstance(template, dict):
            return False
        try:
            os.makedirs(self.template_dir, exist_ok=True)
            tmp = path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(template, f, ensure_ascii=False, indent=2)
            os.replace(tmp, path)
            if os.path.isfile(tmp):
                try:
                    os.unlink(tmp)
                except OSError:
                    pass
            return True
        except Exception as exc:  # noqa: BLE001
            log.error("[WorkflowTemplateManager] 保存模板失败 %s: %s", path, exc)
            return False

    def validate_template(self, template: Dict[str, Any]) -> Dict[str, Any]:
        """旧接口：最小结构校验，返回 {valid, errors}。"""
        errors: List[str] = []
        if not isinstance(template, dict):
            return {"valid": False, "errors": ["模板必须是字典格式"]}
        for field in ("name", "workflow", "param_mapping", "output_mapping"):
            if field not in template:
                errors.append(f"缺少{field}字段")
        workflow = template.get("workflow")
        if "workflow" in template:
            if not isinstance(workflow, dict):
                errors.append("workflow必须是字典格式")
            elif not workflow:
                errors.append("workflow为空")
        return {"valid": len(errors) == 0, "errors": errors}


# 单例
_workflow_manager: Optional[WorkflowTemplateManager] = None


def get_workflow_manager() -> WorkflowTemplateManager:
    """获取工作流模板管理器单例"""
    global _workflow_manager
    if _workflow_manager is None:
        _workflow_manager = WorkflowTemplateManager()
    return _workflow_manager
