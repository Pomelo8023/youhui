# -*- coding: utf-8 -*-
"""
柚绘 - 模型配置存储服务
支持用户通过配置自动添加模型，不需要写代码
"""

import os
import re
import json
import threading
import time
from typing import Optional, Dict, Any, List
from core.logger import get_logger
from core.runtime_paths import writable_dir

logger = get_logger("model_config_store")

# 模型配置存储目录（打包后落 exe 同级，用户添加的模型重启不丢）
MODEL_CONFIG_DIR = str(writable_dir("model_configs"))

# 确保目录存在
os.makedirs(MODEL_CONFIG_DIR, exist_ok=True)

_MODEL_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
_VERSION_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,95}$")


def _validate_id(value: Any, label: str = "模型ID") -> str:
    text = str(value or "").strip()
    if not text or ".." in text or not _MODEL_ID_RE.match(text):
        raise ValueError(f"{label}不合法（仅支持字母/数字/._-，且不能包含 ..）: {value}")
    return text


class ModelConfigStore:
    """模型配置存储服务"""

    def __init__(self):
        self._configs: Dict[str, Dict[str, Any]] = {}
        self._lock = threading.RLock()
        self._load_all_configs()

    # ---------- 路径安全 ----------
    @staticmethod
    def _safe_model_path(model_id: str) -> str:
        mid = _validate_id(model_id)
        base = os.path.realpath(MODEL_CONFIG_DIR)
        filepath = os.path.realpath(os.path.join(base, f"{mid}.json"))
        if os.path.commonpath([base, filepath]) != base:
            raise ValueError(f"模型路径不合法: {model_id}")
        return filepath

    @staticmethod
    def _version_dir(model_id: str) -> str:
        mid = _validate_id(model_id)
        base = os.path.realpath(MODEL_CONFIG_DIR)
        version_dir = os.path.realpath(os.path.join(base, f"{mid}_versions"))
        if os.path.commonpath([base, version_dir]) != base:
            raise ValueError(f"模型路径不合法: {model_id}")
        return version_dir

    @staticmethod
    def _safe_version_file(model_id: str, version_id: str) -> str:
        vid = str(version_id or "").strip()
        if not vid or ".." in vid or not _VERSION_ID_RE.match(vid):
            raise ValueError(f"版本ID不合法: {version_id}")
        version_dir = ModelConfigStore._version_dir(model_id)
        filepath = os.path.realpath(os.path.join(version_dir, f"{vid}.json"))
        if os.path.commonpath([version_dir, filepath]) != version_dir:
            raise ValueError(f"版本路径不合法: {version_id}")
        return filepath

    # ---------- 持久化 ----------
    @staticmethod
    def _atomic_write_json(filepath: str, payload: Dict[str, Any]) -> None:
        directory = os.path.dirname(filepath)
        os.makedirs(directory, exist_ok=True)
        tmp_path = f"{filepath}.tmp.{os.getpid()}.{threading.get_ident()}"
        try:
            with open(tmp_path, "w", encoding="utf-8") as f:
                json.dump(payload, f, ensure_ascii=False, indent=2)
            os.replace(tmp_path, filepath)
        finally:
            if os.path.exists(tmp_path):
                try:
                    os.remove(tmp_path)
                except OSError:
                    pass

    def _load_all_configs(self) -> None:
        """加载所有模型配置"""
        if not os.path.exists(MODEL_CONFIG_DIR):
            return

        for filename in os.listdir(MODEL_CONFIG_DIR):
            if not filename.endswith(".json"):
                continue
            try:
                filepath = os.path.join(MODEL_CONFIG_DIR, filename)
                with open(filepath, "r", encoding="utf-8") as f:
                    config = json.load(f)
                if not isinstance(config, dict):
                    continue
                fallback_id = filename[:-5]
                model_id = config.get("id", fallback_id)
                try:
                    _validate_id(model_id)
                except ValueError:
                    logger.warning(f"跳过非法模型ID配置: {filename}")
                    continue
                config["id"] = model_id
                self._configs[model_id] = config
                logger.info(f"加载模型配置: {model_id}")
            except Exception as e:
                logger.error(f"加载模型配置失败 {filename}: {e}")

    def _save_config(self, model_id: str, config: Dict[str, Any]) -> None:
        """原子保存模型配置到文件"""
        filepath = self._safe_model_path(model_id)
        try:
            self._atomic_write_json(filepath, config)
            logger.info(f"保存模型配置: {model_id}")
        except Exception as e:
            logger.error(f"保存模型配置失败 {model_id}: {e}")
            raise

    def _delete_config_file(self, model_id: str) -> None:
        """删除模型配置文件"""
        filepath = self._safe_model_path(model_id)
        if os.path.exists(filepath):
            os.remove(filepath)
            logger.info(f"删除模型配置文件: {model_id}")

    @staticmethod
    def _notify_changed(reload_templates: bool = False) -> None:
        """配置变化后同步注册表与模型服务；失败不影响配置保存结果"""
        try:
            from adapters.model_registry import refresh_model_registry

            refresh_model_registry(reload_templates=reload_templates)
        except Exception as exc:  # noqa: BLE001
            logger.warning(f"同步模型注册表失败（配置已保存，重启后生效）: {exc}")

    # ---------- CRUD ----------
    def list_models(self) -> List[Dict[str, Any]]:
        """获取所有模型列表"""
        with self._lock:
            return list(self._configs.values())

    def get_model(self, model_id: str) -> Optional[Dict[str, Any]]:
        """获取指定模型配置"""
        return self._configs.get(model_id)

    def add_model(self, config: Dict[str, Any]) -> Dict[str, Any]:
        """
        添加新模型（全自动，只需要配置）

        配置格式：
        {
            "id": "my-model",
            "name": "我的模型",
            "type": "local",  # local / cloud
            "description": "模型描述",
            "adapter_type": "generic",  # generic / custom
            "workflow_template": "path/to/workflow.json",  # 本地模型需要
            "api_base": "https://api.example.com",  # 云端模型需要
            "api_key": "xxx",  # 云端模型需要
            "protocol": "auto",  # auto / generic / openai_images / openai_chat / runninghub / comfyui_cloud
            "capability": {
                "params": {...},
                "output_type": "video",
                "supported_modes": ["text", "image"]
            },
            "param_mapping": {
                "prompt": "input.prompt"
            }
        }
        """
        model_id = _validate_id(config.get("id"))
        if model_id in self._configs:
            raise ValueError(f"模型ID已存在: {model_id}")

        stored = dict(config)
        stored["id"] = model_id
        stored["created_at"] = time.time()
        stored["updated_at"] = time.time()
        stored["enabled"] = stored.get("enabled", True)

        # 先落盘再更新内存，避免写盘失败留下 Ghost 配置
        with self._lock:
            self._save_config(model_id, stored)
            self._configs[model_id] = stored

        logger.info(f"添加新模型成功: {model_id} ({stored.get('name')})")
        self._notify_changed()
        return stored

    def update_model(self, model_id: str, updates: Dict[str, Any]) -> Dict[str, Any]:
        """更新模型配置"""
        model_id = _validate_id(model_id)
        if model_id not in self._configs:
            raise ValueError(f"模型不存在: {model_id}")
        if isinstance(updates, dict) and updates.get("id") not in (None, "", model_id):
            raise ValueError("模型ID不可修改")

        with self._lock:
            config = dict(self._configs[model_id])
            for key, value in (updates or {}).items():
                if key == "id":
                    continue
                config[key] = value
            config["id"] = model_id
            final_type = str(config.get("type") or "").lower()
            if final_type not in ("local", "cloud"):
                raise ValueError("模型类型必须是 local 或 cloud")
            config["type"] = final_type
            if final_type == "cloud":
                api_base = str(config.get("api_base") or "").strip()
                if not api_base.startswith(("http://", "https://")):
                    raise ValueError("api_base 必须是 http/https 地址")
                config["api_base"] = api_base
            config["updated_at"] = time.time()
            self._save_config(model_id, config)
            self._configs[model_id] = config

        logger.info(f"更新模型配置: {model_id}")
        self._notify_changed()
        return config

    def delete_model(self, model_id: str) -> bool:
        """删除模型"""
        model_id = _validate_id(model_id)
        if model_id not in self._configs:
            raise ValueError(f"模型不存在: {model_id}")

        with self._lock:
            self._delete_config_file(model_id)
            self._configs.pop(model_id, None)
        logger.info(f"删除模型: {model_id}")
        self._notify_changed()
        return True

    # ---------- 连接测试 ----------
    def test_model(self, model_id: str) -> Dict[str, Any]:
        """
        测试模型连接

        返回：
        {
            "success": True/False,
            "message": "测试结果",
            "details": {...}
        }
        """
        config = self._configs.get(model_id)
        if not config:
            return {
                "success": False,
                "message": f"模型不存在: {model_id}",
                "details": {}
            }

        model_type = config.get("type", "local")

        if model_type == "local":
            # 本地模型：测试 ComfyUI 连接 + 模板可用性
            try:
                import urllib.request

                from core.config import get_config

                base = (getattr(get_config(), "comfyui_url", "") or "http://127.0.0.1:8188").rstrip("/")
                response = urllib.request.urlopen(f"{base}/system_stats", timeout=3)
                comfyui_status = json.loads(response.read().decode("utf-8"))

                workflow_path = str(config.get("workflow_template") or "")
                workflow_exists = False
                template_count = 0
                template_ids: List[str] = []
                try:
                    from workflow_engine.workflow_manager import get_workflow_manager

                    manager = get_workflow_manager()
                    for item in manager.list_templates():
                        if item.get("model_id") == model_id and item.get("executable", False):
                            template_ids.append(item.get("id") or "")
                    template_count = len(template_ids)
                    if workflow_path:
                        if workflow_path in template_ids:
                            workflow_exists = True
                        else:
                            base_dir = os.path.realpath(manager.template_dir)
                            candidate = workflow_path if os.path.isabs(workflow_path) else os.path.join(base_dir, workflow_path)
                            real = os.path.realpath(candidate)
                            workflow_exists = (
                                os.path.commonpath([base_dir, real]) == base_dir and os.path.isfile(real)
                            )
                    if not workflow_exists and template_count:
                        workflow_exists = True
                except Exception as tm_exc:  # noqa: BLE001
                    workflow_exists = os.path.exists(workflow_path) if workflow_path and os.path.isfile(workflow_path) else False
                    logger.debug(f"测试本地模型模板检查失败: {tm_exc}")

                ok = template_count > 0 or workflow_exists
                return {
                    "success": bool(ok),
                    "message": "本地模型测试成功" if ok else "ComfyUI 已连接，但没有找到可用工作流模板",
                    "details": {
                        "comfyui_connected": True,
                        "comfyui_status": comfyui_status,
                        "workflow_exists": workflow_exists,
                        "workflow_path": workflow_path,
                        "template_count": template_count,
                        "template_ids": template_ids[:10],
                    }
                }
            except Exception as e:
                return {
                    "success": False,
                    "message": f"本地模型测试失败: {e}",
                    "details": {
                        "comfyui_connected": False,
                        "error": str(e)
                    }
                }

        elif model_type == "cloud":
            # 云端模型：校验地址安全性并探测 API
            try:
                import urllib.request
                import urllib.error
                from urllib.parse import urlsplit

                from utils.security import is_public_http_url

                api_base = str(config.get("api_base") or "").strip().rstrip("/")
                api_key = str(config.get("api_key") or "")
                if api_key == "__MASKED__":
                    api_key = ""
                if not api_base:
                    return {"success": False, "message": "云端模型缺少api_base配置", "details": {}}
                if not is_public_http_url(api_base):
                    return {
                        "success": False,
                        "message": "云端 API 地址不安全：只允许公网 http/https 地址",
                        "details": {"api_base": api_base}
                    }

                class _SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
                    """重定向每一跳都校验公网地址，防公网 30x 跳到内网。"""

                    def redirect_request(self, req, fp, code, msg, headers, newurl):
                        if not is_public_http_url(newurl):
                            raise urllib.error.URLError("重定向目标不是公网地址")
                        return super().redirect_request(req, fp, code, msg, headers, newurl)

                opener = urllib.request.build_opener(_SafeRedirectHandler())
                status_code = 0
                probe_url = api_base + "/models"
                try:
                    req = urllib.request.Request(
                        probe_url,
                        headers={"Authorization": f"Bearer {api_key}"} if api_key else {},
                    )
                    with opener.open(req, timeout=5) as response:
                        status_code = int(getattr(response, "status", 200) or 200)
                except urllib.error.HTTPError as http_err:
                    status_code = int(http_err.code or 0)
                    # 401/403 说明地址可达但 Key 无效，必须算失败
                    if status_code in (401, 403):
                        raise
                    # 很多通用生成 API 没有 /models 列表：退化为探测根路径
                    root_url = api_base + "/"
                    try:
                        with opener.open(root_url, timeout=5) as response:
                            status_code = int(getattr(response, "status", 200) or 200)
                    except urllib.error.HTTPError as root_err:
                        if int(root_err.code or 0) in (401, 403):
                            raise
                        status_code = int(root_err.code or 0)
                        if status_code >= 500:
                            raise

                protocol = str(config.get("protocol") or "auto")
                return {
                    "success": True,
                    "message": "云端模型API连接成功",
                    "details": {
                        "status_code": status_code,
                        "api_base": api_base,
                        "host": urlsplit(api_base).hostname or "",
                        "protocol": protocol,
                    }
                }
            except Exception as e:
                return {
                    "success": False,
                    "message": f"云端模型测试失败: {e}",
                    "details": {
                        "error": str(e)
                    }
                }

        else:
            return {
                "success": False,
                "message": f"未知模型类型: {model_type}",
                "details": {}
            }

    # ==================== 版本管理 ====================

    def save_version(self, model_id: str, version_name: str = None) -> Dict[str, Any]:
        """保存当前配置为一个版本"""
        model_id = _validate_id(model_id)
        config = self.get_model(model_id)
        if not config:
            raise ValueError(f"模型不存在: {model_id}")

        version_dir = self._version_dir(model_id)
        os.makedirs(version_dir, exist_ok=True)

        timestamp = int(time.time())
        version_name = version_name or f"v{timestamp}"
        version_id = f"{model_id}_{timestamp}"

        version_info = {
            "version_id": version_id,
            "version_name": version_name,
            "model_id": model_id,
            "created_at": timestamp,
            "created_at_str": time.ctime(timestamp),
            "config": config
        }

        version_file = self._safe_version_file(model_id, version_id)
        self._atomic_write_json(version_file, version_info)

        logger.info(f"保存模型版本: {model_id} -> {version_name}")
        return version_info

    def list_versions(self, model_id: str) -> List[Dict[str, Any]]:
        """获取模型的所有版本列表"""
        model_id = _validate_id(model_id)
        version_dir = self._version_dir(model_id)
        if not os.path.exists(version_dir):
            return []

        versions = []
        for filename in os.listdir(version_dir):
            if filename.endswith(".json"):
                try:
                    filepath = os.path.join(version_dir, filename)
                    with open(filepath, "r", encoding="utf-8") as f:
                        version_info = json.load(f)
                    version_meta = {
                        "version_id": version_info.get("version_id"),
                        "version_name": version_info.get("version_name"),
                        "model_id": version_info.get("model_id"),
                        "created_at": version_info.get("created_at"),
                        "created_at_str": version_info.get("created_at_str"),
                    }
                    versions.append(version_meta)
                except Exception as e:
                    logger.error(f"加载版本文件失败 {filename}: {e}")

        versions.sort(key=lambda x: x.get("created_at", 0), reverse=True)
        return versions

    def restore_version(self, model_id: str, version_id: str) -> Dict[str, Any]:
        """恢复到指定版本"""
        model_id = _validate_id(model_id)
        version_file = self._safe_version_file(model_id, version_id)
        if not os.path.exists(version_file):
            raise ValueError(f"版本不存在: {version_id}")

        with open(version_file, "r", encoding="utf-8") as f:
            version_info = json.load(f)

        config = version_info.get("config", {})
        if not config:
            raise ValueError(f"版本配置为空: {version_id}")

        # 先保存当前配置为一个备份版本
        self.save_version(model_id, version_name=f"backup_before_restore_{int(time.time())}")

        restored = dict(config)
        restored["id"] = model_id
        self.update_model(model_id, restored)
        logger.info(f"恢复模型版本: {model_id} -> {version_info.get('version_name')}")
        return restored

    def delete_version(self, model_id: str, version_id: str) -> bool:
        """删除指定版本"""
        model_id = _validate_id(model_id)
        version_file = self._safe_version_file(model_id, version_id)
        if not os.path.exists(version_file):
            return False
        os.remove(version_file)
        logger.info(f"删除模型版本: {model_id} -> {version_id}")
        return True

    def get_version(self, model_id: str, version_id: str) -> Optional[Dict[str, Any]]:
        """获取指定版本的完整信息"""
        model_id = _validate_id(model_id)
        version_file = self._safe_version_file(model_id, version_id)
        if not os.path.exists(version_file):
            return None
        with open(version_file, "r", encoding="utf-8") as f:
            return json.load(f)


# 全局单例
model_config_store = ModelConfigStore()
