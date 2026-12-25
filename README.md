<div align="center">
  <img src="docs/banner.svg" alt="柚绘 YouHui — AI 短剧与漫剧批量创作工作台" width="100%">
</div>

<p align="center">
  <a href="https://github.com/Pomelo8023/youhui/releases/latest"><img alt="Release" src="https://img.shields.io/github/v/release/Pomelo8023/youhui?style=flat-square&label=Release&color=e4883f"></a>
  <img alt="License" src="https://img.shields.io/badge/License-MIT-3da639?style=flat-square">
  <img alt="Platform" src="https://img.shields.io/badge/Platform-Windows%2010%20%2F%2011-0078D6?style=flat-square&logo=windows&logoColor=white">
  <img alt="Python" src="https://img.shields.io/badge/Python-3.10%2B-3776AB?style=flat-square&logo=python&logoColor=white">
</p>
<p align="center">
  <img alt="Vue" src="https://img.shields.io/badge/Vue-3-42B883?style=flat-square&logo=vuedotjs&logoColor=white">
  <img alt="Tauri" src="https://img.shields.io/badge/Tauri-2-24C8DB?style=flat-square&logo=tauri&logoColor=black">
  <img alt="FastAPI" src="https://img.shields.io/badge/FastAPI-0.141-009688?style=flat-square&logo=fastapi&logoColor=white">
  <img alt="ComfyUI" src="https://img.shields.io/badge/Workflow-ComfyUI%20%2B%20H3-8aae3c?style=flat-square">
  <img alt="Backend Tests" src="https://img.shields.io/badge/Backend%20Tests-468%20passed-2e7d32?style=flat-square&logo=pytest&logoColor=white">
  <img alt="Frontend Tests" src="https://img.shields.io/badge/Frontend%20Tests-216%20passed-2e7d32?style=flat-square&logo=vitest&logoColor=white">
</p>

<p align="center">
  <b>AI 短剧 · 漫剧批量创作一体化工作台</b><br>
  剧本拆镜 → 资产绑定 → 先静帧参考 → 视频生成 → 配音字幕 → 合成出片 · Tauri 桌面端与局域网手机端双端联动
</p>

<p align="center">
<a href="#-下载安装windows-一键安装版">⬇️ 下载安装</a> ·
    <a href="#-这是什么">✨ 这是什么</a> ·
  <a href="#-核心亮点">🎯 核心亮点</a> ·
  <a href="#-生成流水线">🧠 生成流水线</a> ·
  <a href="#-双端界面预览">📱 界面预览</a> ·
  <a href="#-快速开始">📥 快速开始</a> ·
  <a href="#-安全与开源说明">🔐 安全说明</a>
</p>

<div align="center">
  <img src="docs/preview.png" alt="柚绘桌面端与手机端暗色实机预览" width="100%">
</div>

---

## ⬇️ 下载安装（Windows 一键安装版）

不会配 Python、不想敲命令的 Windows 用户，直接下载安装版即可双击使用：

<div align="center">
  <a href="https://github.com/Pomelo8023/youhui/releases/download/v1.0.0/YouHui-Setup-1.0.0-Windows.exe">
    <img src="docs/download-btn.svg" alt="下载 Windows 安装版 v1.0.0" width="360">
  </a>
  <br>
  <sub>或前往 <a href="https://github.com/Pomelo8023/youhui/releases/latest">Releases 发行版页面</a> 查看更新日志与历史版本</sub>
</div>

| 对比项 | Windows 安装版（推荐新手） | 源码运行版 |
| --- | --- | --- |
| 运行环境 | 内置后端与前端，**无需安装 Python / Node** | 需自备 Python 3.10+（推荐 3.12）与 Node.js 20+ |
| 启动方式 | 双击桌面「柚绘」图标，自动拉起后端 | 命令行运行 `python main.py` 或 `npm run dev` |
| 桌面窗口与图标 | 独立桌面窗口 + 开始菜单 / 卸载程序 | 浏览器标签页打开，手动停止命令行进程 |
| 手机端联动 | 设置页一键开关 + 扫码配对 | 支持（同样支持扫码配对与局域网访问） |
| 更新升级 | 下载新版安装包覆盖安装即可（数据保留） | `git pull` 拉取最新代码后重新构建 |

安装版上手只需四步：

1. 双击安装包按提示安装（默认装在当前用户目录，**无需管理员权限**），完成后双击桌面「柚绘」图标即可打开。
2. 首次运行若弹出 Windows「已保护你的电脑」蓝色提示，点击 **「更多信息」→「仍要运行」**（开源自打包未购代码签名证书，属正常现象）。
3. 云端出片：在「设置 → 模型设置」填入你自己的 Agnes API Key 即可；本地出片：按 [SETUP.md](SETUP.md) 配置 ComfyUI 与模型权重。
4. 手机端使用：进入「设置 → 手机访问」勾选「允许手机 / 局域网设备访问」，手机连同一 Wi-Fi 扫码即可自动配对，无需安装 App。

---

## ✨ 这是什么

**柚绘（YouHui）** 是一套面向短剧、漫剧与剧情短片创作者的本地 AI 视频创作工作台：输入剧本，它会帮你拆集、拆镜，维护角色、场景、道具与音色资产，先出静帧确认画面、再批量生成视频片段，最后完成配音、字幕与成片合成。

- **桌面端 + 手机端一套工程**：桌面浏览器 / Tauri 桌面壳与同一 Wi-Fi 下的手机浏览器实时共用项目数据。手机端拥有独立的暗色移动端界面，不只是把电脑网页缩小。
- **本地可控、云端可选**：项目工程、素材索引与密钥保存在你自己电脑上；视频/图像推理可连接本地 **ComfyUI** 工作流，也可在设置页填入你自己的云端 API Key（如 Agnes）使用云端模型。
- **默认暗色 + 品牌设计**：默认深橄榄暗色主题与柚子花形品牌图标，支持切换浅色主题；支持 Windows 桌面应用（Tauri 2）或纯浏览器访问。

> 详细的环境依赖、ComfyUI 插件清单与模型权重目录说明见 [SETUP.md](SETUP.md)。

## 🎯 核心亮点

| 模块 | 说明 |
| --- | --- |
| 🎬 **剧本到成片流水线** | 剧本解析 → 分集与前情记忆 → 智能拆镜 → 静帧 → 视频 → 配音字幕 → 合成导出，全流程在同一项目内推进 |
| 🖼️ **先静帧，再开拍** | 先低成本生成或上传确认首帧画面，满意后再开拍视频，大幅减少视频抽卡浪费；支持首帧模式与连续分镜 |
| 🧩 **角色 / 场景 / 道具资产库** | 提示词内 `@角色`、`@场景`、`@道具` 引用自动注入；镜头工作台可独立绑定出场道具、角色与场景，支持参考图与五视图管理 |
| 🎛️ **多模式与工作流引擎** | 内置 MiniMax H3 五模式、AnimateDiff 等模板与参数注入引擎，支持导入自定义 ComfyUI 工作流 JSON、自定义适配器扩展 |
| 🛡️ **风格与衔接检查** | 智能分镜、提示词模板、风格一致性检查、镜头衔接优化、AI 助手辅助润色提示词、生成前预检 |
| 📱 **全功能手机端** | `src/mobile/` 独立移动端：项目列表、剧本编辑、镜头工作台、人物/场景/道具编辑与图片管理、任务中心、底部暗色弹窗交互 |
| 🔌 **本地 MCP 与自动化** | 内置本地 MCP 接口与接口信息页，支持外部 AI 助手/自动化工具接入；自带环境体检、ComfyUI 连接发现与一键诊断 |
| 🗂️ **工程与记录管理** | 分镜工程导入导出、项目 ZIP 导出、生成历史与回收站、批量视频导出，多端同步冲突保护 |

## 🧠 生成流水线

```mermaid
flowchart LR
    A["剧本 / 故事创意"] --> B["分集与剧情记忆"]
    B --> C["智能拆镜与提示词模板"]
    C --> D{"资产库绑定"}
    D --> D1["角色参考 / 五视图"]
    D --> D2["场景与出场道具"]
    C --> E["先静帧确认画面"]
    E -->|不满意重出静帧| E
    E -->|画面确认| F["视频生成任务队列"]

    subgraph M["模型与工作流适配层"]
      F --> G1["本地 ComfyUI 工作流<br/>H3 / AnimateDiff / 自定义模板"]
      F --> G2["云端视频 API<br/>Agnes（设置页自填 Key）"]
    end

    G1 --> H["镜头片段入库"]
    G2 --> H
    H --> I["配音 TTS · 字幕 · 衔接优化"]
    I --> J["FFmpeg 合成出片与导出"]
    K["手机端暗色工作台"] <--> C
    K <--> E
    K <--> H
```

## 📱 双端界面预览

<table>
  <tr>
    <td align="center" width="68%"><b>桌面创作工作台</b><br><img src="docs/desktop-create.png" alt="桌面创作工作台" width="100%"></td>
    <td align="center" width="32%"><b>系统设置 · 本地 MCP 与连接</b><br><img src="docs/desktop-settings.png" alt="桌面设置页" width="100%"></td>
  </tr>
</table>

<div align="center">
  <img src="docs/mobile-create.png" alt="手机镜头工作台" width="31%">
  &nbsp;&nbsp;
  <img src="docs/mobile-projects.png" alt="手机项目管理" width="31%">
</div>

## 📥 快速开始

### 环境要求

| 依赖 | 版本建议 | 说明 |
| --- | --- | --- |
| Python | **3.12** | 后端 FastAPI 服务（3.12 实测通过） |
| Node.js | 20+ | 前端构建与开发（Vite + TypeScript） |
| Rust + Cargo | 稳定版 | 仅打包 Tauri 桌面应用时需要 |
| ComfyUI | 本地部署 | 本地工作流生成时需要；模型权重与推荐插件见 [SETUP.md](SETUP.md)。也可只用云端模型 |

### 方式一：浏览器运行（最轻量）

```bash
# 1. 拉取源码
git clone https://github.com/Pomelo8023/youhui.git
cd youhui

# 2. 安装并构建前端
npm install
npm run build          # 含类型检查与 dist 同步

# 3. 安装后端依赖并启动（建议使用 Python 3.12 虚拟环境）
cd backend
python -m venv .venv
# Windows PowerShell: .venv\Scripts\Activate.ps1
source .venv/bin/activate
pip install -r requirements.txt
python main.py
```

启动后在浏览器打开 `http://127.0.0.1:8001`（接口文档位于 `/docs`，健康检查位于 `/health`）。首次在手机访问时，需要手机与电脑处于同一局域网，并在配对页输入配对令牌或扫码完成配对（令牌保存在本机运行配置中，不在仓库里）。

开发模式（前端热更新）：

```bash
# 终端 1：启动后端
cd backend && python main.py

# 终端 2：启动前端开发服务器
npm run dev
```

### 方式二：Tauri 桌面应用

```bash
npm install
npm run tauri dev      # 开发调试桌面壳 + 内嵌后端
npm run tauri build    # 构建 Windows 安装包（NSIS）
```

> 打包前请确认本机运行配置与密钥文件未被带入安装包。应用内 **设置** 页可直接填写 Agnes Key、ComfyUI 地址、FFmpeg 路径等。

### 手机端与防火墙

仓库根目录附带了常用启动脚本：

- `一键启动.bat` / `启动后端服务.bat`：Windows 一键启动后端（默认使用本机 `python_env`，若你用自建虚拟环境可直接运行 `python main.py`）。
- `开放手机访问（管理员）.bat`：为局域网私有网络放行 TCP 8001 端口（右键以管理员身份运行）。仅建议在家庭/公司可信内网使用。

## 🔐 安全与开源说明

- **仓库零密钥**：源码、Git 历史与 `.gitignore` 均不携带 Agnes Key、配对令牌或云端 API 密钥。`backend/agnes_key_pool.json`、`backend/config.json`（含运行时生成的 `access_token`）、本地数据库与上传素材均被 `.gitignore` 排除（仓库根目录保留的 `config.json` 仅为不含令牌的常规配置模板）。
- **内置接口防护**：
  - 局域网访问需配对令牌（HttpOnly Cookie 或令牌请求头），本机回环与 Tauri 壳直连可信；
  - Host 头白名单校验 + Origin 同源限制（仅允许 IP 字面量 / localhost），防 DNS 重绑定窃取令牌与未授权上传执行；
  - 基于 `Sec-Fetch-Site` 与 Origin 的跨站请求拦截、上传文件名与 Zip Slip 路径穿越防护、SQL 参数化与白名单字段更新。
- **公网部署提醒**：本项目默认面向本机与可信局域网设计。如需暴露到公网，请务必置于 HTTPS 反向代理之后并配置访问鉴权，不建议将裸 `0.0.0.0` 端口直接映射到公网。

## 🧪 开发与测试

```bash
# 前端：类型检查 + ESLint + 单元测试（当前 216 个用例通过）
npm run check

# 前端：生产构建
npm run build

# 后端：完整测试套件（当前 468 个用例通过，排除需真实模型的 e2e）
cd backend
python -m pytest tests -q -o addopts="" --ignore=tests/test_e2e.py
```

以上检查命令即本项目的持续集成检查项（后端 pytest + 前端 ESLint / 类型检查 / Vitest / 生产构建）。

## 📁 项目结构

```text
youhui/
├── src/                        # 桌面/网页前端（Vue 3 + TypeScript + Pinia）
│   ├── views/                  # 创作台、项目管理、素材库、模型管理、工具箱、设置
│   ├── mobile/                 # 独立手机端界面与移动镜头/资产编辑器
│   ├── components/             # 通用组件
│   ├── composables/            # 组合式逻辑与测试
│   ├── stores/                 # Pinia 状态管理
│   └── api/                    # 后端 HTTP 客户端封装
├── src-tauri/                  # Tauri 2 桌面壳（Rust 进程管理、图标、权限配置）
├── backend/                    # Python FastAPI 后端
│   ├── main.py                 # 服务入口（python main.py）
│   ├── api/                    # 业务路由（项目、工作流、模型、MCP、手机同步、自定义适配器等）
│   ├── core/                   # 配置、令牌、中间件、运行时路径、诊断
│   ├── adapters/               # 模型适配器（本地 ComfyUI、云端客户端、通用接口）
│   ├── services/               # 项目管理、模型配置、导出等服务层
│   ├── workflow_engine/        # ComfyUI 工作流参数注入与执行引擎
│   ├── modules/                # 业务模块（H3 五模式、工作流库、资产、音色等）
│   ├── custom_adapters/        # 自定义适配器加载目录
│   └── tests/                  # pytest 测试套件（含安全回归测试）
├── docs/                       # Banner、实机预览图与文档
├── SETUP.md                    # ComfyUI 插件、模型目录与环境搭建详细指南
└── LICENSE                     # MIT 开源协议
```

## 📄 开源协议

本项目基于 **MIT License** 开源，详见 [LICENSE](LICENSE)。

欢迎提交 Issue 反馈问题或交流使用体验。如果柚绘对你有帮助，欢迎点一颗 ⭐ Star 支持一下！
