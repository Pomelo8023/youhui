# -*- coding: utf-8 -*-
"""
纯逻辑模块：AI提示词自动化优化器

功能：
1. 提示词质量评分（6个维度，0-100分）
2. 自动优化建议（缺失元素检测、冗余词检测、负面提示词生成）
3. 一键优化（结构化重写，保留核心意图）
4. 风格迁移（电影感/动漫/写实/赛博朋克等风格模板）
5. 提示词压缩（去除冗余，保留关键信息）

不依赖LLM也能做基础评分和建议；LLM可用时做深度优化。
"""

import re
import logging
from dataclasses import dataclass, field
from typing import List, Dict, Tuple, Optional

logger = logging.getLogger(__name__)


# ============================================================
# 提示词元素关键词库
# ============================================================

# 主体描述关键词
SUBJECT_KEYWORDS = {
    "人物": ["人物", "女孩", "男孩", "男人", "女人", "角色", "主角", "少女", "少年", "战士", "法师", "robot", "girl", "boy", "man", "woman", "character", "person"],
    "动物": ["猫", "狗", "龙", "鸟", "马", "狼", "虎", "动物", "creature", "animal", "dragon", "wolf"],
    "物体": ["剑", "枪", "车", "船", "飞机", "建筑", "城堡", "sword", "gun", "car", "building", "castle"],
    "场景": ["城市", "森林", "海洋", "山", "沙漠", "太空", "房间", "街道", "city", "forest", "ocean", "mountain", "desert", "space", "room", "street"],
}

# 镜头语言关键词
CAMERA_KEYWORDS = [
    "特写", "近景", "中景", "全景", "远景", "俯拍", "仰拍", "平视",
    "推镜", "拉镜", "摇镜", "移镜", "跟镜", "升降", "环绕", "变焦",
    "慢镜头", "快镜头", "延时", "定格", "主观视角", "过肩",
    "close-up", "medium shot", "wide shot", "pan", "tilt", "dolly", "tracking", "zoom",
    "slow motion", "aerial", "bird's eye", "low angle", "high angle",
]

# 光影关键词
LIGHTING_KEYWORDS = [
    "自然光", "逆光", "侧光", "顶光", "底光", "伦勃朗光", "蝴蝶光",
    "黄金时刻", "蓝调时刻", "正午阳光", "阴天", "月光", "烛光", "霓虹",
    "体积光", "丁达尔效应", "光晕", "阴影", "高光", "反射",
    "natural light", "backlight", "rim light", "golden hour", "blue hour",
    "neon", "volumetric lighting", "cinematic lighting", "soft light", "hard light",
]

# 画面质感关键词
TEXTURE_KEYWORDS = [
    "电影感", "胶片", "颗粒", "锐化", "模糊", "景深", "散景", "HDR",
    "8K", "4K", "超高清", "细节丰富", "写实", "油画", "水彩", "赛璐璐",
    "cinematic", "film grain", "bokeh", "depth of field", "photorealistic",
    "hyperdetailed", "8k", "4k", "masterpiece", "best quality",
]

# 动作/动态关键词
ACTION_KEYWORDS = [
    "奔跑", "跳跃", "飞行", "战斗", "旋转", "坠落", "上升", "下降",
    "挥手", "转头", "微笑", "哭泣", "呐喊", "凝视", "行走", "站立",
    "running", "jumping", "flying", "fighting", "falling", "walking",
    "dancing", "explosion", "moving", "action",
]

# 氛围/情绪关键词
MOOD_KEYWORDS = [
    "紧张", "宁静", "悲伤", "欢乐", "恐怖", "浪漫", "史诗", "神秘",
    "温暖", "寒冷", "孤独", "希望", "绝望", "热血", "治愈", "压抑",
    "tense", "peaceful", "sad", "happy", "scary", "romantic", "epic",
    "mysterious", "warm", "cold", "lonely", "hopeful", "dramatic",
]

# 冗余/低价值词（应去除或替换）
REDUNDANT_WORDS = [
    "非常", "十分", "特别", "超级", "很", "极其", "相当", "比较",
    "一个", "这个", "那个", "一些", "有点", "稍微",
    "好看", "漂亮", "美丽", "帅气", "酷", "牛逼",
    "very", "really", "super", "quite", "beautiful", "nice", "good",
]

# 风格模板
STYLE_TEMPLATES = {
    "cinematic": {
        "name": "电影感",
        "prefix": "电影级画面，",
        "suffix": "，电影感构图，胶片颗粒，2.35:1宽画幅，专业调色",
        "keywords": ["cinematic", "film grain", "anamorphic", "color graded", "shallow depth of field"],
    },
    "anime": {
        "name": "动漫风",
        "prefix": "日系动漫风格，",
        "suffix": "，赛璐璐上色，精美线稿，动漫渲染，京都动画风格",
        "keywords": ["anime style", "cel shading", "detailed lineart", "kyoto animation"],
    },
    "realistic": {
        "name": "写实摄影",
        "prefix": "超写实摄影，",
        "suffix": "，8K超高清，专业单反拍摄，RAW格式，自然色彩",
        "keywords": ["photorealistic", "8k", "DSLR", "natural colors", "sharp focus"],
    },
    "cyberpunk": {
        "name": "赛博朋克",
        "prefix": "赛博朋克风格，",
        "suffix": "，霓虹灯光，雨夜街道，高科技低生活，未来都市，紫蓝色调",
        "keywords": ["cyberpunk", "neon lights", "rainy street", "futuristic", "purple blue tone"],
    },
    "watercolor": {
        "name": "水彩画",
        "prefix": "水彩画风格，",
        "suffix": "，柔和晕染，透明质感，手绘笔触，淡雅色彩",
        "keywords": ["watercolor", "soft wash", "transparent", "hand-painted", "pastel colors"],
    },
    "oil_painting": {
        "name": "油画",
        "prefix": "古典油画风格，",
        "suffix": "，厚重笔触，丰富色彩层次，伦勃朗光影，博物馆级画质",
        "keywords": ["oil painting", "thick brushstrokes", "rembrandt lighting", "museum quality"],
    },
    "chinese_ink": {
        "name": "中国水墨",
        "prefix": "中国水墨画风格，",
        "suffix": "，留白意境，毛笔笔触，山水意境，淡雅墨色",
        "keywords": ["chinese ink painting", "negative space", "brush stroke", "shan shui"],
    },
    "pixel_art": {
        "name": "像素风",
        "prefix": "像素艺术风格，",
        "suffix": "，16-bit像素，复古游戏风，有限色板，清晰像素边缘",
        "keywords": ["pixel art", "16-bit", "retro game", "limited palette"],
    },
}


# ============================================================
# 数据结构
# ============================================================

@dataclass
class PromptScore:
    """提示词质量评分"""
    total: int = 0  # 总分0-100
    subject: int = 0  # 主体描述 0-20
    camera: int = 0  # 镜头语言 0-15
    lighting: int = 0  # 光影效果 0-15
    texture: int = 0  # 画面质感 0-15
    action: int = 0  # 动作动态 0-15
    mood: int = 0  # 氛围情绪 0-10
    structure: int = 0  # 结构完整 0-10
    grade: str = ""  # S/A/B/C/D
    word_count: int = 0


@dataclass
class OptimizationSuggestion:
    """优化建议"""
    category: str  # missing_element / redundant / negative / structure / style
    severity: str  # high / medium / low
    title: str
    description: str
    suggestion: str  # 具体建议


@dataclass
class OptimizationResult:
    """优化结果"""
    original: str
    optimized: str
    score_before: PromptScore
    score_after: PromptScore
    suggestions: List[OptimizationSuggestion]
    negative_prompt: str
    style_applied: Optional[str] = None
    changes: List[str] = field(default_factory=list)


# ============================================================
# 评分引擎
# ============================================================

def score_prompt(prompt: str) -> PromptScore:
    """
    对提示词进行6维度质量评分

    评分逻辑：
    - 主体描述(20分)：是否有明确的主体，描述是否具体
    - 镜头语言(15分)：是否有景别/运镜/视角
    - 光影效果(15分)：是否有光源/时间/光影风格
    - 画面质感(15分)：是否有画质/风格/渲染描述
    - 动作动态(15分)：是否有动作/运动/变化
    - 氛围情绪(10分)：是否有情绪/氛围/色调
    - 结构完整(10分)：长度适中，元素分布合理
    """
    if not prompt or not prompt.strip():
        return PromptScore(total=0, grade="D", word_count=0)

    text = prompt.lower()
    words = len(prompt)
    score = PromptScore(word_count=words)

    # 1. 主体描述 (0-20)
    subject_hits = 0
    for category, keywords in SUBJECT_KEYWORDS.items():
        if any(k.lower() in text for k in keywords):
            subject_hits += 1
    # 有主体+5，主体类别多+5，描述长度足够+10
    score.subject = min(20, subject_hits * 5 + (min(words, 100) // 20 if words > 20 else 0))

    # 2. 镜头语言 (0-15)
    camera_hits = sum(1 for k in CAMERA_KEYWORDS if k.lower() in text)
    score.camera = min(15, camera_hits * 5)

    # 3. 光影效果 (0-15)
    light_hits = sum(1 for k in LIGHTING_KEYWORDS if k.lower() in text)
    score.lighting = min(15, light_hits * 5)

    # 4. 画面质感 (0-15)
    texture_hits = sum(1 for k in TEXTURE_KEYWORDS if k.lower() in text)
    score.texture = min(15, texture_hits * 5)

    # 5. 动作动态 (0-15)
    action_hits = sum(1 for k in ACTION_KEYWORDS if k.lower() in text)
    score.action = min(15, action_hits * 5)

    # 6. 氛围情绪 (0-10)
    mood_hits = sum(1 for k in MOOD_KEYWORDS if k.lower() in text)
    score.mood = min(10, mood_hits * 3)

    # 7. 结构完整 (0-10)
    # 50-300字最佳，太短太长都扣分
    if 50 <= words <= 300:
        score.structure = 10
    elif 30 <= words < 50:
        score.structure = 6
    elif 300 < words <= 500:
        score.structure = 7
    elif words < 30:
        score.structure = 3
    else:
        score.structure = 4

    score.total = score.subject + score.camera + score.lighting + score.texture + score.action + score.mood + score.structure

    # 等级
    if score.total >= 85:
        score.grade = "S"
    elif score.total >= 70:
        score.grade = "A"
    elif score.total >= 55:
        score.grade = "B"
    elif score.total >= 40:
        score.grade = "C"
    else:
        score.grade = "D"

    return score


# ============================================================
# 建议生成
# ============================================================

def generate_suggestions(prompt: str, score: PromptScore) -> List[OptimizationSuggestion]:
    """根据评分生成具体优化建议"""
    suggestions = []
    text = prompt.lower()

    # 缺失元素建议
    if score.subject < 10:
        suggestions.append(OptimizationSuggestion(
            category="missing_element", severity="high",
            title="主体描述不足",
            description=f"主体描述仅{score.subject}/20分，缺少明确的主体或描述过于简单",
            suggestion="添加具体的主体描述：外貌特征、服装、表情、姿态，例如'一个穿着黑色风衣的年轻女子，短发，眼神坚定'"
        ))
    if score.camera < 8:
        suggestions.append(OptimizationSuggestion(
            category="missing_element", severity="high",
            title="缺少镜头语言",
            description=f"镜头语言仅{score.camera}/15分，没有景别和运镜描述",
            suggestion="添加镜头描述：景别（特写/中景/全景）+ 运镜（推/拉/摇/移）+ 视角（俯拍/仰拍/平视）"
        ))
    if score.lighting < 8:
        suggestions.append(OptimizationSuggestion(
            category="missing_element", severity="medium",
            title="缺少光影描述",
            description=f"光影效果仅{score.lighting}/15分，画面可能平淡无层次",
            suggestion="添加光影描述：光源类型（自然光/逆光/霓虹）+ 时间（黄金时刻/夜晚）+ 效果（体积光/丁达尔）"
        ))
    if score.texture < 8:
        suggestions.append(OptimizationSuggestion(
            category="missing_element", severity="medium",
            title="缺少画质风格",
            description=f"画面质感仅{score.texture}/15分，没有明确的风格和画质要求",
            suggestion="添加画质描述：'电影感，8K超高清，胶片颗粒，浅景深'或选择一个风格模板"
        ))
    if score.action < 8:
        suggestions.append(OptimizationSuggestion(
            category="missing_element", severity="low",
            title="缺少动态描述",
            description=f"动作动态仅{score.action}/15分，画面可能偏静态",
            suggestion="添加动作描述：主体在做什么（奔跑/旋转/凝视），环境有什么动态（风吹/水流/爆炸）"
        ))
    if score.mood < 5:
        suggestions.append(OptimizationSuggestion(
            category="missing_element", severity="low",
            title="缺少氛围情绪",
            description=f"氛围情绪仅{score.mood}/10分，画面缺少情感基调",
            suggestion="添加氛围描述：情绪（紧张/宁静/史诗）+ 色调（暖黄/冷蓝/高对比）"
        ))

    # 冗余词检测
    found_redundant = [w for w in REDUNDANT_WORDS if w in text]
    if found_redundant:
        suggestions.append(OptimizationSuggestion(
            category="redundant", severity="medium",
            title="存在冗余修饰词",
            description=f"检测到{len(found_redundant)}个低价值修饰词：{', '.join(found_redundant[:5])}",
            suggestion="删除'非常/很/好看'等空泛修饰，用具体描述替代，例如'非常好看'→'五官精致，皮肤细腻'"
        ))

    # 结构建议
    if score.word_count < 30:
        suggestions.append(OptimizationSuggestion(
            category="structure", severity="high",
            title="提示词过短",
            description=f"仅{score.word_count}字，AI可参考的信息太少",
            suggestion="扩写到80-200字，补充主体、场景、镜头、光影、动作、氛围6个维度"
        ))
    elif score.word_count > 500:
        suggestions.append(OptimizationSuggestion(
            category="structure", severity="medium",
            title="提示词过长",
            description=f"{score.word_count}字，可能包含重复信息，AI注意力分散",
            suggestion="压缩到200-300字，去除重复描述，保留最关键的视觉元素"
        ))

    # 负面提示词建议
    neg = generate_negative_prompt(prompt)
    if neg:
        suggestions.append(OptimizationSuggestion(
            category="negative", severity="low",
            title="建议添加负面提示词",
            description="负面提示词可以显著提升出图质量，排除常见缺陷",
            suggestion=f"负面提示词：{neg}"
        ))

    return suggestions


def generate_negative_prompt(prompt: str) -> str:
    """根据提示词内容生成推荐的负面提示词"""
    base_negatives = [
        "低质量", "模糊", "变形", "多余手指", "多余肢体", "断肢",
        "水印", "文字", "签名", "jpeg压缩", "噪点",
        "low quality", "blurry", "deformed", "extra fingers", "extra limbs",
        "watermark", "text", "signature", "jpeg artifacts",
    ]

    # 根据内容添加特定负面词
    text = prompt.lower()
    if any(k in text for k in ["人物", "女孩", "男孩", "man", "woman", "girl", "boy", "character"]):
        base_negatives.extend(["丑", "不对称眼睛", "畸形脸", "ugly", "asymmetric eyes", "bad anatomy"])
    if any(k in text for k in ["手", "hand", "finger"]):
        base_negatives.extend(["坏手", "手指融合", "bad hands", "fused fingers"])
    if any(k in text for k in ["写实", "摄影", "realistic", "photo"]):
        base_negatives.extend(["卡通", "动漫", "绘画", "cartoon", "anime", "painting", "3d render"])
    if any(k in text for k in ["动漫", "anime", "卡通"]):
        base_negatives.extend(["写实", "照片", "realistic", "photo", "3d"])

    return "，".join(base_negatives[:20])


# ============================================================
# 一键优化（纯逻辑版，不依赖LLM）
# ============================================================

def optimize_prompt(prompt: str, style: Optional[str] = None) -> OptimizationResult:
    """
    一键优化提示词（纯逻辑版）

    优化策略：
    1. 去除冗余修饰词
    2. 补充缺失的核心元素（用通用占位描述）
    3. 应用风格模板（如果指定）
    4. 生成负面提示词
    5. 重新评分对比
    """
    score_before = score_prompt(prompt)
    suggestions = generate_suggestions(prompt, score_before)
    changes = []

    optimized = prompt.strip()

    # 1. 去除冗余词
    for w in REDUNDANT_WORDS:
        pattern = re.compile(re.escape(w), re.IGNORECASE)
        new = pattern.sub("", optimized)
        if new != optimized:
            optimized = new
            changes.append(f"去除冗余词「{w}」")

    # 清理多余空格和标点
    optimized = re.sub(r"\s+", " ", optimized).strip("，,。. ")

    # 2. 补充缺失元素（通用占位）
    text = optimized.lower()
    additions = []

    if not any(k.lower() in text for k in CAMERA_KEYWORDS):
        additions.append("中景镜头，缓慢推镜")
        changes.append("补充镜头语言")
    if not any(k.lower() in text for k in LIGHTING_KEYWORDS):
        additions.append("自然柔光，黄金时刻")
        changes.append("补充光影描述")
    if not any(k.lower() in text for k in TEXTURE_KEYWORDS):
        additions.append("电影感，8K超高清，浅景深")
        changes.append("补充画质风格")

    if additions:
        optimized = optimized + "，" + "，".join(additions)

    # 3. 应用风格模板
    style_applied = None
    if style and style in STYLE_TEMPLATES:
        tmpl = STYLE_TEMPLATES[style]
        optimized = tmpl["prefix"] + optimized + tmpl["suffix"]
        style_applied = tmpl["name"]
        changes.append(f"应用{tmpl['name']}风格")

    # 4. 生成负面提示词
    negative = generate_negative_prompt(prompt)

    # 5. 重新评分
    score_after = score_prompt(optimized)

    return OptimizationResult(
        original=prompt,
        optimized=optimized,
        score_before=score_before,
        score_after=score_after,
        suggestions=suggestions,
        negative_prompt=negative,
        style_applied=style_applied,
        changes=changes,
    )


# ============================================================
# 提示词压缩
# ============================================================

def compress_prompt(prompt: str, target_ratio: float = 0.6) -> str:
    """
    压缩提示词，保留关键信息

    策略：
    1. 去除冗余修饰词
    2. 合并重复描述
    3. 保留核心视觉元素（主体+动作+场景+关键风格词）
    4. 目标压缩到原长度的target_ratio
    """
    if not prompt or len(prompt) < 50:
        return prompt

    # 去除冗余词
    compressed = prompt
    for w in REDUNDANT_WORDS:
        compressed = re.sub(re.escape(w), "", compressed, flags=re.IGNORECASE)

    # 按逗号/句号分句
    segments = re.split(r"[，,。.；;]", compressed)
    segments = [s.strip() for s in segments if s.strip()]

    # 对每句评分（包含关键词多的保留）
    all_keywords = (CAMERA_KEYWORDS + LIGHTING_KEYWORDS + TEXTURE_KEYWORDS +
                    ACTION_KEYWORDS + MOOD_KEYWORDS +
                    [k for kw in SUBJECT_KEYWORDS.values() for k in kw])

    scored_segments = []
    for seg in segments:
        score = sum(1 for k in all_keywords if k.lower() in seg.lower())
        scored_segments.append((score, seg))

    # 按分数排序，保留高分的
    scored_segments.sort(key=lambda x: x[0], reverse=True)
    target_len = int(len(prompt) * target_ratio)
    kept = []
    current_len = 0
    for score, seg in scored_segments:
        if current_len + len(seg) > target_len and kept:
            break
        kept.append(seg)
        current_len += len(seg) + 1

    # 保持原顺序
    kept_set = set(kept)
    result = [s for s in segments if s in kept_set]

    return "，".join(result)


# ============================================================
# 风格迁移
# ============================================================

def apply_style(prompt: str, style_id: str) -> Tuple[str, str]:
    """
    应用风格模板到提示词

    返回: (优化后的提示词, 风格名称)
    """
    if style_id not in STYLE_TEMPLATES:
        return prompt, ""

    tmpl = STYLE_TEMPLATES[style_id]
    # 避免重复添加前缀
    if not prompt.startswith(tmpl["prefix"]):
        result = tmpl["prefix"] + prompt.strip("，,。. ") + tmpl["suffix"]
    else:
        result = prompt
    return result, tmpl["name"]


def list_styles() -> List[Dict[str, str]]:
    """列出所有可用风格"""
    return [
        {"id": sid, "name": t["name"], "description": t["prefix"].strip("，") + "..." + t["suffix"].strip("，")}
        for sid, t in STYLE_TEMPLATES.items()
    ]


# ============================================================
# LLM深度优化（可选，需要LLM客户端）
# ============================================================

def build_llm_optimize_prompt(original: str, score: PromptScore, style: Optional[str] = None) -> str:
    """
    构建发给LLM的优化请求提示词

    当项目有LLM客户端时，可以用这个prompt调用LLM做深度优化。
    返回的是给LLM的user_prompt内容。
    """
    weak_areas = []
    if score.subject < 10: weak_areas.append("主体描述")
    if score.camera < 8: weak_areas.append("镜头语言")
    if score.lighting < 8: weak_areas.append("光影效果")
    if score.texture < 8: weak_areas.append("画面质感")
    if score.action < 8: weak_areas.append("动作动态")
    if score.mood < 5: weak_areas.append("氛围情绪")

    style_text = f"\n目标风格：{STYLE_TEMPLATES[style]['name']}" if style in STYLE_TEMPLATES else ""

    return f"""你是一个专业的AI视频/图片提示词优化专家。

原始提示词：
{original}

当前评分：{score.total}/100（{score.grade}级）
薄弱维度：{', '.join(weak_areas) if weak_areas else '无明显薄弱项'}
{style_text}

请优化这个提示词，要求：
1. 保留原始核心意图和主体
2. 重点补强薄弱维度：{', '.join(weak_areas[:3]) if weak_areas else '整体提升'}
3. 补充具体的视觉细节（外貌/服装/场景/光影/运镜）
4. 去除空泛修饰词（非常/很/好看等），用具体描述替代
5. 长度控制在100-250字
6. 直接输出优化后的提示词，不要解释，不要加引号"""
