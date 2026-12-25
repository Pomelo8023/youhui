/**
 * 主题应用层
 *
 * 关键约束：`.dark-mode` 必须挂在 <html> 上，而不是只挂在应用外壳上。
 * 原因：PomeloModal / Toast / PromptReviewDialog 都用 <Teleport to="body"> 渲染，
 * 它们在 app-shell 之外，只有把 class 挂到 html 上，全局的 `.dark-mode xxx`
 * 选择器和 CSS 变量才能作用到这些浮层。
 */

export type ThemeMode = 'light' | 'dark'

/** 默认暗色；旧版本默认浅色，未显式切换过的旧设置会被迁移成暗色 */
export const DEFAULT_THEME: ThemeMode = 'dark'
const STORAGE_KEYS = ['youhui_settings', 'youhui-settings', 'settings']

/** 判断是否为手机端（手机端统一使用暗色主题） */
export function isMobileClient(): boolean {
  try {
    const ua = navigator.userAgent || ''
    if (/Android|iPhone|iPad|iPod|Mobile|MicroMessenger/i.test(ua)) return true
    if ((location.hash || '').startsWith('#/m')) return true
    return window.innerWidth <= 820 && (navigator.maxTouchPoints || 0) > 1
  } catch {
    return false
  }
}

/** 解析主题：仅把用户显式选过的浅色当真，旧默认浅色自动视为暗色 */
export function normalizeStoredTheme(parsed: any): ThemeMode {
  const source = parsed?.settings && typeof parsed.settings === 'object' ? parsed.settings : parsed
  const theme = source?.theme
  if (theme === 'light' && source?.themeSetByUser === true) return 'light'
  return DEFAULT_THEME
}

/** 从本地存储读取主题，兼容扁平结构与旧版嵌套结构 */
export function readStoredTheme(): ThemeMode {
  for (const key of STORAGE_KEYS) {
    try {
      const raw = localStorage.getItem(key)
      if (!raw) continue
      const parsed = JSON.parse(raw)
      const source = parsed?.settings && typeof parsed.settings === 'object' ? parsed.settings : parsed
      if (source?.theme === 'dark' || source?.theme === 'light') return normalizeStoredTheme(parsed)
    } catch {
      // 单个 key 解析失败继续尝试下一个
    }
  }
  return DEFAULT_THEME
}

/** 把主题写到 <html>，同时同步 color-scheme（影响原生滚动条、输入框、右键菜单） */
export function applyTheme(theme: ThemeMode): void {
  const root = document.documentElement
  root.classList.toggle('dark-mode', theme === 'dark')
  // 首屏脚本可能给显式浅色加过 splash-light；切换回暗色时必须移除，避免暗色下残留浅色背景
  root.classList.toggle('splash-light', theme === 'light')
  root.style.colorScheme = theme === 'dark' ? 'dark' : 'light'
}

/** 应用启动前调用，避免首屏闪白；手机端始终暗色 */
export function initTheme(): void {
  applyTheme(isMobileClient() ? 'dark' : readStoredTheme())
}
