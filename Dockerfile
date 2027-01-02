# 柚绘 - Docker部署配置
# 多阶段构建：前端构建 + 后端运行

# ==================== 阶段1：前端构建 ====================
FROM node:20-alpine AS frontend-builder

WORKDIR /app/frontend

# 复制前端依赖文件
COPY package*.json ./
COPY vite.config.ts ./
COPY tsconfig.json ./
COPY scripts/ ./scripts/

# 安装依赖
RUN npm ci --registry=https://registry.npmmirror.com

# 复制前端源码
COPY src/ ./src/
COPY index.html ./
COPY public/ ./public/

# 构建前端
RUN npm run build

# ==================== 阶段2：后端运行 ====================
FROM python:3.12-slim

WORKDIR /app

# 安装系统依赖
RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    curl \
    && rm -rf /var/lib/apt/lists/*

# 设置Python环境变量
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    POMELO_HOST=0.0.0.0 \
    POMELO_PORT=8000 \
    POMELO_DATA_DIR=/app/data \
    POMELO_OUTPUT_DIR=/app/output \
    POMELO_TEMP_DIR=/app/temp \
    POMELO_LOG_DIR=/app/logs \
    POMELO_DATABASE_PATH=/app/data/tasks.db \
    POMELO_STORAGE_DIR=/app/data/storage

# 复制后端依赖文件
COPY backend/requirements.txt ./requirements.txt

# 安装Python依赖
RUN pip install --no-cache-dir -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple

# 复制后端源码
COPY backend/ ./backend/

# 复制前端构建产物（后端从 BASE_DIR/dist 挂载页面）
COPY --from=frontend-builder /app/frontend/dist/ ./backend/dist/

# 创建必要的目录
RUN mkdir -p /app/data /app/output /app/temp /app/logs /app/models

# 暴露端口
EXPOSE 8000

# 健康检查
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD curl -f http://localhost:8000/health || exit 1

# 设置工作目录
WORKDIR /app/backend

# 启动命令
CMD ["python", "main.py"]
