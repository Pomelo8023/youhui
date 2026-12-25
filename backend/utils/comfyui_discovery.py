# -*- coding: utf-8 -*-
"""ComfyUI 自动发现 / 状态 / 启动

以前靠"地址写死 + 猜几个目录"，用户换个安装位置就永远连不上。这里改成四路自动找：

1. 配置里记着的地址（上次成功过就直接用，最快）
2. 本机监听端口：看 netstat 里 python 进程占了哪些口，逐个探 /system_stats
3. 默认端口：8188/8189/8180-8200/8000/8888（防止进程不是 python 名字、或换了解释器）
4. 安装目录：按盘符扫 ComfyUI 目录，读里面的启动 bat 把端口和输出目录一起带出来

判活的唯一标准是 /system_stats 返回带 system 或 devices 的 JSON —— 不是"端口能连上"，
否则端口被别的服务占了也会误判成 ComfyUI。

找到以后写回 config.json，下次启动直接命中，不用再扫。
"""

import json
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse

import requests

from core.config import get_config, save_config
from core.runtime_paths import writable_dir
from utils.logger import get_logger

logger = get_logger("comfyui-discovery")

IS_WINDOWS = sys.platform == "win32"

# 默认候选端口：8188 是 ComfyUI 默认，其余是常见改口习惯
DEFAULT_PORTS = [8188, 8189, 8180, 8181, 8182, 8183, 8184, 8185, 8186, 8187,
                 8190, 8191, 8192, 8000, 8888, 7860]

_STATE_LOCK = threading.Lock()
_START_STATE: Dict[str, Any] = {"starting": False, "since": 0.0, "pid": None, "message": ""}
_PROCESS = None  # 只记录由柚绘拉起来的 ComfyUI 进程
_BACKEND_CACHE: Dict[str, str] = {}


# ==================== 状态落盘 ====================

def _state_file() -> Path:
    return writable_dir("data") / "comfyui_discovery.json"


def load_memory() -> Dict[str, Any]:
    """读上次发现的结果（url / path / port）"""
    try:
        path = _state_file()
        if path.is_file():
            return json.loads(path.read_text(encoding="utf-8"))
    except Exception as e:  # noqa: BLE001
        logger.debug(f"[discovery] 读取记忆失败: {e}")
    return {}


def save_memory(**kwargs: Any) -> None:
    try:
        data = load_memory()
        data.update({k: v for k, v in kwargs.items() if v})
        data["updated_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
        path = _state_file()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception as e:  # noqa: BLE001
        logger.debug(f"[discovery] 写入记忆失败: {e}")


# ==================== 探活 ====================

def normalize_url(url: str) -> str:
    """把 127.0.0.1:8188 / localhost:8188/ 统一成 http://host:port"""
    url = (url or "").strip().rstrip("/")
    if not url:
        return ""
    if not url.startswith(("http://", "https://")):
        url = "http://" + url
    return url


def probe(url: str, timeout: float = 2.0) -> Optional[Dict[str, Any]]:
    """探一个地址是不是真的 ComfyUI；是就返回系统信息，不是返回 None"""
    base = normalize_url(url)
    if not base:
        return None
    try:
        resp = requests.get(f"{base}/system_stats", timeout=timeout)
        if resp.status_code != 200:
            return None
        data = resp.json()
        if not isinstance(data, dict) or not ("system" in data or "devices" in data):
            return None
        system = data.get("system") or {}
        devices = data.get("devices") or []
        device = next((d for d in devices if isinstance(d, dict)), {}) or {}
        return {
            "url": base,
            "version": system.get("comfyui_version") or system.get("version") or "unknown",
            "os": system.get("os"),
            "device_name": device.get("name"),
            "vram_total_mb": round((device.get("vram_total") or 0) / (1024 * 1024)) or None,
            "vram_free_mb": round((device.get("vram_free") or 0) / (1024 * 1024)) or None,
        }
    except Exception:  # noqa: BLE001
        return None


def _queue_state(base: str, timeout: float = 2.0) -> Dict[str, Any]:
    try:
        resp = requests.get(f"{base}/queue", timeout=timeout)
        if resp.status_code == 200:
            data = resp.json() or {}
            return {
                "running": len(data.get("queue_running") or []),
                "pending": len(data.get("queue_pending") or []),
            }
    except Exception:  # noqa: BLE001
        pass
    return {}


# ==================== 端口线索 ====================

def _run(cmd: List[str], timeout: float = 8.0) -> str:
    """跑个系统命令，出错就当空结果（发现流程不该因为某一条线索失败而中断）"""
    try:
        flags = 0
        if IS_WINDOWS:
            flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        out = subprocess.run(cmd, capture_output=True, timeout=timeout, creationflags=flags)
        raw = out.stdout or b""
        for enc in ("utf-8", "gbk", "latin-1"):
            try:
                return raw.decode(enc)
            except UnicodeDecodeError:
                continue
        return raw.decode("utf-8", "ignore")
    except Exception:  # noqa: BLE001
        return ""


def _python_listening_ports() -> List[int]:
    """列出 python / pythonw 进程正在监听的端口

    ComfyUI 便携版就是 python_embeded\\python.exe，所以这条线索最准，
    连用户把端口改成 8288 也能抓到。
    """
    if not IS_WINDOWS:
        return []
    text = _run(["netstat", "-ano", "-p", "TCP"], timeout=10)
    listening: Dict[int, List[int]] = {}
    for line in text.splitlines():
        parts = line.split()
        if len(parts) < 5 or parts[0].upper() != "TCP":
            continue
        if "LISTEN" not in parts[3].upper():
            continue
        local, pid_text = parts[1], parts[4]
        port = local.rsplit(":", 1)[-1]
        if not port.isdigit() or not pid_text.isdigit():
            continue
        listening.setdefault(int(pid_text), []).append(int(port))

    if not listening:
        return []

    tasklist = _run(["tasklist", "/FO", "CSV", "/NH"], timeout=10)
    python_pids = set()
    for line in tasklist.splitlines():
        cols = [c.strip('"') for c in line.split('","')]
        if len(cols) < 2:
            continue
        name = cols[0].strip('"').lower()
        pid = cols[1].strip('"')
        if name in ("python.exe", "pythonw.exe", "comfyui.exe") and pid.isdigit():
            python_pids.add(int(pid))

    ports = [port for pid, plist in listening.items() if pid in python_pids for port in plist]
    return sorted(set(ports))


def _ports_from_bats(directory: Path) -> Tuple[List[int], Optional[str]]:
    """从启动 bat 里抠 --port 和 --output-directory"""
    ports: List[int] = []
    output_dir = None
    try:
        for bat in list(directory.glob("*.bat"))[:8]:
            try:
                text = bat.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            for m in re.finditer(r"--port[ =](\d{2,5})", text):
                ports.append(int(m.group(1)))
            m = re.search(r"--output-directory[ =]\"?([^\"\r\n]+)\"?", text)
            if m and not output_dir:
                output_dir = m.group(1).strip()
    except Exception:  # noqa: BLE001
        pass
    return ports, output_dir


# ==================== 安装目录线索 ====================

def _candidate_roots() -> List[Path]:
    roots: List[Path] = []
    home = Path.home()
    for p in (home / "Downloads", home / "Desktop", home / "Documents",
              Path("C:/AI"), Path("C:/ComfyUI"), Path("D:/AI"), Path("D:/ComfyUI")):
        if p.is_dir():
            roots.append(p)
    if IS_WINDOWS:
        for drive in "CDEFG":
            d = Path(f"{drive}:/")
            if d.is_dir():
                roots.append(d)
    else:
        for p in (Path("/opt"), Path("/usr/local"), home):
            if p.is_dir():
                roots.append(p)
    return roots


def _looks_like_comfyui(path: Path) -> Optional[Path]:
    """判断一个目录是不是 ComfyUI 根（main.py 所在目录）"""
    try:
        if (path / "main.py").is_file() and (path / "comfy").is_dir():
            return path
        inner = path / "ComfyUI"
        if (inner / "main.py").is_file():
            return inner
    except OSError:
        pass
    return None


def find_install_dir(budget: float = 12.0) -> Optional[Path]:
    """在常见位置按广度优先找 ComfyUI 目录，超出时间预算就放弃

    只往下走 3 层，且不进入 node_modules / .git / models 这类大目录，
    否则扫一个盘要几分钟。
    """
    skip = {"node_modules", ".git", "__pycache__", "models", "python_env",
            "site-packages", "windows", "program files", "program files (x86)",
            "$recycle.bin", "system volume information", "appdata"}
    started = time.time()
    queue: List[Tuple[Path, int]] = [(r, 0) for r in _candidate_roots()]
    seen = 0
    while queue:
        if time.time() - started > budget:
            logger.info("[discovery] 目录扫描超时，放弃（可能装在非常规位置）")
            return None
        current, depth = queue.pop(0)
        seen += 1
        try:
            for child in current.iterdir():
                if not child.is_dir():
                    continue
                name = child.name.lower()
                if name in skip or name.startswith("."):
                    continue
                if "comfyui" in name:
                    hit = _looks_like_comfyui(child)
                    if hit:
                        logger.info(f"[discovery] 目录扫描命中: {hit}")
                        return hit
                    if depth < 2:
                        queue.append((child, depth + 1))
                elif depth < 3:
                    queue.append((child, depth + 1))
        except (PermissionError, OSError):
            continue
        if seen > 5000:  # 兜底，别把磁盘拖死
            break
    return None


# ==================== 主流程 ====================

def _first_hit(candidates: List[str], timeout: float = 1.5) -> Optional[Dict[str, Any]]:
    """并发探所有候选地址，按候选顺序取第一个真 ComfyUI

    串行探 17 个端口要二十多秒（每个超时都等满），并发只要一个超时。
    """
    from concurrent.futures import ThreadPoolExecutor

    if not candidates:
        return None
    workers = min(16, len(candidates))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(lambda u: probe(u, timeout=timeout), candidates))
    for info in results:  # map 保序，所以先命中高可信度的
        if info:
            return info
    return None

def discover(deep: bool = True, timeout: float = 1.5) -> Dict[str, Any]:
    """按可信度从高到低找 ComfyUI，找到就写回配置

    返回 {found, url, path, version, device, tried, elapsed, hint}
    """
    started = time.time()
    cfg = get_config()
    memory = load_memory()

    tried: List[str] = []
    candidates: List[str] = []

    def add(url: str) -> None:
        url = normalize_url(url)
        if url and url not in candidates:
            candidates.append(url)

    # 1) 配置 + 上次成功的地址（命中就立刻返回，连 netstat 都不用跑）
    add(getattr(cfg, "comfyui_url", "") or "")
    add(memory.get("url", ""))
    add(f"http://127.0.0.1:{getattr(cfg, 'comfyui_port', 8188) or 8188}")

    for url in (getattr(cfg, "comfyui_url", "") or "", memory.get("url", "")):
        url = normalize_url(url)
        if not url:
            continue
        tried.append(url)
        info = probe(url, timeout=timeout)
        if info:
            _remember(info, path=memory.get("path"))
            return {
                "found": True, "url": info["url"], "path": memory.get("path"),
                "version": info["version"], "device": info.get("device_name"),
                "vram_total_mb": info.get("vram_total_mb"),
                "vram_free_mb": info.get("vram_free_mb"),
                "tried": tried, "elapsed": round(time.time() - started, 1),
                "hint": "已自动连接 ComfyUI",
            }

    # 2) 本机 python 进程监听端口（最准）
    own_port = int(getattr(cfg, "port", 0) or 0)
    for port in _python_listening_ports():
        if port == own_port:
            continue  # 那是柚绘自己，别自探自
        add(f"http://127.0.0.1:{port}")

    # 3) 默认端口
    for port in DEFAULT_PORTS:
        add(f"http://127.0.0.1:{port}")

    tried.extend(u for u in candidates if u not in tried)
    hit = _first_hit(candidates, timeout=timeout)
    if hit:
        info = hit
        _remember(info, path=memory.get("path"))
        return {
            "found": True, "url": info["url"], "path": memory.get("path"),
            "version": info["version"], "device": info.get("device_name"),
            "vram_total_mb": info.get("vram_total_mb"),
            "vram_free_mb": info.get("vram_free_mb"),
            "tried": tried, "elapsed": round(time.time() - started, 1),
            "hint": "已自动连接 ComfyUI",
        }

    # 4) 安装目录（慢线索，放最后；找到目录但没启动，也算"找到了")
    install_dir = Path(memory["path"]) if memory.get("path") and Path(memory["path"]).is_dir() else None
    if install_dir is None and deep:
        install_dir = find_install_dir()

    if install_dir:
        extra_ports, _out = _ports_from_bats(install_dir.parent if install_dir.name == "ComfyUI" else install_dir)
        for port in extra_ports:
            url = f"http://127.0.0.1:{port}"
            if url in candidates:
                continue
            tried.append(url)
            info = probe(url, timeout=timeout)
            if info:
                _remember(info, path=str(install_dir))
                return {
                    "found": True, "url": info["url"], "path": str(install_dir),
                    "version": info["version"], "device": info.get("device_name"),
                    "vram_total_mb": info.get("vram_total_mb"),
                    "vram_free_mb": info.get("vram_free_mb"),
                    "tried": tried, "elapsed": round(time.time() - started, 1),
                    "hint": "已自动连接 ComfyUI",
                }
        save_memory(path=str(install_dir))
        return {
            "found": False, "url": "", "path": str(install_dir),
            "tried": tried, "elapsed": round(time.time() - started, 1),
            "can_start": True,
            "hint": "找到了 ComfyUI 安装目录，但服务没启动，可以一键启动",
        }

    return {
        "found": False, "url": "", "path": None,
        "tried": tried, "elapsed": round(time.time() - started, 1),
        "can_start": False,
        "hint": "请确认已安装 ComfyUI，或在设置里手动填地址/目录",
    }


def _remember(info: Dict[str, Any], path: Optional[str] = None) -> None:
    """把验证通过的地址写回配置，下次启动直接命中"""
    try:
        cfg = get_config()
        changed = False
        if getattr(cfg, "comfyui_url", "") != info["url"]:
            cfg.comfyui_url = info["url"]
            changed = True
        port = urlparse(info["url"]).port
        if port and getattr(cfg, "comfyui_port", None) != port:
            cfg.comfyui_port = port
            changed = True
        if path and getattr(cfg, "comfyui_path", "") != path:
            cfg.comfyui_path = path
            changed = True
        if changed:
            save_config(cfg)
            logger.info(f"[discovery] 已把 ComfyUI 地址写入配置: {info['url']}")
    except Exception as e:  # noqa: BLE001
        logger.debug(f"[discovery] 写回配置失败: {e}")
    save_memory(url=info["url"], version=info.get("version"), path=path)


# ==================== 启动 ====================

def _install_root(path: str) -> Optional[Path]:
    """把 install_dir 归一成便携版根目录（含 python_embeded 的那层）"""
    if not path:
        return None
    p = Path(path)
    if not p.is_dir():
        return None
    if (p / "python_embeded" / "python.exe").is_file():
        return p
    if p.name == "ComfyUI" and (p.parent / "python_embeded" / "python.exe").is_file():
        return p.parent
    return p


def _torch_backend(python_exe: Path) -> str:
    """探测 ComfyUI 的 torch 是否有可用 GPU（CUDA/ROCm），无 GPU 时走 CPU 模式"""
    key = str(python_exe)
    cached = _BACKEND_CACHE.get(key)
    if cached:
        return cached
    backend = "gpu"
    try:
        proc = subprocess.run(
            [str(python_exe), "-s", "-c",
             "import torch; print('gpu' if torch.cuda.is_available() else 'cpu')"],
            capture_output=True, text=True, timeout=30,
        )
        for line in reversed((proc.stdout or "").strip().splitlines()):
            line = line.strip()
            if line in ("gpu", "cpu"):
                backend = line
                break
    except Exception as e:  # noqa: BLE001
        logger.debug(f"[discovery] 探测 torch 后端失败，按 GPU 处理: {e}")
    _BACKEND_CACHE[key] = backend
    return backend


def _build_launch(install: Path) -> Optional[Dict[str, Any]]:
    """组装启动命令：优先直接跑 python（能精确控制端口和输出目录），退而用 bat"""
    cfg = get_config()
    port = int(getattr(cfg, "comfyui_port", 8188) or 8188)
    output_dir = str(Path(getattr(cfg, "output_dir", "output")).resolve())
    main_py = install / "ComfyUI" / "main.py" if (install / "ComfyUI" / "main.py").is_file() else install / "main.py"
    if not main_py.is_file():
        return None

    python_exe = install / "python_embeded" / "python.exe"
    if not python_exe.is_file():
        python_exe = Path(sys.executable)

    backend = _torch_backend(python_exe)
    args = [str(python_exe), "-s", str(main_py),
            "--cache-classic", "--disable-auto-launch",
            "--port", str(port),
            "--output-directory", output_dir]
    if backend == "gpu":
        args.extend(["--windows-standalone-build", "--force-fp16"])
    else:
        # 无 NVIDIA/ROCm GPU 的机器必须走 CPU，否则 ComfyUI 会尝试 fp16 GPU 路径并报错
        args.append("--cpu")
        logger.info("[discovery] 未检测到可用 GPU，ComfyUI 将以 CPU 模式启动")

    env = os.environ.copy()
    comfy_dir = str(main_py.parent)
    old_pp = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = comfy_dir + (os.pathsep + old_pp if old_pp else "")
    return {"cmd": args, "cwd": str(install), "port": port, "output_dir": output_dir, "env": env}


def start_comfyui(install_path: str = "") -> Dict[str, Any]:
    """启动 ComfyUI 并等它就绪

    关键点：启动时就把 --output-directory 指到柚绘自己的 output，
    这样 ComfyUI 写文件的位置和柚绘找文件的位置永远是同一个，
    不会再出现"ComfyUI 生成了但柚绘说产物不存在"。
    """
    global _PROCESS

    ok = probe(getattr(get_config(), "comfyui_url", ""))
    if ok:
        return {"success": True, "message": "ComfyUI 已经在运行", "url": ok["url"]}

    memory = load_memory()
    install = _install_root(install_path or getattr(get_config(), "comfyui_path", "") or memory.get("path", ""))
    if install is None:
        found = find_install_dir()
        install = _install_root(str(found)) if found else None
    if install is None:
        return {"success": False, "message": "没找到 ComfyUI 安装目录，请手动选择目录或在设置里填地址"}

    launch = _build_launch(install)
    if not launch:
        return {"success": False, "message": f"目录里没有 main.py，不像 ComfyUI：{install}"}

    try:
        log_dir = Path(getattr(get_config(), "log_dir", "logs"))
        log_dir.mkdir(parents=True, exist_ok=True)
        log_file = open(log_dir / "comfyui_launch.log", "ab")
        flags = 0
        if IS_WINDOWS:
            flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        _PROCESS = subprocess.Popen(
            launch["cmd"], cwd=launch["cwd"], env=launch.get("env"),
            stdout=log_file, stderr=subprocess.STDOUT,
            creationflags=flags,
        )
        logger.info(f"[discovery] 已启动 ComfyUI，PID={_PROCESS.pid}, 端口={launch['port']}")
    except Exception as e:  # noqa: BLE001
        logger.error(f"[discovery] 启动 ComfyUI 失败: {e}")
        return {"success": False, "message": f"启动失败：{e}"}

    with _STATE_LOCK:
        _START_STATE.update({"starting": True, "since": time.time(),
                             "pid": _PROCESS.pid, "message": "正在启动 ComfyUI…"})

    # 便携版加载节点要几十秒，给 180 秒；期间 /status 会返回"启动中"
    deadline = time.time() + 180
    url = f"http://127.0.0.1:{launch['port']}"
    while time.time() < deadline:
        info = probe(url, timeout=2)
        if info:
            _remember(info, path=str(install))
            with _STATE_LOCK:
                _START_STATE.update({"starting": False, "message": ""})
            elapsed = round(time.time() - (_START_STATE.get("since") or time.time()), 1)
            return {"success": True, "url": info["url"], "elapsed": elapsed,
                    "message": f"ComfyUI 启动成功（{elapsed} 秒）"}
        if _PROCESS.poll() is not None:
            with _STATE_LOCK:
                _START_STATE.update({"starting": False, "message": "启动进程已退出"})
            return {"success": False, "message": "ComfyUI 进程已退出，多半是模型/节点报错，请看 logs/comfyui_launch.log"}
        time.sleep(2)

    with _STATE_LOCK:
        _START_STATE.update({"starting": False, "message": "启动超时"})
    return {"success": False, "message": "ComfyUI 启动超时（180 秒），请看 logs/comfyui_launch.log"}


def start_in_background(install_path: str = "") -> None:
    """给启动钩子用：不阻塞后端启动"""
    def _run_start() -> None:
        try:
            result = start_comfyui(install_path)
            logger.info(f"[discovery] 后台启动结果: {result.get('message')}")
        except Exception as e:  # noqa: BLE001
            logger.error(f"[discovery] 后台启动异常: {e}")

    threading.Thread(target=_run_start, daemon=True).start()


# ==================== 对外状态 ====================

def get_status() -> Dict[str, Any]:
    """给前端用的统一状态

    state 三态（+ 启动中）：
      online   已连通
      starting 正在启动/正在寻找，前端应继续轮询而不是报错
      offline  找到了目录但没启动，可一键启动
      missing  没找到安装，需要用户选目录
    """
    cfg = get_config()
    memory = load_memory()
    configured = normalize_url(getattr(cfg, "comfyui_url", "") or "")

    info = probe(configured, timeout=2) if configured else None
    # 这里刻意不再跑"全端口扫描"：前端每 5 秒轮询一次，扫描留给
    # /api/comfyui/discover（启动时和用户点「自动扫描」时触发），
    # 否则轮询会变成一直在扫端口。

    if info:
        return _online_payload(info, memory.get("path"), source="config")

    with _STATE_LOCK:
        starting = _START_STATE["starting"]
        message = _START_STATE["message"]

    if starting:
        return {
            "state": "starting", "online": False, "url": configured,
            "message": message or "正在启动 ComfyUI…",
            "can_start": False, "since": _START_STATE["since"],
            "hint": "首次启动要加载节点，通常 30~90 秒，请稍等",
        }

    path = getattr(cfg, "comfyui_path", "") or memory.get("path")
    if path and Path(path).exists():
        return {
            "state": "offline", "online": False, "url": configured, "path": path,
            "message": "ComfyUI 没在运行",
            "can_start": True,
            "hint": "点一下「启动 ComfyUI」即可，柚绘会自动等它就绪",
        }

    return {
        "state": "missing", "online": False, "url": configured, "path": None,
        "message": "还没找到 ComfyUI",
        "can_start": False,
        "hint": "点「自动扫描」，或选择 ComfyUI 安装目录",
    }


def _online_payload(info: Dict[str, Any], path: Optional[str], source: str) -> Dict[str, Any]:
    queue = _queue_state(info["url"])
    return {
        "state": "online",
        "online": True,
        "url": info["url"],
        "path": path,
        "version": info.get("version"),
        "device": info.get("device_name"),
        "vram_total_mb": info.get("vram_total_mb"),
        "vram_free_mb": info.get("vram_free_mb"),
        "queue": queue,
        "source": source,
        "message": f"ComfyUI 在线（{info.get('device_name') or 'GPU'}）",
        "can_start": False,
        "hint": "",
    }
