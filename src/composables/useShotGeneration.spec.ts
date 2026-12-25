import { describe, expect, it, vi, beforeEach } from 'vitest'
import { ref } from 'vue'

type MockTask = { taskId: string; status: string; error?: string }

const tasks = new Map<string, MockTask>()
let seq = 0

const createTask = vi.fn((modelId: string, params: unknown) => {
  const taskId = `task_${++seq}`
  const task: MockTask = { taskId, status: 'idle' }
  tasks.set(taskId, task)
  void modelId
  void params
  return task
})
const submit = vi.fn(async (taskId: string) => {
  const t = tasks.get(taskId)
  if (t) t.status = 'generating'
})
const getTask = vi.fn((taskId: string) => tasks.get(taskId))

vi.mock('../services/generationService', () => ({
  getGenerationService: () => ({
    createTask: (...a: any[]) => createTask(...(a as [string, unknown])),
    submit: (...a: any[]) => submit(...(a as [string])),
    getTask: (...a: any[]) => getTask(...(a as [string])),
  }),
}))

const apiFetch = vi.fn()
vi.mock('../lib/api-base', () => ({
  API_BASE_URL: 'http://127.0.0.1:8000',
  apiFetch: (...a: unknown[]) => apiFetch(...a),
}))

const getKeyframeParams = vi.fn()
vi.mock('../api/scriptIntel', () => ({
  scriptIntel: { getKeyframeParams: (...a: unknown[]) => getKeyframeParams(...a) },
}))

import { useShotGeneration } from './useShotGeneration'

function shot(over: Record<string, unknown> = {}) {
  return {
    id: 's1',
    index: 0,
    prompt: '林晚站在天台',
    status: 'idle',
    characterIds: [] as string[],
    outputUrl: undefined as string | undefined,
    error: undefined as string | undefined,
    ...over,
  }
}

function setup(shots: any[], opt: Record<string, any> = {}) {
  const notices: string[] = []
  const updates: { index: number; patch: Record<string, unknown> }[] = []
  const activeIndex = ref(0)
  const api = useShotGeneration({
    shots: ref(shots),
    activeShot: () => shots[activeIndex.value],
    activeShotIndex: activeIndex,
    getCharacter: (id: string) => opt.characters?.[id],
    getScene: (id: string) => opt.scenes?.[id],
    getProp: (id: string) => opt.props?.[id],
    settings: () => ({ defaultResolution: '768', defaultDuration: 5, defaultSteps: 12, defaultSeed: -1 }),
    selectedModelId: () => opt.model,
    klingApiKey: () => opt.klingKey || '',
    frameRelayEnabled: () => !!opt.frameRelay,
    requireStill: () => !!opt.requireStill,
    getStoryMemory: opt.storyMemory ? () => opt.storyMemory : undefined,
    updateShot: (index: number, patch: Record<string, unknown>) => {
      updates.push({ index, patch })
      Object.assign(shots[index] || {}, patch)
    },
    notify: (m: string) => notices.push(m),
    confirmBatch: () => opt.confirm ?? true,
    pollIntervalMs: 1,
    pollMaxTries: 3,
    shotTimeoutMs: 10,
  })
  return { api, notices, updates, activeIndex, shots }
}

beforeEach(() => {
  tasks.clear()
  seq = 0
  createTask.mockClear()
  submit.mockClear()
  getTask.mockClear()
  apiFetch.mockReset()
  getKeyframeParams.mockReset()
  getKeyframeParams.mockResolvedValue({ success: false })
})

describe('useShotGeneration', () => {
  it('没提示词直接提示，不建任务', async () => {
    const { api, notices } = setup([shot({ prompt: '  ' })])
    await api.generateShot()
    expect(createTask).not.toHaveBeenCalled()
    expect(notices[0]).toBe('先写镜头提示词再生成')
  })

  it('前情提要会以【前情】前缀拼到本镜提示词前面', async () => {
    const { api } = setup([shot({ prompt: '林晚推开便利店的门' })], {
      storyMemory: '第 1 集：林晚得知父亲欠债。',
    })

    await api.generateShot()

    const [, params] = createTask.mock.calls[0] as unknown as [string, any]
    expect(params.prompt).toContain('【前情】第 1 集：林晚得知父亲欠债。')
    expect(params.prompt).toContain('【本镜】林晚推开便利店的门')
    expect(params.prompt.indexOf('【前情】')).toBeLessThan(params.prompt.indexOf('【本镜】'))
  })

  it('没有前情时不加前缀，提示词保持原样', async () => {
    const { api } = setup([shot({ prompt: '林晚推开便利店的门' })])

    await api.generateShot()

    const [, params] = createTask.mock.calls[0] as unknown as [string, any]
    expect(params.prompt).toBe('林晚推开便利店的门')
    expect(params.prompt).not.toContain('【前情】')
  })

  it('有锁过的一致性提示词时，前情仍然拼在最前面', async () => {
    const { api } = setup(
      [shot({ prompt: '原提示词', consistencyPrompt: '林晚，黑色齐肩发，冷色路灯' })],
      { storyMemory: '第 1 集：便利店相遇。' },
    )

    await api.generateShot()

    const [, params] = createTask.mock.calls[0] as unknown as [string, any]
    expect(params.prompt).toBe('【前情】第 1 集：便利店相遇。\n【本镜】林晚，黑色齐肩发，冷色路灯')
  })

  it('把角色和场景拼进提示词，并用后端认识的 ref_images 带上参考图', async () => {
    const s = shot({ characterIds: ['char_1'], scene: 'scene_1' })
    const { api } = setup([s], {
      characters: {
        char_1: { name: '林晚', appearance: '黑色齐肩发', referenceImages: ['/a.png', '/a.png'] },
      },
      scenes: { scene_1: { name: '天台', lighting: '冷月光' } },
    })

    await api.generateShot()

    const [modelId, params] = createTask.mock.calls[0] as unknown as [string, any]
    expect(modelId).toBe('agnes-video-cloud')
    expect(params.prompt).toContain('场景：天台')
    expect(params.prompt).toContain('冷月光')
    expect(params.prompt).toContain('出场角色：林晚')
    expect(params.resolution).toBe('768')
    expect(params.ref_images).toEqual(['/a.png'])
    expect(params.refImages).toBeUndefined()
    // 有参考图时给 Agnes 的是它认识的 reference，而不是内部档位 T2VA
    expect(params.mode).toBe('reference')
  })

  it('绑定的道具会带进提示词与参考图，且不会超过 5 张上限', async () => {
    const s = shot({ characterIds: ['char_1'], propIds: ['prop_1'] })
    const { api } = setup([s], {
      characters: {
        char_1: { name: '林晚', appearance: '黑色齐肩发', referenceImages: ['/a1.png', '/a2.png'] },
      },
      props: {
        prop_1: {
          name: '旧怀表',
          appearance: '黄铜外壳',
          description: '表盖有划痕',
          referenceImages: ['/p1.png', '/p2.png', '/p3.png'],
        },
      },
    })

    await api.generateShot()

    const [, params] = createTask.mock.calls[0] as unknown as [string, any]
    expect(params.prompt).toContain('道具：旧怀表；黄铜外壳，表盖有划痕')
    expect(params.prompt).toContain('出场角色：林晚')
    expect(params.prompt.indexOf('出场角色：')).toBeLessThan(params.prompt.indexOf('道具：'))
    expect(params.ref_images).toEqual(['/p1.png', '/p2.png', '/a1.png', '/a2.png'])
  })

  it('锁定过的一致性提示词仍会补上道具描述', async () => {
    const s = shot({ consistencyPrompt: '七层锁定的提示词', propIds: ['prop_1'] })
    const { api } = setup([s], {
      props: { prop_1: { name: '旧怀表', appearance: '黄铜外壳' } },
    })

    await api.generateShot()

    const [, params] = createTask.mock.calls[0] as unknown as [string, any]
    expect(params.prompt).toContain('道具：旧怀表；黄铜外壳')
    expect(params.prompt).toContain('七层锁定的提示词')
  })

  it('提交成功后只把 taskId 写回镜头，状态交给任务中心轮询', async () => {
    const s = shot()
    const { api, updates } = setup([s])

    await api.generateShot()

    expect(submit).toHaveBeenCalledTimes(1)
    expect(createTask.mock.calls[0][0]).toBe('agnes-video-cloud')
    expect(updates.some((u) => u.patch.status === 'generating' && u.patch.taskId)).toBe(true)
    expect(api.isGenerating.value).toBe(false)
  })

  it('提交失败时把错误写回镜头，不再让镜头卡在生成中', async () => {
    submit.mockRejectedValueOnce(new Error('ComfyUI 未就绪'))
    const s = shot()
    const { api, notices } = setup([s])

    await api.generateShot()

    expect(s.status).toBe('error')
    expect(String(s.error)).toContain('ComfyUI 未就绪')
    expect(notices[0]).toContain('生成失败')
    expect(api.isGenerating.value).toBe(false)
  })

  it('已有一致性提示词时优先用它，不再二次拼接', async () => {
    const s = shot({ consistencyPrompt: '七层锁定的提示词', characterIds: ['char_1'] })
    const { api } = setup([s], { characters: { char_1: { name: '林晚' } } })

    await api.generateShot()

    expect((createTask.mock.calls[0][1] as any).prompt).toBe('七层锁定的提示词')
  })

  it('有一致性提示词时仍保留帧中继首尾帧，并切到 keyframe 模式', async () => {
    getKeyframeParams.mockResolvedValue({ success: true, data: { mode: 'keyframe', first_frame: '/f.png', last_frame: '/l.png' } })
    const { api } = setup([shot({ consistencyPrompt: '锁定提示词' })], { frameRelay: true })

    await api.generateShot()

    const params = createTask.mock.calls[0][1] as any
    expect(params.prompt).toBe('锁定提示词')
    expect(params.first_frame).toBe('/f.png')
    expect(params.mode).toBe('keyframe')
  })

  it('开帧中继时把上一镜尾帧作为首帧传给模型', async () => {
    getKeyframeParams.mockResolvedValue({ success: true, data: { mode: 'keyframe', first_frame: '/f.png', last_frame: '/l.png' } })
    const { api } = setup([shot()], { frameRelay: true })

    await api.generateShot()

    const params = createTask.mock.calls[0][1] as any
    expect(params.first_frame).toBe('/f.png')
    expect(params.last_frame).toBe('/l.png')
  })

  it('可灵没填 key 时给出明确提示', async () => {
    const { api, notices } = setup([shot()], { model: 'kling-v2-5-cloud' })
    await api.generateShot()
    expect(notices[0]).toContain('请先在顶部填写可灵 API Key')
    expect(createTask).not.toHaveBeenCalled()
  })

  it('可灵轮询成功后写回视频地址', async () => {
    apiFetch
      .mockResolvedValueOnce({ json: async () => ({ success: true, task_id: 'k1' }) })
      .mockResolvedValueOnce({ json: async () => ({ status: 'succeed', video_url: '/k.mp4' }) })
    const s = shot()
    const { api } = setup([s], { model: 'kling-v2-5-cloud', klingKey: 'sk-1' })

    await api.generateShot()

    expect(s.outputUrl).toBe('/k.mp4')
    expect(s.status).toBe('success')
  })

  it('可灵提交时不走通用 generationService，避免先被 /generate 拒掉', async () => {
    apiFetch
      .mockResolvedValueOnce({ json: async () => ({ success: true, task_id: 'k1' }) })
      .mockResolvedValueOnce({ json: async () => ({ status: 'succeed', video_url: '/k.mp4' }) })
    const { api } = setup([shot()], { model: 'kling-v2-5-cloud', klingKey: 'sk-1' })
    await api.generateShot()
    expect(createTask).not.toHaveBeenCalled()
    expect(submit).not.toHaveBeenCalled()
  })

  it('批量生成跳过已完成镜头，没有待生成时给提示', async () => {
    const { api, notices } = setup([shot({ status: 'success' })])
    await api.generateAll(true)
    expect(createTask).not.toHaveBeenCalled()
    expect(notices[0]).toContain('没有待生成的镜头')
  })

  it('批量生成逐镜提交，拿到结果后继续下一镜', async () => {
    const a = shot({ id: 'a' })
    const b = shot({ id: 'b' })
    // 每镜提交后立刻视为完成
    submit.mockImplementation(async (taskId: string) => {
      const t = tasks.get(taskId)
      if (t) t.status = 'success'
    })
    const { api, notices } = setup([a, b])

    await api.generateAll(true)

    expect(createTask).toHaveBeenCalledTimes(2)
    expect(submit).toHaveBeenCalledTimes(2)
    expect(notices[notices.length - 1]).toContain('成功 2 镜')
    expect(api.generatingMessage.value).toBe('')
  })

  it('批量生成按镜头顺序，保证链式帧能拿到上一镜结果', async () => {
    const a = shot({ id: 'a' })
    const b = shot({ id: 'b' })
    const order: string[] = []
    getKeyframeParams.mockImplementation(async () => {
      order.push('prepare')
      return { success: false }
    })
    submit.mockImplementation(async (taskId: string) => {
      order.push('submit:' + taskId)
      const t = tasks.get(taskId)
      if (t) t.status = 'success'
    })
    const { api } = setup([a, b], { frameRelay: true })

    await api.generateAll(true)

    expect(order).toEqual(['prepare', 'submit:task_1', 'prepare', 'submit:task_2'])
  })

  it('批量生成遇到空提示词直接拦下', async () => {
    const { api, notices } = setup([shot({ prompt: '' })])
    await api.generateAll(true)
    expect(createTask).not.toHaveBeenCalled()
    expect(notices[0]).toContain('未填写画面描述')
  })

  describe('先静帧、后开拍', () => {
    it('没确认静帧就不允许开拍', async () => {
      const { api, notices } = setup([shot({ prompt: '林晚回头' })], { requireStill: true })
      await api.generateShot()
      expect(createTask).not.toHaveBeenCalled()
      expect(notices[0]).toContain('还没确认静帧')
    })

    it('确认静帧后开拍，并把静帧当首帧传下去', async () => {
      const s = shot({
        prompt: '林晚回头',
        stillUrl: '/data/stills/a.png',
        stillRemoteUrl: 'https://cdn.example.com/a.png',
        stillConfirmed: true,
      })
      const { api } = setup([s], { requireStill: true })
      await api.generateShot()

      const params = createTask.mock.calls[0][1] as any
      // 云端模型只能吃公网地址
      expect(params.first_frame).toBe('https://cdn.example.com/a.png')
      expect(params.mode).toBe('keyframe')
    })

    it('只出了静帧但没确认，同样不许开拍', async () => {
      const { api, notices } = setup(
        [shot({ stillUrl: '/data/stills/a.png', stillConfirmed: false })],
        { requireStill: true },
      )
      await api.generateShot()
      expect(createTask).not.toHaveBeenCalled()
      expect(notices[0]).toContain('还没确认静帧')
    })

    it('批量里有一镜没确认，整批拦下', async () => {
      const ok = shot({ id: 'a', stillUrl: '/data/stills/a.png', stillConfirmed: true })
      const bad = shot({ id: 'b', stillUrl: '', stillConfirmed: false })
      const { api, notices } = setup([ok, bad], { requireStill: true })
      await api.generateAll(true)
      expect(createTask).not.toHaveBeenCalled()
      expect(notices[0]).toContain('镜头 2')
    })
  })
})



