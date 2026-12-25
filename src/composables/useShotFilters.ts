/**
 * 分镜列表的筛选标签
 *
 * 从 ShortDrama.vue 抽出来：模板里只用到 currentFilter / filterTabs /
 * filteredShots / getFilterCount 四个绑定，逻辑独立且不依赖 store。
 */

import { computed, ref, type ComputedRef, type Ref } from 'vue'

export type ShotFilterId = 'all' | 'pending' | 'completed' | 'failed'

export interface FilterableShot {
  status?: string
}

export interface FilterTab {
  id: ShotFilterId
  label: string
}

export const SHOT_FILTER_TABS: readonly FilterTab[] = [
  { id: 'all', label: '全部' },
  { id: 'pending', label: '待生' },
  { id: 'completed', label: '完成' },
  { id: 'failed', label: '失败' },
]

/** 未出结果的状态都算「待生」：排队中、等待中、生成中 */
const PENDING_STATUSES: readonly string[] = ['idle', 'waiting', 'generating']

function matchesFilter(status: string | undefined, filterId: string): boolean {
  switch (filterId) {
    case 'all':
      return true
    case 'pending':
      return status !== undefined && PENDING_STATUSES.includes(status)
    case 'completed':
      return status === 'success'
    case 'failed':
      return status === 'error'
    default:
      return true
  }
}

export type ShotsSource<T> = Ref<readonly T[]> | ComputedRef<readonly T[]>

export function useShotFilters<T extends FilterableShot>(shots: ShotsSource<T>) {
  const currentFilter = ref<ShotFilterId>('all')
  const filterTabs = SHOT_FILTER_TABS

  /** 筛选后的镜头列表（带原始索引，模板里靠 originalIndex 定位到源数组） */
  const filteredShots = computed(() =>
    shots.value
      .map((shot, index) => ({ ...shot, originalIndex: index }))
      .filter((shot) => matchesFilter(shot.status, currentFilter.value))
  )

  function getFilterCount(filterId: string): number {
    if (filterId === 'all') return shots.value.length
    if (filterId === 'pending' || filterId === 'completed' || filterId === 'failed') {
      return shots.value.filter((s) => matchesFilter(s.status, filterId)).length
    }
    return 0
  }

  return { currentFilter, filterTabs, filteredShots, getFilterCount }
}