import { describe, expect, it, vi } from 'vitest'
import { ref } from 'vue'
import { useShotConsistency } from './useShotConsistency'

function shot(over: Record<string, unknown> = {}) {
  return {
    id: 's1',
    prompt: '林晚站在天台',
    characterIds: [],
    scene: '',
    sceneId: undefined as string | undefined,
    consistencyPrompt: undefined as string | undefined,
    refImages: undefined as string[] | undefined,
    ...over,
  }
}

function setup(shots: any[], opt: { chars?: any[]; scenes?: any[]; inject?: any } = {}) {
  const notices: string[] = []
  let saved = 0
  const inject = opt.inject || vi.fn().mockResolvedValue({ data: { prompt: 'P' } })
  const api = useShotConsistency({
    shots: ref(shots),
    characters: () => opt.chars || [],
    scenes: () => opt.scenes || [],
    save: () => {
      saved++
    },
    notify: (m: string) => notices.push(m),
    inject,
  })
  return { api, notices, inject, savedCount: () => saved }
}

describe('useShotConsistency', () => {
  it('没有镜头时只提示，不发请求', async () => {
    const { api, notices, inject } = setup([])
    await api.lockConsistency()
    expect(inject).not.toHaveBeenCalled()
    expect(notices[0]).toContain('先拆镜')
  })

  it('回填一致性提示词与公开参考图，并统计缺图镜头', async () => {
    const a = shot({ id: 'a' })
    const b = shot({ id: 'b' })
    const inject = vi
      .fn()
      .mockResolvedValueOnce({ data: { prompt: 'lock-A', ref_images: ['http://x/1.png'] } })
      .mockResolvedValueOnce({ data: { prompt: 'lock-B', warnings: [{ message: 'no ref' }] } })
    const { api, notices, savedCount } = setup([a, b], { inject })

    await api.lockConsistency()

    expect(a.consistencyPrompt).toBe('lock-A')
    expect(a.refImages).toEqual(['http://x/1.png'])
    expect(b.consistencyPrompt).toBe('lock-B')
    expect(api.lastLockResult.value).toEqual({ locked: 2, total: 2, warned: 1 })
    expect(notices[0]).toContain('已锁定 2/2')
    expect(notices[0]).toContain('缺公开参考图')
    expect(savedCount()).toBe(1)
  })

  it('场景优先按 sceneId 命中，老数据退回名字', async () => {
    const scenes = [
      { id: 'scene_a', name: '天台' },
      { id: 'scene_b', name: '咖啡馆' },
    ]
    const inject = vi.fn().mockResolvedValue({ data: { prompt: 'P' } })
    const byId = shot({ id: 'x', scene: '咖啡馆', sceneId: 'scene_a' })
    const byName = shot({ id: 'y', scene: '咖啡馆' })
    const { api } = setup([byId, byName], { scenes, inject })

    await api.lockConsistency()

    expect(inject.mock.calls[0][0].scene.name).toBe('天台')
    expect(inject.mock.calls[1][0].scene.name).toBe('咖啡馆')
  })

  it('角色按 characterIds 映射成后端字段，找不到的忽略', async () => {
    const chars = [{ id: 'char_1', name: '林晚', gender: 'female', voiceId: 'female_soft' }]
    const inject = vi.fn().mockResolvedValue({ data: { prompt: 'P' } })
    const { api } = setup([shot({ characterIds: ['char_1', 'ghost'] })], { chars, inject })

    await api.lockConsistency()

    const payload = inject.mock.calls[0][0]
    expect(payload.characters).toHaveLength(1)
    expect(payload.characters[0].name).toBe('林晚')
    expect(payload.backend).toBe('auto')
  })

  it('接口失败时提示，且不把 isLockingConsistency 卡住', async () => {
    const inject = vi.fn().mockRejectedValue(new Error('500'))
    const { api, notices } = setup([shot()], { inject })
    await api.lockConsistency()
    expect(notices[0]).toContain('锁一致性失败')
    expect(api.isLockingConsistency.value).toBe(false)
  })
})
