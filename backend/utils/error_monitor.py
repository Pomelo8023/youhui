# -*- coding: utf-8 -*-
"""
柚绘 - 错误监控后端
记录前端上报的错误，提供错误统计和查询API
"""

import time
import json
import os
import threading
from typing import Optional, List, Dict, Any
from dataclasses import dataclass, field, asdict
from collections import defaultdict

import logging

log = logging.getLogger(__name__)


@dataclass
class ErrorRecord:
    """错误记录"""
    id: str
    type: str  # js_error, promise_error, resource_error, vue_error, api_error
    message: str
    stack: Optional[str] = None
    source: Optional[str] = None
    lineno: Optional[int] = None
    colno: Optional[int] = None
    filename: Optional[str] = None
    tag_name: Optional[str] = None
    user_agent: str = ""
    url: str = ""
    timestamp: float = 0.0
    resolved: bool = False
    count: int = 1
    notes: str = ""
    
    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class ErrorMonitor:
    """错误监控器（单例）"""
    
    _instance = None
    _lock = threading.Lock()
    
    def __new__(cls):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._initialized = False
        return cls._instance
    
    def __init__(self):
        if self._initialized:
            return
        self._initialized = True
        
        self.errors: Dict[str, ErrorRecord] = {}
        self.max_records = 500
        # 打包后必须落 exe 同级，否则错误记录随临时目录被清掉
        from core.runtime_paths import writable_dir
        self.storage_path = str(writable_dir("data") / "error_records.json")
        self._lock = threading.RLock()
        
        # 加载历史记录
        self._load()
        
        log.info("错误监控器已初始化")
    
    def _load(self):
        """从文件加载错误记录"""
        try:
            if os.path.exists(self.storage_path):
                with open(self.storage_path, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                for record_data in data.get("errors", []):
                    record = ErrorRecord(**record_data)
                    self.errors[record.id] = record
                log.info(f"已加载 {len(self.errors)} 条历史错误记录")
        except Exception as e:
            log.error(f"加载错误记录失败: {e}")
    
    def _save(self):
        """保存错误记录到文件"""
        try:
            os.makedirs(os.path.dirname(self.storage_path), exist_ok=True)
            data = {
                "errors": [record.to_dict() for record in list(self.errors.values())[:self.max_records]],
                "last_updated": time.time()
            }
            with open(self.storage_path, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        except Exception as e:
            log.error(f"保存错误记录失败: {e}")
    
    def add_error(self, error_data: Dict[str, Any]) -> ErrorRecord:
        """
        添加错误记录
        
        Args:
            error_data: 错误数据
            
        Returns:
            错误记录对象
        """
        with self._lock:
            # 生成ID
            error_id = error_data.get("id") or f"err_{int(time.time() * 1000)}_{len(self.errors)}"
            
            # 检查是否是重复错误
            existing = None
            for record in self.errors.values():
                if (record.message == error_data.get("message") and 
                    record.type == error_data.get("type") and
                    record.source == error_data.get("source")):
                    existing = record
                    break
            
            if existing:
                existing.count += 1
                existing.timestamp = time.time()
                self._save()
                return existing
            
            # 创建新记录
            record = ErrorRecord(
                id=error_id,
                type=error_data.get("type", "unknown"),
                message=error_data.get("message", ""),
                stack=error_data.get("stack"),
                source=error_data.get("source"),
                lineno=error_data.get("lineno"),
                colno=error_data.get("colno"),
                filename=error_data.get("filename"),
                tag_name=error_data.get("tagName"),
                user_agent=error_data.get("userAgent", ""),
                url=error_data.get("url", ""),
                timestamp=error_data.get("timestamp", time.time()),
                resolved=False,
                count=1
            )
            
            self.errors[error_id] = record
            
            # 限制记录数量
            if len(self.errors) > self.max_records:
                oldest_id = min(self.errors.keys(), key=lambda k: self.errors[k].timestamp)
                del self.errors[oldest_id]
            
            self._save()
            
            log.warning(f"新错误记录: [{record.type}] {record.message}")
            return record
    
    def get_error(self, error_id: str) -> Optional[ErrorRecord]:
        """获取错误记录"""
        with self._lock:
            return self.errors.get(error_id)
    
    def list_errors(self, error_type: Optional[str] = None, 
                    resolved: Optional[bool] = None,
                    limit: int = 100,
                    offset: int = 0) -> List[ErrorRecord]:
        """
        列出错误记录
        
        Args:
            error_type: 按类型过滤
            resolved: 按解决状态过滤
            limit: 返回数量限制
            offset: 偏移量
            
        Returns:
            错误记录列表
        """
        with self._lock:
            records = list(self.errors.values())
            
            # 按时间倒序
            records.sort(key=lambda r: r.timestamp, reverse=True)
            
            # 过滤
            if error_type:
                records = [r for r in records if r.type == error_type]
            if resolved is not None:
                records = [r for r in records if r.resolved == resolved]
            
            return records[offset:offset + limit]
    
    def resolve_error(self, error_id: str, notes: str = "") -> bool:
        """
        标记错误为已解决
        
        Args:
            error_id: 错误ID
            notes: 解决备注
            
        Returns:
            是否成功
        """
        with self._lock:
            record = self.errors.get(error_id)
            if record:
                record.resolved = True
                record.notes = notes
                self._save()
                return True
            return False
    
    def delete_error(self, error_id: str) -> bool:
        """删除错误记录"""
        with self._lock:
            if error_id in self.errors:
                del self.errors[error_id]
                self._save()
                return True
            return False
    
    def clear_errors(self) -> int:
        """清空所有错误记录，返回删除数量"""
        with self._lock:
            count = len(self.errors)
            self.errors.clear()
            self._save()
            return count
    
    def get_stats(self) -> Dict[str, Any]:
        """获取错误统计"""
        with self._lock:
            total = len(self.errors)
            unresolved = sum(1 for r in self.errors.values() if not r.resolved)
            by_type: Dict[str, int] = defaultdict(int)
            by_url: Dict[str, int] = defaultdict(int)
            
            for record in self.errors.values():
                by_type[record.type] += 1
                if record.url:
                    # 简化URL
                    simple_url = record.url.split('#')[0].split('?')[0]
                    by_url[simple_url] += 1
            
            return {
                "total": total,
                "resolved": total - unresolved,
                "unresolved": unresolved,
                "by_type": dict(by_type),
                "by_url": dict(sorted(by_url.items(), key=lambda x: x[1], reverse=True)[:10]),
                "last_24h": sum(1 for r in self.errors.values() 
                               if time.time() - r.timestamp < 86400)
            }


# 全局单例
_error_monitor: Optional[ErrorMonitor] = None


def get_error_monitor() -> ErrorMonitor:
    """获取全局错误监控器实例"""
    global _error_monitor
    if _error_monitor is None:
        _error_monitor = ErrorMonitor()
    return _error_monitor
