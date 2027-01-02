/**
 * 柚绘 - 无限画布 API
 */
import { apiRequest } from './api-base'
import type { CanvasDocument } from '../canvas/types'

export class CanvasRevisionConflictError extends Error {
  currentRevision: number

  constructor(message: string, currentRevision: number) {
    super(message)
    this.name = 'CanvasRevisionConflictError'
    this.currentRevision = currentRevision
  }
}

function errorDetail(data: any, fallback: string): string {
  const detail = data?.detail
  if (typeof detail === 'string' && detail.trim()) return detail
  if (detail && typeof detail === 'object' && typeof detail.message === 'string') return detail.message
  return fallback
}

function canvasUrl(projectId: string): string {
  return `/creative/projects/${encodeURIComponent(projectId)}/canvas`
}

export async function fetchCanvas(projectId: string, episode: number): Promise<CanvasDocument | null> {
  const res = await apiRequest<{ success?: boolean; data?: CanvasDocument | null }>(canvasUrl(projectId), {
    method: 'GET',
    params: { episode },
    timeout: 15000,
  })
  if (!res.ok) {
    throw new Error(errorDetail(res.data, `读取画布失败（${res.status}）`))
  }
  const data = res.data?.data
  if (!data || typeof data !== 'object') return null
  if (!Array.isArray(data.nodes) || !Array.isArray(data.edges)) return null
  return data
}

export async function saveCanvas(doc: CanvasDocument, expectedRevision: number): Promise<CanvasDocument> {
  const res = await apiRequest<{ success?: boolean; data?: CanvasDocument; detail?: any }>(canvasUrl(doc.projectId), {
    method: 'PUT',
    params: { episode: doc.episode },
    timeout: 15000,
    body: { ...doc, expectedRevision },
  })

  if (res.status === 409) {
    const detail = res.data?.detail
    const currentRevision = Number(detail?.currentRevision ?? -1)
    const message = errorDetail(res.data, '画布已在其他地方更新，请刷新后再试')
    throw new CanvasRevisionConflictError(message, currentRevision)
  }
  if (!res.ok) {
    throw new Error(errorDetail(res.data, `保存画布失败（${res.status}）`))
  }
  const saved = res.data?.data
  if (!saved || typeof saved !== 'object') {
    throw new Error('后端没有返回画布保存结果')
  }
  return saved
}

export async function deleteCanvas(projectId: string, episode?: number): Promise<number> {
  const res = await apiRequest<{ success?: boolean; deleted?: number }>(canvasUrl(projectId), {
    method: 'DELETE',
    params: episode ? { episode } : undefined,
    timeout: 15000,
  })
  if (!res.ok) {
    throw new Error(errorDetail(res.data, `删除画布失败（${res.status}）`))
  }
  return Number(res.data?.deleted ?? 0)
}
