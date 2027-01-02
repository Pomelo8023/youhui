import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { API_BASE_URL } from '../lib/api-config'
import { apiFetch } from './http'
import { apiRequest } from '../lib/api-base'
import { apiClient } from './client'
import { getPairingToken } from '../lib/pairing'
import { toast } from '../lib/toast'

const PAIR_KEY = 'youhui_pair_token'

describe('网络安全层回归', () => {
  let fetchMock: ReturnType<typeof vi.fn>

  beforeEach(() => {
    fetchMock = vi.fn()
    vi.stubGlobal('fetch', fetchMock)
    localStorage.removeItem(PAIR_KEY)
    sessionStorage.removeItem(PAIR_KEY)
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
    localStorage.removeItem(PAIR_KEY)
    sessionStorage.removeItem(PAIR_KEY)
  })

  it('配对令牌优先只存 sessionStorage，旧的 localStorage 副本会被清理', () => {
    localStorage.setItem(PAIR_KEY, 'legacy-token')
    expect(getPairingToken()).toBe('legacy-token')
    expect(localStorage.getItem(PAIR_KEY)).toBeNull()
    expect(sessionStorage.getItem(PAIR_KEY)).toBe('legacy-token')
  })

  it('配对令牌只发给后端源，绝不随外部 URL 泄露', async () => {
    sessionStorage.setItem(PAIR_KEY, 'secret-pair-token')
    fetchMock.mockResolvedValue(new Response('{}', { status: 200, headers: { 'Content-Type': 'application/json' } }))

    await apiFetch('/projects', { silent: true })
    const sameHeaders = new Headers(fetchMock.mock.calls[0][1].headers)
    expect(sameHeaders.get('X-Youhui-Token')).toBe('secret-pair-token')

    await apiFetch('https://cdn.other.example.com/v.mp4', { silent: true })
    const extHeaders = new Headers(fetchMock.mock.calls[1][1].headers)
    expect(extHeaders.get('X-Youhui-Token')).toBeNull()
    expect(extHeaders.get('X-Yuhui-Client')).toBeNull()
  })

  it('apiRequest 统一走配对 header 且不重复 JSON 编码 body、GET 不强加 Content-Type', async () => {
    sessionStorage.setItem(PAIR_KEY, 'pair-abc')
    fetchMock
      .mockResolvedValueOnce(new Response(JSON.stringify({ success: true, data: { id: 1 } }), {
        status: 200, headers: { 'Content-Type': 'application/json' },
      }))
      .mockResolvedValueOnce(new Response(JSON.stringify({ ok: true }), {
        status: 200, headers: { 'Content-Type': 'application/json' },
      }))

    const getRes = await apiRequest('/creative/projects')
    expect(getRes.ok).toBe(true)
    expect(getRes.data).toEqual({ success: true, data: { id: 1 } })
    const getInit = fetchMock.mock.calls[0][1]
    expect(getInit.body).toBeUndefined()
    expect(new Headers(getInit.headers).get('Content-Type')).toBeNull()
    expect(new Headers(getInit.headers).get('X-Youhui-Token')).toBe('pair-abc')

    await apiRequest('/workflows/import', { method: 'POST', body: { name: '测试', a: 1 } })
    const postInit = fetchMock.mock.calls[1][1]
    expect(postInit.body).toBe(JSON.stringify({ name: '测试', a: 1 }))
    expect(new Headers(postInit.headers).get('Content-Type')).toBe('application/json')
  })

  it('apiClient FormData 上传不覆盖 multipart Content-Type，204 空响应不报错', async () => {
    fetchMock
      .mockResolvedValueOnce(new Response(JSON.stringify({ ok: 1 }), {
        status: 200, headers: { 'Content-Type': 'application/json' },
      }))
      .mockResolvedValueOnce(new Response(null, { status: 204 }))

    const fd = new FormData()
    fd.append('file', new Blob(['abc']), 'a.txt')
    const up = await apiClient.upload('/upload', fd)
    expect(up).toEqual({ ok: 1 })
    const ct = new Headers(fetchMock.mock.calls[0][1].headers).get('Content-Type')
    expect(ct === null || ct.includes('multipart/form-data')).toBe(true)

    const del = await apiClient.delete('/item/1')
    expect(del).toBeNull()
  })

  it('外部 signal 完成后移除监听，调用方主动取消不弹“请求超时”误报', async () => {
    const ctrl = new AbortController()
    const removeSpy = vi.spyOn(ctrl.signal, 'removeEventListener')
    fetchMock.mockResolvedValueOnce(new Response('ok'))
    await apiFetch('/fast', { timeout: 5000, signal: ctrl.signal, silent: false })
    expect(removeSpy).toHaveBeenCalledWith('abort', expect.any(Function))

    const errSpy = vi.spyOn(toast, 'error')
    fetchMock.mockImplementationOnce((_u, init: RequestInit) =>
      new Promise((_resolve, reject) => {
        init.signal?.addEventListener('abort', () => reject(new DOMException('Aborted', 'AbortError')))
      })
    )
    const ext = new AbortController()
    const p = apiFetch('/cancel', { timeout: 5000, signal: ext.signal })
    ext.abort()
    await expect(p).rejects.toBeTruthy()
    expect(errSpy).not.toHaveBeenCalled()
    expect(API_BASE_URL.length).toBeGreaterThan(0)
  })

  it('二进制错误响应不读 body 进内存', async () => {
    fetchMock.mockResolvedValueOnce(
      new Response(new Uint8Array(1024 * 1024), {
        status: 500,
        headers: { 'Content-Type': 'video/mp4' },
      })
    )
    const errSpy = vi.spyOn(toast, 'error').mockImplementation(() => {})
    const res = await apiFetch('/bad-video')
    expect(res.ok).toBe(false)
    expect(errSpy).toHaveBeenCalledTimes(1)
  })
})
