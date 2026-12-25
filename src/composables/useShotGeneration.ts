/**
 * 单镜 / 整集视频生成
 *
 * 从 ShortDrama.vue 抽出来的生成流程：拼提示词 → 建任务 → 提交。
 * 状态轮询统一交给 generationService（它按每个模型自己的适配器查状态），
 * 这里不再自己拼云厂商的 status 接口 —— 以前那样会给本地模型查 Agnes 的接口，
 * 结果本地任务明明跑完了，前端还在傻等并且最后报超时。
 */

import { ref, type Ref } from 'vue'
import { getGenerationService, type GenerationTask } from '../services/generationService'
import { validateGenerationParams } from '../utils/validator'
import { API_BASE_URL, apiFetch } from '../lib/api-base'
import { scriptIntel } from '../api/scriptIntel'
import {
  injectPromptContext,
  injectPropsContext,
  collectCharacterRefImages,
  collectPropRefImages,
} from '../lib/promptInject'
import { capRefImages } from '../lib/consistency'
import { pickVideoMode } from '../lib/generationStatus'

export interface GenerationShot {
  id: string
  index?: number
  prompt?: string
  resolution?: string
  duration?: number
  steps?: number
  seed?: number
  mode?: string
  status?: string
  progress?: number
  taskId?: string
  characterIds?: string[]
  propIds?: string[]
  scene?: string
  sceneId?: string
  consistencyPrompt?: string
  outputUrl?: string
  outputPath?: string
  error?: string
  [key: string]: unknown
}

export interface GenerationSettings {
  defaultResolution?: string
  defaultDuration?: number
  defaultSteps?: number
  defaultSeed?: number
  defaultModel?: string
}

export interface PollResult {
  url?: string
  error?: string
}

export interface UseShotGenerationOptions<T extends GenerationShot> {
  shots: Ref<T[]>
  activeShot: Ref<T | undefined> | (() => T | undefined)
  activeShotIndex: Ref<number> | (() => number)
  getCharacter: (id: string) => any
  getScene: (id: string) => any
  /** 道具库查询；未传时等价于没有绑定道具，兼容旧调用 */
  getProp?: (id: string) => any
  settings: () => GenerationSettings
  selectedModelId?: () => string | undefined
  klingApiKey?: () => string
  frameRelayEnabled?: () => boolean
  /** 是否强制「先静帧、后开拍」，页面默认开启 */
  requireStill?: () => boolean
  /** 前情提要（故事记忆）：第 N 集生成时把前几集梗概带进提示词 */
  getStoryMemory?: () => string
  updateShot: (index: number, patch: Record<string, unknown>) => void
  notify?: (message: string) => void
  /** 批量生成前的确认，默认用 window.confirm */
  confirmBatch?: (count: number) => boolean
  /** 轮询间隔与次数（仅可灵用），测试里调小 */
  pollIntervalMs?: number
  pollMaxTries?: number
  /** 单镜最长等待时间（整集生成时用），默认 30 分钟 */
  shotTimeoutMs?: number
}

function unrefOrCall<T>(value: Ref<T> | (() => T)): T {
  return typeof value === 'function' ? (value as () => T)() : value.value
}

/** 轮询直到拿到视频地址或失败；可灵用 */
async function pollVideoJob(
  fetchStatus: () => Promise<PollResult | null>,
  options: { intervalMs: number; maxTries: number; onTick?: (seconds: number) => void },
): Promise<PollResult> {
  const { intervalMs, maxTries, onTick } = options
  let lastError = ''
  for (let i = 0; i < maxTries; i++) {
    await new Promise((r) => setTimeout(r, intervalMs))
    try {
      const res = await fetchStatus()
      if (!res) continue
      if (res.url) return { url: res.url }
      if (res.error) {
        lastError = res.error
        break
      }
      onTick?.(i * (intervalMs / 1000))
    } catch (e: any) {
      lastError = e?.message || '查询状态失败'
    }
  }
  return { error: lastError || '生成超时' }
}

/** 等 generationService 里某个任务进入终态 */
async function waitForTaskDone(
  getTask: (taskId: string) => GenerationTask | undefined,
  taskId: string,
  timeoutMs: number,
): Promise<GenerationTask | undefined> {
  const deadline = Date.now() + timeoutMs
  while (Date.now() < deadline) {
    const task = getTask(taskId)
    if (!task) return undefined
    if (task.status === 'success' || task.status === 'error' || task.status === 'cancelled') return task
    await new Promise((r) => setTimeout(r, 2000))
  }
  return getTask(taskId)
}

export function useShotGeneration<T extends GenerationShot>(options: UseShotGenerationOptions<T>) {
  const {
    shots,
    getCharacter,
    getScene,
    getProp,
    settings,
    updateShot,
    notify,
    selectedModelId,
    klingApiKey,
    frameRelayEnabled,
    confirmBatch,
  } = options

  const interval = options.pollIntervalMs ?? 3000
  const maxTries = options.pollMaxTries ?? 60
  const shotTimeoutMs = options.shotTimeoutMs ?? 30 * 60 * 1000

  const generationService = getGenerationService()

  const isGenerating = ref(false)
  const generatingMessage = ref('')

  /** 拼出真正送给模型的提示词与参考图 */
  async function prepareParams(shot: T): Promise<{
    prompt: string
    refImages?: string[]
    firstFrame?: string
    lastFrame?: string
  }> {
    const characterIds = shot.characterIds || []
    const characterList = characterIds.map((id) => getCharacter(id)).filter(Boolean)
    const propIds = (shot.propIds as string[] | undefined) || []
    const propList = propIds.map((id) => getProp?.(id)).filter(Boolean)
    const sceneKey = shot.sceneId || shot.scene || ''
    const scene = sceneKey ? getScene(sceneKey) : null

    // 道具参考图最多占 2 张，保证绑了就一定带进去；其余名额给角色
    const propRefs = collectPropRefImages(propList, 2)
    const refImages = capRefImages(
      [...propRefs, ...collectCharacterRefImages(characterList, Math.max(1, 5 - propRefs.length))],
      5,
    )

    let firstFrame: string | undefined
    let lastFrame: string | undefined

    // 静帧优先：确认过的静帧就是这一镜的起点（云端模型要求公网 URL，本地路径兜底）
    const still = shot as unknown as {
      stillUrl?: string
      stillConfirmed?: boolean
      stillRemoteUrl?: string
    }
    if (still.stillConfirmed) {
      firstFrame = still.stillRemoteUrl || still.stillUrl || (shot.firstFrame as string | undefined) || undefined
    }

    if (!firstFrame && frameRelayEnabled?.()) {
      try {
        const relay = await scriptIntel.getKeyframeParams({
          shot_id: shot.id || `shot_${unrefOrCall(options.activeShotIndex)}`,
          use_prev_as_first: true,
          use_next_as_last: false,
        })
        if (relay.success && relay.data?.mode === 'keyframe') {
          firstFrame = relay.data.first_frame
          lastFrame = relay.data.last_frame
        }
      } catch (e) {
        console.warn('[生成] 获取帧中继首帧失败:', e)
      }
    }

    // 有锁过的一致性提示词就直接用，避免二次拼接把设定冲淡；
    // 但帧中继的首尾帧仍要保留，否则链式生成会断掉
    const basePrompt =
      shot.consistencyPrompt && shot.consistencyPrompt.trim()
        ? injectPropsContext(shot.consistencyPrompt, propList)
        : injectPromptContext(shot.prompt || '', characterList, scene, propList)

    // 故事记忆：这一集之前发生过什么，让模型别把人设演飞
    const memory = (options.getStoryMemory?.() || '').trim()
    const prompt = memory ? `【前情】${memory}\n【本镜】${basePrompt}` : basePrompt

    return {
      prompt,
      refImages: refImages.length ? refImages : undefined,
      firstFrame,
      lastFrame,
    }
  }

  /** 组装提交给后端的参数（字段名必须和后端一致：ref_images） */
  function buildParams(
    shot: T,
    prepared: { prompt: string; refImages?: string[]; firstFrame?: string; lastFrame?: string },
    cfg: GenerationSettings,
  ) {
    const rawExtras = (shot as any).modelParams
    const extras: Record<string, unknown> = {}
    if (rawExtras && typeof rawExtras === 'object') {
      for (const [key, value] of Object.entries(rawExtras)) {
        if (value === undefined || value === null || value === '') continue
        extras[key] = value
      }
    }
    const payload: Record<string, unknown> = {
      prompt: prepared.prompt,
      resolution: shot.resolution || cfg.defaultResolution,
      duration: shot.duration || cfg.defaultDuration,
      steps: shot.steps || cfg.defaultSteps,
      seed: typeof shot.seed === 'number' ? shot.seed : cfg.defaultSeed,
      mode: pickVideoMode(prepared),
      ref_images: prepared.refImages,
      first_frame: prepared.firstFrame,
      last_frame: prepared.lastFrame,
    }
    // 扩展参数（aspect_ratio / size / ratio / seconds 等）走后端明确支持的 extra_params，
    // 避免被 /generate 的请求模型当作未知顶层字段丢弃
    if (Object.keys(extras).length) payload.extra_params = extras
    return payload
  }

  function resolveModelId(cfg: GenerationSettings, shot?: T): string {
    const shotModel = shot ? String((shot as any).modelId || '').trim() : ''
    return shotModel || selectedModelId?.() || cfg.defaultModel || 'agnes-video-cloud'
  }

  /** 可灵走自己的接口，不进 generationService（否则会先被通用 /generate 拒一次） */
  async function generateWithKling(
    shot: T,
    index: number,
    prepared: { prompt: string; firstFrame?: string },
  ): Promise<void> {
    const apiKey = klingApiKey?.() || ''
    if (!apiKey) throw new Error('请先在顶部填写可灵 API Key')

    const extras = ((shot as any).modelParams && typeof (shot as any).modelParams === 'object')
      ? (shot as any).modelParams as Record<string, any>
      : {}
    const modeValue = String(extras.mode || 'std').toLowerCase() === 'pro' ? 'pro' : 'std'
    const arRaw = String(extras.aspect_ratio || '')
    const aspectRatio = ['16:9', '9:16', '1:1'].includes(arRaw)
      ? arRaw
      : ((String(shot.resolution || '').includes('9:16')) ? '9:16' : (String(shot.resolution || '').includes('1:1')) ? '1:1' : '16:9')
    const duration = Math.min(10, Math.max(5, Math.round(Number(shot.duration) || 5)))

    generatingMessage.value = '正在提交任务...'
    const genRes = await apiFetch(API_BASE_URL + '/kling/generate', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        api_key: apiKey,
        prompt: prepared.prompt,
        duration,
        aspect_ratio: aspectRatio,
        image_url: prepared.firstFrame || '',
        mode: modeValue,
      }),
    })
    const genJson = await genRes.json()
    if (!genJson.success) throw new Error(genJson.detail || genJson.error || '任务提交失败')

    generatingMessage.value = '正在生成，预计 60-120 秒...'
    const polled = await pollVideoJob(
      async () => {
        const res = await apiFetch(API_BASE_URL + '/kling/status/' + genJson.task_id)
        const json = await res.json()
        if (json.status === 'succeed' && json.video_url) return { url: json.video_url }
        if (json.status === 'failed') return { error: json.error || '视频生成失败' }
        return null
      },
      {
        intervalMs: interval,
        maxTries,
        onTick: (s) => (generatingMessage.value = `视频生成中… ${s}s`),
      },
    )
    if (!polled.url) throw new Error(polled.error || '视频生成超时')
    // 写入 taskId，批量生成据此判断该镜头确实已提交并成功出片
    updateShot(index, { status: 'success', progress: 100, outputUrl: polled.url, taskId: genJson.task_id, error: undefined })
    notify?.('生成成功，视频已就绪')
  }

  /** 先静帧、后开拍：没确认静帧（且没有链式上一镜可接）就不让开拍 */
  function stillGate(shot: T, index: number): string | null {
    if (!options.requireStill || !options.requireStill()) return null
    const s = shot as unknown as { stillUrl?: string; stillConfirmed?: boolean }
    const manualFirstFrame = (shot.firstFrame as string | undefined) || ''
    if (s.stillConfirmed && (s.stillUrl || manualFirstFrame)) return null
    if (manualFirstFrame.trim()) return null
    // 链式接力：上一镜已出片，可以拿尾帧当首帧
    if (frameRelayEnabled?.() && index > 0) {
      const prev = unrefOrCall(shots)[index - 1] as { status?: string } | undefined
      if (prev && (prev.status === 'success' || prev.status === 'completed')) return null
    }
    return `镜头 ${index + 1} 还没确认静帧：先点「出静帧」，看着满意再「确认这帧」，然后才开拍（图便宜视频贵）`
  }

  async function generateShot() {
    const shot = unrefOrCall(options.activeShot)
    const index = unrefOrCall(options.activeShotIndex)
    if (!shot) return


    if (!shot.prompt || !shot.prompt.trim()) {
      notify?.('先写镜头提示词再生成')
      return
    }

    const validation = validateGenerationParams({
      prompt: shot.prompt,
      resolution: shot.resolution,
      duration: shot.duration,
      steps: shot.steps,
    })
    if (!validation.valid) {
      notify?.('参数校验失败：\n' + validation.errors.join('\n'))
      return
    }
    if (validation.warnings.length > 0) {
      console.warn('[生成] 参数警告:', validation.warnings)
    }

    const blocked = stillGate(shot, index)
    if (blocked) {
      notify?.(blocked)
      return
    }

    const cfg = settings()
    isGenerating.value = true
    generatingMessage.value = '正在提交生成任务...'

    try {
      const prepared = await prepareParams(shot)
      const modelId = resolveModelId(cfg, shot)

      if (modelId === 'kling-v2-5-cloud') {
        await generateWithKling(shot, index, prepared)
        return
      }

      const task = generationService.createTask(modelId, buildParams(shot, prepared, cfg) as any)
      generatingMessage.value = '任务已提交，正在排队...'
      await generationService.submit(task.taskId)

      // 进度、结果都由页面里 watch(generationService.tasksRef) 同步到镜头
      updateShot(index, { status: 'generating', progress: 0, taskId: task.taskId, error: undefined })
      generatingMessage.value = '生成中，进度见任务中心…'
    } catch (error: any) {
      const errMsg = error?.response?.data?.detail || error?.message || '未知错误'
      updateShot(index, { status: 'error', error: errMsg })
      notify?.(`生成失败：${errMsg}`)
      console.error('[生成] 单镜生成失败:', error)
      generatingMessage.value = ''
    } finally {
      isGenerating.value = false
    }
  }

  /** 全部生成：逐镜串行提交，保证链式尾帧能拿到上一镜的结果 */
  async function generateAll(skipConfirm = false) {
    const pending = shots.value.filter((s) => s.status === 'idle' || s.status === 'error')
    if (pending.length === 0) {
      notify?.('没有待生成的镜头')
      return
    }
    if (pending.some((s) => !s.prompt || !s.prompt.trim())) {
      notify?.('存在未填写画面描述的镜头，请先填写')
      return
    }
    const ask = confirmBatch || ((n: number) => window.confirm(`确认要生成 ${n} 个镜头吗？`))

    // 先静帧、后开拍：批量里只要有一镜没确认，就整批拦下来，别花视频的钱试错
    const blockedShots: number[] = []
    shots.value.forEach((s: any, i: number) => {
      if (stillGate(s, i)) blockedShots.push(i + 1)
    })
    if (blockedShots.length > 0) {
      const shown = blockedShots.slice(0, 8).join('、')
      const more = blockedShots.length > 8 ? ' 等' : ''
      notify?.(`镜头 ${shown}${more} 还没确认静帧，先出静帧再批量开拍`)
      return
    }

    if (!skipConfirm && !ask(pending.length)) return

    const cfg = settings()
    if (pending.some((s) => resolveModelId(cfg, s) === 'kling-v2-5-cloud') && !klingApiKey?.()) {
      notify?.('请先在顶部填写可灵 API Key')
      return
    }

    isGenerating.value = true
    let ok = 0
    let fail = 0

    try {
      for (let i = 0; i < pending.length; i++) {
        const shot = pending[i]
        const index = shots.value.findIndex((s) => s.id === shot.id)
        if (index < 0) continue

        generatingMessage.value = `第 ${i + 1}/${pending.length} 镜：正在提交…`
        try {
          const prepared = await prepareParams(shot)
          const modelId = resolveModelId(cfg, shot)

          if (modelId === 'kling-v2-5-cloud') {
            await generateWithKling(shot, index, prepared)
            ok++
            continue
          }

          const task = generationService.createTask(modelId, buildParams(shot, prepared, cfg) as any)
          updateShot(index, { status: 'waiting', progress: 0, taskId: task.taskId, error: undefined })
          await generationService.submit(task.taskId)

          const done = await waitForTaskDone(
            (id) => generationService.getTask(id),
            task.taskId,
            shotTimeoutMs,
          )
          if (done?.status === 'success') {
            ok++
          } else {
            fail++
            const reason =
              done?.status === 'cancelled'
                ? '已取消'
                : done?.error || (done?.status === 'error' ? '生成失败' : '等待超时')
            updateShot(index, { status: 'error', error: reason })
          }
        } catch (error: any) {
          fail++
          const errMsg = error?.response?.data?.detail || error?.message || '未知错误'
          updateShot(index, { status: 'error', error: errMsg })
          console.error(`[生成] 第 ${i + 1} 镜失败:`, error)
        }

        generatingMessage.value = `已完成 ${ok} 镜，失败 ${fail} 镜（共 ${pending.length} 镜）`
      }

      notify?.(`整集生成结束：成功 ${ok} 镜${fail ? `，失败 ${fail} 镜` : ''}`)
    } finally {
      isGenerating.value = false
      generatingMessage.value = ''
    }
  }

  return { isGenerating, generatingMessage, generateShot, generateAll, prepareParams }
}
