/**
 * 柚绘 - JSON Canvas 1.0 导入导出
 *
 * 导出：把分镜节点和素材节点导出为标准 text 节点，连线导出为带标签的箭头边，
 * 可被 Obsidian Canvas 等支持 JSON Canvas 的工具直接打开。
 * 导入：按节点 id（shot:<shotId> / asset:<type>:<assetId>）识别柚绘节点，
 * 只合并位置与素材节点；顺序连线和参考连线始终由 Shot 数据重新派生。
 */
import type { Shot } from '../types'
import type { AssetType, CanvasDocument, CanvasNode } from './types'
import {
  ASSET_NODE_HEIGHT,
  ASSET_NODE_WIDTH,
  SHOT_NODE_HEIGHT,
  SHOT_NODE_WIDTH,
} from './types'
import { cloneDocument, createAssetNode, reconcileCanvas } from './ops'

export interface JsonCanvasNode {
  id: string
  type: 'text'
  x: number
  y: number
  width: number
  height: number
  text: string
  color?: string
}

export interface JsonCanvasEdge {
  id: string
  fromNode: string
  fromSide: 'right'
  toNode: string
  toSide: 'left'
  toEnd: 'arrow'
  label?: string
  color?: string
}

export interface JsonCanvasDocument {
  nodes: JsonCanvasNode[]
  edges: JsonCanvasEdge[]
}

export interface ExportJsonCanvasOptions {
  shots?: Shot[]
  assetLabel?: (assetType: AssetType, assetId: string) => string
}

export interface ImportJsonCanvasStats {
  shotNodes: number
  assetNodes: number
  skippedNodes: number
  fileEdges: number
}

export interface ImportJsonCanvasResult {
  document: CanvasDocument
  stats: ImportJsonCanvasStats
  warnings: string[]
}

const MAX_IMPORT_NODES = 500
const MAX_IMPORT_SCAN = 5000

function assetTypeLabel(assetType: AssetType): string {
  if (assetType === 'scene') return '场景'
  if (assetType === 'prop') return '道具'
  return '角色'
}

function statusText(status: string | undefined): string {
  const map: Record<string, string> = {
    idle: '待生成',
    waiting: '排队中',
    generating: '生成中',
    success: '已完成',
    error: '失败',
    cancelled: '已取消',
  }
  return map[status || 'idle'] || '待生成'
}

function shotCardText(shot: Shot | undefined, shotId: string): string {
  if (!shot) {
    return `### 分镜\n\n当前项目中未找到分镜 ${shotId}`
  }
  const lines = [`### 镜 ${Number(shot.index ?? 0) + 1} · ${shot.title || '未命名镜头'}`]
  const meta = [
    statusText(shot.status),
    `${shot.duration || 5}s`,
    shot.resolution || '',
    shot.mode || '',
  ].filter(Boolean).join(' · ')
  if (meta) lines.push(`- ${meta}`)
  const prompt = (shot.prompt || '').trim()
  if (prompt) lines.push(`- 画面：${prompt}`)
  const dialogue = (shot.dialogue || '').trim()
  if (dialogue) lines.push(`- 台词：${dialogue}`)
  if (shot.scene && shot.scene !== '未指定') lines.push(`- 场景：${shot.scene}`)
  return lines.join('\n')
}

function assetCardText(assetType: AssetType, assetId: string, label?: string): string {
  const lines = [`### 参考素材 · ${assetTypeLabel(assetType)}`]
  if (label) lines.push(label)
  lines.push(`- 素材 ID：${assetId}`)
  return lines.join('\n')
}

/** 导出为 JSON Canvas 1.0 对象（标准 text 节点 + 箭头边） */
export function exportJsonCanvas(
  doc: CanvasDocument,
  options: ExportJsonCanvasOptions = {},
): JsonCanvasDocument {
  const shotById = new Map<string, Shot>()
  ;(options.shots || []).forEach((shot, index) => shotById.set(shot.id, { ...shot, index }))

  const nodes: JsonCanvasNode[] = doc.nodes
    .filter((node) => node.type === 'shot' || node.type === 'asset')
    .map((node) => {
      const width = Math.max(1, Math.round(node.width || (node.type === 'asset' ? ASSET_NODE_WIDTH : SHOT_NODE_WIDTH)))
      const height = Math.max(1, Math.round(node.height || (node.type === 'asset' ? ASSET_NODE_HEIGHT : SHOT_NODE_HEIGHT)))
      const base = {
        id: node.id,
        type: 'text' as const,
        x: Math.round(node.position.x),
        y: Math.round(node.position.y),
        width,
        height,
      }
      if (node.type === 'shot') {
        const shotId = String(node.data?.shotId || node.id.replace(/^shot:/, ''))
        return { ...base, text: shotCardText(shotById.get(shotId), shotId) }
      }
      const assetType = (node.data?.assetType as AssetType) || 'character'
      const assetId = String(node.data?.assetId || node.id.split(':').slice(2).join(':'))
      const label = options.assetLabel?.(assetType, assetId)
      return { ...base, text: assetCardText(assetType, assetId, label) }
    })

  const exportedNodeIds = new Set(nodes.map((node) => node.id))
  const edges: JsonCanvasEdge[] = doc.edges
    .filter((edge) => (
      edge.source
      && edge.target
      && exportedNodeIds.has(edge.source)
      && exportedNodeIds.has(edge.target)
    ))
    .map((edge) => {
      const isReference = edge.data?.relation === 'reference'
      return {
        id: edge.id,
        fromNode: edge.source,
        fromSide: 'right' as const,
        toNode: edge.target,
        toSide: 'left' as const,
        toEnd: 'arrow' as const,
        label: isReference ? '参考' : '顺序',
        color: isReference ? '#4F9BB8' : '#8AAE3C',
      }
    })

  return { nodes, edges }
}

function parsePosition(raw: any): { x: number; y: number } | null {
  const x = Number(raw?.x)
  const y = Number(raw?.y)
  if (!Number.isFinite(x) || !Number.isFinite(y)) return null
  return { x: Math.round(x), y: Math.round(y) }
}

/**
 * 解析并导入 JSON Canvas 文件：
 * - 识别 `shot:<shotId>` 节点并更新对应分镜位置
 * - 识别 `asset:<type>:<assetId>` 节点并新增/更新素材节点
 * - 不认识的节点跳过并给出警告
 * - 导入后按当前分镜重新对齐节点与连线，不直接信任文件里的边
 */
export function importJsonCanvas(
  content: string,
  current: CanvasDocument,
  shots: Shot[],
): ImportJsonCanvasResult {
  let parsed: any
  try {
    parsed = JSON.parse(String(content || '').replace(/^\uFEFF/, ''))
  } catch {
    throw new Error('文件不是合法的 JSON')
  }
  if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) {
    throw new Error('文件不是合法的 JSON Canvas 文档')
  }
  if (!Array.isArray(parsed.nodes)) {
    throw new Error('JSON Canvas 文档缺少 nodes 数组')
  }
  const rawNodes: any[] = parsed.nodes
  if (rawNodes.length > MAX_IMPORT_SCAN) {
    throw new Error('文件节点数量过多，无法导入')
  }

  const shotIds = new Set(shots.map((shot) => shot.id))
  const importedShotPositions = new Map<string, { x: number; y: number }>()
  const importedAssetNodes = new Map<string, CanvasNode>()
  const warnings: string[] = []
  const seenNodeIds = new Set<string>()
  let skippedNodes = 0
  let shotNodeCount = 0
  let assetNodeCount = 0

  const pushWarning = (message: string) => {
    if (warnings.length < 3) warnings.push(message)
  }

  for (const raw of rawNodes) {
    if (!raw || typeof raw !== 'object' || typeof raw.id !== 'string' || !raw.id.trim()) {
      skippedNodes += 1
      pushWarning('存在缺少 id 的节点，已跳过')
      continue
    }
    const id = raw.id.trim()
    if (seenNodeIds.has(id)) {
      skippedNodes += 1
      pushWarning(`节点 ${id} 重复出现，已跳过重复项`)
      continue
    }
    seenNodeIds.add(id)
    const position = parsePosition(raw)
    if (!position) {
      skippedNodes += 1
      pushWarning(`节点 ${id} 缺少有效的 x/y 坐标，已跳过`)
      continue
    }

    if (id.startsWith('shot:')) {
      const shotId = id.slice('shot:'.length)
      if (!shotId || !shotIds.has(shotId)) {
        skippedNodes += 1
        pushWarning(`分镜节点 ${id} 在当前集不存在，已跳过`)
        continue
      }
      importedShotPositions.set(shotId, position)
      shotNodeCount += 1
      continue
    }

    if (id.startsWith('asset:')) {
      const parts = id.split(':')
      const assetType = parts[1]
      const assetId = parts.slice(2).join(':')
      if (!assetId || !['character', 'scene', 'prop'].includes(assetType)) {
        skippedNodes += 1
        pushWarning(`素材节点 ${id} 格式不正确，已跳过`)
        continue
      }
      importedAssetNodes.set(id, createAssetNode(assetType as AssetType, assetId, position))
      assetNodeCount += 1
      continue
    }

    skippedNodes += 1
    pushWarning(`未识别的节点 ${id}，已跳过`)
  }

  const merged = cloneDocument(current)
  const remainingAssets = new Map(importedAssetNodes)

  merged.nodes = merged.nodes.map((node) => {
    if (node.type === 'shot') {
      const shotId = String(node.data?.shotId || '')
      const position = importedShotPositions.get(shotId)
      return position ? { ...node, position } : node
    }
    if (node.type === 'asset') {
      const imported = remainingAssets.get(node.id)
      if (imported) {
        remainingAssets.delete(node.id)
        return {
          ...node,
          position: imported.position,
          width: imported.width || ASSET_NODE_WIDTH,
          height: imported.height || ASSET_NODE_HEIGHT,
          data: { ...node.data, ...imported.data },
        }
      }
    }
    return node
  })
  if (remainingAssets.size > 0) {
    merged.nodes = [...merged.nodes, ...remainingAssets.values()]
  }

  const nextDocument = reconcileCanvas(merged, shots)
  if (nextDocument.nodes.length > MAX_IMPORT_NODES) {
    throw new Error(`导入后画布节点超过上限（${nextDocument.nodes.length}/${MAX_IMPORT_NODES}）`)
  }

  const fileEdges = Array.isArray(parsed.edges)
    ? parsed.edges.filter((edge: any) => (
      edge && typeof edge === 'object' && edge.fromNode && edge.toNode
    )).length
    : 0
  if (warnings.length > 0 && skippedNodes > warnings.length) {
    warnings.push(`另有 ${skippedNodes - warnings.length} 个节点被跳过`)
  }

  return {
    document: nextDocument,
    stats: {
      shotNodes: shotNodeCount,
      assetNodes: assetNodeCount,
      skippedNodes,
      fileEdges,
    },
    warnings,
  }
}
