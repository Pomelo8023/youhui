# 工作流仓库

柚绘客户端会从本目录的 `manifest.json` 拉取官方内置模板和官方收录的社区模板：

- `manifest.json`：客户端读取的清单（版本、SHA256、来源、作者、模型族、分类）。
- `community/sources.json`：社区工作流登记表（作者、许可证、上游仓库/路径、版本）。
- `community/<作者>/<上游项目>/...`：原始 ComfyUI 工作流 JSON，下载后由嫁接层统一转换、分类、校验依赖。

## 收录原则

1. 只收录许可证明确（当前均为 MIT）且上游可追溯的工作流；
2. 社区原始工作流必须通过嫁接层校验：可执行、参数归位、模型/节点依赖可识别；
3. 客户端只自动更新清单白名单里的模板，不会覆盖用户导入或本地改过的模板；缺依赖时保留旧版并挂起。

## 维护方式

修改模板或新增社区工作流后，在项目根目录执行：

```powershell
python backend/tools/build_workflow_manifest.py
python backend/tools/build_workflow_manifest.py --check
```

提交并推送到 `main` 分支后，客户端即可通过 GitHub raw / jsDelivr 多镜像竞速拉取新清单。

## 自定义订阅源

设置页「工作流仓库更新 → 自定义订阅源」支持填入任意 http/https 的 `manifest.json` 直链，格式与仓库根 `workflows/manifest.json` 一致：

- 顶层需包含 `schema_version: 1` 和 `templates` 数组，可选 `generated_at`、`app_min_version`。
- 每条模板需包含 `id`、`name`、`version`、`format`、`repo_path`、`sha256`、`size` 等字段。
- 下载地址按条目顺序解析：`urls` 直链 → 清单 `source.raw_base` / `source.mirrors` → 清单所在目录（按 `repo_path` 相对解析）。
- 自定义源只从自身声明的地址下载，不会回落到官方仓库；订阅源支持启用/停用、移除、独立 ETag 缓存与单源失败隔离。
- 移除订阅源或停用后，已安装的模板会保留，但不再跟随该源自动更新。