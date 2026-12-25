"""
TTS 配音模块
优先 edge-tts（免费，无需 key），失败时降级到占位音频
"""
import os
import asyncio
import logging
from typing import Optional

from core.runtime_paths import writable_dir

logger = logging.getLogger(__name__)

# 与 /data 静态挂载对应；打包后必须落 exe 同级，否则配音文件重启即丢
DATA_DIR = str(writable_dir("data/tts"))

# 音色映射（中文）
#
# 两条硬约束（都踩过）：
# 1. 必须覆盖 voice_manager 的全部预设音色，否则会 fallback 成同一个声音，
#    女角色被配成男声——这是「声音不一致」最直接的来源。
# 2. edge-tts 免费端点并不是所有 zh-CN 音色都能用：实测这台机器只开放
#    Xiaoxiao / Xiaoyi / Yunjian / Yunxi / Yunxia / Yunyang 等 8 个，
#    写 Yunze / Xiaomeng 这类名字会 1007 断连、直接没有音频。
#
# 所以「多角色不同声线」靠的是：可用底嗓 + rate/pitch 微调，
# 一个角色固定一组参数，全剧不变，就是声音一致性。
VOICE_MAP = {
    # 男性
    "male_deep": "zh-CN-YunxiNeural",
    "male_warm": "zh-CN-YunyangNeural",
    "male_energetic": "zh-CN-YunjianNeural",
    "male_cold": "zh-CN-YunxiNeural",
    "male_elder": "zh-CN-YunyangNeural",
    "male_funny": "zh-CN-YunjianNeural",
    # 女性
    "female_bright": "zh-CN-XiaoxiaoNeural",
    "female_warm": "zh-CN-XiaoyiNeural",
    "female_cold": "zh-CN-XiaoxiaoNeural",
    "female_soft": "zh-CN-XiaoyiNeural",
    "female_elder": "zh-CN-XiaoyiNeural",
    "female_energetic": "zh-CN-XiaoxiaoNeural",
    # 中性 / 旁白 / 童声
    "neutral_narrator": "zh-CN-YunxiNeural",
    "neutral_child": "zh-CN-YunxiaNeural",
}

# 每个预设音色的语气微调：同一底嗓也能拉开辨识度
# rate 语速（百分比），pitch 音高（Hz）
VOICE_TUNING = {
    "male_deep": {"rate": "-10%", "pitch": "-8Hz"},
    "male_warm": {"rate": "+0%", "pitch": "+0Hz"},
    "male_energetic": {"rate": "+10%", "pitch": "+2Hz"},
    "male_cold": {"rate": "-4%", "pitch": "-13Hz"},
    "male_elder": {"rate": "-16%", "pitch": "-6Hz"},
    "male_funny": {"rate": "+16%", "pitch": "+6Hz"},
    "female_bright": {"rate": "+6%", "pitch": "+2Hz"},
    "female_warm": {"rate": "+0%", "pitch": "+0Hz"},
    "female_cold": {"rate": "-6%", "pitch": "-6Hz"},
    "female_soft": {"rate": "-10%", "pitch": "+6Hz"},
    "female_elder": {"rate": "-16%", "pitch": "-4Hz"},
    "female_energetic": {"rate": "+14%", "pitch": "+4Hz"},
    "neutral_narrator": {"rate": "-2%", "pitch": "-2Hz"},
    "neutral_child": {"rate": "+0%", "pitch": "+0Hz"},
}

# 实测一定能出声的底嗓，合成失败时按性别回落到这里
SAFE_VOICES = {
    "male": "zh-CN-YunxiNeural",
    "female": "zh-CN-XiaoxiaoNeural",
    "neutral": "zh-CN-YunxiNeural",
}

DEFAULT_VOICE_ID = "neutral_narrator"

FEMALE_EDGE_VOICES = (
    "zh-CN-XiaoxiaoNeural",
    "zh-CN-XiaoyiNeural",
    "zh-CN-liaoning-XiaobeiNeural",
    "zh-CN-shaanxi-XiaoniNeural",
)


def gender_of_voice_id(voice_id: str) -> str:
    """按预设 id 判断性别，用于合成失败时挑安全底嗓"""
    if voice_id.startswith("female_"):
        return "female"
    if voice_id.startswith("male_"):
        return "male"
    return "neutral"


def resolve_voice_id(voice_id: Optional[str], gender: str = "") -> str:
    """
    把外部传来的音色 id 收敛成一个一定能出声的 id。

    voice_id 可能是 voice_manager 的预设 id、也可能直接给了 edge voice 名
    （zh-CN-XxxNeural）；都不认识时按性别兜底，再不行给旁白音。
    """
    vid = (voice_id or "").strip()
    if vid in VOICE_MAP:
        return vid
    if vid in VOICE_MAP.values():
        return next(k for k, v in VOICE_MAP.items() if v == vid)
    g = (gender or "").strip().lower()
    if g in ("male", "男", "m"):
        return "male_warm"
    if g in ("female", "女", "f"):
        return "female_bright"
    return DEFAULT_VOICE_ID


def _synthesize_once(text: str, edge_voice: str, out_path: str,
                     rate: str = "+0%", pitch: str = "+0Hz") -> bool:
    import edge_tts

    async def _run():
        communicate = edge_tts.Communicate(text, edge_voice, rate=rate, pitch=pitch)
        await communicate.save(out_path)

    asyncio.run(_run())
    return os.path.exists(out_path) and os.path.getsize(out_path) > 1000


def synth(text: str, voice_id: str = "male_warm", out_name: Optional[str] = None,
          gender: str = "") -> Optional[str]:
    """
    同步合成一条台词，返回音频绝对路径；失败返回 None。

    三级兜底：锁定音色（含语气微调）→ 同性别安全底嗓 → 换性别再试一次。
    这样「某角色音色不可用」不会让整集配音直接失败。
    """
    if not text or not text.strip():
        return ""

    voice_id = resolve_voice_id(voice_id, gender)
    edge_voice = VOICE_MAP[voice_id]
    tuning = VOICE_TUNING.get(voice_id, {})
    rate = tuning.get("rate", "+0%")
    pitch = tuning.get("pitch", "+0Hz")

    if not out_name:
        import time
        out_name = f"tts_{int(time.time() * 1000)}.mp3"
    out_path = os.path.join(DATA_DIR, out_name)

    try:
        import edge_tts  # noqa: F401
    except ImportError:
        logger.warning("[TTS] edge-tts 未安装")
        return None

    attempts = [(edge_voice, rate, pitch)]
    safe = SAFE_VOICES.get(gender_of_voice_id(voice_id))
    if safe and safe != edge_voice:
        # 换底嗓时语气参数归零，避免叠加上奇怪的音高
        attempts.append((safe, "+0%", "+0Hz"))
    if gender_of_voice_id(voice_id) != "neutral":
        other = SAFE_VOICES["male" if gender_of_voice_id(voice_id) == "female" else "female"]
        attempts.append((other, "+0%", "+0Hz"))

    last_error = None
    for voice, r, p in attempts:
        try:
            if _synthesize_once(text, voice, out_path, r, p):
                logger.info("[TTS] 合成成功: %s (%d bytes, %s)", out_name,
                            os.path.getsize(out_path), voice)
                return out_path
        except Exception as e:  # 单个音色不可用就换下一个
            last_error = e
            logger.warning("[TTS] %s 合成失败，换下一个: %s", voice, str(e)[:120])

    logger.error("[TTS] 全部音色都失败: %s", last_error)
    return None
