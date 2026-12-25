# -*- coding: utf-8 -*-
"""
柚绘 - 模型配置存储服务
支持用户通过配置自动添加模型，不需要写代码
"""

import os
import json
import time
from typing import Optional, Dict, Any, List
from core.logger import get_logger
from core.runtime_paths import writable_dir

logger = get_logger("model_config_store")

# 模型配置存储目录（打包后落 exe 同级，用户添加的模型重启不丢）
MODEL_CONFIG_DIR = str(writable_dir("model_configs"))

# 确保目录存在
os.makedirs(MODEL_CONFIG_DIR, exist_ok=True)


class ModelConfigStore:
    """模型配置存储服务"""

    def __init__(self):
        self._configs: Dict[str, Dict[str, Any]] = {}
        self._load_all_configs()

    def _load_all_configs(self) -> None:
        """加载所有模型配置"""
        if not os.path.exists(MODEL_CONFIG_DIR):
            return

        for filename in os.listdir(MODEL_CONFIG_DIR):
            if filename.endswith(".json"):
                try:
                    filepath = os.path.join(MODEL_CONFIG_DIR, filename)
                    with open(filepath, "r", encoding="utf-8") as f:
                        config = json.load(f)
                    model_id = config.get("id", filename.replace(".json", ""))
                    self._configs[model_id] = config
                    logger.info(f"加载模型配置: {model_id}")
                except Exception as e:
                    logger.error(f"加载模型配置失败 {filename}: {e}")

    def _save_config(self, model_id: str, config: Dict[str, Any]) -> None:
        """保存模型配置到文件"""
        filepath = os.path.join(MODEL_CONFIG_DIR, f"{model_id}.json")
        try:
            with open(filepath, "w", encoding="utf-8") as f:
                json.dump(config, f, ensure_ascii=False, indent=2)
            logger.info(f"保存模型配置: {model_id}")
        except Exception as e:
            logger.error(f"保存模型配置失败 {model_id}: {e}")
            raise

    def _delete_config_file(self, model_id: str) -> None:
        """删除模型配置文件"""
        filepath = os.path.join(MODEL_CONFIG_DIR, f"{model_id}.json")
        if os.path.exists(filepath):
            os.remove(filepath)
            logger.info(f"删除模型配置文件: {model_id}")

    def list_models(self) -> List[Dict[str, Any]]:
        """获取所有模型列表"""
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
            "capability": {
                "params": {...},
                "output_type": "video",
                "supported_modes": ["text", "image"]
            },
            "param_mapping": {
                "prompt": "nodes.12.inputs.text",
                "steps": "nodes.15.inputs.steps"
            }
        }
        """
        model_id = config.get("id")
        if not model_id:
            raise ValueError("模型ID不能为空")

        if model_id in self._configs:
            raise ValueError(f"模型ID已存在: {model_id}")

        # 补充默认字段
        config["created_at"] = time.time()
        config["updated_at"] = time.time()
        config["enabled"] = config.get("enabled", True)

        # 保存配置
        self._configs[model_id] = config
        self._save_config(model_id, config)

        logger.info(f"添加新模型成功: {model_id} ({config.get('name')})")
        return config

    def update_model(self, model_id: str, updates: Dict[str, Any]) -> Dict[str, Any]:
        """更新模型配置"""
        if model_id not in self._configs:
            raise ValueError(f"模型不存在: {model_id}")

        config = self._configs[model_id]
        config.update(updates)
        config["updated_at"] = time.time()

        self._save_config(model_id, config)
        logger.info(f"更新模型配置: {model_id}")
        return config

    def delete_model(self, model_id: str) -> bool:
        """删除模型"""
        if model_id not in self._configs:
            raise ValueError(f"模型不存在: {model_id}")

        del self._configs[model_id]
        self._delete_config_file(model_id)
        logger.info(f"删除模型: {model_id}")
        return True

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
            # 本地模型：测试ComfyUI连接和工作流模板
            try:
                # 测试ComfyUI连接（地址以自动发现/设置为准）
                import urllib.request

                from core.config import get_config

                base = (getattr(get_config(), "comfyui_url", "") or "http://127.0.0.1:8188").rstrip("/")
                response = urllib.request.urlopen(f"{base}/system_stats", timeout=3)
                comfyui_status = json.loads(response.read().decode("utf-8"))

                # 检查工作流模板
                workflow_path = config.get("workflow_template", "")
                workflow_exists = os.path.exists(workflow_path) if workflow_path else False

                return {
                    "success": True,
                    "message": "本地模型测试成功",
                    "details": {
                        "comfyui_connected": True,
                        "comfyui_status": comfyui_status,
                        "workflow_exists": workflow_exists,
                        "workflow_path": workflow_path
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
            # 云端模型：测试API连接
            try:
                api_base = config.get("api_base", "")
                api_key = config.get("api_key", "")

                if not api_base:
                    return {
                        "success": False,
                        "message": "云端模型缺少api_base配置",
                        "details": {}
                    }

                # 简单测试API连接（发送一个简单的请求）
                import urllib.request
                req = urllib.request.Request(
                    api_base.rstrip("/") + "/models",
                    headers={"Authorization": f"Bearer {api_key}"} if api_key else {}
                )
                response = urllib.request.urlopen(req, timeout=5)

                return {
                    "success": True,
                    "message": "云端模型API连接成功",
                    "details": {
                        "status_code": response.status,
                        "api_base": api_base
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
        """
        保存当前配置为一个版本
        
        Args:
            model_id: 模型ID
            version_name: 版本名称（可选，默认用时间戳）
            
        Returns:
            版本信息
        """
        config = self.get_model(model_id)
        if not config:
            raise ValueError(f"模型不存在: {model_id}")
        
        # 创建版本目录
        version_dir = os.path.join(MODEL_CONFIG_DIR, f"{model_id}_versions")
        os.makedirs(version_dir, exist_ok=True)
        
        # 生成版本信息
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
        
        # 保存版本文件
        version_file = os.path.join(version_dir, f"{version_id}.json")
        with open(version_file, "w", encoding="utf-8") as f:
            json.dump(version_info, f, indent=2, ensure_ascii=False)
        
        logger.info(f"保存模型版本: {model_id} -> {version_name}")
        return version_info
    
    def list_versions(self, model_id: str) -> List[Dict[str, Any]]:
        """
        获取模型的所有版本列表
        
        Args:
            model_id: 模型ID
            
        Returns:
            版本列表（按创建时间倒序）
        """
        version_dir = os.path.join(MODEL_CONFIG_DIR, f"{model_id}_versions")
        if not os.path.exists(version_dir):
            return []
        
        versions = []
        for filename in os.listdir(version_dir):
            if filename.endswith(".json"):
                try:
                    filepath = os.path.join(version_dir, filename)
                    with open(filepath, "r", encoding="utf-8") as f:
                        version_info = json.load(f)
                    # 不返回完整配置，只返回版本元信息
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
        
        # 按创建时间倒序
        versions.sort(key=lambda x: x.get("created_at", 0), reverse=True)
        return versions
    
    def restore_version(self, model_id: str, version_id: str) -> Dict[str, Any]:
        """
        恢复到指定版本
        
        Args:
            model_id: 模型ID
            version_id: 版本ID
            
        Returns:
            恢复后的配置
        """
        version_dir = os.path.join(MODEL_CONFIG_DIR, f"{model_id}_versions")
        version_file = os.path.join(version_dir, f"{version_id}.json")
        
        if not os.path.exists(version_file):
            raise ValueError(f"版本不存在: {version_id}")
        
        with open(version_file, "r", encoding="utf-8") as f:
            version_info = json.load(f)
        
        # 恢复配置
        config = version_info.get("config", {})
        if not config:
            raise ValueError(f"版本配置为空: {version_id}")
        
        # 先保存当前配置为一个备份版本
        self.save_version(model_id, version_name=f"backup_before_restore_{int(time.time())}")
        
        # 恢复配置
        self.update_model(model_id, config)
        logger.info(f"恢复模型版本: {model_id} -> {version_info.get('version_name')}")
        
        return config
    
    def delete_version(self, model_id: str, version_id: str) -> bool:
        """
        删除指定版本
        
        Args:
            model_id: 模型ID
            version_id: 版本ID
            
        Returns:
            是否删除成功
        """
        version_dir = os.path.join(MODEL_CONFIG_DIR, f"{model_id}_versions")
        version_file = os.path.join(version_dir, f"{version_id}.json")
        
        if not os.path.exists(version_file):
            return False
        
        os.remove(version_file)
        logger.info(f"删除模型版本: {model_id} -> {version_id}")
        return True
    
    def get_version(self, model_id: str, version_id: str) -> Optional[Dict[str, Any]]:
        """
        获取指定版本的完整信息
        
        Args:
            model_id: 模型ID
            version_id: 版本ID
            
        Returns:
            版本信息（含完整配置）
        """
        version_dir = os.path.join(MODEL_CONFIG_DIR, f"{model_id}_versions")
        version_file = os.path.join(version_dir, f"{version_id}.json")
        
        if not os.path.exists(version_file):
            return None
        
        with open(version_file, "r", encoding="utf-8") as f:
            return json.load(f)


# 全局单例
model_config_store = ModelConfigStore()
