import { describe, expect, it } from 'vitest'
import { normalizeJobStatus, isTerminalStatus, pickVideoMode } from './generationStatus'

describe('normalizeJobStatus', () => {
  it('把后端 completed/failed 映射成前端状态机的 success/error', () => {
    expect(normalizeJobStatus('completed')).toBe('success')
    expect(normalizeJobStatus('failed')).toBe('error')
    expect(normalizeJobStatus('queued')).toBe('waiting')
    expect(normalizeJobStatus('running')).toBe('generating')
    expect(normalizeJobStatus('cancelled')).toBe('cancelled')
  })

  it('大小写不敏感，未知状态返回 undefined', () => {
    expect(normalizeJobStatus('SUCCESS')).toBe('success')
    expect(normalizeJobStatus('whatever')).toBeUndefined()
    expect(normalizeJobStatus('')).toBeUndefined()
  })

  it('终态只认 success/error/cancelled', () => {
    expect(isTerminalStatus('completed')).toBe(true)
    expect(isTerminalStatus('error')).toBe(true)
    expect(isTerminalStatus('running')).toBe(false)
  })
})

describe('pickVideoMode', () => {
  it('有首尾帧走 keyframe，有参考图走 reference，都没有才是 text', () => {
    expect(pickVideoMode({ firstFrame: '/f.png' })).toBe('keyframe')
    expect(pickVideoMode({ refImages: ['/a.png'] })).toBe('reference')
    expect(pickVideoMode({})).toBe('text')
  })
})
