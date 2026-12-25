"""
本地工作流模板系统 v1.0.0
第二阶段：工作流模板 + 参数注入器 + 输出提取器 + 统一执行器

核心设计（采纳DeepSeek建议）：
1. 不用裸节点ID，用节点标题/类型定位
2. 参数映射支持简单赋值 + 转换函数
3. 统一用API格式模板（提交时直接可用）
4. 输出提取参数化，不硬编码输出节点

换本地模型只需要：
1. 准备新模型的ComfyUI工作流模板（API格式JSON）
2. 写参数映射配置（节点标题/类型 + 字段路径 + 转换函数）
3. 写输出映射配置
4. 注册到模型注册表
"""

import json
import logging
import time
import os
from typing import Any, Dict, List, Optional, Callable

log = logging.getLogger(__name__)

# ============================================================
# 工作流模板 Schema
# ============================================================
WORKFLOW_TEMPLATE_SCHEMA = {
    "name": "工作流模板名称",
    "description": "工作流模板描述",
    "model_id": "对应的模型ID",
    "workflow": {},  # ComfyUI API格式的工作流
    "param_mapping": {
        # 参数名 → 映射配置
        "prompt": {
            "match": {"title": "Positive Prompt", "type": "CLIPTextEncode"},
            "field": "inputs.text",
            "apply": None  # 可选：转换函数名
        },
        "resolution": {
            "match": {"title": "Empty Latent Image", "type": "EmptyLatentImage"},
            "field": "inputs.width",  # 简单赋值时用这个
            "apply": "set_resolution",  # 复杂参数用转换函数
            "params": ["width", "height"]
        }
    },
    "output_mapping": {
        "type": "video",  # video / image
        "match": {"type": "VHS_VideoCombine"},
        "field": "outputs.images"
    }
}


# ============================================================
# 参数转换器
# 复杂参数用转换函数处理，不只是一对一赋值
# ============================================================
class ParamConverters:
    """参数转换器集合"""
    
    @staticmethod
    def set_resolution(node: Dict[str, Any], value: str, params: Optional[List[str]] = None):
        """
        设置分辨率，同时修改width和height
        value格式："1280x720" 或 "768原生"
        """
        resolution_map = {
            "360p": (640, 360),
            "480p": (854, 480),
            "720p": (1280, 720),
            "1080p": (1920, 1080),
            "768原生": (1344, 768),
            "1080P高质": (1920, 1080),
            "9:16竖屏": (720, 1280),
            "9:16竖屏720": (720, 1280),
            "9:16竖屏1080": (1080, 1920),
        }
        
        if value in resolution_map:
            width, height = resolution_map[value]
        elif "x" in value:
            parts = value.split("x")
            width, height = int(parts[0]), int(parts[1])
        else:
            width, height = 1344, 768
        
        # 设置到节点的inputs字段
        if "inputs" not in node:
            node["inputs"] = {}
        node["inputs"]["width"] = width
        node["inputs"]["height"] = height
    
    @staticmethod
    def set_duration(node: Dict[str, Any], value: int, params: Optional[List[str]] = None):
        """
        设置时长，同时修改frames和frame_rate
        value：秒数
        """
        fps = 24
        frames = int(value) * fps + 4  # MiniMax H3的帧数计算
        
        if "inputs" not in node:
            node["inputs"] = {}
        node["inputs"]["frames"] = frames
        node["inputs"]["frame_rate"] = fps
    
    @staticmethod
    def set_steps(node: Dict[str, Any], value: int, params: Optional[List[str]] = None):
        """设置采样步数"""
        if "inputs" not in node:
            node["inputs"] = {}
        node["inputs"]["steps"] = int(value)
    
    @staticmethod
    def set_seed(node: Dict[str, Any], value: int, params: Optional[List[str]] = None):
        """设置随机种子（兼容 seed / noise_seed，别给不认 seed 的节点硬塞字段）"""
        if "inputs" not in node:
            node["inputs"] = {}
        v = int(value)
        inputs = node["inputs"]
        class_type = str(node.get("class_type") or "")
        if "noise_seed" in inputs:
            inputs["noise_seed"] = v
        if "seed" in inputs or class_type.startswith("KSampler"):
            inputs["seed"] = v
    
    @staticmethod
    def set_image(node: Dict[str, Any], value: str, params: Optional[List[str]] = None):
        """
        设置图片（base64或文件路径）
        """
        if "inputs" not in node:
            node["inputs"] = {}
        # 根据节点类型设置不同的字段
        node_type = node.get("class_type", "")
        if "LoadImage" in node_type:
            node["inputs"]["image"] = value
        elif "VHS_LoadImage" in node_type:
            node["inputs"]["image"] = value
        else:
            node["inputs"]["image"] = value


# ============================================================
# 参数注入器
# 用节点标题/类型定位，支持简单赋值 + 转换函数
# ============================================================
def normalize_param_mapping(mapping: Dict[str, Any]) -> Dict[str, Any]:
    """
    兼容两种映射写法：
      新：{"match": {"node": "12"}, "field": "inputs.text"}
      老：{"node_id": "12", "node_type": "CLIPTextEncode", "field": "text"}
    老写法的 field 不带 inputs. 前缀，直接塞会在节点根上多一个裸字段、
    并且因为 match 为空而命中工作流里的第一个节点（提示词直接丢）。
    """
    if not isinstance(mapping, dict):
        return {}
    result = dict(mapping)
    match = result.get("match")
    if not isinstance(match, dict) or not match:
        match = {}
        node_id = result.get("node") or result.get("node_id")
        if node_id is not None:
            match["node"] = str(node_id)
        if result.get("node_type"):
            match["type"] = result["node_type"]
        if result.get("title"):
            match["title"] = result["title"]
        result["match"] = match
    field = result.get("field") or "inputs.value"
    if "." not in field:
        field = f"inputs.{field}"
    result["field"] = field
    return result


class ParamInjector:
    """参数注入器"""
    
    def __init__(self, param_mapping: Dict[str, Any]):
        self.param_mapping = param_mapping
        self.converters = {
            "set_resolution": ParamConverters.set_resolution,
            "set_duration": ParamConverters.set_duration,
            "set_steps": ParamConverters.set_steps,
            "set_seed": ParamConverters.set_seed,
            "set_image": ParamConverters.set_image,
        }
    
    def inject(self, workflow: Dict[str, Any], params: Dict[str, Any]) -> Dict[str, Any]:
        """
        把参数注入到工作流模板中
        
        Args:
            workflow: ComfyUI API格式的工作流
            params: 要注入的参数
        
        Returns:
            注入参数后的工作流
        """
        # 深拷贝工作流，避免修改原模板
        import copy
        workflow = copy.deepcopy(workflow)
        
        for param_name, param_value in params.items():
            if param_name not in self.param_mapping:
                log.debug("[ParamInjector] 未找到参数映射: %s", param_name)
                continue
            
            mapping = normalize_param_mapping(self.param_mapping[param_name])
            match = mapping.get("match", {})
            
            # 找到匹配的节点
            matched_node = self._find_node(workflow, match)
            if matched_node is None:
                log.warning("[ParamInjector] 未找到匹配的节点: %s", match)
                continue
            
            # 应用参数
            apply_func_name = mapping.get("apply")
            if apply_func_name and apply_func_name in self.converters:
                # 用转换函数处理
                converter = self.converters[apply_func_name]
                converter_params = mapping.get("params", [])
                converter(matched_node, param_value, converter_params)
            else:
                # 简单赋值
                field_path = mapping.get("field", "inputs.value")
                self._set_field(matched_node, field_path, param_value)
        
        return workflow
    
    def _find_node(self, workflow: Dict[str, Any], match: Dict[str, str]) -> Optional[Dict[str, Any]]:
        """
        根据节点标题/类型找到匹配的节点
        不用裸节点ID，用标题/类型定位更稳定
        """
        match_title = match.get("title")
        match_type = match.get("type")
        match_node = match.get("node") or match.get("node_id")

        # 直接指定节点 id：同一类型有多个节点时（比如 9 张参考图都是 LoadImage）
        # 只能靠 id 定位，否则永远命中第一个
        if match_node is not None:
            node = workflow.get(str(match_node))
            if node is not None:
                return node
        
        for node_id, node in workflow.items():
            # 按类型匹配
            if match_type and node.get("class_type") == match_type:
                # 如果也指定了标题，还要匹配标题
                if match_title:
                    node_title = node.get("_meta", {}).get("title", "")
                    if node_title == match_title:
                        return node
                else:
                    return node
            
            # 按标题匹配
            if match_title:
                node_title = node.get("_meta", {}).get("title", "")
                if node_title == match_title:
                    return node
        
        return None
    
    def _set_field(self, node: Dict[str, Any], field_path: str, value: Any):
        """
        设置节点的字段值，支持点路径（如 "inputs.text"）
        """
        parts = field_path.split(".")
        current = node
        for part in parts[:-1]:
            if part not in current:
                current[part] = {}
            current = current[part]
        current[parts[-1]] = value


# ============================================================
# 输出提取器
# 参数化，不硬编码输出节点
# ============================================================
class OutputExtractor:
    """输出提取器"""

    def __init__(self, output_mapping: Dict[str, Any], comfyui_base_url: str = ""):
        self.output_mapping = output_mapping
        self.comfyui_base_url = (comfyui_base_url or "").rstrip("/")

    @staticmethod
    def resolve_comfyui_output_dir() -> str:
        """
        定位 ComfyUI 的真实输出目录。

        之前直接用 backend/output，导致返回的 local_path 指向不存在的文件，
        前端拿着这个路径去合成/续帧必然报"视频不存在"。
        这里按常见安装布局依次探测，全部失败再退回 backend/output。
        """
        candidates = []
        backend_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        try:
            from core.config import get_config
            cfg = get_config()
            comfy_root = getattr(cfg, "comfyui_path", "") or ""
            if comfy_root:
                root = os.path.abspath(comfy_root)
                candidates.extend([
                    os.path.join(root, "ComfyUI", "output"),
                    os.path.join(root, "output"),
                ])
            # 项目自带 ComfyUI 的实际落盘目录（backend/comfyui/ComfyUI/output）
            candidates.append(os.path.join(backend_dir, "comfyui", "ComfyUI", "output"))
            # 柚绘自己的输出目录（config.ensure_dirs 已把它转成绝对路径）
            own = getattr(cfg, "output_dir", "") or ""
            if own:
                candidates.append(os.path.abspath(own))
        except Exception:
            pass
        # 常见便携版布局 + 项目自带 comfyui 目录
        candidates.extend([
            os.path.join(backend_dir, "comfyui", "ComfyUI", "output"),
            os.path.join(backend_dir, "comfyui", "output"),
            os.path.join(backend_dir, "output"),
        ])

        for path in candidates:
            if path and os.path.isdir(path):
                return os.path.abspath(path)

        # 一个都不存在就用 backend/output（绝对路径），保证返回可用的绝对路径
        fallback = os.path.join(backend_dir, "output")
        os.makedirs(fallback, exist_ok=True)
        return fallback

    def _own_output_dir(self) -> str:
        """柚绘自己的产物目录（下载兜底时落这里）"""
        try:
            from core.config import get_config
            own = getattr(get_config(), "output_dir", "") or ""
            if own:
                path = os.path.abspath(own)
                os.makedirs(path, exist_ok=True)
                return path
        except Exception:  # noqa: BLE001
            pass
        path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "output")
        os.makedirs(path, exist_ok=True)
        return path

    def _locate_output_file(self, filename: str, subfolder: str, output_type: str) -> str:
        """按"本地找 → 远程拉"的顺序拿到产物本地路径

        打包后柚绘找文件的位置和 ComfyUI 写文件的位置未必是同一个目录
        （_internal/output 之类），与其猜目录，不如找不到时直接用 ComfyUI 的
        /view 下载一份到自己的 output —— 无论 ComfyUI 装在哪、启动参数怎么带，
        产物都一定拿得到，彻底消灭"生成产物不存在"。
        """
        candidates: List[str] = []
        for base in (self.resolve_comfyui_output_dir(), self._own_output_dir()):
            if not base:
                continue
            candidates.append(os.path.join(base, subfolder, filename) if subfolder
                              else os.path.join(base, filename))

        for path in candidates:
            try:
                if os.path.isfile(path) and os.path.getsize(path) > 0:
                    return path
            except OSError:
                continue

        # 本地都没有 → 从 ComfyUI 拉回来（/view 是官方文件下载接口）
        if not self.comfyui_base_url:
            return candidates[0] if candidates else ""
        import urllib.parse
        import urllib.request

        query = urllib.parse.urlencode(
            {"filename": filename, "subfolder": subfolder, "type": output_type})
        url = f"{self.comfyui_base_url}/view?{query}"
        target_dir = os.path.join(self._own_output_dir(), subfolder) if subfolder else self._own_output_dir()
        os.makedirs(target_dir, exist_ok=True)
        target = os.path.join(target_dir, filename)

        # 视频可能还在写盘，给几次重试
        for attempt in range(3):
            try:
                with urllib.request.urlopen(url, timeout=120) as resp, open(target, "wb") as fh:
                    while True:
                        chunk = resp.read(1024 * 256)
                        if not chunk:
                            break
                        fh.write(chunk)
                if os.path.getsize(target) > 0:
                    log.info("[OutputExtractor] 已从 ComfyUI 拉取产物: %s", target)
                    return target
            except Exception as e:  # noqa: BLE001
                log.warning("[OutputExtractor] 下载产物失败（第%d次）: %s", attempt + 1, e)
                time.sleep(1.5)

        return candidates[0] if candidates else ""

    def extract(self, workflow_result: Dict[str, Any], prompt_id: str) -> Dict[str, Any]:
        """
        从ComfyUI执行结果中提取输出
        
        Args:
            workflow_result: ComfyUI /history/{prompt_id} 返回的结果
            prompt_id: 任务ID
        
        Returns:
            {"success": bool, "type": str, "url": str, "local_path": str, "metadata": dict, "error": str}
        """
        try:
            match = self.output_mapping.get("match", {})
            output_type = self.output_mapping.get("type", "video")
            
            # 找到输出节点（按 match_type 匹配，不再是直接 return 第一个）
            outputs = workflow_result.get("outputs", {})
            matched_output = self._find_output(outputs, match, workflow_result)
            
            if matched_output is None:
                return {
                    "success": False,
                    "type": output_type,
                    "url": "",
                    "local_path": "",
                    "metadata": {},
                    "error": "未找到输出节点"
                }
            
            # 提取输出文件
            # 不同输出节点的键名不一样：SaveImage -> images，
            # VHS_VideoCombine -> gifs / videos，SaveAudio -> audio
            images = (
                matched_output.get("images")
                or matched_output.get("gifs")
                or matched_output.get("videos")
                or matched_output.get("audio")
                or []
            )
            if not images:
                # 自定义保存节点（如 XB_SaveVideo）的键名不固定，
                # 见到 {filename,...} 结构就当产物，别因为不认识键名报"输出为空"
                images = self._scan_files(matched_output) or self._scan_files(outputs)
            if not images:
                return {
                    "success": False,
                    "type": output_type,
                    "url": "",
                    "local_path": "",
                    "metadata": {},
                    "error": "输出为空"
                }
            
            # 构建输出路径（以 ComfyUI 真实 output 目录为基准）
            first_image = images[0]
            filename = first_image.get("filename", "")
            subfolder = first_image.get("subfolder", "")
            output_dir = first_image.get("type", "output")

            # 产物定位：本地有就用本地，没有就从 ComfyUI 下载回来
            local_path = self._locate_output_file(filename, subfolder, output_dir)

            # 预览 URL：走柚绘后端的文件代理，避免前端直连 ComfyUI 被 CORS/端口挡住
            url = f"/generate/file?filename={filename}&subfolder={subfolder}&type={output_dir}"
            if self.comfyui_base_url:
                url += f"&base={self.comfyui_base_url}"
            
            return {
                "success": True,
                "type": output_type,
                "url": url,
                "local_path": local_path,
                "metadata": {
                    "filename": filename,
                    "subfolder": subfolder,
                    "output_dir": output_dir,
                    "prompt_id": prompt_id
                },
                "error": ""
            }
            
        except Exception as e:
            log.error("[OutputExtractor] extract failed: %s", e)
            return {
                "success": False,
                "type": self.output_mapping.get("type", "video"),
                "url": "",
                "local_path": "",
                "metadata": {},
                "error": str(e)
            }
    
    @staticmethod
    def _scan_files(node_output: Any) -> List[Dict[str, Any]]:
        """在任意节点输出里找"文件列表"（[{filename, subfolder, type}, ...]）"""
        if not isinstance(node_output, dict):
            return []
        for value in node_output.values():
            if isinstance(value, list) and value:
                head = value[0]
                if isinstance(head, dict) and head.get("filename"):
                    return value
            if isinstance(value, dict):
                found = OutputExtractor._scan_files(value)
                if found:
                    return found
        return []

    def _find_output(self, outputs: Dict[str, Any], match: Dict[str, str], workflow_result: Optional[Dict[str, Any]] = None) -> Optional[Dict[str, Any]]:
        """
        根据节点类型找到输出节点。
        workflow_result["prompt"] 里有提交时的工作流，可据此把 node_id 映射到 class_type。
        """
        match_type = match.get("type")

        if not outputs:
            return None

        if not match_type:
            # 没指定类型，返回第一个输出
            return next(iter(outputs.values()))

        # 从 history 的 prompt 里建立 node_id -> class_type 映射
        type_by_node: Dict[str, str] = {}
        if workflow_result and isinstance(workflow_result.get("prompt"), list) and len(workflow_result["prompt"]) >= 3:
            prompt_nodes = workflow_result["prompt"][2]
            if isinstance(prompt_nodes, dict):
                for nid, node in prompt_nodes.items():
                    if isinstance(node, dict) and "class_type" in node:
                        type_by_node[nid] = node["class_type"]

        # 优先精确匹配类型
        for node_id, output in outputs.items():
            if type_by_node.get(node_id) == match_type:
                return output
        # 退而求其次：按类型名子串匹配（如 VHS_VideoCombine）
        for node_id, output in outputs.items():
            if match_type.lower() in type_by_node.get(node_id, "").lower():
                return output
        # 都没匹配上，返回第一个
        return next(iter(outputs.values()))


# ============================================================
# 本地工作流执行器
# 统一的工作流提交、轮询、结果获取
# ============================================================
class LocalWorkflowExecutor:
    """本地工作流执行器"""
    
    def __init__(self, comfyui_url: str = ""):
        # 不写死 8188：跟随配置里的 ComfyUI 地址，否则用户在设置里改端口等于没改
        if not comfyui_url:
            try:
                from core.config import get_config
                comfyui_url = get_config().comfyui_url
            except Exception:  # noqa: BLE001
                comfyui_url = "http://127.0.0.1:8188"
        self.comfyui_url = comfyui_url.rstrip("/")
        self._jobs = {}  # 任务状态
    
    def submit(self, workflow: Dict[str, Any]) -> Dict[str, Any]:
        """
        提交工作流到ComfyUI执行
        
        Returns:
            {"prompt_id": str, "success": bool, "error": str}
        """
        try:
            import urllib.request
            import urllib.error

            # 位置式控件（_widgets_values / inputs 是数组）先归位成具名输入，
            # 否则 ComfyUI 会回 "Required input is missing: seed/steps"
            try:
                from workflow_engine.widget_normalizer import normalize as _normalize_widgets, has_positional_widgets
                from workflow_engine.widget_schema import ComfySchemaProvider
                if has_positional_widgets(workflow):
                    # 内置表没有的节点类型去问 ComfyUI 的 /object_info，别硬猜顺序
                    _provider = ComfySchemaProvider(self.comfyui_url)
                    workflow, _warns, _count = _normalize_widgets(workflow, schema_provider=_provider)
                    for _w in _warns[:3]:
                        log.warning("[submit] 控件归位: %s", _w)
            except Exception as _exc:  # noqa: BLE001
                log.warning("[submit] 控件归位失败: %s", _exc)

            # 瞬时失败重试（ComfyUI 偶发 5xx / 连接拒绝），最多 2 次
            data = json.dumps({"prompt": workflow}).encode("utf-8")
            result = None
            last_err = None
            for attempt in range(3):
                try:
                    req = urllib.request.Request(
                        f"{self.comfyui_url}/prompt",
                        data=data,
                        headers={"Content-Type": "application/json"},
                        method="POST"
                    )
                    with urllib.request.urlopen(req, timeout=30) as resp:
                        result = json.loads(resp.read().decode("utf-8"))
                    break
                except Exception as e:
                    last_err = e
                    if attempt < 2:
                        time.sleep(1.5 * (attempt + 1))
            if result is None:
                raise last_err

            prompt_id = result.get("prompt_id")
            if not prompt_id:
                return {"prompt_id": "", "success": False, "error": "未返回prompt_id"}
            
            # 记录任务
            self._jobs[prompt_id] = {
                "status": "running",
                "progress": 0,
                "submitted_at": time.time()
            }
            self._prune_jobs()
            
            return {"prompt_id": prompt_id, "success": True, "error": ""}
            
        except urllib.error.HTTPError as e:
            error_body = e.read().decode("utf-8", errors="replace")
            log.error("[LocalWorkflowExecutor] submit HTTP %s: %s", e.code, error_body[:1000])
            return {"prompt_id": "", "success": False, "error": f"HTTP {e.code}: {error_body[:500]}"}
        except Exception as e:
            log.error("[LocalWorkflowExecutor] submit failed: %s", e)
            return {"prompt_id": "", "success": False, "error": str(e)}
    
    def poll_status(self, prompt_id: str) -> Dict[str, Any]:
        """
        轮询任务状态（使用WebSocket真实进度）
        
        Returns:
            {"status": "generating|success|error", "progress": float, "error": str, "stage": str}
        """
        try:
            import urllib.request
            import time
            
            # 优先从WebSocket获取真实进度
            try:
                from .comfyui_websocket import get_websocket_manager
                ws_manager = get_websocket_manager()
                ws_progress = ws_manager.get_progress(prompt_id)
            except Exception:
                ws_progress = None
            
            # 查询队列状态
            req = urllib.request.Request(f"{self.comfyui_url}/queue")
            with urllib.request.urlopen(req, timeout=10) as resp:
                queue_result = json.loads(resp.read().decode("utf-8"))
            
            # 检查是否还在队列中
            queue_running = queue_result.get("queue_running", [])
            queue_pending = queue_result.get("queue_pending", [])
            
            in_running = any(item[1] == prompt_id for item in queue_running)
            in_pending = any(item[1] == prompt_id for item in queue_pending)
            
            if in_running:
                # 正在执行中，优先使用WebSocket真实进度（采样步进）
                if ws_progress is not None:
                    real_progress = ws_progress.get("progress", 0)
                    try:
                        real_progress = float(real_progress)
                    except (TypeError, ValueError):
                        real_progress = 0.0
                    node = ws_progress.get("node", "")
                    value = ws_progress.get("value")
                    max_val = ws_progress.get("max")
                    if real_progress >= 100:
                        return {"status": "generating", "progress": 95, "stage": "正在解码 / 封装视频", "error": ""}
                    step_stage = ""
                    try:
                        if max_val is not None and float(max_val) > 1:
                            step_stage = f"正在生成 {int(float(value or 0))}/{int(float(max_val))} 步"
                    except (TypeError, ValueError):
                        step_stage = ""
                    if not step_stage:
                        step_stage = f"正在生成 (节点 {node})" if node else "正在生成"
                    progress = max(0, min(99, int(round(real_progress))))
                    return {"status": "generating", "progress": progress, "stage": step_stage, "error": ""}
                
                # WebSocket没有进度数据，使用时间估算作为兜底（封顶85%，避免误会已经跑满）
                job_info = self._jobs.get(prompt_id, {})
                submitted_at = job_info.get("submitted_at", time.time())
                elapsed = time.time() - submitted_at
                estimated_progress = max(2, min(85, int(elapsed / 420 * 85)))
                wait_text = f"{int(elapsed // 60)} 分 {int(elapsed % 60)} 秒"
                return {
                    "status": "generating",
                    "progress": estimated_progress,
                    "stage": f"正在生成（已等待 {wait_text}，CPU 模型较慢请耐心等待）",
                    "error": "",
                }
            
            if in_pending:
                # 等待中
                return {"status": "waiting", "progress": 5, "stage": "排队等待", "error": ""}
            
            # 不在队列中，查询历史记录
            req = urllib.request.Request(f"{self.comfyui_url}/history/{prompt_id}")
            with urllib.request.urlopen(req, timeout=10) as resp:
                history_result = json.loads(resp.read().decode("utf-8"))
            
            if prompt_id in history_result:
                # 任务完成
                status_info = history_result[prompt_id].get("status", {})
                if status_info.get("status_str") == "success":
                    return {"status": "success", "progress": 100, "stage": "生成完成", "error": ""}
                else:
                    return {"status": "error", "progress": 0, "stage": "生成失败", "error": status_info.get("messages", "执行失败")}
            else:
                # 任务不存在，可能刚提交还没进入队列
                job_info = self._jobs.get(prompt_id, {})
                submitted_at = job_info.get("submitted_at", time.time())
                elapsed = time.time() - submitted_at
                if elapsed < 10:
                    # 刚提交不到10秒，认为正在初始化
                    return {"status": "generating", "progress": 2, "stage": "初始化", "error": ""}
                else:
                    # 超过10秒还没找到，认为失败
                    return {"status": "error", "progress": 0, "stage": "任务丢失", "error": "任务未在队列中找到，可能已超时或失败"}
            
        except Exception as e:
            # 单次查询失败（ComfyUI 正忙 / 短暂卡顿 / 连接抖动）不能直接把任务判死，
            # 连续失败到阈值才认为是真的挂了
            job_info = self._jobs.get(prompt_id) or {}
            fails = int(job_info.get("poll_errors", 0)) + 1
            job_info["poll_errors"] = fails
            self._jobs[prompt_id] = job_info
            if fails < 5:
                log.warning("[LocalWorkflowExecutor] poll_status 第%d次失败（继续重试）: %s", fails, e)
                return {
                    "status": "generating",
                    "progress": int(job_info.get("last_progress", 5)),
                    "stage": "生成中（状态查询重试中）",
                    "error": "",
                }
            log.error("[LocalWorkflowExecutor] poll_status 连续%d次失败，判定任务失败: %s", fails, e)
            return {"status": "error", "progress": 0, "stage": "查询失败", "error": str(e)}


    def cancel(self, prompt_id: str) -> Dict[str, Any]:
        """
        取消 ComfyUI 任务：
        1. 从队列里删掉（排队的任务）
        2. 如果正在跑，发 /interrupt（否则 GPU 会白烧到结束）
        """
        if not prompt_id:
            return {"success": False, "error": "缺少 prompt_id"}

        results = []
        for action, endpoint, payload in (
            ("删除队列", "/queue", {"delete": [prompt_id]}),
            # 新版 ComfyUI 支持带 prompt_id 的定向中断（避免误杀同时跑的另一个任务），
            # 老版本会报错，所以失败后再用裸 /interrupt 兜底
            ("定向中断", "/interrupt", {"prompt_id": prompt_id}),
            ("中断执行", "/interrupt", {}),
        ):
            try:
                import urllib.request
                req = urllib.request.Request(
                    f"{self.comfyui_url}{endpoint}",
                    data=json.dumps(payload).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=10):
                    results.append(f"{action}成功")
                if action == "定向中断":
                    break  # 定向成功就不需要裸中断，避免误杀别的任务
            except Exception as e:  # noqa: BLE001
                if action == "中断执行":
                    results.append(f"{action}失败: {e}")
                else:
                    continue

        job = self._jobs.get(prompt_id)
        if job is not None:
            job["status"] = "cancelled"

        return {"success": True, "detail": "；".join(results)}

    def _prune_jobs(self, keep: int = 200) -> None:
        """任务表只保留最近的记录，避免长跑后内存只增不减"""
        if len(self._jobs) <= keep:
            return
        finished = [(pid, info) for pid, info in self._jobs.items()
                    if info.get("status") in ("success", "error", "cancelled")]
        finished.sort(key=lambda item: item[1].get("submitted_at", 0))
        for pid, _info in finished[: max(0, len(self._jobs) - keep)]:
            self._jobs.pop(pid, None)

    def get_result(self, prompt_id: str, output_mapping: Dict[str, Any]) -> Dict[str, Any]:
        """
        获取任务结果
        
        Args:
            prompt_id: 任务ID
            output_mapping: 输出映射配置
        
        Returns:
            {"success": bool, "type": str, "url": str, "local_path": str, "metadata": dict, "error": str}
        """
        try:
            import urllib.request
            
            # 查询历史记录
            req = urllib.request.Request(f"{self.comfyui_url}/history/{prompt_id}")
            with urllib.request.urlopen(req, timeout=10) as resp:
                history_result = json.loads(resp.read().decode("utf-8"))
            
            if prompt_id not in history_result:
                return {"success": False, "type": "video", "url": "", "local_path": "", "metadata": {}, "error": "任务不存在"}
            
            # 提取输出
            extractor = OutputExtractor(output_mapping, self.comfyui_url)
            result = extractor.extract(history_result[prompt_id], prompt_id)

            # 文件级校验：ComfyUI 偶尔会返回"成功"但产物是 0 字节/已被清理，
            # 这种坏文件一路传到合成环节只会变成"视频不存在"，必须在这里拦住
            local_path = result.get("local_path") or ""
            if result.get("success") and local_path:
                from pathlib import Path as _Path
                p = _Path(local_path)
                if not p.exists():
                    return {**result, "success": False, "error": f"生成产物不存在：{local_path}"}
                if p.stat().st_size == 0:
                    return {**result, "success": False, "error": f"生成产物为空文件（0 字节）：{local_path}"}
            return result
            
        except Exception as e:
            log.error("[LocalWorkflowExecutor] get_result failed: %s", e)
            return {"success": False, "type": "video", "url": "", "local_path": "", "metadata": {}, "error": str(e)}
    
    def generate(self, workflow: Dict[str, Any], 
                 output_mapping: Dict[str, Any],
                 progress_callback: Optional[Callable[[str, float], None]] = None,
                 poll_interval: float = 2.0,
                 timeout: float = 300.0) -> Dict[str, Any]:
        """
        完整的生成流程：提交 → 轮询 → 获取结果
        
        Args:
            workflow: 工作流
            output_mapping: 输出映射配置
            progress_callback: 进度回调
            poll_interval: 轮询间隔（秒）
            timeout: 超时时间（秒）
        
        Returns:
            {"success": bool, "type": str, "url": str, "local_path": str, "metadata": dict, "error": str}
        """
        # 1. 提交工作流
        if progress_callback:
            progress_callback("提交工作流", 5)
        
        submit_result = self.submit(workflow)
        if not submit_result["success"]:
            return {"success": False, "type": "video", "url": "", "local_path": "", "metadata": {}, "error": submit_result["error"]}
        
        prompt_id = submit_result["prompt_id"]
        
        # 2. 轮询状态
        start_time = time.time()
        last_progress = -1
        while time.time() - start_time < timeout:
            status = self.poll_status(prompt_id)

            if progress_callback and status["progress"] != last_progress:
                progress_callback(status["status"], status["progress"])
                last_progress = status["progress"]

            # poll_status 返回 success/error，对齐这两个（不是 completed/failed）
            if status["status"] == "success":
                break
            elif status["status"] == "error":
                return {"success": False, "type": "video", "url": "", "local_path": "", "metadata": {}, "error": status["error"]}

            time.sleep(poll_interval)

        # 3. 获取结果
        if progress_callback:
            progress_callback("获取结果", 95)

        return self.get_result(prompt_id, output_mapping)


# ============================================================
# 工作流模板管理器
# 加载、验证、管理工作流模板
# ============================================================
class WorkflowTemplateManager:
    """工作流模板管理器"""
    
    def __init__(self, template_dir: Optional[str] = None):
        if template_dir is None:
            # 默认模板目录（独立后端项目，不依赖ComfyUI的folder_paths）
            extension_dir = os.path.dirname(os.path.abspath(__file__))
            template_dir = os.path.join(extension_dir, "workflow_templates")
        
        self.template_dir = template_dir
        self._templates = {}
        
        # 确保模板目录存在
        os.makedirs(template_dir, exist_ok=True)
    
    def load_template(self, template_name: str) -> Optional[Dict[str, Any]]:
        """加载工作流模板"""
        from workflow_engine.workflow_manager import is_safe_template_id
        if not is_safe_template_id(template_name):
            log.warning("[WorkflowTemplateManager] 非法模板名: %r", template_name)
            return None
        if template_name in self._templates:
            return self._templates[template_name]
        
        template_path = os.path.join(self.template_dir, f"{template_name}.json")
        if not os.path.exists(template_path):
            log.warning("[WorkflowTemplateManager] 模板不存在: %s", template_path)
            return None
        
        try:
            with open(template_path, "r", encoding="utf-8") as f:
                template = json.load(f)
            self._templates[template_name] = template
            return template
        except Exception as e:
            log.error("[WorkflowTemplateManager] 加载模板失败: %s", e)
            return None
    
    def save_template(self, template_name: str, template: Dict[str, Any]) -> bool:
        """保存工作流模板"""
        from workflow_engine.workflow_manager import is_safe_template_id
        if not is_safe_template_id(template_name):
            log.warning("[WorkflowTemplateManager] 非法模板名，拒绝保存: %r", template_name)
            return False
        try:
            template_path = os.path.join(self.template_dir, f"{template_name}.json")
            with open(template_path, "w", encoding="utf-8") as f:
                json.dump(template, f, ensure_ascii=False, indent=2)
            self._templates[template_name] = template
            return True
        except Exception as e:
            log.error("[WorkflowTemplateManager] 保存模板失败: %s", e)
            return False
    
    def list_templates(self) -> List[str]:
        """列出所有可用模板"""
        if not os.path.exists(self.template_dir):
            return []
        return [f.replace(".json", "") for f in os.listdir(self.template_dir) if f.endswith(".json")]
    
    def validate_template(self, template: Dict[str, Any]) -> Dict[str, Any]:
        """验证工作流模板"""
        errors = []
        
        # 检查必要字段
        if "name" not in template:
            errors.append("缺少name字段")
        if "workflow" not in template:
            errors.append("缺少workflow字段")
        if "param_mapping" not in template:
            errors.append("缺少param_mapping字段")
        if "output_mapping" not in template:
            errors.append("缺少output_mapping字段")
        
        # 检查工作流格式
        if "workflow" in template:
            workflow = template["workflow"]
            if not isinstance(workflow, dict):
                errors.append("workflow必须是字典格式")
            elif len(workflow) == 0:
                errors.append("workflow为空")
        
        return {
            "valid": len(errors) == 0,
            "errors": errors
        }


# 全局单例
_workflow_manager = None

def get_workflow_manager() -> WorkflowTemplateManager:
    """获取工作流模板管理器单例"""
    global _workflow_manager
    if _workflow_manager is None:
        _workflow_manager = WorkflowTemplateManager()
    return _workflow_manager
