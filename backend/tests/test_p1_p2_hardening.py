# -*- coding: utf-8 -*-
"""P1/P2 回归：可信代理解析、API Key 边界、路径穿越、参数校验、SSRF、上传上限。"""
import sys
import zipfile
from io import BytesIO
from pathlib import Path

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from pydantic import ValidationError

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


def _local_and_lan_headers():
    return {"X-Youhui-Admin-Confirm": "1"}


def test_trusted_proxy_xff_cannot_spoof_local(monkeypatch):
    from core.config import get_config
    from main import app

    cfg = get_config()
    monkeypatch.setattr(cfg, "trusted_proxies", "127.0.0.1,::1", raising=False)

    # 局域网直连伪造 XFF=127.0.0.1：对端不可信，仍然必须配对
    lan_spoof = TestClient(app, client=("192.168.1.50", 50000), base_url="http://192.168.1.50:8001")
    r = lan_spoof.get("/projects", headers={"X-Forwarded-For": "127.0.0.1"})
    assert r.status_code == 401

    # 本机反向代理转发公网/局域网客户端：按真实客户端判为远程，不能绕过配对
    proxy = TestClient(app, client=("127.0.0.1", 50000), base_url="http://127.0.0.1:8001")
    r = proxy.get("/projects", headers={"X-Forwarded-For": "192.168.1.77"})
    assert r.status_code == 401

    # 本机代理转发真实本机请求则允许
    r = proxy.get("/projects", headers={"X-Forwarded-For": "127.0.0.1"})
    assert r.status_code == 200

    # 高危上传经本机代理转发自局域网时同样拒绝
    r = proxy.post(
        "/custom-adapters/upload",
        headers={"X-Forwarded-For": "192.168.1.77", **_local_and_lan_headers()},
        files={"file": ("a.py", b"x = 1\n", "text/x-python")},
        data={"adapter_id": "proxy_lan"},
    )
    assert r.status_code in (401, 403)

    # 已配对局域网设备经本机代理转发时，也不能获得本机管理权限（403）


def test_api_key_boundary_keeps_local_ui_and_allows_external_api(monkeypatch):
    from core.config import get_config
    from main import app

    cfg = get_config()
    monkeypatch.setattr(cfg, "api_key", "test-api-key-123", raising=False)

    local = TestClient(app, client=("127.0.0.1", 50000), base_url="http://127.0.0.1:8001")
    lan = TestClient(app, client=("192.168.1.50", 50000), base_url="http://192.168.1.50:8001")

    # 本机界面无需 API Key
    assert local.get("/projects").status_code == 200
    # 本机 docs 仍受保护
    assert local.get("/docs").status_code == 401

    # 未配对远程无 Key 拒绝；带正确 Key 可作为外部 API 凭据
    assert lan.get("/projects").status_code == 401
    assert lan.get("/projects", headers={"X-API-Key": "wrong"}).status_code == 401
    assert lan.get("/projects", headers={"X-API-Key": "test-api-key-123"}).status_code == 200
    assert lan.get("/projects", headers={"Authorization": "Bearer test-api-key-123"}).status_code == 200


def test_character_ref_and_project_delete_reject_traversal(tmp_path):
    from api.character_lora import _safe_ref_dir
    from services.project_manager import ProjectManager

    for bad in ("../evil", "..\\evil", "a/b", "a\\b", "..", "", "x" * 81):
        with pytest.raises(HTTPException):
            _safe_ref_dir("proj", bad)
    with pytest.raises(HTTPException):
        _safe_ref_dir("..", "hero")

    proj_dir = tmp_path / "projects"
    proj_dir.mkdir()
    victim = proj_dir / "victim.json"
    victim.write_text('{"id":"victim"}', encoding="utf-8")
    mgr = ProjectManager(projects_dir=str(proj_dir))
    assert mgr.delete_project("..\\victim") is False
    assert mgr.delete_project("..") is False
    assert victim.is_file()


def test_generate_request_rejects_override_and_out_of_range():
    from api.generation import GenerateRequest

    with pytest.raises(ValidationError):
        GenerateRequest(model_id="m", prompt=" ")
    with pytest.raises(ValidationError):
        GenerateRequest(model_id="m", prompt="p", duration=0)
    with pytest.raises(ValidationError):
        GenerateRequest(model_id="m", prompt="p", steps=999)
    with pytest.raises(ValidationError):
        GenerateRequest(model_id="m", prompt="p", extra_params={"prompt": "override"})
    with pytest.raises(ValidationError):
        GenerateRequest(model_id="m", prompt="p", extra_params={"engine": "cloud"})
    with pytest.raises(ValidationError):
        GenerateRequest(model_id="m", prompt="p", extra_params={"bad key!": 1})
    ok = GenerateRequest(model_id="m", prompt="p", extra_params={"mode": "pro", "quality": 1})
    assert ok.extra_params == {"mode": "pro", "quality": 1}


def test_generation_submit_uses_queue_concurrency_limit(monkeypatch):
    import asyncio
    import threading
    import time
    from api import generation as gen
    from utils import task_queue as tq
    from core.config import get_config

    cfg = get_config()
    monkeypatch.setattr(cfg, "max_concurrent_local", 1, raising=False)
    monkeypatch.setattr(cfg, "max_concurrent_cloud", 2, raising=False)
    monkeypatch.setattr(cfg, "max_queue_size", 10, raising=False)
    monkeypatch.setattr(tq, "_queue", None)
    monkeypatch.setattr(tq, "_queue_loop", None)

    state = {"active": 0, "peak": 0}
    lock = threading.Lock()

    class FakeLocalAdapter:
        def generate(self, params):
            with lock:
                state["active"] += 1
                state["peak"] = max(state["peak"], state["active"])
            time.sleep(0.05)
            with lock:
                state["active"] -= 1
            return {"success": True, "job_id": "job-ok", "status": "pending"}

    async def run_two():
        return await asyncio.gather(
            gen._submit_via_task_queue("minimax-h3-local", {}, FakeLocalAdapter(), True),
            gen._submit_via_task_queue("minimax-h3-local", {}, FakeLocalAdapter(), True),
        )

    results = asyncio.run(run_two())
    assert [r["job_id"] for r in results] == ["job-ok", "job-ok"]
    assert state["peak"] == 1
    monkeypatch.setattr(tq, "_queue", None)
    monkeypatch.setattr(tq, "_queue_loop", None)


def test_comfyui_url_rejects_public_and_metadata_targets():
    from api.system import _validate_comfyui_url

    for bad in (
        "file:///etc/passwd",
        "not-a-url",
        "http://169.254.169.254/latest/meta-data",
        "http://8.8.8.8:8188",
        "http://user:pass@127.0.0.1:8188",
    ):
        with pytest.raises(HTTPException):
            _validate_comfyui_url(bad)
    assert _validate_comfyui_url("http://127.0.0.1:8188")
    assert _validate_comfyui_url("http://192.168.1.10:8188")


def test_zip_archive_limits_and_queue_reads_config(monkeypatch):
    from utils.upload_security import validate_zip_archive
    from utils import task_queue as tq
    from core.config import get_config

    buf = BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_STORED) as zf:
        zf.writestr("a.txt", b"a" * 2048)
        zf.writestr("b.txt", b"b" * 2048)
    with zipfile.ZipFile(BytesIO(buf.getvalue())) as zf:
        ok, _ = validate_zip_archive(zf, max_total_uncompressed=1024)
        assert ok is False
        ok, _ = validate_zip_archive(zf, max_total_uncompressed=1024 * 1024, max_files=1)
        assert ok is False
        ok, _ = validate_zip_archive(zf, max_total_uncompressed=1024 * 1024)
        assert ok is True

    cfg = get_config()
    monkeypatch.setattr(cfg, "max_concurrent_local", 2, raising=False)
    monkeypatch.setattr(cfg, "max_concurrent_cloud", 4, raising=False)
    monkeypatch.setattr(cfg, "max_queue_size", 7, raising=False)
    monkeypatch.setattr(tq, "_queue", None)
    q = tq.get_task_queue()
    assert q.max_concurrent_local == 2
    assert q.max_concurrent_cloud == 4
    assert q.max_queue_size == 7
    monkeypatch.setattr(tq, "_queue", None)


def test_logger_unified_and_zip_member_cross_platform(tmp_path):
    from core.logger import get_logger as core_get_logger, PomeloLogger
    from utils.logger import get_logger as utils_get_logger
    from utils.upload_security import is_safe_zip_member, is_safe_filename

    # utils.logger 与 core.logger 共用同一实现与缓存
    assert utils_get_logger is core_get_logger
    assert core_get_logger("test.unified") is core_get_logger("test.unified")

    # 日志目录不可创建时退化为只控制台输出，不抛异常
    blocked = tmp_path / "not_a_dir"
    blocked.write_text("x", encoding="utf-8")
    logger = PomeloLogger(name="test.badlogdir", log_dir=str(blocked), max_file_size=1024)
    logger.info("still works")
    assert logger.logger.handlers

    # ZIP 成员跨平台路径穿越、盘符、UNC 全部拒绝
    assert is_safe_zip_member("ok/file.txt", tmp_path) is True
    for bad in ("../evil.txt", "..\\evil.txt", "/etc/passwd", "C:\\evil.txt", "\\\\server\\share\\a"):
        assert is_safe_zip_member(bad, tmp_path) is False

    # Windows ADS / 冒号文件名不允许
    assert is_safe_filename("a.txt:stream")[0] is False


def test_task_queue_cancel_during_execution_is_not_overwritten():
    import asyncio
    from utils.task_queue import GPUTaskQueue, TaskStatus

    async def scenario():
        queue = GPUTaskQueue(max_concurrent_local=1, max_concurrent_cloud=1, max_queue_size=5)
        started = asyncio.Event()
        release = asyncio.Event()

        async def execute(_params):
            started.set()
            await release.wait()
            return {"success": True}

        await queue.start()
        await queue.submit(
            job_id="cancel-running",
            model_id="cloud-test",
            params={},
            execute_func=execute,
        )
        await asyncio.wait_for(started.wait(), timeout=2)
        assert await queue.cancel_task("cancel-running") is True
        release.set()
        await asyncio.sleep(0.05)
        task = queue.get_task("cancel-running")
        assert task is not None
        assert task.status == TaskStatus.CANCELLED
        assert task.result is None
        await queue.stop()

    asyncio.run(scenario())


def test_pipeline_media_url_and_output_name_hardening():
    from api import pipeline as pl

    # SSRF：内网、回环、云元数据地址全部拒绝，公网 IP 放行
    assert pl._is_public_http_url("http://127.0.0.1:8001/data/a.mp4") is False
    assert pl._is_public_http_url("http://169.254.169.254/latest/meta-data") is False
    assert pl._is_public_http_url("http://192.168.1.10/a.mp4") is False
    assert pl._is_public_http_url("http://8.8.8.8/a.mp4") is True

    # 相对路径穿越拒绝
    with pytest.raises(RuntimeError):
        pl._resolve_local_media("/data/../config.json")

    # 输出文件名只取 basename，不能带目录；非法字符/ADS 拒绝
    assert pl._safe_output_name("../../evil.mp4", "burned") == "evil.mp4"
    assert pl._safe_output_name("", "burned").startswith("burned_")
    with pytest.raises(HTTPException):
        pl._safe_output_name("a:b.mp4", "burned")