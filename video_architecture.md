# 视频生成链路架构图

## 整体架构

```mermaid
graph TB
    subgraph 前端 "🎨 前端 (Vue + Pinia)"
        UI[用户界面]
        Store[状态管理 Pinia]
        AdapterTS[TS 适配器]
    end

    subgraph 后端 "⚙️ 后端 (FastAPI)"
        API[API 路由层<br/>/video /video/compose]
        Router[路由分发]
        Middleware[中间件<br/>日志/异常/安全]
    end

    subgraph 核心 "🔧 核心服务层"
        Registry[模型能力注册表<br/>MODEL_CAPABILITIES]
        Composer[视频合成器<br/>VideoComposer]
    end

    subgraph 适配器 "🔌 适配器层 (Adapter)"
        Agnes[AgnesVideoAdapter<br/>文生视频/图生视频]
        Kling[KlingAdapter<br/>可灵图生视频]
        MiniMax[MiniMaxH3Adapter<br/>H3 模型]
    end

    subgraph 云端 "☁️ 外部云服务"
        AgnesCloud[Agnes 云端 API]
        KlingCloud[可灵 API]
        MiniMaxCloud[MiniMax API]
    end

    UI --> Store
    Store --> AdapterTS
    AdapterTS --> API
    API --> Router
    Router --> Middleware
    Middleware --> Registry
    Registry --> Composer
    Composer --> Agnes
    Composer --> Kling
    Composer --> MiniMax
    Agnes --> AgnesCloud
    Kling --> KlingCloud
    MiniMax --> MiniMaxCloud
```

## 视频生成时序图

```mermaid
sequenceDiagram
    participant U as 👤 用户
    participant F as 🎨 前端
    participant A as ⚙️ 后端API
    participant R as 📋 模型注册表
    participant Ad as 🔌 适配器层
    participant C as ☁️ 云端服务
    participant V as 🎬 视频合成器

    U->>F: 1. 选择模型、输入提示词
    F->>A: 2. POST /video/generate
    A->>R: 3. 查询模型能力限制
    R-->>A: 4. 返回支持参数
    A->>A: 5. Pydantic 参数校验
    A->>Ad: 6. 调用适配器.generate()
    
    Ad->>C: 7. 创建云端任务<br/>POST /videos
    C-->>Ad: 8. 返回 Task ID
    
    loop 轮询状态
        Ad->>C: 9. 查询任务状态<br/>GET /agnesapi
        C-->>Ad: 10. RUNNING/COMPLETED
    end
    
    Ad-->>A: 11. 返回视频 URL
    A->>V: 12. (多片段) 触发合成
    V-->>A: 13. 合成完成
    
    A-->>F: 14. 返回结果
    F-->>U: 15. 展示视频
```

## 适配器类图

```mermaid
classDiagram
    class BaseAdapter {
        <<abstract>>
        +model_id: str
        +generate(options) VideoResult
        +get_capabilities() ModelCapabilities
    }
    
    class AgnesVideoAdapter {
        +generate(options) VideoResult
        -_create_task() str
        -_poll_status() str
        -_download_result() str
    }
    
    class KlingAdapter {
        +generate(options) VideoResult
        -_handle_first_last_frame()
    }
    
    class MiniMaxH3Adapter {
        +generate(options) VideoResult
    }
    
    BaseAdapter <|-- AgnesVideoAdapter
    BaseAdapter <|-- KlingAdapter
    BaseAdapter <|-- MiniMaxH3Adapter
```

## 数据流

```mermaid
flowchart LR
    subgraph 输入
        P[Prompt<br/>提示词]
        M[Model ID<br/>模型选择]
        C[Config<br/>参数配置]
        I[Images<br/>参考图]
    end
    
    subgraph 处理
        V[校验&转换]
        T[任务创建]
        W[等待完成]
        D[下载结果]
    end
    
    subgraph 输出
        O[Output<br/>视频文件]
        P2[Preview<br/>预览]
    end
    
    P & M & C & I --> V
    V --> T
    T --> W
    W --> D
    D --> O
    O --> P2
```
