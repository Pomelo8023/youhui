# -*- coding: utf-8 -*-
"""第二轮安全复查回归：DNS 重绑定、Host/Origin 校验、Sec-Fetch-Site、路径穿越、诊断接口加固"""
import json
import sys
import zipfile
from io import BytesIO
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


@pytest.fixture
def isolated_app(tmp_path, monkeypatch):
    """隔离令牌配置与自定义适配器目录，绝不触碰真实 config.json"""
    import core.access_token as at
    from main import app

    cfg = tmp_path / "config.json"
    cfg.write_text(json.dumps({"access_token": "round2_test_token_0123456789abcdef"}), encoding="utf-8")
    monkeypatch.setattr(at, "config_path", lambda: cfg)
    monkeypatch.setattr(at, "_cached_token", None)
    monkeypatch.setattr(at, "_cached_mtime", None)

    import api.custom_adapters as ca_mod
    ca_dir = tmp_path / "custom_adapters"
    ca_dir.mkdir()
    monkeypatch.setattr(ca_mod, "CUSTOM_ADAPTERS_DIR", ca_dir)
    return app


TOKEN_HDR = {"X-Youhui-Token": "round2_test_token_0123456789abcdef"}
LOCAL_ADMIN_HDR = {"X-Youhui-Admin-Confirm": "1"}


def test_host_header_blocks_dns_rebinding_and_protects_rce(isolated_app):
    reb = TestClient(isolated_app, client=("127.0.0.1", 50000), base_url="http://evil-rebind.example:8001")
    assert reb.get("/connect-info").status_code == 403
    assert reb.get("/system/mcp-info").status_code == 403
    # 即使带白名单/伪造 Origin 且 Host 为陌生域名也一律拦截，到不了上传与执行代码
    r = reb.post(
        "/custom-adapters/upload",
        headers={"Origin": "http://evil-rebind.example:8001"},
        content=b"",
    )
    assert r.status_code == 403

    # WebSocket 同样拒绝陌生 Host
    with pytest.raises(WebSocketDisconnect) as exc:
        with reb.websocket_connect("/ws", headers={"Origin": "http://evil-rebind.example:8001"}):
            pass
    assert exc.value.code == 1008

    # 正常本机 Host 不受影响
    normal = TestClient(isolated_app, client=("127.0.0.1", 50000), base_url="http://127.0.0.1:8001")
    r_ok = normal.get("/connect-info")
    assert r_ok.status_code == 200 and "round2_test_token_0123456789abcdef" in r_ok.json()["url"]


def test_origin_policy_only_allows_ip_or_localhost_same_origin():
    from utils.security import is_allowed_host_header, is_origin_allowed

    assert is_origin_allowed("http://evil-rebind.example:8001", "evil-rebind.example:8001") is False
    assert is_origin_allowed("http://192.168.1.9:8001", "192.168.1.9:8001") is True
    assert is_origin_allowed("tauri://localhost", "127.0.0.1:8001") is True
    assert is_origin_allowed("https://evil.example", "127.0.0.1:8001") is False

    assert is_allowed_host_header("127.0.0.1:8001") is True
    assert is_allowed_host_header("localhost:8001") is True
    assert is_allowed_host_header("192.168.1.9:8001") is True
    assert is_allowed_host_header("[::1]:8001") is True
    assert is_allowed_host_header("127.0.0.1.nip.io:8001") is False
    assert is_allowed_host_header("evil.example:8001") is False


def test_sec_fetch_site_blocks_cross_site_subresources_but_allows_navigation(isolated_app):
    local = TestClient(isolated_app, client=("127.0.0.1", 50000))

    # 恶意网页 <img src="..."> 跨站子资源 GET 被拦截
    r_img = local.get(
        "/system/ffmpeg/check",
        params={"path": "ffmpeg"},
        headers={"Sec-Fetch-Site": "cross-site", "Sec-Fetch-Dest": "image", "Sec-Fetch-Mode": "no-cors"},
    )
    assert r_img.status_code == 403

    # 用户从外部链接点开页面（document 导航）放行
    r_nav = local.get(
        "/connect-info",
        headers={"Sec-Fetch-Site": "cross-site", "Sec-Fetch-Dest": "document", "Sec-Fetch-Mode": "navigate"},
    )
    assert r_nav.status_code == 200

    # 无 Origin 但浏览器标记 cross-site 的 POST 被拦截
    r_post = local.post(
        "/custom-adapters/upload",
        headers={"Sec-Fetch-Site": "cross-site", "Sec-Fetch-Dest": "empty"},
        content=b"",
    )
    assert r_post.status_code == 403

    # Tauri 壳白名单 Origin（自定义 scheme 可能带 cross-site Fetch Metadata）正常放行
    r_tauri = local.post(
        "/custom-adapters/upload",
        headers={"Origin": "http://tauri.localhost", "Sec-Fetch-Site": "cross-site", **LOCAL_ADMIN_HDR},
        content=b"",
    )
    assert r_tauri.status_code != 403  # 无 multipart body 返回 422，说明通过 CSRF 与 Host 闸门


def test_lan_static_extension_bypass_closed(isolated_app):
    lan = TestClient(isolated_app, client=("192.168.1.50", 50000))
    # /data 下 .png 不再免令牌
    assert lan.get("/data/private_image.png").status_code == 401
    # 前端资源与公开入口仍可访问（CI 未构建前端产物时跳过静态文件断言）
    if (BACKEND_DIR / "dist" / "logo.svg").is_file():
        assert lan.get("/logo.svg").status_code == 200
    assert lan.get("/assets/nonexistent_index.js").status_code != 401
    # 已配对手机（带令牌）访问 /data 文件能通过闸门（不存在的文件返回 404 而非 401）
    assert lan.get("/data/private_image.png", headers=TOKEN_HDR).status_code == 404


def test_custom_adapter_traversal_delete_and_read_rejected(isolated_app, tmp_path, monkeypatch):
    import api.custom_adapters as ca_mod
    # ca_mod.CUSTOM_ADAPTERS_DIR 由 fixture 隔离在 tmp_path/custom_adapters
    ca_dir = tmp_path / "custom_adapters"
    victim = tmp_path / "victim_dir"
    victim.mkdir()
    keep = victim / "important.txt"
    keep.write_text("keep me", encoding="utf-8")

    lan = TestClient(isolated_app, client=("192.168.1.50", 50000))
    admin = TestClient(isolated_app, client=("127.0.0.1", 50000), base_url="http://127.0.0.1:8001")

    # 已配对局域网设备也不能上传/删除适配器（仅本机确认可管理）
    body = (
        b'--b1\r\nContent-Disposition: form-data; name="adapter_id"\r\n\r\nvalid_adapter_1\r\n'
        b'--b1\r\nContent-Disposition: form-data; name="file"; filename="adapter.py"\r\n'
        b'Content-Type: text/x-python\r\n\r\nx = 1\n\r\n--b1--\r\n'
    )
    r_lan_up = lan.post(
        "/custom-adapters/upload",
        headers={**TOKEN_HDR, "Content-Type": "multipart/form-data; boundary=b1"},
        content=body,
    )
    assert r_lan_up.status_code == 403
    assert not (ca_dir / "valid_adapter_1").exists()

    # 本机缺少显式确认头同样拒绝
    r_local_no_confirm = admin.post(
        "/custom-adapters/upload",
        headers={"Content-Type": "multipart/form-data; boundary=b1"},
        content=body,
    )
    assert r_local_no_confirm.status_code == 403

    # 路径穿越删除：本机管理员也必须在目录内有界，不能越界
    for raw in [
        "/custom-adapters/..%5cvictim_dir",
        "/custom-adapters/%2e%2e",
        "/custom-adapters/%2e",
        "/custom-adapters/..%252f..",
    ]:
        r_lan = lan.request("DELETE", raw, headers=TOKEN_HDR)
        assert r_lan.status_code in (400, 403, 404, 405), f"{raw} -> {r_lan.status_code}"
        r_admin = admin.request("DELETE", raw, headers=LOCAL_ADMIN_HDR)
        assert r_admin.status_code in (400, 404, 405), f"{raw} -> {r_admin.status_code}"
        assert keep.read_text(encoding="utf-8") == "keep me"

    assert lan.get("/custom-adapters/..%5cvictim_dir/config", headers=TOKEN_HDR).status_code == 400

    # 合法适配器：仅本机确认后上传/删除正常（只做语法检查，不执行上传代码）
    r_up = admin.post(
        "/custom-adapters/upload",
        headers={**LOCAL_ADMIN_HDR, "Content-Type": "multipart/form-data; boundary=b1"},
        content=body,
    )
    assert r_up.status_code == 200
    assert (ca_dir / "valid_adapter_1" / "adapter.py").is_file()
    assert lan.request("DELETE", "/custom-adapters/valid_adapter_1", headers=TOKEN_HDR).status_code == 403
    assert admin.request("DELETE", "/custom-adapters/valid_adapter_1", headers=LOCAL_ADMIN_HDR).status_code == 200
    assert not (ca_dir / "valid_adapter_1").exists()

    # Zip Slip 成员被拦截（本机确认后才进入解压校验）
    buf = BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("..\\escaped.py", "x=1")
        zf.writestr("adapter.py", "x=1")
    buf.seek(0)
    r_zip = admin.post(
        "/custom-adapters/upload",
        files={"file": ("adapter.zip", buf.getvalue(), "application/zip")},
        data={"adapter_id": "zip_test"},
        headers=LOCAL_ADMIN_HDR,
    )
    assert r_zip.status_code == 400


def _multipart(filename: str, content: bytes) -> tuple[bytes, str]:
    boundary = "----SecRound2Boundary"
    body = (
        f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{filename}"\r\n'
        f"Content-Type: application/json\r\n\r\n"
    ).encode("utf-8") + content + f"\r\n--{boundary}--\r\n".encode("utf-8")
    return body, f"multipart/form-data; boundary={boundary}"


def test_model_management_upload_workflow_traversal_blocked(isolated_app, tmp_path, monkeypatch):
    import api.model_management as mm_mod

    tpl_dir = tmp_path / "templates"
    tpl_dir.mkdir()
    monkeypatch.setattr(mm_mod, "WORKFLOW_TEMPLATE_DIR", str(tpl_dir))

    class _FakeStore:
        def get_model(self, _id):
            return None

    monkeypatch.setattr(mm_mod, "model_config_store", _FakeStore())

    lan = TestClient(isolated_app, client=("192.168.1.50", 50000))
    for fname in ["..\\..\\escaped.json", "../escaped.json", "sub/evil.json"]:
        body, ctype = _multipart(fname, b'{"pwn":1}')
        r = lan.post("/model-management/upload-workflow/valid_model", content=body, headers={**TOKEN_HDR, "Content-Type": ctype})
        assert r.status_code == 400, f"{fname} -> {r.status_code}"
    assert not list(tmp_path.glob("**/escaped.json"))

    # model_id 路径穿越同样拦截
    body, ctype = _multipart("ok.json", b'{"ok":1}')
    r_mid = lan.post("/model-management/upload-workflow/..%5c..%5cevil", content=body, headers={**TOKEN_HDR, "Content-Type": ctype})
    assert r_mid.status_code == 400
    assert lan.get("/model-management/workflows/..%5c..%5cfoo", headers=TOKEN_HDR).status_code == 400

    # 合法带点名 model_id（如 sd3.5）与中文文件名可用
    body, ctype = _multipart("工作流.json", b'{"nodes":[]}')
    r_ok = lan.post("/model-management/upload-workflow/sd3.5", content=body, headers={**TOKEN_HDR, "Content-Type": ctype})
    assert r_ok.status_code == 200
    assert (tpl_dir / "sd3.5" / "工作流.json").is_file()


def test_diagnostics_endpoints_reject_dangerous_inputs(isolated_app, monkeypatch):
    from core import diagnostics
    monkeypatch.setattr(diagnostics, "check_ffmpeg", lambda p: {"status": "ok", "path": p})
    monkeypatch.setattr(diagnostics, "check_comfyui", lambda u, timeout=3.0: {"status": "ok", "url": u})

    local = TestClient(isolated_app, client=("127.0.0.1", 50000))
    assert local.get("/system/ffmpeg/check", params={"path": "C:/Windows/System32/calc.exe"}).status_code == 400
    assert local.get("/system/ffmpeg/check", params={"path": "powershell.exe"}).status_code == 400
    from core.config import get_config
    monkeypatch.setattr(get_config(), "ffmpeg_path", "D:/tools/ffmpeg.exe", raising=False)
    assert local.get("/system/ffmpeg/check", params={"path": "E:/other/ffmpeg.exe"}).status_code == 400
    r_ff = local.get("/system/ffmpeg/check", params={"path": "D:/tools/ffmpeg.exe"})
    assert r_ff.status_code == 200 and r_ff.json()["data"]["path"] == "D:/tools/ffmpeg.exe"

    assert local.get("/system/comfyui/check", params={"url": "file:///C:/Windows"}).status_code == 400
    assert local.get("/system/comfyui/check", params={"url": "not-a-url"}).status_code == 400
    assert local.get("/system/comfyui/check", params={"url": "http://127.0.0.1:8188"}).status_code == 200


def test_export_zip_name_sanitized(tmp_path):
    from services import project_manager as pm_mod
    exporter_cls = getattr(pm_mod, "BatchExporter")
    exp = object.__new__(exporter_cls)
    out_dir = tmp_path / "out"
    out_dir.mkdir()
    exp.output_dir = str(out_dir)
    res = exp.export_videos_batch([], output_name="../../evil_export")
    assert res is not None
    assert Path(res).resolve().parent == out_dir.resolve()
    assert not (tmp_path / "evil_export_").exists()
