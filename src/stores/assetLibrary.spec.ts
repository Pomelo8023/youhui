import { beforeEach, describe, expect, it } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { useAssetLibraryStore } from './assetLibrary'

describe('assetLibrary 手机端素材字段', () => {
  beforeEach(() => {
    localStorage.clear()
    setActivePinia(createPinia())
  })

  it('新建角色保留外貌/服装变化与锁定音色', () => {
    const store = useAssetLibraryStore()
    const c = store.addCharacter({
      name: '林晚',
      appearance_changes: '第3集起留疤',
      clothing_changes: '第5集换战袍',
      voiceId: 'v_female_01',
      voiceName: '清冷女声',
      voiceType: '偏冷',
      threeViewImage: '/a.png',
      tags: ['主角'],
    } as any)
    const got = store.getCharacter(c.id) as any
    expect(got.appearance_changes).toBe('第3集起留疤')
    expect(got.clothing_changes).toBe('第5集换战袍')
    expect(got.voiceId).toBe('v_female_01')
    expect(got.voiceName).toBe('清冷女声')
    expect(got.threeViewImage).toBe('/a.png')
    expect(got.tags).toEqual(['主角'])
  })

  it('新建场景保留地点类型与多图', () => {
    const store = useAssetLibraryStore()
    const s = store.addScene({
      name: '便利店·夜',
      locationType: '室内',
      timeOfDay: '夜晚',
      weather: '雨天',
      conceptImage: '/cover.png',
      referenceImages: ['/r1.png', '/r2.png'],
    } as any) as any
    const got = store.getScene(s.id) as any
    expect(got.locationType).toBe('室内')
    expect(got.conceptImage).toBe('/cover.png')
    expect(got.referenceImages).toEqual(['/r1.png', '/r2.png'])
  })

  it('新建道具保留道具类型', () => {
    const store = useAssetLibraryStore()
    const p = store.addProp({ name: '旧怀表', category: '关键道具' } as any) as any
    const got = store.props.find((x: any) => x.id === p.id) as any
    expect(got.category).toBe('关键道具')
    expect(got.propType).toBe('关键道具')
  })
})