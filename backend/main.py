# -*- coding: utf-8 -*-
"""兼容入口

应用主体已经移到 yuhui_app.py：PyInstaller 打包时，顶层模块名叫 `main`
会被判定成 invalid module，导致 exe 启动报 "No module named 'main'"。
换成 yuhui_app 之后打包正常，这里保留 main.py 只为兼容
`python main.py`、旧脚本和测试里的 `from main import app`。
"""

from yuhui_app import app  # noqa: F401


def _parse_listen_args(argv=None):
    """解析 --host / --port（实现统一到 core.config.parse_listen_args）"""
    from core.config import parse_listen_args
    return parse_listen_args(argv)


def _resolve_listen(argv=None):
    """算出这次实际监听的 (host, port)，并同步进全局配置。

    /connect-info 靠 config.host 判断"局域网是否开启"，不把命令行覆盖同步
    进去的话，Tauri 只绑了 127.0.0.1 界面却仍以为手机能连。
    """
    from core.config import get_config

    cfg = get_config()
    host, port = _parse_listen_args(argv)
    effective_host = host or cfg.host
    effective_port = port or cfg.port
    cfg.host = effective_host
    cfg.port = effective_port
    return effective_host, effective_port


def _record_startup_error() -> None:
    """把启动异常落盘

    打包成 windowed exe 后没有控制台，`uvicorn` 启动失败只会静默退出，
    用户看到的就是"后端没起来"。落一份 startup_error.log 到 exe 同级，
    下次排查不用再重新打包试。
    """
    import traceback

    tb = traceback.format_exc()
    try:
        from core.runtime_paths import app_root

        target = app_root() / "startup_error.log"
        target.write_text(tb, encoding="utf-8")
    except Exception:  # noqa: BLE001 - 连落盘都失败就别再抛了
        pass


if __name__ == "__main__":
    import uvicorn

    try:
        _host, _port = _resolve_listen()
        uvicorn.run(app, host=_host, port=_port, access_log=False)
    except SystemExit:
        raise
    except BaseException:  # noqa: BLE001 - 任何启动异常都要留证据
        _record_startup_error()
        raise
