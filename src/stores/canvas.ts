/**
 * 柚绘 - 无限画布 Store
 *
 * 生命周期：
 *   load(projectId, episode, episodeShots)
 *   → 从后端取画布（失败回退 localStorage）
 *   → 用当前项目分镜 reconcile
 *   → Vue Flow 负责拖拽/缩放，画布文档只存布局
 *   → 拖动结束/撤销重做/自动排布后防抖保存
 */
import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import type { Shot } from '../types'
import type {
  AssetType,
  CanvasDocument,
  CanvasFlowEdge,
  CanvasFlowNode,
  CanvasNode,
} from '../canvas/types'
import {
  assetNodeId,
  autoLayoutCanvas,
  buildCanvasDocument,
  canvasStorageKey,
  cloneDocument,
  createAssetNode,
  reconcileCanvas,
  referenceEdgeId,
  shotNodeId,
} from '../canvas/ops'
import {
  CanvasRevisionConflictError,
  fetchCanvas,
  saveCanvas,
} from '../lib/api-canvas'

export type CanvasSaveResult = 'remote' | 'local' | 'conflict' | 'skipped'

const HISTORY_LIMIT = 40
const AUTOSAVE_DELAY = 700

function readLocal(projectId: string, episode: number): CanvasDocument | null {
  try {
    const raw = localStorage.getItem(canvasStorageKey(projectId, episode))
    if (!raw) return null
    const parsed = JSON.parse(raw)
    if (!parsed || typeof parsed !== 'object') return null
    if (!Array.isArray(parsed.nodes) || !Array.isArray(parsed.edges)) return null
    return parsed as CanvasDocument
  } catch {
    return null
  }
}

function writeLocal(doc: CanvasDocument): void {
  try {
    localStorage.setItem(canvasStorageKey(doc.projectId, doc.episode), JSON.stringify(doc))
  } catch {
    // 本地缓存失败不阻塞主流程，后端保存仍是主路径
  }
}

function toFlowNode(node: CanvasNode): CanvasFlowNode {
  if (node.type === 'asset') {
    return {
      id: node.id,
      type: 'asset',
      position: { x: node.position.x, y: node.position.y },
      width: node.width,
      height: node.height,
      data: {
        assetType: String(node.data?.assetType || 'character'),
        assetId: String(node.data?.assetId || ''),
      },
      connectable: true,
    } as CanvasFlowNode
  }
  return {
    id: node.id,
    type: 'shot',
    position: { x: node.position.x, y: node.position.y },
    width: node.width,
    height: node.height,
    data: { shotId: String(node.data?.shotId || '') },
    connectable: true,
  } as CanvasFlowNode
}

function toFlowEdges(doc: CanvasDocument): CanvasFlowEdge[] {
  return doc.edges.map((edge) => {
    const isReference = edge.data?.relation === 'reference'
    return {
      ...edge,
      type: isReference ? 'reference' : (edge.type || 'smoothstep'),
      className: isReference ? 'edge-reference' : 'edge-sequence',
      selectable: false,
      focusable: false,
    }
  }) as CanvasFlowEdge[]
}

function sameGraph(a: CanvasDocument, b: CanvasDocument): boolean {
  const brief = (doc: CanvasDocument) => JSON.stringify({
    nodes: doc.nodes.map((n) => ({
      id: n.id,
      type: n.type,
      shotId: n.data?.shotId,
      assetType: n.data?.assetType,
      assetId: n.data?.assetId,
      x: n.position.x,
      y: n.position.y,
    })),
    edges: doc.edges.map((e) => ({
      id: e.id,
      source: e.source,
      target: e.target,
      sourceHandle: e.sourceHandle,
      targetHandle: e.targetHandle,
    })),
  })
  return brief(a) === brief(b)
}

function sameDocumentContent(a: CanvasDocument, b: CanvasDocument): boolean {
  return JSON.stringify({
    title: a.title,
    viewport: a.viewport,
    nodes: a.nodes,
    edges: a.edges,
  }) === JSON.stringify({
    title: b.title,
    viewport: b.viewport,
    nodes: b.nodes,
    edges: b.edges,
  })
}

export const useCanvasStore = defineStore('canvas', () => {
  const doc = ref<CanvasDocument | null>(null)
  const flowNodes = ref<CanvasFlowNode[]>([])
  const flowEdges = ref<CanvasFlowEdge[]>([])

  const loading = ref(false)
  const saving = ref(false)
  const dirty = ref(false)
  const offline = ref(false)
  const savedLocally = ref(false)
  const error = ref('')
  const selectedNodeId = ref<string | null>(null)
  const past = ref<CanvasDocument[]>([])
  const future = ref<CanvasDocument[]>([])
  const lastSavedAt = ref(0)
  /** 初次加载后如何定位视口：新画布 fitView，已有画布恢复上次视口 */
  const initialView = ref<'fit' | 'viewport'>('fit')

  let saveTimer: ReturnType<typeof setTimeout> | null = null
  let dragSnapshot: CanvasDocument | null = null

  const canUndo = computed(() => past.value.length > 0)
  const canRedo = computed(() => future.value.length > 0)
  const selectedNode = computed(() =>
    selectedNodeId.value ? doc.value?.nodes.find((node) => node.id === selectedNodeId.value) || null : null,
  )
  const shotCount = computed(() => doc.value?.nodes.filter((node) => node.type === 'shot').length || 0)

  function clearSaveTimer() {
    if (saveTimer) {
      clearTimeout(saveTimer)
      saveTimer = null
    }
  }

  function rebuildFlow(document: CanvasDocument) {
    flowNodes.value = document.nodes.map(toFlowNode)
    flowEdges.value = toFlowEdges(document)
  }

  function hydrate(document: CanvasDocument, mode: 'fit' | 'viewport') {
    clearSaveTimer()
    doc.value = document
    rebuildFlow(document)
    past.value = []
    future.value = []
    selectedNodeId.value = null
    dirty.value = false
    error.value = ''
    initialView.value = mode
    if (document.revision > 0) lastSavedAt.value = document.updatedAt || Date.now()
  }

  /** 把 Vue Flow 中拖拽后的节点坐标同步回文档 */
  function syncPositionsFromFlow() {
    if (!doc.value) return
    const positionById = new Map(flowNodes.value.map((node) => [node.id, node.position]))
    let changed = false
    const nodes = doc.value.nodes.map((node) => {
      const position = positionById.get(node.id)
      if (!position) return node
      if (node.position.x === position.x && node.position.y === position.y) return node
      changed = true
      return { ...node, position: { x: position.x, y: position.y } }
    })
    if (changed) doc.value = { ...doc.value, nodes }
  }

  function captureSnapshot(): CanvasDocument | null {
    if (!doc.value) return null
    syncPositionsFromFlow()
    return cloneDocument(doc.value)
  }

  function pushPast(snapshot: CanvasDocument | null) {
    if (!snapshot) return
    past.value = [...past.value.slice(-(HISTORY_LIMIT - 1)), snapshot]
    future.value = []
  }

  function applyDocument(next: CanvasDocument, recordHistory = true) {
    if (recordHistory && doc.value) {
      pushPast(captureSnapshot())
    }
    const selectedStillExists = selectedNodeId.value
      ? next.nodes.some((node) => node.id === selectedNodeId.value)
      : false
    if (!selectedStillExists) selectedNodeId.value = null
    doc.value = next
    rebuildFlow(next)
    dirty.value = true
    scheduleSave()
  }

  function scheduleSave(delay = AUTOSAVE_DELAY) {
    clearSaveTimer()
    saveTimer = setTimeout(() => {
      void save()
    }, delay)
  }

  async function load(projectId: string, episode: number, shots: Shot[], title = '项目画布') {
    loading.value = true
    error.value = ''
    offline.value = false
    savedLocally.value = false
    clearSaveTimer()

    let remoteDoc: CanvasDocument | null = null
    let localDoc: CanvasDocument | null = null
    try {
      remoteDoc = await fetchCanvas(projectId, episode)
    } catch (e: any) {
      offline.value = true
      error.value = e?.message || '读取画布失败，已使用本地缓存'
      localDoc = readLocal(projectId, episode)
    }

    const baseDoc = remoteDoc || localDoc
    let next: CanvasDocument
    if (baseDoc) {
      next = reconcileCanvas(baseDoc, shots)
    } else {
      next = buildCanvasDocument(projectId, episode, shots, title)
    }
    next.projectId = projectId
    next.episode = episode
    next.id = next.id || `canvas_${projectId}_${episode}`
    next.title = next.title || title

    hydrate(next, baseDoc ? 'viewport' : 'fit')
    loading.value = false

    const graphChanged = Boolean(remoteDoc && !sameGraph(remoteDoc, next))
    if (!remoteDoc || graphChanged) {
      dirty.value = true
      scheduleSave(500)
    }
    return next
  }

  function reconcileShots(shots: Shot[]): boolean {
    if (!doc.value) return false
    const next = reconcileCanvas(doc.value, shots)
    if (sameGraph(doc.value, next) && doc.value.nodes.length === next.nodes.length) return false
    applyDocument(next, true)
    return true
  }

  /**
   * 撤销/重做后静默对齐参考连线：
   * 撤销只回退布局，不改 Shot 绑定；参考连线按当前绑定重新派生。
   */
  function reconcileShotsSilent(shots: Shot[]): boolean {
    if (!doc.value) return false
    const next = reconcileCanvas(doc.value, shots)
    if (sameGraph(doc.value, next) && doc.value.nodes.length === next.nodes.length) return false
    if (selectedNodeId.value && !next.nodes.some((node) => node.id === selectedNodeId.value)) {
      selectedNodeId.value = null
    }
    doc.value = next
    rebuildFlow(next)
    dirty.value = true
    scheduleSave(350)
    return true
  }

  /** 导入 JSON Canvas 后提交布局：保留项目/集数/版本/视口，只替换节点与连线 */
  function importLayout(next: CanvasDocument): boolean {
    if (!doc.value) return false
    const merged: CanvasDocument = {
      ...doc.value,
      nodes: cloneDocument(next.nodes),
      edges: cloneDocument(next.edges),
    }
    if (sameDocumentContent(doc.value, merged)) return false
    applyDocument(merged, true)
    return true
  }

  /** 添加素材节点；同一素材重复添加时返回已有节点 id */
  function addAssetNode(
    assetType: AssetType,
    assetId: string,
    position: { x: number; y: number },
  ): string | null {
    if (!doc.value) return null
    const id = assetNodeId(assetType, assetId)
    const existing = doc.value.nodes.find((node) => node.id === id)
    if (existing) {
      selectedNodeId.value = existing.id
      return existing.id
    }
    const node = createAssetNode(assetType, assetId, position)
    applyDocument({ ...doc.value, nodes: [...doc.value.nodes, node] }, true)
    selectedNodeId.value = id
    return id
  }

  /** 添加素材 → 分镜的参考连线（不写入撤销栈，绑定关系由 Shot 持有） */
  function setReferenceEdge(assetType: AssetType, assetId: string, shotId: string): 'added' | 'exists' | 'missing' {
    if (!doc.value) return 'missing'
    const sourceId = assetNodeId(assetType, assetId)
    const targetId = shotNodeId(shotId)
    const sourceNode = doc.value.nodes.find((node) => node.id === sourceId && node.type === 'asset')
    const targetNode = doc.value.nodes.find((node) => node.id === targetId && node.type === 'shot')
    if (!sourceNode || !targetNode) return 'missing'

    let edges = doc.value.edges
    if (edges.some((edge) => edge.source === sourceId && edge.target === targetId)) return 'exists'

    // 一个分镜只能绑定一个场景，连线新场景时先移除旧的场景参考线
    if (assetType === 'scene') {
      edges = edges.filter((edge) => {
        if (edge.data?.relation !== 'reference' || edge.target !== targetId) return true
        const edgeSource = doc.value?.nodes.find((node) => node.id === edge.source)
        return edgeSource?.data?.assetType !== 'scene'
      })
    }

    const newEdge = {
      id: referenceEdgeId(assetType, assetId, shotId),
      source: sourceId,
      target: targetId,
      sourceHandle: 'out',
      targetHandle: 'in',
      type: 'smoothstep',
      data: { relation: 'reference', assetType, assetId },
    }
    doc.value = { ...doc.value, edges: [...edges, newEdge] }
    rebuildFlow(doc.value)
    dirty.value = true
    scheduleSave(300)
    return 'added'
  }

  /** 移除素材 → 分镜的参考连线（不写入撤销栈） */
  function removeReferenceEdge(assetType: AssetType, assetId: string, shotId: string): boolean {
    if (!doc.value) return false
    const sourceId = assetNodeId(assetType, assetId)
    const targetId = shotNodeId(shotId)
    const nextEdges = doc.value.edges.filter((edge) => !(
      edge.source === sourceId
      && edge.target === targetId
      && edge.data?.relation === 'reference'
    ))
    if (nextEdges.length === doc.value.edges.length) return false
    doc.value = { ...doc.value, edges: nextEdges }
    rebuildFlow(doc.value)
    dirty.value = true
    scheduleSave(300)
    return true
  }

  function autoLayout(shots: Shot[]) {
    if (!doc.value) return
    applyDocument(autoLayoutCanvas(doc.value, shots), true)
  }

  function setViewport(viewport: { x: number; y: number; zoom: number }) {
    if (!doc.value) return
    const current = doc.value.viewport
    if (current.x === viewport.x && current.y === viewport.y && current.zoom === viewport.zoom) return
    doc.value = { ...doc.value, viewport: { x: viewport.x, y: viewport.y, zoom: viewport.zoom } }
    dirty.value = true
    scheduleSave(900)
  }

  function selectNode(nodeId: string | null) {
    if (nodeId && doc.value && !doc.value.nodes.some((node) => node.id === nodeId)) return
    selectedNodeId.value = nodeId
  }

  function selectShotById(shotId: string | null) {
    if (!shotId) {
      selectNode(null)
      return
    }
    const nodeId = shotNodeId(shotId)
    selectNode(nodeId)
  }

  function beginDrag() {
    dragSnapshot = captureSnapshot()
  }

  function endDrag() {
    if (!doc.value) return
    const before = dragSnapshot
    dragSnapshot = null
    syncPositionsFromFlow()
    if (!before) return
    const beforePositions = new Map(before.nodes.map((n) => [n.id, n.position]))
    const changed = doc.value.nodes.some((node) => {
      const prev = beforePositions.get(node.id)
      return prev && (prev.x !== node.position.x || prev.y !== node.position.y)
    })
    if (!changed) return
    pushPast(before)
    dirty.value = true
    scheduleSave()
  }

  function undo(): boolean {
    if (!doc.value) return false
    const current = captureSnapshot()
    if (!current || past.value.length === 0) return false
    const previous = past.value[past.value.length - 1]
    past.value = past.value.slice(0, -1)
    future.value = [...future.value, current]
    const selectedExists = selectedNodeId.value
      ? previous.nodes.some((node) => node.id === selectedNodeId.value)
      : false
    if (!selectedExists) selectedNodeId.value = null
    doc.value = cloneDocument(previous)
    rebuildFlow(doc.value)
    dirty.value = true
    scheduleSave()
    return true
  }

  function redo(): boolean {
    if (!doc.value) return false
    const current = captureSnapshot()
    if (!current || future.value.length === 0) return false
    const next = future.value[future.value.length - 1]
    future.value = future.value.slice(0, -1)
    past.value = [...past.value.slice(-(HISTORY_LIMIT - 1)), current]
    const selectedExists = selectedNodeId.value
      ? next.nodes.some((node) => node.id === selectedNodeId.value)
      : false
    if (!selectedExists) selectedNodeId.value = null
    doc.value = cloneDocument(next)
    rebuildFlow(doc.value)
    dirty.value = true
    scheduleSave()
    return true
  }

  async function save(force = false): Promise<CanvasSaveResult> {
    if (!doc.value) return 'skipped'
    if (saving.value) {
      // 上一次保存还在路上，等它回来再补一次，避免丢失刚发生的改动
      scheduleSave(350)
      return 'skipped'
    }
    if (!force && !dirty.value) return 'skipped'

    clearSaveTimer()
    syncPositionsFromFlow()
    const snapshot = cloneDocument(doc.value)
    const expectedRevision = Number(doc.value.revision || 0)
    saving.value = true
    error.value = ''
    try {
      const saved = await saveCanvas(snapshot, expectedRevision)
      if (!doc.value || doc.value.projectId !== saved.projectId || doc.value.episode !== saved.episode) {
        return 'skipped'
      }
      const localChangedDuringSave = !sameDocumentContent(doc.value, snapshot)
      doc.value = {
        ...doc.value,
        id: saved.id || doc.value.id,
        revision: Number(saved.revision || doc.value.revision || 0),
        updatedAt: Number(saved.updatedAt || Date.now()),
      }
      offline.value = false
      savedLocally.value = false
      lastSavedAt.value = Date.now()
      if (localChangedDuringSave) {
        dirty.value = true
        scheduleSave(300)
      } else {
        dirty.value = false
      }
      writeLocal(doc.value)
      return 'remote'
    } catch (e: any) {
      if (e instanceof CanvasRevisionConflictError) {
        error.value = e.message || '画布已在其他地方更新'
        return 'conflict'
      }
      error.value = e?.message || '保存画布失败'
      if (doc.value) {
        syncPositionsFromFlow()
        doc.value = { ...doc.value, updatedAt: Date.now() }
        writeLocal(doc.value)
      }
      dirty.value = false
      offline.value = true
      savedLocally.value = true
      lastSavedAt.value = Date.now()
      return 'local'
    } finally {
      saving.value = false
    }
  }

  async function flush(): Promise<CanvasSaveResult> {
    clearSaveTimer()
    if (!doc.value) return 'skipped'
    if (!dirty.value) return 'skipped'
    return save(true)
  }

  /** 关窗/刷新前的同步兜底：至少把当前布局写进本地缓存 */
  function saveLocalSnapshot() {
    if (!doc.value) return
    syncPositionsFromFlow()
    writeLocal(doc.value)
  }

  function reset() {
    clearSaveTimer()
    doc.value = null
    flowNodes.value = []
    flowEdges.value = []
    past.value = []
    future.value = []
    selectedNodeId.value = null
    dirty.value = false
    error.value = ''
    offline.value = false
    savedLocally.value = false
  }

  return {
    doc,
    flowNodes,
    flowEdges,
    loading,
    saving,
    dirty,
    offline,
    savedLocally,
    error,
    selectedNodeId,
    selectedNode,
    canUndo,
    canRedo,
    shotCount,
    initialView,
    lastSavedAt,
    load,
    reconcileShots,
    reconcileShotsSilent,
    importLayout,
    addAssetNode,
    setReferenceEdge,
    removeReferenceEdge,
    autoLayout,
    setViewport,
    selectNode,
    selectShotById,
    beginDrag,
    endDrag,
    undo,
    redo,
    save,
    flush,
    saveLocalSnapshot,
    reset,
  }
})
