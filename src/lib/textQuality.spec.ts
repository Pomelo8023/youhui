import { describe, expect, it } from 'vitest'
import fs from 'node:fs'
import path from 'node:path'

/**
 * 文案守门员
 *
 * 之前有一批模板字符串被批量替换时吃掉了 `$`，变成 `生成失败{errMsg}` 这种
 * 用户能直接看到的字面量。单测很难覆盖每个提示语，所以直接扫源码。
 */

const ROOT = path.resolve(__dirname, '..')

function walk(dir: string, out: string[] = []) {
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name)
    if (entry.isDirectory()) {
      if (entry.name === 'node_modules' || entry.name === '__snapshots__') continue
      walk(full, out)
    } else if (/\.(ts|vue)$/.test(entry.name) && !entry.name.endsWith('.spec.ts')) {
      out.push(full)
    }
  }
  return out
}

/** 反引号字符串里出现 `{标识符` 但前面没有 `$`，基本就是被吃掉了插值符 */
const BROKEN_INTERP = /(?<![A-Za-z0-9_$])\{[A-Za-z_][\w.]*/g

describe('源码文案', () => {
  const files = walk(ROOT)

  it('模板字符串没有丢掉 $ 的插值', () => {
    const broken: string[] = []
    for (const file of files) {
      const lines = fs.readFileSync(file, 'utf8').split('\n')
      lines.forEach((line, i) => {
        if (!line.includes('`')) return
        // 去掉行内已有 ${...}，再找裸的 {标识符
        const stripped = line.replace(/\$\{[^}]*\}/g, '')
        const hits = stripped.match(BROKEN_INTERP)
        if (hits) broken.push(`${path.relative(ROOT, file)}:${i + 1} ${hits.join(',')}`)
      })
    }
    expect(broken).toEqual([])
  })

  it('中文字符串里的引号成对', () => {
    const broken: string[] = []
    for (const file of files) {
      const lines = fs.readFileSync(file, 'utf8').split('\n')
      lines.forEach((line, i) => {
        if (line.split('「').length !== line.split('」').length) {
          broken.push(`${path.relative(ROOT, file)}:${i + 1}`)
        }
      })
    }
    expect(broken).toEqual([])
  })

  it('scoped 样式里不用 :global(.dark-mode) 前缀写法', () => {
    // Vue 会把 `:global(.dark-mode) .xxx` 编译成裸 `.dark-mode{...}`，
    // 后代元素收不到样式（助手面板、任务中心因此一直是白的）。
    // 正确写法是把整条选择器塞进 :global(.dark-mode .xxx)。
    const broken: string[] = []
    for (const file of files) {
      if (!file.endsWith('.vue')) continue
      const lines = fs.readFileSync(file, 'utf8').split('\n')
      lines.forEach((line, i) => {
        if (/:global\((?:html\.)?\.?dark-mode\)\s/.test(line)) {
          broken.push(`${path.relative(ROOT, file)}:${i + 1}`)
        }
      })
    }
    expect(broken).toEqual([])
  })
})
