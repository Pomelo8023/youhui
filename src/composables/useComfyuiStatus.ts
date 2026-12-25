/**
 * ComfyUI 连接状态（全局单例）
 *
 * 设计目标：用户不需要知道端口、不需要点"重试"。
 * - 每 5 秒静默轮询一次，后端在线/启动中/未启动/没找到 四态
 * - 首次进来如果是"没找到 / 没启动"，自动扫一次、必要时自动拉起
 * - 启动期间前端显示倒计时进度，而不是甩一句"连接失败"
 */

import { computed, reactive } from 'vue'
import {
  type ComfyStatus,
  discoverComfy,
  freeComfyMemory,
  getComfyStatus,
  startComfy,
} from '../api/comfyui'

const POLL_MS = 5000

const state = reactive<{
  status: ComfyStatus
  polling: boolean
  busy: boolean
  lastError: string
  autoTried: boolean
  startingSince: number
}>({
  status: {
    state: 'missing',
    online: false,
    message: '正在检查 ComfyUI…',
    hint: '',
    can_start: false,
  },
  polling: false,
  busy: false,
  lastError: '',
  autoTried: false,
  startingSince: 0,
})

let timer: number | null = null

/** 状态条文案：始终告诉用户"现在在做什么、下一步点哪" */
const label = computed(() => {
  const s = state.status
  if (s.state === 'online') {
    const gpu = s.device ? String(s.device).replace(/NVIDIA GeForce\s*/i, '') : ''
    return gpu ? `ComfyUI 已连接 · ${gpu}` : 'ComfyUI 已连接'
  }
  if (s.state === 'starting') {
    const secs = state.startingSince ? Math.max(0, Math.round((Date.now() - state.startingSince) / 1000)) : 0
    return secs > 3 ? `正在启动 ComfyUI… ${secs}s` : '正在启动 ComfyUI…'
  }
  if (s.state === 'offline') return 'ComfyUI 未启动'
  return '未找到 ComfyUI'
})

const hint = computed(() => state.status.hint || '')

/** 显存信息（在线时才有，用于提示"上一轮任务占着显存"） */
const vramText = computed(() => {
  const s = state.status
  if (s.state !== 'online' || !s.vram_total_mb) return ''
  const free = s.vram_free_mb ?? 0
  return `${(free / 1024).toFixed(1)}G / ${(s.vram_total_mb / 1024).toFixed(1)}G 可用`
})

let refreshInFlight: Promise<ComfyStatus> | null = null

function refresh(): Promise<ComfyStatus> {
  // 5s 轮询 + 手动重试并发触发时合并成同一个请求，避免慢响应时旧响应覆盖新状态
  if (refreshInFlight) return refreshInFlight
  refreshInFlight = (async () => {
    try {
      const next = await getComfyStatus()
      if (next.state === 'starting' && state.status.state !== 'starting') {
        state.startingSince = Date.now()
      }
      if (next.state !== 'starting') state.startingSince = 0
      state.status = next
      state.lastError = ''
    } catch (e) {
      // 后端本身连不上时不要把 ComfyUI 状态也说成"未找到"，那是两件事
      state.lastError = e instanceof Error ? e.message : String(e)
    }
    return state.status
  })().finally(() => {
    refreshInFlight = null
  })
  return refreshInFlight
}

async function scan(deep = true): Promise<boolean> {
  if (state.busy) return false
  state.busy = true
  try {
    const result = await discoverComfy(deep)
    await refresh()
    return Boolean(result.found)
  } catch (e) {
    state.lastError = e instanceof Error ? e.message : String(e)
    return false
  } finally {
    state.busy = false
  }
}

async function start(): Promise<{ success: boolean; message: string }> {
  if (state.busy) return { success: false, message: '正在处理，请稍候' }
  state.busy = true
  try {
    const result = await startComfy()
    if (result.success) {
      state.status = { ...state.status, state: 'starting', can_start: false, message: result.message || '正在启动 ComfyUI…' }
      state.startingSince = Date.now()
    }
    return { success: Boolean(result.success), message: result.message || '' }
  } catch (e) {
    return { success: false, message: e instanceof Error ? e.message : String(e) }
  } finally {
    state.busy = false
  }
}

async function freeVram(): Promise<{ success: boolean; message: string }> {
  state.busy = true
  try {
    const result = await freeComfyMemory()
    await refresh()
    return { success: Boolean(result.success), message: result.message || '' }
  } catch (e) {
    return { success: false, message: e instanceof Error ? e.message : String(e) }
  } finally {
    state.busy = false
  }
}

/** 启动轮询；首次自动尝试一次"扫描 → 启动" */
async function mount(autoHeal = true): Promise<void> {
  if (timer !== null) return
  state.polling = true
  await refresh()

  if (autoHeal && !state.autoTried && state.status.state !== 'online' && !state.lastError) {
    state.autoTried = true
    const found = await scan(true)
    if (!found && (state.status.state === 'offline' || state.status.can_start)) {
      await start()
    }
  }

  timer = window.setInterval(() => {
    if (document.hidden) return
    refresh()
  }, POLL_MS)
}

function unmount(): void {
  if (timer !== null) {
    clearInterval(timer)
    timer = null
  }
  state.polling = false
}

export function useComfyuiStatus() {
  return {
    status: state.status,
    label,
    hint,
    vramText,
    busy: computed(() => state.busy),
    lastError: computed(() => state.lastError),
    refresh,
    scan,
    start,
    freeVram,
    mount,
    unmount,
  }
}
