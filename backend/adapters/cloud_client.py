"""
云端 API 客户端 v1.2.0
支持：RunningHub / ComfyUI Cloud / 自定义 OpenAI 兼容接口
修复：云端模式尾帧传递（下载视频→抽帧→传给下一block）、阶段式进度回传
"""
import os
import json
import time
import base64
import logging
import tempfile
import urllib.request
import urllib.error

# 超时配置
DOWNLOAD_TIMEOUT = 120  # 文件下载超时（秒）


log = logging.getLogger(__name__)

# 云端生成阶段
STAGE_QUEUED = "排队中…"
STAGE_GENERATING = "正在生成…"
STAGE_DECODING = "正在解码…"
STAGE_DOWNLOADING = "正在下载结果…"
STAGE_DONE = "完成"
STAGE_FAILED = "失败"


class CloudClient:
    """云端 API 客户端基类"""

    def __init__(self, config):
        """
        config: {
            "provider": "runninghub" | "comfyui_cloud" | "custom",
            "base_url": "...",
            "api_key": "...",
            "workflow_id": "...",
            "model": "minimax-h3",
            "timeout": 300,
            "poll_interval": 3,
        }
        """
        self.config = config or {}
        self.provider = self.config.get("provider", "custom")
        self.base_url = self.config.get("base_url", "").rstrip("/")
        self.api_key = self.config.get("api_key", "")
        self.workflow_id = self.config.get("workflow_id", "")
        self.model = self.config.get("model", "minimax-h3")
        self.timeout = int(self.config.get("timeout", 300))
        self.poll_interval = int(self.config.get("poll_interval", 3))

    def is_configured(self):
        return bool(self.base_url and self.api_key and self.api_key != "__MASKED__")

    def _http_request(self, url, method="GET", data=None, headers=None, timeout=None):
        """通用 HTTP 请求"""
        if timeout is None:
            timeout = self.timeout

        req_headers = {"Content-Type": "application/json"}
        if self.api_key:
            req_headers["Authorization"] = f"Bearer {self.api_key}"
        if headers:
            req_headers.update(headers)

        req_data = json.dumps(data).encode("utf-8") if data else None
        req = urllib.request.Request(url, data=req_data, headers=req_headers, method=method)

        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def generate_shot(self, prompt, width=1344, height=768, length_frames=124,
                      first_frame_b64=None, last_frame_b64=None, ref_images=None,
                      seed=-1, progress_callback=None):
        """
        生成单个镜头（云端模式）
        返回: {"frames": tensor或None, "last_frame_b64": str, "audio": dict或None, "success": bool, "error": str}

        progress_callback(stage, percent) — 阶段式进度回传
        """
        if not self.is_configured():
            return {"success": False, "error": "云端 API 未配置", "frames": None, "last_frame_b64": None}

        try:
            # 1. 提交任务
            if progress_callback:
                progress_callback(STAGE_QUEUED, 5)

            task_id = self._submit_task(
                prompt=prompt, width=width, height=height, length_frames=length_frames,
                first_frame_b64=first_frame_b64, last_frame_b64=last_frame_b64,
                ref_images=ref_images, seed=seed,
            )

            if not task_id:
                return {"success": False, "error": "任务提交失败，未返回 task_id", "frames": None, "last_frame_b64": None}

            # 2. 轮询状态
            if progress_callback:
                progress_callback(STAGE_GENERATING, 20)

            result_url = self._poll_task(task_id, progress_callback)
            if not result_url:
                return {"success": False, "error": "任务轮询超时或失败", "frames": None, "last_frame_b64": None}

            # 3. 下载结果
            if progress_callback:
                progress_callback(STAGE_DOWNLOADING, 85)

            video_path = self._download_result(result_url)
            if not video_path:
                return {"success": False, "error": "结果下载失败", "frames": None, "last_frame_b64": None}

            # 4. 抽帧 + 提取尾帧
            if progress_callback:
                progress_callback(STAGE_DECODING, 92)

            frames, last_frame_b64 = self._extract_frames(video_path)

            # 5. 清理临时文件
            try:
                os.unlink(video_path)
            except Exception:
                pass

            if progress_callback:
                progress_callback(STAGE_DONE, 100)

            return {
                "success": True,
                "frames": frames,
                "last_frame_b64": last_frame_b64,
                "audio": None,  # 云端音频需单独处理
                "error": None,
            }

        except Exception as e:
            log.error("[cloud_client] 生成失败: %s", str(e))
            return {"success": False, "error": str(e)[:500], "frames": None, "last_frame_b64": None}

    def _submit_task(self, **kwargs):
        """提交任务（子类可覆盖）"""
        if self.provider == "runninghub":
            return self._submit_runninghub(**kwargs)
        elif self.provider == "comfyui_cloud":
            return self._submit_comfyui_cloud(**kwargs)
        else:
            return self._submit_custom(**kwargs)

    def _submit_runninghub(self, prompt, width, height, length_frames,
                            first_frame_b64=None, last_frame_b64=None,
                            ref_images=None, seed=-1):
        """RunningHub 提交"""
        url = f"{self.base_url}/api/v1/generate"
        data = {
            "workflowId": self.workflow_id,
            "parameters": {
                "prompt": prompt,
                "width": width,
                "height": height,
                "length": length_frames,
                "model": self.model,
                "seed": seed,
            },
        }
        if first_frame_b64:
            data["parameters"]["first_frame"] = first_frame_b64
        if last_frame_b64:
            data["parameters"]["last_frame"] = last_frame_b64
        if ref_images:
            data["parameters"]["ref_images"] = ref_images

        result = self._http_request(url, method="POST", data=data)
        return result.get("taskId") or result.get("id")

    def _submit_comfyui_cloud(self, prompt, width, height, length_frames,
                               first_frame_b64=None, last_frame_b64=None,
                               ref_images=None, seed=-1):
        """ComfyUI Cloud 提交"""
        url = f"{self.base_url}/api/v1/prompt"
        data = {
            "prompt": prompt,
            "workflow_id": self.workflow_id,
            "width": width,
            "height": height,
            "frames": length_frames,
            "model": self.model,
            "seed": seed,
        }
        if first_frame_b64:
            data["first_frame"] = first_frame_b64

        result = self._http_request(url, method="POST", data=data)
        return result.get("prompt_id") or result.get("id")

    def _submit_custom(self, prompt, width, height, length_frames,
                       first_frame_b64=None, last_frame_b64=None,
                       ref_images=None, seed=-1):
        """自定义接口提交（OpenAI 兼容风格）"""
        url = f"{self.base_url}/prompt"
        data = {
            "prompt": prompt,
            "width": width,
            "height": height,
            "length": length_frames,
            "model": self.model,
            "seed": seed,
        }
        if first_frame_b64:
            data["first_frame"] = first_frame_b64
        if last_frame_b64:
            data["last_frame"] = last_frame_b64

        result = self._http_request(url, method="POST", data=data)
        return result.get("prompt_id") or result.get("id") or result.get("task_id")

    def _poll_task(self, task_id, progress_callback=None):
        """轮询任务状态，返回结果 URL"""
        start_time = time.time()
        last_percent = 20

        while time.time() - start_time < self.timeout:
            try:
                status = self._get_task_status(task_id)
            except Exception as e:
                log.warning("[cloud_client] 状态查询失败: %s", e)
                time.sleep(self.poll_interval)
                continue

            state = (status.get("status") or status.get("state") or "").lower()

            if state in ("success", "completed", "done"):
                return (
                    status.get("output_url")
                    or status.get("result_url")
                    or status.get("video_url")
                    or (status.get("outputs") or {}).get("video_url")
                )

            if state in ("failed", "error", "cancelled"):
                log.error("[cloud_client] 任务失败: %s", status.get("error", "未知错误"))
                return None

            # 阶段式进度更新
            if progress_callback:
                progress_val = status.get("progress", 0)
                if isinstance(progress_val, (int, float)) and 0 < progress_val <= 100:
                    percent = 20 + int(progress_val * 0.6)  # 20-80% 区间
                else:
                    percent = min(last_percent + 2, 80)
                last_percent = percent
                stage = STAGE_GENERATING if percent < 70 else STAGE_DECODING
                progress_callback(stage, percent)

            time.sleep(self.poll_interval)

        log.error("[cloud_client] 任务轮询超时 (%ds)", self.timeout)
        return None

    def _get_task_status(self, task_id):
        """获取任务状态（子类可覆盖）"""
        if self.provider == "runninghub":
            url = f"{self.base_url}/api/v1/generate/{task_id}"
        elif self.provider == "comfyui_cloud":
            url = f"{self.base_url}/api/v1/history/{task_id}"
        else:
            url = f"{self.base_url}/history/{task_id}"

        return self._http_request(url, method="GET")

    def _download_result(self, result_url):
        """下载结果视频到临时文件"""
        try:
            fd, path = tempfile.mkstemp(suffix=".mp4")
            os.close(fd)

            req = urllib.request.Request(result_url)
            if self.api_key:
                req.add_header("Authorization", f"Bearer {self.api_key}")

            with urllib.request.urlopen(req, timeout=DOWNLOAD_TIMEOUT) as resp, open(path, "wb") as f:
                while True:
                    chunk = resp.read(8192)
                    if not chunk:
                        break
                    f.write(chunk)

            return path if os.path.getsize(path) > 0 else None
        except Exception as e:
            log.error("[cloud_client] 下载失败: %s", e)
            return None

    def _extract_frames(self, video_path):
        """
        从视频中提取帧序列和最后一帧
        返回: (frames_tensor或None, last_frame_b64或None)
        """
        try:
            import torch
            import numpy as np
            from PIL import Image

            # 尝试用 decord 抽帧（更快）
            try:
                import decord
                decord.bridge.set_bridge("torch")
                vr = decord.VideoReader(video_path)
                frames = vr.get_batch(range(len(vr))).float() / 255.0
                # decord 返回 [N,H,W,C]，ComfyUI 格式也是 [N,H,W,C]
                if frames.ndim == 4 and frames.shape[-1] == 3:
                    pass
                else:
                    frames = frames.permute(0, 2, 3, 1) if frames.shape[1] == 3 else frames
            except ImportError:
                # 回退到 OpenCV
                import cv2
                cap = cv2.VideoCapture(video_path)
                frame_list = []
                while True:
                    ret, frame = cap.read()
                    if not ret:
                        break
                    frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                    frame_list.append(torch.from_numpy(frame).float() / 255.0)
                cap.release()
                frames = torch.stack(frame_list) if frame_list else None

            if frames is None or frames.shape[0] == 0:
                return None, None

            # 提取最后一帧为 base64
            last_frame = frames[-1].numpy()
            last_frame_uint8 = (last_frame * 255).astype(np.uint8)
            pil_img = Image.fromarray(last_frame_uint8)
            import io
            buf = io.BytesIO()
            pil_img.save(buf, format="PNG")
            last_frame_b64 = base64.b64encode(buf.getvalue()).decode("utf-8")

            return frames, last_frame_b64

        except Exception as e:
            log.error("[cloud_client] 抽帧失败: %s", e)
            return None, None

    def interrupt(self, task_id):
        """中断云端任务"""
        try:
            if self.provider == "runninghub":
                url = f"{self.base_url}/api/v1/generate/{task_id}/cancel"
            else:
                url = f"{self.base_url}/interrupt"
            self._http_request(url, method="POST", data={"task_id": task_id})
            return True
        except Exception as e:
            log.warning("[cloud_client] 中断失败: %s", e)
            return False
