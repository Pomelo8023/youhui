/**
 * 多端同步与手机上传下载支撑。
 *
 * 通过后端 /ws 的 sync 消息监听项目/素材/设置/上下文变更；
 * 文件上传走 /upload/media，下载走 /media/download（强制附件，手机可直接保存）。
 */
import { ref } from 'vue'
import { apiFetch, API_BASE_URL, WS_BASE_URL } from './api-base'
import { resolveApiUrl } from '../api/http'
import { getClientId } from './client-id'
import { getPairingToken } from './pairing'

export interface SyncEvent {
  kind: string
  revision?: number
  ts?: number
  [key: string]: any
}

type Listener = (event: SyncEvent) => void

const listeners = new Map<string, Set<Listener>>()
const anyListeners = new Set<Listener>()

export const syncConnected = ref(false)
export const syncContext = ref<Record<string, any>>({})
export const syncRevision = ref(0)

let ws: WebSocket | null = null
let reconnectTimer: any = null
let heartbeatTimer: any = null
let initialized = false
let applyingRemote = false
const kvPushTimers: Record<string, any> = {}
const pendingKvKeys = new Map<string, number>()
let flushPendingKv: (() => void) | null = null
let pendingRetryTimer: any = null
function schedulePendingRetry() {
  if (pendingRetryTimer || !pendingKvKeys.size) return
  pendingRetryTimer = setTimeout(() => {
    pendingRetryTimer = null
    if (pendingKvKeys.size && syncConnected.value) flushPendingKv?.()
  }, 8000)
}

const KV_KEYS = ['asset_library', 'settings'] as const
const localMetaKey = (key: string) => `youhui_sync_meta_${key}`

export function getSyncClientId(): string {
  return getClientId()
}

export function onSync(kind: string, cb: Listener): () => void {
  if (!listeners.has(kind)) listeners.set(kind, new Set())
  listeners.get(kind)!.add(cb)
  return () => listeners.get(kind)?.delete(cb)
}

export function onAnySync(cb: Listener): () => void {
  anyListeners.add(cb)
  return () => anyListeners.delete(cb)
}

function dispatch(event: SyncEvent) {
  if (typeof event.revision === 'number') syncRevision.value = event.revision
  if (event.kind === 'context_changed' && event.context) {
    syncContext.value = { ...event.context }
  }
  anyListeners.forEach((cb) => {
    try { cb(event) } catch (e) { console.warn('[sync] listener error', e) }
  })
  listeners.get(event.kind)?.forEach((cb) => {
    try { cb(event) } catch (e) { console.warn('[sync] listener error', e) }
  })
}

function sendWs(payload: Record<string, any>): boolean {
  if (ws && ws.readyState === WebSocket.OPEN) {
    try {
      ws.send(JSON.stringify(payload))
      return true
    } catch {
      return false
    }
  }
  return false
}

/** 发布操作上下文（当前项目/集/镜头/工作区），电脑端可据此联动 */
export function publishContext(patch: Record<string, any>) {
  const next = { ...(syncContext.value || {}), ...patch, client_id: getClientId(), ts: Date.now() }
  syncContext.value = next
  if (!sendWs({ type: 'sync_context', data: next })) {
    apiFetch('/sync/context', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(next),
      silent: true,
    }).catch(() => {})
  }
}

export function connectSync(force = false): void {
  if (ws && (ws.readyState === WebSocket.OPEN || ws.readyState === WebSocket.CONNECTING)) {
    if (!force) return
    // 手动重试时强制丢弃可能卡在 CONNECTING 的旧连接
    try {
      ws.onopen = null
      ws.onmessage = null
      ws.onclose = null
      ws.onerror = null
      ws.close()
    } catch { /* ignore */ }
    ws = null
    if (heartbeatTimer) { clearInterval(heartbeatTimer); heartbeatTimer = null }
    if (reconnectTimer) { clearTimeout(reconnectTimer); reconnectTimer = null }
  }
  try {
    const base = (WS_BASE_URL || '').replace(/\/+$/, '')
    ws = new WebSocket(`${base}/ws?client_id=${encodeURIComponent(getClientId())}`)
    ws.onopen = () => {
      syncConnected.value = true
      sendWs({ type: 'sync_hello' })
      if (heartbeatTimer) clearInterval(heartbeatTimer)
      heartbeatTimer = setInterval(() => sendWs({ type: 'ping' }), 20000)
      // 断网期间未成功推送的设置/素材，在重连后自动补推
      flushPendingKv?.()
    }
    ws.onmessage = (ev) => {
      try {
        const msg = JSON.parse(String(ev.data))
        if (msg?.type === 'sync' && msg.data && typeof msg.data === 'object') {
          if (msg.data.kind === 'snapshot') {
            syncRevision.value = Number(msg.data.revision || 0)
            if (msg.data.context) syncContext.value = { ...msg.data.context }
            return
          }
          dispatch(msg.data as SyncEvent)
        }
      } catch {
        /* 非 JSON 消息忽略 */
      }
    }
    ws.onclose = () => {
      syncConnected.value = false
      if (heartbeatTimer) { clearInterval(heartbeatTimer); heartbeatTimer = null }
      ws = null
      if (reconnectTimer) clearTimeout(reconnectTimer)
      reconnectTimer = setTimeout(connectSync, 2500)
    }
    ws.onerror = () => {
      try { ws?.close() } catch { /* ignore */ }
    }
  } catch {
    syncConnected.value = false
    reconnectTimer = setTimeout(connectSync, 3000)
  }
}

export async function initMultiDeviceSync(): Promise<void> {
  if (initialized) return
  initialized = true
  connectSync()
  try {
    const [{ useShortDramaStore }, { useAssetLibraryStore }, { useSettingsStore }, { useCreativeStore }] = await Promise.all([
      import('../stores/shortDrama'),
      import('../stores/assetLibrary'),
      import('../stores/settings'),
      import('../stores/creative'),
    ])
    const shortDrama = useShortDramaStore()
    const library = useAssetLibraryStore()
    const settings = useSettingsStore()
    const creative = useCreativeStore()

    const applyKv = async (key: string, value: any, updatedAt: number) => {
      applyingRemote = true
      try {
        if (key === 'asset_library' && value && typeof value === 'object') {
          const merged = { voices: [], ...value }
          library.data = merged as any
        } else if (key === 'settings' && value && typeof value === 'object') {
          const merged = { ...settings.settings, ...value } as any
          // 旧版本默认浅色未显式切换过时，同步过来也保持默认暗色
          if (merged.theme === 'light' && merged.themeSetByUser !== true) {
            merged.theme = 'dark'
          }
          settings.settings = merged
        }
        try { localStorage.setItem(localMetaKey(key), String(updatedAt || Date.now())) } catch { /* ignore */ }
      } finally {
        setTimeout(() => { applyingRemote = false }, 50)
      }
    }

    const pullKv = async (key: string) => {
      try {
        const res = await apiFetch(`/sync/kv/${key}`, { silent: true })
        if (!res.ok) return
        const body: any = await res.json()
        if (!body?.exists) return
        const env = body.value
        const value = env && typeof env === 'object' && 'value' in env ? env.value : env
        const updatedAt = env && typeof env === 'object' && env.updatedAt ? Number(env.updatedAt) : 0
        const meta = Number(localStorage.getItem(localMetaKey(key)) || 0)
        if (updatedAt && updatedAt <= meta) return
        await applyKv(key, value, updatedAt || Date.now())
      } catch { /* ignore */ }
    }

    const pushKv = (key: string, value: any, updatedAtOverride?: number) => {
      if (applyingRemote) return
      if (kvPushTimers[key]) clearTimeout(kvPushTimers[key])
      const updatedAt = updatedAtOverride ?? Date.now()
      // 本地改动一发生就推进时间戳，避免“刚上传/刚改设置马上刷新”时被旧服务器数据覆盖
      try {
        const prevMeta = Number(localStorage.getItem(localMetaKey(key)) || 0)
        if (updatedAt >= prevMeta) localStorage.setItem(localMetaKey(key), String(updatedAt))
      } catch { /* ignore */ }
      delete kvPushTimers[key]
      kvPushTimers[key] = setTimeout(async () => {
        delete kvPushTimers[key]
        try {
          const res = await apiFetch(`/sync/kv/${key}`, {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ value, updatedAt, origin: getClientId() }),
            silent: true,
          })
          if (res.ok) {
            const body: any = await res.json().catch(() => ({}))
            const pendingAt = pendingKvKeys.get(key)
            if (pendingAt !== undefined && pendingAt <= updatedAt) pendingKvKeys.delete(key)
            // 服务器已有更新的版本（其他设备后改）：拉回服务器版本，不覆盖新数据
            if (body?.stale) await pullKv(key)
          } else {
            pendingKvKeys.set(key, Math.max(pendingKvKeys.get(key) || 0, updatedAt))
            schedulePendingRetry()
          }
        } catch {
          pendingKvKeys.set(key, Math.max(pendingKvKeys.get(key) || 0, updatedAt))
          schedulePendingRetry()
        }
      }, 700)
    }
    flushPendingKv = () => {
      if (!pendingKvKeys.size) return
      for (const [key, updatedAt] of Array.from(pendingKvKeys.entries())) {
        // 该 key 已有更新的本地改动在排队时，让新的推送带上最新时间戳
        if (kvPushTimers[key]) continue
        pushKv(key, key === 'asset_library' ? library.data : settings.settings, updatedAt)
      }
    }

    // 首次启动：以时间戳较新的一方为准，避免旧本地数据把电脑端刚改的设置覆盖回去，
    // 也避免已删除素材因为并集合并被“复活”。本地刚改动但还没推送的数据时间戳更新，会保留并补推。
    for (const key of KV_KEYS) {
      const storageKey = key === 'asset_library' ? 'youhui_asset_library' : 'youhui_settings'
      let hasLocal = false
      let localMeta = 0
      try {
        hasLocal = Boolean(localStorage.getItem(storageKey))
        localMeta = Number(localStorage.getItem(localMetaKey(key)) || 0)
      } catch { /* ignore */ }
      let serverVal: any = null
      let serverUpdatedAt = 0
      try {
        const res = await apiFetch(`/sync/kv/${key}`, { silent: true })
        const body: any = await res.json().catch(() => ({}))
        if (body?.exists) {
          const env = body.value
          serverVal = env && typeof env === 'object' && 'value' in env ? env.value : env
          serverUpdatedAt = env && typeof env === 'object' && env.updatedAt ? Number(env.updatedAt) : 0
        }
      } catch { /* ignore */ }
      if (!hasLocal) {
        if (serverVal) await applyKv(key, serverVal, serverUpdatedAt || Date.now())
        continue
      }
      if (serverVal && serverUpdatedAt > localMeta) {
        // 服务器数据更新：直接采用服务器版本（包含其他设备的修改和删除）
        await applyKv(key, serverVal, serverUpdatedAt)
        continue
      }
      const localVal = key === 'asset_library' ? library.data : settings.settings
      if (serverVal && JSON.stringify(serverVal) === JSON.stringify(localVal)) {
        try { localStorage.setItem(localMetaKey(key), String(serverUpdatedAt || Date.now())) } catch { /* ignore */ }
        continue
      }
      pushKv(key, localVal)
    }

    // 监听本地变化并推送
    const { watch } = await import('vue')
    watch(() => library.data, (val) => pushKv('asset_library', val), { deep: true })
    watch(() => settings.settings, (val) => pushKv('settings', val), { deep: true })

    // 远端 KV 变更
    onSync('kv_changed', async (ev) => {
      if (!ev?.key || ev.origin === getClientId()) return
      await pullKv(String(ev.key))
    })

    // 其他设备上传统计素材/项目后，刷新页面里的新素材
    onSync('media_uploaded', (ev) => {
      window.dispatchEvent(new CustomEvent('youhui:media-uploaded', { detail: ev }))
    })

    // 远端项目变化：同步当前打开的项目；列表变化通知页面刷新
    const applyRemoteProject = async (projectId: string, action: string) => {
      if (action === 'deleted') {
        const loadFn = (creative as any).loadProjects
        if (typeof loadFn === 'function') await loadFn.call(creative)
        window.dispatchEvent(new CustomEvent('youhui:project-changed', { detail: { projectId, action } }))
        return
      }
      try {
        const res = await apiFetch(`/creative/projects/${encodeURIComponent(projectId)}`, { silent: true })
        if (!res.ok) return
        const body: any = await res.json()
        const detail = body?.data
        if (!detail) return
        const isDesktopCurrent = creative.currentProjectId === projectId
        const isMobileCurrent = shortDrama.project.id === projectId
        if (isDesktopCurrent || isMobileCurrent) {
          applyingRemote = true
          try {
            const prevShots = shortDrama.project.shots || []
            const prevActiveId = prevShots[shortDrama.activeShotIndex]?.id
            const prevEpisode = shortDrama.currentEpisode
            const prevSelected = [...(shortDrama.selectedShotIds || [])]
            // 电脑端可能删光全部镜头：空数组也必须应用，不能保留本地旧镜头
            if (Array.isArray(detail.shots)) {
              const restored = detail.shots.map((s: any, idx: number) => ({
                ...s,
                id: s.id || `shot_${Date.now()}_${idx}`,
                index: idx,
                status: s.status || (s.outputUrl || s.outputPath ? 'success' : 'idle'),
                progress: s.status === 'success' ? 100 : (s.progress || 0),
              }))
              shortDrama.setShots(restored as any)
            }
            const mobileState = detail.settings?.__mobileState
            if (mobileState && typeof mobileState === 'object') {
              const merged = {
                ...shortDrama.project,
                ...mobileState,
                id: detail.id,
                title: detail.name || mobileState.title || shortDrama.project.title,
                shots: shortDrama.project.shots,
              }
              shortDrama.importProject(JSON.stringify(merged))
            } else if (isMobileCurrent) {
              shortDrama.updateProject({
                id: detail.id,
                title: detail.name || shortDrama.project.title,
                description: detail.description ?? shortDrama.project.description,
              })
            }
            // importProject 会重置当前镜头与选集；远端保存时保留用户正在编辑的镜头和集数
            if (shortDrama.project.shots?.length) {
              const keptIdx = prevActiveId ? shortDrama.project.shots.findIndex((s: any) => s.id === prevActiveId) : -1
              shortDrama.activeShotIndex = keptIdx >= 0 ? keptIdx : Math.min(Number(shortDrama.activeShotIndex) || 0, shortDrama.project.shots.length - 1)
            }
            const nextEpisode = prevEpisode || Number(mobileState?.currentEpisode) || 1
            if (nextEpisode) shortDrama.setCurrentEpisode(Math.min(Math.max(1, nextEpisode), shortDrama.episodeCount))
            const existingShotIds = new Set((shortDrama.project.shots || []).map((s: any) => String(s.id)))
            shortDrama.selectedShotIds = prevSelected.filter((id: any) => existingShotIds.has(String(id)))
            // 空数组表示电脑端已清空素材，也要同步过来
            if (Array.isArray(detail.characters)) {
              library.importAll({ characters: detail.characters })
            }
            if (Array.isArray(detail.scenes)) {
              library.importAll({ scenes: detail.scenes })
            }
          } finally {
            setTimeout(() => { applyingRemote = false }, 80)
          }
        }
        window.dispatchEvent(new CustomEvent('youhui:project-changed', { detail: { projectId, action, project: detail } }))
      } catch { /* ignore */ }
    }

    onSync('project_changed', async (ev) => {
      if (!ev?.project_id || ev.origin === getClientId()) return
      const loadFn = (creative as any).loadProjects
      if (ev.action === 'created' || ev.action === 'deleted') {
        if (typeof loadFn === 'function') loadFn.call(creative).catch?.(() => {})
      }
      await applyRemoteProject(String(ev.project_id), String(ev.action || ''))
    })
  } catch (e) {
    console.warn('[sync] init failed', e)
  }
}

// ============================================================
// 上传 / 下载
// ============================================================

export interface UploadMediaOptions {
  onProgress?: (percent: number) => void
  signal?: AbortSignal
}

/** 大图上传前压到最长边 1600px，减少手机流量与等待；失败时退回原图 */
async function compressImageIfNeeded(file: File): Promise<File> {
  const type = String(file.type || '').toLowerCase()
  if (!type.startsWith('image/') || type === 'image/gif' || type === 'image/svg+xml' || file.size <= 800 * 1024) {
    return file
  }
  try {
    const objectUrl = URL.createObjectURL(file)
    const img = await new Promise<HTMLImageElement>((resolve, reject) => {
      const el = new Image()
      el.onload = () => resolve(el)
      el.onerror = () => reject(new Error('图片解码失败'))
      el.src = objectUrl
    })
    const maxEdge = 1600
    const scale = Math.min(1, maxEdge / Math.max(img.naturalWidth || img.width, img.naturalHeight || img.height))
    const w = Math.max(1, Math.round((img.naturalWidth || img.width) * scale))
    const h = Math.max(1, Math.round((img.naturalHeight || img.height) * scale))
    const canvas = document.createElement('canvas')
    canvas.width = w
    canvas.height = h
    const ctx = canvas.getContext('2d')
    if (!ctx) { URL.revokeObjectURL(objectUrl); return file }
    ctx.drawImage(img, 0, 0, w, h)
    URL.revokeObjectURL(objectUrl)
    const blob = await new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, 'image/jpeg', 0.82))
    if (!blob || blob.size >= file.size) return file
    const baseName = (file.name || 'image').replace(/\.[^.]+$/, '')
    return new File([blob], `${baseName}.jpg`, { type: 'image/jpeg', lastModified: file.lastModified || Date.now() })
  } catch {
    return file
  }
}

export async function uploadMediaFile(file: File, options: UploadMediaOptions = {}): Promise<{ url: string; name: string; size: number }> {
  const uploadFile = await compressImageIfNeeded(file)
  const url = resolveApiUrl('/upload/media')
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest()
    let settled = false
    const finish = (fn: (value: any) => void, value: any) => {
      if (settled) return
      settled = true
      fn(value)
    }
    xhr.open('POST', url, true)
    xhr.withCredentials = true
    const token = getPairingToken()
    if (token) xhr.setRequestHeader('X-Youhui-Token', token)
    xhr.setRequestHeader('X-Yuhui-Client', getClientId())
    xhr.upload.onprogress = (ev) => {
      if (ev.lengthComputable && ev.total > 0) {
        options.onProgress?.(Math.max(1, Math.min(99, Math.round((ev.loaded / ev.total) * 100))))
      }
    }
    xhr.onload = () => {
      let body: any
      try { body = JSON.parse(xhr.responseText || '{}') } catch { body = {} }
      if (xhr.status >= 200 && xhr.status < 300 && body?.url) {
        options.onProgress?.(100)
        finish(resolve, { url: body.url, name: body.name || file.name, size: body.size || uploadFile.size })
        return
      }
      const detail = body?.detail ?? body?.message
      finish(reject, new Error(typeof detail === 'string' && detail ? detail : `上传失败（${xhr.status}）`))
    }
    xhr.onerror = () => finish(reject, new Error('上传失败：无法连接电脑端'))
    xhr.onabort = () => finish(reject, new Error('已取消上传'))
    if (options.signal) {
      if (options.signal.aborted) {
        xhr.abort()
        return
      }
      options.signal.addEventListener('abort', () => xhr.abort(), { once: true })
    }
    const form = new FormData()
    form.append('file', uploadFile, uploadFile.name || 'upload.bin')
    xhr.send(form)
  })
}

/** 触发手机/浏览器下载（服务端强制 attachment，直链下载不把整段视频读进内存） */
export async function downloadMediaToDevice(url: string, filename?: string): Promise<boolean> {
  const raw = String(url || '').trim()
  if (!raw) return false
  const origin = window.location.origin
  let absolute: string
  let directExternal = false
  if (/^https?:\/\//i.test(raw)) {
    if (raw.startsWith(origin + '/')) {
      try {
        const u = new URL(raw)
        absolute = resolveApiUrl(`/media/download?path=${encodeURIComponent(u.pathname + u.search)}`)
      } catch {
        absolute = raw
      }
    } else {
      // 云端模型返回的外链直接打开/流式保存，不能塞给只认本机路径的 /media/download
      absolute = raw
      directExternal = true
    }
  } else if (/^(blob:|data:)/i.test(raw)) {
    absolute = raw
    directExternal = true
  } else {
    absolute = resolveApiUrl(`/media/download?path=${encodeURIComponent(raw)}`)
  }
  const name = filename || raw.split('/').pop()?.split('?')[0] || 'yuhui_download'
  const ua = navigator.userAgent || ''
  const isIOS = /iPhone|iPad|iPod/i.test(ua)
  try {
    const a = document.createElement('a')
    a.href = absolute
    a.download = name
    if (isIOS || directExternal) {
      // iOS Safari 对 blob/外链下载支持不稳；外链跨域时 download 属性无效，交给浏览器打开/保存
      a.target = '_blank'
      a.rel = 'noopener'
    }
    a.style.display = 'none'
    document.body.appendChild(a)
    a.click()
    setTimeout(() => { try { document.body.removeChild(a) } catch { /* ignore */ } }, 800)
    return true
  } catch {
    return false
  }
}