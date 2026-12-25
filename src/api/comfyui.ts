/**
 * ComfyUI 连接管理接口
 *
 * 以前前端到处拼 127.0.0.1:8188，用户换了端口就永远连不上。
 * 现在地址由后端自动发现并记住，前端只问"现在什么状态"。
 */

import { apiJson, apiPost } from './http'

export type ComfyState = 'online' | 'starting' | 'offline' | 'missing'

export interface ComfyStatus {
  state: ComfyState
  online: boolean
  url?: string
  path?: string | null
  version?: string
  device?: string | null
  vram_total_mb?: number | null
  vram_free_mb?: number | null
  queue?: { running?: number; pending?: number }
  message: string
  hint: string
  can_start: boolean
  source?: string
}

export interface DiscoverResult {
  found: boolean
  url?: string
  path?: string | null
  version?: string
  device?: string | null
  elapsed?: number
  hint?: string
  can_start?: boolean
}

export interface SimpleResult {
  success: boolean
  message?: string
  state?: ComfyState
}

/** 查状态：轮询用，必须静默（失败不要弹 toast） */
export function getComfyStatus(): Promise<ComfyStatus> {
  return apiJson<ComfyStatus>('/api/comfyui/status', { silent: true, timeout: 8000 })
}

/** 自动扫描（慢线索：端口 + 进程 + 安装目录），给足时间 */
export function discoverComfy(deep = true): Promise<DiscoverResult> {
  return apiPost<DiscoverResult>(`/api/comfyui/discover?deep=${deep ? 'true' : 'false'}`, {}, { timeout: 60000, silent: true })
}

/** 一键启动：后端立刻返回，真正的启动进度靠轮询 status 看 */
export function startComfy(): Promise<SimpleResult> {
  return apiPost<SimpleResult>('/api/comfyui/start', {}, { timeout: 20000, silent: true })
}

/** 卸载模型、回收显存 */
export function freeComfyMemory(): Promise<SimpleResult & { success: boolean }> {
  return apiPost<SimpleResult & { success: boolean }>('/api/comfyui/free', {}, { timeout: 20000, silent: true })
}

/** 手动指定地址 / 安装目录（自动扫描兜底） */
export function saveComfyConfig(body: { url?: string; path?: string }) {
  return apiPost<SimpleResult & { status?: ComfyStatus }>('/api/comfyui/config', body, { timeout: 15000 })
}
