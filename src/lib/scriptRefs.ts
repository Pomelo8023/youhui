/**
 * 柚绘 - 剧本里的资产引用（@ 标记）
 *
 * 为什么不用纯文本 `@林晚`：
 *   同名会串素材、改名会断链。所以引用是「带 assetId 的原子标记」，
 *   界面上只显示 @林晚，底层存成 `@[林晚](char:char_123)`。
 *
 * 这个文件是纯函数，不依赖编辑器，方便单测和复用（拆镜也要靠它取 refs）。
 */

export type RefKind = 'char' | 'scene' | 'voice' | 'prop'

export interface AssetRef {
  kind: RefKind
  id: string
  label: string
}

/** 一段剧本按行拆开后的结构：纯文本行 + 引用 */
export interface ScriptLine {
  text: string
  refs: AssetRef[]
}

const REF_RE = /@\[([^\]]*)\]\((char|scene|voice|prop):([^)]+)\)/g

/** 编码成可持久化的文本标记（导出/入库都用这个） */
export function encodeRef(ref: AssetRef): string {
  return `@[${ref.label}](${ref.kind}:${ref.id})`
}

/** 从一段文本里提取所有引用 */
export function extractRefs(text: string): AssetRef[] {
  const out: AssetRef[] = []
  if (!text) return out
  REF_RE.lastIndex = 0
  let m: RegExpExecArray | null
  while ((m = REF_RE.exec(text))) {
    out.push({ label: m[1], kind: m[2] as RefKind, id: m[3] })
  }
  return out
}

/** 这一行引用了哪些角色（拆镜时写 characterIds 用） */
export function charIdsInLine(line: string): string[] {
  return extractRefs(line).filter((r) => r.kind === 'char').map((r) => r.id)
}

/** 这一行指定了哪个音色（台词行 @音色 覆盖角色默认音色） */
export function voiceIdInLine(line: string): string {
  const hit = extractRefs(line).find((r) => r.kind === 'voice')
  return hit ? hit.id : ''
}

/** 这一行引用了哪些道具（拆镜时写 propIds 用） */
export function propIdsInLine(line: string): string[] {
  const ids = extractRefs(line).filter((r) => r.kind === 'prop').map((r) => r.id)
  return Array.from(new Set(ids))
}

/** 这一行指定了哪个场景 */
export function sceneIdInLine(line: string): string {
  const hit = extractRefs(line).find((r) => r.kind === 'scene')
  return hit ? hit.id : ''
}

/** 把带标记的文本拆成「行 + 每行引用」 */
export function toLines(text: string): ScriptLine[] {
  return (text || '').split('\n').map((line) => ({ text: line, refs: extractRefs(line) }))
}

/** 把标记还原成界面上看到的纯文本（@林晚） */
export function toPlainText(text: string): string {
  return (text || '').replace(REF_RE, (_all, label: string) => `@${label}`)
}

type InlineNode =
  | { type: 'text'; text: string }
  | { type: 'assetRef'; attrs: { refKind: RefKind; refId: string; label: string } }

export interface EditorDoc {
  type: 'doc'
  content: Array<{ type: 'paragraph'; content?: InlineNode[] }>
}

/**
 * 文本 → Tiptap 文档。
 * 只做段落切分和 @标记 还原，不解析场景/角色语法（那是拆镜的事）。
 */
export function textToDoc(text: string): EditorDoc {
  const lines = (text || '').split('\n')
  return {
    type: 'doc',
    content: lines.map((line) => {
      const nodes: InlineNode[] = []
      let cursor = 0
      REF_RE.lastIndex = 0
      let m: RegExpExecArray | null
      while ((m = REF_RE.exec(line))) {
        if (m.index > cursor) nodes.push({ type: 'text', text: line.slice(cursor, m.index) })
        nodes.push({
          type: 'assetRef',
          attrs: { refKind: m[2] as RefKind, refId: m[3], label: m[1] },
        })
        cursor = m.index + m[0].length
      }
      if (cursor < line.length) nodes.push({ type: 'text', text: line.slice(cursor) })
      return nodes.length ? { type: 'paragraph', content: nodes } : { type: 'paragraph' }
    }),
  }
}

/** Tiptap 文档 → 带标记的文本（存库格式） */
export function docToText(doc: any): string {
  const paragraphs: string[] = []
  for (const block of doc?.content || []) {
    if (block.type !== 'paragraph') {
      // 标题之类的块也只取文字，不丢内容
      paragraphs.push(inlineToText(block.content))
      continue
    }
    paragraphs.push(inlineToText(block.content))
  }
  return paragraphs.join('\n')
}

function inlineToText(nodes: any[] | undefined): string {
  if (!nodes) return ''
  return nodes
    .map((n) => {
      if (n.type === 'assetRef') {
        const a = n.attrs || {}
        return encodeRef({ kind: a.refKind, id: a.refId, label: a.label })
      }
      if (n.type === 'text') return n.text || ''
      if (n.type === 'hardBreak') return '\n'
      return inlineToText(n.content)
    })
    .join('')
}

/** 光标前面是不是正在输入 @关键词；是就返回关键词，否则 null */
export function mentionQuery(before: string): string | null {
  const m = /@([^\s@[\]()]*)$/.exec(before || '')
  return m ? m[1] : null
}

/**
 * 拆镜之后把引用按行回填到镜头上。
 *
 * 后端拆镜只看纯文本，不知道 assetId；这里用「台词/角色名」把镜头对回剧本行，
 * 再把那一行的 @ 引用搬进镜头。对不上就返回 -1，交给原来的名字兜底。
 */
export function pickLineForShot(
  shot: { character?: string; dialogue?: string; prompt?: string },
  lines: ScriptLine[],
): number {
  const dialogue = (shot.dialogue || '').replace(/^["「『]|["」』]$/g, '').trim()
  if (dialogue.length >= 2) {
    const idx = lines.findIndex((l) => toPlainText(l.text).includes(dialogue))
    if (idx >= 0) return idx
  }
  const name = (shot.character || '').trim()
  if (name) {
    const idx = lines.findIndex((l) => {
      const plain = toPlainText(l.text).trim()
      return plain.startsWith('@' + name) || plain.startsWith(name + '：') || plain.startsWith(name + ':')
    })
    if (idx >= 0) return idx
  }
  return -1
}

/** 引用失效检测：资产库里已经找不到这个 id */
export function isRefAlive(ref: AssetRef, existingIds: string[]): boolean {
  return existingIds.includes(ref.id)
}
