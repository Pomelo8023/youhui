/**
 * 柚绘 - API 基础配置与端点表
 *
 * 常量本身放在 api-config.ts（无依赖），这里只做本地引用 + 对外统一出口，
 * 顺便把统一网络层 apiFetch / apiJson 从这里再导出，页面只需认这一个模块。
 */

import { API_BASE_URL, API_TIMEOUT } from './api-config'
import { apiFetch } from '../api/http'

export { API_BASE_URL, WS_BASE_URL, API_TIMEOUT, DEFAULT_HEADERS } from './api-config'
export { apiFetch, apiJson, HttpError } from '../api/http'
export type { ApiFetchOptions } from '../api/http'

// API端点
export const API_ENDPOINTS = {
  // 健康检查
  HEALTH: '/health',
  CONFIG: '/config',

  // 模型管理
  MODELS: '/models',
  MODEL_CAPABILITIES: (modelId: string) => `/models/${modelId}/capabilities`,
  MODEL_ENABLE: (modelId: string) => `/models/${modelId}/enable`,
  MODEL_DISABLE: (modelId: string) => `/models/${modelId}/disable`,
  MODEL_STATS: '/models/stats/summary',

  // 生成任务
  GENERATE: '/generate',
  GENERATE_STATUS: (taskId: string) => `/generate/${taskId}/status`,

  // 工作流管理
  WORKFLOWS: '/workflows',
  WORKFLOW: (workflowId: string) => `/workflows/${workflowId}`,
  WORKFLOW_TEST: (workflowId: string) => `/workflows/${workflowId}/test`,
  WORKFLOW_IMPORT: '/workflows/import',
  WORKFLOW_DELETE: (workflowId: string) => `/workflows/${workflowId}`,
  WORKFLOW_STATS: '/workflows/stats',

  // 视频合成
  VIDEO_COMPOSE: '/video-compose/compose',
  VIDEO_COMPOSE_STATUS: '/video-compose/status',
  VIDEO_FFMPEG_CHECK: '/video-compose/status',

  // WebSocket
  WS: '/ws',

  // 创作工具（智能分镜、项目管理、模板库、视频编辑、批量导出）
  STORYBOARD_GENERATE: '/creative/storyboard/generate',
  STORYBOARD_PARSE: '/creative/storyboard/parse',
  PROJECTS: '/creative/projects',
  PROJECT_CREATE: '/creative/projects/create',
  PROJECT_SAVE: '/creative/projects/save',
  PROJECT: (projectId: string) => `/creative/projects/${projectId}`,
  PROJECT_VERSION_CREATE: (projectId: string) => `/creative/projects/${projectId}/versions/create`,
  PROJECT_VERSION_RESTORE: (projectId: string, versionIndex: number) => `/creative/projects/${projectId}/versions/${versionIndex}/restore`,
  TEMPLATES: '/creative/templates',
  TEMPLATE: (templateId: string) => `/creative/templates/${templateId}`,
  TEMPLATE_CREATE: '/creative/templates/create',
  VIDEO_SPEED: '/creative/video/speed',
  VIDEO_TRIM: '/creative/video/trim',
  VIDEO_CONCAT: '/creative/video/concat',
  VIDEO_INFO: '/creative/video/info',
  EXPORT_PROJECT: (projectId: string) => `/creative/export/project/${projectId}`,
  KEYFRAMES_SUPPORTED: '/creative/keyframes/supported',
  MOTION_TRANSFER_SUPPORTED: '/creative/motion-transfer/supported',

  // 高级功能（视频扩展、对口型、转场、字幕、音频生成）
  ADVANCED_CAPABILITIES: '/advanced/capabilities',
  TRANSITIONS: '/advanced/transitions',
  CAMERA_MOVEMENTS: '/advanced/camera-movements',
  VIDEO_EXTEND: '/advanced/video/extend',
  LIP_SYNC: '/advanced/lip-sync',
  SUBTITLES_GENERATE: '/advanced/subtitles/generate',
  AUDIO_GENERATE: '/advanced/audio/generate',
  COMPOSE_WITH_TRANSITION: '/advanced/compose/with-transition',
} as const

// API请求方法
export type ApiMethod = 'GET' | 'POST' | 'PUT' | 'DELETE' | 'PATCH'

// API请求选项
export interface ApiRequestOptions {
  method?: ApiMethod
  headers?: Record<string, string>
  body?: any
  params?: Record<string, any>
  timeout?: number
  signal?: AbortSignal
}

// API响应
export interface ApiResponse<T = any> {
  ok: boolean
  status: number
  statusText: string
  data: T
  headers: Headers
}

// 构建完整URL
export function buildUrl(endpoint: string, params?: Record<string, any>): string {
  let url = `${API_BASE_URL}${endpoint}`
  
  if (params) {
    const searchParams = new URLSearchParams()
    Object.entries(params).forEach(([key, value]) => {
      if (value !== undefined && value !== null) {
        searchParams.append(key, String(value))
      }
    })
    const queryString = searchParams.toString()
    if (queryString) {
      url += `?${queryString}`
    }
  }
  
  return url
}

// 通用API请求：统一委托给 apiFetch（自动带配对令牌/header、no-store、同源 cookie 与干净的超时清理），
// 默认不弹全局 toast（保持上层 api-creative / api-services 自己的错误文案与返回结构约定）。
export async function apiRequest<T = any>(
  endpoint: string,
  options: ApiRequestOptions = {}
): Promise<ApiResponse<T>> {
  const {
    method = 'GET',
    headers = {},
    body,
    params,
    timeout = API_TIMEOUT,
    signal,
  } = options

  const url = buildUrl(endpoint, params)
  const isRawBody =
    typeof body === 'string' ||
    (typeof FormData !== 'undefined' && body instanceof FormData) ||
    (typeof Blob !== 'undefined' && body instanceof Blob) ||
    (typeof ArrayBuffer !== 'undefined' && body instanceof ArrayBuffer) ||
    (typeof URLSearchParams !== 'undefined' && body instanceof URLSearchParams)
  const hasBody = body !== undefined && body !== null
  const finalBody = !hasBody ? undefined : isRawBody ? body : JSON.stringify(body)
  const finalHeaders = new Headers(headers)
  if (hasBody && !isRawBody && !finalHeaders.has('Content-Type')) {
    finalHeaders.set('Content-Type', 'application/json')
  }

  const response = await apiFetch(url, {
    method,
    headers: finalHeaders,
    body: finalBody as BodyInit | undefined,
    timeout,
    signal,
    silent: true,
  })

  const contentType = response.headers.get('content-type') || ''
  let data: any
  if (response.status === 204) {
    data = undefined
  } else {
    const text = await response.text()
    if (contentType.includes('application/json') || text.trim().startsWith('{') || text.trim().startsWith('[')) {
      try {
        data = text ? JSON.parse(text) : undefined
      } catch {
        data = text
      }
    } else {
      data = text
    }
  }

  return {
    ok: response.ok,
    status: response.status,
    statusText: response.statusText,
    data,
    headers: response.headers,
  }
}
