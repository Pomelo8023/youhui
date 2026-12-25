# -*- coding: utf-8 -*-
"""
声音一致性测试

背景：voice_manager 里有 14 个预设音色，但 tts 的 VOICE_MAP 曾经只有 8 个，
少掉的 female_soft / female_elder 等会 fallback 到 Yunyang（男声），
女角色一开口是男声——这是最典型的「声音不一致」。
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from modules.characters.voice_manager import PRESET_VOICES
from modules.tts.synth import (
    VOICE_MAP,
    VOICE_TUNING,
    DEFAULT_VOICE_ID,
    resolve_voice_id,
)

# edge-tts 免费端点实测只开放这几把女声，写别的会 1007 断连、没有音频
FEMALE_EDGE_PREFIXES = ("zh-CN-Xiaoxiao", "zh-CN-Xiaoyi", "zh-CN-liaoning-Xiaobei",
                        "zh-CN-shaanxi-Xiaoni")


class TestVoiceMapCoverage:
    def test_every_preset_has_edge_voice(self):
        """每个预设音色都必须能真正发声，不能 fallback 成别人的声音"""
        missing = [v.voice_id for v in PRESET_VOICES if v.voice_id not in VOICE_MAP]
        assert missing == [], f"这些预设音色没有映射：{missing}"

    def test_female_presets_map_to_female_voices(self):
        """女角色不能配出男声"""
        wrong = []
        for v in PRESET_VOICES:
            if v.gender != "female":
                continue
            edge = VOICE_MAP.get(v.voice_id, "")
            if not edge.startswith(FEMALE_EDGE_PREFIXES):
                wrong.append((v.voice_id, edge))
        assert wrong == [], f"女性音色映射到了男声：{wrong}"

    def test_male_presets_are_not_female(self):
        wrong = []
        for v in PRESET_VOICES:
            if v.gender != "male":
                continue
            edge = VOICE_MAP.get(v.voice_id, "")
            if edge.startswith(FEMALE_EDGE_PREFIXES):
                wrong.append((v.voice_id, edge))
        assert wrong == [], f"男性音色映射到了女声：{wrong}"

    def test_default_voice_exists(self):
        assert DEFAULT_VOICE_ID in VOICE_MAP


class TestResolveVoiceId:
    def test_known_preset_passes_through(self):
        assert resolve_voice_id("female_cold") == "female_cold"

    def test_edge_voice_name_maps_back(self):
        """前端/剧本里直接给了 edge 音色名时，收敛回一个预设 id"""
        assert resolve_voice_id("zh-CN-XiaoyiNeural") == "female_warm"

    def test_unknown_falls_back_by_gender(self):
        assert resolve_voice_id("不存在的音色", "male") == "male_warm"
        assert resolve_voice_id("不存在的音色", "female") == "female_bright"
        assert resolve_voice_id("") == DEFAULT_VOICE_ID

    def test_chinese_gender_words(self):
        assert resolve_voice_id("", "男") == "male_warm"
        assert resolve_voice_id("", "女") == "female_bright"


class TestTtsApi:
    def setup_method(self):
        from fastapi.testclient import TestClient
        from main import app
        self.client = TestClient(app)

    def test_voices_lists_all_presets_with_availability(self):
        r = self.client.get("/tts/voices")
        assert r.status_code == 200
        data = r.json()
        assert len(data["presets"]) == len(PRESET_VOICES)
        assert all(p["available"] for p in data["presets"])
        assert data["default"] in [v["id"] for v in data["voices"]]

    def test_synth_batch_empty_is_ok(self):
        r = self.client.post("/tts/synth-batch", json={"items": []})
        assert r.status_code == 200
        body = r.json()
        assert body["total"] == 0 and body["ok"] == 0


class TestVoiceTuning:
    def test_every_preset_has_tuning(self):
        """每个音色都要有语气参数，否则同一底嗓会完全同声"""
        missing = [v.voice_id for v in PRESET_VOICES if v.voice_id not in VOICE_TUNING]
        assert missing == [], f"缺语气参数：{missing}"

    def test_tuning_values_are_valid_for_edge(self):
        """rate 必须是 ±N%，pitch 必须是 ±NHz，edge-tts 会直接拒收别的格式"""
        import re
        for vid, t in VOICE_TUNING.items():
            assert re.fullmatch(r"[+-]\d+%", t["rate"]), (vid, t["rate"])
            assert re.fullmatch(r"[+-]\d+Hz", t["pitch"]), (vid, t["pitch"])

    def test_distinct_voices_within_gender(self):
        """同性别角色不能共用完全一样的(底嗓+语速+音高)，否则听不出是两个人"""
        seen = {}
        for v in PRESET_VOICES:
            if v.voice_id not in VOICE_MAP:
                continue
            key = (v.gender, VOICE_MAP[v.voice_id],
                   VOICE_TUNING[v.voice_id]["rate"], VOICE_TUNING[v.voice_id]["pitch"])
            assert key not in seen, f"{v.voice_id} 和 {seen[key]} 声音完全一样"
            seen[key] = v.voice_id
