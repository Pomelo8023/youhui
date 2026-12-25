/**
 * AI 提示词优化器弹窗的状态与调用
 *
 * 从 ShortDrama.vue 抽出来：状态、接口调用、本地兜底、写回镜头原先散在页面里。
 */

import { ref } from 'vue'
import { API_BASE_URL, apiFetch } from '../lib/api-base'

export interface OptimizableShot {
  prompt?: string
}

/** 只约束用到的字段，ComputedRef / Ref 都满足 */
export type ShotRef = { readonly value: OptimizableShot | null | undefined }

export interface OptimizeRequestInit {
  method: string
  headers: Record<string, string>
  body: string
  /** 失败时由本地兜底，不让全局 apiFetch 再弹一次报错 */
  silent?: boolean
}

/** 只约束用到的字段，fetch/Response 与单测桩都满足 */
export interface OptimizeResponse {
  ok: boolean
  json: () => Promise<any>
}

export interface UsePromptOptimizerOptions {
  activeShot: ShotRef
  notify?: (message: string) => void
  /** 单测注入，默认走全局 apiFetch */
  request?: (url: string, init: OptimizeRequestInit) => Promise<OptimizeResponse>
  /** 单测注入，默认 API_BASE_URL */
  baseUrl?: string
}

const STYLE_PREFIX: Record<string, string> = {
  cinematic: '电影感，',
  anime: '动漫风格',
  realistic: '超写实，',
  commercial: '商业广告质感',
  documentary: '纪录片风格',
}

/** 后端不可用时的本地兜底：风格前缀 + 画质后缀 */
export function optimizePromptLocal(prompt: string, style: string): string {
  const prefix = STYLE_PREFIX[style] || ''
  return prefix + prompt + '，高清细节，专业摄影，景深效果，4K画质'
}

export function usePromptOptimizer(options: UsePromptOptimizerOptions) {
  const showPromptOptimizer = ref(false)
  const optimizerInput = ref('')
  const optimizerOutput = ref('')
  const optimizerStyle = ref('cinematic')
  const isOptimizing = ref(false)

  const request =
    options.request ||
    ((url: string, init: OptimizeRequestInit) => apiFetch(url, { ...init, silent: true }))
  const baseUrl = options.baseUrl ?? API_BASE_URL

  function openPromptOptimizer() {
    optimizerInput.value = options.activeShot.value?.prompt || ''
    optimizerOutput.value = ''
    showPromptOptimizer.value = true
  }

  async function runPromptOptimize() {
    if (!optimizerInput.value.trim()) {
      options.notify?.('请输入提示词')
      return
    }
    isOptimizing.value = true
    try {
      const resp = await request(baseUrl + '/agnes/text/optimize-prompt', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ prompt: optimizerInput.value, style: optimizerStyle.value }),
      })
      if (resp.ok) {
        const data = await resp.json()
        // 接口偶尔返回 ok 但结果为空（或 data 缺失），这种情况也走本地兜底，别让用户点了没反应
        optimizerOutput.value =
          data?.data?.optimized_prompt || data?.optimized_prompt || optimizePromptLocal(optimizerInput.value, optimizerStyle.value)
      } else {
        // 后端返回非 2xx 时用本地简单优化兜底
        optimizerOutput.value = optimizePromptLocal(optimizerInput.value, optimizerStyle.value)
      }
    } catch {
      optimizerOutput.value = optimizePromptLocal(optimizerInput.value, optimizerStyle.value)
    } finally {
      isOptimizing.value = false
    }
  }

  function applyOptimizedPrompt() {
    const shot = options.activeShot.value
    if (shot && optimizerOutput.value) {
      shot.prompt = optimizerOutput.value
    }
    showPromptOptimizer.value = false
  }

  return {
    showPromptOptimizer,
    optimizerInput,
    optimizerOutput,
    optimizerStyle,
    isOptimizing,
    openPromptOptimizer,
    runPromptOptimize,
    applyOptimizedPrompt,
  }
}