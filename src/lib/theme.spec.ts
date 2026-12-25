import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import {
  DEFAULT_THEME,
  applyTheme,
  initTheme,
  normalizeStoredTheme,
  readStoredTheme,
} from './theme'

const UA_MOBILE =
  'Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0 Mobile Safari/537.36'
const UA_DESKTOP =
  'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0 Safari/537.36'

describe('theme migration', () => {
  beforeEach(() => {
    localStorage.clear()
    document.documentElement.className = ''
    document.documentElement.style.colorScheme = ''
  })

  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('默认主题是暗色', () => {
    expect(DEFAULT_THEME).toBe('dark')
  })

  it('旧版本未显式选择过的浅色统一迁移为暗色', () => {
    expect(normalizeStoredTheme({ theme: 'light' })).toBe('dark')
    expect(normalizeStoredTheme({ settings: { theme: 'light' } })).toBe('dark')
    expect(normalizeStoredTheme({ theme: 'light', themeSetByUser: false })).toBe('dark')
  })

  it('用户显式选择过的浅色保留', () => {
    expect(normalizeStoredTheme({ theme: 'light', themeSetByUser: true })).toBe('light')
    expect(normalizeStoredTheme({ settings: { theme: 'light', themeSetByUser: true } })).toBe('light')
  })

  it('暗色或空值都回退到默认暗色', () => {
    expect(normalizeStoredTheme({ theme: 'dark' })).toBe('dark')
    expect(normalizeStoredTheme({})).toBe('dark')
    expect(normalizeStoredTheme(null)).toBe('dark')
  })

  it('readStoredTheme 读取本地设置并迁移旧浅色', () => {
    expect(readStoredTheme()).toBe('dark')
    localStorage.setItem('youhui_settings', JSON.stringify({ theme: 'light' }))
    expect(readStoredTheme()).toBe('dark')
    localStorage.setItem('youhui_settings', JSON.stringify({ theme: 'light', themeSetByUser: true }))
    expect(readStoredTheme()).toBe('light')
  })

  it('readStoredTheme 兼容嵌套结构与损坏数据', () => {
    localStorage.setItem('youhui_settings', '{bad-json')
    localStorage.setItem('youhui-settings', JSON.stringify({ settings: { theme: 'dark' } }))
    expect(readStoredTheme()).toBe('dark')
    localStorage.setItem('youhui_settings', '{bad-json')
    localStorage.setItem('legacy', 'ignored')
    expect(readStoredTheme()).toBe('dark')
  })

  it('applyTheme 同步 html class 与 color-scheme，并清理 splash-light', () => {
    document.documentElement.classList.add('splash-light')
    applyTheme('dark')
    expect(document.documentElement.classList.contains('dark-mode')).toBe(true)
    expect(document.documentElement.classList.contains('splash-light')).toBe(false)
    expect(document.documentElement.style.colorScheme).toBe('dark')
    applyTheme('light')
    expect(document.documentElement.classList.contains('dark-mode')).toBe(false)
    expect(document.documentElement.classList.contains('splash-light')).toBe(true)
    expect(document.documentElement.style.colorScheme).toBe('light')
  })

  it('initTheme 在手机端强制暗色，即使本地存过显式浅色', () => {
    vi.spyOn(navigator, 'userAgent', 'get').mockReturnValue(UA_MOBILE)
    localStorage.setItem('youhui_settings', JSON.stringify({ theme: 'light', themeSetByUser: true }))
    initTheme()
    expect(document.documentElement.classList.contains('dark-mode')).toBe(true)
    expect(document.documentElement.style.colorScheme).toBe('dark')
  })

  it('initTheme 在电脑端遵循用户显式浅色', () => {
    vi.spyOn(navigator, 'userAgent', 'get').mockReturnValue(UA_DESKTOP)
    localStorage.setItem('youhui_settings', JSON.stringify({ theme: 'light', themeSetByUser: true }))
    initTheme()
    expect(document.documentElement.classList.contains('dark-mode')).toBe(false)
    expect(document.documentElement.style.colorScheme).toBe('light')
  })
})