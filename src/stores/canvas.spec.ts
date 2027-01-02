import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import type { Shot } from '../types'
import { buildCanvasDocument, canvasStorageKey } from '../canvas/ops'

vi.mock('../lib/api-canvas', () => ({
  fetchCanvas: vi.fn(),
  saveCanvas: vi.fn(),
  deleteCanvas: vi.fn(),
  CanvasRevisionConflictError: class MockConflict extends Error {
    currentRevision = 0
  },
}))

import { fetchCanvas, saveCanvas } from '../lib/api-canvas'
import { useCanvasStore } from './canvas'

function makeShot(id: string, index: number, episode = 1): Shot {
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
  }
}

function mockSaveEcho() {
  vi.mocked(saveCanvas).mockImplementation(async (doc, expectedRevision) => ({
    ...doc,
    revision: expectedRevision + 1,
    updatedAt: Date.now(),
  }))
}

describe('canvas store', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    localStorage.clear()
    vi.clearAllMocks()
  })

  afterEach(() => {
    useCanvasStore().reset()
  })

  it('builds a new canvas from shots and saves it', async () => {
    vi.mocked(fetchCanvas).mockResolvedValue(null)
    mockSaveEcho()
    const store = useCanvasStore()

    await store.load('p1', 1, [makeShot('s1', 0), makeShot('s2', 1)])
    expect(store.doc?.nodes).toHaveLength(2)
    expect(store.flowNodes).toHaveLength(2)
    expect(store.flowEdges).toHaveLength(1)
    expect(store.dirty).toBe(true)

    const result = await store.flush()
    expect(result).toBe('remote')
    expect(store.doc?.revision).toBe(1)
    expect(store.dirty).toBe(false)
    expect(store.offline).toBe(false)
    expect(saveCanvas).toHaveBeenCalledTimes(1)
  })

  it('reconciles saved layout with current shots while preserving dragged positions', async () => {
    const saved = buildCanvasDocument('p1', 1, [makeShot('old', 0), makeShot('s2', 1)])
    saved.revision = 3
    saved.nodes[0].position = { x: 777, y: 333 }
    vi.mocked(fetchCanvas).mockResolvedValue(saved)
    mockSaveEcho()
    const store = useCanvasStore()

    await store.load('p1', 1, [makeShot('s1', 0), makeShot('s2', 1)])
    expect(store.doc?.nodes.map((n) => n.data.shotId)).toEqual(['s1', 's2'])
    expect(store.doc?.revision).toBe(3)
    expect(store.dirty).toBe(true)

    const result = await store.flush()
    expect(result).toBe('remote')
    expect(store.doc?.revision).toBe(4)
    expect(saveCanvas).toHaveBeenCalledWith(expect.objectContaining({ revision: 3 }), 3)
  })

  it('falls back to localStorage when backend is unavailable', async () => {
    vi.mocked(fetchCanvas).mockRejectedValue(new Error('offline'))
    vi.mocked(saveCanvas).mockRejectedValue(new Error('offline'))
    const cached = buildCanvasDocument('p1', 1, [makeShot('s1', 0)])
    cached.revision = 2
    cached.nodes[0].position = { x: 55, y: 66 }
    localStorage.setItem(canvasStorageKey('p1', 1), JSON.stringify(cached))
    const store = useCanvasStore()

    await store.load('p1', 1, [makeShot('s1', 0)])
    expect(store.offline).toBe(true)
    expect(store.doc?.nodes[0].position).toEqual({ x: 55, y: 66 })

    const result = await store.flush()
    expect(result).toBe('local')
    expect(store.savedLocally).toBe(true)
    expect(store.dirty).toBe(false)
    const local = JSON.parse(localStorage.getItem(canvasStorageKey('p1', 1)) || '{}')
    expect(local.nodes[0].position).toEqual({ x: 55, y: 66 })
  })

  it('supports drag snapshot undo and redo', async () => {
    vi.mocked(fetchCanvas).mockResolvedValue(null)
    mockSaveEcho()
    const store = useCanvasStore()
    await store.load('p1', 1, [makeShot('s1', 0)])
    await store.flush()
    const original = { ...store.doc?.nodes[0].position }

    store.beginDrag()
    store.flowNodes[0].position = { x: 500, y: 600 }
    store.endDrag()
    expect(store.doc?.nodes[0].position).toEqual({ x: 500, y: 600 })
    expect(store.canUndo).toBe(true)

    expect(store.undo()).toBe(true)
    expect(store.doc?.nodes[0].position).toEqual(original)
    expect(store.canRedo).toBe(true)

    expect(store.redo()).toBe(true)
    expect(store.doc?.nodes[0].position).toEqual({ x: 500, y: 600 })
  })

  it('adds asset nodes and manages reference edges from shot bindings', async () => {
    vi.mocked(fetchCanvas).mockResolvedValue(null)
    mockSaveEcho()
    const store = useCanvasStore()
    await store.load('p1', 1, [makeShot('s1', 0)])

    const nodeId = store.addAssetNode('character', 'c1', { x: 0, y: -240 })
    expect(nodeId).toBe('asset:character:c1')
    expect(store.addAssetNode('character', 'c1', { x: 50, y: 50 })).toBe(nodeId)
    expect(store.doc?.nodes.filter((node) => node.type === 'asset')).toHaveLength(1)

    expect(store.setReferenceEdge('character', 'c1', 's1')).toBe('added')
    expect(store.setReferenceEdge('character', 'c1', 's1')).toBe('exists')
    expect(store.doc?.edges.some((edge) => edge.id === 'ref:asset:character:c1->shot:s1')).toBe(true)

    expect(store.removeReferenceEdge('character', 'c1', 's1')).toBe(true)
    expect(store.doc?.edges.some((edge) => edge.data?.relation === 'reference')).toBe(false)
    expect(store.removeReferenceEdge('character', 'c1', 's1')).toBe(false)
  })

  it('replaces a scene reference and restores references during silent reconcile', async () => {
    vi.mocked(fetchCanvas).mockResolvedValue(null)
    mockSaveEcho()
    const store = useCanvasStore()
    await store.load('p1', 1, [makeShot('s1', 0)])
    store.addAssetNode('scene', 'sc1', { x: 0, y: -240 })
    store.addAssetNode('scene', 'sc2', { x: 260, y: -240 })

    expect(store.setReferenceEdge('scene', 'sc1', 's1')).toBe('added')
    expect(store.setReferenceEdge('scene', 'sc2', 's1')).toBe('added')
    const refs = store.doc?.edges.filter((edge) => edge.data?.relation === 'reference') || []
    expect(refs).toHaveLength(1)
    expect(refs[0].source).toBe('asset:scene:sc2')

    // 模拟撤销布局后参考连线暂时丢失，静默对齐应按 Shot 绑定重新派生
    store.doc = { ...store.doc!, edges: [] }
    const bound = makeShot('s1', 0)
    bound.characterIds = ['c1']
    store.addAssetNode('character', 'c1', { x: 0, y: -240 })
    const changed = store.reconcileShotsSilent([bound])
    expect(changed).toBe(true)
    expect(store.doc?.edges.some((edge) => edge.id === 'ref:asset:character:c1->shot:s1')).toBe(true)
  })

  it('imports layout while preserving canvas metadata and undo history', async () => {
    vi.mocked(fetchCanvas).mockResolvedValue(null)
    mockSaveEcho()
    const store = useCanvasStore()
    await store.load('p1', 1, [makeShot('s1', 0), makeShot('s2', 1)])
    await store.flush()
    const before = store.doc!

    const next = {
      ...before,
      id: 'canvas_other_9',
      projectId: 'other',
      episode: 9,
      title: '外部标题',
      viewport: { x: 999, y: 999, zoom: 2 },
      nodes: before.nodes.map((node) => (
        node.type === 'shot' && node.data?.shotId === 's1'
          ? { ...node, position: { x: 400, y: 500 } }
          : node
      )),
    }
    expect(store.importLayout(next)).toBe(true)
    expect(store.doc?.projectId).toBe('p1')
    expect(store.doc?.episode).toBe(1)
    expect(store.doc?.id).toBe(before.id)
    expect(store.doc?.title).toBe(before.title)
    expect(store.doc?.viewport).toEqual(before.viewport)
    expect(store.doc?.revision).toBe(1)
    expect(store.doc?.nodes.find((node) => node.id === 'shot:s1')?.position).toEqual({ x: 400, y: 500 })
    expect(store.canUndo).toBe(true)
    expect(store.importLayout(store.doc!)).toBe(false)

    expect(store.undo()).toBe(true)
    expect(store.doc?.nodes.find((node) => node.id === 'shot:s1')?.position).toEqual(before.nodes[0].position)
  })
})
