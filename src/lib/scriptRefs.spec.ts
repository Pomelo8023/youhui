import { describe, expect, it } from 'vitest'
import {
  charIdsInLine,
  docToText,
  encodeRef,
  extractRefs,
  isRefAlive,
  mentionQuery,
  pickLineForShot,
  propIdsInLine,
  sceneIdInLine,
  textToDoc,
  toLines,
  toPlainText,
  voiceIdInLine,
} from './scriptRefs'

describe('编码/解码', () => {
  it('编码成可读标记', () => {
    expect(encodeRef({ kind: 'char', id: 'char_1', label: '林晚' })).toBe('@[林晚](char:char_1)')
  })

  it('提取所有引用，顺序和种类都对', () => {
    const text = '@[林晚](char:c1)：你来了。 @[清冷女王音](voice:v1) @[天台](scene:s1)'
    const refs = extractRefs(text)
    expect(refs.map((r) => r.kind)).toEqual(['char', 'voice', 'scene'])
    expect(refs[0]).toEqual({ kind: 'char', id: 'c1', label: '林晚' })
  })

  it('还原成界面上的纯文本', () => {
    expect(toPlainText('@[林晚](char:c1)：你来了。')).toBe('@林晚：你来了。')
  })

  it('普通 @名字 不被误认为引用', () => {
    expect(extractRefs('@林晚 你来了')).toEqual([])
  })

  it('按行取角色 / 音色 / 场景 / 道具', () => {
    const line = '@[林晚](char:c1) @[天台](scene:s1) @[清冷女王音](voice:v1) @[旧怀表](prop:p1) @[旧怀表](prop:p1)：你来了'
    expect(charIdsInLine(line)).toEqual(['c1'])
    expect(sceneIdInLine(line)).toBe('s1')
    expect(voiceIdInLine(line)).toBe('v1')
    expect(propIdsInLine(line)).toEqual(['p1'])
    expect(propIdsInLine('@[林晚](char:c1)：嗯')).toEqual([])
    expect(voiceIdInLine('@[林晚](char:c1)：嗯')).toBe('')
  })

  it('toLines 保留行数与每行 refs', () => {
    const lines = toLines('第一行\n@[林晚](char:c1)：二\n三')
    expect(lines).toHaveLength(3)
    expect(lines[1].refs).toHaveLength(1)
    expect(lines[0].refs).toEqual([])
  })

  it('失效引用能被识别', () => {
    const ref = { kind: 'char' as const, id: 'gone', label: '旧角色' }
    expect(isRefAlive(ref, ['other'])).toBe(false)
    expect(isRefAlive(ref, ['gone'])).toBe(true)
  })
})

describe('编辑器文档互转', () => {
  it('文本 → 文档 → 文本 往返不丢标记', () => {
    const text = '【咖啡馆 · 日】\n@[林晚](char:c1)：这单我不接了。\n（她推回合同）\n\n@[陈默](char:c2)：那你打算怎么办？'
    const doc = textToDoc(text)
    expect(doc.content).toHaveLength(5)
    expect(docToText(doc)).toBe(text)
  })

  it('空行保留成空段落', () => {
    const doc = textToDoc('a\n\nb')
    expect(doc.content).toHaveLength(3)
    expect(docToText(doc)).toBe('a\n\nb')
  })

  it('引用节点带 assetId，不是纯文字', () => {
    const doc = textToDoc('@[林晚](char:c1)：嗯')
    const para = doc.content[0].content as any[]
    expect(para[0].type).toBe('assetRef')
    expect(para[0].attrs).toEqual({ refKind: 'char', refId: 'c1', label: '林晚' })
  })

  it('文本里的特殊字符不被吞', () => {
    const text = '@[林晚](char:c1)：50% 的概率，<别删> & 引号「」'
    expect(docToText(textToDoc(text))).toBe(text)
  })
})

describe('@ 提及关键词', () => {
  it('光标在 @ 后面时给出关键词', () => {
    expect(mentionQuery('林晚：你好 @林')).toBe('林')
    expect(mentionQuery('@')).toBe('')
  })
  it('已经选了引用或遇到空格就不再提示', () => {
    expect(mentionQuery('@[林晚](char:c1)')).toBe(null)
    expect(mentionQuery('@林晚 你来了')).toBe(null)
  })
})

describe('拆镜回填：镜头对回剧本行', () => {
  const lines = toLines('【天台 · 夜】\n@[林晚](char:c1)：你终于来了。\n@[顾深](char:c2)：我说过会来。')

  it('按台词匹配到对应行', () => {
    expect(pickLineForShot({ dialogue: '我说过会来' }, lines)).toBe(2)
  })

  it('台词对不上时按角色名匹配', () => {
    expect(pickLineForShot({ character: '林晚', dialogue: '改过的台词' }, lines)).toBe(1)
  })

  it('带引号的台词也能对上', () => {
    expect(pickLineForShot({ dialogue: '「你终于来了。」' }, lines)).toBe(1)
  })

  it('完全对不上返回 -1，交给名字兜底', () => {
    expect(pickLineForShot({ character: '路人', dialogue: '无关' }, lines)).toBe(-1)
  })
})
