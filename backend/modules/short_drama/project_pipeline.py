# -*- coding: utf-8 -*-
"""
柚绘 - 项目流水线后台编排器
逐镜生成 → 首尾帧接力 → TTS → 合成成片 → 失败重试
在 FastAPI BackgroundTasks 里跑，不阻塞 API 响应。
"""
import os
import time
import json
import logging
import subprocess
import requests
from pathlib import Path
from typing import Optional, Dict, Any, List

from models.project import get_project, save_project

logger = logging.getLogger(__name__)

from core.runtime_paths import writable_dir

BACKEND_DIR = Path(__file__).parent.parent
# 打包后必须落在 exe 同级，否则抽出来的尾帧写进 _internal、下次启动就没了
DATA_DIR = writable_dir("data")
END_FRAME_DIR = writable_dir("data/end_frames")

MAX_RETRIES = 3
POLL_INTERVAL = 5  # 秒


def _shot_timeout() -> int:
    """单镜最长等待：默认 30 分钟（5s/768p 的本地 H3 常超过 5 分钟，别提前判死）"""
    try:
        from utils import get_config

        return max(300, int(getattr(get_config(), "shot_timeout", 1800) or 1800))
    except Exception:  # noqa: BLE001
        return 1800


def _api_base() -> str:
    """内部调用本机 API 的地址（端口跟实际服务走，别硬编码 8000）"""
    env = os.environ.get("POMELO_API_URL")
    if env:
        return env.rstrip("/")
    try:
        from utils import get_config
        port = get_config().port or 8001
    except Exception:
        port = 8001
    return f"http://127.0.0.1:{port}"


def _submit_generation(shot: Dict[str, Any], model_id: str, first_frame: str = "", project_id: str = "") -> Optional[str]:
    """提交单镜生成，返回 job_id（自动注入出场角色的 LoRA）"""
    try:
        # 收集出场角色的 LoRA
        lora_list = []
        if project_id:
            p = get_project(project_id)
            if p:
                shot_chars = shot.get("characters", [])
                for c in p.characters:
                    if c.get("name") in shot_chars and c.get("lora_status") == "ready" and c.get("lora_path"):
                        lora_list.append({
                            "path": c["lora_path"],
                            "weight": c.get("lora_weight", 0.7),
                        })
                        logger.info("镜头注入 LoRA: %s (%.1f)", c["name"], c.get("lora_weight", 0.7))

        body = {
            "model_id": model_id,
            "prompt": shot.get("prompt", ""),
            "duration": shot.get("duration", 5),
            "first_frame": first_frame or None,
            "extra_params": {"loras": lora_list} if lora_list else None,
        }
        # 后端提交时要上传参考图/首帧，30 秒不够（9 张图可能几十秒）
        r = requests.post(f"{_api_base()}/generate", json=body, timeout=180)
        data = r.json()
        if data.get("job_id"):
            return data["job_id"]
        logger.error("提交生成失败: %s", data)
        return None
    except Exception as e:
        logger.error("提交生成异常: %s", e)
        return None


def _poll_job(job_id: str) -> Dict[str, Any]:
    """轮询生成任务状态，完成后返回统一结构

    注意：/generate/{id}/result 返回的是 {success, job_id, result:{...}}，
    产物在 result.local_path / result.url 里，不是顶层 video_url/output_path。
    这里统一拍平成 {status, video_path, video_url, error}，调用方只认这几个键。
    """
    start = time.time()
    budget = _shot_timeout()
    while time.time() - start < budget:
        try:
            r = requests.get(f"{_api_base()}/generate/{job_id}/status", timeout=10)
            data = r.json()
            status = data.get("status", "")
            if status == "completed":
                # 取结果
                r2 = requests.get(f"{_api_base()}/generate/{job_id}/result", timeout=10)
                payload = r2.json() if r2.ok else {}
                inner = payload.get("result") or {}
                if isinstance(inner, str):
                    try:
                        inner = json.loads(inner)
                    except ValueError:
                        inner = {"url": inner}
                if not isinstance(inner, dict):
                    inner = {}
                local = str(inner.get("local_path") or inner.get("output_path") or "")
                url = str(inner.get("url") or inner.get("video_url") or "")
                if not local and not url:
                    return {
                        "status": "failed",
                        "error": payload.get("error") or "生成完成但没有产物",
                    }
                return {
                    "status": "completed",
                    "video_path": local or url,
                    "video_url": url,
                    "local_path": local,
                    "result": inner,
                }
            if status in ("failed", "error", "cancelled"):
                return {"status": "failed", "error": data.get("message") or data.get("error") or "生成失败"}
        except Exception as e:
            logger.warning("轮询任务 %s 异常: %s", job_id, e)
        time.sleep(POLL_INTERVAL)
    return {"status": "timeout", "error": "生成超时"}


def _extract_end_frame(video_url: str, shot_id: str) -> str:
    """从视频提取最后一帧，返回图片 URL"""
    try:
        r = requests.post(
            f"{_api_base()}/pipeline/extract_end_frame",
            json={"video_url": video_url, "shot_id": shot_id},
            timeout=30,
        )
        data = r.json()
        if data.get("success") and data.get("frame_url"):
            return data["frame_url"]
    except Exception as e:
        logger.warning("提取尾帧失败: %s", e)
    return ""


def _tts_dialogue(text: str, character: str, out_name: str) -> str:
    """TTS 合成台词，返回音频 URL"""
    if not text.strip():
        return ""
    try:
        voice = "male_warm" if "男" in character else "female_bright"
        r = requests.post(
            f"{_api_base()}/tts/synth",
            json={"text": text, "voice_id": voice, "out_name": out_name},
            timeout=30,
        )
        data = r.json()
        if data.get("success"):
            return data.get("url", "")
    except Exception as e:
        logger.warning("TTS 失败: %s", e)
    return ""


def _compute_frame_hash(video_path: str) -> str:
    """计算视频首帧的特征哈希（用于跨镜头身份漂移检测）"""
    try:
        import subprocess
        import hashlib
        # 抽第一帧，缩小到 64x64，计算像素和的 hash
        result = subprocess.run(
            ["ffmpeg", "-i", video_path, "-vframes", "1", "-vf", "scale=64:64", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
            capture_output=True, timeout=10
        )
        if result.returncode == 0 and result.stdout:
            return hashlib.md5(result.stdout).hexdigest()
    except Exception as e:
        logger.warning("帧特征计算失败: %s", e)
    return ""


def _compare_frames(hash1: str, hash2: str) -> float:
    """对比两个帧哈希的相似度（0-1）"""
    if not hash1 or not hash2:
        return 1.0  # 无法对比，默认不报警
    # 简单汉明距离：相同位占比
    bin1 = bin(int(hash1, 16))[2:].zfill(128)
    bin2 = bin(int(hash2, 16))[2:].zfill(128)
    same = sum(1 for a, b in zip(bin1, bin2) if a == b)
    return same / 128.0


def _quality_check(video_url: str, prompt: str) -> Dict[str, Any]:
    issues = []
    score = 100

    # 1. 文件存在检查（云端模型只给 URL 时先落到本地再看）
    if video_url and str(video_url).startswith("http") and not os.path.exists(video_url):
        try:
            tmp = writable_dir("data/temp") / f"qc_{int(time.time() * 1000)}.mp4"
            with requests.get(video_url, timeout=60, stream=True) as resp:
                resp.raise_for_status()
                with open(tmp, "wb") as f:
                    for chunk in resp.iter_content(1 << 20):
                        if chunk:
                            f.write(chunk)
            video_url = str(tmp)
        except Exception as e:
            return {"passed": False, "score": 0, "issues": [f"下载产物失败: {e}"], "summary": "生成失败"}

    if not video_url or not os.path.exists(video_url):
        return {"passed": False, "score": 0, "issues": ["文件不存在"], "summary": "生成失败"}

    file_size = os.path.getsize(video_url)
    if file_size < 100 * 1024:  # 小于 100KB
        issues.append(f"文件过小（{file_size // 1024}KB），可能生成失败")
        score -= 30

    # 2. 尺寸双验证（连续两次读取一致 + 最小门槛）
    try:
        import subprocess
        result = subprocess.run(
            ["ffprobe", "-v", "quiet", "-print_format", "json", "-show_streams", video_url],
            capture_output=True, text=True, timeout=10
        )
        import json as _json
        info = _json.loads(result.stdout)
        streams = info.get("streams", [])
        video_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
        if video_stream:
            w1 = int(video_stream.get("width", 0))
            h1 = int(video_stream.get("height", 0))
            # 第二次读取
            result2 = subprocess.run(
                ["ffprobe", "-v", "quiet", "-print_format", "json", "-show_streams", video_url],
                capture_output=True, text=True, timeout=10
            )
            info2 = _json.loads(result2.stdout)
            vs2 = next((s for s in info2.get("streams", []) if s.get("codec_type") == "video"), None)
            w2 = int(vs2.get("width", 0)) if vs2 else 0
            h2 = int(vs2.get("height", 0)) if vs2 else 0
            if w1 != w2 or h1 != h2:
                issues.append(f"尺寸不一致（第一次 {w1}x{h1}，第二次 {w2}x{h2}）")
                score -= 20
            if w1 < 480 or h1 < 270:
                issues.append(f"分辨率过低（{w1}x{h1}）")
                score -= 10
    except Exception as e:
        issues.append(f"尺寸检查失败: {e}")
        score -= 5

    # 3. 音轨体检（静音检测）
    try:
        import subprocess
        result = subprocess.run(
            ["ffprobe", "-v", "quiet", "-print_format", "json", "-show_streams", video_url],
            capture_output=True, text=True, timeout=10
        )
        import json as _json
        info = _json.loads(result.stdout)
        audio_stream = next((s for s in info.get("streams", []) if s.get("codec_type") == "audio"), None)
        if not audio_stream:
            issues.append("无音轨（TTS 可能失败）")
            score -= 15
    except Exception as e:
        issues.append(f"音轨检查失败: {e}")
        score -= 5

    # 4. 原有视觉质检（Agnes 多模态）
    try:
        from utils.visual_reviewer import review_image
        result = review_image(video_url, prompt)
        if not result.get("passed", True):
            issues.append(f"视觉质检未通过: {result.get('summary', '')}")
            score -= 20
    except Exception as e:
        logger.warning("视觉质检跳过: %s", e)

    passed = score >= 60
    return {
        "passed": passed,
        "score": score,
        "issues": issues,
        "summary": f"质检完成，得分 {score}/100，{len(issues)} 个问题",
    }


def _save_version(project_id: str, shot_index: int, video_path: str, prompt: str, score: int = 0):
    """把这次生成存为镜头的一个版本"""
    try:
        from utils.shot_version_store import add_version
        shot_key = f"{project_id}_shot{shot_index}"
        add_version(shot_key, video_path, prompt=prompt, note=f"自动生成 v{shot_index+1} 质检分{score}")
    except Exception as e:
        logger.warning("保存版本失败（不阻断）: %s", e)


def _public_url(path: str) -> str:
    """把 data 目录下的绝对路径转成 /data/... 静态地址（前端 <video> 才播得了）"""
    if not path:
        return ""
    try:
        from core.runtime_paths import app_root

        rel = Path(path).resolve().relative_to((app_root() / "data").resolve())
        return "/data/" + str(rel).replace("\\", "/")
    except (ValueError, OSError):
        return path


def _compose_project(project_id: str) -> str:
    """把所有镜头合成成片"""
    p = get_project(project_id)
    if not p:
        return ""
    shots_for_compose = []
    for s in p.shots:
        if s.get("video_path"):
            shots_for_compose.append({
                "video_path": s["video_path"],
                "audio_path": s.get("audio_path", ""),
                "dialogue": s.get("dialogue", ""),
                "title": s.get("title", ""),
            })
    if not shots_for_compose:
        return ""
    try:
        r = requests.post(
            f"{_api_base()}/video-compose/compose-from-shots",
            json={
                "shots": shots_for_compose,
                "output_path": "",
                "add_subtitles": True,
                "add_bgm": False,
            },
            timeout=120,
        )
        data = r.json()
        if data.get("success"):
            return data.get("data", {}).get("output_path", "")
    except Exception as e:
        logger.error("合成成片失败: %s", e)
    return ""


def run_project_pipeline(project_id: str, from_index: int = 0, to_index: int = -1):
    """
    后台跑完整流水线：
    逐镜生成 → 首尾帧接力 → TTS → 失败重试 → 合成成片
    """
    p = get_project(project_id)
    if not p:
        logger.error("项目不存在: %s", project_id)
        return

    total = len(p.shots)
    end = to_index if to_index >= 0 else total - 1
    end = min(end, total - 1)

    p.status = "running"
    save_project(p)

    last_frame_url = ""  # 首尾帧接力：上一镜尾帧 = 下一镜首帧
    prev_frame_hash = ""  # 跨镜头身份漂移检测：上一镜的帧特征

    for i in range(from_index, end + 1):
        p = get_project(project_id)  # 每次重新读，防并发覆盖
        if not p or i >= len(p.shots):
            break
        shot = p.shots[i]
        if shot.get("status") == "completed":
            # 已完成的镜头，提取尾帧传给下一镜
            if p.enable_chain and shot.get("video_path"):
                last_frame_url = _extract_end_frame(shot["video_path"], f"{project_id}_shot{i}")
            continue

        shot["status"] = "generating"
        shot["error"] = ""
        save_project(p)

        # 重试循环
        success = False
        for attempt in range(1, MAX_RETRIES + 1):
            try:
                # 静帧优先：用户确认过的静帧就是这一镜的起点；
                # 没静帧才退回链式接力（上一镜尾帧）
                from modules.short_drama.still_frame import to_first_frame_value

                still_value = ""
                if shot.get("still_confirmed"):
                    still_value = to_first_frame_value(shot.get("still_url") or shot.get("first_frame") or "")
                chain_value = last_frame_url if p.enable_chain else ""
                first_frame = still_value or chain_value or ""
                job_id = _submit_generation(shot, p.model_id, first_frame, project_id)
                if not job_id:
                    shot["error"] = "提交生成失败"
                    continue

                result = _poll_job(job_id)
                if result.get("status") == "completed":
                    # 优先本地绝对路径：合成本机文件、质检 ffprobe、抽尾帧都靠它
                    video_path = result.get("video_path", "")
                    shot["video_path"] = video_path
                    shot["video_url"] = result.get("video_url", "")

                    # 视觉质检
                    review = _quality_check(video_path, shot.get("prompt", ""))
                    shot["quality_score"] = review["score"]
                    shot["quality_issues"] = review["issues"]
                    shot["quality_summary"] = review["summary"]

                    # 保存版本历史
                    _save_version(project_id, i, video_path, shot.get("prompt", ""), review["score"])

                    # 质检太低（<40分）算失败，触发重试
                    if review["score"] > 0 and review["score"] < 40:
                        shot["status"] = "failed"
                        shot["error"] = f"质检分过低({review['score']}): {'; '.join(review['issues'][:2])}"
                        logger.warning("镜头 %d 质检不合格(%d分)，重试", i, review["score"])
                        continue

                    shot["status"] = "completed"
                    shot["generated_at"] = time.time()

                    # 跨镜头身份漂移检测
                    if prev_frame_hash:
                        current_hash = _compute_frame_hash(video_path)
                        if current_hash:
                            similarity = _compare_frames(prev_frame_hash, current_hash)
                            shot["identity_score"] = round(similarity, 2)
                            if similarity < 0.5:
                                shot["identity_warning"] = f"身份漂移检测：与上一镜相似度 {similarity:.2f}，可能变脸"
                                logger.warning("镜头 %d 身份漂移: 相似度 %.2f", i, similarity)
                    prev_frame_hash = _compute_frame_hash(video_path)

                    # 首尾帧接力
                    if p.enable_chain and video_path:
                        last_frame_url = _extract_end_frame(video_path, f"{project_id}_shot{i}")

                    # TTS 配音
                    if p.enable_tts and shot.get("dialogue"):
                        char_name = shot.get("characters", [""])[0] if shot.get("characters") else ""
                        shot["audio_path"] = _tts_dialogue(
                            shot["dialogue"], char_name, f"{project_id}_shot{i}.mp3"
                        )

                    success = True
                    break
                else:
                    shot["error"] = result.get("error", "生成失败")
                    logger.warning("镜头 %d 第 %d 次失败: %s", i, attempt, shot["error"])
            except Exception as e:
                shot["error"] = str(e)
                logger.error("镜头 %d 第 %d 次异常: %s", i, attempt, e)

        if not success:
            shot["status"] = "failed"

        save_project(p)

    # 全部跑完，合成成片
    p = get_project(project_id)
    if p:
        completed = sum(1 for s in p.shots if s.get("status") == "completed")
        if completed > 0:
            output = _compose_project(project_id)
            if output:
                p.output_video = _public_url(output)
        p.status = "completed" if all(s.get("status") == "completed" for s in p.shots) else "failed"
        save_project(p)
        logger.info("项目 %s 流水线完成: %d/%d 镜成功", project_id, completed, len(p.shots))

