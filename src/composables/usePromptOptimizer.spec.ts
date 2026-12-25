import { describe, expect, it, vi } from 'vitest'
import { ref } from 'vue'
import { optimizePromptLocal, usePromptOptimizer } from './usePromptOptimizer'

function okResponse(payload: any) {
  return { ok: true, json: async () => payload }
}

function setup(shotPrompt: string | null = '雨夜街头', request = vi.fn()) {
  const shot: any = ref(shotPrompt === null ? null : { prompt: shotPrompt })
  const notify = vi.fn()
  const api = usePromptOptimizer({
    activeShot: shot,
    notify,
    request,
    baseUrl: 'http://test',
  })
  return { api, shot, notify, request }
}

describe('optimizePromptLocal', () => {
  it('按风格加前缀并追加画质后缀', () => {
    expect(optimizePromptLocal('一只猫', 'anime')).toBe('动漫风格一只猫，高清细节，专业摄影，景深效果，4K画质')
    expect(optimizePromptLocal('一只猫', 'cinematic')).toContain('电影感，一只猫')
  })

  it('未知风格不加前缀', () => {
    expect(optimizePromptLocal('一只猫', 'nope')).toBe('一只猫，高清细节，专业摄影，景深效果，4K画质')
  })
})

describe('usePromptOptimizer', () => {
  it('打开时带入当前镜头提示词并清空上次结果', () => {
    const { api } = setup('雨夜街头')
    api.optimizerOutput.value = '旧结果'
    api.openPromptOptimizer()
    expect(api.showPromptOptimizer.value).toBe(true)
    expect(api.optimizerInput.value).toBe('雨夜街头')
    expect(api.optimizerOutput.value).toBe('')
  })

  it('没有当前镜头时打开不报错', () => {
    const { api } = setup(null)
    api.openPromptOptimizer()
    expect(api.optimizerInput.value).toBe('')
    expect(api.showPromptOptimizer.value).toBe(true)
  })

  it('输入为空时提示且不发请求', async () => {
    const { api, notify, request } = setup('x')
    api.openPromptOptimizer()
    api.optimizerInput.value = '   '
    await api.runPromptOptimize()
    expect(notify).toHaveBeenCalledWith('请输入提示词')
    expect(request).not.toHaveBeenCalled()
    expect(api.isOptimizing.value).toBe(false)
  })

  it('接口成功时优先取 data.data.optimized_prompt，并带上风格', async () => {
    const request = vi.fn().mockResolvedValue(okResponse({ data: { optimized_prompt: '优化后' } }))
    const { api } = setup('原始', request)
    api.openPromptOptimizer()
    api.optimizerStyle.value = 'anime'
    await api.runPromptOptimize()
    expect(api.optimizerOutput.value).toBe('优化后')
    expect(api.isOptimizing.value).toBe(false)
    expect(request).toHaveBeenCalledWith(
      'http://test/agnes/text/optimize-prompt',
      expect.objectContaining({ method: 'POST' })
    )
    expect(JSON.parse(request.mock.calls[0][1].body)).toEqual({ prompt: '原始', style: 'anime' })
  })

  it('接口成功但只有顶层 optimized_prompt 时也能取到', async () => {
    const request = vi.fn().mockResolvedValue(okResponse({ optimized_prompt: '顶层结果' }))
    const { api } = setup('原始', request)
    api.openPromptOptimizer()
    await api.runPromptOptimize()
    expect(api.optimizerOutput.value).toBe('顶层结果')
  })

  it('接口成功但 data 为 null 时不抛错，回落到本地优化', async () => {
    const request = vi.fn().mockResolvedValue(okResponse({ data: null }))
    const { api } = setup('原始', request)
    api.openPromptOptimizer()
    api.optimizerStyle.value = 'realistic'
    await api.runPromptOptimize()
    expect(api.optimizerOutput.value).toBe('超写实，原始，高清细节，专业摄影，景深效果，4K画质')
  })

  it('接口返回非 2xx 时走本地兜底', async () => {
    const request = vi.fn().mockResolvedValue({ ok: false, json: async () => ({}) })
    const { api } = setup('原始', request)
    api.openPromptOptimizer()
    api.optimizerStyle.value = 'documentary'
    await api.runPromptOptimize()
    expect(api.optimizerOutput.value).toContain('纪录片风格原始')
    expect(api.isOptimizing.value).toBe(false)
  })

  it('网络异常时走本地兜底并复位 isOptimizing', async () => {
    const request = vi.fn().mockRejectedValue(new Error('network'))
    const { api } = setup('原始', request)
    api.openPromptOptimizer()
    await api.runPromptOptimize()
    expect(api.optimizerOutput.value).toContain('原始')
    expect(api.isOptimizing.value).toBe(false)
  })

  it('应用结果：写回当前镜头提示词并关闭弹窗', () => {
    const { api, shot } = setup('原始')
    api.openPromptOptimizer()
    api.optimizerOutput.value = '优化后'
    api.applyOptimizedPrompt()
    expect(shot.value.prompt).toBe('优化后')
    expect(api.showPromptOptimizer.value).toBe(false)
  })

  it('应用结果：没有输出时不覆盖原提示词，但关闭弹窗', () => {
    const { api, shot } = setup('原始')
    api.openPromptOptimizer()
    api.applyOptimizedPrompt()
    expect(shot.value.prompt).toBe('原始')
    expect(api.showPromptOptimizer.value).toBe(false)
  })
})