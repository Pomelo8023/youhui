/**
 * 柚绘 - 无限画布领域类型
 *
 * 画布文档只保存布局、连线和视口；Shot 业务字段以 shortDrama store 为准。
 */
import type { Edge, Node } from '@xyflow/vue'

export type AssetType = 'character' | 'scene' | 'prop'
export type CanvasNodeType = 'shot' | 'asset'
export type CanvasEdgeRelation = 'sequence' | 'reference'

export interface CanvasViewport {
  x: number
  y: number
  zoom: number
}

export interface CanvasPoint {
  x: number
  y: number
}

export interface CanvasNodeData {
  shotId?: string
  assetType?: AssetType
  assetId?: string
  [key: string]: unknown
}

export interface CanvasNode {
  id: string
  type: CanvasNodeType
  position: CanvasPoint
  width: number
  height: number
  data: CanvasNodeData
}

export interface CanvasEdge {
  id: string
  source: string
  target: string
  sourceHandle?: string
  targetHandle?: string
  type?: string
  label?: string
  animated?: boolean
  data?: Record<string, unknown>
}

export interface CanvasDocument {
  schemaVersion: 1
  id: string
  projectId: string
  episode: number
  title: string
  viewport: CanvasViewport
  nodes: CanvasNode[]
  edges: CanvasEdge[]
  revision: number
  updatedAt: number
}

export interface CanvasShotNodeData {
  shotId: string
  [key: string]: unknown
}

export interface CanvasAssetNodeData {
  assetType: AssetType
  assetId: string
  [key: string]: unknown
}

export type CanvasFlowNode = Node<CanvasShotNodeData | CanvasAssetNodeData, 'shot' | 'asset'>
export type CanvasFlowEdge = Edge<Record<string, unknown>>

export const SHOT_NODE_WIDTH = 340
export const SHOT_NODE_HEIGHT = 300
export const ASSET_NODE_WIDTH = 220
export const ASSET_NODE_HEIGHT = 168
export const CANVAS_COLUMNS = 4
export const CANVAS_GAP_X = 90
export const CANVAS_GAP_Y = 80
export const ASSET_ROW_GAP_Y = 72
