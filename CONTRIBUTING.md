# 参与贡献

感谢你对柚绘（YouHui）的关注！欢迎提交 Issue 或 Pull Request。

## 提交 Issue

- 优先使用仓库的 Issue 模板：问题反馈 / 功能建议。
- 提问前先看 [README](README.md) 与 [SETUP.md](SETUP.md)。
- **不要**在 Issue 里粘贴 API Key、配对令牌、内网 IP 或含敏感信息的日志。
- 安全问题请按 [SECURITY.md](SECURITY.md) 私下反馈，不要公开提交。

## 本地开发

环境要求：Python 3.10+（推荐 3.12）、Node.js 20+；按 [README 快速开始](README.md#-快速开始) 安装依赖并启动。

```bash
# 前端：类型检查 + ESLint + 单元测试
npm run check

# 前端：生产构建
npm run build

# 后端：完整测试套件（排除需真实模型的 e2e）
cd backend
python -m pytest tests -q -o addopts="" --ignore=tests/test_e2e.py
```

## Pull Request 约定

- 一个 PR 只做一件事，说明改了什么、为什么改、怎么验证。
- 提交前请跑通上面的前端与后端检查。
- 提交信息建议使用前缀：`feat:` / `fix:` / `docs:` / `refactor:` / `test:` / `chore:`。
- 不要提交密钥与本地数据：`backend/agnes_key_pool.json`、`backend/config.json`、`.env`、`backend/data/`、`output/` 等已在 `.gitignore` 中排除（仓库根目录的 `config.json` 为无密钥配置模板）。
- 涉及界面改动的 PR 建议附截图（桌面端 / 手机端）。