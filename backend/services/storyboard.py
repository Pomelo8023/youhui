# -*- coding: utf-8 -*-
"""
柚绘 - 智能分镜/故事板服务
AI自动从剧本/创意生成分镜脚本
"""

from utils.logger import get_logger
logger = get_logger("services.storyboard")


import os
import json
import re
from typing import Optional, List, Dict, Any
from dataclasses import dataclass, field


@dataclass
class StoryboardShot:
    """分镜条目"""
    index: int
    shot_type: str = "中景"  # 景别
    camera_movement: str = "无"  # 运镜
    camera_angle: str = "平视"  # 视角
    duration: float = 5.0  # 时长
    prompt: str = ""  # 画面描述
    dialogue: str = ""  # 台词/旁白
    characters: List[str] = field(default_factory=list)  # 出场角色
    scene: str = ""  # 场景
    transition: str = "none"  # 转场
    notes: str = ""  # 备注


class StoryboardGenerator:
    """智能分镜生成器"""
    
    def __init__(self):
        self.supported_shot_types = [
            "大特写", "特写", "近景", "中景", "全景", "远景"
        ]
        self.supported_camera_movements = [
            "无", "推镜", "拉镜", "左摇", "右摇", "上仰", "下俯",
            "前移", "后移", "环绕", "手持", "跟随"
        ]
    
    def generate_from_script(
        self,
        script: str,
        style: str = "cinematic",
        shot_count: int = 10,
        duration_per_shot: float = 5.0
    ) -> List[StoryboardShot]:
        """
        从剧本生成分镜（本地规则版，不需要LLM）
        :param script: 剧本文本
        :param style: 风格
        :param shot_count: 分镜数量
        :param duration_per_shot: 每镜时长
        :return: 分镜列表
        """
        shots = []
        
        # 按段落/句子拆分剧本
        paragraphs = self._split_script(script)
        
        # 为每个段落生成一个分镜
        for i, para in enumerate(paragraphs[:shot_count]):
            shot = StoryboardShot(
                index=i + 1,
                duration=duration_per_shot,
                prompt=para.get('description', ''),
                dialogue=para.get('dialogue', ''),
                characters=para.get('characters', []),
                scene=para.get('scene', ''),
                shot_type=self._select_shot_type(i, len(paragraphs)),
                camera_movement=self._select_camera_movement(i),
                transition="fade" if i > 0 else "none"
            )
            shots.append(shot)
        
        return shots
    
    def generate_prompt_for_llm(
        self,
        script: str,
        style: str = "cinematic",
        shot_count: int = 10
    ) -> str:
        """
        生成给LLM的提示词（用于调用Agnes等LLM）
        """
        return f"""你是一个专业的影视分镜师。请根据以下剧本生成{shot_count}个分镜。

剧本：
{script}

风格：{style}

请按以下JSON格式输出（不要输出其他内容）：
{{
  "shots": [
    {{
      "index": 1,
      "shot_type": "中景",
      "camera_movement": "推镜",
      "camera_angle": "平视",
      "duration": 5,
      "prompt": "画面描述...",
      "dialogue": "台词...",
      "characters": ["角色1"],
      "scene": "场景描述",
      "transition": "fade"
    }}
  ]
}}

要求：
1. 每个分镜的画面描述要详细、专业，包含主体、动作、场景、光影、氛围
2. 景别从：大特写、特写、近景、中景、全景、远景 中选择
3. 运镜从：无、推镜、拉镜、左摇、右摇、上仰、下俯、环绕、手持、跟随 中选择
4. 转场从：none、fade、crossfade、slide_left、slide_right、zoom_in、zoom_out、blur 中选择
5. 分镜之间要有逻辑连贯性，像电影一样叙事
"""
    
    def parse_llm_response(self, response: str) -> List[StoryboardShot]:
        """解析LLM返回的分镜JSON"""
        try:
            # 提取JSON部分
            json_match = re.search(r'\{[\s\S]*\}', response)
            if not json_match:
                return []
            
            data = json.loads(json_match.group())
            shots_data = data.get('shots', [])
            
            shots = []
            for i, sd in enumerate(shots_data):
                shot = StoryboardShot(
                    index=sd.get('index', i + 1),
                    shot_type=sd.get('shot_type', '中景'),
                    camera_movement=sd.get('camera_movement', '无'),
                    camera_angle=sd.get('camera_angle', '平视'),
                    duration=float(sd.get('duration', 5.0)),
                    prompt=sd.get('prompt', ''),
                    dialogue=sd.get('dialogue', ''),
                    characters=sd.get('characters', []),
                    scene=sd.get('scene', ''),
                    transition=sd.get('transition', 'none')
                )
                shots.append(shot)
            
            return shots
        except Exception as e:
            logger.error(f"[StoryboardGenerator] 解析LLM响应失败: {e}")
            return []
    
    def _split_script(self, script: str) -> List[Dict[str, Any]]:
        """拆分剧本为段落：丢掉场次标题、不在引号中间断句、残句并回上一镜"""
        scene_hint = ''
        blocks: List[str] = []

        for raw_line in script.splitlines():
            line = raw_line.strip()
            if not line:
                continue
            # 【第1集 ...】这类是场次/集标题，当场景提示用，不单独成镜
            head = re.match(r'^[【\[《]\s*(.+?)\s*[】\]》]\s*$', line)
            if head:
                scene_hint = head.group(1).strip()
                continue
            # 行首的场次编号：01 便利店 夜
            line = re.sub(r'^\d{1,2}[\.、\s]+', '', line)
            if not line:
                continue
            for seg in self._split_sentences(line):
                seg = seg.strip(' ，,、;；')
                if len(seg) < 2:
                    continue
                blocks.append(seg)

        # 太短的残句（"别回家" 被切开的后半截）并回上一镜，避免出现只剩标点的镜头
        merged: List[str] = []
        for seg in blocks:
            if merged and len(seg) <= 6:
                merged[-1] = f'{merged[-1]}，{seg}'
            else:
                merged.append(seg)

        result = []
        for part in merged:
            dialogue_match = re.search(r'[「『"“](.*?)[」』"”]', part)
            dialogue = dialogue_match.group(1).strip() if dialogue_match else ''
            description = re.sub(r'[「『"“].*?[」』"”]', '', part).strip(' ，,')
            # "男人低声说："这种只剩说话动作的镜头，把台词并回画面描述，否则生图没有内容
            if dialogue and (not description or re.search(r'(说|道|问|喊|叫)[：:]?$', description)):
                description = f'{description.rstrip("：:")}{dialogue}'
            # 整句都是台词时，画面描述退回用台词，避免空镜
            result.append({
                'description': description or dialogue or part,
                'dialogue': dialogue,
                'characters': [],
                'scene': scene_hint,
            })

        return result

    @staticmethod
    def _split_sentences(text: str) -> List[str]:
        """按句号问号感叹号断句，但引号里的内容不拆（台词要完整）"""
        out: List[str] = []
        buf = ''
        depth = 0
        opens = '「『“"'
        closes = '」』”"'
        for ch in text:
            if ch in opens:
                depth += 1
            elif ch in closes and depth > 0:
                depth -= 1
            if ch in '。！？!?' and depth == 0:
                if buf.strip():
                    out.append(buf.strip())
                buf = ''
            else:
                buf += ch
        if buf.strip():
            out.append(buf.strip())
        return out
    
    def _select_shot_type(self, index: int, total: int) -> str:
        """根据分镜位置选择景别"""
        if index == 0:
            return "全景"  # 开场用全景
        elif index == total - 1:
            return "远景"  # 结尾用远景
        elif index % 3 == 0:
            return "特写"  # 每3镜用一个特写
        else:
            return "中景"  # 默认中景
    
    def _select_camera_movement(self, index: int) -> str:
        """根据分镜位置选择运镜"""
        movements = ["无", "推镜", "拉镜", "环绕", "跟随", "手持"]
        return movements[index % len(movements)]
    
    def export_to_json(self, shots: List[StoryboardShot], output_path: str) -> bool:
        """导出分镜为JSON"""
        try:
            data = {
                "version": "1.0",
                "shot_count": len(shots),
                "shots": [
                    {
                        "index": s.index,
                        "shot_type": s.shot_type,
                        "camera_movement": s.camera_movement,
                        "camera_angle": s.camera_angle,
                        "duration": s.duration,
                        "prompt": s.prompt,
                        "dialogue": s.dialogue,
                        "characters": s.characters,
                        "scene": s.scene,
                        "transition": s.transition,
                        "notes": s.notes
                    }
                    for s in shots
                ]
            }
            with open(output_path, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            return True
        except Exception as e:
            logger.error(f"[StoryboardGenerator] 导出JSON失败: {e}")
            return False


# 全局实例
def get_storyboard_generator() -> StoryboardGenerator:
    return StoryboardGenerator()
