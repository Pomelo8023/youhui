# -*- coding: utf-8 -*-
"""
柚绘 - 健康检查详细指标
提供系统健康状态、性能指标、资源使用情况
"""

import os
import sys
import time
import json
import platform
import threading
from typing import Dict, Any, Optional, List
from dataclasses import dataclass, field, asdict
from datetime import datetime, timedelta

import logging
from core.version import __version__

log = logging.getLogger(__name__)


@dataclass
class SystemMetrics:
    """系统指标"""
    # CPU
    cpu_count: int = 0
    cpu_percent: float = 0.0
    cpu_load_avg: List[float] = field(default_factory=list)
    
    # 内存
    memory_total: int = 0
    memory_used: int = 0
    memory_free: int = 0
    memory_percent: float = 0.0
    
    # 磁盘
    disk_total: int = 0
    disk_used: int = 0
    disk_free: int = 0
    disk_percent: float = 0.0
    
    # GPU
    gpu_count: int = 0
    gpu_memory_total: int = 0
    gpu_memory_used: int = 0
    gpu_memory_free: int = 0
    gpu_utilization: float = 0.0
    
    # 网络
    network_bytes_sent: int = 0
    network_bytes_recv: int = 0
    
    # 系统
    uptime: float = 0.0
    process_count: int = 0
    thread_count: int = 0
    
    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class ServiceMetrics:
    """服务指标"""
    # API
    total_requests: int = 0
    requests_per_minute: float = 0.0
    average_response_time: float = 0.0
    p95_response_time: float = 0.0
    p99_response_time: float = 0.0
    error_rate: float = 0.0
    
    # 任务
    total_tasks: int = 0
    active_tasks: int = 0
    completed_tasks: int = 0
    failed_tasks: int = 0
    average_task_duration: float = 0.0
    
    # 模型
    loaded_models: int = 0
    model_cache_hits: int = 0
    model_cache_misses: int = 0
    
    # WebSocket
    websocket_connections: int = 0
    websocket_messages_sent: int = 0
    websocket_messages_received: int = 0
    
    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class HealthChecker:
    """健康检查器（单例）"""
    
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
        
        self.start_time = time.time()
        self.system_metrics = SystemMetrics()
        self.service_metrics = ServiceMetrics()
        
        # 请求统计
        self.request_count = 0
        self.request_times: List[float] = []
        self.error_count = 0
        self.request_lock = threading.Lock()
        
        # 任务统计
        self.task_count = 0
        self.task_durations: List[float] = []
        self.task_lock = threading.Lock()
        
        # 定期更新系统指标
        self._update_system_metrics()
        self._metrics_update_interval = 30  # 30秒更新一次
        
        log.info("健康检查器已初始化")
    
    def _update_system_metrics(self):
        """更新系统指标"""
        try:
            metrics = SystemMetrics()
            metrics.uptime = time.time() - self.start_time
            
            # CPU信息
            try:
                import psutil
                metrics.cpu_count = psutil.cpu_count()
                metrics.cpu_percent = psutil.cpu_percent(interval=0.1)
                if hasattr(psutil, "getloadavg"):
                    metrics.cpu_load_avg = list(psutil.getloadavg())
                
                # 内存
                mem = psutil.virtual_memory()
                metrics.memory_total = mem.total
                metrics.memory_used = mem.used
                metrics.memory_free = mem.available
                metrics.memory_percent = mem.percent
                
                # 磁盘
                disk = psutil.disk_usage('/')
                metrics.disk_total = disk.total
                metrics.disk_used = disk.used
                metrics.disk_free = disk.free
                metrics.disk_percent = disk.percent
                
                # 进程
                metrics.process_count = len(psutil.pids())
                
            except ImportError:
                log.debug("psutil未安装，跳过系统指标采集")
            
            # GPU信息（尝试nvidia-smi）
            try:
                import subprocess
                result = subprocess.run(
                    ['nvidia-smi', '--query-gpu=count,memory.total,memory.used,memory.free,utilization.gpu', 
                     '--format=csv,noheader,nounits'],
                    capture_output=True, text=True, timeout=5
                )
                if result.returncode == 0 and result.stdout.strip():
                    lines = result.stdout.strip().split('\n')
                    metrics.gpu_count = len(lines)
                    if lines:
                        parts = lines[0].split(',')
                        if len(parts) >= 5:
                            metrics.gpu_memory_total = int(parts[1].strip()) * 1024 * 1024
                            metrics.gpu_memory_used = int(parts[2].strip()) * 1024 * 1024
                            metrics.gpu_memory_free = int(parts[3].strip()) * 1024 * 1024
                            metrics.gpu_utilization = float(parts[4].strip())
            except Exception:
                pass  # 没有GPU或nvidia-smi不可用
            
            self.system_metrics = metrics
            
        except Exception as e:
            log.error(f"更新系统指标失败: {e}")
    
    def record_request(self, response_time: float, is_error: bool = False):
        """记录请求"""
        with self.request_lock:
            self.request_count += 1
            self.request_times.append(response_time)
            # 只保留最近1000条
            if len(self.request_times) > 1000:
                self.request_times = self.request_times[-1000:]
            if is_error:
                self.error_count += 1
    
    def record_task(self, duration: float, is_error: bool = False):
        """记录任务"""
        with self.task_lock:
            self.task_count += 1
            self.task_durations.append(duration)
            if len(self.task_durations) > 1000:
                self.task_durations = self.task_durations[-1000:]
            if is_error:
                self.service_metrics.failed_tasks += 1
            else:
                self.service_metrics.completed_tasks += 1
    
    def get_health_status(self) -> Dict[str, Any]:
        """获取健康状态"""
        # 更新系统指标（如果超过更新间隔）
        if time.time() - self.start_time > 0:  # 每次都更新，因为调用频率不高
            self._update_system_metrics()
        
        # 计算服务指标
        with self.request_lock:
            self.service_metrics.total_requests = self.request_count
            if self.request_times:
                self.service_metrics.average_response_time = sum(self.request_times) / len(self.request_times)
                sorted_times = sorted(self.request_times)
                if sorted_times:
                    p95_index = int(len(sorted_times) * 0.95)
                    p99_index = int(len(sorted_times) * 0.99)
                    self.service_metrics.p95_response_time = sorted_times[min(p95_index, len(sorted_times) - 1)]
                    self.service_metrics.p99_response_time = sorted_times[min(p99_index, len(sorted_times) - 1)]
            if self.request_count > 0:
                self.service_metrics.error_rate = self.error_count / self.request_count * 100
        
        with self.task_lock:
            self.service_metrics.total_tasks = self.task_count
            if self.task_durations:
                self.service_metrics.average_task_duration = sum(self.task_durations) / len(self.task_durations)
        
        # 判断健康状态
        is_healthy = True
        issues: List[str] = []
        
        # 检查内存
        if self.system_metrics.memory_percent > 90:
            is_healthy = False
            issues.append(f"内存使用率过高: {self.system_metrics.memory_percent:.1f}%")
        
        # 检查磁盘
        if self.system_metrics.disk_percent > 90:
            is_healthy = False
            issues.append(f"磁盘使用率过高: {self.system_metrics.disk_percent:.1f}%")
        
        # 检查错误率
        if self.service_metrics.error_rate > 10:
            is_healthy = False
            issues.append(f"错误率过高: {self.service_metrics.error_rate:.1f}%")
        
        # 检查GPU内存
        if self.system_metrics.gpu_count > 0:
            gpu_memory_percent = (self.system_metrics.gpu_memory_used / 
                                   self.system_metrics.gpu_memory_total * 100 
                                   if self.system_metrics.gpu_memory_total > 0 else 0)
            if gpu_memory_percent > 95:
                issues.append(f"GPU显存使用率过高: {gpu_memory_percent:.1f}%")
        
        return {
            "status": "healthy" if is_healthy else "unhealthy",
            "timestamp": datetime.now().isoformat(),
            "uptime": time.time() - self.start_time,
            "version": __version__,
            "issues": issues,
            "system": self.system_metrics.to_dict(),
            "service": self.service_metrics.to_dict()
        }
    
    def get_full_health(self) -> Dict[str, Any]:
        """获取完整健康状态（兼容 api/health.py 调用）"""
        health = self.get_health_status()
        return {
            "status": health["status"],
            "timestamp": health["timestamp"],
            "uptime": health["uptime"],
            "version": health["version"],
            "issues": health["issues"],
            "system": health["system"],
            "service": health["service"],
        }
    
    def get_simple_health(self) -> Dict[str, Any]:
        """获取简单健康状态（用于快速检查）"""
        return {
            "status": "ok",
            "timestamp": datetime.now().isoformat(),
            "uptime": time.time() - self.start_time
        }
    
    def get_metrics(self) -> Dict[str, Any]:
        """获取Prometheus格式指标"""
        self._update_system_metrics()
        
        metrics = []
        
        # 系统指标
        metrics.append(f'# HELP system_cpu_percent CPU使用率')
        metrics.append(f'# TYPE system_cpu_percent gauge')
        metrics.append(f'system_cpu_percent {self.system_metrics.cpu_percent}')
        
        metrics.append(f'# HELP system_memory_percent 内存使用率')
        metrics.append(f'# TYPE system_memory_percent gauge')
        metrics.append(f'system_memory_percent {self.system_metrics.memory_percent}')
        
        metrics.append(f'# HELP system_disk_percent 磁盘使用率')
        metrics.append(f'# TYPE system_disk_percent gauge')
        metrics.append(f'system_disk_percent {self.system_metrics.disk_percent}')
        
        if self.system_metrics.gpu_count > 0:
            metrics.append(f'# HELP gpu_memory_used GPU显存使用量')
            metrics.append(f'# TYPE gpu_memory_used gauge')
            metrics.append(f'gpu_memory_used {self.system_metrics.gpu_memory_used}')
            
            metrics.append(f'# HELP gpu_utilization GPU利用率')
            metrics.append(f'# TYPE gpu_utilization gauge')
            metrics.append(f'gpu_utilization {self.system_metrics.gpu_utilization}')
        
        # 服务指标
        metrics.append(f'# HELP service_total_requests 总请求数')
        metrics.append(f'# TYPE service_total_requests counter')
        metrics.append(f'service_total_requests {self.service_metrics.total_requests}')
        
        metrics.append(f'# HELP service_error_rate 错误率')
        metrics.append(f'# TYPE service_error_rate gauge')
        metrics.append(f'service_error_rate {self.service_metrics.error_rate}')
        
        metrics.append(f'# HELP service_average_response_time 平均响应时间')
        metrics.append(f'# TYPE service_average_response_time gauge')
        metrics.append(f'service_average_response_time {self.service_metrics.average_response_time}')
        
        return "\n".join(metrics)


# 全局单例
_health_checker: Optional[HealthChecker] = None


def get_health_checker() -> HealthChecker:
    """获取全局健康检查器实例"""
    global _health_checker
    if _health_checker is None:
        _health_checker = HealthChecker()
    return _health_checker
