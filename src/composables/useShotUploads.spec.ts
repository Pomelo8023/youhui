import { describe, expect, it, vi } from 'vitest'
import { ref } from 'vue'
import { useShotUploads } from './useShotUploads'

const file = new File(['x'], 'a.png', { type: 'image/png' })

function eventWith(value: string | null = 'C:\\fakepath\\a.png') {
  return { target: { files: value ? [file] : [], value } } as unknown as Event
}

function setup(over: Record<string, any> = {}) {
  const shot: any = ref({ refImages: [], firstFrame: '', mode: 'T2VA', ...over })
  const saved = vi.fn()
  const updated = vi.fn()
  const notify = vi.fn()
  const error = vi.fn()
  const api = useShotUploads({
    activeShot: shot,
    activeShotIndex: ref(2),
    updateShot: updated,
    save: saved,
    notify,
    error,
    compress: async () => 'data:image/jpeg;base64,AAA',
  })
  return { api, shot, saved, updated, notify, error }
}

describe('useShotUploads', () => {
  it('参考图追加并保存', async () => {
    const { api, shot, saved } = setup()
    await api.handleImageUpload(eventWith(), 'refImages')
    expect(shot.value.refImages).toEqual(['data:image/jpeg;base64,AAA'])
    expect(saved).toHaveBeenCalled()
  })

  it('参考图最多 5 张', async () => {
    const { api, shot } = setup({ refImages: ['1', '2', '3', '4', '5'] })
    await api.handleImageUpload(eventWith(), 'refImages')
    expect(shot.value.refImages).toHaveLength(5)
  })

  it('上传首帧时同步静帧字段，并把 T2VA 切成 I2VA', async () => {
    const { api, shot, updated, notify } = setup()
    await api.handleImageUpload(eventWith(), 'firstFrame')
    expect(shot.value.firstFrame).toBe('data:image/jpeg;base64,AAA')
    expect(shot.value.mode).toBe('I2VA')
    expect(updated).toHaveBeenCalledWith(2, {
      stillUrl: 'data:image/jpeg;base64,AAA',
      stillRemoteUrl: '',
      stillConfirmed: false,
    })
    expect(notify).toHaveBeenCalled()
  })

  it('压缩失败时提示并清空 input', async () => {
    const shot: any = ref({ refImages: [] })
    const error = vi.fn()
    const api = useShotUploads({
      activeShot: shot,
      activeShotIndex: ref(0),
      updateShot: vi.fn(),
      save: vi.fn(),
      error,
      compress: async () => {
        throw new Error('bad image')
      },
    })
    const ev = eventWith()
    await api.handleImageUpload(ev, 'refImages')
    expect(error).toHaveBeenCalledWith('这张图读不出来', '换个格式（jpg/png）再试')
    expect((ev.target as any).value).toBe('')
    expect(shot.value.refImages).toEqual([])
  })

  it('没有选中镜头时不抛异常', async () => {
    const api = useShotUploads({
      activeShot: ref(null),
      activeShotIndex: ref(-1),
      updateShot: vi.fn(),
      save: vi.fn(),
      compress: async () => 'data:x',
    })
    await expect(api.handleImageUpload(eventWith(), 'refImages')).resolves.toBeUndefined()
  })

  it('删除指定参考图', () => {
    const { api, shot, saved } = setup({ refImages: ['a', 'b', 'c'] })
    api.removeRefImage(1)
    expect(shot.value.refImages).toEqual(['a', 'c'])
    expect(saved).toHaveBeenCalled()
  })
})
