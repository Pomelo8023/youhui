import { describe, expect, it } from 'vitest'
import type { Shot } from '../types'
import {
  assetNodeId,
  autoLayoutCanvas,
  buildCanvasDocument,
  createAssetNode,
  reconcileCanvas,
  referenceEdgeId,
  sequenceEdgeId,
  shotNodeId,
} from './ops'

function shot(id: string, index: number, episode = 1, patch: Partial<Shot> = {}): Shot {
  return {
    id,
    index,
    episode,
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

describe('canvas ops', () => {
  it('builds shot nodes and sequence edges from shots', () => {
    const doc = buildCanvasDocument('p1', 1, [shot('a', 0), shot('b', 1)])
    expect(doc.nodes.map((n) => n.id)).toEqual([shotNodeId('a'), shotNodeId('b')])
    expect(doc.nodes[0].data.shotId).toBe('a')
    expect(doc.nodes[1].position.x).toBeGreaterThan(doc.nodes[0].position.x)
    expect(doc.edges).toHaveLength(1)
    expect(doc.edges[0].id).toBe(sequenceEdgeId('a', 'b'))
    expect(doc.edges[0].source).toBe(shotNodeId('a'))
  })

  it('reconcile preserves positions and adds/removes nodes', () => {
    const first = buildCanvasDocument('p1', 1, [shot('a', 0), shot('b', 1)])
    first.nodes[0].position = { x: 123, y: 456 }

    const next = reconcileCanvas(first, [shot('a', 0), shot('c', 1)])
    expect(next.nodes.map((n) => n.data.shotId)).toEqual(['a', 'c'])
    expect(next.nodes[0].position).toEqual({ x: 123, y: 456 })
    expect(next.nodes[1].position.x).not.toBe(123)
    expect(next.edges).toHaveLength(1)
    expect(next.edges[0].target).toBe(shotNodeId('c'))
  })

  it('auto layout resets only shot node positions', () => {
    const doc = buildCanvasDocument('p1', 1, [shot('a', 0), shot('b', 1)])
    doc.nodes[0].position = { x: 999, y: 999 }
    doc.viewport = { x: 10, y: 20, zoom: 1.2 }

    const laid = autoLayoutCanvas(doc, [shot('a', 0), shot('b', 1)])
    expect(laid.nodes[0].position).not.toEqual({ x: 999, y: 999 })
    expect(laid.viewport).toEqual({ x: 10, y: 20, zoom: 1.2 })
  })

  it('keeps asset nodes and derives reference edges from shot bindings', () => {
    const doc = buildCanvasDocument('p1', 1, [shot('a', 0), shot('b', 1)])
    doc.nodes.push(createAssetNode('character', 'char-1', { x: 20, y: -200 }))
    doc.edges.push({
      id: 'stale-reference',
      source: assetNodeId('prop', 'missing'),
      target: shotNodeId('a'),
      data: { relation: 'reference' },
    })

    const withBindings = [
      shot('a', 0, 1, { characterIds: ['char-1'], sceneId: 'scene-1', propIds: ['prop-1'] }),
      shot('b', 1),
    ]
    const next = reconcileCanvas(doc, withBindings)

    expect(next.nodes.some((node) => node.id === assetNodeId('character', 'char-1'))).toBe(true)
    const refs = next.edges.filter((edge) => edge.data?.relation === 'reference')
    expect(refs).toHaveLength(1)
    expect(refs[0].id).toBe(referenceEdgeId('character', 'char-1', 'a'))
    expect(refs[0].sourceHandle).toBe('out')
    expect(refs[0].targetHandle).toBe('in')
    expect(next.edges.some((edge) => edge.id === 'stale-reference')).toBe(false)
  })

  it('auto layout places asset nodes above the shot grid', () => {
    const doc = buildCanvasDocument('p1', 1, [shot('a', 0)])
    doc.nodes.push(createAssetNode('scene', 'scene-1', { x: 500, y: 500 }))
    const laid = autoLayoutCanvas(doc, [shot('a', 0)])
    const asset = laid.nodes.find((node) => node.type === 'asset')
    expect(asset?.position.y).toBeLessThan(0)
  })
})
