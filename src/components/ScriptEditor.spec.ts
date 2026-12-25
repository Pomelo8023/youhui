/**
 * 剧本编辑器（Tiptap）的挂载测试
 *
 * 重点不是样式，而是三个会真的坏掉的地方：
 * ① 编辑器能不能挂起来（Tiptap 3 + Vue 3 组合最容易在这里炸）
 * ② 引用节点是不是真的带 assetId，而且序列化回文本不丢
 * ③ 外部改文本（新建/导入/切项目）能不能同步进编辑器
 */
import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import { nextTick } from 'vue'
import ScriptEditor from './ScriptEditor.vue'

const characters = [{ id: 'c1', name: '林晚', avatar: '' }]
const scenes = [{ id: 's1', name: '天台' }]
const voices = [{ id: 'v1', name: '清冷女王音', voiceId: 'female_cold' }]

function mountEditor(text = '') {
  return mount(ScriptEditor, {
    props: { modelValue: text, characters, scenes, voices, minHeight: 200 },
    attachTo: document.body,
  })
}

describe('ScriptEditor', () => {
  it('能挂载并渲染出内容', async () => {
    const w = mountEditor('@[林晚](char:c1)：你终于来了。')
    await nextTick()
    const ref = w.find('.se-ref')
    expect(ref.exists()).toBe(true)
    expect(ref.attributes('data-id')).toBe('c1')
    expect(ref.attributes('data-kind')).toBe('char')
    expect(ref.text()).toContain('@林晚')
    w.unmount()
  })

  it('引用被渲染成对应颜色的分类', async () => {
    const w = mountEditor('@[天台](scene:s1) @[清冷女王音](voice:v1)')
    await nextTick()
    expect(w.find('.se-ref--scene').exists()).toBe(true)
    expect(w.find('.se-ref--voice').exists()).toBe(true)
    w.unmount()
  })

  it('外部改文本会同步进编辑器（不打断输入靠这层判断）', async () => {
    const w = mountEditor('第一版')
    await nextTick()
    await w.setProps({ modelValue: '@[林晚](char:c1)：第二版' })
    await nextTick()
    expect(w.find('.se-ref').attributes('data-id')).toBe('c1')
    expect(w.text()).toContain('第二版')
    w.unmount()
  })

  it('资产被删掉后引用会标成失效', async () => {
    const w = mountEditor('@[旧角色](char:gone)：台词')
    await nextTick()
    expect(w.find('.se-ref').classes()).toContain('is-missing')
    w.unmount()
  })
})
