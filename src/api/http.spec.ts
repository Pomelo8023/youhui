import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { API_BASE_URL } from '../lib/api-config'
import { apiFetch, apiJson, apiPost, HttpError, resolveApiUrl, resolveMediaUrl } from './http'
import { toast } from '../lib/toast'

describe('resolveApiUrl', () => {
  it('给相对路径补后端地址', () => {
    expect(resolveApiUrl('/models')).toBe(`${API_BASE_URL}/models`)
    expect(resolveApiUrl('models')).toBe(`${API_BASE_URL}/models`)
  })

  it('绝对地址与特种协议原样返回', () => {
    expect(resolveApiUrl('http://127.0.0.1:9000/x')).toBe('http://127.0.0.1:9000/x')
    expect(resolveApiUrl('blob:abc')).toBe('blob:abc')
    expect(resolveApiUrl('data:text/plain,hi')).toBe('data:text/plain,hi')
  })
})

describe('resolveMediaUrl', () => {
  it('后端媒体相对路径补成 API 绝对地址', () => {
    expect(resolveMediaUrl('/data/a.mp4')).toBe(`${API_BASE_URL}/data/a.mp4`)
    expect(resolveMediaUrl('data/a.png')).toBe(`${API_BASE_URL}/data/a.png`)
  })

  it('线上地址与特种协议原样返回', () => {
    expect(resolveMediaUrl('https://cdn.example.com/a.mp4')).toBe('https://cdn.example.com/a.mp4')
    expect(resolveMediaUrl('data:image/png;base64,xxx')).toBe('data:image/png;base64,xxx')
    expect(resolveMediaUrl('blob:abc')).toBe('blob:abc')
    expect(resolveMediaUrl('file:///C:/a.png')).toBe('file:///C:/a.png')
  })

  it('Windows 本地路径转 file 协议，空值返回空串', () => {
    expect(resolveMediaUrl('C:\\out\\a.png')).toBe('file:///C:/out/a.png')
    expect(resolveMediaUrl('\\\\nas\\share\\a.png')).toBe('file://nas/share/a.png')
    expect(resolveMediaUrl('')).toBe('')
    expect(resolveMediaUrl(undefined as unknown as string)).toBe('')
  })
})

describe('apiFetch', () => {
  let errorSpy: ReturnType<typeof vi.spyOn>

  beforeEach(() => {
    errorSpy = vi.spyOn(toast, 'error').mockImplementation(() => {})
  })

  afterEach(() => {
    vi.restoreAllMocks()
    vi.unstubAllGlobals()
  })

  it('成功时透传 Response，且不弹错误', async () => {
    const response = new Response(JSON.stringify({ ok: 1 }), { status: 200 })
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(response))

    const res = await apiFetch('/health')
    expect(res.status).toBe(200)
    expect(await res.json()).toEqual({ ok: 1 })
    expect(errorSpy).not.toHaveBeenCalled()
  })

  it('默认以 no-store 请求，避免项目列表/详情命中旧缓存', async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response('{}', { status: 200 }))
    vi.stubGlobal('fetch', fetchMock)

    await apiFetch('/creative/projects')
    expect(fetchMock.mock.calls[0][1]).toMatchObject({ cache: 'no-store' })

    await apiFetch('/creative/projects', { cache: 'default' })
    expect(fetchMock.mock.calls[1][1]).toMatchObject({ cache: 'default' })
  })

  it('非 2xx 时仍返回 Response，但会弹一次提示', async () => {
    const response = new Response(JSON.stringify({ detail: '工作流不存在' }), { status: 404 })
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(response))

    const res = await apiFetch('/workflows/nope')
    expect(res.status).toBe(404)
    expect(errorSpy).toHaveBeenCalledTimes(1)
    expect(errorSpy.mock.calls[0][0]).toBe('接口不存在')
    expect(String(errorSpy.mock.calls[0][1])).toContain('工作流不存在')
  })

  it('silent 时不打扰用户', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response('', { status: 500 })))
    await apiFetch('/queue/stats', { silent: true })
    expect(errorSpy).not.toHaveBeenCalled()
  })

  it('网络错误会抛出并提示后端未连接', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('Failed to fetch')))
    await expect(apiFetch('/health')).rejects.toThrow('Failed to fetch')
    expect(errorSpy.mock.calls[0][0]).toBe('后端未连接')
  })

  it('超时会中断请求', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn((_url: string, init: RequestInit) => {
        return new Promise((_resolve, reject) => {
          init.signal?.addEventListener('abort', () => {
            const err = new Error('aborted')
            err.name = 'AbortError'
            reject(err)
          })
        })
      }),
    )

    await expect(apiFetch('/generate/long', { timeout: 10 })).rejects.toThrow()
    expect(errorSpy.mock.calls[0][0]).toBe('请求超时')
  })

  it('不传 timeout 时不打断长任务', async () => {
    const fetchSpy = vi.fn().mockResolvedValue(new Response('{}', { status: 200 }))
    vi.stubGlobal('fetch', fetchSpy)

    await apiFetch('/video-compose/jobs', { method: 'POST' })
    expect(fetchSpy.mock.calls[0][1].signal).toBeUndefined()
  })
})

describe('apiJson / apiPost', () => {
  afterEach(() => {
    vi.restoreAllMocks()
    vi.unstubAllGlobals()
  })

  it('解析 JSON', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response('{"total":147}', { status: 200 })))
    await expect(apiJson('/workflows/structured')).resolves.toEqual({ total: 147 })
  })

  it('204 返回 undefined', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(null, { status: 204 })))
    await expect(apiJson('/workflows/x')).resolves.toBeUndefined()
  })

  it('非 2xx 抛 HttpError 并带状态码', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(new Response(JSON.stringify({ detail: '参数错误' }), { status: 422 })),
    )
    const err = (await apiJson('/generate').catch((e) => e)) as HttpError
    expect(err).toBeInstanceOf(HttpError)
    expect(err.status).toBe(422)
    expect(err.message).toBe('参数错误')
  })

  it('返回非 JSON 时报错而不是静默成功', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response('<html>oops</html>', { status: 200 })))
    await expect(apiJson('/health')).rejects.toBeInstanceOf(HttpError)
  })

  it('apiPost 自动加 JSON 头与 body', async () => {
    const fetchSpy = vi.fn().mockResolvedValue(new Response('{"ok":true}', { status: 200 }))
    vi.stubGlobal('fetch', fetchSpy)

    await apiPost('/workflows/parse', { name: 'x' })
    const init = fetchSpy.mock.calls[0][1] as RequestInit
    expect(init.method).toBe('POST')
    expect(new Headers(init.headers).get('Content-Type')).toBe('application/json')
    expect(init.body).toBe('{"name":"x"}')
  })
})

