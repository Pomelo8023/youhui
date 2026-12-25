/**
 * 分镜编辑的撤销 / 重做
 *
 * 从 ShortDrama.vue 里抽出来的独立能力：只关心"快照 → 回滚"，
 * 不关心分镜长什么样，所以任何基于数组的编辑器都能复用。
 */

import { computed, getCurrentInstance, onUnmounted, ref, watch } from 'vue'

export interface UseShotHistoryOptions<T> {
  /** 读取当前编辑内容 */
  read: () => T[]
  /** 把历史快照写回编辑内容 */
  write: (snapshot: T[]) => void
  /** 最多保留多少步，默认 50 */
  limit?: number
  /** 变更合并窗口，默认 500ms（连续拖拽不会产生几十步） */
  debounceMs?: number
  /** 写回后多久恢复监听，默认 100ms */
  restoreDelayMs?: number
}

export function useShotHistory<T>(options: UseShotHistoryOptions<T>) {
  const { read, write, limit = 50, debounceMs = 500, restoreDelayMs = 100 } = options

  const historyStack = ref<string[]>([])
  const redoStack = ref<string[]>([])
  const isRestoring = ref(false)
  let timer: ReturnType<typeof setTimeout> | null = null

  const snapshot = () => JSON.stringify(read())

  watch(snapshot, (newVal, oldVal) => {
    if (isRestoring.value) return
    if (oldVal === undefined) return

    if (timer) clearTimeout(timer)
    timer = setTimeout(() => {
      if (oldVal && !historyStack.value.includes(oldVal)) {
        historyStack.value.push(oldVal)
        if (historyStack.value.length > limit) historyStack.value.shift()
      }
      redoStack.value = []
    }, debounceMs)
  })

  function restore(state: string) {
    isRestoring.value = true
    write(JSON.parse(state) as T[])
    setTimeout(() => {
      isRestoring.value = false
    }, restoreDelayMs)
  }

  function undo() {
    const previous = historyStack.value.pop()
    if (previous === undefined) return
    redoStack.value.push(snapshot())
    restore(previous)
  }

  function redo() {
    const next = redoStack.value.pop()
    if (next === undefined) return
    historyStack.value.push(snapshot())
    restore(next)
  }

  /** 清空历史（切换项目时用） */
  function clearHistory() {
    historyStack.value = []
    redoStack.value = []
  }

  // 单测里没有组件实例，这里要判空，否则会打印 onUnmounted 警告
  if (getCurrentInstance()) {
    onUnmounted(() => {
      if (timer) clearTimeout(timer)
    })
  }

  return {
    canUndo: computed(() => historyStack.value.length > 0),
    canRedo: computed(() => redoStack.value.length > 0),
    undo,
    redo,
    clearHistory,
    historyDepth: computed(() => historyStack.value.length),
  }
}

export default useShotHistory
