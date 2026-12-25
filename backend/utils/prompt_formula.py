# -*- coding: utf-8 -*-
"""
柚绘 - Prompt 公式引导器
六段式公式：Identity + action + setting + camera + lighting + mood
新手不会写 prompt 时自动组装
"""
from typing import Dict, List


# 运镜方式
CAMERA_SHOTS = [
    "特写（CU）", "近景（MCU）", "中景（MS）", "全景（FS）", "远景（ELS）",
    "推镜头（push in）", "拉镜头（pull out）", "摇镜头（pan）",
    "跟镜头（follow）", "环绕（orbit）", "仰拍（low angle）", "俯拍（high angle）",
]

# 光照
LIGHTINGS = [
    "自然光", "晨光", "黄昏光", "霓虹灯光", "烛光", "柔光",
    "硬光", "逆光", "侧光", "顶光", "电影级布光", "低调照明（low key）",
]

# 情绪氛围
MOODS = [
    "紧张", "悲伤", "欢乐", "神秘", "浪漫", "悬疑",
    "热血", "压抑", "希望", "绝望", "平静", "激烈",
]

# 场景
SETTINGS = [
    "现代都市", "古代宫廷", "未来科幻", "乡村田园",
    "雨夜街头", "豪华别墅", "办公室", "学校", "医院",
    "森林", "海边", "沙漠", "雪山",
]


def build_prompt(
    identity: str,
    action: str,
    setting: str = "",
    camera: str = "",
    lighting: str = "",
    mood: str = "",
    extra: str = ""
) -> str:
    """
    六段式公式组装 prompt
    """
    parts = [identity, action]
    if setting:
        parts.append(setting)
    if camera:
        parts.append(camera)
    if lighting:
        parts.append(lighting)
    if mood:
        parts.append(mood)
    if extra:
        parts.append(extra)
    return "，".join(parts)


def get_options() -> Dict[str, List[str]]:
    """返回所有可选项，给前端用"""
    return {
        "camera": CAMERA_SHOTS,
        "lighting": LIGHTINGS,
        "mood": MOODS,
        "setting": SETTINGS,
    }


# 预设模板（红果爆款向）
PRESETS = {
    "revenge_hook": {
        "name": "复仇开场（3秒钩子）",
        "identity": "年轻女人跪在雨里",
        "action": "被男人甩了离婚协议",
        "setting": "雨夜街头",
        "camera": "特写（CU）",
        "lighting": "逆光",
        "mood": "悲伤",
    },
    "ceo_contract": {
        "name": "总裁契约（甜虐）",
        "identity": "穿白衬衫的女人",
        "action": "接过男人递来的契约",
        "setting": "豪华别墅",
        "camera": "中景（MS）",
        "lighting": "柔光",
        "mood": "浪漫",
    },
    "rebirth": {
        "name": "重生逆袭（爽文）",
        "identity": "从高楼跳下的女人",
        "action": "睁眼回到三年前",
        "setting": "现代都市",
        "camera": "推镜头（push in）",
        "lighting": "晨光",
        "mood": "希望",
    },
}


def get_presets() -> Dict:
    return PRESETS


# 脸部优化后缀（解决脸部油腻）
FACE_OPTIMIZE_SUFFIX = "，自然皮肤质感，细腻毛孔，无油光，真实面部结构，电影级肤色"


def build_prompt_with_face(identity: str, action: str, setting: str,
                           camera: str = "", lighting: str = "",
                           mood: str = "", optimize_face: bool = True) -> str:
    """构建提示词，可选脸部优化"""
    parts = [identity, action]
    if setting:
        parts.append(setting)
    if camera:
        parts.append(camera)
    if lighting:
        parts.append(lighting)
    if mood:
        parts.append(mood)
    prompt = "，".join(parts)
    if optimize_face:
        prompt += FACE_OPTIMIZE_SUFFIX
    return prompt


if __name__ == "__main__":
    # 测试
    p = build_prompt(
        identity="年轻女人跪在雨里",
        action="被男人甩了离婚协议",
        setting="雨夜街头",
        camera="特写（CU）",
        lighting="逆光",
        mood="悲伤"
    )
    print("组装结果：", p)
