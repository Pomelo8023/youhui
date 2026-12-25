# -*- coding: utf-8 -*-
"""
柚绘核心模块单元测试
覆盖12个核心模块，40+测试用例
"""
import sys
import unittest
from pathlib import Path

backend = Path(r"C:\Users\Pomelo\Downloads\项目\项目\柚绘\backend")
sys.path.insert(0, str(backend))
sys.path.insert(0, str(backend / "modules"))


class TestPromptCompiler(unittest.TestCase):
    def test_import(self):
        from h3_five_mode.prompt_compiler import H3PromptCompiler
        self.assertIsNotNone(H3PromptCompiler)

    def test_compiler_instance(self):
        from h3_five_mode.prompt_compiler import H3PromptCompiler
        c = H3PromptCompiler()
        self.assertIsNotNone(c)

    def test_camera_mapping(self):
        from h3_five_mode.prompt_compiler import map_camera_angle, map_camera_movement
        self.assertIsNotNone(map_camera_angle("特写"))
        self.assertIsNotNone(map_camera_movement("推镜"))


class TestSceneClassifier(unittest.TestCase):
    def test_import(self):
        from h3_five_mode.scene_classifier import classify_scene, batch_classify
        self.assertIsNotNone(classify_scene)

    def test_classify_action(self):
        from h3_five_mode.scene_classifier import classify_scene_rules
        result = classify_scene_rules("激烈的战斗追逐打斗")
        self.assertIsNotNone(result)

    def test_batch_classify(self):
        from h3_five_mode.scene_classifier import batch_classify
        results = batch_classify(["战斗", "对话", "风景"])
        self.assertEqual(len(results), 3)

    def test_cache_profiles(self):
        from h3_five_mode.scene_classifier import list_profiles
        profiles = list_profiles()
        self.assertGreater(len(profiles), 0)


class TestPromptOptimizer(unittest.TestCase):
    def test_import(self):
        from h3_five_mode.prompt_optimizer import PromptScore, apply_style, compress_prompt
        self.assertIsNotNone(PromptScore)

    def test_compress_prompt(self):
        from h3_five_mode.prompt_optimizer import compress_prompt
        result = compress_prompt("一个女孩在跑步")
        self.assertIsNotNone(result)
        self.assertIsInstance(result, str)

    def test_apply_style(self):
        from h3_five_mode.prompt_optimizer import apply_style
        result = apply_style("一个女孩", "cinematic")
        self.assertIsNotNone(result)

    def test_list_styles(self):
        from h3_five_mode.prompt_optimizer import list_styles
        styles = list_styles()
        self.assertGreaterEqual(len(styles), 8)

    def test_generate_suggestions(self):
        from h3_five_mode.prompt_optimizer import generate_suggestions, score_prompt
        score = score_prompt("一个女孩在花园里跑步，阳光明媚")
        result = generate_suggestions("女孩在花园里跑步", score)
        self.assertIsNotNone(result)


class TestPromptReview(unittest.TestCase):
    def test_import(self):
        from h3_five_mode.prompt_review import PromptReviewStore, get_review_store
        self.assertIsNotNone(PromptReviewStore)

    def test_request_and_submit(self):
        from h3_five_mode.prompt_review import PromptReviewStore
        store = PromptReviewStore()
        item = store.create_review("测试提示词", shot_index=0)
        self.assertIsNotNone(item.review_id)
        pending = store.list_pending()
        self.assertGreaterEqual(len(pending), 1)
        result = store.submit_review(item.review_id, "approve")
        self.assertTrue(result)

    def test_reject(self):
        from h3_five_mode.prompt_review import PromptReviewStore
        store = PromptReviewStore()
        item = store.create_review("测试", shot_index=0)
        result = store.submit_review(item.review_id, "reject")
        self.assertTrue(result)


class TestScriptProcessor(unittest.TestCase):
    def test_import(self):
        from h3_five_mode.script_processor import DirectorPipe, parse_and_dispatch
        self.assertIsNotNone(parse_and_dispatch)

    def test_parse_and_dispatch(self):
        from h3_five_mode.script_processor import parse_and_dispatch
        result = parse_and_dispatch("镜头1: 女孩跑步。镜头2: 男孩走路。")
        self.assertIsNotNone(result)

    def test_format_shot_output(self):
        from h3_five_mode.script_processor import format_shot_output, Shot
        shot = Shot(shot_index=0, raw_text="test", h3_prompt="test h3")
        result = format_shot_output(shot)
        self.assertIsNotNone(result)


class TestLongVideo(unittest.TestCase):
    def test_import(self):
        from h3_five_mode.long_video import align_h3_frames, build_continuation_guide
        self.assertIsNotNone(align_h3_frames)

    def test_align_frames(self):
        from h3_five_mode.long_video import align_h3_frames
        result = align_h3_frames(100)
        self.assertGreaterEqual(result, 100)

    def test_continuation_guide(self):
        from h3_five_mode.long_video import build_continuation_guide, TemporalChunk
        chunk = TemporalChunk(chunk_index=0, start_frame=0, end_frame=120, frame_count=120, start_time=0.0, end_time=5.0, is_last=False)
        result = build_continuation_guide(chunk)
        self.assertIsNotNone(result)

    def test_estimate_resources(self):
        from h3_five_mode.long_video import estimate_long_video_resources
        result = estimate_long_video_resources(duration=10.0, resolution="480p")
        self.assertIsNotNone(result)


class TestResolutionCalc(unittest.TestCase):
    def test_import(self):
        from h3_five_mode.resolution_calc import calculate_resolution, suggest_upscale_method
        self.assertIsNotNone(calculate_resolution)

    def test_calculate(self):
        from h3_five_mode.resolution_calc import calculate_resolution
        result = calculate_resolution(source_width=832, source_height=480)
        self.assertIsNotNone(result)
        self.assertEqual(len(result), 2)

    def test_native_resolutions(self):
        from h3_five_mode.resolution_calc import get_h3_native_resolution, list_native_resolutions
        res = list_native_resolutions()
        self.assertGreater(len(res), 0)

    def test_suggest_upscale(self):
        from h3_five_mode.resolution_calc import suggest_upscale_method
        result = suggest_upscale_method(source_resolution="480p", target_resolution="720p")
        self.assertIsNotNone(result)


class TestReferenceBus(unittest.TestCase):
    def test_pack_unpack(self):
        from h3_five_mode.reference_bus import pack_references, unpack_references
        bus = pack_references([
            {"name": "主角", "path": "/img/hero.png", "type": "character"},
            {"name": "场景", "path": "/img/scene.png", "type": "scene"},
        ])
        self.assertEqual(len(bus.references), 2)
        unpacked = unpack_references(bus)
        self.assertEqual(unpacked["count"], 2)

    def test_auto_slot(self):
        from h3_five_mode.reference_bus import pack_references
        bus = pack_references([
            {"name": "c1", "path": "/c1.png", "type": "character"},
            {"name": "c2", "path": "/c2.png", "type": "character"},
        ])
        slots = [r.slot for r in bus.references]
        self.assertIn("角色A", slots)
        self.assertIn("角色B", slots)

    def test_json_roundtrip(self):
        from h3_five_mode.reference_bus import pack_references, ReferenceBus
        bus = pack_references([{"name": "t", "path": "/t.png", "type": "character"}])
        bus2 = ReferenceBus.from_json(bus.to_json())
        self.assertEqual(len(bus2.references), 1)


class TestVideoCombine(unittest.TestCase):
    def test_import(self):
        from h3_five_mode.video_combine import EnhancedVideoEditor, list_encoding_presets
        self.assertIsNotNone(EnhancedVideoEditor)

    def test_presets(self):
        from h3_five_mode.video_combine import list_encoding_presets
        presets = list_encoding_presets()
        self.assertGreaterEqual(len(presets), 5)
        for p in presets:
            self.assertIn("id", p)

    def test_build_command(self):
        from h3_five_mode.video_combine import build_combine_command, CombineConfig, VideoClip
        config = CombineConfig(output_path="out.mp4", clips=[VideoClip(path="c1.mp4")], encoding_preset="web")
        cmd = build_combine_command(config)
        self.assertIn("ffmpeg", cmd)

    def test_estimate_size(self):
        from h3_five_mode.video_combine import estimate_file_size
        size = estimate_file_size(duration_sec=60, preset_id="web")
        self.assertGreater(size, 0)


class TestHybridLoader(unittest.TestCase):
    def test_load_unload(self):
        from h3_five_mode.hybrid_loader import create_loader
        loader = create_loader(vram_gb=12.0)
        ok, _ = loader.load_model("fl", "fl_base", "/m/fl.safetensors")
        self.assertTrue(ok)
        self.assertEqual(loader.loaded_count, 1)
        ok, _ = loader.unload_model("fl", force=True)
        self.assertTrue(ok)

    def test_vram_tracking(self):
        from h3_five_mode.hybrid_loader import create_loader
        loader = create_loader(vram_gb=12.0)
        loader.load_model("fl", "fl_base", "/m/fl.safetensors")
        loader.load_model("ref", "ref", "/m/ref.safetensors")
        self.assertGreater(loader.used_vram_gb, 0)
        status = loader.get_status()
        self.assertIn("used_vram_gb", status)


class TestMusic3Caption(unittest.TestCase):
    def test_styles(self):
        from h3_five_mode.music3_caption import list_styles
        styles = list_styles()
        self.assertGreaterEqual(len(styles), 10)

    def test_generate(self):
        from h3_five_mode.music3_caption import generate_caption
        cap = generate_caption("epic")
        self.assertEqual(cap.style, "epic")
        self.assertGreater(len(cap.prompt), 0)

    def test_detect_style(self):
        from h3_five_mode.music3_caption import detect_style_from_text
        result = detect_style_from_text("激烈的战斗")
        self.assertGreater(len(result), 0)

    def test_sfx(self):
        from h3_five_mode.music3_caption import generate_sfx_caption
        self.assertGreater(len(generate_sfx_caption("explosion")), 0)


class TestNeuralUpscale(unittest.TestCase):
    def test_latent_shape(self):
        from h3_five_mode.neural_upscale import calculate_latent_shape
        latent = calculate_latent_shape(832, 480, 107)
        self.assertEqual(len(latent), 3)

    def test_calculate(self):
        from h3_five_mode.neural_upscale import calculate_upscale, LatentUpscaleConfig
        config = LatentUpscaleConfig(source_width=832, source_height=480, source_frames=107, scale_factor=2.0)
        result = calculate_upscale(config)
        self.assertGreater(result.target_resolution[0], 832)

    def test_compare_methods(self):
        from h3_five_mode.neural_upscale import compare_upscale_methods
        methods = compare_upscale_methods(832, 480, 107, 1280, 720)
        self.assertEqual(len(methods), 3)


class TestRtxUpscale(unittest.TestCase):
    def test_import(self):
        from h3_five_mode.rtx_upscale import list_upscale_methods, estimate_upscale_time
        self.assertIsNotNone(list_upscale_methods)

    def test_methods(self):
        from h3_five_mode.rtx_upscale import list_upscale_methods
        methods = list_upscale_methods()
        self.assertGreaterEqual(len(methods), 4)

    def test_estimate_time(self):
        from h3_five_mode.rtx_upscale import estimate_upscale_time
        t = estimate_upscale_time(duration_sec=60, source_width=832, method="bicubic")
        self.assertGreater(t, 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
