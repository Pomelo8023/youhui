# 柚绘 h3_five_mode 模块文档

> 版本：v2.3.0 | 模块数：19 | 最后更新：2026-09-13

## 模块总览

| 模块 | 大小 | 核心功能 |
|---|---|---|
| prompt_compiler.py | 19KB | H3提示词编译器，紧凑编译，图片映射审计 |
| prompt_optimizer.py | 21KB | 6维评分，优化建议，8风格模板，压缩 |
| scene_classifier.py | 11KB | 6类场景识别，5种缓存配置路由 |
| prompt_review.py | 6KB | 交互式提示词审查，线程安全存储 |
| script_processor.py | 7KB | 编剧链，导演管道，四合一解析 |
| long_video.py | 7KB | H3帧数学，时间块分割，顺序音频 |
| continuation.py | 15KB | 高运动续镜，7运动类型+7运镜+4节奏 |
| resolution_calc.py | 4KB | 面积保持分辨率计算，放大方法推荐 |
| video_combine.py | 16KB | 5种编码预设，字幕烧录，多音轨，缩略图 |
| reference_bus.py | 6KB | 参考图总线，6类型打包/解包，自动槽位 |
| neural_upscale.py | 8KB | H3潜空间放大，3方法对比，显存估算 |
| rtx_upscale.py | 8KB | RTX视频超分，4种方法，GPU检测 |
| hybrid_loader.py | 10KB | 混合模型加载器，显存管理，LRU缓存 |
| music3_caption.py | 11KB | 10风格音乐caption，场景检测，音效 |
| camera_mapping.py | 4KB | 运镜角度/速度映射 |
| acceleration.py | 10KB | 加速配置 |
| mention_core.py | 13KB | @提及解析 |
| segment_builder.py | 11KB | 片段构建器 |
| core.py | 6KB | 核心工具 |

---

## 1. prompt_optimizer.py — 提示词优化器

### 功能
- 6维度0-100分评分（主体/动作/环境/光影/构图/风格）
- 自动优化建议（缺失元素/冗余词/负面词/结构）
- 8种风格模板（电影感/动漫/写实/赛博朋克/水彩/油画/水墨/像素）
- 提示词压缩
- LLM深度优化接口

### 快速使用
```python
from h3_five_mode.prompt_optimizer import generate_suggestions, apply_style, compress_prompt, list_styles

# 生成优化建议
suggestions = generate_suggestions("一个女孩")

# 应用风格模板
styled = apply_style("一个女孩", style="cinematic")

# 压缩提示词
compressed = compress_prompt("很长的提示词...")

# 列出风格
styles = list_styles()  # 8种
```

---

## 2. scene_classifier.py — 场景分类器

### 功能
- 6类场景识别（动作/对话/风景/特写/转场/其他）
- 5种TE-Speed缓存配置路由
- 规则/LLM双模式
- 批量分类

### 快速使用
```python
from h3_five_mode.scene_classifier import classify_scene_rules, batch_classify, list_profiles, recommend_cache_profile

# 规则分类
result = classify_scene_rules("激烈的战斗追逐")
# => {"scene_type": "action", "confidence": 0.8, "cache_profile": "..."}

# 批量分类
results = batch_classify(["战斗", "对话", "风景"])

# 列出缓存配置
profiles = list_profiles()

# 推荐缓存配置
profile = recommend_cache_profile(scene_type="action")
```

---

## 3. prompt_review.py — 交互式提示词审查

### 功能
- 生成流程中暂停等待人工审查
- 线程安全全局存储
- 超时自动降级
- 支持通过/修改/拒绝三种操作

### 快速使用
```python
from h3_five_mode.prompt_review import get_review_store

store = get_review_store()

# 请求审查（生成流程中调用）
review_id = store.request_review("当前镜头提示词...", shot_index=0)

# 获取待审查列表
pending = store.get_pending()

# 提交审查结果
result = store.submit_prompt_review(review_id, action="approve")  # approve / modify / reject
```

---

## 4. script_processor.py — 编剧链+导演管道

### 功能
- `[SHOT_START]` 四合一格式解析
- DirectorPipe导演管道
- 镜头分发器
- 统一输出格式化

### 快速使用
```python
from h3_five_mode.script_processor import parse_and_dispatch, build_director_pipe, format_shot_output

# 解析剧本
result = parse_and_dispatch("镜头1: 女孩跑步。镜头2: 男孩走路。")

# 构建导演管道提示词
prompt = build_director_pipe(script="...", style="电影感")

# 格式化输出
output = format_shot_output({"shots": [...]})
```

---

## 5. long_video.py — 长视频规划

### 功能
- H3帧数学（5+17k公式）
- 时间块分割
- 顺序音频规划
- 连续性引导
- 潜空间检查点

### 快速使用
```python
from h3_five_mode.long_video import align_h3_frames, build_continuation_guide, estimate_long_video_resources

# 对齐H3帧数
frames = align_h3_frames(100)  # => 107

# 构建连续性引导
guide = build_continuation_guide(prev_prompt="...", next_prompt="...")

# 估算资源
resources = estimate_long_video_resources(total_frames=300, resolution="480p")
```

---

## 6. video_combine.py — 增强视频合成器

### 功能
- 5种编码预设（网络/高质量/代理/无损/HEVC）
- 多片段拼接+裁剪
- 多音轨混合（音量/延迟/循环）
- 字幕烧录（字体/颜色/位置）
- 缩略图自动生成
- 文件大小估算
- 兼容原有VideoEditor接口

### 快速使用
```python
from h3_five_mode.video_combine import EnhancedVideoEditor, CombineConfig, VideoClip, AudioTrack, SubtitleConfig

editor = EnhancedVideoEditor()

# 快速拼接
result = editor.quick_concat(["clip1.mp4", "clip2.mp4"], "output.mp4", preset="web")

# 添加字幕
result = editor.add_subtitles("input.mp4", "output.mp4", "sub.srt")

# 混合音轨
result = editor.mix_audio("input.mp4", "output.mp4", [
    {"path": "bgm.mp3", "volume": 0.3},
    {"path": "voice.wav", "volume": 1.0},
])

# 高级合成
config = CombineConfig(
    output_path="final.mp4",
    clips=[VideoClip(path="c1.mp4", start_time=1.0, duration=5.0)],
    audio_tracks=[AudioTrack(path="bgm.mp3", volume=0.5)],
    subtitle=SubtitleConfig(path="sub.srt", font_size=24),
    encoding_preset="high_quality",
)
result = editor.combine(config)
```

---

## 7. reference_bus.py — 参考图总线

### 功能
- 6种参考图类型（角色/场景/道具/风格/姿势/表情）
- 自动槽位分配（角色A/B/C...）
- 每张图独立权重
- 打包/解包/合并
- JSON序列化
- 工作流节点参数构建

### 快速使用
```python
from h3_five_mode.reference_bus import pack_references, unpack_references, ReferenceBus

# 打包参考图
bus = pack_references([
    {"name": "主角", "path": "/img/hero.png", "type": "character"},
    {"name": "场景", "path": "/img/scene.png", "type": "scene"},
])

# 解包
unpacked = unpack_references(bus)
# => {"paths": [...], "slot_map": {"角色A": "/img/hero.png"}, ...}

# JSON序列化
json_str = bus.to_json()
bus2 = ReferenceBus.from_json(json_str)
```

---

## 8. neural_upscale.py — 神经潜空间放大

### 功能
- H3 VAE压缩比计算（空间8x，时间4x，16通道）
- 1.5x/2x/3x/4x放大
- 3种方法对比（神经/Bicubic/最近邻）
- 显存和时间估算
- 根据显存自动推荐配置

### 快速使用
```python
from h3_five_mode.neural_upscale import calculate_upscale, LatentUpscaleConfig, compare_upscale_methods

# 计算放大参数
config = LatentUpscaleConfig(
    source_width=832, source_height=480, source_frames=107,
    scale_factor=2.0, method="neural",
)
result = calculate_upscale(config)
# => 目标1664x960，潜空间27x120x208，约12.6GB显存

# 对比方法
methods = compare_upscale_methods(832, 480, 107, 1280, 720)
```

---

## 9. rtx_upscale.py — RTX视频超分

### 功能
- 4种超分方法（RTX VSR/Real-ESRGAN/Anime4K/Bicubic）
- 自动GPU检测（nvidia-smi）
- RTX不可用自动回退
- 4档RTX质量
- 处理时间估算

### 快速使用
```python
from h3_five_mode.rtx_upscale import detect_nvidia_gpu, list_upscale_methods, execute_upscale, UpscaleConfig

# 检测GPU
gpu = detect_nvidia_gpu()
# => {"has_nvidia": True, "gpu_name": "RTX 4090", "vram_gb": 24}

# 列出方法
methods = list_upscale_methods()

# 执行超分
config = UpscaleConfig(
    input_path="input.mp4", output_path="output.mp4",
    method="rtx", scale_factor=2.0, rtx_quality=3,
)
result = execute_upscale(config)
```

---

## 10. hybrid_loader.py — 混合模型加载器

### 功能
- 7种模型类型（FL-base/VAE/CLIP常驻，REF/Upscaler/ControlNet/LoRA按需）
- 引用计数（多工作流共享）
- LRU淘汰
- 显存预算管理
- 预热启动
- 闲置自动清理

### 快速使用
```python
from h3_five_mode.hybrid_loader import create_loader, list_model_types

loader = create_loader(vram_gb=12.0)

# 加载模型
ok, msg = loader.load_model("fl_base", "fl_base", "/models/fl.safetensors")
ok, msg = loader.load_model("ref_1", "ref", "/models/ref_1.safetensors")

# 释放引用
loader.release_model("ref_1")

# 获取状态
status = loader.get_status()
# => {"used_vram_gb": 9.7, "loaded_count": 2, "models": [...]}

# 清理闲置
cleaned = loader.cleanup_unused(max_age_seconds=300)
```

---

## 11. music3_caption.py — Music3多风格Caption

### 功能
- 10种音乐风格（史诗/悬疑/治愈/战斗/日常/恐怖/浪漫/科幻/悲伤/搞笑）
- 从文本自动检测风格
- 从场景类型+情绪检测
- 生成MusicGen/AudioLDM可用prompt
- 15种常用音效caption

### 快速使用
```python
from h3_five_mode.music3_caption import generate_caption, generate_captions_for_scene, detect_style_from_text, generate_sfx_caption, list_styles

# 生成指定风格caption
cap = generate_caption("epic")
# => MusicCaption(style="epic", prompt="epic orchestral music...", bpm=100)

# 场景自动检测+多风格备选
caps = generate_captions_for_scene("激烈的战斗场景")
# => 按匹配度排序的5个caption

# 音效caption
sfx = generate_sfx_caption("explosion")
# => "explosion sound, deep boom with debris"
```

---

## 12. continuation.py — 高运动续镜

### 功能
- 7种高速运动类型
- 7种运镜路径
- 4种节奏
- 4种连续性锁定
- 帧选择策略

### 快速使用
```python
from h3_five_mode.continuation import build_high_motion_continuation_prompt

prompt = build_high_motion_continuation_prompt(
    motion_type="chase",
    camera_movement="tracking",
    rhythm="fast",
    continuity_lock="character",
)
```

---

## 13. resolution_calc.py — 分辨率计算器

### 功能
- 面积保持分辨率计算
- 10种宽高比
- 3种放大方法推荐
- H3原生分辨率列表

### 快速使用
```python
from h3_five_mode.resolution_calc import calculate_resolution, suggest_upscale_method, get_h3_native_resolution, list_native_resolutions

# 计算分辨率
result = calculate_resolution(source_w=832, source_h=480, target_w=1280)

# 推荐放大方法
method = suggest_upscale_method(source_w=832, source_h=480, vram_gb=12)

# H3原生分辨率
resolutions = list_native_resolutions()
```

---

## 14. prompt_compiler.py — 提示词编译器

### 功能
- H3五模式提示词编译
- 紧凑编译模式
- 图片映射审计
- 运镜角度/速度映射

### 快速使用
```python
from h3_five_mode.prompt_compiler import H3PromptCompiler, map_camera_angle, map_camera_movement

compiler = H3PromptCompiler()
result = compiler.compile("一个女孩在跑步", mode="standard")

# 运镜映射
angle = map_camera_angle("特写")
movement = map_camera_movement("推镜")
```

---

## API端点（backend/api/workflows.py）

| 端点 | 方法 | 功能 |
|---|---|---|
| /workflows/library/models | GET | 列出17个注册模型 |
| /workflows/library/specs | GET | 列出82个工作流规格 |
| /workflows/library/recommend | POST | 推荐工作流 |
| /workflows/library/model-dependencies | POST | 获取模型依赖 |
| /workflows/library/check-installed | POST | 检查模型安装状态 |
| /workflows/library/model-manifest | GET | 模型清单 |
| /workflows/prompt-optimizer/score | POST | 提示词评分 |
| /workflows/prompt-optimizer/optimize | POST | 提示词优化 |
| /workflows/prompt-optimizer/styles | GET | 风格模板列表 |
| /workflows/prompt-optimizer/compress | POST | 提示词压缩 |
| /workflows/scene/classify | POST | 场景分类 |
| /workflows/prompt-review/pending | GET | 待审查列表 |
| /workflows/prompt-review/submit | POST | 提交审查 |
| /workflows/script/parse | POST | 剧本解析 |
| /workflows/long-video/plan | POST | 长视频规划 |
| /workflows/assets | GET/POST | 全局资产池 |
| /workflows/classify-tier | POST | 工作流档位分类 |
| /workflows/import | POST | 导入工作流（自动分类） |

---

## 统一错误处理（core/api_error_handler.py）

所有API端点使用统一响应格式：
```json
{
  "success": true,
  "code": 0,
  "message": "success",
  "data": {...},
  "timestamp": 1234567890
}
```

错误码：40001参数错误 / 40401未找到 / 40301权限不足 / 50001服务器错误 / 50002生成失败
