import { describe, expect, it } from 'vitest'
import { ref } from 'vue'
import { SHOT_FILTER_TABS, useShotFilters } from './useShotFilters'

function setup(statuses: Array<string | undefined>) {
  const shots = ref(statuses.map((status, i) => ({ id: `s${i}`, status })))
  return { shots, ...useShotFilters(shots) }
}

describe('useShotFilters', () => {
  it('默认「全部」：全量返回并附带原始索引', () => {
    const { filteredShots, currentFilter } = setup(['idle', 'success', 'error'])
    expect(currentFilter.value).toBe('all')
    expect(filteredShots.value.map((s) => s.originalIndex)).toEqual([0, 1, 2])
    expect(filteredShots.value[1].id).toBe('s1')
  })

  it('待生包含 idle / waiting / generating', () => {
    const { currentFilter, filteredShots } = setup(['idle', 'waiting', 'generating', 'success', 'error'])
    currentFilter.value = 'pending'
    expect(filteredShots.value.map((s) => s.originalIndex)).toEqual([0, 1, 2])
  })

  it('完成只匹配 success，失败只匹配 error', () => {
    const { currentFilter, filteredShots } = setup(['idle', 'success', 'error', 'success'])
    currentFilter.value = 'completed'
    expect(filteredShots.value.map((s) => s.originalIndex)).toEqual([1, 3])
    currentFilter.value = 'failed'
    expect(filteredShots.value.map((s) => s.originalIndex)).toEqual([2])
  })

  it('筛选后仍保留原始索引，改动筛选条件会响应式更新', () => {
    const { currentFilter, filteredShots } = setup(['success', 'idle'])
    currentFilter.value = 'pending'
    expect(filteredShots.value).toHaveLength(1)
    expect(filteredShots.value[0].originalIndex).toBe(1)
    currentFilter.value = 'all'
    expect(filteredShots.value).toHaveLength(2)
  })

  it('列表增删后 filteredShots 跟随', () => {
    const { shots, currentFilter, filteredShots } = setup(['idle'])
    currentFilter.value = 'completed'
    expect(filteredShots.value).toHaveLength(0)
    shots.value = [{ id: 'n1', status: 'success' }]
    expect(filteredShots.value.map((s) => s.id)).toEqual(['n1'])
  })

  it('getFilterCount 统计各标签数量', () => {
    const { getFilterCount } = setup(['idle', 'waiting', 'generating', 'success', 'success', 'error', undefined])
    expect(getFilterCount('all')).toBe(7)
    expect(getFilterCount('pending')).toBe(3)
    expect(getFilterCount('completed')).toBe(2)
    expect(getFilterCount('failed')).toBe(1)
    expect(getFilterCount('unknown')).toBe(0)
  })

  it('未知筛选值按「全部」处理（与拆分前一致）', () => {
    const { currentFilter, filteredShots } = setup(['idle', 'success'])
    ;(currentFilter as any).value = 'whatever'
    expect(filteredShots.value).toHaveLength(2)
  })

  it('导出的标签列表保持原有四项与顺序', () => {
    expect(SHOT_FILTER_TABS.map((t) => t.id)).toEqual(['all', 'pending', 'completed', 'failed'])
    expect(SHOT_FILTER_TABS.map((t) => t.label)).toEqual(['全部', '待生', '完成', '失败'])
  })
})