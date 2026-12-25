import { beforeEach, describe, expect, it } from 'vitest'
import { useGenerationHistory, formatRelativeTime } from './useGenerationHistory'

const item = (over: Partial<Parameters<ReturnType<typeof useGenerationHistory>['add']>[0]> = {}) => ({
  type: 'shot',
  title: '镜头 1',
  prompt: '雨夜街头',
  outputUrl: '/output/a.mp4',
  outputPath: 'output/a.mp4',
  ...over,
})

describe('useGenerationHistory', () => {
  beforeEach(() => {
    localStorage.clear()
  })

  it('新增记录会写到最前面', () => {
    const h = useGenerationHistory('test_history')
    h.add(item({ title: '第一条' }))
    h.add(item({ title: '第二条' }))
    expect(h.items.value[0].title).toBe('第二条')
    expect(h.items.value).toHaveLength(2)
  })

  it('写入后能从 localStorage 读回', () => {
    const a = useGenerationHistory('test_history')
    a.add(item())
    const b = useGenerationHistory('test_history')
    expect(b.items.value).toHaveLength(1)
    expect(b.items.value[0].prompt).toBe('雨夜街头')
  })

  it('按类型筛选', () => {
    const h = useGenerationHistory('test_history')
    h.add(item({ type: 'shot' }))
    h.add(item({ type: 'video' }))
    h.filter.value = 'video'
    expect(h.filtered.value).toHaveLength(1)
    expect(h.filtered.value[0].type).toBe('video')
  })

  it('最多保留 100 条', () => {
    const h = useGenerationHistory('test_history')
    for (let i = 0; i < 105; i++) h.add(item({ title: String(i) }))
    expect(h.items.value).toHaveLength(100)
    expect(h.items.value[0].title).toBe('104')
  })

  it('坏数据不会让页面崩', () => {
    localStorage.setItem('test_history', '{not json')
    const h = useGenerationHistory('test_history')
    expect(h.items.value).toEqual([])
  })

  it('删除会进回收站，可恢复，永久删除才消失', () => {
    const h = useGenerationHistory('test_history')
    const a = h.add(item({ title: '可恢复' }))
    h.remove(a.id)
    expect(h.items.value).toHaveLength(0)
    expect(h.trash.value).toHaveLength(1)
    h.restore(a.id)
    expect(h.items.value).toHaveLength(1)
    expect(h.trash.value).toHaveLength(0)
    h.remove(a.id)
    h.purge(a.id)
    expect(h.trash.value).toHaveLength(0)
  })

  it('收藏与搜索过滤', () => {
    const h = useGenerationHistory('test_history')
    const a = h.add(item({ title: '雨夜街头', prompt: '霓虹灯' }))
    h.add(item({ title: '晴天', prompt: '公园' }))
    h.toggleFavorite(a.id)
    h.favoriteOnly.value = true
    expect(h.filtered.value.map((x) => x.id)).toEqual([a.id])
    h.favoriteOnly.value = false
    h.searchQuery.value = '公园'
    expect(h.filtered.value).toHaveLength(1)
    expect(h.filtered.value[0].title).toBe('晴天')
  })

  it('复用快照字段并保留失败原因', () => {
    const h = useGenerationHistory('test_history')
    const a = h.add(item({
      status: 'error',
      error: '显存不足',
      modelId: 'minimax-h3-local',
      seed: 42,
      shotSnapshot: { prompt: '雨夜', resolution: '720p', duration: 5, steps: 8, seed: 42 },
    }))
    expect(a.status).toBe('error')
    expect(a.error).toBe('显存不足')
    expect(a.shotSnapshot?.resolution).toBe('720p')
    expect(a.seed).toBe(42)
  })

  it('兼容旧版数组结构', () => {
    localStorage.setItem('test_history', JSON.stringify([item({ title: '旧记录' })]))
    const h = useGenerationHistory('test_history')
    expect(h.items.value[0].title).toBe('旧记录')
    expect(h.trash.value).toEqual([])
  })
})

describe('formatRelativeTime', () => {
  it('一分钟内显示刚刚', () => {
    expect(formatRelativeTime(Date.now())).toBe('刚刚')
  })

  it('分钟与小时', () => {
    expect(formatRelativeTime(Date.now() - 5 * 60_000)).toBe('5 分钟前')
    expect(formatRelativeTime(Date.now() - 3 * 3_600_000)).toBe('3 小时前')
  })

  it('超过一周显示日期', () => {
    const old = new Date(2026, 0, 5, 9, 7).getTime()
    expect(formatRelativeTime(old)).toBe('1/5 9:07')
  })
})
