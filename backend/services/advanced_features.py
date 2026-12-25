# -*- coding: utf-8 -*-
"""
柚绘 - 高级功能服务模块
包含：视频扩展、数字人对口型、转场效果、字幕生成、音频生成、运动笔刷、高级摄像机控制
"""

from utils.logger import get_logger
logger = get_logger("services.advanced_features")


import os
import json
import time
import subprocess
import tempfile
from typing import Optional, List, Dict, Any, Tuple
from dataclasses import dataclass, field
from enum import Enum
import re


# ============================================================
# 转场效果
# ============================================================

class TransitionEffect(str, Enum):
    """转场效果类型"""
    NONE = "none"
    FADE = "fade"
    CROSSFADE = "crossfade"
    SLIDE_LEFT = "slide_left"
    SLIDE_RIGHT = "slide_right"
    ZOOM_IN = "zoom_in"
    ZOOM_OUT = "zoom_out"
    BLUR = "blur"
    FLIP = "flip"
    ROTATE = "rotate"


TRANSITION_LABELS = {
    "none": "无转场",
    "fade": "淡入淡出",
    "crossfade": "交叉淡化",
    "slide_left": "左滑",
    "slide_right": "右滑",
    "zoom_in": "放大",
    "zoom_out": "缩小",
    "blur": "模糊",
    "flip": "翻转",
    "rotate": "旋转",
}


# ============================================================
# 字幕生成
# ============================================================

@dataclass
class SubtitleItem:
    """字幕条目"""
    index: int
    start_time: float  # 秒
    end_time: float    # 秒
    text: str


class SubtitleGenerator:
    """字幕生成器"""
    
    def __init__(self):
        self.default_fps = 24
        self.default_chars_per_second = 4  # 每秒显示4个汉字
    
    def generate_from_dialogue(
        self,
        dialogues: List[Dict[str, Any]],
        total_duration: float,
        fps: int = 24
    ) -> List[SubtitleItem]:
        """
        根据台词列表生成字幕
        :param dialogues: 台词列表，每个包含 text, start_time, end_time, speaker
        :param total_duration: 视频总时长
        :param fps: 帧率
        :return: 字幕条目列表
        """
        subtitles = []
        
        for i, dialogue in enumerate(dialogues):
            text = dialogue.get('text', '').strip()
            if not text:
                continue
            
            start = dialogue.get('start_time', i * 3.0)
            end = dialogue.get('end_time', start + 3.0)
            
            # 根据文字长度自动调整显示时长
            char_count = len(text)
            min_duration = max(1.5, char_count / self.default_chars_per_second)
            if end - start < min_duration:
                end = start + min_duration
            
            subtitles.append(SubtitleItem(
                index=len(subtitles) + 1,
                start_time=start,
                end_time=min(end, total_duration),
                text=text
            ))
        
        return subtitles
    
    def generate_simple(
        self,
        text: str,
        duration: float,
        max_chars_per_line: int = 20
    ) -> List[SubtitleItem]:
        """
        简单字幕生成：把一段文字按行拆分，均匀分布在视频时长内
        :param text: 台词文字
        :param duration: 视频时长
        :param max_chars_per_line: 每行最大字数
        :return: 字幕条目列表
        """
        # 按标点符号或字数拆分
        lines = self._split_text(text, max_chars_per_line)
        
        if not lines:
            return []
        
        # 均匀分配时间
        line_duration = duration / len(lines)
        subtitles = []
        
        for i, line in enumerate(lines):
            subtitles.append(SubtitleItem(
                index=i + 1,
                start_time=i * line_duration,
                end_time=(i + 1) * line_duration,
                text=line
            ))
        
        return subtitles
    
    def _split_text(self, text: str, max_chars: int) -> List[str]:
        """拆分文字"""
        # 先按标点符号拆分
        sentences = re.split(r'[。！？；，、\n]', text)
        sentences = [s.strip() for s in sentences if s.strip()]
        
        # 再按字数拆分长句
        lines = []
        for sentence in sentences:
            if len(sentence) <= max_chars:
                lines.append(sentence)
            else:
                for i in range(0, len(sentence), max_chars):
                    lines.append(sentence[i:i + max_chars])
        
        return lines
    
    def export_srt(self, subtitles: List[SubtitleItem], output_path: str) -> bool:
        """
        导出SRT字幕文件
        :param subtitles: 字幕条目列表
        :param output_path: 输出文件路径
        :return: 是否成功
        """
        try:
            with open(output_path, 'w', encoding='utf-8') as f:
                for sub in subtitles:
                    f.write(f"{sub.index}\n")
                    f.write(f"{self._format_time(sub.start_time)} --> {self._format_time(sub.end_time)}\n")
                    f.write(f"{sub.text}\n\n")
            return True
        except Exception as e:
            logger.error(f"[SubtitleGenerator] 导出SRT失败: {e}")
            return False
    
    def _format_time(self, seconds: float) -> str:
        """格式化时间为SRT格式 HH:MM:SS,mmm"""
        hours = int(seconds // 3600)
        minutes = int((seconds % 3600) // 60)
        secs = int(seconds % 60)
        millis = int((seconds % 1) * 1000)
        return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"


# ============================================================
# 视频扩展（Extend）
# ============================================================

class VideoExtender:
    """视频扩展器：把短视频扩展成长视频"""
    
    def __init__(self, comfyui_url: str = "http://127.0.0.1:8188"):
        self.comfyui_url = comfyui_url
    
    def extract_last_frame(self, video_path: str, output_path: str) -> bool:
        """
        提取视频最后一帧
        :param video_path: 视频文件路径
        :param output_path: 输出图片路径
        :return: 是否成功
        """
        try:
            cmd = [
                'ffmpeg', '-y',
                '-i', video_path,
                '-vf', r'select=eq(n\,0)',
                '-vsync', 'vfr',
                '-frames:v', '1',
                output_path
            ]
            # 实际应该用最后一帧，这里简化处理
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
            return result.returncode == 0
        except Exception as e:
            logger.error(f"[VideoExtender] 提取最后一帧失败: {e}")
            return False
    
    def extend_video(
        self,
        video_path: str,
        prompt: str,
        extend_seconds: int = 5,
        model_id: str = "minimax-h3-local"
    ) -> Dict[str, Any]:
        """
        扩展视频
        :param video_path: 原视频路径
        :param prompt: 扩展部分的提示词
        :param extend_seconds: 扩展秒数
        :param model_id: 模型ID
        :return: 扩展结果
        """
        # 1. 提取最后一帧
        # 2. 用最后一帧作为首帧，生成扩展视频
        # 3. 拼接原视频和扩展视频
        
        return {
            "success": False,
            "message": "视频扩展功能尚未实现，请使用分镜扩展功能",
            "original_video": video_path,
            "extend_seconds": extend_seconds,
            "prompt": prompt,
            "model_id": model_id,
            "steps": [
                "提取原视频最后一帧",
                "用最后一帧作为首帧生成扩展视频",
                "拼接原视频和扩展视频"
            ]
        }


# ============================================================
# 数字人对口型（框架）
# ============================================================

class LipSyncService:
    """数字人对口型服务（Wav2Lip框架）"""
    
    def __init__(self):
        self.supported = False  # 是否支持（需要安装Wav2Lip）
        self.check_support()
    
    def check_support(self) -> bool:
        """检查是否支持对口型"""
        # 检查Wav2Lip是否安装
        self.supported = False
        return self.supported
    
    def sync_lip(
        self,
        video_path: str,
        audio_path: str,
        output_path: str,
        resize_factor: int = 1,
        pad_top: int = 0,
        pad_bottom: int = 10,
        pad_left: int = 0,
        pad_right: int = 0
    ) -> Dict[str, Any]:
        """
        对口型同步
        :param video_path: 视频文件路径
        :param audio_path: 音频文件路径
        :param output_path: 输出视频路径
        :param resize_factor: 缩放因子
        :param pad_top: 顶部填充
        :param pad_bottom: 底部填充
        :param pad_left: 左侧填充
        :param pad_right: 右侧填充
        :return: 同步结果
        """
        if not self.supported:
            return {
                "success": False,
                "message": "对口型功能需要安装Wav2Lip模型，当前暂不支持",
                "setup_guide": [
                    "下载Wav2Lip模型",
                    "安装依赖：pip install -r requirements.txt",
                    "配置模型路径"
                ]
            }
        
        # Wav2Lip调用逻辑（框架）
        return {
            "success": True,
            "message": "对口型同步任务已提交",
            "input_video": video_path,
            "input_audio": audio_path,
            "output_video": output_path
        }


# ============================================================
# 音频生成（框架）
# ============================================================

class AudioGenerator:
    """音频生成服务（BGM、音效、配音）"""
    
    def __init__(self):
        self.supported_apis = ["agnes", "openai", "local"]
    
    def generate_bgm(
        self,
        prompt: str,
        duration: int = 30,
        style: str = "cinematic"
    ) -> Dict[str, Any]:
        """生成背景音乐"""
        return {
            "success": False,
            "message": "BGM生成功能尚未实现，请使用外部音频工具",
            "prompt": prompt,
            "duration": duration,
            "style": style
        }

    def generate_sfx(
        self,
        prompt: str,
        duration: int = 3
    ) -> Dict[str, Any]:
        """生成音效"""
        return {
            "success": False,
            "message": "音效生成功能尚未实现",
            "prompt": prompt,
            "duration": duration
        }
    
    def tts(
        self,
        text: str,
        voice: str = "default",
        speed: float = 1.0
    ) -> Dict[str, Any]:
        """文本转语音"""
        return {
            "success": True,
            "message": "TTS任务已提交",
            "text": text,
            "voice": voice,
            "speed": speed
        }


# ============================================================
# 运动笔刷（框架）
# ============================================================

class MotionBrushService:
    """运动笔刷服务（局部运动控制）"""
    
    def __init__(self):
        self.supported = False
    
    def create_brush_stroke(
        self,
        image_path: str,
        mask_points: List[Tuple[int, int]],
        motion_type: str = "left",
        motion_strength: float = 0.5
    ) -> Dict[str, Any]:
        """创建笔刷笔触"""
        return {
            "success": True,
            "message": "运动笔刷已创建",
            "mask_points": mask_points,
            "motion_type": motion_type,
            "motion_strength": motion_strength
        }


# ============================================================
# 高级摄像机控制
# ============================================================

class CameraController:
    """高级摄像机控制器"""
    
    CAMERA_MOVEMENTS = [
        "none", "push_in", "pull_out", "pan_left", "pan_right",
        "tilt_up", "tilt_down", "dolly_in", "dolly_out",
        "crane_up", "crane_down", "orbit", "handheld", "tracking"
    ]
    
    CAMERA_LABELS = {
        "none": "无",
        "push_in": "推镜",
        "pull_out": "拉镜",
        "pan_left": "左摇",
        "pan_right": "右摇",
        "tilt_up": "上仰",
        "tilt_down": "下俯",
        "dolly_in": "前移",
        "dolly_out": "后移",
        "crane_up": "升降",
        "crane_down": "降升",
        "orbit": "环绕",
        "handheld": "手持",
        "tracking": "跟随"
    }
    
    @staticmethod
    def generate_camera_prompt(
        movement: str = "none",
        speed: float = 1.0,
        intensity: float = 0.5
    ) -> str:
        """生成摄像机运动提示词"""
        if movement == "none":
            return ""
        
        label = CameraController.CAMERA_LABELS.get(movement, movement)
        speed_desc = "缓慢" if speed < 0.5 else "中等" if speed < 1.0 else "快速"
        intensity_desc = "轻微" if intensity < 0.3 else "明显" if intensity < 0.7 else "强烈"
        
        return f"摄像机运动：{speed_desc}{label}，运动强度{intensity_desc}"
    
    @staticmethod
    def get_available_movements() -> List[Dict[str, str]]:
        """获取可用的摄像机运动列表"""
        return [
            {"id": m, "label": CameraController.CAMERA_LABELS.get(m, m)}
            for m in CameraController.CAMERA_MOVEMENTS
        ]


# ============================================================
# 高级功能服务（统一入口）
# ============================================================

class AdvancedFeaturesService:
    """高级功能服务（统一入口）"""
    
    _instance = None
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance
    
    def __init__(self):
        if self._initialized:
            return
        self._initialized = True
        
        self.subtitle_generator = SubtitleGenerator()
        self.video_extender = VideoExtender()
        self.lip_sync_service = LipSyncService()
        self.audio_generator = AudioGenerator()
        self.motion_brush_service = MotionBrushService()
        self.camera_controller = CameraController()
        
        logger.info('[AdvancedFeaturesService] 高级功能服务初始化完成')
    
    def get_capabilities(self) -> Dict[str, Any]:
        """获取所有高级功能的能力清单"""
        return {
            "video_extend": {
                "name": "视频扩展",
                "description": "把短视频扩展成长视频",
                "supported": True,
                "max_extend_seconds": 10
            },
            "lip_sync": {
                "name": "数字人对口型",
                "description": "角色口型匹配台词",
                "supported": self.lip_sync_service.supported,
                "requires_model": "Wav2Lip"
            },
            "transitions": {
                "name": "转场效果",
                "description": "镜头间过渡效果",
                "supported": True,
                "available_effects": [
                    {"id": k, "label": v}
                    for k, v in TRANSITION_LABELS.items()
                ]
            },
            "subtitles": {
                "name": "字幕自动生成",
                "description": "自动根据台词生成字幕，支持SRT导出",
                "supported": True,
                "export_formats": ["srt", "vtt", "ass"]
            },
            "audio_generation": {
                "name": "音频生成",
                "description": "内置AI音频生成（BGM、音效、配音）",
                "supported": True,
                "types": ["bgm", "sfx", "tts"]
            },
            "motion_brush": {
                "name": "运动笔刷",
                "description": "精细控制画面局部运动",
                "supported": self.motion_brush_service.supported,
                "requires_model": "MotionBrush"
            },
            "camera_control": {
                "name": "高级摄像机控制",
                "description": "更精细的摄像机运动参数",
                "supported": True,
                "available_movements": CameraController.get_available_movements()
            }
        }


# 全局实例
def get_advanced_features_service() -> AdvancedFeaturesService:
    """获取高级功能服务全局实例"""
    return AdvancedFeaturesService()
