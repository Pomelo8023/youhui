import { describe, expect, it } from 'vitest'
import { displayVoiceName, missingPresetVoices, PRESET_TAG } from './voiceLibrary'

const presets = [
  { id: 'male_warm', name: '温暖青年男声', gender: 'male', description: '温暖阳光' },
  { id: 'female_cold', name: '清冷女王音', gender: 'female', description: '清冷高贵' },
  { id: 'neutral_narrator', name: '专业旁白音', gender: 'neutral' },
]

describe('missingPresetVoices', () => {
  it('空库时全部补进来', () => {
    const seeds = missingPresetVoices(presets, [])
    expect(seeds.map((s) => s.voiceId)).toEqual(['male_warm', 'female_cold', 'neutral_narrator'])
    expect(seeds[1]).toMatchObject({ name: '清冷女王音', gender: 'female', tags: [PRESET_TAG] })
  })

  it('已有的预设不重复补', () => {
    const seeds = missingPresetVoices(presets, [
      { voiceId: 'male_warm', tags: [PRESET_TAG] },
    ])
    expect(seeds.map((s) => s.voiceId)).toEqual(['female_cold', 'neutral_narrator'])
  })

  it('用户自己建的同 voiceId 音色不算预设，仍会补一条预设', () => {
    const seeds = missingPresetVoices(presets, [{ voiceId: 'male_warm', tags: ['自制'] }])
    expect(seeds.map((s) => s.voiceId)).toContain('male_warm')
  })

  it('重复调用不会产生重复项（幂等）', () => {
    const first = missingPresetVoices(presets, [])
    const asExisting = first.map((s) => ({ voiceId: s.voiceId, tags: s.tags }))
    expect(missingPresetVoices(presets, asExisting)).toEqual([])
  })
})

describe('displayVoiceName', () => {
  it('库里起过名字优先', () => {
    expect(displayVoiceName('female_cold', [{ voiceId: 'female_cold', name: '林晚专用' }])).toBe('林晚专用')
  })
  it('其次预设中文名', () => {
    expect(displayVoiceName('female_cold', [], { female_cold: '清冷女王音' })).toBe('清冷女王音')
  })
  it('最后才显示 id，空值显示未锁音色', () => {
    expect(displayVoiceName('male_deep', [])).toBe('male_deep')
    expect(displayVoiceName('', [])).toBe('未锁音色')
  })
})
