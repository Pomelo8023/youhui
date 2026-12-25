/**
 * ComfyUI 兼容层 v1.0.0
 * 模拟ComfyUI前端核心API，让Pomelo H3 Pro前端代码能在独立应用里运行
 */

console.log("[Compat] ComfyUI兼容层加载中...");

// ============================================================
// 全局状态
// ============================================================
var _compat_state = {
  extensions: [],
  nodeDefs: {},
  graph: {
    nodes: [],
    _nodes_by_id: {},
    _next_id: 1,
  },
  widgets: {},
  api_base: "http://127.0.0.1:8188",
};

// ============================================================
// API 对象
// ============================================================
var api = {
  base: _compat_state.api_base,

  // 获取节点定义
  getNodeDefs: async function() {
    console.log("[Compat] api.getNodeDefs() called");
    return _compat_state.nodeDefs;
  },

  // 队列提示
  queuePrompt: async function(number, workflow) {
    console.log("[Compat] api.queuePrompt() called", number);
    return { prompt_id: "compat_" + Date.now()(), number: number };
  },

  // 获取历史
  getHistory: async function(maxItems) {
    console.log("[Compat] api.getHistory() called");
    return {};
  },

  // 获取队列
  getQueue: async function() {
    console.log("[Compat] api.getQueue() called");
    return { queue_running: [], queue_pending: [] };
  },

  // 中断
  interrupt: async function() {
    console.log("[Compat] api.interrupt() called");
    return {};
  },

  // 上传图片
  uploadImage: async function(file, overwrite) {
    console.log("[Compat] api.uploadImage() called", file.name);
    return { name: file.name, subfolder: "", type: "input" };
  },

  // fetch封装
  fetch: async function(url, options) {
    console.log("[Compat] api.fetch() called", url);
    try {
      var fullUrl = url.startsWith("http") ? url : this.base + url;
      var response = await fetch(fullUrl, options);
      return response;
    } catch (e) {
      console.warn("[Compat] api.fetch failed:", e);
      return { ok: false, json: async () => ({}) };
    }
  },
};

// ============================================================
// 图对象
// ============================================================
var graph = {
  _nodes: _compat_state.graph.nodes,

  // 添加节点
  add: function(node) {
    console.log("[Compat] graph.add() called", node.type);
    node.id = _compat_state.graph._next_id++;
    _compat_state.graph.nodes.push(node);
    _compat_state.graph._nodes_by_id[node.id] = node;
    return node;
  },

  // 移除节点
  remove: function(node) {
    console.log("[Compat] graph.remove() called", node.id);
    var idx = _compat_state.graph.nodes.indexOf(node);
    if (idx >= 0) _compat_state.graph.nodes.splice(idx, 1);
    delete _compat_state.graph._nodes_by_id[node.id];
  },

  // 按类型查找节点
  findNodesByType: function(type) {
    console.log("[Compat] graph.findNodesByType() called", type);
    return _compat_state.graph.nodes.filter(function(n) { return n.type === type; });
  },

  // 按ID获取节点
  getNodeById: function(id) {
    return _compat_state.graph._nodes_by_id[id];
  },

  // 获取所有节点
  getNodes: function() {
    return _compat_state.graph.nodes;
  },

  // 序列化
  serialize: function() {
    console.log("[Compat] graph.serialize() called");
    return { nodes: _compat_state.graph.nodes.map(function(n) { return { id: n.id, type: n.type, widgets: n.widgets_values || [] }; }) };
  },

  // 配置改变
  change: function() {
    console.log("[Compat] graph.change() called");
  },

  // 触发事件
  trigger: function(event, detail) {
    console.log("[Compat] graph.trigger() called", event);
  },

  // 连接
  connect: function() {
    console.log("[Compat] graph.connect() called");
  },

  // 开始连接
  startConnect: function() {
    console.log("[Compat] graph.startConnect() called");
  },

  // 结束连接
  endConnect: function() {
    console.log("[Compat] graph.endConnect() called");
  },

  // 释放
  release: function() {
    console.log("[Compat] graph.release() called");
  },

  // 加载工作流
  load: function(data) {
    console.log("[Compat] graph.load() called");
  },

  // 清空
  clear: function() {
    console.log("[Compat] graph.clear() called");
    _compat_state.graph.nodes = [];
    _compat_state.graph._nodes_by_id = {};
    _compat_state.graph._next_id = 1;
  },

  // 排列
  arrange: function() {
    console.log("[Compat] graph.arrange() called");
  },

  // 缩放
  zoom: function() {
    console.log("[Compat] graph.zoom() called");
  },

  // 重置视图
  resetView: function() {
    console.log("[Compat] graph.resetView() called");
  },

  // 适配
  fit: function() {
    console.log("[Compat] graph.fit() called");
  },

  // 复制
  copy: function() {
    console.log("[Compat] graph.copy() called");
  },

  // 粘贴
  paste: function() {
    console.log("[Compat] graph.paste() called");
  },

  // 撤销
  undo: function() {
    console.log("[Compat] graph.undo() called");
  },

  // 重做
  redo: function() {
    console.log("[Compat] graph.redo() called");
  },

  // 选中
  select: function() {
    console.log("[Compat] graph.select() called");
  },

  // 取消选中
  deselect: function() {
    console.log("[Compat] graph.deselect() called");
  },

  // 获取选中节点
  getSelectedNodes: function() {
    return [];
  },

  // 获取选中链接
  getSelectedLinks: function() {
    return [];
  },

  // 节点数量
  get length() {
    return _compat_state.graph.nodes.length;
  },
};

// ============================================================
// 节点基类
// ============================================================
function LGraphNode() {
  this.id = 0;
  this.type = "";
  this.title = "";
  this.size = [200, 100];
  this.pos = [0, 0];
  this.widgets = [];
  this.widgets_values = [];
  this.inputs = [];
  this.outputs = [];
  this.properties = {};
  this.flags = {};
  this.color = "#222";
  this.bgcolor = "#333";
}

LGraphNode.prototype.onAdded = function() { console.log("[Compat] LGraphNode.onAdded() called"); };
LGraphNode.prototype.onRemoved = function() { console.log("[Compat] LGraphNode.onRemoved() called"); };
LGraphNode.prototype.onExecuted = function(message) { console.log("[Compat] LGraphNode.onExecuted() called"); };
LGraphNode.prototype.onConfigure = function(data) { console.log("[Compat] LGraphNode.onConfigure() called"); };
LGraphNode.prototype.onDrawBackground = function(ctx, canvas) { console.log("[Compat] LGraphNode.onDrawBackground() called"); };
LGraphNode.prototype.onDrawForeground = function(ctx, canvas) { console.log("[Compat] LGraphNode.onDrawForeground() called"); };
LGraphNode.prototype.onMouseDown = function(e, pos) { console.log("[Compat] LGraphNode.onMouseDown() called"); };
LGraphNode.prototype.onMouseMove = function(e, pos) { console.log("[Compat] LGraphNode.onMouseMove() called"); };
LGraphNode.prototype.onMouseUp = function(e, pos) { console.log("[Compat] LGraphNode.onMouseUp() called"); };
LGraphNode.prototype.onDblClick = function(e, pos) { console.log("[Compat] LGraphNode.onDblClick() called"); };
LGraphNode.prototype.onKeyDown = function(e) { console.log("[Compat] LGraphNode.onKeyDown() called"); };
LGraphNode.prototype.onKeyUp = function(e) { console.log("[Compat] LGraphNode.onKeyUp() called"); };
LGraphNode.prototype.onConnectionsChange = function(type, index, connected, link_info) { console.log("[Compat] LGraphNode.onConnectionsChange() called"); };
LGraphNode.prototype.onPropertyChanged = function(name, value) { console.log("[Compat] LGraphNode.onPropertyChanged() called"); };
LGraphNode.prototype.onSerialize = function(data) { console.log("[Compat] LGraphNode.onSerialize() called"); };
LGraphNode.prototype.onGetInputs = function() { return []; };
LGraphNode.prototype.onGetOutputs = function() { return []; };
LGraphNode.prototype.computeSize = function() { return this.size; };
LGraphNode.prototype.setSize = function(size) { this.size = size; };
LGraphNode.prototype.setProperty = function(name, value) { this.properties[name] = value; };
LGraphNode.prototype.getProperty = function(name) { return this.properties[name]; };
LGraphNode.prototype.addWidget = function(type, name, value, callback, options) {
  var widget = { type: type, name: name, value: value, callback: callback || function() {}, options: options || {} };
  this.widgets.push(widget);
  this.widgets_values.push(value);
  return widget;
};
LGraphNode.prototype.addInput = function(name, type, options) {
  this.inputs.push({ name: name, type: type, link: null, ...(options || {}) });
};
LGraphNode.prototype.addOutput = function(name, type, options) {
  this.outputs.push({ name: name, type: type, links: [], ...(options || {}) });
};
LGraphNode.prototype.disconnectInput = function(slot) { if (this.inputs[slot]) this.inputs[slot].link = null; };
LGraphNode.prototype.disconnectOutput = function(slot) { if (this.outputs[slot]) this.outputs[slot].links = []; };
LGraphNode.prototype.isInputConnected = function(slot) { return !!(this.inputs[slot] && this.inputs[slot].link); };
LGraphNode.prototype.isOutputConnected = function(slot) { return !!(this.outputs[slot] && this.outputs[slot].links && this.outputs[slot].links.length); };

// ============================================================
// Widget 类型
// ============================================================
var ComfyWidgets = {
  STRING: function(node, inputName, inputData, app) {
    var widget = node.addWidget("text", inputName, inputData[1]?.default || "", function(v) {}, {});
    return { widget: widget };
  },
  NUMBER: function(node, inputName, inputData, app) {
    var widget = node.addWidget("number", inputName, inputData[1]?.default || 0, function(v) {}, {});
    return { widget: widget };
  },
  INT: function(node, inputName, inputData, app) {
    var widget = node.addWidget("number", inputName, inputData[1]?.default || 0, function(v) {}, {});
    return { widget: widget };
  },
  FLOAT: function(node, inputName, inputData, app) {
    var widget = node.addWidget("number", inputName, inputData[1]?.default || 0, function(v) {}, {});
    return { widget: widget };
  },
  BOOLEAN: function(node, inputName, inputData, app) {
    var widget = node.addWidget("toggle", inputName, inputData[1]?.default || false, function(v) {}, {});
    return { widget: widget };
  },
  COMBO: function(node, inputName, inputData, app) {
    var widget = node.addWidget("combo", inputName, inputData[0]?.[0] || "", function(v) {}, { values: inputData[0] || [] });
    return { widget: widget };
  },
  IMAGEUPLOAD: function(node, inputName, inputData, app) {
    var widget = node.addWidget("image", inputName, "", function(v) {}, {});
    return { widget: widget };
  },
};

// ============================================================
// App 对象
// ============================================================
var app = {
  api: api,
  graph: graph,
  canvas: {
    graph: graph,
    dsp: { w: 1920, h: 1080 },
    visible: true,
    zoom: 1,
    offset: [0, 0],
    node_dragged: null,
    selected_node: null,
    connecting_node: null,
    dragging_canvas: false,
    panning: false,
    allow_interaction: true,
    show_info: true,
    highlight_links: true,
    highlight_mode: 2,
    bgcolor: "#F1F3EE",
    bgimage: null,
    clear: function() { console.log("[Compat] canvas.clear() called"); },
    setZoom: function(zoom, center) { console.log("[Compat] canvas.setZoom() called", zoom); },
    setZoomOnNode: function(node) { console.log("[Compat] canvas.setZoomOnNode() called"); },
    centerOnNode: function(node) { console.log("[Compat] canvas.centerOnNode() called"); },
    selectNode: function(node, add) { console.log("[Compat] canvas.selectNode() called"); },
    deselectNode: function(node) { console.log("[Compat] canvas.deselectNode() called"); },
    selectNodes: function(nodes) { console.log("[Compat] canvas.selectNodes() called"); },
    deselectAllNodes: function() { console.log("[Compat] canvas.deselectAllNodes() called"); },
    getSelectedNodes: function() { return []; },
    getSelectedLinks: function() { return []; },
    isNodeOver: function(node, x, y) { return false; },
    isOverNode: function(x, y) { return null; },
    draw: function(force) { console.log("[Compat] canvas.draw() called"); },
    drawBackCanvas: function(force) { console.log("[Compat] canvas.drawBackCanvas() called"); },
    drawFrontCanvas: function() { console.log("[Compat] canvas.drawFrontCanvas() called"); },
    processContextMenu: function(node, e) { console.log("[Compat] canvas.processContextMenu() called"); },
    processMouseDown: function(e) { console.log("[Compat] canvas.processMouseDown() called"); },
    processMouseMove: function(e) { console.log("[Compat] canvas.processMouseMove() called"); },
    processMouseUp: function(e) { console.log("[Compat] canvas.processMouseUp() called"); },
    processMouseWheel: function(e) { console.log("[Compat] canvas.processMouseWheel() called"); },
    processKeyDown: function(e) { console.log("[Compat] canvas.processKeyDown() called"); },
    processKeyUp: function(e) { console.log("[Compat] canvas.processKeyUp() called"); },
    updateCanvasPosition: function() { console.log("[Compat] canvas.updateCanvasPosition() called"); },
    computeVisibleNodes: function() { return []; },
    copyToClipboard: function(nodes) { console.log("[Compat] canvas.copyToClipboard() called"); },
    pasteFromClipboard: function() { console.log("[Compat] canvas.pasteFromClipboard() called"); },
    deleteSelectedNodes: function() { console.log("[Compat] canvas.deleteSelectedNodes() called"); },
    cloneSelectedNodes: function() { console.log("[Compat] canvas.cloneSelectedNodes() called"); },
    collapseSelectedNodes: function() { console.log("[Compat] canvas.collapseSelectedNodes() called"); },
    pinSelectedNodes: function() { console.log("[Compat] canvas.pinSelectedNodes() called"); },
    bypassSelectedNodes: function() { console.log("[Compat] canvas.bypassSelectedNodes() called"); },
    muteSelectedNodes: function() { console.log("[Compat] canvas.muteSelectedNodes() called"); },
    groupSelectedNodes: function() { console.log("[Compat] canvas.groupSelectedNodes() called"); },
    arrangeSelectedNodes: function() { console.log("[Compat] canvas.arrangeSelectedNodes() called"); },
  },

  // 注册扩展
  registerExtension: function(extension) {
    console.log("[Compat] app.registerExtension() called:", extension.name);
    _compat_state.extensions.push(extension);

    // 立即执行beforeRegisterNodeDef，注册我们的目标节点
    if (extension.beforeRegisterNodeDef) {
      var nodeDef = {
        name: "Pomelo_H3UnifiedControlDesk",
        display_name: "Pomelo H3 Unified Control Desk",
        category: "Pomelo",
        input: { required: {}, optional: {} },
        output: [],
        output_name: [],
        properties: {},
        description: "Pomelo H3 Pro Unified Control Desk",
      };
      var nodeType = function() { LGraphNode.call(this); this.type = "Pomelo_H3UnifiedControlDesk"; };
      nodeType.prototype = Object.create(LGraphNode.prototype);
      nodeType.prototype.constructor = nodeType;
      nodeType.title = "Pomelo H3 Unified Control Desk";
      nodeType.comfyClass = "Pomelo_H3UnifiedControlDesk";

      try {
        extension.beforeRegisterNodeDef(nodeType, nodeDef, app);
        console.log("[Compat] beforeRegisterNodeDef executed for Pomelo_H3UnifiedControlDesk");
      } catch (e) {
        console.error("[Compat] beforeRegisterNodeDef error:", e);
      }
    }

    // 执行init
    if (extension.init) {
      try {
        extension.init(app);
        console.log("[Compat] extension.init executed");
      } catch (e) {
        console.error("[Compat] extension.init error:", e);
      }
    }

    // 执行setup
    if (extension.setup) {
      try {
        extension.setup(app);
        console.log("[Compat] extension.setup executed");
      } catch (e) {
        console.error("[Compat] extension.setup error:", e);
      }
    }
  },

  // 注册自定义节点
  registerNodeDef: function(nodeId, nodeDef) {
    console.log("[Compat] app.registerNodeDef() called:", nodeId);
    _compat_state.nodeDefs[nodeId] = nodeDef;
  },

  // 加载工作流
  loadGraphData: async function(data) {
    console.log("[Compat] app.loadGraphData() called");
  },

  // 加载工作流文件
  loadWorkflowFile: async function(file) {
    console.log("[Compat] app.loadWorkflowFile() called");
  },

  // 保存工作流
  graphToPrompt: function(graph) {
    console.log("[Compat] app.graphToPrompt() called");
    return { workflow: {}, output: {} };
  },

  // 队列提示
  queuePrompt: async function(number, workflow) {
    console.log("[Compat] app.queuePrompt() called");
    return api.queuePrompt(number, workflow);
  },

  // 刷新节点定义
  refreshComboInNode: function(node, widget) {
    console.log("[Compat] app.refreshComboInNode() called");
  },

  // 刷新所有节点
  refreshComboInNodes: function() {
    console.log("[Compat] app.refreshComboInNodes() called");
  },

  // 显示信息
  ui: {
    settings: {
      get: function(key) { return null; },
      set: function(key, value) {},
      settingElements: {},
    },
    dialog: {
      show: function(text) { console.log("[Compat] ui.dialog.show() called", text); },
      close: function() { console.log("[Compat] ui.dialog.close() called"); },
    },
    contextmenu: {
      show: function(e, items) { console.log("[Compat] ui.contextmenu.show() called"); },
      close: function() { console.log("[Compat] ui.contextmenu.close() called"); },
    },
    dragOver: function(e) { console.log("[Compat] ui.dragOver() called"); },
    drop: function(e) { console.log("[Compat] ui.drop() called"); },
    copy: function() { console.log("[Compat] ui.copy() called"); },
    paste: function() { console.log("[Compat] ui.paste() called"); },
    cut: function() { console.log("[Compat] ui.cut() called"); },
    delete: function() { console.log("[Compat] ui.delete() called"); },
    undo: function() { console.log("[Compat] ui.undo() called"); },
    redo: function() { console.log("[Compat] ui.redo() called"); },
    selectAll: function() { console.log("[Compat] ui.selectAll() called"); },
    deselectAll: function() { console.log("[Compat] ui.deselectAll() called"); },
    center: function() { console.log("[Compat] ui.center() called"); },
    zoomIn: function() { console.log("[Compat] ui.zoomIn() called"); },
    zoomOut: function() { console.log("[Compat] ui.zoomOut() called"); },
    zoomReset: function() { console.log("[Compat] ui.zoomReset() called"); },
    fitView: function() { console.log("[Compat] ui.fitView() called"); },
    arrange: function() { console.log("[Compat] ui.arrange() called"); },
    save: function() { console.log("[Compat] ui.save() called"); },
    load: function() { console.log("[Compat] ui.load() called"); },
    export: function() { console.log("[Compat] ui.export() called"); },
    queue: function() { console.log("[Compat] ui.queue() called"); },
    interrupt: function() { console.log("[Compat] ui.interrupt() called"); },
    refresh: function() { console.log("[Compat] ui.refresh() called"); },
  },

  // 快捷键
  hotkeys: {
    add: function(key, callback) { console.log("[Compat] app.hotkeys.add() called", key); },
    remove: function(key) { console.log("[Compat] app.hotkeys.remove() called", key); },
  },

  // 扩展
  extensions: {
    register: function(extension) { console.log("[Compat] app.extensions.register() called"); app.registerExtension(extension); },
  },

  // 版本
  version: "0.34.0-compat",
};

// ============================================================
// 全局变量暴露
// ============================================================
window.app = app;
window.api = api;
window.graph = graph;
window.LGraphNode = LGraphNode;
window.ComfyWidgets = ComfyWidgets;

// ============================================================
// 工具函数
// ============================================================
window.$el = function(tag, attrs, children) {
  var el = document.createElement(tag);
  if (attrs) {
    for (var key in attrs) {
      if (key === "style" && typeof attrs[key] === "object") {
        Object.assign(el.style, attrs[key]);
      } else if (key.startsWith("on") && typeof attrs[key] === "function") {
        el.addEventListener(key.slice(2).toLowerCase(), attrs[key]);
      } else if (key === "class") {
        el.className = attrs[key];
      } else if (key === "text") {
        el.textContent = attrs[key];
      } else if (key === "html") {
        el.innerHTML = attrs[key];
      } else {
        el.setAttribute(key, attrs[key]);
      }
    }
  }
  if (children) {
    if (Array.isArray(children)) {
      children.forEach(function(child) {
        if (typeof child === "string") {
          el.appendChild(document.createTextNode(child));
        } else if (child instanceof Node) {
          el.appendChild(child);
        }
      });
    } else if (typeof children === "string") {
      el.textContent = children;
    } else if (children instanceof Node) {
      el.appendChild(children);
    }
  }
  return el;
};

// ============================================================
// 初始化
// ============================================================
console.log("[Compat] ComfyUI兼容层加载完成");
console.log("[Compat] app对象已创建，等待扩展注册...");

// 延迟触发app就绪事件
setTimeout(function() {
  console.log("[Compat] 触发app就绪事件");
  if (typeof window.onComfyUIReady === "function") {
    window.onComfyUIReady(app);
  }
}, 100);
