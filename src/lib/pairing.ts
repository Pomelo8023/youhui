/**
 * 柚绘 - 手机配对
 *
 * 手机扫码打开的地址形如 http://192.168.x.x:8001/?t=<令牌>，
 * 这里把令牌换成一个长期 cookie（后端 /auth/session 设置），
 * 之后 fetch / <img> / <video> / WebSocket 都自动带上，无需每个组件改造。
 */

import { API_BASE_URL } from './api-config'

const STORAGE_KEY = 'youhui_pair_token'

export function getPairingToken(): string {
  try {
    const token = sessionStorage.getItem(STORAGE_KEY) || ''
    // 清理旧版本落在 localStorage 的持久令牌，避免被数据备份/localStorage 读取带走
    const legacy = localStorage.getItem(STORAGE_KEY)
    if (legacy) {
      if (!token) sessionStorage.setItem(STORAGE_KEY, legacy)
      localStorage.removeItem(STORAGE_KEY)
    }
    return token || legacy || ''
  } catch {
    return ''
  }
}

export function clearPairingToken(): void {
  try {
    sessionStorage.removeItem(STORAGE_KEY)
    localStorage.removeItem(STORAGE_KEY)
  } catch {
    /* ignore */
  }
}

/** 从地址栏抠出 ?t=，并把它从地址里抹掉，避免被截图/收藏带出去 */
function takeTokenFromUrl(): string {
  try {
    const url = new URL(window.location.href)
    const token = url.searchParams.get('t') || url.searchParams.get('token') || ''
    if (!token) return ''
    url.searchParams.delete('t')
    url.searchParams.delete('token')
    const next = `${url.pathname}${url.search}${url.hash}`
    window.history.replaceState({}, '', next || '/')
    return token
  } catch {
    return ''
  }
}

/** 启动时调用：有配对令牌就换 cookie；没有就什么都不做（本机本来就不用配对） */
export async function initPairing(): Promise<void> {
  const token = takeTokenFromUrl()
  if (!token) return
  const base = API_BASE_URL.replace(/\/+$/, '')
  try {
    const res = await fetch(`${base}/auth/session?t=${encodeURIComponent(token)}`, {
      credentials: 'include',
    })
    if (res.ok) {
      try {
        // 仅放 sessionStorage（关标签页即清），长期凭据由后端 HttpOnly cookie 承载
        sessionStorage.setItem(STORAGE_KEY, token)
        localStorage.removeItem(STORAGE_KEY)
      } catch {
        /* 隐私模式下写不进也不影响，cookie 已经生效 */
      }
    } else {
      clearPairingToken()
    }
  } catch {
    // 后端没起：页面自己的错误提示会兜底
  }
}

const LOCAL_HOSTS = new Set(['localhost', '127.0.0.1', '::1', ''])

/** 这台设备是否还没配对：本机永远 false；局域网设备探一次受保护接口 */
export async function isUnpaired(): Promise<boolean> {
  if (LOCAL_HOSTS.has(window.location.hostname) || /^127\./.test(window.location.hostname)) return false
  try {
    const res = await fetch(`${API_BASE_URL.replace(/\/+$/, '')}/projects`, {
      credentials: 'include',
      headers: getPairingToken() ? { 'X-Youhui-Token': getPairingToken() } : {},
    })
    return res.status === 401
  } catch {
    return false // 连不上是另一回事，交给页面自己的错误提示
  }
}

/** 未配对时的整页提示：暗色 + 品牌花朵 logo（与全局默认暗色一致） */
export function renderPairingNotice(mount: HTMLElement): void {
  mount.innerHTML = `
    <div style="min-height:100vh;display:flex;align-items:center;justify-content:center;
                background:#171A14;color:#ECEEE8;padding:24px;
                font-family:-apple-system,'Segoe UI','Microsoft YaHei',sans-serif">
      <div style="max-width:320px;text-align:center;background:#1F231B;border:1px solid #323A2B;border-radius:20px;padding:32px 26px">
        <img src="/logo.svg" alt="柚绘" style="width:64px;height:64px;margin:0 auto 18px;display:block;object-fit:contain" />
        <h1 style="font-size:18px;margin:0 0 10px;font-weight:600">这台设备还没配对</h1>
        <p style="font-size:13px;line-height:1.7;color:#A5AC9B;margin:0 0 22px">
          打开电脑上的「设置 → 手机访问」，用手机扫一次二维码即可。
          直接输入地址打不开是正常的，配对码在二维码里。
        </p>
        <button onclick="location.reload()"
                style="padding:10px 20px;border:none;border-radius:12px;background:#8AAE3C;
                       color:#141810;font-weight:600;font-size:14px;cursor:pointer">我扫过码了，重新加载</button>
      </div>
    </div>`
}

