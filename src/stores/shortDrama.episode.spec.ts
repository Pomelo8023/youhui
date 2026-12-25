import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'

/** 每个用例从干净存储开始，避免上一个用例的项目互相污染 */
async function freshStore() {
  localStorage.clear()
  vi.resetModules()
  setActivePinia(createPinia())
  const { useShortDramaStore } = await import('./shortDrama')
  return useShortDramaStore()
}

describe('分集与故事记忆', () => {
  beforeEach(() => {
    localStorage.clear()
  })

  it('老数据没有 episodes 时默认只有第 1 集', async () => {
    const store = await freshStore()
    expect(store.episodeCount).toBe(1)
    expect(store.currentEpisode).toBe(1)
    expect(store.getEpisodeMeta(1)?.summary).toBe('')
  })

  it('新增一集会切成当前集，并带上默认标题', async () => {
    const store = await freshStore()
    store.addEpisode()
    expect(store.episodeCount).toBe(2)
    expect(store.currentEpisode).toBe(2)
    expect(store.getEpisodeMeta(2)?.title).toBe('第 2 集')
  })

  it('新增镜头落在当前集，切回第 1 集时 activeShot 跳到本集第一镜', async () => {
    const store = await freshStore()
    const ep1ShotId = store.shots[0].id

    store.addEpisode()
    store.addShot()
    const added = store.shots[store.shots.length - 1]
    expect(added.episode).toBe(2)

    store.setCurrentEpisode(1)
    expect(store.activeShot?.id).toBe(ep1ShotId)
    expect(store.episodeShots.every((s) => (s.episode || 1) === 1)).toBe(true)
  })

  it('前情只取本集之前的梗概，空梗概不占位', async () => {
    const store = await freshStore()
    store.addEpisode()
    store.addEpisode() // 现在是第 3 集
    store.setEpisodeSummary(1, '林晚在便利店遇到旧同学。')
    store.setEpisodeSummary(2, '   ')

    expect(store.storyMemoryBefore(3)).toBe('第 1 集：林晚在便利店遇到旧同学。')
    expect(store.storyMemoryBefore(2)).toBe('第 1 集：林晚在便利店遇到旧同学。')
    expect(store.storyMemoryBefore(1)).toBe('')
  })

  it('第 3 集的前情按集号顺序拼接，并带集标题', async () => {
    const store = await freshStore()
    store.addEpisode()
    store.addEpisode()
    store.setEpisodeTitle(1, '便利店')
    store.setEpisodeSummary(1, 'A 事件')
    store.setEpisodeTitle(2, '码头')
    store.setEpisodeSummary(2, 'B 事件')

    expect(store.storyMemoryBefore(3).split('\n')).toEqual(['便利店：A 事件', '码头：B 事件'])
  })

  it('本集梗概会同步到 currentEpisodeSummary', async () => {
    const store = await freshStore()
    store.setEpisodeSummary(1, '开场戏')
    expect(store.currentEpisodeSummary).toBe('开场戏')
  })

  it('切集号会被夹在合法范围内', async () => {
    const store = await freshStore()
    store.setCurrentEpisode(9)
    expect(store.currentEpisode).toBe(1)
    store.setCurrentEpisode(0)
    expect(store.currentEpisode).toBe(1)
  })
})
