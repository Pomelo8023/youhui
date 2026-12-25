/**
 * API客户端 - 基础配置、请求拦截、响应处理
 */

import { API_BASE_URL, apiFetch } from '../lib/api-base'

const BASE_URL = API_BASE_URL
const TIMEOUT = 30000

/** 通用API响应类型 */
export interface ApiResponse<T = unknown> {
  success: boolean
  data?: T
  message?: string
  error?: string
  code?: number
}

/** 分页响应类型 */
export interface PaginatedResponse<T> {
  items: T[]
  total: number
  page: number
  pageSize: number
}

/** API错误类 */
export class ApiError extends Error {
  status: number
  data?: unknown

  constructor(message: string, status: number, data?: unknown) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.data = data
  }
}

/** 请求参数类型 */
type RequestParams = Record<string, string | number | boolean | undefined | null>

async function request<T>(
  url: string,
  options: RequestInit = {},
  timeoutMs: number = TIMEOUT
): Promise<T> {
  try {
    const headers = new Headers(options.headers)
    // 仅 JSON 字符串 body 默认补 Content-Type；FormData 交给浏览器自动生成 multipart boundary；GET 不加以免多余 CORS 预检
    if (typeof options.body === 'string' && options.body && !headers.has('Content-Type')) {
      headers.set('Content-Type', 'application/json')
    }
    const response = await apiFetch(`${BASE_URL}${url}`, {
      ...options,
      headers,
      timeout: timeoutMs,
    })

    let data: unknown = null
    const text = response.status === 204 ? '' : await response.text()
    if (text) {
      try {
        data = JSON.parse(text)
      } catch {
        data = text
      }
    }

    if (!response.ok) {
      const detail = (data as { detail?: unknown } | null)?.detail
      throw new ApiError(
        typeof detail === 'string' && detail ? detail : `请求失败: ${response.status}`,
        response.status,
        data
      )
    }

    return data as T
  } catch (error) {
    if (error instanceof ApiError) throw error
    const message = error instanceof Error ? error.message : '网络错误'
    if (error instanceof Error && (error.name === 'AbortError' || /timeout|timed out/i.test(message))) {
      throw new ApiError('请求超时', 408)
    }
    throw new ApiError(message || '网络错误', 0)
  }
}

export const apiClient = {
  get<T>(url: string, params?: RequestParams): Promise<T> {
    let fullUrl = url
    if (params) {
      const searchParams = new URLSearchParams()
      Object.entries(params).forEach(([key, value]) => {
        if (value !== undefined && value !== null) {
          searchParams.append(key, String(value))
        }
      })
      const queryString = searchParams.toString()
      if (queryString) {
        fullUrl += `?${queryString}`
      }
    }
    return request<T>(fullUrl, { method: 'GET' })
  },

  post<T>(url: string, data?: unknown, timeoutMs?: number): Promise<T> {
    return request<T>(url, {
      method: 'POST',
      body: data !== undefined ? JSON.stringify(data) : undefined,
    }, timeoutMs)
  },

  put<T>(url: string, data?: unknown): Promise<T> {
    return request<T>(url, {
      method: 'PUT',
      body: data !== undefined ? JSON.stringify(data) : undefined,
    })
  },

  delete<T>(url: string): Promise<T> {
    return request<T>(url, { method: 'DELETE' })
  },

  /** 上传文件 */
  upload<T>(url: string, formData: FormData): Promise<T> {
    return request<T>(url, {
      method: 'POST',
      body: formData,
      headers: {}, // 让浏览器自动设置Content-Type
    })
  },
}

export default apiClient
