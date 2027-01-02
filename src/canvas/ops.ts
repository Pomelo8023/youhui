/**
 * 柚绘 - 画布纯函数操作层
 *
 * 不依赖 Pinia / DOM / 网络，方便单测和后续接入 MCP 工具。
 * 画布节点分两类：
 *   - shot：引用项目分镜（唯一业务数据源仍是 Shot）
 *   - asset：引用角色/场景/道具（画布上的参考节点）
 * 连线分两类：
 *   - sequence：分镜顺序，自动跟随 shots 顺序
 *   - reference：素材节点 → 分镜节点，跟随 Shot 的绑定字段生成
 */
import type { Shot } from '../types'
import type { AssetType, CanvasDocument, CanvasEdge, CanvasNode } from './types'
import {
  ASSET_NODE_HEIGHT,
  ASSET_NODE_WIDTH,
  ASSET_ROW_GAP_Y,
  CANVAS_COLUMNS,
  CANVAS_GAP_X,
  CANVAS_GAP_Y,
  SHOT_NODE_HEIGHT,
  SHOT_NODE_WIDTH,
} from './types'

export function shotNodeId(shotId: string): string {
  return `shot:${shotId}`
}

export function assetNodeId(assetType: AssetType, assetId: string): string {
  return `asset:${assetType}:${assetId}`
}

export function sequenceEdgeId(sourceShotId: string, targetShotId: string): string {
  return `seq:${shotNodeId(sourceShotId)}->${shotNodeId(targetShotId)}`
}

export function referenceEdgeId(assetType: AssetType, assetId: string, shotId: string): string {
  return `ref:${assetNodeId(assetType, assetId)}->${shotNodeId(shotId)}`
}

export function canvasStorageKey(projectId: string, episode: number): string {
  return `youhui_canvas_${projectId}_${episode}`
}

export function cloneDocument<T>(value: T): T {
  return JSON.parse(JSON.stringify(value)) as T
}

/** 四列网格自动排布：足够看清一条短剧分镜链，又不会横向拉得太长 */
export function layoutPosition(index: number): { x: number; y: number } {
  const safeIndex = Math.max(0, index)
  return {
    x: (safeIndex % CANVAS_COLUMNS) * (SHOT_NODE_WIDTH + CANVAS_GAP_X),
    y: Math.floor(safeIndex / CANVAS_COLUMNS) * (SHOT_NODE_HEIGHT + CANVAS_GAP_Y),
  }
}

/** 素材节点自动排布在分镜区上方，形成一条“素材区” */
export function assetLayoutPosition(index: number): { x: number; y: number } {
  return {
    x: Math.max(0, index) * (ASSET_NODE_WIDTH + 40),
    y: -(ASSET_NODE_HEIGHT + ASSET_ROW_GAP_Y),
  }
}

export function createShotNode(shot: Shot, index: number): CanvasNode {
  return {
    id: shotNodeId(shot.id),
    type: 'shot',
    position: layoutPosition(index),
    width: SHOT_NODE_WIDTH,
    height: SHOT_NODE_HEIGHT,
    data: { shotId: shot.id },
  }
}

export function createAssetNode(
  assetType: AssetType,
  assetId: string,
  position: { x: number; y: number },
): CanvasNode {
  return {
    id: assetNodeId(assetType, assetId),
    type: 'asset',
    position: { x: Math.round(position.x), y: Math.round(position.y) },
    width: ASSET_NODE_WIDTH,
    height: ASSET_NODE_HEIGHT,
    data: { assetType, assetId },
  }
}

export function buildSequenceEdges(shots: Shot[]): CanvasEdge[] {
  const edges: CanvasEdge[] = []
  for (let index = 1; index < shots.length; index += 1) {
    const prev = shots[index - 1]
    const current = shots[index]
    edges.push({
      id: sequenceEdgeId(prev.id, current.id),
      source: shotNodeId(prev.id),
      target: shotNodeId(current.id),
      sourceHandle: 'out',
      targetHandle: 'in',
      type: 'smoothstep',
      data: { relation: 'sequence' },
    })
  }
  return edges
}

/**
 * 根据 Shot 的绑定字段和画布上已有的素材节点，派生参考连线。
 * 没有放到画布上的素材不会画线，但绑定关系仍然保留在 Shot 里。
 */
export function buildReferenceEdges(nodes: CanvasNode[], shots: Shot[]): CanvasEdge[] {
  const assetKeys = new Set<string>()
  for (const node of nodes) {
    if (node.type !== 'asset') continue
    const assetType = node.data?.assetType as AssetType | undefined
    const assetId = node.data?.assetId
    if (assetType && assetId) assetKeys.add(`${assetType}:${assetId}`)
  }

  const edges: CanvasEdge[] = []
  const seen = new Set<string>()
  const pushEdge = (assetType: AssetType, assetId: string, shotId: string) => {
    if (!assetKeys.has(`${assetType}:${assetId}`)) return
    const id = referenceEdgeId(assetType, assetId, shotId)
    if (seen.has(id)) return
    seen.add(id)
    edges.push({
      id,
      source: assetNodeId(assetType, assetId),
      target: shotNodeId(shotId),
      sourceHandle: 'out',
      targetHandle: 'in',
      type: 'smoothstep',
      data: { relation: 'reference', assetType, assetId },
    })
  }

  for (const shot of shots) {
    for (const characterId of shot.characterIds || []) {
      pushEdge('character', String(characterId), shot.id)
    }
    if (shot.sceneId) pushEdge('scene', String(shot.sceneId), shot.id)
    for (const propId of shot.propIds || []) {
      pushEdge('prop', String(propId), shot.id)
    }
  }
  return edges
}

export function buildCanvasDocument(
  projectId: string,
  episode: number,
  shots: Shot[],
  title = '项目画布',
): CanvasDocument {
  const now = Date.now()
  return {
    schemaVersion: 1,
    id: `canvas_${projectId}_${episode}`,
    projectId,
    episode,
    title,
    viewport: { x: 0, y: 0, zoom: 1 },
    nodes: shots.map((shot, index) => createShotNode(shot, index)),
    edges: buildSequenceEdges(shots),
    revision: 0,
    updatedAt: now,
  }
}

/**
 * 以项目分镜为准对齐画布：
 * - 已有分镜节点保留用户拖过的位置
 * - 新分镜补节点
 * - 项目里已删除的分镜移除画布节点
 * - 顺序连线始终跟随分镜顺序
 * - 参考连线始终跟随 Shot 绑定字段与已放置的素材节点
 * - 素材节点本身保留，不随分镜增删被清掉
 */
export function reconcileCanvas(doc: CanvasDocument, shots: Shot[]): CanvasDocument {
  const existingById = new Map<string, CanvasNode>()
  const otherNodes: CanvasNode[] = []
  for (const node of doc.nodes) {
    if (node.type === 'shot' && node.data?.shotId) {
      existingById.set(String(node.data.shotId), node)
    } else if (node.type !== 'shot') {
      otherNodes.push(node)
    }
  }

  const nodes: CanvasNode[] = shots.map((shot, index) => {
    const existing = existingById.get(shot.id)
    if (existing) {
      return { ...existing, data: { ...existing.data, shotId: shot.id } }
    }
    return createShotNode(shot, index)
  })

  const nextNodes = [...otherNodes, ...nodes]
  const keptEdges = doc.edges.filter((edge) => {
    const relation = edge.data?.relation
    return relation !== 'sequence' && relation !== 'reference'
  })
  return {
    ...doc,
    episode: doc.episode,
    nodes: nextNodes,
    edges: [
      ...keptEdges,
      ...buildSequenceEdges(shots),
      ...buildReferenceEdges(otherNodes, shots),
    ],
  }
}

/** 重置为自动排布：分镜四列网格，素材节点排在分镜区上方一行 */
export function autoLayoutCanvas(doc: CanvasDocument, shots: Shot[]): CanvasDocument {
  const reconciled = reconcileCanvas(doc, shots)
  let assetIndex = 0
  const nodes = reconciled.nodes.map((node) => {
    if (node.type === 'shot' && node.data?.shotId) {
      const index = shots.findIndex((shot) => shot.id === String(node.data.shotId))
      if (index < 0) return node
      return { ...node, position: layoutPosition(index) }
    }
    if (node.type === 'asset') {
      const position = assetLayoutPosition(assetIndex)
      assetIndex += 1
      return { ...node, position }
    }
    return node
  })
  return { ...reconciled, nodes }
}

/** 按顺序查找某个分镜在当前集里的序号，用于节点标题和状态提示 */
export function findShotIndex(shots: Shot[], shotId: string): number {
  return shots.findIndex((shot) => shot.id === shotId)
}
