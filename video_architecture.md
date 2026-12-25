# 视频生成链路架构图

> 本文档中的架构图均为高清静态图片，电脑与手机端均可直接显示（点击图片查看高清原图）。

## 整体架构

<div align="center">
  <a href="docs/diagram-architecture.png">
    <img src="docs/diagram-architecture.png" alt="柚绘视频生成链路整体架构图：前端 Vue + Pinia → 后端 FastAPI → 核心服务层 → 适配器层 → 外部云服务" width="560">
  </a>
  <br>
  <sub>点击图片查看高清原图</sub>
</div>

## 视频生成时序图

<div align="center">
  <a href="docs/diagram-sequence.png">
    <img src="docs/diagram-sequence.png" alt="柚绘视频生成时序图：用户、前端、后端 API、模型注册表、适配器层、云端服务、视频合成器的 15 步交互与轮询流程" width="100%">
  </a>
  <br>
  <sub>点击图片查看高清原图</sub>
</div>

## 适配器类图

<div align="center">
  <a href="docs/diagram-adapters.png">
    <img src="docs/diagram-adapters.png" alt="柚绘适配器类图：BaseAdapter 抽象基类与 AgnesVideoAdapter、KlingAdapter、MiniMaxH3Adapter 三个子类" width="100%">
  </a>
  <br>
  <sub>点击图片查看高清原图</sub>
</div>

## 数据流

<div align="center">
  <a href="docs/diagram-dataflow.png">
    <img src="docs/diagram-dataflow.png" alt="柚绘视频生成数据流图：提示词 / 模型 / 配置 / 参考图输入，经过校验转换、任务创建、等待完成、下载结果，输出视频文件与预览" width="100%">
  </a>
  <br>
  <sub>点击图片查看高清原图</sub>
</div>
