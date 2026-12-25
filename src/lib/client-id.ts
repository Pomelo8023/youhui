/**
 * 每个浏览器/设备一个稳定的客户端 ID，用于区分同步事件来源，避免自己触发自己。
 */
const KEY = 'youhui_client_id'

export function getClientId(): string {
  try {
    const saved = localStorage.getItem(KEY)
    if (saved) return saved
    const id = `web_${Date.now()}_${Math.random().toString(36).slice(2, 10)}`
    localStorage.setItem(KEY, id)
    return id
  } catch {
    return 'web_anonymous'
  }
}