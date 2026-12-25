# -*- coding: utf-8 -*-
"""
柚绘 - 模型适配器单元测试
测试BaseModelAdapter接口、MODEL_CAPABILITIES、MiniMaxH3适配器
"""

import pytest
import sys
import os

# 添加后端目录到路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from adapters.model_adapters import (
    BaseModelAdapter,
    MODEL_CAPABILITIES,
    MiniMaxH3CloudAdapter,
    MiniMaxH3LocalAdapter,
    JOB_STATUS_QUEUED,
    JOB_STATUS_RUNNING,
    JOB_STATUS_COMPLETED,
    JOB_STATUS_FAILED,
)
from adapters.model_registry import ModelRegistry


class TestModelCapabilities:
    """测试模型能力声明"""
    
    def test_model_capabilities_not_empty(self):
        """模型能力声明不为空"""
        assert len(MODEL_CAPABILITIES) > 0
    
    def test_minimax_h3_cloud_exists(self):
        """MiniMax H3云端模型存在"""
        assert "minimax-h3-cloud" in MODEL_CAPABILITIES
    
    def test_minimax_h3_local_exists(self):
        """MiniMax H3本地模型存在"""
        assert "minimax-h3-local" in MODEL_CAPABILITIES
    
    def test_capability_has_required_fields(self):
        """每个模型能力声明都有必填字段"""
        for model_id, capability in MODEL_CAPABILITIES.items():
            assert "name" in capability, f"{model_id} 缺少name字段"
            assert "type" in capability, f"{model_id} 缺少type字段"
            assert "params" in capability, f"{model_id} 缺少params字段"
    
    def test_prompt_param_required(self):
        """prompt参数是必填的"""
        for model_id, capability in MODEL_CAPABILITIES.items():
            assert "prompt" in capability["params"], f"{model_id} 缺少prompt参数"
            assert capability["params"]["prompt"].get("required") == True, f"{model_id} prompt不是必填"
    
    def test_resolution_param_is_select(self):
        """resolution参数是select类型"""
        for model_id, capability in MODEL_CAPABILITIES.items():
            if "resolution" in capability["params"]:
                assert capability["params"]["resolution"]["type"] == "select"
    
    def test_duration_param_has_min_max(self):
        """duration参数有min和max"""
        for model_id, capability in MODEL_CAPABILITIES.items():
            if "duration" in capability["params"]:
                assert "min" in capability["params"]["duration"]
                assert "max" in capability["params"]["duration"]


class TestJobStatus:
    """测试任务状态常量"""
    
    def test_job_status_values(self):
        """任务状态值正确"""
        assert JOB_STATUS_QUEUED == "queued"
        assert JOB_STATUS_RUNNING == "running"
        assert JOB_STATUS_COMPLETED == "completed"
        assert JOB_STATUS_FAILED == "failed"
    
    def test_job_status_are_strings(self):
        """任务状态都是字符串"""
        assert isinstance(JOB_STATUS_QUEUED, str)
        assert isinstance(JOB_STATUS_RUNNING, str)
        assert isinstance(JOB_STATUS_COMPLETED, str)
        assert isinstance(JOB_STATUS_FAILED, str)


class TestBaseModelAdapter:
    """测试BaseModelAdapter基类"""
    
    def test_base_adapter_can_instantiate(self):
        """BaseModelAdapter可以实例化"""
        adapter = BaseModelAdapter()
        assert adapter is not None
    
    def test_base_adapter_has_generate_method(self):
        """BaseModelAdapter有generate方法"""
        assert hasattr(BaseModelAdapter, "generate")
    
    def test_base_adapter_has_get_status_method(self):
        """BaseModelAdapter有get_status方法"""
        assert hasattr(BaseModelAdapter, "get_status")
    
    def test_base_adapter_has_get_result_method(self):
        """BaseModelAdapter有get_result方法"""
        assert hasattr(BaseModelAdapter, "get_result")
    
    def test_base_adapter_has_validate_params_method(self):
        """BaseModelAdapter有validate_params方法"""
        assert hasattr(BaseModelAdapter, "validate_params")
    
    def test_base_adapter_has_get_capabilities_method(self):
        """BaseModelAdapter有get_capabilities方法"""
        assert hasattr(BaseModelAdapter, "get_capabilities")


class TestMiniMaxH3CloudAdapter:
    """测试MiniMax H3云端适配器"""
    
    def test_cloud_adapter_can_instantiate(self):
        """云端适配器可以实例化"""
        adapter = MiniMaxH3CloudAdapter()
        assert adapter is not None
    
    def test_cloud_adapter_model_id(self):
        """云端适配器model_id正确"""
        adapter = MiniMaxH3CloudAdapter()
        assert adapter.model_id == "minimax-h3-cloud"
    
    def test_cloud_adapter_model_name(self):
        """云端适配器model_name存在"""
        adapter = MiniMaxH3CloudAdapter()
        assert hasattr(adapter, "model_name")
        assert adapter.model_name is not None
    
    def test_cloud_adapter_is_configured_method(self):
        """云端适配器有is_configured方法"""
        assert hasattr(MiniMaxH3CloudAdapter, "is_configured")


class TestMiniMaxH3LocalAdapter:
    """测试MiniMax H3本地适配器"""
    
    def test_local_adapter_can_instantiate(self):
        """本地适配器可以实例化"""
        adapter = MiniMaxH3LocalAdapter()
        assert adapter is not None
    
    def test_local_adapter_model_id(self):
        """本地适配器model_id正确"""
        adapter = MiniMaxH3LocalAdapter()
        assert adapter.model_id == "minimax-h3-local"
    
    def test_local_adapter_model_name(self):
        """本地适配器model_name存在"""
        adapter = MiniMaxH3LocalAdapter()
        assert hasattr(adapter, "model_name")
        assert adapter.model_name is not None


class TestModelRegistry:
    """测试模型注册表"""
    
    def test_registry_can_instantiate(self):
        """模型注册表可以实例化"""
        registry = ModelRegistry()
        assert registry is not None
    
    def test_registry_has_register_method(self):
        """模型注册表有register方法"""
        assert hasattr(ModelRegistry, "register")
    
    def test_registry_has_get_method(self):
        """模型注册表有get方法"""
        assert hasattr(ModelRegistry, "get")
    
    def test_registry_has_list_all_method(self):
        """模型注册表有list_all方法"""
        assert hasattr(ModelRegistry, "list_all")
    
    def test_registry_has_list_capabilities_method(self):
        """模型注册表有list_capabilities方法"""
        assert hasattr(ModelRegistry, "list_capabilities")
    
    def test_registry_has_get_capabilities_method(self):
        """模型注册表有get_capabilities方法"""
        assert hasattr(ModelRegistry, "get_capabilities")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
