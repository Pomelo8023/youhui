// 构建后把前端产物同步到后端静态目录，保证 http://127.0.0.1:8000 立即可用新版本
import { copyFileSync, existsSync, mkdirSync, readdirSync, rmSync, statSync } from 'node:fs'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..')
const src = resolve(root, 'dist')
const dest = resolve(root, 'backend', 'dist')

if (!existsSync(src)) {
  console.error('[sync-dist] 未找到 dist，先执行 vite build')
  process.exit(1)
}

function copyDir(from, to) {
  mkdirSync(to, { recursive: true })
  for (const name of readdirSync(from)) {
    const s = join(from, name)
    const d = join(to, name)
    if (statSync(s).isDirectory()) copyDir(s, d)
    else copyFileSync(s, d)
  }
}

rmSync(dest, { recursive: true, force: true })
copyDir(src, dest)
console.log(`[sync-dist] ${src} -> ${dest} 完成`)

// Tauri 打包 resources 用的是 src-tauri/resources/dist（会被原样塞进安装包），
// 不跟着更新就会出现“源码是新版、安装包是旧版”的错位
const tauriDest = resolve(root, 'src-tauri', 'resources', 'dist')
rmSync(tauriDest, { recursive: true, force: true })
copyDir(src, tauriDest)
console.log(`[sync-dist] ${src} -> ${tauriDest} 完成`)
