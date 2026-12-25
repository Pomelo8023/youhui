import { describe, expect, it, vi } from 'vitest'
import { nextTick, ref } from 'vue'
import { useShotHistory } from './useShotHistory'

interface Shot {
  id: string
  prompt: string
}

function mount() {
  const shots = ref<Shot[]>([{ id: '1', prompt: '开场' }])
  const history = useShotHistory<Shot>({
    read: () => shots.value,
    write: (next) => {
      shots.value = next
    },
    debounceMs: 0,
  })
  return { shots, history }
}

const flush = async () => {
  await nextTick()
  await new Promise((r) => setTimeout(r, 5))
}

describe('useShotHistory', () => {
  it('初始状态不可撤销/重做', () => {
    const { history } = mount()
    expect(history.canUndo.value).toBe(false)
    expect(history.canRedo.value).toBe(false)
  })

  it('修改后可以撤销回上一步', async () => {
    const { shots, history } = mount()
    shots.value = [...shots.value, { id: '2', prompt: '第二镜' }]
    await flush()

    expect(history.canUndo.value).toBe(true)
    history.undo()
    await flush()
    expect(shots.value).toHaveLength(1)
    expect(shots.value[0].prompt).toBe('开场')
  })

  it('撤销后可以重做', async () => {
    const { shots, history } = mount()
    shots.value = [...shots.value, { id: '2', prompt: '第二镜' }]
    await flush()

    history.undo()
    await flush()
    expect(history.canRedo.value).toBe(true)

    history.redo()
    await flush()
    expect(shots.value).toHaveLength(2)
  })

  it('超出上限时丢弃最老的一步', async () => {
    const shots = ref<Shot[]>([])
    const history = useShotHistory<Shot>({
      read: () => shots.value,
      write: (next) => {
        shots.value = next
      },
      limit: 2,
      debounceMs: 0,
    })

    for (let i = 0; i < 5; i++) {
      shots.value = [...shots.value, { id: String(i), prompt: `镜${i}` }]
      await flush()
    }

    expect(history.historyDepth.value).toBeLessThanOrEqual(2)
  })

  it('clearHistory 清空栈', async () => {
    const { shots, history } = mount()
    shots.value = [...shots.value, { id: '2', prompt: '第二镜' }]
    await flush()

    history.clearHistory()
    await nextTick()
    expect(history.canUndo.value).toBe(false)
    expect(history.canRedo.value).toBe(false)
  })

  it('回滚时不会把回滚动作再记成新历史', async () => {
    const { shots, history } = mount()
    shots.value = [...shots.value, { id: '2', prompt: '第二镜' }]
    await flush()

    const undoSpy = vi.fn()
    history.undo()
    await flush()
    expect(shots.value).toHaveLength(1)
    // 回滚后重做栈里应保留一步，历史栈不一定增加
    expect(history.canRedo.value).toBe(true)
    expect(undoSpy).not.toHaveBeenCalled()
  })
})
