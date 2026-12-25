/**
 * 生成历史（本地 localStorage 持久化）
 *
 * 记录每次生成的镜头/视频，保存参数快照，支持筛选、收藏、回收站恢复、
 * 复用参数与换种子重跑。
 */

import { computed, ref } from 'vue'

export type GenerationHistoryStatus = 'success' | 'error' | 'cancelled'

export interface GenerationShotSnapshot {
  shotId?: string
  prompt?: string
  negativePrompt?: string
  resolution?: string
  duration?: number
  steps?: number
  seed?: number
  mode?: string
  modelId?: string
  characterIds?: string[]
  propIds?: string[]
  scene?: string
  sceneId?: string
  consistencyPrompt?: string
  firstFrame?: string
  lastFrame?: string
  refImages?: string[]
}

export interface GenerationHistoryItem {
  id: string
  type: string
  title: string
  prompt: string
  outputUrl: string
  outputPath: string
  timestamp: number
  status?: GenerationHistoryStatus
  error?: string
  elapsedMs?: number
  modelId?: string
  seed?: number
  resolution?: string
  durationSec?: number
  favorite?: boolean
  shotId?: string
  projectId?: string
  episode?: number
  shotSnapshot?: GenerationShotSnapshot
  params?: Record<string, any>
  deletedAt?: number
}

interface HistoryStore {
  version: 2
  items: GenerationHistoryItem[]
  trash: GenerationHistoryItem[]
}

const HISTORY_KEY = 'youhui_generation_history'
const MAX_ITEMS = 100
const MAX_TRASH = 100

function normalizeItem(raw: any): GenerationHistoryItem | null {
  if (!raw || typeof raw !== 'object') return null
  const timestamp = Number(raw.timestamp) || Date.now()
  const status = ['success', 'error', 'cancelled'].includes(raw.status)
    ? (raw.status as GenerationHistoryStatus)
    : (raw.error ? 'error' : 'success')
  return {
    ...raw,
    id: String(raw.id || `${timestamp}_${Math.random().toString(36).slice(2, 7)}`),
    type: String(raw.type || 'short'),
    title: String(raw.title || '未命名'),
    prompt: String(raw.prompt || ''),
    outputUrl: String(raw.outputUrl || ''),
    outputPath: String(raw.outputPath || ''),
    timestamp,
    status,
    favorite: Boolean(raw.favorite),
  }
}

function uniqueId(): string {
  return `${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 7)}`
}

export function useGenerationHistory(storageKey = HISTORY_KEY) {
  const items = ref<GenerationHistoryItem[]>([])
  const trash = ref<GenerationHistoryItem[]>([])
  const filter = ref('all')
  const favoriteOnly = ref(false)
  const searchQuery = ref('')

  function matchesQuery(item: GenerationHistoryItem, query: string) {
    if (!query) return true
    const haystack = `${item.title} ${item.prompt} ${item.modelId || ''} ${item.error || ''}`.toLowerCase()
    return haystack.includes(query)
  }

  const filtered = computed(() => {
    const query = searchQuery.value.trim().toLowerCase()
    return items.value.filter((item) => {
      if (filter.value !== 'all' && item.type !== filter.value) return false
      if (favoriteOnly.value && !item.favorite) return false
      return matchesQuery(item, query)
    })
  })

  const filteredTrash = computed(() => {
    const query = searchQuery.value.trim().toLowerCase()
    return trash.value.filter((item) => {
      if (filter.value !== 'all' && item.type !== filter.value) return false
      return matchesQuery(item, query)
    })
  })

  const trashCount = computed(() => trash.value.length)

  function load() {
    try {
      const saved = localStorage.getItem(storageKey)
      if (!saved) {
        items.value = []
        trash.value = []
        return
      }
      const parsed = JSON.parse(saved)
      if (Array.isArray(parsed)) {
        // 兼容旧版本：只存了一个数组
        items.value = parsed.map(normalizeItem).filter(Boolean) as GenerationHistoryItem[]
        trash.value = []
      } else if (parsed && typeof parsed === 'object') {
        items.value = Array.isArray(parsed.items)
          ? parsed.items.map(normalizeItem).filter(Boolean) as GenerationHistoryItem[]
          : []
        trash.value = Array.isArray(parsed.trash)
          ? parsed.trash.map(normalizeItem).filter(Boolean) as GenerationHistoryItem[]
          : []
      }
    } catch (error) {
      console.error('加载生成历史失败:', error)
      items.value = []
      trash.value = []
    }
  }

  function save() {
    try {
      const payload: HistoryStore = {
        version: 2,
        items: items.value,
        trash: trash.value,
      }
      localStorage.setItem(storageKey, JSON.stringify(payload))
    } catch (error) {
      console.error('保存生成历史失败:', error)
    }
  }

  function add(
    item: Omit<GenerationHistoryItem, 'id' | 'timestamp' | 'status'> & {
      id?: string
      timestamp?: number
      status?: GenerationHistoryStatus
    },
  ) {
    const now = Date.now()
    const entry: GenerationHistoryItem = {
      ...item,
      id: item.id || uniqueId(),
      timestamp: item.timestamp || now,
      title: item.title || '未命名',
      prompt: item.prompt || '',
      outputUrl: item.outputUrl || '',
      outputPath: item.outputPath || '',
      status: item.status || (item.error ? 'error' : 'success'),
      favorite: Boolean(item.favorite),
    }
    items.value.unshift(entry)
    if (items.value.length > MAX_ITEMS) items.value.length = MAX_ITEMS
    save()
    return entry
  }

  function toggleFavorite(id: string) {
    const hit = items.value.find((item) => item.id === id)
    if (!hit) return
    hit.favorite = !hit.favorite
    save()
  }

  /** 软删除：移入回收站，不丢参数，可恢复 */
  function remove(id: string) {
    const index = items.value.findIndex((item) => item.id === id)
    if (index < 0) return false
    const [entry] = items.value.splice(index, 1)
    entry.deletedAt = Date.now()
    trash.value.unshift(entry)
    if (trash.value.length > MAX_TRASH) trash.value.length = MAX_TRASH
    save()
    return true
  }

  function restore(id: string) {
    const index = trash.value.findIndex((item) => item.id === id)
    if (index < 0) return false
    const [entry] = trash.value.splice(index, 1)
    delete entry.deletedAt
    items.value.unshift(entry)
    if (items.value.length > MAX_ITEMS) items.value.length = MAX_ITEMS
    save()
    return true
  }

  function purge(id: string) {
    const before = trash.value.length
    trash.value = trash.value.filter((item) => item.id !== id)
    if (trash.value.length !== before) save()
  }

  function clearTrash() {
    if (!trash.value.length) return
    trash.value = []
    save()
  }

  function clear() {
    if (typeof window !== 'undefined' && !window.confirm('确定要清空所有生成历史吗？清空后可在回收站恢复。')) return
    const now = Date.now()
    const moved = items.value.map((item) => ({ ...item, deletedAt: now }))
    trash.value = [...moved, ...trash.value].slice(0, MAX_TRASH)
    items.value = []
    save()
  }

  load()

  return {
    items,
    trash,
    trashCount,
    filter,
    favoriteOnly,
    searchQuery,
    filtered,
    filteredTrash,
    load,
    save,
    add,
    toggleFavorite,
    remove,
    restore,
    purge,
    clearTrash,
    clear,
  }
}

/** 相对时间文案（刚刚 / N 分钟前 / N 小时前 / N 天前 / 日期） */
export function formatRelativeTime(timestamp: number): string {
  const date = new Date(timestamp)
  const diff = Date.now() - date.getTime()

  if (diff < 60_000) return '刚刚'
  if (diff < 3_600_000) return `${Math.floor(diff / 60_000)} 分钟前`
  if (diff < 86_400_000) return `${Math.floor(diff / 3_600_000)} 小时前`
  if (diff < 604_800_000) return `${Math.floor(diff / 86_400_000)} 天前`

  const mm = String(date.getMinutes()).padStart(2, '0')
  return `${date.getMonth() + 1}/${date.getDate()} ${date.getHours()}:${mm}`
}

export default useGenerationHistory