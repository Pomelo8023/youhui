import { describe, expect, it } from 'vitest'
import type { Shot } from '../types'
import { buildCanvasDocument, createAssetNode, reconcileCanvas } from './ops'
import { exportJsonCanvas, importJsonCanvas } from './jsoncanvas'

function makeShot(id: string, index: number, patch: Partial<Shot> = {}): Shot {
  return {
    id,
    index,
    episode: 1,
    title: id,
    type: 'normal',
    prompt: '',
    resolution: '768原生',
    duration: 5,
    steps: 12,
    seed: -1,
    mode: 'T2VA',
    shotSize: '未指定',
    cameraAngle: '未指定',
    cameraMovement: '无',
    dialogue: '',
    action: '',
    scene: '未指定',
    characterIds: [],
    ambientSound: '',
    sfx: '',
    foley: '',
    transitionSound: '',
    bgm: '',
    refAudios: [],
    characterVoice: '',
    supportingVoice: '',
    narratorVoice: '',
    status: 'idle',
    progress: 0,
    createdAt: 0,
    updatedAt: 0,
    ...patch,
  }
}

describe('JSON Canvas import/export', () => {
  it('exports shot and asset nodes as standard text cards and edges as arrows', () => {
    const shots = [
      makeShot('s1', 0, { title: '雨夜街头', prompt: '主角撑伞走来', dialogue: '快走吧', status: 'success' }),
      makeShot('s2', 1, { title: '巷口', characterIds: ['c1'] }),
    ]
    const doc = buildCanvasDocument('p1', 1, shots)
    doc.nodes.push(createAssetNode('character', 'c1', { x: 0, y: -240 }))
    const withRef = reconcileCanvas(doc, shots)
    withRef.edges.push({
      id: 'dangling-edge',
      source: 'shot:s1',
      target: 'shot:missing',
      data: { relation: 'sequence' },
    })

    const exported = exportJsonCanvas(withRef, {
      shots,
      assetLabel: (type, id) => (type === 'character' && id === 'c1' ? '主角' : ''),
    })

    expect(exported.nodes).toHaveLength(3)
    const shotNode = exported.nodes.find((n) => n.id === 'shot:s1')!
    expect(shotNode.type).toBe('text')
    expect(shotNode.width).toBe(340)
    expect(shotNode.height).toBe(300)
    expect(shotNode.text).toContain('雨夜街头')
    expect(shotNode.text).toContain('主角撑伞走来')
    expect(shotNode.text).toContain('快走吧')
    expect(shotNode.text).toContain('已完成')

    const assetNode = exported.nodes.find((n) => n.id === 'asset:character:c1')!
    expect(assetNode.text).toContain('参考素材 · 角色')
    expect(assetNode.text).toContain('主角')

    expect(exported.edges).toHaveLength(2)
    const seq = exported.edges.find((e) => e.id === 'seq:shot:s1->shot:s2')!
    expect(seq).toMatchObject({ fromNode: 'shot:s1', toNode: 'shot:s2', fromSide: 'right', toSide: 'left', toEnd: 'arrow', label: '顺序' })
    const ref = exported.edges.find((e) => e.id === 'ref:asset:character:c1->shot:s2')!
    expect(ref.label).toBe('参考')
    expect(ref.color).toBe('#4F9BB8')
  })

  it('imports positions and assets, rebuilds edges from shot bindings', () => {
    const shots = [
      makeShot('s1', 0, { characterIds: ['c1'], propIds: ['p1'] }),
      makeShot('s2', 1, { sceneId: 'sc1' }),
    ]
    const current = buildCanvasDocument('p1', 1, shots)
    current.nodes.push(createAssetNode('character', 'c1', { x: 100, y: 100 }))
    const currentDoc = reconcileCanvas(current, shots)

    const exported = exportJsonCanvas(currentDoc, { shots })
    const s1 = exported.nodes.find((n) => n.id === 'shot:s1')!
    s1.x = 360
    s1.y = 400
    exported.nodes.find((n) => n.id === 'asset:character:c1')!.x = 10
    exported.nodes.push(
      { id: 'asset:prop:p1', type: 'text', x: 20, y: -240, width: 220, height: 168, text: '道具' },
      { id: 'note:foreign', type: 'text', x: 0, y: 0, width: 100, height: 100, text: '外部便签' },
    )
    exported.edges.push({
      id: 'foreign-edge',
      fromNode: 'note:foreign',
      toNode: 'shot:s1',
      fromSide: 'right',
      toSide: 'left',
      toEnd: 'arrow',
    })

    const result = importJsonCanvas(JSON.stringify(exported), currentDoc, shots)
    const doc = result.document
    expect(result.stats.shotNodes).toBe(2)
    expect(result.stats.assetNodes).toBe(2)
    expect(result.stats.skippedNodes).toBe(1)
    expect(result.warnings.some((w) => w.includes('note:foreign'))).toBe(true)

    const shot1 = doc.nodes.find((n) => n.id === 'shot:s1')!
    const shot2 = doc.nodes.find((n) => n.id === 'shot:s2')!
    expect(shot1.position).toEqual({ x: 360, y: 400 })
    expect(shot2.position).toEqual(currentDoc.nodes.find((n) => n.id === 'shot:s2')!.position)
    expect(doc.nodes.find((n) => n.id === 'asset:character:c1')!.position).toEqual({ x: 10, y: 100 })

    const prop = doc.nodes.find((n) => n.id === 'asset:prop:p1')!
    expect(prop.position).toEqual({ x: 20, y: -240 })
    expect(prop.data).toEqual({ assetType: 'prop', assetId: 'p1' })

    const refIds = doc.edges.filter((e) => e.data?.relation === 'reference').map((e) => e.id).sort()
    expect(refIds).toEqual([
      'ref:asset:character:c1->shot:s1',
      'ref:asset:prop:p1->shot:s1',
    ])
    expect(doc.edges.some((e) => e.id === 'seq:shot:s1->shot:s2')).toBe(true)
  })

  it('rejects invalid files with clear errors', () => {
    const doc = buildCanvasDocument('p1', 1, [makeShot('s1', 0)])
    expect(() => importJsonCanvas('not-json', doc, [makeShot('s1', 0)])).toThrow('合法的 JSON')
    expect(() => importJsonCanvas('[]', doc, [makeShot('s1', 0)])).toThrow('JSON Canvas')
    expect(() => importJsonCanvas('{"nodes":"bad"}', doc, [makeShot('s1', 0)])).toThrow('nodes')
  })

  it('skips nodes with invalid coordinates and missing ids', () => {
    const shots = [makeShot('s1', 0)]
    const doc = buildCanvasDocument('p1', 1, shots)
    const payload = {
      nodes: [
        { id: 'shot:s1', type: 'text', x: 88, y: 99, width: 340, height: 300, text: 'ok' },
        { id: 'shot:s1', type: 'text', x: 1, y: 2, width: 340, height: 300, text: 'dup' },
        { id: 'shot:s1-dup', type: 'text', x: 'bad', y: 0, width: 340, height: 300, text: 'skip' },
        { type: 'text', x: 0, y: 0, width: 10, height: 10, text: 'no id' },
      ],
      edges: [],
    }
    const result = importJsonCanvas(JSON.stringify(payload), doc, shots)
    expect(result.document.nodes.find((n) => n.id === 'shot:s1')!.position).toEqual({ x: 88, y: 99 })
    expect(result.stats.shotNodes).toBe(1)
    expect(result.stats.skippedNodes).toBe(3)
    expect(result.warnings.some((w) => w.includes('重复'))).toBe(true)
  })
})
