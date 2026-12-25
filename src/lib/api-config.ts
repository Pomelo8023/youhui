/**
 * 柚绘 - API 常量（无依赖，避免 api-base / api-http 互相 import 形成环）
 */

/**
 * 解析后端地址：
 * - 桌面壳（tauri.localhost）和本机浏览器 → 127.0.0.1
 * - 手机等设备用局域网 IP 打开页面 → 跟页面同源，否则会去连手机自己的 127.0.0.1
 */
function resolveApiBaseUrl(): string {
  const fromEnv = import.meta.env.VITE_API_BASE_URL
  if (fromEnv) return fromEnv

  if (typeof window === 'undefined' || !window.location) return 'http://127.0.0.1:8001'

  const host = window.location.hostname
  const isDesktopShell = '__TAURI_INTERNALS__' in window
  if (isDesktopShell || !host || host === 'localhost' || host === '127.0.0.1' || host === 'tauri.localhost') {
    return 'http://127.0.0.1:8001'
  }
  // 手机访问：同源即可，后端已经在同一端口挂了页面
  return window.location.origin
}

/** API 基础地址：打包后默认连本机后端，可用 VITE_API_BASE_URL 覆盖 */
export const API_BASE_URL = resolveApiBaseUrl()

/** WebSocket 基础地址（把 http 换成 ws） */
export const WS_BASE_URL = API_BASE_URL.replace(/^http/, 'ws')

/** 默认请求超时（毫秒） */
export const API_TIMEOUT = 30000

/** 默认请求头 */
export const DEFAULT_HEADERS: Record<string, string> = {
  'Content-Type': 'application/json',
}
