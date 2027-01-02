# -*- coding: utf-8 -*-
"""
柚绘 - 中端API服务（重构版）
基于FastAPI，封装ComfyUI API，提供模型抽象层和工作流模板系统
v2.2 - 中间件拆分到core/middleware.py，主入口更简洁
"""

import os
import sys
from fastapi import FastAPI, Request, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

# 添加当前目录到路径
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# 打包版是 windowed（无控制台），sys.stdout/stderr 为 None，
# logging 的 StreamHandler 一写就抛异常，这里先兜个空设备。
if sys.stdout is None:
    sys.stdout = open(os.devnull, "w", encoding="utf-8")
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w", encoding="utf-8")

from utils import (
    handle_exception,
    get_logger,
    get_config,
    get_health_checker,
)

from core.middleware import setup_middleware
from core.version import __version__

# 导入所有API路由
from api import (
    health_router,
    models_router,
    generation_router,
    workflows_router,
    workflow_updates_router,
    video_router,
    websocket_router,
    advanced_router,
    creative_router,
    canvas_router,
    upload_router,
    model_management_router,
    custom_adapters_router,
    ai_assistant_router,
    agnes_router,
    key_pool_router,
    script_intel_router,
    video_compose_router,
    seed_router,
    visual_review_router,
    shot_versions_router,
    character_sheet_router,
    still_router,
    character_memory_router,
    script_splitter_router,
    tts_router,
    pipeline_router,
    kling_router,
    one_click_router,
    prompt_templates_router,
    projects_router,
    character_lora_router,
    prompt_formula_router,
    generic_llm_router,
    comfyui_check_router,
    comfyui_status_router,
    template_check_router,
    system_router,
    sse_router,
    mobile_sync_router,
    mcp_router,
)

# 初始化配置和日志
def _apply_cli_overrides(cfg):
    """打包版由 Tauri 直接拉起，用命令行参数覆盖监听地址。

    frozen 模式下 core/config.py 的 __file__ 指向 PyInstaller 的临时解包目录，
    改 bundle 里的 config.json 不会持久，所以监听地址必须能从命令行传入。
    """
    from core.config import parse_listen_args
    host, port = parse_listen_args()
    if host:
        cfg.host = host
    if port:
        cfg.port = port
    return cfg


config = _apply_cli_overrides(get_config())
logger = get_logger("pomelo-api", config.log_level)

app = FastAPI(
    title="柚绘 API",
    description="AI短剧/漫剧批量生成一体化控制台 - 中端API服务",
    version=__version__,
)

# ==================== 限流配置 ====================
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded

limiter = Limiter(key_func=get_remote_address)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# ==================== 注册中间件 ====================
setup_middleware(app)

# ==================== 全局异常处理 ====================

@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    """全局异常处理"""
    logger.error(f"全局异常: {str(exc)}", exc_info=True)
    return handle_exception(exc)


# ==================== API响应缓存 ====================
from utils.api_cache import APICache, api_cache, cache_response

# ==================== 启动/关闭事件 ====================

def _lan_ipv4_addresses():
    """本机局域网 IPv4（排除回环与自动私有地址）"""
    import socket as _socket
    ips = set()
    try:
        for info in _socket.getaddrinfo(_socket.gethostname(), None, _socket.AF_INET):
            ips.add(info[4][0])
    except Exception:  # noqa: BLE001
        pass
    try:
        _s = _socket.socket(_socket.AF_INET, _socket.SOCK_DGRAM)
        _s.connect(("8.8.8.8", 80))
        ips.add(_s.getsockname()[0])
        _s.close()
    except Exception:  # noqa: BLE001
        pass
    return sorted(ip for ip in ips
                  if not ip.startswith("127.") and not ip.startswith("169.254."))


def _print_lan_access(host: str, port: int) -> None:
    """监听 0.0.0.0 时，打印手机可访问的地址与二维码"""
    if host not in ("0.0.0.0", "::", ""):
        return
    ips = _lan_ipv4_addresses()
    if not ips:
        logger.info("  局域网: 未找到局域网 IP，手机暂时连不上，请检查 WiFi")
        return
    url = f"http://{ips[0]}:{port}"
    logger.info("-" * 60)
    logger.info("  手机访问（需与电脑同一 WiFi）：")
    for ip in ips:
        logger.info(f"    http://{ip}:{port}")
    try:
        import segno
    except ImportError:
        logger.info("  （未装 segno，跳过二维码；地址直接输入即可）")
        logger.info("-" * 60)
        return
    # 打包版是 windowed（无控制台）或 GBK 控制台，terminal() 会抛 UnicodeEncodeError，
    # 而它在 startup 事件里，抛了直接导致整个应用启动失败——这里必须整体兜住。
    try:
        qr_text = segno.make(url, error="m").terminal(compact=True)
    except Exception:  # noqa: BLE001
        qr_text = ""
    if qr_text:
        try:
            logger.info("\n" + qr_text)
        except Exception:  # noqa: BLE001
            pass
    logger.info("-" * 60)


@app.on_event("startup")
async def startup_event():
    """应用启动事件"""
    logger.info("=" * 60)
    logger.info("  柚绘 API 服务启动中...")
    logger.info(f"  版本: v{__version__} (中间件重构版)")
    logger.info("=" * 60)

    # 异步寻找/启动 ComfyUI（不阻塞后端启动）
    def _start_comfyui_async():
        """启动时不再依赖"用户先填对路径"，而是先自己找

        顺序：配置地址 → 本机 python 进程监听端口 → 常见端口 → 安装目录；
        找到目录但没启动就自动拉起（可用 comfyui_auto_start 关掉）。
        """
        try:
            from utils import comfyui_discovery as discovery
            status = discovery.get_status()
            if status.get("online"):
                logger.info(f"✓ ComfyUI 已在线: {status.get('url')}（{status.get('device')}）")
                return
            if not getattr(config, "comfyui_auto_discover", True):
                logger.info("已关闭 ComfyUI 自动发现，跳过（可在设置里打开）")
                return

            logger.info("后台线程：正在自动寻找 ComfyUI…")
            found = discovery.discover(deep=True)
            if found.get("found"):
                logger.info(f"✓ 已自动连接 ComfyUI: {found.get('url')}（耗时 {found.get('elapsed')}s）")
                return
            if found.get("path") and getattr(config, "comfyui_auto_start", True):
                logger.info(f"找到 ComfyUI 目录但没启动，自动拉起: {found['path']}")
                result = discovery.start_comfyui(found["path"])
                if result.get("success"):
                    logger.info(f"✓ {result.get('message')}")
                else:
                    logger.warning(f"⚠ {result.get('message')}")
                return
            logger.warning(f"⚠ 没找到 ComfyUI：{found.get('hint')}")
            logger.warning("本地生成暂不可用；界面上的状态条可以点「自动扫描 / 启动 ComfyUI」")
        except Exception as e:
            logger.error(f"ComfyUI自动连接异常: {e}", exc_info=True)

    import threading
    comfyui_thread = threading.Thread(target=_start_comfyui_async, daemon=True)
    comfyui_thread.start()
    logger.info("ComfyUI 自动寻找已在后台线程开始，不阻塞API服务")

    # 清理上次进程异常退出残留的"进行中"任务，避免前端永久卡在生成中
    try:
        from utils.task_storage import get_task_storage
        stale = get_task_storage().mark_stale_tasks_failed()
        if stale:
            logger.info(f"已清理 {stale} 个上次中断的任务（标记为失败）")
    except Exception as e:  # noqa: BLE001
        logger.warning(f"清理残留任务失败: {e}")

    # 环境自检：FFmpeg 缺失会直接导致合成不可用，启动时就告诉用户
    try:
        from core.diagnostics import check_ffmpeg
        ff = check_ffmpeg(getattr(config, "ffmpeg_path", "") or "ffmpeg")
        if ff["status"] == "ok":
            logger.info(f"✓ {ff['message']} - {ff.get('version', '')}")
        else:
            logger.warning(f"⚠ {ff['message']}（{ff.get('hint', '')}）")
        for w in ff.get("warnings") or []:
            logger.warning(f"⚠ FFmpeg: {w}")
    except Exception as e:  # noqa: BLE001
        logger.warning(f"FFmpeg 自检失败: {e}")

    # 清理上次异常退出留下的半成品与临时列表（超过 24 小时才清）
    try:
        from core.diagnostics import cleanup_stale_temp
        cleanup_stale_temp(24)
    except Exception as e:  # noqa: BLE001
        logger.debug(f"临时文件清理跳过: {e}")

    try:
        from workflow_engine.updater import start_workflow_update_scheduler
        start_workflow_update_scheduler()
    except Exception as e:  # noqa: BLE001
        logger.warning(f"工作流自动更新调度器启动失败: {e}")

    logger.info("=" * 60)
    logger.info(f"  访问地址: http://{config.host}:{config.port}")
    logger.info(f"  API文档: http://{config.host}:{config.port}/docs")
    logger.info(f"  健康检查: http://{config.host}:{config.port}/health")
    _print_lan_access(config.host, config.port)
    logger.info("=" * 60)


@app.on_event("shutdown")
async def shutdown_event():
    """应用关闭事件"""
    logger.info("柚绘 API 服务正在关闭...")
    try:
        from workflow_engine.updater import stop_workflow_update_scheduler
        stop_workflow_update_scheduler()
    except Exception as e:  # noqa: BLE001
        logger.warning(f"工作流自动更新调度器停止失败: {e}")
    logger.info("柚绘 API 服务已关闭")


# ==================== 路由注册 ====================

app.include_router(health_router)
app.include_router(models_router)
app.include_router(generation_router)
app.include_router(workflow_updates_router)
app.include_router(workflows_router)
app.include_router(video_router)
app.include_router(websocket_router)
app.include_router(advanced_router)
app.include_router(creative_router)
app.include_router(canvas_router)
app.include_router(upload_router)
app.include_router(model_management_router)
app.include_router(custom_adapters_router)
app.include_router(ai_assistant_router)
app.include_router(agnes_router)
app.include_router(key_pool_router)
app.include_router(script_intel_router)
app.include_router(video_compose_router)
app.include_router(seed_router)
app.include_router(visual_review_router)
app.include_router(shot_versions_router)
app.include_router(character_sheet_router)
app.include_router(still_router)
app.include_router(character_memory_router)
app.include_router(script_splitter_router)
app.include_router(tts_router)
app.include_router(pipeline_router)
app.include_router(kling_router)
app.include_router(one_click_router)
app.include_router(prompt_templates_router)
app.include_router(projects_router)
app.include_router(character_lora_router)
app.include_router(prompt_formula_router)
app.include_router(generic_llm_router)
app.include_router(comfyui_check_router)
app.include_router(comfyui_status_router)
app.include_router(template_check_router)
app.include_router(system_router)
app.include_router(mobile_sync_router)
app.include_router(mcp_router)
app.include_router(sse_router)


# ==================== 手机访问（局域网地址 + 二维码）====================
# release 版 Tauri 是 windows_subsystem = "windows"，没有控制台，
# 终端里打印的地址和二维码用户根本看不见，所以改成接口给界面用。

def _connect_urls():
    port = config.port
    return [f"http://{ip}:{port}" for ip in _lan_ipv4_addresses()]


def _is_local_request(request: Request) -> bool:
    from utils.security import is_loopback_host, resolve_request_client_ip
    return is_loopback_host(resolve_request_client_ip(request))


@app.get("/connect-info")
async def connect_info(request: Request):
    """手机访问地址：优先局域网 IP，找不到就退回回环地址。

    只有本机（桌面端设置页）才返回带令牌的地址；局域网设备读不到令牌。
    """
    urls = _connect_urls()
    base = urls[0] if urls else f"http://127.0.0.1:{config.port}"
    payload = {
        "host": config.host,
        "port": config.port,
        "lan_enabled": config.host in ("0.0.0.0", "::", ""),
        "url": base,
        "urls": urls,
        "pairing_enabled": True,
    }
    if _is_local_request(request):
        from core.access_token import get_access_token
        token = get_access_token()
        payload["url"] = f"{base}/?t={token}"
        payload["urls"] = [f"{u}/?t={token}" for u in urls]
        payload["token_tail"] = token[-6:]
    return payload


@app.get("/auth/session")
async def auth_session(request: Request, t: str = ""):
    """手机扫码后拿 ?t= 换长期 cookie；本机调用直接通过"""
    from fastapi.responses import JSONResponse
    from core.access_token import COOKIE_NAME, get_access_token, verify_access_token

    if not _is_local_request(request) and not verify_access_token(t):
        return JSONResponse(
            {"success": False, "detail": "配对码无效，请重新扫描电脑上的二维码"},
            status_code=401,
        )
    response = JSONResponse({"success": True})
    response.set_cookie(
        COOKIE_NAME,
        get_access_token(),
        max_age=365 * 24 * 3600,
        path="/",
        samesite="lax",
        httponly=True,
    )
    return response


@app.post("/auth/regenerate")
async def auth_regenerate(request: Request):
    """换新配对码：已配对的手机全部失效，需要重新扫码"""
    from core.access_token import regenerate_access_token

    if not _is_local_request(request):
        raise HTTPException(status_code=403, detail="只允许在电脑本机重新生成配对码")
    token = regenerate_access_token()
    base = (_connect_urls() or [f"http://127.0.0.1:{config.port}"])[0]
    return {"success": True, "url": f"{base}/?t={token}"}


@app.get("/connect-qr")
async def connect_qr(request: Request, url: str = ""):
    """把手机访问地址渲染成 PNG 二维码，界面里 <img> 直接用"""
    from fastapi.responses import Response
    import io

    target = url
    if not target:
        base = (lambda us: us[0] if us else f"http://127.0.0.1:{config.port}")(_connect_urls())
        if _is_local_request(request):
            from core.access_token import get_access_token
            target = f"{base}/?t={get_access_token()}"
        else:
            target = base
    try:
        import segno
    except ImportError:
        raise HTTPException(status_code=503, detail="后端未安装 segno，无法生成二维码")
    buf = io.BytesIO()
    segno.make(target, error="m").save(buf, kind="png", scale=8, border=2)
    return Response(
        content=buf.getvalue(),
        media_type="image/png",
        headers={"Cache-Control": "no-store"},
    )


# ==================== 静态文件挂载（前端页面）====================
if getattr(sys, "frozen", False):
    BASE_DIR = os.path.dirname(sys.executable)
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))


def _resolve_frontend_dist(base_dir: str) -> str:
    """
    前端目录优先找 exe 同级（方便用户替换页面），找不到再找打包进 exe 的副本（_MEIPASS）。
    单文件 exe 没有同级 dist 时全靠 _MEIPASS，否则会出现"服务起来了但页面 404"。
    """
    candidates = [os.path.join(base_dir, "dist")]
    meipass = getattr(sys, "_MEIPASS", "")
    if meipass:
        candidates.append(os.path.join(meipass, "dist"))
    for path in candidates:
        if os.path.isdir(path) and os.path.isfile(os.path.join(path, "index.html")):
            return path
    return candidates[0]


FRONTEND_DIST = _resolve_frontend_dist(BASE_DIR)

# 挂载生成的数据目录（角色参考图等）
DATA_DIR = os.path.join(BASE_DIR, "data")


class SafeStaticFiles(StaticFiles):
    """静态目录服务：只对外提供媒体文件，屏蔽数据库/脚本/配置等敏感文件"""

    BLOCKED_EXTENSIONS = {
        '.db', '.sqlite', '.sqlite3', '.db-journal', '.env',
        '.py', '.pyc', '.pyd', '.log', '.pkl', '.pickle',
        '.bat', '.ps1', '.sh', '.cmd', '.exe', '.dll',
        '.html', '.htm',
    }

    async def get_response(self, path, scope):
        ext = os.path.splitext(path)[1].lower()
        if ext in self.BLOCKED_EXTENSIONS:
            raise HTTPException(status_code=404, detail="Not Found")
        response = await super().get_response(path, scope)
        if ext == '.svg' and getattr(response, 'status_code', 200) == 200:
            # 直接打开 SVG 也不允许执行脚本，避免同源脚本 XSS
            response.headers["Content-Security-Policy"] = "script-src 'none'; object-src 'none'"
        return response


if os.path.exists(DATA_DIR):
    app.mount("/data", SafeStaticFiles(directory=DATA_DIR), name="data")

if os.path.exists(FRONTEND_DIST):
    _assets_dir = os.path.join(FRONTEND_DIST, "assets")
    if os.path.isdir(_assets_dir):
        app.mount("/assets", StaticFiles(directory=_assets_dir), name="assets")

    @app.get("/")
    async def serve_index():
        return FileResponse(os.path.join(FRONTEND_DIST, "index.html"))

    @app.get("/{full_path:path}")
    async def spa_fallback(full_path: str):
        """只服务 dist 里真实存在的文件。

        前端用的是 hash 路由（#/projects），不需要 history 兜底；
        以前这里对任意未知路径都返回 index.html，导致写错的接口路径拿到
        200 HTML，前端 res.json() 抛 "Unexpected token '<'"，把接口 bug 藏起来了。
        """
        from fastapi import HTTPException

        index_file = os.path.join(FRONTEND_DIST, "index.html")
        candidate = os.path.normpath(os.path.join(FRONTEND_DIST, full_path))
        root = os.path.normpath(FRONTEND_DIST)
        if candidate.startswith(root + os.sep) and os.path.isfile(candidate):
            return FileResponse(candidate)
        if os.path.exists(index_file) and full_path in ("", "index.html"):
            return FileResponse(index_file)
        raise HTTPException(status_code=404, detail=f"Not Found: /{full_path}")

    logger.info(f"[静态文件] 已挂载前端页面: {FRONTEND_DIST}")
else:
    logger.warning(f"[静态文件] 前端构建目录不存在: {FRONTEND_DIST}")
    logger.info("[静态文件] 请先运行: cd .. && npm run build")


# ==================== 启动 ====================

if __name__ == "__main__":
    import uvicorn
    logger.info("=" * 60)
    logger.info("  柚绘 API 服务启动中...")
    logger.info(f"  版本: v{__version__} (中间件重构版)")
    logger.info("=" * 60)
    logger.info("  API路由模块: health / models / generation / workflows / video")
    logger.info("               websocket / advanced / creative / upload")
    logger.info("               model_management / custom_adapters / ai_assistant")
    logger.info("=" * 60)
    logger.info(f"  访问地址: http://{config.host}:{config.port}")
    logger.info(f"  API文档: http://{config.host}:{config.port}/docs")
    logger.info(f"  健康检查: http://{config.host}:{config.port}/health")
    logger.info("=" * 60)
    # 关闭 uvicorn 默认访问日志：避免配对 URL 的 ?t=token 被写进日志
    uvicorn.run(app, host=config.host, port=config.port, access_log=False)

