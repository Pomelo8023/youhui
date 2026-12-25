/**
 * 柚绘 - 统一网络入口
 *
 * 全项目所有 HTTP 请求都应该走这里的 apiFetch / apiJson，
 * 页面里不要再出现裸 fetch()：超时、错误提示、基础地址、后续的重试/鉴权
 * 都只在这一个地方改。
 *
 * apiFetch 是 fetch 的 drop-in 替代：返回原始 Response，
 * 调用方原有的 res.ok / res.json() / res.blob() 写法一行都不用改。
 */

import { API_BASE_URL } from '../lib/api-config'
import { toast } from '../lib/toast'
import { getPairingToken } from '../lib/pairing'
import { getClientId } from '../lib/client-id'

const ABSOLUTE_URL = /^(https?:)?\/\//i

/** 统一网络错误：带状态码与后端返回体，便于上层区分处理 */
export class HttpError extends Error {
  status: number
  url: string
  data?: unknown

  constructor(message: string, status: number, url: string, data?: unknown) {
    super(message)
    this.name = 'HttpError'
    this.status = status
    this.url = url
    this.data = data
  }
}

export interface ApiFetchOptions extends RequestInit {
  /** 超时毫秒；不传则不设超时（视频合成这类长任务必须不设） */
  timeout?: number
  /** 静默：失败时不弹提示，由调用方自己处理（轮询类请求用） */
  silent?: boolean
  /** 提示标题，默认按状态码推断 */
  label?: string
}

/** 把相对路径补成后端绝对地址；已经是绝对地址的原样返回 */
export function resolveApiUrl(input: string): string {
  const url = String(input ?? '').trim()
  if (ABSOLUTE_URL.test(url) || url.startsWith('data:') || url.startsWith('blob:')) return url
  const base = API_BASE_URL.replace(/\/+$/, '')
  return `${base}${url.startsWith('/') ? '' : '/'}${url}`
}

/**
 * 把媒体地址（图片/视频/音频的 src）补成可加载的绝对地址：
 * - http(s)/data/blob/file 原样返回；
 * - `/data/...` 等后端相对路径补成 API 地址；
 * - Windows 本地绝对路径（C:\... 或 \\server\...）转成 file:///；
 * - 其余不含前导斜杠的相对路径按后端根路径处理。
 * 打包后页面源是 tauri://localhost，相对路径会落到壳自己身上导致 404，所有媒体绑定都应走这里。
 */
export function resolveMediaUrl(input: string): string {
  const raw = String(input ?? '').trim()
  if (!raw) return ''
  if (/^(https?:|data:|blob:|file:)/i.test(raw)) return raw
  if (raw.startsWith('\\\\')) return 'file:' + raw.replace(/\\/g, '/')
  if (/^[A-Za-z]:[\\/]/.test(raw)) return 'file:///' + raw.replace(/\\/g, '/')
  return resolveApiUrl(raw.startsWith('/') ? raw : '/' + raw)
}

/** 判断请求是否指向柚绘后端或当前页面同源（防止配对令牌随外部 URL 泄露给第三方） */
function isApiTarget(url: string): boolean {
  try {
    const targetOrigin = new URL(url, window.location.origin).origin
    const apiOrigin = new URL(API_BASE_URL, window.location.origin).origin
    const pageOrigin = window.location.origin
    return targetOrigin === apiOrigin || (pageOrigin !== 'null' && targetOrigin === pageOrigin)
  } catch {
    return false
  }
}

/** 从中断信号与超时里合成一个 signal，清理时移除外部监听，且区分“用户取消”和“超时” */
function withTimeout(init: ApiFetchOptions): { signal?: AbortSignal; cleanup: () => void; isTimedOut: () => boolean } {
  const timeout = init.timeout ?? 0
  const external = init.signal
  if (timeout <= 0) return { signal: external ?? undefined, cleanup: () => {}, isTimedOut: () => false }

  const controller = new AbortController()
  let timedOut = false
  const onExternalAbort = () => controller.abort(external?.reason)

  if (external) {
    if (external.aborted) controller.abort(external.reason)
    else external.addEventListener('abort', onExternalAbort, { once: true })
  }

  const timer = setTimeout(() => {
    timedOut = true
    controller.abort(new Error('timeout'))
  }, timeout)

  return {
    signal: controller.signal,
    cleanup: () => {
      clearTimeout(timer)
      if (external) external.removeEventListener('abort', onExternalAbort)
    },
    isTimedOut: () => timedOut,
  }
}

function extractErrorMessage(text: string): string {
  if (!text) return ''
  try {
    const data = JSON.parse(text) as { detail?: unknown; message?: unknown; error?: unknown }
    const detail = data?.detail ?? data?.message ?? data?.error
    if (typeof detail === 'string') return detail
    if (detail) return JSON.stringify(detail).slice(0, 300)
    return text.slice(0, 300)
  } catch {
    return text.slice(0, 300)
  }
}

/** 尽力从响应里抠出后端给的可读错误信息（只读前 16KB，避免 clone().text() 把大文件错误响应全量读进内存） */
async function readErrorMessage(response: Response): Promise<string> {
  try {
    const ct = (response.headers.get('content-type') || '').toLowerCase()
    if (ct && !/json|text|xml|html|x-www-form-urlencoded/.test(ct)) return ''
    const clone = response.clone()
    if (clone.body && typeof clone.body.getReader === 'function') {
      const reader = clone.body.getReader()
      const decoder = new TextDecoder()
      let text = ''
      try {
        while (text.length < 16384) {
          const { done, value } = await reader.read()
          if (done) break
          text += decoder.decode(value, { stream: true })
        }
      } finally {
        try { await reader.cancel() } catch { /* ignore */ }
      }
      return extractErrorMessage(text.slice(0, 16384))
    }
    return extractErrorMessage(await clone.text())
  } catch {
    return ''
  }
}

const STATUS_HINT: Record<number, string> = {
  400: '请求参数有误',
  401: '未授权',
  403: '没有权限',
  404: '接口不存在',
  409: '资源状态冲突',
  422: '参数校验未通过',
  429: '请求过于频繁',
  500: '后端内部错误',
  502: '后端服务不可用',
  503: '后端服务未就绪',
  504: '后端响应超时',
}

/**
 * 统一请求入口。
 * 失败时（网络错误 / 非 2xx）默认弹一次提示，但仍然把 Response 返回给调用方，
 * 这样旧代码里的 if (!res.ok) 分支保持原样可用。
 */
export async function apiFetch(input: string, init: ApiFetchOptions = {}): Promise<Response> {
  const { timeout, silent, label, ...rest } = init
  const url = resolveApiUrl(input)
  const { signal, cleanup, isTimedOut } = withTimeout({ ...rest, timeout, signal: rest.signal })

  try {
    // 已配对过的设备补一个 header，cookie 被浏览器限制时还能兜住；只对后端源发送，绝不泄露给外部 URL
    const apiTarget = isApiTarget(url)
    const pairToken = apiTarget ? getPairingToken() : ''
    const headers = new Headers(rest.headers ?? {})
    if (pairToken && !headers.has('X-Youhui-Token')) headers.set('X-Youhui-Token', pairToken)
    if (apiTarget && !headers.has('X-Yuhui-Client')) headers.set('X-Yuhui-Client', getClientId())

    // 默认禁用缓存：项目列表/详情/任务状态都是实时数据，不能用浏览器缓存里的旧响应
    const response = await fetch(url, {
      ...rest,
      credentials: rest.credentials ?? 'include',
      headers,
      signal,
      cache: rest.cache ?? 'no-store',
    })

    if (!response.ok && !silent) {
      const detail = await readErrorMessage(response)
      const hint = STATUS_HINT[response.status] ?? '请求失败'
      if (response.status === 401) {
        toast.error(
          label ?? '这台设备还没配对',
          detail || '请用电脑「设置 → 手机访问」里的二维码重新扫一次',
        )
      } else {
        toast.error(label ?? hint, detail ? `${response.status} · ${detail}` : `${response.status} · ${url}`)
      }
    }

    return response
  } catch (error) {
    const callerCancelled = Boolean(rest.signal?.aborted && !isTimedOut())
    const aborted = error instanceof Error && (error.name === 'AbortError' || /abort/i.test(error.message))
    if (!silent && !callerCancelled) {
      if (aborted) {
        toast.error(label ?? '请求超时', '后端长时间没有响应，请检查服务是否卡住')
      } else {
        const message = error instanceof Error ? error.message : String(error)
        toast.error(
          label ?? '后端未连接',
          `无法连接柚绘后端 ${API_BASE_URL}：${message}。服务可能正在启动，稍等几秒会自动恢复`,
        )
      }
    }
    throw error
  } finally {
    cleanup()
  }
}

/**
 * 取 JSON 的便捷封装：非 2xx 直接抛 HttpError，适合新写的 API 模块。
 * 约定：返回后端原始 JSON，不做 success/data 拆包。
 */
export async function apiJson<T = unknown>(input: string, init: ApiFetchOptions = {}): Promise<T> {
  const url = resolveApiUrl(input)
  const response = await apiFetch(input, init)

  if (!response.ok) {
    const detail = await readErrorMessage(response)
    throw new HttpError(
      detail || STATUS_HINT[response.status] || `请求失败 ${response.status}`,
      response.status,
      url,
    )
  }

  if (response.status === 204) return undefined as T

  const text = await response.text()
  if (!text) return undefined as T
  try {
    return JSON.parse(text) as T
  } catch {
    throw new HttpError('后端返回的不是合法 JSON', response.status, url, text.slice(0, 500))
  }
}

/** 带 JSON body 的 POST 快捷方法 */
export function apiPost<T = unknown>(input: string, body?: unknown, init: ApiFetchOptions = {}): Promise<T> {
  return apiJson<T>(input, {
    ...init,
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      ...(init.headers ?? {}),
    },
    body: body === undefined ? undefined : JSON.stringify(body),
  })
}
