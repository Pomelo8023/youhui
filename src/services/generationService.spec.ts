import { beforeEach, describe, expect, it, vi } from 'vitest'

const adapter = {
  generate: vi.fn(),
  getStatus: vi.fn(),
  getResult: vi.fn(),
  cancel: vi.fn(),
}

vi.mock('../api', () => ({
  getAdapter: () => adapter,
}))

import GenerationService from './generationService'

function freshService() {
  localStorage.clear()
  return new GenerationService()
}

beforeEach(() => {
  localStorage.clear()
  adapter.generate.mockReset().mockResolvedValue({ job_id: 'job_1', status: 'waiting' })
  adapter.getStatus.mockReset().mockResolvedValue({ job_id: 'job_1', status: 'pending', progress: 0 })
  adapter.getResult.mockReset().mockResolvedValue({ type: 'video', url: '/v.mp4', local_path: '/data/v.mp4' })
  adapter.cancel.mockReset().mockResolvedValue(true)
})

describe('GenerationService', () => {
  it('后端返回 completed 也能落到前端 success，并取回结果', async () => {
    const svc = freshService()
    adapter.getStatus.mockResolvedValue({ job_id: 'job_1', status: 'completed', progress: 100 })
    const task = svc.createTask('minimax-h3-local', { prompt: 'a' })
    await svc.submit(task.taskId)

    await svc.pollStatus(task.taskId)

    expect(svc.getTask(task.taskId)?.status).toBe('success')
    expect(svc.getTask(task.taskId)?.result?.url).toBe('/v.mp4')
    svc.clearAllTasks()
  })

  it('后端返回 failed 时把消息写进 error', async () => {
    const svc = freshService()
    adapter.getStatus.mockResolvedValue({ job_id: 'job_1', status: 'failed', progress: 10, message: '显存不足' })
    const task = svc.createTask('minimax-h3-local', { prompt: 'a' })
    await svc.submit(task.taskId)

    await svc.pollStatus(task.taskId)

    expect(svc.getTask(task.taskId)?.status).toBe('error')
    expect(svc.getTask(task.taskId)?.error).toBe('显存不足')
    svc.clearAllTasks()
  })

  it('进行中的任务也会持久化，刷新后才有东西可恢复', async () => {
    const svc = freshService()
    const task = svc.createTask('minimax-h3-local', { prompt: 'a' })
    await svc.submit(task.taskId)

    const saved = JSON.parse(localStorage.getItem('youhui_generation_tasks') || '[]')
    expect(saved.some((t: any) => t.taskId === task.taskId && !!t.jobId && ['waiting', 'generating'].includes(t.status))).toBe(true)
    svc.clearAllTasks()
  })

  it('恢复时任务没有 jobId 直接判中断，不再抛异常', async () => {
    const svc = freshService()
    const task = svc.createTask('minimax-h3-local', { prompt: 'a' })
    task.status = 'generating'
    ;(svc.getTask(task.taskId) as any).status = 'generating'

    const recovered = await svc.recoverRunningTasks()

    expect(recovered).toBe(0)
    expect(svc.getTask(task.taskId)?.status).toBe('error')
    expect(svc.getTask(task.taskId)?.error).toContain('中断')
  })

  it('重试会先清掉旧轮询，再重新提交', async () => {
    const svc = freshService()
    const task = svc.createTask('minimax-h3-local', { prompt: 'a' })
    await svc.submit(task.taskId)
    // 第一次提交后状态是 generating
    expect(svc.getTask(task.taskId)?.status).toBe('generating')

    await svc.retry(task.taskId)

    expect(adapter.generate).toHaveBeenCalledTimes(2)
    expect(svc.getTask(task.taskId)?.status).toBe('generating')
    svc.clearAllTasks()
  })
})
