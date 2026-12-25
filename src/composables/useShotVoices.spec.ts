import { describe, expect, it, vi, beforeEach } from 'vitest'
import { ref } from 'vue'

const synth = vi.fn()
const synthBatch = vi.fn()
const voices = vi.fn()

vi.mock('../api/tts', () => ({
  tts: {
    synth: (...args: unknown[]) => synth(...args),
    synthBatch: (...args: unknown[]) => synthBatch(...args),
    voices: (...args: unknown[]) => voices(...args),
  },
}))

vi.mock('../lib/api-base', () => ({ API_BASE_URL: 'http://127.0.0.1:8000' }))

import { useShotVoices } from './useShotVoices'

function makeShot(over: Record<string, unknown> = {}) {
  return {
    id: 's1',
    index: 1,
    dialogue: '林晚：你好',
    characterIds: [],
    characterVoice: '',
    voiceStatus: 'idle',
    voiceUrl: undefined as string | undefined,
    ...over,
  }
}

function setup(shots: any[], characters: any[] = []) {
  const notices: string[] = []
  let saved = 0
  const api = useShotVoices({
    shots: ref(shots),
    projectId: () => 'proj_1',
    characters: () => characters,
    save: () => {
      saved++
    },
    notify: (m: string) => notices.push(m),
  })
  return { api, notices, savedCount: () => saved, shots }
}

beforeEach(() => {
  synth.mockReset()
  synthBatch.mockReset()
  voices.mockReset()
})

describe('useShotVoices', () => {
  it('没台词不配音，直接返回 false', async () => {
    const { api } = setup([makeShot({ dialogue: '   ' })])
    expect(await api.dubOneShot(makeShot({ dialogue: '' }) as any)).toBe(false)
    expect(synth).not.toHaveBeenCalled()
  })

  it('单镜配音成功后写 voiceUrl / 状态 / 实际音色', async () => {
    synth.mockResolvedValue({ url: '/data/tts/a.mp3' })
    const shot = makeShot({ characterIds: ['char_1'] })
    const { api } = setup([shot], [{ id: 'char_1', name: '林晚', gender: 'female', voiceId: 'female_soft' }])

    expect(await api.dubOneShot(shot as any)).toBe(true)
    expect(shot.voiceUrl).toBe('/data/tts/a.mp3')
    expect(shot.voiceStatus).toBe('success')
    expect(shot.characterVoice).toBe('female_soft')
    expect(synth.mock.calls[0][0]).toMatchObject({ voice_id: 'female_soft', out_name: 'proj_1_shot1.mp3' })
  })

  it('配音接口失败时标 error 而不是抛错', async () => {
    synth.mockRejectedValue(new Error('boom'))
    const shot = makeShot()
    const { api } = setup([shot])
    expect(await api.dubOneShot(shot as any)).toBe(false)
    expect(shot.voiceStatus).toBe('error')
  })

  it('一键配音跳过原生声镜头，并回填成功数', async () => {
    synthBatch.mockResolvedValue({ results: [{ index: 0, success: true, url: '/data/tts/b.mp3' }] })
    const a = makeShot({ id: 's1', index: 1 })
    const b = makeShot({ id: 's2', index: 2, useNativeAudio: true })
    const { api, notices, savedCount } = setup([a, b])

    await api.dubAllShots()
    expect(synthBatch).toHaveBeenCalledTimes(1)
    const items = synthBatch.mock.calls[0][0]
    expect(items).toHaveLength(1)
    expect(a.voiceUrl).toBe('/data/tts/b.mp3')
    expect(b.voiceStatus).toBe('idle')
    expect(savedCount()).toBe(1)
    expect(notices[0]).toContain('配音完成 1/1')
  })

  it('没有可配镜头时给提示，不发请求', async () => {
    const { api, notices } = setup([makeShot({ dialogue: '' })])
    await api.dubAllShots()
    expect(synthBatch).not.toHaveBeenCalled()
    expect(notices[0]).toContain('没有台词')
  })

  it('改音色后重配：没台词只提示，有台词走单镜配音', async () => {
    synth.mockResolvedValue({ url: '/data/tts/c.mp3' })
    const empty = makeShot({ id: 'e', dialogue: '' })
    const full = makeShot({ id: 'f' })
    const { api, notices, savedCount } = setup([empty, full])

    await api.redubShot({ id: 'e' })
    expect(notices).toContain('这镜没台词')

    await api.redubShot({ id: 'f' })
    expect(full.voiceUrl).toBe('/data/tts/c.mp3')
    expect(savedCount()).toBe(1)
  })

  it('loadVoiceNames 把预设音色换成中文名，接口挂了也不炸', async () => {
    voices.mockResolvedValue({ presets: [{ id: 'female_cold', name: '清冷女王音' }] })
    const { api } = setup([])
    await api.loadVoiceNames()
    expect(api.voiceNames.value.female_cold).toBe('清冷女王音')

    voices.mockRejectedValue(new Error('offline'))
    await api.loadVoiceNames()
    expect(api.voiceNames.value.female_cold).toBe('清冷女王音')
  })
})
