import { describe, expect, it } from 'vitest'
import {
  describeCharacter,
  describeScene,
  describeProp,
  injectPromptContext,
  injectPropsContext,
  collectCharacterRefImages,
  collectPropRefImages,
} from './promptInject'

describe('promptInject', () => {
  it('角色描述包含名字与外形', () => {
    expect(describeCharacter({ name: '林晚', appearance: '黑色齐肩发' })).toBe('林晚；黑色齐肩发')
  })

  it('场景描述包含环境与光照', () => {
    const line = describeScene({ name: '天台', environment: '水泥地', lighting: '冷月光' })
    expect(line).toContain('天台')
    expect(line).toContain('环境：水泥地')
    expect(line).toContain('光照：冷月光')
  })

  it('场景在角色之前，原提示词放最后', () => {
    const out = injectPromptContext('她转身离开', [{ name: '林晚' }], { name: '天台' })
    expect(out.indexOf('场景：')).toBeLessThan(out.indexOf('出场角色：'))
    expect(out.indexOf('出场角色：')).toBeLessThan(out.indexOf('她转身离开'))
    expect(out.endsWith('她转身离开')).toBe(true)
  })

  it('没有角色和场景时原样返回', () => {
    expect(injectPromptContext('空镜')).toBe('空镜')
  })

  it('参考图去重且最多 5 张', () => {
    const images = collectCharacterRefImages([
      { referenceImages: ['/a.png', '/a.png', '/b.png'] },
      { referenceImages: ['/c.png', '/d.png'], avatar: '/e.png', imageUrl: '/f.png' },
    ])
    expect(images).toEqual(['/a.png', '/b.png', '/c.png', '/d.png', '/f.png'])
  })

  it('老字段 imagePath / referenceImage 也能收集到', () => {
    const images = collectCharacterRefImages([{ imagePath: '/old.png', referenceImage: '/ref.png' }])
    expect(images).toEqual(['/ref.png', '/old.png'])
  })

  it('道具描述包含名字、外观与说明', () => {
    expect(describeProp({ name: '旧怀表', appearance: '黄铜外壳', description: '表盖有划痕' })).toBe(
      '旧怀表；黄铜外壳，表盖有划痕',
    )
  })

  it('道具排在角色之后、原提示词之前', () => {
    const out = injectPromptContext(
      '她握紧怀表',
      [{ name: '林晚' }],
      { name: '天台' },
      [{ name: '旧怀表', appearance: '黄铜外壳' }],
    )
    expect(out.indexOf('场景：')).toBeLessThan(out.indexOf('出场角色：'))
    expect(out.indexOf('出场角色：')).toBeLessThan(out.indexOf('道具：'))
    expect(out.indexOf('道具：')).toBeLessThan(out.indexOf('她握紧怀表'))
    expect(out).toContain('旧怀表；黄铜外壳')
  })

  it('锁定过的一致性提示词也能补道具，且不重复拼接', () => {
    const locked = '电影感，林晚站在天台边缘'
    expect(injectPropsContext(locked, [])).toBe(locked)
    expect(injectPropsContext(locked, [{ name: '旧怀表' }])).toContain('道具：旧怀表')
  })

  it('道具参考图去重且不超过上限', () => {
    const images = collectPropRefImages(
      [
        { referenceImages: ['/p1.png', '/p1.png'], image: '/p2.png' },
        { image: '/p3.png' },
      ],
      2,
    )
    expect(images).toEqual(['/p1.png', '/p2.png'])
  })
})
