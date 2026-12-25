/**
 * 柚绘 - 全局轻量提示（Toast）
 *
 * 无第三方依赖，直接操作 DOM，供各页面/组件/网络层共享。
 * 这是全项目唯一的提示出口，禁止在业务代码里再写 alert()。
 *
 * 用法：
 *   toast.show('提示内容')                  // 兼容旧写法，自动判级别
 *   toast.success('已保存')
 *   toast.error('生成失败', 'ComfyUI 返回 500')
 */

export type ToastLevel = 'success' | 'error' | 'warning' | 'info'

export interface ToastOptions {
  /** 显示时长（毫秒），默认按级别取 2600~5000 */
  duration?: number
}

const DEFAULT_DURATION: Record<ToastLevel, number> = {
  success: 2600,
  info: 2600,
  warning: 4000,
  error: 5000,
}

const BORDER_COLOR: Record<ToastLevel, string> = {
  success: '#8AAE3C',
  info: '#4A90D9',
  warning: '#E8A838',
  error: '#C25E1A',
}

/** 同一提示的抑制窗口，避免一次批量失败刷出几十条重复提示 */
const DEDUPE_WINDOW = 1200
const recent = new Map<string, number>()

function shouldSuppress(key: string): boolean {
  const now = Date.now()
  if (recent.size > 80) {
    for (const [k, ts] of recent) {
      if (now - ts > DEDUPE_WINDOW) recent.delete(k)
    }
  }
  const last = recent.get(key)
  if (last !== undefined && now - last < DEDUPE_WINDOW) return true
  recent.set(key, now)
  return false
}

const ERROR_HINTS = [
  '失败', '错误', '异常', '出错', '无法', '不能', '不存在', '无效', '超时',
  '不足', '未找到', '未安装', '未连接', '拒绝', '不支持', '请先', '请输入',
  '请选择', 'error', 'failed', 'invalid', 'not found',
]

const WARN_HINTS = ['警告', '注意', '已取消', '已停止', '为空', '没有', '尚未']

const SUCCESS_HINTS = ['成功', '完成', '已保存', '已复制', '已删除', '已导出', '已导入', '已添加', '已应用']

/** 按文案推断提示级别，让旧代码不用区分级别也能显示对颜色 */
export function inferLevel(text: string): ToastLevel {
  const raw = String(text ?? '')
  const lower = raw.toLowerCase()
  if (ERROR_HINTS.some((h) => lower.includes(h))) return 'error'
  if (WARN_HINTS.some((h) => raw.includes(h))) return 'warning'
  if (SUCCESS_HINTS.some((h) => raw.includes(h))) return 'success'
  return 'info'
}

function ensureHost(): HTMLElement | null {
  if (typeof document === 'undefined') return null

  let host = document.getElementById('yh-toast-host')
  if (!host) {
    host = document.createElement('div')
    host.id = 'yh-toast-host'
    host.style.cssText =
      'position:fixed;left:50%;top:48px;transform:translateX(-50%);z-index:9999;' +
      'display:flex;flex-direction:column;gap:8px;align-items:center;pointer-events:none'
    document.body.appendChild(host)
  }
  return host
}

function render(level: ToastLevel, title: string, message?: string, duration?: number): void {
  const text = message ? `${title}\n${message}` : title
  if (!text.trim()) return
  if (shouldSuppress(`${level}|${text}`)) return

  const host = ensureHost()
  if (!host) return

  const item = document.createElement('div')
  item.className = `yh-toast yh-toast-${level}`
  item.setAttribute('role', level === 'error' ? 'alert' : 'status')
  item.textContent = text
  item.style.cssText =
    `max-width:70vw;padding:10px 16px;border-radius:10px;background:rgba(35,38,32,.94);` +
    `color:#fff;font-size:13px;line-height:1.5;white-space:pre-wrap;word-break:break-word;` +
    `border-left:3px solid ${BORDER_COLOR[level]};` +
    `box-shadow:0 6px 20px rgba(0,0,0,.18);opacity:0;transform:translateY(-6px);` +
    `transition:opacity .18s,transform .18s`
  host.appendChild(item)

  requestAnimationFrame(() => {
    item.style.opacity = '1'
    item.style.transform = 'translateY(0)'
  })

  setTimeout(() => {
    item.style.opacity = '0'
    item.style.transform = 'translateY(-6px)'
    setTimeout(() => item.remove(), 240)
  }, duration ?? DEFAULT_DURATION[level])
}

export const toast = {
  /** 兼容旧写法：只给一段文字，自动按内容判级别 */
  show(message: unknown, duration?: number) {
    const text = String(message ?? '')
    render(inferLevel(text), text, undefined, duration)
  },

  success(title: string, message?: string, duration?: number) {
    render('success', title, message, duration)
  },

  error(title: string, message?: string, duration?: number) {
    render('error', title, message, duration)
  },

  warning(title: string, message?: string, duration?: number) {
    render('warning', title, message, duration)
  },

  info(title: string, message?: string, duration?: number) {
    render('info', title, message, duration)
  },

  /** 替换 alert() 的入口：语义靠文案推断，不必改调用方逻辑 */
  notify(title: string, message?: string) {
    render(inferLevel(`${title}${message ?? ''}`), title, message)
  },

  /** 单元测试用：清空提示去重窗口 */
  __resetDedupe() {
    recent.clear()
  },
}

export default toast
