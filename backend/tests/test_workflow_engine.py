# -*- coding: utf-8 -*-
"""
柚绘 - 工作流引擎单元测试
测试WorkflowTemplate、ParamConverters、WorkflowEngine
"""

import pytest
import sys
import os
import json

# 添加后端目录到路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from workflow_engine.workflow_engine import (
    WORKFLOW_TEMPLATE_SCHEMA,
    ParamConverters,
    LocalWorkflowExecutor,
    ParamInjector,
    OutputExtractor,
    WorkflowTemplateManager,
    get_workflow_manager,
)


class TestWorkflowTemplateSchema:
    """测试工作流模板Schema"""
    
    def test_schema_has_required_fields(self):
        """Schema有必填字段"""
        assert "name" in WORKFLOW_TEMPLATE_SCHEMA
        assert "description" in WORKFLOW_TEMPLATE_SCHEMA
        assert "model_id" in WORKFLOW_TEMPLATE_SCHEMA
        assert "workflow" in WORKFLOW_TEMPLATE_SCHEMA
        assert "param_mapping" in WORKFLOW_TEMPLATE_SCHEMA
        assert "output_mapping" in WORKFLOW_TEMPLATE_SCHEMA
    
    def test_param_mapping_has_prompt_example(self):
        """param_mapping有prompt示例"""
        assert "prompt" in WORKFLOW_TEMPLATE_SCHEMA["param_mapping"]
    
    def test_param_mapping_has_resolution_example(self):
        """param_mapping有resolution示例"""
        assert "resolution" in WORKFLOW_TEMPLATE_SCHEMA["param_mapping"]
    
    def test_output_mapping_has_type(self):
        """output_mapping有type字段"""
        assert "type" in WORKFLOW_TEMPLATE_SCHEMA["output_mapping"]


class TestParamConverters:
    """测试参数转换器"""
    
    def test_set_resolution_720p(self):
        """测试设置720p分辨率"""
        node = {"inputs": {}}
        ParamConverters.set_resolution(node, "720p")
        assert node["inputs"]["width"] == 1280
        assert node["inputs"]["height"] == 720
    
    def test_set_resolution_1080p(self):
        """测试设置1080p分辨率"""
        node = {"inputs": {}}
        ParamConverters.set_resolution(node, "1080p")
        assert node["inputs"]["width"] == 1920
        assert node["inputs"]["height"] == 1080
    
    def test_set_resolution_768原生(self):
        """测试设置768原生分辨率"""
        node = {"inputs": {}}
        ParamConverters.set_resolution(node, "768原生")
        assert node["inputs"]["width"] == 1344
        assert node["inputs"]["height"] == 768
    
    def test_set_resolution_custom(self):
        """测试设置自定义分辨率（WxH格式）"""
        node = {"inputs": {}}
        ParamConverters.set_resolution(node, "640x480")
        assert node["inputs"]["width"] == 640
        assert node["inputs"]["height"] == 480
    
    def test_set_resolution_invalid(self):
        """测试设置无效分辨率"""
        node = {"inputs": {}}
        # 无效值应该不修改或使用默认值
        ParamConverters.set_resolution(node, "invalid")
        # 不抛异常就算通过
    
    def test_set_resolution_has_params(self):
        """set_resolution方法存在"""
        assert hasattr(ParamConverters, "set_resolution")
    
    def test_param_converters_is_static_class(self):
        """ParamConverters是静态类"""
        # 不需要实例化就能调用方法
        node = {"inputs": {}}
        ParamConverters.set_resolution(node, "720p")
        assert node["inputs"]["width"] == 1280


class TestLocalWorkflowExecutor:
    """测试本地工作流执行器"""
    
    def test_executor_can_instantiate(self):
        """本地工作流执行器可以实例化"""
        executor = LocalWorkflowExecutor()
        assert executor is not None
    
    def test_executor_has_submit_method(self):
        """执行器有submit方法"""
        assert hasattr(LocalWorkflowExecutor, "submit")
    
    def test_executor_has_generate_method(self):
        """执行器有generate方法"""
        assert hasattr(LocalWorkflowExecutor, "generate")
    
    def test_executor_has_poll_status_method(self):
        """执行器有poll_status方法"""
        assert hasattr(LocalWorkflowExecutor, "poll_status")
    
    def test_executor_has_get_result_method(self):
        """执行器有get_result方法"""
        assert hasattr(LocalWorkflowExecutor, "get_result")


class TestParamInjector:
    """测试参数注入器"""
    
    def test_injector_can_instantiate_with_mapping(self):
        """参数注入器可以用param_mapping实例化"""
        injector = ParamInjector(param_mapping={})
        assert injector is not None
    
    def test_injector_has_inject_method(self):
        """参数注入器有inject方法"""
        assert hasattr(ParamInjector, "inject")
    
    def test_injector_requires_param_mapping(self):
        """参数注入器需要param_mapping参数"""
        import pytest
        with pytest.raises(TypeError):
            ParamInjector()


class TestOutputExtractor:
    """测试输出提取器"""
    
    def test_extractor_can_instantiate_with_mapping(self):
        """输出提取器可以用output_mapping实例化"""
        extractor = OutputExtractor(output_mapping={})
        assert extractor is not None
    
    def test_extractor_has_extract_method(self):
        """输出提取器有extract方法"""
        assert hasattr(OutputExtractor, "extract")
    
    def test_extractor_requires_output_mapping(self):
        """输出提取器需要output_mapping参数"""
        import pytest
        with pytest.raises(TypeError):
            OutputExtractor()


class TestWorkflowTemplateManager:
    """测试工作流模板管理器"""
    
    def test_manager_can_instantiate(self):
        """工作流模板管理器可以实例化"""
        manager = WorkflowTemplateManager()
        assert manager is not None
    
    def test_manager_has_load_template_method(self):
        """模板管理器有load_template方法"""
        assert hasattr(WorkflowTemplateManager, "load_template")
    
    def test_manager_has_list_templates_method(self):
        """模板管理器有list_templates方法"""
        assert hasattr(WorkflowTemplateManager, "list_templates")
    
    def test_manager_has_validate_template_method(self):
        """模板管理器有validate_template方法"""
        assert hasattr(WorkflowTemplateManager, "validate_template")
    
    def test_manager_has_save_template_method(self):
        """模板管理器有save_template方法"""
        assert hasattr(WorkflowTemplateManager, "save_template")
    
    def test_get_workflow_manager_function_exists(self):
        """get_workflow_manager函数存在"""
        assert callable(get_workflow_manager)


class TestWorkflowTemplatesExist:
    """测试工作流模板文件存在"""
    
    def test_t2va_templates_exist(self):
        """文生视频模板存在"""
        template_dir = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "workflow_engine",
            "workflow_templates",
            "minimax-h3",
            "t2va"
        )
        assert os.path.exists(template_dir), f"模板目录不存在: {template_dir}"
        
        # 检查至少有一个模板文件
        json_files = [f for f in os.listdir(template_dir) if f.endswith('.json')]
        assert len(json_files) > 0, "没有找到文生视频模板文件"
    
    def test_i2va_templates_exist(self):
        """图生视频模板存在"""
        template_dir = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "workflow_engine",
            "workflow_templates",
            "minimax-h3",
            "i2va"
        )
        if os.path.exists(template_dir):
            json_files = [f for f in os.listdir(template_dir) if f.endswith('.json')]
            assert len(json_files) > 0, "没有找到图生视频模板文件"
    
    def test_template_is_valid_json(self):
        """模板文件是有效的JSON"""
        template_dir = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "workflow_engine",
            "workflow_templates",
            "minimax-h3",
            "t2va"
        )
        if os.path.exists(template_dir):
            for f in os.listdir(template_dir):
                if f.endswith('.json'):
                    file_path = os.path.join(template_dir, f)
                    with open(file_path, 'r', encoding='utf-8') as fp:
                        data = json.load(fp)
                    assert isinstance(data, dict), f"{f} 不是有效的JSON对象"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
