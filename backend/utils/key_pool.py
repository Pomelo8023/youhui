# -*- coding: utf-8 -*-
"""
柚绘 - API密钥池管理器
支持多密钥轮询、失败自动切换、限流熔断、配置持久化。
前端设置页面直接填写密钥即可使用，无需配置环境变量。
"""
import json
import sys
import time
import threading
import logging
from pathlib import Path
from typing import List, Optional, Dict, Any

logger = logging.getLogger(__name__)

# 配置文件路径（存在backend目录下，随项目一起）
BACKEND_DIR = Path(__file__).parent.parent


def _resolve_key_pool_file() -> Path:
    """
    密钥池位置：
    - 打包后固定放 exe 同级（不管当前有没有这个文件），设置页新加的 key 才能留到下次启动
    - 开发态放 backend/agnes_key_pool.json
    """
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent / "agnes_key_pool.json"
    return BACKEND_DIR / "agnes_key_pool.json"


KEY_POOL_CONFIG_FILE = _resolve_key_pool_file()

# 熔断配置
RATE_LIMIT_COOLDOWN = 30  # 429限流后冷却30秒
MAX_FAILURES = 3          # 连续失败3次标记为不可用


class APIKey:
    """单个密钥的状态跟踪"""

    def __init__(self, key: str, label: str = ""):
        self.key = key
        self.label = label or f"密钥{key[-6:]}" if len(key) > 6 else "密钥"
        self.status = "active"  # active / rate_limited / disabled
        self.failure_count = 0
        self.cooldown_until = 0
        self.last_used = 0
        self.success_count = 0
        self.total_calls = 0

    def is_available(self) -> bool:
        """密钥是否可用"""
        if self.status == "disabled":
            return False
        if self.status == "rate_limited" and time.time() < self.cooldown_until:
            return False
        if self.status == "rate_limited" and time.time() >= self.cooldown_until:
            self.status = "active"
            self.failure_count = 0
        return True

    def mark_success(self):
        """调用成功"""
        self.failure_count = 0
        self.success_count += 1
        self.total_calls += 1
        self.last_used = time.time()
        if self.status == "rate_limited":
            self.status = "active"

    def mark_rate_limited(self):
        """被限流（429）"""
        self.status = "rate_limited"
        self.cooldown_until = time.time() + RATE_LIMIT_COOLDOWN
        self.total_calls += 1
        self.last_used = time.time()
        logger.warning(f"密钥 {self.label} 被限流，冷却{RATE_LIMIT_COOLDOWN}秒")

    def mark_failure(self, is_auth_error: bool = False):
        """调用失败"""
        self.failure_count += 1
        self.total_calls += 1
        self.last_used = time.time()
        if is_auth_error or self.failure_count >= MAX_FAILURES:
            self.status = "disabled"
            logger.error(f"密钥 {self.label} 已被禁用（连续失败{self.failure_count}次）")

    def to_dict(self) -> dict:
        return {
            "key": self.key,
            "label": self.label,
            "status": self.status,
            "failure_count": self.failure_count,
            "success_count": self.success_count,
            "total_calls": self.total_calls,
        }


class KeyPool:
    """API密钥池 - 线程安全"""

    def __init__(self):
        self._lock = threading.Lock()
        self._keys: List[APIKey] = []
        self._current_index = 0
        self._load_config()

    def _load_config(self):
        """从JSON文件加载密钥池配置"""
        try:
            if KEY_POOL_CONFIG_FILE.exists():
                data = json.loads(KEY_POOL_CONFIG_FILE.read_text(encoding="utf-8"))
                keys = data.get("keys", [])
                for item in keys:
                    if isinstance(item, str):
                        self._keys.append(APIKey(item))
                    elif isinstance(item, dict) and item.get("key"):
                        self._keys.append(APIKey(item["key"], item.get("label", "")))
                logger.info(f"密钥池加载完成，共{len(self._keys)}个密钥")
            else:
                # 从环境变量兜底读取
                import os
                env_keys = os.getenv("AGNES_API_KEYS", "") or os.getenv("AGNES_API_KEY", "")
                if env_keys:
                    for k in env_keys.split(","):
                        k = k.strip()
                        if k:
                            self._keys.append(APIKey(k))
                    self._save_config()
                    logger.info(f"从环境变量加载{len(self._keys)}个密钥")
        except Exception as e:
            logger.error(f"加载密钥池配置失败: {e}")

    def _save_config(self):
        """保存密钥池配置到JSON文件（只保存key和label，不保存运行时状态）"""
        try:
            data = {
                "keys": [{"key": k.key, "label": k.label} for k in self._keys]
            }
            KEY_POOL_CONFIG_FILE.write_text(
                json.dumps(data, ensure_ascii=False, indent=2),
                encoding="utf-8"
            )
        except Exception as e:
            logger.error(f"保存密钥池配置失败: {e}")

    def add_key(self, key: str, label: str = "") -> bool:
        """添加密钥"""
        with self._lock:
            # 去重
            if any(k.key == key for k in self._keys):
                return False
            self._keys.append(APIKey(key, label))
            self._save_config()
            logger.info(f"添加密钥: {label or key[-6:]}")
            return True

    def remove_key(self, key: str) -> bool:
        """删除密钥"""
        with self._lock:
            before = len(self._keys)
            self._keys = [k for k in self._keys if k.key != key]
            if len(self._keys) < before:
                self._save_config()
                return True
            return False

    def get_keys(self) -> List[dict]:
        """获取所有密钥状态（脱敏显示）"""
        with self._lock:
            result = []
            for k in self._keys:
                d = k.to_dict()
                # 脱敏：只显示前6后4
                if len(d["key"]) > 10:
                    d["key"] = d["key"][:6] + "..." + d["key"][-4:]
                else:
                    d["key"] = "****"
                result.append(d)
            return result

    def get_current_key(self) -> Optional[str]:
        """获取当前可用密钥（轮询策略）"""
        with self._lock:
            if not self._keys:
                return None
            # 从当前索引开始找可用的
            for _ in range(len(self._keys)):
                key_obj = self._keys[self._current_index]
                self._current_index = (self._current_index + 1) % len(self._keys)
                if key_obj.is_available():
                    return key_obj.key
            # 全部不可用，返回第一个（让调用方处理错误）
            return self._keys[0].key if self._keys else None

    def report_result(self, key: str, success: bool, error_type: str = ""):
        """报告调用结果，更新密钥状态"""
        with self._lock:
            for k in self._keys:
                if k.key == key:
                    if success:
                        k.mark_success()
                    elif error_type == "rate_limit":
                        k.mark_rate_limited()
                    elif error_type == "auth":
                        k.mark_failure(is_auth_error=True)
                    else:
                        k.mark_failure()
                    break

    def has_available_key(self) -> bool:
        """是否有可用密钥"""
        with self._lock:
            return any(k.is_available() for k in self._keys)

    def reset_key(self, key: str) -> bool:
        """重置密钥状态（手动恢复被禁用的密钥）"""
        with self._lock:
            for k in self._keys:
                if k.key == key or k.label == key:
                    k.status = "active"
                    k.failure_count = 0
                    k.cooldown_until = 0
                    return True
            return False

    @property
    def size(self) -> int:
        return len(self._keys)


# 全局单例
_key_pool: Optional[KeyPool] = None
_pool_lock = threading.Lock()


def get_key_pool() -> KeyPool:
    """获取密钥池单例"""
    global _key_pool
    if _key_pool is None:
        with _pool_lock:
            if _key_pool is None:
                _key_pool = KeyPool()
    return _key_pool
