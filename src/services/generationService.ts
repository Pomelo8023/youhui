/**
 * 生成服务 - 包含任务状态机
 * 对应后端的生成逻辑，前端管理任务状态
 */

import { ref, computed } from 'vue'
import { getAdapter } from '../api'
import { apiFetch } from '../lib/api-base'
import type { GenerateParams, JobStatus, ModelResult } from '../api'
import type { GenerationStatus } from '../types'
import { normalizeJobStatus, isTerminalStatus } from '../lib/generationStatus'

export interface GenerationTask {
  taskId: string
  jobId?: string
  modelId: string
  params: GenerateParams
  status: GenerationStatus
  progress: number
  message?: string
  result?: ModelResult
  error?: string
  createdAt: number
  updatedAt: number
  retryCount: number
}

type StatusTransition = {
  from: GenerationStatus[]
  to: GenerationStatus
  action?: (task: GenerationTask) => void
}

interface PollContext {
  stop: () => void
}

const PERSISTENCE_KEY = 'youhui_generation_tasks'
/** 持久化上限：只留最近的任务，避免 localStorage 越写越大 */
const PERSIST_LIMIT = 60

class GenerationService {
  private tasks = ref<Map<string, GenerationTask>>(new Map())
  private pollingTimers = new Map<string, PollContext>()
  private initPromise: Promise<void> | null = null
  private visibilityBound = false

  // 公共getter：获取响应式任务Map（用于watch监听）
  get tasksRef() {
    return this.tasks
  }

  // 状态机定义
  private statusTransitions: StatusTransition[] = [
    { from: ['idle'], to: 'waiting' },
    { from: ['waiting'], to: 'generating' },
    { from: ['generating'], to: 'success' },
    { from: ['waiting'], to: 'error' }, // 提交失败
    { from: ['generating'], to: 'error' },
    { from: ['waiting', 'generating'], to: 'cancelled' },
    { from: ['error'], to: 'waiting' }, // 重试
  ]

  constructor() {
    this.loadTasks()
    // 手机切后台再回来时，即使页面没刷新也兜底恢复轮询
    if (typeof document !== 'undefined' && !this.visibilityBound) {
      this.visibilityBound = true
      document.addEventListener('visibilitychange', () => {
        if (!document.hidden) {
          void this.ensureSynced(false)
        }
      })
    }
  }

  /**
   * 启动/回到前台时与后端任务表对齐，并恢复未完成任务轮询。
   * 手机端刷新/重进页面时也调用，避免本地缓存的 0% 卡死。
   */
  async ensureSynced(force = false): Promise<void> {
    if (this.initPromise && !force) return this.initPromise
    this.initPromise = (async () => {
      await this.syncFromServer()
      await this.recoverRunningTasks()
    })()
    try {
      await this.initPromise
    } finally {
      this.initPromise = null
    }
  }

  /**
   * 通过jobId查找任务
   */
  private findTaskByJobId(jobId: string): GenerationTask | undefined {
    return Array.from(this.tasks.value.values()).find(t => t.jobId === jobId)
  }

  // ==================== 持久化 ====================

  /**
   * 保存任务到localStorage。
   * 进行中的任务也要存：刷新页面后 recoverRunningTasks 才能找到它们去后端对账。
   */
  private saveTasks(): void {
    try {
      const tasksArray = Array.from(this.tasks.value.values())
        .sort((a, b) => b.createdAt - a.createdAt)
        .slice(0, PERSIST_LIMIT)
      localStorage.setItem(PERSISTENCE_KEY, JSON.stringify(tasksArray))
    } catch (error: any) {
      console.error('[GenerationService] 保存任务失败:', error)
    }
  }

  /**
   * 从localStorage加载任务
   */
  private loadTasks(): void {
    try {
      const saved = localStorage.getItem(PERSISTENCE_KEY)
      if (saved) {
        const tasksArray: GenerationTask[] = JSON.parse(saved)
        tasksArray.forEach(task => {
          const normalized = normalizeJobStatus(task.status)
          if (normalized) task.status = normalized
          this.tasks.value.set(task.taskId, task)
        })
      }
    } catch (error: any) {
      console.error('[GenerationService] 加载任务失败:', error)
    }
  }

  /**
   * 从后端 /tasks/list 对齐任务（电脑端历史任务、其他设备提交的任务、手机刷新后的真实进度）。
   * 本地已提交任务按 jobId 关联，保留本地 taskId，这样镜头上的 taskId 仍然能对上。
   */
  async syncFromServer(limit = 100): Promise<number> {
    let changed = 0
    try {
      const res = await apiFetch(`/tasks/list?limit=${limit}`, { silent: true })
      if (!res.ok) return 0
      const body: any = await res.json().catch(() => ({}))
      const list: any[] = Array.isArray(body?.tasks) ? body.tasks : []
      const serverJobIds = new Set<string>()

      for (const item of list) {
        const jobId = String(item?.job_id || item?.jobId || '')
        if (!jobId) continue
        serverJobIds.add(jobId)
        const normalized = normalizeJobStatus(item.status)
        if (!normalized) continue
        const serverStatus: GenerationStatus = normalized
        let task = this.findTaskByJobId(jobId)
        const serverResult = item.result && typeof item.result === 'object' ? item.result : undefined
        const resultHasMedia = Boolean(serverResult && (serverResult.url || serverResult.local_path || serverResult.videoUrl))
        const createdAt = this.parseServerTime(item.created_at ?? item.createdAt) || Date.now()
        const updatedAt = this.parseServerTime(item.updated_at ?? item.updatedAt) || Date.now()
        const progress = Number.isFinite(Number(item.progress)) ? Number(item.progress) : 0
        const message = String(item.message || item.error || '')

        if (!task) {
          const taskId = `server_${jobId}`
          task = {
            taskId,
            jobId,
            modelId: String(item.model_id || item.modelId || 'minimax-h3-local'),
            params: (item.params || {}) as GenerateParams,
            status: serverStatus,
            progress,
            message,
            result: resultHasMedia ? (serverResult as ModelResult) : undefined,
            error: serverStatus === 'error' ? (item.error || message || '生成失败') : undefined,
            createdAt,
            updatedAt,
            retryCount: 0,
          }
          this.tasks.value.set(taskId, task)
          changed++
        } else {
          const localTerminal = isTerminalStatus(task.status)
          const serverTerminal = isTerminalStatus(serverStatus)
          // 本地已经成功时，不要被服务端稍慢一步的 running 旧状态倒退
          if (!localTerminal || serverTerminal) {
            const nextStatus = serverStatus
            const nextProgress = serverStatus === 'success' ? 100 : progress
            const nextResult = resultHasMedia ? (serverResult as ModelResult) : task.result
            const nextError = serverStatus === 'error' ? (item.error || message || '生成失败') : undefined
            const nextMessage = message || task.message
            if (
              task.status !== nextStatus ||
              task.progress !== nextProgress ||
              task.message !== nextMessage ||
              task.error !== nextError ||
              (task.result !== nextResult &&
                JSON.stringify(task.result || null) !== JSON.stringify(nextResult || null))
            ) {
              task.status = nextStatus
              task.progress = nextProgress
              task.message = nextMessage
              task.error = nextError
              task.result = nextResult
              task.updatedAt = updatedAt || Date.now()
              changed++
            }
          }
        }

        if (isTerminalStatus(task.status)) {
          this.stopPolling(task.taskId)
        } else if (task.jobId) {
          this.startPolling(task.taskId)
        }
      }

      // 后端任务表是权威来源：本地缓存里“进行中”但后端已经没有记录的幽灵任务，
      // 不能一直挂在队列里转圈（比如后端重启/任务记录被清理），要明确落到失败。
      const now = Date.now()
      for (const task of Array.from(this.tasks.value.values())) {
        if (isTerminalStatus(task.status)) continue
        if (task.jobId && serverJobIds.has(task.jobId)) continue
        const ts = Number(task.updatedAt || task.createdAt || 0)
        const ageMs = now - (Number.isFinite(ts) && ts > 0 ? (ts > 1e12 ? ts : ts * 1000) : 0)
        if (task.jobId) {
          if (ageMs > 60_000) {
            task.status = 'error'
            task.message = '任务状态已失效'
            task.error = '后端没有这个任务了（可能是后端重启或任务记录被清理），请重新生成'
            task.updatedAt = now
            this.stopPolling(task.taskId)
            changed++
          }
        } else if (task.status === 'waiting' || task.status === 'generating') {
          if (ageMs > 30_000) {
            task.status = 'error'
            task.message = '任务提交未完成'
            task.error = '任务提交未完成（没有拿到任务号），请重新生成'
            task.updatedAt = now
            this.stopPolling(task.taskId)
            changed++
          }
        } else if (task.status === 'idle' && ageMs > 10 * 60_000) {
          task.status = 'cancelled'
          task.message = '未提交的任务已过期'
          task.updatedAt = now
          changed++
        }
      }

      if (changed > 0) {
        this.tasks.value = new Map(this.tasks.value)
        this.saveTasks()
      }
    } catch (error: any) {
      console.warn('[GenerationService] 同步服务端任务失败:', error?.message || error)
    }
    return changed
  }

  private parseServerTime(v: any): number | undefined {
    if (!v) return undefined
    const n = Number(v)
    if (Number.isFinite(n) && n > 0) return n > 1e12 ? n : n * 1000
    const t = Date.parse(String(v))
    return Number.isFinite(t) ? t : undefined
  }

  /**
   * 恢复进行中的任务（页面刷新后调用）
   */
  async recoverRunningTasks(): Promise<number> {
    let recovered = 0
    const runningTasks = Array.from(this.tasks.value.values()).filter(
      t => t.status === 'waiting' || t.status === 'generating'
    )

    for (const task of runningTasks) {
      if (!task.jobId) {
        task.status = 'error'
        task.error = '任务已中断（没有拿到任务号），请重新生成'
        task.updatedAt = Date.now()
        continue
      }

      try {
        const adapter = getAdapter(task.modelId)
        const status = await adapter.getStatus(task.jobId)
        const normalized = normalizeJobStatus(status.status)
        task.status = normalized || task.status
        task.progress = status.progress ?? task.progress
        task.message = status.message
        task.updatedAt = Date.now()

        if (task.status === 'waiting' || task.status === 'generating') {
          this.startPolling(task.taskId)
          recovered++
        } else if (task.status === 'success') {
          await this.fetchResult(task.taskId)
        }
      } catch (error: any) {
        console.error(`[GenerationService] 恢复任务失败: ${task.taskId}`, error)
        task.status = 'error'
        task.error = '任务恢复失败：' + (error?.message || '后端不可达')
        task.updatedAt = Date.now()
      }
    }

    this.tasks.value = new Map(this.tasks.value)
    this.saveTasks()
    return recovered
  }

  // 计算属性
  get allTasks() {
    return computed(() => Array.from(this.tasks.value.values()))
  }

  get activeTasks() {
    return computed(() =>
      Array.from(this.tasks.value.values()).filter(
        t => t.status === 'waiting' || t.status === 'generating'
      )
    )
  }

  get completedTasks() {
    return computed(() =>
      Array.from(this.tasks.value.values()).filter(t => t.status === 'success')
    )
  }

  get failedTasks() {
    return computed(() =>
      Array.from(this.tasks.value.values()).filter(t => t.status === 'error')
    )
  }

  /**
   * 验证状态转换是否合法
   */
  private canTransition(task: GenerationTask, to: GenerationStatus): boolean {
    return this.statusTransitions.some(
      t => t.from.includes(task.status) && t.to === to
    )
  }

  /**
   * 转换任务状态
   */
  private transitionStatus(taskId: string, to: GenerationStatus, message?: string): boolean {
    const task = this.tasks.value.get(taskId)
    if (!task) {
      console.error(`[GenerationService] 任务不存在: ${taskId}`)
      return false
    }

    if (!this.canTransition(task, to)) {
      console.error(`[GenerationService] 非法状态转换: ${task.status} -> ${to}`)
      return false
    }

    const oldStatus = task.status
    task.status = to
    task.updatedAt = Date.now()
    if (message) {
      task.message = message
    }

    // 执行状态转换后的动作
    const transition = this.statusTransitions.find(
      t => t.from.includes(oldStatus) && t.to === to
    )
    if (transition?.action) {
      transition.action(task)
    }

    // 触发响应式更新
    this.tasks.value = new Map(this.tasks.value)

    // 持久化
    this.saveTasks()

    return true
  }

  /**
   * 强制落状态：状态机挡下来时兜底，避免后端已经出结果、前端却卡在旧状态
   */
  private forceStatus(taskId: string, to: GenerationStatus, message?: string): void {
    const task = this.tasks.value.get(taskId)
    if (!task) return
    task.status = to
    task.updatedAt = Date.now()
    if (message) task.message = message
    this.tasks.value = new Map(this.tasks.value)
    this.saveTasks()
  }

  /**
   * 创建任务
   */
  createTask(modelId: string, params: GenerateParams): GenerationTask {
    const taskId = `task_${Date.now()}_${Math.random().toString(36).slice(2, 11)}`
    const task: GenerationTask = {
      taskId,
      modelId,
      params,
      status: 'idle',
      progress: 0,
      createdAt: Date.now(),
      updatedAt: Date.now(),
      retryCount: 0,
    }
    this.tasks.value.set(taskId, task)
    this.tasks.value = new Map(this.tasks.value)
    return task
  }

  /**
   * 提交生成任务
   */
  async submit(taskId: string): Promise<GenerationTask> {
    const task = this.tasks.value.get(taskId)
    if (!task) {
      throw new Error(`任务不存在: ${taskId}`)
    }
    if (task.status !== 'idle') {
      // 重复提交（批量队列和单镜同时点了）时直接复用，不再发第二次
      if (task.status === 'waiting' || task.status === 'generating') return task
      throw new Error(`任务状态异常，无法提交: ${task.status}`)
    }

    this.transitionStatus(taskId, 'waiting', '任务已提交，等待执行')

    try {
      const adapter = getAdapter(task.modelId)
      const result = await adapter.generate(task.params)

      if (!result?.job_id) {
        throw new Error('后端没有返回任务号')
      }

      task.jobId = result.job_id
      task.updatedAt = Date.now()

      // 状态转换: waiting -> generating（提交失败会落到 catch）
      if (!this.transitionStatus(taskId, 'generating', '正在生成...')) {
        // 状态被别处改过（比如用户刚取消），不再启动轮询
        this.saveTasks()
        return task
      }

      this.startPolling(taskId)
      return task
    } catch (error: any) {
      const message = error?.response?.data?.detail || error?.message || '提交失败'
      task.error = message
      task.updatedAt = Date.now()
      this.transitionStatus(taskId, 'error', message)
      throw error
    }
  }

  /**
   * 开始轮询任务状态（智能轮询：指数退避 + 页面隐藏暂停）
   */
  private startPolling(taskId: string) {
    if (this.pollingTimers.has(taskId)) {
      return
    }

    let currentInterval = 2000 // 初始间隔2秒
    const maxInterval = 15000 // 最大间隔15秒
    const backoffFactor = 1.5
    const maxPollingMs = 60 * 60 * 1000 // 兜底：一小时还没结果就别再轮询了
    const startedAt = Date.now()
    let stopped = false
    let isPageVisible = !document.hidden
    let currentTimer: ReturnType<typeof setTimeout> | null = null

    // 页面可见性变化监听
    const handleVisibilityChange = () => {
      isPageVisible = !document.hidden
      if (isPageVisible && !stopped) {
        // 页面显示时立即执行一次
        void execute()
      }
    }
    document.addEventListener('visibilitychange', handleVisibilityChange)

    const execute = async () => {
      if (stopped) return

      // 超长任务兜底：防止后端丢了任务却永远返回 generating
      if (Date.now() - startedAt > maxPollingMs) {
        const task = this.tasks.value.get(taskId)
        if (task && !isTerminalStatus(task.status)) {
          task.error = '生成超时：超过 1 小时仍未返回结果'
          this.forceStatus(taskId, 'error', task.error)
        }
        this.stopPolling(taskId)
        return
      }

      // 清除上一次的timer
      if (currentTimer) {
        clearTimeout(currentTimer)
        currentTimer = null
      }

      if (isPageVisible) {
        try {
          await this.pollStatus(taskId)
          // 成功，重置间隔
          currentInterval = 2000
        } catch (error: any) {
          // 指数退避
          currentInterval = Math.min(currentInterval * backoffFactor, maxInterval)
          console.error(`[GenerationService] 轮询失败: ${taskId}，下次间隔${currentInterval}ms`, error)
        }
      }

      if (!stopped) {
        currentTimer = setTimeout(execute, currentInterval)
      }
    }

    // 停止函数
    const stop = () => {
      stopped = true
      if (currentTimer) {
        clearTimeout(currentTimer)
        currentTimer = null
      }
      document.removeEventListener('visibilitychange', handleVisibilityChange)
    }

    // 保存轮询上下文
    this.pollingTimers.set(taskId, { stop })

    // 立即执行第一次
    void execute()
  }

  /**
   * 停止轮询
   */
  private stopPolling(taskId: string) {
    const context = this.pollingTimers.get(taskId)
    if (context) {
      context.stop()
      this.pollingTimers.delete(taskId)
    }
  }

  /**
   * 轮询任务状态
   */
  async pollStatus(taskId: string): Promise<void> {
    const task = this.tasks.value.get(taskId)
    if (!task || !task.jobId) {
      return
    }

    // 如果任务已经完成或失败，停止轮询
    if (isTerminalStatus(task.status)) {
      this.stopPolling(taskId)
      return
    }

    try {
      const adapter = getAdapter(task.modelId)
      const status: JobStatus = await adapter.getStatus(task.jobId)
      const normalized = normalizeJobStatus(status.status)
      const nextProgress = status.progress ?? task.progress
      const nextMessage = status.message ?? task.message
      const progressChanged = task.progress !== nextProgress || task.message !== nextMessage

      task.progress = nextProgress
      task.message = nextMessage
      task.updatedAt = Date.now()
      // 触发响应式更新（进度条实时刷新）
      this.tasks.value = new Map(this.tasks.value)
      // 进行中的进度也要落 localStorage：手机刷新/切页后恢复进度不能回到 0
      if (progressChanged) this.saveTasks()

      if (normalized === 'success') {
        if (!this.transitionStatus(taskId, 'success', '生成完成')) {
          this.forceStatus(taskId, 'success', '生成完成')
        }
        this.stopPolling(taskId)
        // 获取结果（失败不再当作任务失败，状态已经是 success）
        await this.fetchResult(taskId)
        const finalTask = this.tasks.value.get(taskId)
        if (finalTask && !finalTask.result?.url && !finalTask.result?.local_path) {
          finalTask.error = '生成已完成，但没有拿到视频地址（后端结果为空）'
          this.forceStatus(taskId, 'error', finalTask.error)
        }
      } else if (normalized === 'error') {
        task.error = status.message || '生成失败'
        if (!this.transitionStatus(taskId, 'error', task.error)) {
          this.forceStatus(taskId, 'error', task.error)
        }
        this.stopPolling(taskId)
      } else if (normalized === 'cancelled') {
        if (!this.transitionStatus(taskId, 'cancelled', '任务已取消')) {
          this.forceStatus(taskId, 'cancelled', '任务已取消')
        }
        this.stopPolling(taskId)
      }
    } catch (error: any) {
      console.error(`[GenerationService] 获取状态失败: ${taskId}`, error)
      // 重新抛出错误，让startPolling的指数退避生效
      throw error
    }
  }

  /**
   * 获取生成结果
   */
  async fetchResult(taskId: string): Promise<ModelResult | undefined> {
    const task = this.tasks.value.get(taskId)
    if (!task || !task.jobId) {
      return undefined
    }

    // 结果接口偶发抖动时补几次重试，别让已经生成好的任务被一次网络抖动判死
    for (let attempt = 1; attempt <= 3; attempt++) {
      try {
        const adapter = getAdapter(task.modelId)
        const result = await adapter.getResult(task.jobId)
        task.result = result
        task.updatedAt = Date.now()
        this.tasks.value = new Map(this.tasks.value)
        this.saveTasks()
        return result
      } catch (error: any) {
        console.error(`[GenerationService] 获取结果失败(${attempt}/3): ${taskId}`, error)
        if (attempt < 3) await new Promise((resolve) => setTimeout(resolve, attempt * 1200))
      }
    }
    return undefined
  }

  /**
   * 取消任务
   */
  async cancel(taskId: string): Promise<boolean> {
    const task = this.tasks.value.get(taskId)
    if (!task) {
      return false
    }

    try {
      const adapter = getAdapter(task.modelId)
      await adapter.cancel(task.jobId || '')
      if (!this.transitionStatus(taskId, 'cancelled', '任务已取消')) {
        this.forceStatus(taskId, 'cancelled', '任务已取消')
      }
      this.stopPolling(taskId)
      return true
    } catch (error: any) {
      console.error(`[GenerationService] 取消任务失败: ${taskId}`, error)
      return false
    }
  }

  /**
   * 重试任务
   */
  async retry(taskId: string): Promise<GenerationTask> {
    const task = this.tasks.value.get(taskId)
    if (!task) {
      throw new Error(`任务不存在: ${taskId}`)
    }

    // 先停掉旧轮询，否则 submit 里的 startPolling 会因占位直接跳过，重试后不再轮询
    this.stopPolling(taskId)

    task.retryCount++
    task.error = undefined
    task.progress = 0
    task.result = undefined
    task.jobId = undefined
    task.updatedAt = Date.now()

    // 先重置状态为idle（直接修改，不走状态机），然后submit会从idle -> waiting
    task.status = 'idle'
    task.message = '正在重试...'
    this.tasks.value = new Map(this.tasks.value)
    this.saveTasks()

    return this.submit(taskId)
  }

  /**
   * 获取任务
   */
  getTask(taskId: string): GenerationTask | undefined {
    return this.tasks.value.get(taskId)
  }

  /**
   * 删除任务
   */
  removeTask(taskId: string): boolean {
    this.stopPolling(taskId)
    const removed = this.tasks.value.delete(taskId)
    this.tasks.value = new Map(this.tasks.value)
    this.saveTasks()
    return removed
  }

  /**
   * 清空所有任务
   */
  clearAllTasks(): void {
    this.pollingTimers.forEach(context => context.stop())
    this.pollingTimers.clear()
    this.tasks.value.clear()
    this.tasks.value = new Map(this.tasks.value)
    this.saveTasks()
  }

  /**
   * 批量提交任务（并发控制）
   */
  async batchSubmit(taskIds: string[], concurrency: number = 2): Promise<{ success: number; failed: number }> {
    const queue = [...taskIds]
    let succeeded = 0
    let failed = 0

    const worker = async () => {
      while (queue.length > 0) {
        const taskId = queue.shift()
        if (!taskId) break
        try {
          await this.submit(taskId)
          succeeded++
        } catch (error: any) {
          failed++
          console.error(`[GenerationService] 批量提交任务失败: ${taskId}`, error)
        }
      }
    }

    const workers = Array.from({ length: Math.max(1, Math.min(concurrency, queue.length)) }, () => worker())
    await Promise.all(workers)

    return { success: succeeded, failed }
  }
}

// 单例
let generationService: GenerationService | null = null

export function getGenerationService(): GenerationService {
  if (!generationService) {
    generationService = new GenerationService()
  }
  return generationService
}

export default GenerationService
