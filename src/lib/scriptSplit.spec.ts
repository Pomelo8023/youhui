import { describe, expect, it } from 'vitest'
import { cleanCharacterName, detectNames, localSplit, normalizeParsedScenes } from './scriptSplit'

describe('cleanCharacterName', () => {
  it('去掉尾巴括号与标点', () => {
    expect(cleanCharacterName('林晚）')).toBe('林晚')
    expect(cleanCharacterName(' 陈默：')).toBe('陈默')
    expect(cleanCharacterName('@阿离 ')).toBe('阿离')
  })
})

describe('normalizeParsedScenes', () => {
  it('丢掉【场景】标题假镜头，并把场景名挂到镜头上', () => {
    const result = normalizeParsedScenes([
      {
        title: '【咖啡馆·日】',
        shots: [
          { type: 'action', description: '【咖啡馆·日】', duration: 3 },
          { type: 'dialogue', character: '林晚）', dialogue: '你终于来了。', duration: 5 },
          { type: 'action', description: '陈默低头搅动咖啡，没有看她。', duration: 4 },
        ],
      },
    ])

    expect(result).toHaveLength(2)
    expect(result[0]).toMatchObject({
      scene: '咖啡馆·日',
      character: '林晚',
      dialogue: '你终于来了。',
    })
    expect(result[1].character).toBeUndefined()
    expect(result[1].description).toContain('陈默低头')
  })

  it('默认场景不写进镜头', () => {
    const result = normalizeParsedScenes([{ title: '默认场景', shots: [{ description: '推门而入' }] }])
    expect(result[0].scene).toBe('')
  })

  it('兼容 AI 分镜的 prompt / characters / scene / 镜头语言字段', () => {
    const result = normalizeParsedScenes([
      {
        title: '',
        shots: [
          {
            shot_type: '特写',
            camera_movement: '推镜',
            camera_angle: '平视',
            duration: 5,
            prompt: '林晚推门走进便利店，雨夜灯光昏黄',
            dialogue: '你终于来了。',
            characters: ['林晚', '陈默'],
            scene: '便利店·夜',
          },
        ],
      },
    ])
    expect(result).toHaveLength(1)
    expect(result[0]).toMatchObject({
      scene: '便利店·夜',
      character: '林晚',
      characters: ['林晚', '陈默'],
      description: '林晚推门走进便利店，雨夜灯光昏黄',
      dialogue: '你终于来了。',
      shotType: '特写',
      camera: '特写',
      cameraMovement: '推镜',
      cameraAngle: '平视',
      duration: 5,
    })
  })
})

describe('localSplit', () => {
  it('【场景】行只当场景名，台词行识别角色', () => {
    const shots = localSplit('【咖啡馆·日】\n林晚：你终于来了。\n陈默低头搅动咖啡。')
    expect(shots).toHaveLength(2)
    expect(shots[0]).toMatchObject({ scene: '咖啡馆·日', character: '林晚', dialogue: '你终于来了。' })
    expect(shots[1]).toMatchObject({ scene: '咖啡馆·日', type: 'action' })
  })

  it('时长夹在 3–15 秒之间', () => {
    const shots = localSplit('林晚：' + '我'.repeat(200))
    expect(shots[0].duration).toBe(15)
  })
})

describe('detectNames', () => {
  it('@名字与「名字：」都能认出来，且过滤场景词', () => {
    const names = detectNames('@阿离 走进来\n场景：咖啡馆\n林晚：你来啦')
    expect(names).toContain('阿离')
    expect(names).toContain('林晚')
    expect(names).not.toContain('场景')
  })
})
