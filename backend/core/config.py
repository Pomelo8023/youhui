# -*- coding: utf-8 -*-
"""
柚绘 - 核心配置管理模块
支持环境变量、配置文件、热重载，统一管理所有配置

参考printfilm的配置管理设计，支持多环境配置
"""

from utils.logger import get_logger
logger = get_logger("core.config")


import os
import json
from typing import Optional, Dict, Any
from pathlib import Path
from pydantic import BaseModel, Field, field_validator

# 配置文件位置：开发时是 backend/config.json；打包后在 exe 同级（_MEIPASS 不可写）
from core.runtime_paths import config_path
from core.version import __version__

CONFIG_PATH = config_path()


class AppConfig(BaseModel):
    """应用配置（领域模型）"""

    # 服务配置
    app_name: str = Field(default="柚绘", description="应用名称")
    version: str = Field(default=__version__, description="应用版本")
    host: str = Field(default="127.0.0.1", description="服务监听地址")
    port: int = Field(default=8001, description="服务监听端口")
    debug: bool = Field(default=False, description="调试模式")
    log_level: str = Field(default="INFO", description="日志级别")

    # ComfyUI配置
    comfyui_url: str = Field(default="http://127.0.0.1:8188", description="ComfyUI地址")
    comfyui_port: int = Field(default=8188, description="ComfyUI端口")
    comfyui_timeout: int = Field(default=30, description="ComfyUI请求超时时间（秒）")
    comfyui_path: str = Field(default="", description="ComfyUI安装目录（用于定位 output/models，可留空）")
    comfyui_auto_discover: bool = Field(default=True, description="启动时自动寻找 ComfyUI 地址")
    comfyui_auto_start: bool = Field(default=True, description="找到目录但没运行时自动拉起 ComfyUI")

    # 任务队列配置
    max_concurrent_local: int = Field(default=1, description="本地模型最大并发数")
    max_concurrent_cloud: int = Field(default=3, description="云端模型最大并发数")
    max_concurrent_tasks: int = Field(default=1, description="最大并发任务数")
    max_queue_size: int = Field(default=100, description="任务队列最大长度")
    task_timeout: int = Field(default=3600, description="任务超时时间（秒）")
    stall_timeout: int = Field(default=600, description="进度停滞多久后提示可能卡住（秒）")
    enable_gpu_concurrency: bool = Field(default=True, description="是否启用GPU并发控制")

    # 数据库配置
    database_path: str = Field(default="data/tasks.db", description="SQLite数据库路径")

    # 安全配置
    api_key: Optional[str] = Field(default=None, description="API密钥（为空则不验证）")
    rate_limit_per_minute: int = Field(default=600, description="每分钟请求限流")
    trusted_proxies: str = Field(
        default="127.0.0.1,::1",
        description="可信反向代理地址/CIDR（逗号分隔，仅这些对端发来的 X-Forwarded-For 会被采信）",
    )
    allow_legacy_model_formats: bool = Field(
        default=False,
        description="是否允许上传 .pkl/.pt/.ckpt 等旧式序列化模型格式（高风险，仅本机确认后可用）",
    )

    # 日志配置
    log_dir: str = Field(default="logs", description="日志目录")
    log_retention_days: int = Field(default=30, description="日志保留天数")

    # 存储配置
    output_dir: str = Field(default="output", description="输出目录")
    temp_dir: str = Field(default="temp", description="临时文件目录")
    storage_dir: str = Field(default="storage", description="存储目录")
    data_dir: str = Field(default="data", description="数据目录")

    # 外部工具
    ffmpeg_path: str = Field(default="ffmpeg", description="FFmpeg可执行文件路径（默认走PATH）")

    # 缓存配置
    enable_cache: bool = Field(default=True, description="是否启用缓存")
    cache_ttl: int = Field(default=3600, description="缓存过期时间（秒）")
    max_cache_size: int = Field(default=1024, description="最大缓存大小（MB）")

    # AI模型配置
    default_model: str = Field(default="minimax-h3-local", description="默认模型")
    default_engine: str = Field(default="local", description="默认引擎（local/cloud/hybrid）")

    @field_validator("log_level")
    @classmethod
    def validate_log_level(cls, v: str) -> str:
        """验证日志级别"""
        valid_levels = ["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]
        if v.upper() not in valid_levels:
            return "INFO"
        return v.upper()

    @field_validator("default_engine")
    @classmethod
    def validate_engine(cls, v: str) -> str:
        """验证引擎类型"""
        valid_engines = ["local", "cloud", "hybrid"]
        if v.lower() not in valid_engines:
            return "local"
        return v.lower()

    def ensure_dirs(self) -> None:
        """确保所有目录存在

        这里顺带把相对路径统一转成绝对路径。以前 output/temp 这些是相对路径，
        谁按 cwd 算谁就多一个目录：打包后按 __file__ 算出来是 _internal/output，
        按 cwd 算又是另一个地方，于是"ComfyUI 生成了但柚绘说找不到"。
        统一锚到应用根目录（开发时 backend/，打包后 exe 同级）。
        """
        from core.runtime_paths import app_root

        anchor = app_root()
        for field in ("log_dir", "output_dir", "temp_dir", "storage_dir", "data_dir", "database_path"):
            value = getattr(self, field, "") or ""
            if value and not os.path.isabs(value):
                setattr(self, field, str((anchor / value).resolve()))

        dirs = [
            self.log_dir,
            self.output_dir,
            self.temp_dir,
            self.storage_dir,
            self.data_dir,
            os.path.dirname(self.database_path),
        ]
        for dir_path in dirs:
            if dir_path:
                Path(dir_path).mkdir(parents=True, exist_ok=True)

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典（用于API返回，隐藏敏感信息）"""
        data = self.model_dump()
        # 隐藏API密钥
        if data.get("api_key"):
            data["api_key"] = "***" + data["api_key"][-4:] if len(data["api_key"]) > 4 else "***"
        return data


def load_config_from_file(config_path: str = "") -> Dict[str, Any]:
    """从配置文件加载配置（默认 backend/config.json，与工作目录无关）"""
    path = Path(config_path) if config_path else CONFIG_PATH
    try:
        if path.exists():
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
    except Exception as e:
        logger.error(f"[Config] 加载配置文件失败: {e}")
    return {}


def load_config() -> AppConfig:
    """加载配置（优先级：环境变量 > 配置文件 > 默认值）"""

    # 1. 从配置文件加载
    config_dict = load_config_from_file()
    # 版本号始终以程序内置版本为准，避免旧 config.json 里残留的 version 让健康检查显示旧版本
    config_dict["version"] = __version__

    # 2. 从环境变量加载（优先级更高）
    env_mapping = {
        "POMELO_APP_NAME": "app_name",
        "POMELO_VERSION": "version",
        "POMELO_HOST": "host",
        "POMELO_PORT": ("port", int),
        "POMELO_DEBUG": ("debug", lambda x: x.lower() in ("true", "1", "yes")),
        "POMELO_LOG_LEVEL": "log_level",
        "POMELO_COMFYUI_URL": "comfyui_url",
        "POMELO_COMFYUI_PORT": ("comfyui_port", int),
        "POMELO_COMFYUI_TIMEOUT": ("comfyui_timeout", int),
        "POMELO_COMFYUI_PATH": "comfyui_path",
        "POMELO_MAX_CONCURRENT_LOCAL": ("max_concurrent_local", int),
        "POMELO_MAX_CONCURRENT_CLOUD": ("max_concurrent_cloud", int),
        "POMELO_MAX_CONCURRENT_TASKS": ("max_concurrent_tasks", int),
        "POMELO_MAX_QUEUE_SIZE": ("max_queue_size", int),
        "POMELO_TASK_TIMEOUT": ("task_timeout", int),
        "POMELO_STALL_TIMEOUT": ("stall_timeout", int),
        "POMELO_ENABLE_GPU_CONCURRENCY": ("enable_gpu_concurrency", lambda x: x.lower() in ("true", "1", "yes")),
        "POMELO_DATABASE_PATH": "database_path",
        "POMELO_API_KEY": "api_key",
        "POMELO_RATE_LIMIT": ("rate_limit_per_minute", int),
        "POMELO_TRUSTED_PROXIES": "trusted_proxies",
        "POMELO_ALLOW_LEGACY_MODEL_FORMATS": (
            "allow_legacy_model_formats",
            lambda x: x.lower() in ("true", "1", "yes"),
        ),
        "POMELO_LOG_DIR": "log_dir",
        "POMELO_LOG_RETENTION_DAYS": ("log_retention_days", int),
        "POMELO_OUTPUT_DIR": "output_dir",
        "POMELO_TEMP_DIR": "temp_dir",
        "POMELO_STORAGE_DIR": "storage_dir",
        "POMELO_DATA_DIR": "data_dir",
        "POMELO_FFMPEG_PATH": "ffmpeg_path",
        "POMELO_ENABLE_CACHE": ("enable_cache", lambda x: x.lower() in ("true", "1", "yes")),
        "POMELO_CACHE_TTL": ("cache_ttl", int),
        "POMELO_MAX_CACHE_SIZE": ("max_cache_size", int),
        "POMELO_DEFAULT_MODEL": "default_model",
        "POMELO_DEFAULT_ENGINE": "default_engine",
    }

    for env_key, config_key in env_mapping.items():
        env_value = os.getenv(env_key)
        if env_value is not None:
            if isinstance(config_key, tuple):
                key, converter = config_key
                try:
                    config_dict[key] = converter(env_value)
                except (ValueError, TypeError):
                    pass
            else:
                config_dict[config_key] = env_value

    # 3. 创建配置实例
    config = AppConfig(**config_dict)

    # 4. 确保目录存在
    config.ensure_dirs()

    # 5. 首次启动落一份 config.json 在 exe 同级
    #    用户想改端口/路径时能直接看到并编辑，而不是"配置文件在哪"都找不到
    try:
        if not Path(CONFIG_PATH).exists():
            save_config(config)
            logger.info(f"[Config] 已生成默认配置: {CONFIG_PATH}")
    except Exception as e:  # noqa: BLE001
        logger.debug(f"[Config] 写入默认配置失败（忽略）: {e}")

    return config


# 全局配置实例
_config: Optional[AppConfig] = None


def get_config() -> AppConfig:
    """获取全局配置实例（单例模式）"""
    global _config
    if _config is None:
        _config = load_config()
    return _config


def reload_config() -> AppConfig:
    """重新加载配置（热重载）"""
    global _config
    _config = load_config()
    return _config


def parse_listen_args(argv=None):
    """安全解析 --host / --port（main.py 与 yuhui_app.py 共用，非法端口不抛异常）"""
    import sys

    args = list(sys.argv[1:] if argv is None else argv)
    host = None
    port = None
    for index, item in enumerate(args):
        if item == "--host" and index + 1 < len(args):
            host = args[index + 1] or None
        elif item == "--port" and index + 1 < len(args):
            try:
                port = int(args[index + 1])
            except ValueError:
                port = None
        elif item.startswith("--host="):
            host = item.split("=", 1)[1] or None
        elif item.startswith("--port="):
            try:
                port = int(item.split("=", 1)[1])
            except ValueError:
                port = None
    return host, port


def save_config(config: AppConfig, config_path: str = "") -> bool:
    """原子保存配置到文件（写临时文件后替换，避免中途断电/并发写坏 JSON）"""
    try:
        import os
        import uuid

        path = Path(config_path) if config_path else CONFIG_PATH
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(f"{path.name}.{uuid.uuid4().hex[:8]}.tmp")
        try:
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(config.model_dump(), f, ensure_ascii=False, indent=2)
            os.replace(tmp, path)
        finally:
            if tmp.exists():
                try:
                    tmp.unlink()
                except OSError:
                    pass
        return True
    except Exception as e:
        logger.error(f"[Config] 保存配置失败: {e}")
        return False
