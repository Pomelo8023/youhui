<!--
  柚绘 - 剧本编辑器（Tiptap）

  为什么换掉 textarea：
  ① 引用必须是原子标记，带 assetId —— 纯文本 @林晚 会串素材、改名断链；
  ② @ 弹层要能分组（角色/场景/音色）并带缩略图、试听；
  ③ 后面拆镜要按行读引用，比正则可靠。

  存库格式仍然是文本（`@[林晚](char:xxx)`），老项目不需要迁移。
-->
<template>
  <div class="script-editor" @mouseleave="hidePreview">
    <div ref="host" class="script-editor__host" :style="{ minHeight: minHeight + 'px' }"></div>

    <!-- @ 资产弹层 -->
    <div
      v-if="mention.open && mentionItems.length"
      class="se-mention"
      :style="{ left: mention.x + 'px', top: mention.y + 'px' }"
    >
      <div v-for="group in mentionGroups" :key="group.kind" class="se-mention-group">
        <div class="se-mention-title">{{ group.label }}</div>
        <button
          v-for="item in group.items"
          :key="item.kind + item.id"
          class="se-mention-item"
          :class="{ active: mention.index === item.flatIndex }"
          @mousedown.prevent="pick(item)"
          @mouseenter="mention.index = item.flatIndex"
        >
          <span class="se-mention-avatar" :class="'kind-' + item.kind">
            <img v-if="item.thumb" :src="resolveMediaUrl(item.thumb)" alt="" />
            <template v-else>{{ item.name.slice(0, 1) }}</template>
          </span>
          <span class="se-mention-name">{{ item.name }}</span>
          <span v-if="item.hint" class="se-mention-hint">{{ item.hint }}</span>
        </button>
      </div>
    </div>

    <!-- 引用悬浮卡 -->
    <div v-if="preview.show" class="se-preview" :style="{ left: preview.x + 'px', top: preview.y + 'px' }">
      <div class="se-preview-name">{{ preview.name }}</div>
      <div class="se-preview-kind">{{ preview.kindLabel }}</div>
      <div v-if="preview.desc" class="se-preview-desc">{{ preview.desc }}</div>
      <div v-if="preview.missing" class="se-preview-missing">资产已被删除，建议重新 @ 一个</div>
      <button v-if="preview.kind === 'voice'" class="se-preview-play" @click="audition(preview.id)">
        <span v-html="getIcon('play', 12)"></span> 试听
      </button>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { Editor } from '@tiptap/vue-3'
import StarterKit from '@tiptap/starter-kit'
import Placeholder from '@tiptap/extension-placeholder'
import { Node, mergeAttributes } from '@tiptap/core'
import { getIconSvg as getIcon } from '../assets/icons'
import { docToText, mentionQuery, textToDoc } from '../lib/scriptRefs'
import { resolveMediaUrl } from '../api/http'

const props = defineProps<{
  modelValue: string
  characters?: any[]
  scenes?: any[]
  voices?: any[]
  propAssets?: any[]
  disabled?: boolean
  minHeight?: number
}>()

const emit = defineEmits<{
  (e: 'update:modelValue', value: string): void
}>()

const host = ref<HTMLElement | null>(null)
const minHeight = computed(() => props.minHeight ?? 320)

/* ---------------- 自定义节点：带 assetId 的原子引用 ---------------- */
const AssetRef = Node.create({
  name: 'assetRef',
  group: 'inline',
  inline: true,
  atom: true,
  selectable: true,
  draggable: false,
  addAttributes() {
    return {
      refKind: { default: 'char' },
      refId: { default: '' },
      label: { default: '' },
    }
  },
  parseHTML() {
    return [{ tag: 'span[data-asset-ref]' }]
  },
  renderHTML({ node }) {
    return [
      'span',
      mergeAttributes({
        'data-asset-ref': '1',
        'data-id': node.attrs.refId,
        'data-kind': node.attrs.refKind,
        class: `se-ref se-ref--${node.attrs.refKind}`,
      }),
      `@${node.attrs.label}`,
    ]
  },
  renderText({ node }) {
    return `@${node.attrs.label}`
  },
})

/* ---------------- 编辑实例 ---------------- */
let editor: Editor | null = null
const ed = ref<Editor | null>(null)

function buildEditor(el: HTMLElement) {
  return new Editor({
    element: el,
    editable: !props.disabled,
    extensions: [
      StarterKit.configure({ heading: false, codeBlock: false, blockquote: false }),
      Placeholder.configure({
        placeholder: '【咖啡馆 · 日】\n@林晚：这单我不想接了。\n（她把合同推回桌面）\n\n陈默：那你打算怎么办？',
      }),
      AssetRef,
    ],
    content: textToDoc(props.modelValue || ''),
    editorProps: {
      attributes: { class: 'se-prose' },
      handleKeyDown: (_view, event) => handleMentionKey(event),
    },
    onUpdate: ({ editor: e }) => {
      emit('update:modelValue', docToText(e.getJSON()))
      // 继续在 @ 后面打字时要实时过滤，不能一输入就把弹层关掉
      nextTick(() => {
        openMention()
        markMissingRefs()
      })
    },
  })
}

onMounted(() => {
  if (!host.value) return
  editor = buildEditor(host.value)
  ed.value = editor
  editor.view.dom.addEventListener('mouseover', onHover)
  nextTick(markMissingRefs)
})

onBeforeUnmount(() => {
  editor?.view.dom.removeEventListener('mouseover', onHover)
  editor?.destroy()
  editor = null
  ed.value = null
})

// 外部改了文本（新建 / 导入 / 切项目）才重设内容，避免打断输入
watch(
  () => props.modelValue,
  (val) => {
    if (!editor) return
    const current = docToText(editor.getJSON())
    if ((val || '') === current) return
    editor.commands.setContent(textToDoc(val || ''), { emitUpdate: false })
    nextTick(markMissingRefs)
  },
)

watch(
  () => props.disabled,
  (v) => editor?.setEditable(!v),
)

/* ---------------- @ 弹层 ---------------- */
type MentionItem = {
  kind: 'char' | 'scene' | 'voice' | 'prop'
  id: string
  name: string
  hint?: string
  thumb?: string
  flatIndex: number
}

const mention = reactive({ open: false, x: 0, y: 0, index: 0, query: '', from: 0, to: 0 })

const allItems = computed<MentionItem[]>(() => {
  const list: MentionItem[] = []
  for (const c of props.characters || []) {
    list.push({ kind: 'char', id: c.id, name: c.name, hint: c.voiceName || '', thumb: c.avatar || c.referenceImages?.[0], flatIndex: 0 })
  }
  for (const s of props.scenes || []) {
    list.push({ kind: 'scene', id: s.id, name: s.name, hint: s.timeOfDay || '', thumb: s.conceptImage, flatIndex: 0 })
  }
  for (const v of props.voices || []) {
    list.push({ kind: 'voice', id: v.id, name: v.name, hint: '音色', flatIndex: 0 })
  }
  for (const p of props.propAssets || []) {
    list.push({ kind: 'prop', id: p.id, name: p.name, hint: p.propType || p.category || '', thumb: p.image || p.referenceImages?.[0], flatIndex: 0 })
  }
  return list.map((item, i) => ({ ...item, flatIndex: i }))
})

const mentionItems = computed(() => {
  const q = mention.query.trim().toLowerCase()
  if (!q) return allItems.value
  return allItems.value.filter((i) => i.name.toLowerCase().includes(q))
})

const KIND_LABEL: Record<string, string> = { char: '角色', scene: '场景', voice: '音色', prop: '道具' }

const mentionGroups = computed(() => {
  const groups: { kind: string; label: string; items: MentionItem[] }[] = []
  for (const kind of ['char', 'scene', 'prop', 'voice'] as const) {
    const items = mentionItems.value.filter((i) => i.kind === kind)
    if (items.length) groups.push({ kind, label: KIND_LABEL[kind], items })
  }
  return groups
})

function openMention() {
  if (!editor) return
  const { from, $from } = editor.state.selection
  const before = editor.state.doc.textBetween(Math.max(0, from - 40), from, '\n', '\n')
  const q = mentionQuery(before)
  if (q === null) {
    mention.open = false
    return
  }
  const coords = editor.view.coordsAtPos(from)
  const rect = host.value?.getBoundingClientRect()
  if (!rect) return
  mention.open = true
  mention.query = q
  mention.index = 0
  mention.to = from
  mention.from = from - (q.length + 1)
  mention.x = Math.min(coords.left - rect.left, rect.width - 240)
  mention.y = coords.bottom - rect.top + 6
}

function closeMention() {
  mention.open = false
}

function handleMentionKey(event: KeyboardEvent): boolean {
  if (event.key === '@') {
    // 让字符先落进文档，再算位置
    setTimeout(openMention, 0)
    return false
  }
  if (!mention.open) return false
  if (event.key === 'Escape') {
    closeMention()
    return true
  }
  if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
    const total = mentionItems.value.length
    if (!total) return false
    const delta = event.key === 'ArrowDown' ? 1 : -1
    mention.index = (mention.index + delta + total) % total
    return true
  }
  if (event.key === 'Enter') {
    const item = mentionItems.value[mention.index]
    if (!item) return false
    pick(item)
    return true
  }
  if (event.key === ' ') {
    // 空格结束关键词，收起弹层，正常输入空格
    closeMention()
    return false
  }
  return false
}

function pick(item: MentionItem) {
  if (!editor) return
  const kind = item.kind
  editor
    .chain()
    .focus()
    .deleteRange({ from: mention.from, to: mention.to })
    .insertContent([
      { type: 'assetRef', attrs: { refKind: kind, refId: item.id, label: item.name } },
      { type: 'text', text: kind === 'voice' ? ' ' : ' ' },
    ])
    .run()
  closeMention()
  nextTick(markMissingRefs)
}

/** 输入中文时也需要实时刷新弹层关键词（composition 结束后） */
function refreshMentionFromSelection() {
  if (!mention.open) return
  openMention()
}

/* ---------------- 引用健康度 + 悬浮卡 ---------------- */
const aliveIds = computed(() => {
  const ids = new Set<string>()
  for (const c of props.characters || []) ids.add(c.id)
  for (const s of props.scenes || []) ids.add(s.id)
  for (const v of props.voices || []) ids.add(v.id)
  for (const p of props.propAssets || []) ids.add(p.id)
  return ids
})

function markMissingRefs() {
  const root = host.value
  if (!root) return
  const alive = aliveIds.value
  root.querySelectorAll<HTMLElement>('.se-ref').forEach((el) => {
    const id = el.getAttribute('data-id') || ''
    el.classList.toggle('is-missing', !!id && !alive.has(id))
  })
}

watch(aliveIds, () => nextTick(markMissingRefs))

const preview = reactive({
  show: false,
  x: 0,
  y: 0,
  id: '',
  name: '',
  kind: '',
  kindLabel: '',
  desc: '',
  missing: false,
})

function onHover(event: MouseEvent) {
  const el = (event.target as HTMLElement)?.closest?.('.se-ref') as HTMLElement | null
  if (!el || !host.value) {
    hidePreview()
    return
  }
  const id = el.getAttribute('data-id') || ''
  const kind = el.getAttribute('data-kind') || 'char'
  const asset = findAsset(kind, id)
  const rect = host.value.getBoundingClientRect()
  const box = el.getBoundingClientRect()
  preview.show = true
  preview.id = id
  preview.kind = kind
  preview.kindLabel = KIND_LABEL[kind] || ''
  preview.name = asset?.name || el.textContent?.replace('@', '') || '未知资产'
  preview.desc = asset?.description || asset?.appearance || asset?.voiceType || ''
  preview.missing = !asset
  preview.x = Math.min(box.left - rect.left, rect.width - 220)
  preview.y = box.bottom - rect.top + 6
}

function hidePreview() {
  preview.show = false
}

function findAsset(kind: string, id: string) {
  const pool =
    kind === 'char'
      ? props.characters
      : kind === 'scene'
        ? props.scenes
        : kind === 'prop'
          ? props.propAssets
          : props.voices
  return (pool || []).find((x: any) => x.id === id)
}

async function audition(id: string) {
  const voice = findAsset('voice', id)
  if (!voice) return
  const { tts } = await import('../api/tts')
  const res = await tts.synth({ text: `我是${voice.name}。`, voice_id: voice.voiceId || 'neutral_narrator' })
  if (res?.url) new Audio(resolveMediaUrl(res.url)).play()
}

/** 供底栏快速插入：直接落一个带 id 的引用节点，不经过键盘 */
function insertAsset(kind: 'char' | 'scene' | 'voice' | 'prop', id: string, name: string) {
  editor
    ?.chain()
    .focus()
    .insertContent([
      { type: 'assetRef', attrs: { refKind: kind, refId: id, label: name } },
      { type: 'text', text: ' ' },
    ])
    .run()
  nextTick(markMissingRefs)
}

defineExpose({ focus: () => editor?.commands.focus(), insertAsset, refreshMentionFromSelection })
</script>

<style scoped>
.script-editor {
  position: relative;
  height: 100%;
}
.script-editor__host {
  height: 100%;
  overflow: auto;
}
.se-prose {
  min-height: 100%;
  padding: 18px 20px;
  font-size: 14px;
  line-height: 1.9;
  color: #2c3323;
  outline: none;
  font-family: inherit;
  white-space: pre-wrap;
}
.se-prose :deep(p) {
  margin: 0 0 8px;
}
.se-prose :deep(p.is-editor-empty:first-child::before) {
  content: attr(data-placeholder);
  float: left;
  height: 0;
  pointer-events: none;
  color: #b6bfa8;
  white-space: pre-wrap;
}
.se-prose :deep(.se-ref) {
  display: inline-block;
  padding: 0 6px;
  margin: 0 1px;
  border-radius: 6px;
  font-size: 13px;
  line-height: 1.6;
  background: #eaf3d5;
  color: #4f6a25;
  cursor: default;
  user-select: none;
}
.se-prose :deep(.se-ref--scene) {
  background: #e6eefc;
  color: #2f5aa8;
}
.se-prose :deep(.se-ref--voice) {
  background: #fbeee0;
  color: #a05a1e;
}
.se-prose :deep(.se-ref--prop) {
  background: #f0e7fb;
  color: #6a3fa0;
}
.se-prose :deep(.se-ref.is-missing) {
  background: #fbe3e0;
  color: #b23c2c;
  text-decoration: line-through;
}
.se-mention {
  position: absolute;
  z-index: 40;
  width: 240px;
  max-height: 280px;
  overflow: auto;
  padding: 6px;
  background: #fff;
  border: 1px solid #dfe6d2;
  border-radius: 10px;
  box-shadow: 0 10px 30px rgba(20, 26, 14, 0.14);
}
.se-mention-title {
  padding: 4px 8px;
  font-size: 11px;
  color: #8a947c;
}
.se-mention-item {
  display: flex;
  align-items: center;
  gap: 8px;
  width: 100%;
  padding: 6px 8px;
  border: none;
  background: transparent;
  border-radius: 8px;
  cursor: pointer;
  text-align: left;
}
.se-mention-item.active,
.se-mention-item:hover {
  background: #f3f7ea;
}
.se-mention-avatar {
  width: 24px;
  height: 24px;
  border-radius: 6px;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 12px;
  background: #eaf3d5;
  color: #4f6a25;
  overflow: hidden;
  flex-shrink: 0;
}
.se-mention-avatar img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}
.se-mention-avatar.kind-scene {
  background: #e6eefc;
  color: #2f5aa8;
}
.se-mention-avatar.kind-voice {
  background: #fbeee0;
  color: #a05a1e;
}
.se-mention-avatar.kind-prop {
  background: #f0e7fb;
  color: #6a3fa0;
}
.se-mention-name {
  flex: 1;
  font-size: 13px;
  color: #2c3323;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.se-mention-hint {
  font-size: 11px;
  color: #9aa48c;
}
.se-preview {
  position: absolute;
  z-index: 45;
  width: 210px;
  padding: 10px 12px;
  background: #fff;
  border: 1px solid #dfe6d2;
  border-radius: 10px;
  box-shadow: 0 10px 26px rgba(20, 26, 14, 0.16);
  pointer-events: none;
}
.se-preview-name {
  font-size: 13px;
  font-weight: 600;
  color: #2c3323;
}
.se-preview-kind {
  font-size: 11px;
  color: #8a947c;
  margin-bottom: 4px;
}
.se-preview-desc {
  font-size: 12px;
  color: #5f6a52;
  line-height: 1.5;
}
.se-preview-missing {
  font-size: 12px;
  color: #b23c2c;
}
.se-preview-play {
  margin-top: 6px;
  pointer-events: auto;
  font-size: 12px;
  border: 1px solid #dfe6d2;
  background: #fff;
  border-radius: 6px;
  padding: 2px 8px;
  cursor: pointer;
}
</style>
