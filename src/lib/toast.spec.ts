import { beforeEach, describe, expect, it } from 'vitest'
import { inferLevel, toast } from './toast'

function host(): HTMLElement {
  return document.getElementById('yh-toast-host') as HTMLElement
}

function visibleToasts(): HTMLElement[] {
  return Array.from(document.querySelectorAll('.yh-toast')) as HTMLElement[]
}

describe('inferLevel', () => {
  it('失败类文案判为 error', () => {
    expect(inferLevel('生成失败: 500')).toBe('error')
    expect(inferLevel('无法连接后端')).toBe('error')
    expect(inferLevel('请先选择镜头')).toBe('error')
    expect(inferLevel('Request failed')).toBe('error')
  })

  it('成功类文案判为 success', () => {
    expect(inferLevel('已保存')).toBe('success')
    expect(inferLevel('项目已保存')).toBe('success')
    expect(inferLevel('导出完成')).toBe('success')
  })

  it('提醒类文案判为 warning', () => {
    expect(inferLevel('已取消生成')).toBe('warning')
    expect(inferLevel('没有镜头可以生成')).toBe('warning')
  })

  it('其余归为 info', () => {
    expect(inferLevel('视频预览')).toBe('info')
  })
})

describe('toast 渲染与去重', () => {
  beforeEach(() => {
    toast.__resetDedupe()
    const el = host()
    if (el) el.innerHTML = ''
  })

  it('渲染到统一容器并带级别样式', () => {
    toast.error('生成失败', 'ComfyUI 返回 500')
    const items = visibleToasts()
    expect(items).toHaveLength(1)
    expect(items[0].className).toContain('yh-toast-error')
    expect(items[0].textContent).toContain('生成失败')
    expect(items[0].textContent).toContain('ComfyUI 返回 500')
  })

  it('同一条提示在窗口内只出现一次', () => {
    toast.show('批量生成失败')
    toast.show('批量生成失败')
    toast.show('批量生成失败')
    expect(visibleToasts()).toHaveLength(1)
  })

  it('不同内容的提示互不影响', () => {
    toast.success('已保存')
    toast.error('保存失败')
    expect(visibleToasts()).toHaveLength(2)
  })

  it('空提示不渲染', () => {
    toast.show('')
    toast.show('   ')
    expect(visibleToasts()).toHaveLength(0)
  })

  it('show 会自动判级别', () => {
    toast.show('导入失败')
    expect(visibleToasts()[0].className).toContain('yh-toast-error')
  })
})
