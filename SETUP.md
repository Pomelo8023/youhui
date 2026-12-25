# 柚绘 - 环境搭建指南

> 这是给新机器用的。照着做，30 分钟跑通。

---

## 一、Python 环境

```bash
# 用项目自带的 python_env（已经配好了）
cd backend
python.exe -m pip install -r requirements.txt
```

需要的 Python 包：fastapi, uvicorn, aiohttp, requests, pydantic

---

## 二、ComfyUI 安装

下载 ComfyUI：https://github.com/comfyanonymous/ComfyUI/releases

启动后默认地址：`http://127.0.0.1:8188`

---

## 三、ComfyUI 必装插件

| 插件 | 安装方式 | 用来干什么 |
|------|----------|-----------|
| ComfyUI-Easy-Use | ComfyUI Manager 搜索 "Easy-Use" | easy clearCacheAll 防 OOM |
| KJNodes | ComfyUI Manager 搜索 "KJNodes" | PatchSageAttentionKj 加速 |
| ComfyUI-MiniMax-H3 | ComfyUI Manager 搜索 "MiniMax" | H3 原生节点 |

**没装 KJNodes 也能跑**：只是慢一点，SageAttention 会自动跳过。

---

## 四、模型文件放哪

```
ComfyUI/models/
├── diffusion_models/
│   ├── minimax_h3_fl2va_int8_convrot.safetensors    # H3 主模型
│   └── minimax_h3_turbo_v4_step600_EMA.safetensors  # Turbo LoRA（可选）
├── clip/
│   └── minimax_h3_clip.safetensors                  # CLIP
├── vae/
│   ├── minimax_h3_video_vae.safetensors             # 视频 VAE
│   └── minimax_h3_audio_vae.safetensors            # 音频 VAE
└── loras/
    └── （角色 LoRA 放这里）
```

**模型下载**：去魔搭（modelscope.cn）搜 "MiniMax-H3"

---

## 五、工作流选择

### 默认用这个（最基础，什么插件都不用装）
- 模板 ID：`minimax_h3_t2va_standard`
- 8 步采样，SDPA 加速

### 进阶用这个（需要 KJNodes）
- 模板 ID：`minimax_h3_t2va_zhuju_v3`
- 加了 SageAttention，快 50%

### 快速预览用这个（需要 KJNodes + Turbo LoRA）
- 模板 ID：`minimax_h3_t2va_turbo_v4`
- 4 步采样，快 2 倍

---

## 六、API Key 配置

后端启动时读环境变量：

```bash
# Agnes（云端备用，可选）
set AGNES_API_KEY=sk-xxxxx

# 通用 OpenAI 兼容（可选）
set GENERIC_API_KEY=sk-xxxxx
set GENERIC_BASE_URL=https://api.deepseek.com/v1
set GENERIC_MODEL=deepseek-chat
```

---

## 七、启动

```bash
# 1. 启动 ComfyUI（8188）
# 2. 启动柚绘后端（8000）
cd backend
python exe_entry.py

# 3. 浏览器打开
http://127.0.0.1:8000/#/short
```

---

## 八、常见问题

| 问题 | 解决 |
|------|------|
| 8188 连不上 | ComfyUI 没启动 |
| 8000 连不上 | 后端没启动 |
| 生视频报错 "缺节点" | 装对应 ComfyUI 插件 |
| 生视频报错 "缺模型" | 模型文件没放到正确目录 |
| 分镜报错 "没 Key" | 配 AGNES_API_KEY |
