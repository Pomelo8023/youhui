# 柚绘 API 文档

## 概述

柚绘是一个AI短剧/漫剧批量生成一体化控制台，基于FastAPI构建，提供模型抽象层、工作流模板系统、任务队列管理等功能。

- **版本**: v2.0.0
- **基础URL**: `http://127.0.0.1:8000`
- **API文档**: `http://127.0.0.1:8000/docs`
- **健康检查**: `http://127.0.0.1:8000/health`

## 快速开始

### 安装依赖

```bash
cd backend
pip install fastapi uvicorn pydantic requests
```

### 启动服务

```bash
python main.py
```

或使用uvicorn：

```bash
uvicorn main:app --host 127.0.0.1 --port 8000 --reload
```

### 环境变量配置

| 环境变量 | 说明 | 默认值 |
|---------|------|--------|
| `POMELO_HOST` | 服务监听地址 | `127.0.0.1` |
| `POMELO_PORT` | 服务监听端口 | `8000` |
| `POMELO_DEBUG` | 调试模式 | `false` |
| `POMELO_LOG_LEVEL` | 日志级别 | `INFO` |
| `POMELO_COMFYUI_URL` | ComfyUI地址 | `http://127.0.0.1:8188` |
| `POMELO_MAX_CONCURRENT_LOCAL` | 本地模型最大并发数 | `1` |
| `POMELO_MAX_CONCURRENT_CLOUD` | 云端模型最大并发数 | `3` |
| `POMELO_API_KEY` | API密钥（为空则不验证） | 空 |
| `POMELO_RATE_LIMIT` | 每分钟请求限流 | `60` |

## API 接口

### 1. 健康检查

#### GET /health

获取详细的系统健康状态，包括GPU、内存、磁盘、ComfyUI连接状态等。

**响应示例**:

```json
{
  "success": true,
  "status": "ok",
  "service": "柚绘 API",
  "version": "2.0.0",
  "models_loaded": 4,
  "task_queue": { "queue_size": 0, "running_local": 0, "running_cloud": 0 },
  "task_storage": { "total": 10, "completed": 8, "failed": 1, "running": 1 },
  "system": { "platform": "Windows", "python_version": "3.13.14" },
  "uptime": "1h 23m 45s",
  "memory": { "total_gb": 32.0, "used_gb": 12.5, "percent": 39.1 },
  "gpu": { "available": true, "count": 1, "gpus": [{ "name": "NVIDIA GeForce RTX 4060 Ti", "memory_used_mb": 4096, "utilization_percent": 50 }] },
  "disk": { "total_gb": 512.0, "used_gb": 256.0, "percent": 50.0 },
  "comfyui": { "connected": true, "url": "http://127.0.0.1:8188", "latency_ms": 12.5 }
}
```

### 2. 配置查询

#### GET /config

获取当前配置信息（敏感信息已脱敏）。

### 3. 模型管理

#### GET /models/list

获取可用模型列表及能力声明。

**响应示例**:

```json
{
  "success": true,
  "models": [
    { "id": "minimax-h3-local", "name": "MiniMax H3 (本地)", "type": "local" },
    { "id": "minimax-h3-cloud", "name": "MiniMax H3 (云端)", "type": "cloud" }
  ],
  "capabilities": {
    "minimax-h3-local": {
      "name": "MiniMax H3 (本地)",
      "type": "local",
      "params": {
        "prompt": { "type": "string", "required": true, "label": "画面描述" },
        "resolution": { "type": "select", "options": ["768原生", "720p", "1080P高质"] }
      }
    }
  },
  "total": 2
}
```

#### GET /models/{model_id}/capabilities

获取指定模型的能力声明。

### 4. 生成任务

#### POST /generate

提交视频生成任务。

**请求参数**:

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `model_id` | string | 是 | 模型ID |
| `prompt` | string | 是 | 画面描述 |
| `resolution` | string | 否 | 分辨率，默认"768原生" |
| `duration` | int | 否 | 时长（秒），默认5 |
| `steps` | int | 否 | 采样步数，默认12 |
| `seed` | int | 否 | 随机种子，默认-1 |
| `first_frame` | string | 否 | 首帧参考图URL |
| `last_frame` | string | 否 | 尾帧参考图URL |
| `ref_images` | string[] | 否 | 参考图URL列表 |
| `extra_params` | object | 否 | 额外参数 |

**响应示例**:

```json
{
  "success": true,
  "job_id": "job_abc123",
  "model_id": "minimax-h3-local",
  "status": "waiting",
  "message": "任务已提交"
}
```

#### GET /generate/{job_id}/status

获取生成任务状态。

**查询参数**:

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `model_id` | string | 是 | 模型ID |

**响应示例**:

```json
{
  "success": true,
  "job_id": "job_abc123",
  "status": "generating",
  "progress": 50,
  "message": "正在生成..."
}
```

#### GET /generate/{job_id}/result

获取生成结果。

**查询参数**:

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `model_id` | string | 是 | 模型ID |

**响应示例**:

```json
{
  "success": true,
  "job_id": "job_abc123",
  "result": {
    "type": "video",
    "url": "/outputs/xxx.mp4",
    "local_path": "C:/AI/.../output/xxx.mp4",
    "metadata": { "duration": 5, "resolution": "768x1344" }
  }
}
```

### 5. 任务管理

#### GET /tasks/list

获取任务历史列表。

**查询参数**:

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `limit` | int | 否 | 每页数量，默认50 |
| `offset` | int | 否 | 偏移量，默认0 |

#### GET /tasks/{job_id}

获取任务详情。

#### DELETE /tasks/{job_id}

删除任务。

#### POST /tasks/clear-completed

清理已完成的任务。

**查询参数**:

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `days` | int | 否 | 保留天数，默认7 |

### 6. 任务队列

#### GET /queue/stats

获取任务队列统计。

#### POST /queue/{job_id}/cancel

取消队列中的任务。

### 7. 工作流模板

#### GET /workflows/list

获取工作流模板列表。

#### GET /workflows/{template_id}

获取指定工作流模板。

### 8. LLM聊天

#### POST /llm/chat

LLM聊天接口（待实现）。

## 错误响应格式

所有错误响应统一使用以下格式：

```json
{
  "success": false,
  "error": {
    "code": "MODEL_NOT_FOUND",
    "message": "模型 xxx 不存在",
    "category": "non_retryable",
    "details": {}
  }
}
```

### 错误码说明

| 错误码 | 分类 | 说明 |
|--------|------|------|
| `UNKNOWN_ERROR` | non_retryable | 未知错误 |
| `INVALID_PARAMS` | non_retryable | 参数无效 |
| `MODEL_NOT_FOUND` | non_retryable | 模型不存在 |
| `MODEL_GENERATION_FAILED` | retryable | 模型生成失败 |
| `TASK_NOT_FOUND` | non_retryable | 任务不存在 |
| `TASK_QUEUE_FULL` | retryable | 任务队列已满 |
| `GPU_OUT_OF_MEMORY` | retryable | GPU显存不足 |
| `COMFYUI_NOT_CONNECTED` | retryable | ComfyUI未连接 |
| `API_KEY_INVALID` | non_retryable | API密钥无效 |
| `RATE_LIMIT_EXCEEDED` | retryable | 请求频率超限 |

### 错误分类

- `retryable`: 可重试错误（网络超时、队列满、GPU OOM等）
- `non_retryable`: 不可重试错误（参数错误、API Key无效等）
- `manual_review`: 需人工介入（空结果、格式损坏等）

## 安全说明

### API Key验证

如果配置了`POMELO_API_KEY`环境变量，所有API请求需要在请求头中携带API Key：

```
X-API-Key: your-api-key
```

或使用Authorization头：

```
Authorization: Bearer your-api-key
```

### 请求限流

默认每分钟最多60次请求，超过限制会返回429状态码。

### CORS

只允许以下来源访问：
- `http://localhost:1420`
- `http://127.0.0.1:1420`
- `tauri://localhost`

## 架构说明

### 五层架构

1. **API层**: FastAPI路由，请求/响应处理
2. **适配器层**: 模型适配器，统一不同模型的接口
3. **服务层**: 任务队列、工作流引擎、任务存储
4. **工具层**: 错误处理、日志、配置、安全、健康检查
5. **数据层**: SQLite任务存储、工作流模板

### 模型适配器

新增模型只需：
1. 继承`BaseModelAdapter`类
2. 实现`generate()`、`get_status()`、`get_result()`方法
3. 在模型注册表中注册

核心代码零修改。

## 技术栈

- **后端框架**: FastAPI
- **异步处理**: asyncio
- **数据库**: SQLite
- **任务队列**: 内存队列 + 并发控制
- **日志**: logging模块 + 文件输出
- **配置**: pydantic BaseModel + 环境变量
- **安全**: API Key验证 + 请求限流 + CORS限制

## 许可证

MIT License
