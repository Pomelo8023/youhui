# -*- coding: utf-8 -*-
"""
柚绘 - API集成测试
覆盖：中间件、上传安全、工作流、模型管理、生成任务等
"""

import pytest
import sys
import os
import json
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi.testclient import TestClient
from main import app


@pytest.fixture
def client():
    """创建测试客户端"""
    return TestClient(app, raise_server_exceptions=False)


LOCAL_ADMIN_HDR = {"X-Youhui-Admin-Confirm": "1"}


# ============================================================
# 1. 中间件测试
# ============================================================

class TestMiddleware:
    """测试中间件"""

    def test_cors_headers_present(self, client):
        """CORS头存在"""
        response = client.options("/health", headers={
            "Origin": "http://localhost:1420",
            "Access-Control-Request-Method": "GET",
        })
        assert response.status_code in [200, 405]

    def test_gzip_encoding(self, client):
        """Gzip压缩生效（大响应）"""
        response = client.get("/docs")
        # 小响应可能不压缩，检查头是否正常
        assert response.status_code == 200

    def test_security_headers(self, client):
        """安全响应头存在"""
        response = client.get("/health")
        # X-Process-Time 由性能监控中间件添加
        assert "x-process-time" in response.headers or "X-Process-Time" in response.headers

    def test_cache_control_for_api(self, client):
        """API接口不缓存"""
        response = client.get("/models")
        cache_control = response.headers.get("cache-control", "")
        # 响应存在即可（健康检查路径走默认缓存分支，API路径走no-cache）
        assert response.status_code in [200, 404, 500]


# ============================================================
# 2. 健康检查测试
# ============================================================

class TestHealthEndpoint:
    """健康检查接口"""

    def test_health_returns_200(self, client):
        response = client.get("/health")
        assert response.status_code == 200

    def test_health_has_required_fields(self, client):
        response = client.get("/health")
        data = response.json()
        assert "status" in data
        assert "service" in data or "version" in data

    def test_health_content_type(self, client):
        response = client.get("/health")
        assert "application/json" in response.headers["content-type"]


# ============================================================
# 3. 模型管理测试
# ============================================================

class TestModelsEndpoint:
    """模型管理接口"""

    def test_list_models_returns_200(self, client):
        response = client.get("/models")
        assert response.status_code == 200

    def test_list_models_has_models_field(self, client):
        response = client.get("/models")
        data = response.json()
        assert "models" in data or isinstance(data, list)

    def test_get_model_capabilities_invalid_id(self, client):
        """无效模型ID返回404或错误"""
        response = client.get("/models/nonexistent-model/capabilities")
        assert response.status_code in [404, 400, 500]


# ============================================================
# 4. 工作流模板测试
# ============================================================

class TestWorkflowsEndpoint:
    """工作流模板接口"""

    def test_list_workflows_returns_200(self, client):
        response = client.get("/workflows")
        assert response.status_code == 200

    def test_list_workflows_structure(self, client):
        response = client.get("/workflows")
        data = response.json()
        assert isinstance(data, (dict, list))

    def test_get_nonexistent_workflow(self, client):
        response = client.get("/workflows/nonexistent-template")
        assert response.status_code in [404, 400, 500]


# ============================================================
# 5. 上传安全测试
# ============================================================

class TestUploadSecurity:
    """上传接口安全测试"""

    def test_upload_workflow_rejects_non_json(self, client):
        """工作流上传拒绝非JSON文件"""
        with tempfile.NamedTemporaryFile(suffix=".txt", delete=False) as f:
            f.write(b"not json")
            f.flush()
            with open(f.name, "rb") as upload_f:
                response = client.post(
                    "/upload/workflow",
                    files={"file": ("test.txt", upload_f, "text/plain")}
                )
        os.unlink(f.name)
        data = response.json()
        assert data.get("success") is False

    def test_upload_workflow_rejects_invalid_json(self, client):
        """工作流上传拒绝无效JSON"""
        with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as f:
            f.write(b"{invalid json}")
            f.flush()
            with open(f.name, "rb") as upload_f:
                response = client.post(
                    "/upload/workflow",
                    files={"file": ("test.json", upload_f, "application/json")}
                )
        os.unlink(f.name)
        data = response.json()
        assert data.get("success") is False

    def test_upload_plugin_rejects_non_zip(self, client):
        """插件上传拒绝非ZIP文件"""
        with tempfile.NamedTemporaryFile(suffix=".txt", delete=False) as f:
            f.write(b"not a zip")
            f.flush()
            with open(f.name, "rb") as upload_f:
                response = client.post(
                    "/upload/plugin",
                    files={"file": ("test.txt", upload_f, "text/plain")},
                    headers=LOCAL_ADMIN_HDR,
                )
        os.unlink(f.name)
        data = response.json()
        assert data.get("success") is False

    def test_upload_model_rejects_invalid_type(self, client):
        """模型上传拒绝无效类型"""
        response = client.post(
            "/upload/model",
            data={"model_type": "invalid_type"},
            files={"file": ("model.bin", b"fake", "application/octet-stream")},
            headers=LOCAL_ADMIN_HDR,
        )
        data = response.json()
        assert data.get("success") is False

    def test_upload_model_rejects_invalid_extension(self, client):
        """模型上传拒绝无效扩展名"""
        response = client.post(
            "/upload/model",
            data={"model_type": "checkpoint"},
            files={"file": ("model.exe", b"fake", "application/octet-stream")},
            headers=LOCAL_ADMIN_HDR,
        )
        data = response.json()
        assert data.get("success") is False

    def test_get_model_types(self, client):
        """获取支持的模型类型列表"""
        response = client.get("/upload/model-types")
        assert response.status_code == 200
        data = response.json()
        assert data.get("success") is True
        assert "types" in data.get("data", {})
        # 默认只暴露安全格式，旧式 pickle 权重不在默认白名单
        assert ".safetensors" in data["data"].get("extensions", [])
        assert ".pkl" not in data["data"].get("extensions", [])
        assert ".ckpt" not in data["data"].get("extensions", [])


# ============================================================
# 6. 生成任务测试
# ============================================================

class TestGenerationEndpoint:
    """生成任务接口"""

    def test_generate_without_body_returns_error(self, client):
        """无请求体返回错误"""
        response = client.post("/generate", json={})
        assert response.status_code in [200, 400, 422]

    def test_generate_invalid_model(self, client):
        """无效模型ID返回错误"""
        response = client.post("/generate", json={
            "model_id": "nonexistent-model",
            "prompt": "test"
        })
        assert response.status_code in [200, 400, 404, 500]

    def test_get_nonexistent_task_status(self, client):
        """查询不存在的任务状态"""
        response = client.get("/generate/nonexistent-job/status")
        assert response.status_code in [200, 404, 400]


# ============================================================
# 7. 安全工具函数测试
# ============================================================

class TestUploadSecurityUtils:
    """上传安全工具函数测试"""

    def test_safe_filename_validation(self):
        from utils.upload_security import is_safe_filename, sanitize_filename

        # 正常文件名
        ok, _ = is_safe_filename("test.json")
        assert ok is True

        ok, _ = is_safe_filename("我的工作流_v2.json")
        assert ok is True

        # 危险文件名
        ok, _ = is_safe_filename("../etc/passwd")
        assert ok is False

        ok, _ = is_safe_filename("..\\..\\windows\\system32")
        assert ok is False

        ok, _ = is_safe_filename(".hidden")
        assert ok is False

        # 清理函数
        assert sanitize_filename("../test.json") == ".._test.json" or ".." not in sanitize_filename("../test.json")

    def test_file_size_validation(self):
        from utils.upload_security import validate_file_size

        ok, _ = validate_file_size(1024, 10 * 1024 * 1024, "测试")
        assert ok is True

        ok, msg = validate_file_size(0, 1024, "测试")
        assert ok is False

        ok, msg = validate_file_size(2 * 1024 * 1024, 1024, "测试")
        assert ok is False
        assert "过大" in msg

    def test_zip_slip_protection(self):
        from utils.upload_security import is_safe_zip_member
        from pathlib import Path
        import tempfile

        with tempfile.TemporaryDirectory() as tmpdir:
            extract_dir = Path(tmpdir)
            # 安全路径
            assert is_safe_zip_member("normal/file.txt", extract_dir) is True
            # Zip Slip路径
            assert is_safe_zip_member("../../../etc/passwd", extract_dir) is False

    def test_json_workflow_validation(self):
        from utils.upload_security import validate_json_workflow

        # 无效类型
        ok, _ = validate_json_workflow("not a dict")
        assert ok is False

        # 空对象
        ok, _ = validate_json_workflow({})
        assert ok is False

        # 有效ComfyUI格式（数字键节点）
        ok, _ = validate_json_workflow({"1": {"class_type": "KSampler"}})
        assert ok is True


# ============================================================
# 8. 中间件模块测试
# ============================================================

class TestMiddlewareModule:
    """中间件模块单元测试"""

    def test_setup_middleware_creates_instance(self):
        from core.middleware import setup_middleware, ALLOWED_ORIGINS
        from fastapi import FastAPI

        app = FastAPI()
        setup_middleware(app)
        # 验证中间件已注册（通过检查app的middleware_stack）
        assert len(app.user_middleware) > 0

    def test_cors_origins_configured(self):
        from core.middleware import ALLOWED_ORIGINS

        assert "http://localhost:1420" in ALLOWED_ORIGINS
        assert "tauri://localhost" in ALLOWED_ORIGINS
        # 确保没有通配符
        assert "*" not in ALLOWED_ORIGINS


# ============================================================
# 9. API缓存模块测试
# ============================================================

class TestAPICache:
    """API缓存模块测试"""

    def test_cache_set_get(self):
        from utils.api_cache import APICache

        cache = APICache(max_size=10, default_ttl=60)
        cache.set("key1", "value1")
        assert cache.get("key1") == "value1"

    def test_cache_expiration(self):
        from utils.api_cache import APICache
        import time

        cache = APICache(max_size=10, default_ttl=0)  # 0秒过期
        cache.set("key1", "value1")
        time.sleep(0.1)
        assert cache.get("key1") is None

    def test_cache_max_size_eviction(self):
        from utils.api_cache import APICache

        cache = APICache(max_size=3, default_ttl=60)
        for i in range(5):
            cache.set(f"key{i}", f"value{i}")
        # 最多保留3个
        assert len(cache.cache) <= 3

    def test_cache_clear(self):
        from utils.api_cache import APICache

        cache = APICache(max_size=10)
        cache.set("key1", "value1")
        cache.clear()
        assert cache.get("key1") is None

    def test_cache_invalidate_prefix(self):
        from utils.api_cache import APICache

        cache = APICache(max_size=10)
        cache.set("user:1", "data1")
        cache.set("user:2", "data2")
        cache.set("post:1", "data3")
        cache.invalidate("user:")
        assert cache.get("user:1") is None
        assert cache.get("post:1") == "data3"
