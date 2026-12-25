# -*- coding: utf-8 -*-
"""
柚绘 - 角色卡提取器
从剧本/小说中自动提取：角色卡（外貌/服装/性格/声音）、场景表、道具表。
使用LLM分析文本，输出结构化数据，为后续一致性锁定提供基础。
"""
import json
import re
import logging
from typing import List, Dict, Optional, Any
from dataclasses import dataclass, field, asdict

logger = logging.getLogger(__name__)


@dataclass
class CharacterCard:
    """角色卡 - 一致性锁定的核心数据"""
    name: str
    appearance: str = ""           # 外貌描述（脸型/发型/眼睛/身材等）
    clothing: str = ""             # 服装描述
    personality: str = ""          # 性格特征
    voice_description: str = ""    # 声音特征（用于TTS音色选择）
    age: str = ""                  # 年龄
    gender: str = ""               # 性别
    role_type: str = "supporting"  # protagonist / supporting / antagonist / narrator
    reference_images: List[str] = field(default_factory=list)  # 参考图路径列表
    voice_id: str = ""             # 绑定的TTS声音ID
    color_tag: str = ""            # 标识色（前端显示用）
    inferred: bool = False          # 该角色的设定是否由模型推断（剧本没写死）

    def to_prompt(self) -> str:
        """生成图像提示词用的角色描述"""
        parts = []
        if self.appearance:
            parts.append(self.appearance)
        if self.clothing:
            parts.append(f"wearing {self.clothing}")
        if self.age:
            parts.append(f"{self.age} years old")
        if self.gender:
            parts.append(self.gender)
        return ", ".join(parts)

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class SceneCard:
    """场景卡"""
    name: str
    location: str = ""        # 地点描述
    time_of_day: str = ""     # 时间（白天/夜晚/黄昏等）
    atmosphere: str = ""      # 氛围
    reference_image: str = "" # 场景参考图
    appearing_characters: List[str] = field(default_factory=list)
    inferred: bool = False

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class PropCard:
    """道具卡"""
    name: str
    description: str = ""
    appearance: str = ""     # 外观描述（用于图像生成）
    reference_image: str = ""
    important: bool = False  # 是否关键道具（需要一致性锁定）

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class ExtractionResult:
    """提取结果"""
    characters: List[CharacterCard] = field(default_factory=list)
    scenes: List[SceneCard] = field(default_factory=list)
    props: List[PropCard] = field(default_factory=list)
    summary: str = ""
    raw_response: str = ""

    def to_dict(self) -> dict:
        return {
            "characters": [c.to_dict() for c in self.characters],
            "scenes": [s.to_dict() for s in self.scenes],
            "props": [p.to_dict() for p in self.props],
            "summary": self.summary,
        }


# 模型爱写的废话，出现就当没填
_EMPTY_WORDS = {"未描述", "不详", "未知", "无", "none", "null", "n/a", "na", "空", "暂无", "未提及", "未说明"}


def _clean_field(value) -> str:
    if value is None:
        return ""
    text = str(value).strip()
    if not text or text.lower() in _EMPTY_WORDS:
        return ""
    return text


class CharacterExtractor:
    """角色卡提取器"""

    def __init__(self, llm_client=None):
        """
        Args:
            llm_client: LLM客户端，需要有chat(messages)方法。如果为None，使用Agnes Text API。
        """
        self.llm_client = llm_client

    def _build_prompt(self, script_text: str) -> str:
        """构建提取提示词

        踩过的坑：模型只肯给名字，外貌/服装/声音一律返回「未描述」，
        导致分析出来还要手填一遍。所以这里把「不许留空」写死成硬约束，
        并要求它把推断内容标 inferred，让前端知道哪些是猜的。
        """
        return f"""你是一个专业的短剧剧本分析师。根据剧本生成可以直接进入制作的资产草案。

【绝对禁止】
- 任何字段都不得输出「未描述」「不详」「未知」「无」「null」「空字符串」。
- 剧本没写死的，就按人物设定合理推断，并把该角色/场景的 inferred 标记为 true。
- 只输出 JSON，不要解释、不要 markdown 代码块。

【角色要求】
1. 每个有台词或有重要动作的角色输出一条，名字用剧本里的原文，不要加括号或标点。
2. appearance 必须具体到镜头能用：脸型、发型长度与颜色、眼睛形状、身高体态、肤色气质，
   20~40 字，例如「二十出头，黑色及肩直发，丹凤眼，皮肤偏白，身形清瘦」。
3. clothing 写清款式+颜色+材质，例如「米白色针织开衫，黑色阔腿裤」。
4. personality 用两三个词 + 一句行为倾向，例如「克制、护短，生气时反而更平静」。
5. voice_description 供 TTS 选音，写音色+语速+情绪底色，例如「女声，偏低偏冷，语速慢，尾音下沉」。
6. age 写数字或区间（如「24」「20-25」）；gender 只能是 male / female / other。
7. role_type 只能是 protagonist / supporting / antagonist / narrator。
8. 同一角色在全剧只出现一次，用剧本中最常用的称呼。

【场景要求】
1. 每个实际发生的空间输出一条；剧本里的「第一场/【咖啡馆】」这类场次标题不算场景，要把地点抽出来。
2. location 写具体地点与显著陈设；time_of_day 写白天/夜晚/黄昏等；
   atmosphere 写光线、色调、情绪，例如「顶灯只有一盏，冷白，空气里飘着雨味」。
3. name 用 6 字以内的短名（如「天台」「咖啡馆」），方便 @ 引用。

【道具要求】
只提取推动剧情的道具（合同、手机、戒指），没有就给空数组，不要硬凑。

【输出格式】
{{
  "summary": "剧情简介（50字以内）",
  "characters": [
    {{
      "name": "林晚",
      "appearance": "…",
      "clothing": "…",
      "personality": "…",
      "voice_description": "…",
      "age": "24",
      "gender": "female",
      "role_type": "protagonist",
      "inferred": false
    }}
  ],
  "scenes": [
    {{
      "name": "天台",
      "location": "…",
      "time_of_day": "夜晚",
      "atmosphere": "…",
      "appearing_characters": ["林晚"],
      "inferred": false
    }}
  ],
  "props": [
    {{ "name": "合同", "description": "…", "appearance": "…", "important": true }}
  ]
}}

剧本文本：
{script_text[:8000]}
"""

    def _parse_response(self, response: str) -> ExtractionResult:
        """解析LLM响应"""
        result = ExtractionResult(raw_response=response)
        try:
            # 尝试提取JSON
            json_match = re.search(r'\{[\s\S]*\}', response)
            if json_match:
                data = json.loads(json_match.group(0))
                result.summary = data.get("summary", "")

                for idx, ch in enumerate(data.get("characters", [])):
                    # 第一个角色默认为主角，其余为配角（LLM未明确指定时）
                    default_role = "protagonist" if idx == 0 else "supporting"
                    card = CharacterCard(
                        name=_clean_field(ch.get("name", "未知")) or "未知",
                        appearance=_clean_field(ch.get("appearance")),
                        clothing=_clean_field(ch.get("clothing")),
                        personality=_clean_field(ch.get("personality")),
                        voice_description=_clean_field(ch.get("voice_description")),
                        age=str(ch.get("age", "") or ""),
                        gender=_clean_field(ch.get("gender")) or "other",
                        role_type=ch.get("role_type", default_role),
                        inferred=bool(ch.get("inferred", False)),
                    )
                    # 模型说没推断，但字段是空的 —— 实际上还是得手填，标出来
                    if not card.appearance or not card.voice_description:
                        card.inferred = True
                    result.characters.append(card)

                for sc in data.get("scenes", []):
                    scene = SceneCard(
                        name=_clean_field(sc.get("name", "未知场景")) or "未知场景",
                        location=_clean_field(sc.get("location")),
                        time_of_day=_clean_field(sc.get("time_of_day")),
                        atmosphere=_clean_field(sc.get("atmosphere")),
                        appearing_characters=sc.get("appearing_characters", []) or [],
                        inferred=bool(sc.get("inferred", False)),
                    )
                    result.scenes.append(scene)

                for pr in data.get("props", []):
                    prop = PropCard(
                        name=pr.get("name", "未知道具"),
                        description=pr.get("description", ""),
                        appearance=pr.get("appearance", ""),
                        important=pr.get("important", False),
                    )
                    result.props.append(prop)
            else:
                logger.warning("未在响应中找到JSON")
        except json.JSONDecodeError as e:
            logger.error(f"解析LLM响应失败: {e}")
            logger.error(f"原始响应: {response[:500]}")
        return result

    def extract(self, script_text: str) -> ExtractionResult:
        """
        从剧本中提取角色卡、场景卡、道具卡。

        Args:
            script_text: 剧本/小说文本

        Returns:
            ExtractionResult 包含角色、场景、道具
        """
        if not script_text or not script_text.strip():
            return ExtractionResult(summary="空文本")

        prompt = self._build_prompt(script_text)

        try:
            if self.llm_client:
                response = self.llm_client.chat([
                    {"role": "system", "content": "你是一个专业的剧本分析专家，只输出JSON。"},
                    {"role": "user", "content": prompt}
                ])
            else:
                # 使用Agnes Text API
                from adapters.agnes_text_adapter import AgnesTextAdapter
                from utils.key_pool import get_key_pool
                pool = get_key_pool()
                api_key = pool.get_current_key()
                if not api_key:
                    raise RuntimeError("没有可用的API密钥，请先在设置中添加密钥")
                adapter = AgnesTextAdapter(api_key=api_key)
                response = adapter.simple_chat(prompt, system_prompt="你是一个专业的剧本分析专家，只输出JSON。", max_tokens=4000)

            result = self._parse_response(response)
            logger.info(f"提取完成: {len(result.characters)}个角色, {len(result.scenes)}个场景, {len(result.props)}个道具")
            return result
        except Exception as e:
            logger.error(f"角色提取失败: {e}")
            return ExtractionResult(summary=f"提取失败: {str(e)}")

    def extract_with_fallback(self, script_text: str) -> ExtractionResult:
        """带兜底的提取：LLM失败时用正则简单提取角色名"""
        result = self.extract(script_text)
        if not result.characters:
            # 兜底：用正则提取可能的角色名（对话格式：角色名：台词）
            logger.info("LLM提取失败，使用正则兜底提取角色名")
            names = set()
            for match in re.finditer(r'^([\u4e00-\u9fffA-Za-z]{2,4})[：:]', script_text, re.MULTILINE):
                name = match.group(1)
                if name not in ('旁白', '解说', '字幕', '场景', '时间', '地点'):
                    names.add(name)
            for name in list(names)[:10]:
                result.characters.append(CharacterCard(
                    name=name,
                    role_type="supporting",
                ))
        return result


# 全局单例
_extractor: Optional[CharacterExtractor] = None


def get_character_extractor() -> CharacterExtractor:
    global _extractor
    if _extractor is None:
        _extractor = CharacterExtractor()
    return _extractor
