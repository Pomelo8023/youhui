# -*- coding: utf-8 -*-
"""环境诊断 / 合成任务中心 的单元测试"""

import os
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.diagnostics import validate_workflow, _unwrap_workflow
from services.compose_jobs import ComposeJobCenter, JobState
from utils.ffmpeg_runner import check_disk_space


class TestWorkflowValidation:
    def test_empty_workflow(self):
        result = validate_workflow({}, None)
        assert result["ok"] is False
        assert result["issues"][0]["code"] == "empty"

    def test_unwrap_template_wrapper(self):
        wrapped = {
            "id": "tpl",
            "name": "模板",
            "workflow": {
                "1": {"class_type": "CheckpointLoaderSimple",
                      "inputs": {"ckpt_name": "a.safetensors"}},
            },
        }
        assert "1" in _unwrap_workflow(wrapped)
        result = validate_workflow(wrapped, None)
        assert result["ok"] is True
        assert result["nodes"] == 1
        assert result["format"] == "api"
        assert result["models"]["checkpoints"] == ["a.safetensors"]

    def test_array_inputs_accepted(self):
        workflow = {"1": {"class_type": "SomeNode", "inputs": ["a", 1, "x.safetensors"]}}
        result = validate_workflow(workflow, None)
        assert result["ok"] is True

    def test_ui_format_detected(self):
        workflow = {"nodes": [{"id": 1, "type": "KSampler"}], "links": []}
        result = validate_workflow(workflow, None)
        assert result["format"] == "ui"
        codes = [i["code"] for i in result["issues"]]
        assert "ui_format" in codes

    def test_reroute_not_reported(self):
        workflow = {"1": {"class_type": "Reroute", "inputs": {}}}
        result = validate_workflow(workflow, None)
        codes = [i["code"] for i in result["issues"]]
        assert "empty_inputs" not in codes


class TestComposeJobCenter:
    def test_success_flow(self):
        center = ComposeJobCenter(max_concurrent=1)
        done = threading.Event()

        def runner(job):
            center.update(job.job_id, progress=50, message="一半了")
            done.set()
            return {"success": True, "output_path": "x.mp4", "message": "合成完成"}

        job = center.submit(runner, title="测试合成")
        assert done.wait(5)
        for _ in range(50):
            if JobState.is_final(center.get(job.job_id).state):
                break
            time.sleep(0.05)
        final = center.get(job.job_id)
        assert final.state == JobState.SUCCEEDED.value
        assert final.progress == 100.0
        assert final.output_path == "x.mp4"

    def test_failure_recorded(self):
        center = ComposeJobCenter(max_concurrent=1)

        def runner(job):
            raise RuntimeError("磁盘爆了")

        job = center.submit(runner)
        for _ in range(50):
            if JobState.is_final(center.get(job.job_id).state):
                break
            time.sleep(0.05)
        final = center.get(job.job_id)
        assert final.state == JobState.FAILED.value
        assert "磁盘爆了" in final.error

    def test_cancel_queued_job(self):
        center = ComposeJobCenter(max_concurrent=1)
        gate = threading.Event()
        started = threading.Event()

        def blocker(job):
            started.set()
            gate.wait(3)
            return {"success": True}

        first = center.submit(blocker)
        started.wait(3)
        second = center.submit(lambda job: {"success": True})
        assert center.cancel(second.job_id) is True

        gate.set()
        for _ in range(60):
            if JobState.is_final(center.get(second.job_id).state):
                break
            time.sleep(0.05)
        assert center.get(second.job_id).state == JobState.CANCELLED.value
        assert center.cancel(first.job_id) in (True, False)  # 已完成则返回 False

    def test_cancel_finished_returns_false(self):
        center = ComposeJobCenter(max_concurrent=1)
        done = threading.Event()

        def runner(job):
            done.set()
            return {"success": True}

        job = center.submit(runner)
        done.wait(3)
        for _ in range(50):
            if JobState.is_final(center.get(job.job_id).state):
                break
            time.sleep(0.05)
        assert center.cancel(job.job_id) is False


class TestDiskCheck:
    def test_returns_fields(self):
        info = check_disk_space(".", need_mb=0)
        assert "ok" in info and "free_mb" in info and "message" in info
