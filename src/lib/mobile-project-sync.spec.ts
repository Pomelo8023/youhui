import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { getMobileProjectId, isServerProjectId, saveMobileProjectSnapshot } from './mobile-project-sync'
import { useShortDramaStore } from '../stores/shortDrama'

describe('mobile-project-sync 项目 ID 兜底', () => {
  beforeEach(() => {
    localStorage.clear()
    setActivePinia(createPinia())
    vi.restoreAllMocks()
  })

  it('识别服务端项目 ID 与本地占位 ID', () => {
    expect(isServerProjectId('proj_abc123')).toBe(true)
    expect(isServerProjectId('project_1798109780000')).toBe(false)
    expect(isServerProjectId('')).toBe(false)
  })

  it('优先使用当前服务端项目 ID', () => {
    const store = useShortDramaStore()
    store.updateProject({ id: 'proj_abc123' })
    localStorage.setItem('youhui_mobile_last_project', 'proj_other')
    expect(getMobileProjectId()).toBe('proj_abc123')
  })

  it('删除当前项目后留下本地占位 ID 时回退到上一个可用服务端项目', () => {
    const store = useShortDramaStore()
    store.updateProject({ id: 'project_1798109780000' })
    localStorage.setItem('youhui_mobile_last_project', 'proj_next')
    expect(getMobileProjectId()).toBe('proj_next')
  })

  it('没有服务端项目时返回空字符串，不用占位 ID 保存快照', async () => {
    const store = useShortDramaStore()
    store.updateProject({ id: 'project_1798109780000' })
    const fetchSpy = vi.spyOn(globalThis, 'fetch')
    expect(getMobileProjectId()).toBe('')
    await expect(saveMobileProjectSnapshot('project_1798109780000')).resolves.toBe(false)
    expect(fetchSpy).not.toHaveBeenCalled()
  })
})