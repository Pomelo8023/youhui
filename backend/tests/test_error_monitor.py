# -*- coding: utf-8 -*-
"""
柚绘 - 错误监控单元测试
"""

import pytest
import time
import os
import json
import tempfile
from utils.error_monitor import ErrorMonitor, ErrorRecord, get_error_monitor


class TestErrorMonitor:
    """错误监控器测试"""
    
    def setup_method(self):
        """每个测试前清空数据"""
        monitor = ErrorMonitor()
        monitor.errors = {}
    
    def test_add_error(self):
        """测试添加错误"""
        monitor = ErrorMonitor()
        monitor.backup_dir = tempfile.mkdtemp()
        monitor.storage_path = os.path.join(monitor.backup_dir, "test_errors.json")
        
        record = monitor.add_error({
            "type": "js_error",
            "message": "Test error",
            "stack": "at test.js:1:1"
        })
        
        assert record.type == "js_error"
        assert record.message == "Test error"
        assert record.count == 1
    
    def test_duplicate_error_increments_count(self):
        """测试重复错误增加计数"""
        monitor = ErrorMonitor()
        monitor.backup_dir = tempfile.mkdtemp()
        monitor.storage_path = os.path.join(monitor.backup_dir, "test_errors.json")
        
        error_data = {"type": "js_error", "message": "Duplicate error", "source": "test.js"}
        
        monitor.add_error(error_data)
        monitor.add_error(error_data)
        
        # 应该只有一条记录，但count=2
        records = monitor.list_errors()
        assert len(records) == 1
        assert records[0].count == 2
    
    def test_list_errors(self):
        """测试列出错误"""
        monitor = ErrorMonitor()
        monitor.backup_dir = tempfile.mkdtemp()
        monitor.storage_path = os.path.join(monitor.backup_dir, "test_errors.json")
        
        for i in range(5):
            monitor.add_error({
                "type": "js_error",
                "message": f"Error {i}",
                "source": f"test{i}.js"
            })
        
        records = monitor.list_errors(limit=3)
        assert len(records) == 3
    
    def test_filter_by_type(self):
        """测试按类型过滤"""
        monitor = ErrorMonitor()
        monitor.backup_dir = tempfile.mkdtemp()
        monitor.storage_path = os.path.join(monitor.backup_dir, "test_errors.json")
        
        monitor.add_error({"type": "js_error", "message": "JS error", "source": "a.js"})
        monitor.add_error({"type": "api_error", "message": "API error", "source": "b.js"})
        monitor.add_error({"type": "js_error", "message": "Another JS error", "source": "c.js"})
        
        js_errors = monitor.list_errors(error_type="js_error")
        assert len(js_errors) == 2
    
    def test_resolve_error(self):
        """测试标记错误为已解决"""
        monitor = ErrorMonitor()
        monitor.backup_dir = tempfile.mkdtemp()
        monitor.storage_path = os.path.join(monitor.backup_dir, "test_errors.json")
        
        record = monitor.add_error({
            "type": "js_error",
            "message": "Resolvable error",
            "source": "test.js"
        })
        
        assert record.resolved is False
        
        result = monitor.resolve_error(record.id, notes="Fixed")
        assert result is True
        
        updated = monitor.get_error(record.id)
        assert updated.resolved is True
        assert updated.notes == "Fixed"
    
    def test_delete_error(self):
        """测试删除错误"""
        monitor = ErrorMonitor()
        monitor.backup_dir = tempfile.mkdtemp()
        monitor.storage_path = os.path.join(monitor.backup_dir, "test_errors.json")
        
        record = monitor.add_error({
            "type": "js_error",
            "message": "Deletable error",
            "source": "test.js"
        })
        
        result = monitor.delete_error(record.id)
        assert result is True
        assert monitor.get_error(record.id) is None
    
    def test_clear_errors(self):
        """测试清空所有错误"""
        monitor = ErrorMonitor()
        monitor.backup_dir = tempfile.mkdtemp()
        monitor.storage_path = os.path.join(monitor.backup_dir, "test_errors.json")
        monitor.errors = {}  # 清空单例残留数据
        
        for i in range(3):
            monitor.add_error({
                "type": "js_error",
                "message": f"Error {i}",
                "source": f"test{i}.js"
            })
        
        count = monitor.clear_errors()
        assert count == 3
        assert len(monitor.list_errors()) == 0
    
    def test_get_stats(self):
        """测试获取统计信息"""
        monitor = ErrorMonitor()
        monitor.backup_dir = tempfile.mkdtemp()
        monitor.storage_path = os.path.join(monitor.backup_dir, "test_errors.json")
        
        monitor.add_error({"type": "js_error", "message": "Error 1", "source": "a.js"})
        monitor.add_error({"type": "api_error", "message": "Error 2", "source": "b.js"})
        
        stats = monitor.get_stats()
        assert stats["total"] == 2
        assert "by_type" in stats
        assert stats["by_type"]["js_error"] == 1
        assert stats["by_type"]["api_error"] == 1
    
    def test_persistence(self):
        """测试持久化"""
        tmpdir = tempfile.mkdtemp()
        storage_path = os.path.join(tmpdir, "errors.json")
        
        # 创建第一个实例并添加错误
        monitor1 = ErrorMonitor()
        monitor1.backup_dir = tmpdir
        monitor1.storage_path = storage_path
        monitor1.add_error({
            "type": "js_error",
            "message": "Persistent error",
            "source": "test.js"
        })
        
        # 创建第二个实例，应该能加载到错误
        monitor2 = ErrorMonitor()
        monitor2.backup_dir = tmpdir
        monitor2.storage_path = storage_path
        monitor2._load()
        
        records = monitor2.list_errors()
        assert len(records) >= 1
