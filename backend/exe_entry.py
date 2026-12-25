# -*- coding: utf-8 -*-
"""
柚绘 exe 启动入口（优化版）
- 支持 --host/--port（手机访问需要 0.0.0.0）
- 未指定端口时自动找空闲端口
- 无控制台窗口 / 错误弹窗
"""
import os
import sys
import threading
import time
import webbrowser
import socket

# 修复 Windows 控制台中文乱码：切代码页为 UTF-8
try:
    import ctypes
    ctypes.windll.kernel32.SetConsoleOutputCP(65001)
    ctypes.windll.kernel32.SetConsoleCP(65001)
except Exception:
    pass

try:
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    sys.stderr.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    pass

# frozen 路径
if getattr(sys, 'frozen', False):
    BASE_DIR = os.path.dirname(sys.executable)
    os.chdir(BASE_DIR)
    sys.path.insert(0, BASE_DIR)
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))


def find_free_port(start=8001, end=9000, host="127.0.0.1"):
    """找空闲端口（按实际监听地址探测，避免 0.0.0.0 与 127.0.0.1 判断不一致）"""
    probe_host = host if host not in ("0.0.0.0", "::", "") else "0.0.0.0"
    for port in range(start, end):
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                s.bind((probe_host, port))
                return port
        except OSError:
            continue
    return start


def show_error(title, msg):
    """弹窗显示错误"""
    try:
        import ctypes
        ctypes.windll.user32.MessageBoxW(0, msg, title, 0x10)
    except Exception:
        pass


def open_browser(url):
    time.sleep(2)
    webbrowser.open(url)


if __name__ == "__main__":
    import traceback
    try:
        import argparse
        parser = argparse.ArgumentParser(add_help=False)
        parser.add_argument("--host", default="127.0.0.1")
        parser.add_argument("--port", type=int, default=0)
        args, _ = parser.parse_known_args()

        host = args.host or "127.0.0.1"
        port = args.port if args.port and args.port > 0 else find_free_port(host=host)
        browser_host = "127.0.0.1" if host in ("0.0.0.0", "::", "") else host
        url = f"http://{browser_host}:{port}/#/short"
        print(f"柚绘启动中，监听 {host}:{port}")

        threading.Thread(target=open_browser, args=(url,), daemon=True).start()

        from yuhui_app import app
        import uvicorn
        uvicorn.run(app, host=host, port=port, log_level="warning", access_log=False)
    except Exception as e:
        # 弹窗里带完整 traceback 末尾段，便于定位缺模块/缺文件类问题
        tb = traceback.format_exc()
        tail = tb[-800:] if len(tb) > 800 else tb
        show_error("柚绘启动失败", f"{e}\n\n--- traceback 末尾 ---\n{tail}")
        # 同时落盘，方便事后翻日志
        try:
            with open(os.path.join(BASE_DIR, "startup_error.log"), "w", encoding="utf-8") as f:
                f.write(tb)
        except Exception:
            pass
        raise
