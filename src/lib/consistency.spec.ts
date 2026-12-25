import { describe, expect, it } from 'vitest'
import {
  capRefImages,
  MAX_REF_IMAGES,
  applyVoiceResults,
  buildVoiceJobs,
  fallbackVoiceId,
  primaryCharacter,
  toIntelCharacter,
  toIntelScene,
  voiceFileName,
  voiceIdForCharacter,
} from './consistency'

const chars = [
  { id: 'c1', name: '林晚', gender: 'female', voiceId: 'female_cold' },
  { id: 'c2', name: '陈默', gender: 'male' },
  { id: 'c3', name: '旁白甲' },
]

const shots = [
  { id: 's1', index: 1, characterIds: ['c1'], dialogue: '你终于来了。' },
  { id: 's2', index: 2, characterIds: ['c2'], dialogue: '嗯。' },
  { id: 's3', index: 3, characterIds: [], dialogue: '' },
  { id: 's4', index: 4, characterIds: ['c3'], dialogue: '三年后。' },
]

describe('fallbackVoiceId', () => {
  it('按性别给默认音色，未知给旁白', () => {
    expect(fallbackVoiceId('female')).toBe('female_bright')
    expect(fallbackVoiceId('男')).toBe('male_warm')
    expect(fallbackVoiceId('')).toBe('neutral_narrator')
  })
})

describe('voiceIdForCharacter', () => {
  it('角色锁定的音色优先', () => {
    expect(voiceIdForCharacter(chars[0])).toBe('female_cold')
  })
  it('没锁定就按性别兜底', () => {
    expect(voiceIdForCharacter(chars[1])).toBe('male_warm')
    expect(voiceIdForCharacter(chars[2])).toBe('neutral_narrator')
  })
  it('没有角色时给旁白', () => {
    expect(voiceIdForCharacter(null)).toBe('neutral_narrator')
  })
})

describe('primaryCharacter', () => {
  it('按 id 或名字都能找到', () => {
    expect(primaryCharacter({ id: 'x', index: 1, characterIds: ['林晚'] }, chars)?.id).toBe('c1')
    expect(primaryCharacter({ id: 'x', index: 1, characterIds: [] }, chars)).toBeNull()
  })
})

describe('buildVoiceJobs', () => {
  it('只给有台词的镜头排队，同一角色音色一致', () => {
    const { items, shotIds } = buildVoiceJobs(shots, chars, 'proj1')
    expect(shotIds).toEqual(['s1', 's2', 's4'])
    expect(items.map((i) => i.voice_id)).toEqual(['female_cold', 'male_warm', 'neutral_narrator'])
    expect(items[0].out_name).toBe('proj1_shot1.mp3')
  })

  it('没绑定角色时用镜头自己的声线', () => {
    const { items } = buildVoiceJobs(
      [{ id: 's9', index: 9, characterIds: [], dialogue: '喂', characterVoice: 'male_deep' }],
      chars,
      'p',
    )
    expect(items[0].voice_id).toBe('male_deep')
  })
})

describe('voiceFileName', () => {
  it('过滤非法字符，保证同名覆盖', () => {
    expect(voiceFileName('proj-01', 3)).toBe('proj-01_shot3.mp3')
    // 全中文会被过滤成空，回落到 take 前缀，保证文件名稳定
    expect(voiceFileName('柚子/短剧', 2)).toBe('take_shot2.mp3')
  })
})

describe('applyVoiceResults', () => {
  it('按顺序回填 url 并统计成功数', () => {
    const list = [
      { id: 's1', voiceUrl: undefined as string | undefined, voiceStatus: 'idle' as string },
      { id: 's2', voiceUrl: undefined as string | undefined, voiceStatus: 'idle' as string },
    ]
    const ok = applyVoiceResults(
      list,
      ['s1', 's2'],
      [
        { index: 0, success: true, url: '/data/tts/a.mp3' },
        { index: 1, success: false, error: '失败' },
      ],
      (s) => s.id,
    )
    expect(ok).toBe(1)
    expect(list[0].voiceUrl).toBe('/data/tts/a.mp3')
    expect(list[0].voiceStatus).toBe('success')
    expect(list[1].voiceStatus).toBe('error')
  })
})

describe('toIntelCharacter / toIntelScene', () => {
  it('camelCase 转后端认的字段', () => {
    const c = toIntelCharacter({ ...chars[0], appearance: '短发', referenceImages: ['a.png'] })
    expect(c).toMatchObject({
      name: '林晚',
      voice_id: 'female_cold',
      reference_images: ['a.png'],
    })
  })
  it('场景参考图取第一张', () => {
    expect(toIntelScene({ name: '咖啡馆', referenceImages: ['s1.png', 's2.png'] })).toMatchObject({
      name: '咖啡馆',
      reference_image: 's1.png',
    })
  })
})

describe('参考图取舍', () => {
  it('超过 5 张就截断', () => {
    const imgs = ['a', 'b', 'c', 'd', 'e', 'f']
    expect(capRefImages(imgs)).toEqual(['a', 'b', 'c', 'd', 'e'])
    expect(capRefImages(imgs)).toHaveLength(MAX_REF_IMAGES)
  })

  it('去重并跳过空值', () => {
    expect(capRefImages(['a', '', 'a', 'b'])).toEqual(['a', 'b'])
  })

  it('空输入给空数组，不返回 undefined', () => {
    expect(capRefImages(null)).toEqual([])
    expect(capRefImages(undefined)).toEqual([])
  })
})

describe('音画一体', () => {
  const shot = (over: any) => ({
    id: 's1', index: 0, dialogue: '你来了', characterIds: ['c1'], ...over,
  })

  it('原生声镜头不进 TTS 队列', () => {
    const { items, shotIds } = buildVoiceJobs(
      [shot({}), shot({ id: 's2', index: 1, useNativeAudio: true })],
      chars,
      'ep1',
    )
    expect(items).toHaveLength(1)
    expect(shotIds).toEqual(['s1'])
  })

  it('关掉原生声后又回到 TTS 队列', () => {
    const { items } = buildVoiceJobs([shot({ useNativeAudio: false })], chars, 'ep1')
    expect(items).toHaveLength(1)
  })
})
