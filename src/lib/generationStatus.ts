/**
 * 后端任务状态 → 前端 GenerationStatus 的统一映射。
 *
 * 后端各适配器返回的是 completed / failed / queued / running 这套词，
 * 前端状态机只认 idle|waiting|generating|success|error|cancelled。
 * 以前没做这层映射，导致「后端早就跑完了，前端还在一直轮询」。
 */

import type { GenerationStatus } from '../types'

const STATUS_MAP: Record<string, GenerationStatus> = {
  idle: 'idle',
  created: 'waiting',
  pending: 'waiting',
  queued: 'waiting',
  submitted: 'waiting',
  waiting: 'waiting',
  running: 'generating',
  processing: 'generating',
  in_progress: 'generating',
  generating: 'generating',
  success: 'success',
  succeeded: 'success',
  completed: 'success',
  finished: 'success',
  failed: 'error',
  failure: 'error',
  error: 'error',
  timeout: 'error',
  cancelled: 'cancelled',
  canceled: 'cancelled',
}

/** 归一化任务状态；无法识别时返回 undefined，交给调用方保持不变 */
export function normalizeJobStatus(raw?: string | null): GenerationStatus | undefined {
  if (!raw) return undefined
  return STATUS_MAP[String(raw).toLowerCase()]
}

/** 是否是终态（不用再轮询） */
export function isTerminalStatus(status?: string | null): boolean {
  const s = normalizeJobStatus(status)
  return s === 'success' || s === 'error' || s === 'cancelled'
}

/**
 * 给云厂商的 mode 取值：只认 text / keyframe / reference。
 * 镜头里存的 T2VA / I2VA 是内部档位，不能直接丢给 Agnes。
 */
export function pickVideoMode(input: { firstFrame?: string; lastFrame?: string; refImages?: string[] }): 'text' | 'keyframe' | 'reference' {
  if (input.firstFrame || input.lastFrame) return 'keyframe'
  if (input.refImages && input.refImages.length > 0) return 'reference'
  return 'text'
}
