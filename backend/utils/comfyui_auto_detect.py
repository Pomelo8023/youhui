# -*- coding: utf-8 -*-
"""
柚绘 - 自动寻找 ComfyUI 路径
"""
import os
import logging

logger = logging.getLogger(__name__)


def find_comfyui_path():
    """
    自动寻找 ComfyUI 安装路径
    检查常见位置
    """
    # 常见的 ComfyUI 安装位置
    common_paths = [
        r"C:\ComfyUI",
        r"D:\ComfyUI",
        r"C:\Users\{user}\ComfyUI",
        r"C:\Users\{user}\Desktop\ComfyUI",
        r"C:\Users\{user}\Downloads\ComfyUI",
        r"D:\AI\ComfyUI",
        r"D:\ComfyUI_windows_portable",
        r"C:\AI\ComfyUI",
    ]

    user = os.environ.get("USERNAME", "user")

    for path in common_paths:
        full_path = path.format(user=user)
        if os.path.exists(full_path):
            # 检查是否有 main.py（ComfyUI 的标志）
            if os.path.exists(os.path.join(full_path, "main.py")):
                logger.info(f"找到 ComfyUI: {full_path}")
                return full_path

    # 没找到
    logger.warning("没找到 ComfyUI，请手动设置")
    return None


def auto_detect_comfyui():
    """
    自动检测 ComfyUI
    保存到配置文件
    """
    path = find_comfyui_path()

    if path:
        # 保存到配置文件
        config_file = os.path.join(os.path.dirname(__file__), "..", "comfyui_config.json")
        import json
        with open(config_file, 'w', encoding='utf-8') as f:
            json.dump({"comfyui_root": path, "auto_detected": True}, f, ensure_ascii=False, indent=2)

    return path


if __name__ == "__main__":
    path = auto_detect_comfyui()
    print(f"ComfyUI 路径: {path or '未找到'}")
