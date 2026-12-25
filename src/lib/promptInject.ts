/**
 * 生成前的提示词注入
 *
 * 短剧里最容易「每个镜头长得不一样」的地方就在这：
 * 把已绑定的角色卡、场景卡拼到提示词前面，再把角色参考图收集起来。
 * 以前这段逻辑混在 generateShot 里，抽成纯函数后可以直接单测。
 */

import { capRefImages } from './consistency'

export interface PromptCharacter {
  name?: string
  appearance?: string
  description?: string
  referenceImages?: string[]
  /** 老数据字段，兼容用 */
  imageUrl?: string
  imagePath?: string
  referenceImage?: string
  avatar?: string
}

export interface PromptScene {
  name?: string
  description?: string
  environment?: string
  lighting?: string
}

export interface PromptProp {
  name?: string
  description?: string
  appearance?: string
  propType?: string
  category?: string
  referenceImages?: string[]
  image?: string
}

/** 角色一行描述：名字 + 外形 + 人设 */
export function describeCharacter(char: PromptCharacter): string {
  let desc = char.name || ''
  if (char.appearance) desc += '；' + char.appearance
  if (char.description) desc += `，${char.description}`
  return desc
}

/** 场景一行描述：名字 + 说明 + 环境 + 光照 */
export function describeScene(scene: PromptScene): string {
  let desc = scene.name || ''
  if (scene.description) desc += '；' + scene.description
  if (scene.environment) desc += '，环境：' + scene.environment
  if (scene.lighting) desc += '，光照：' + scene.lighting
  return desc
}

/** 道具一行描述：名字 + 外观 + 用途/材质说明 */
export function describeProp(prop: PromptProp): string {
  let desc = prop.name || ''
  if (prop.appearance) desc += '；' + prop.appearance
  if (prop.description) desc += `，${prop.description}`
  return desc
}

/** 把道具描述补到提示词最前面（锁定过的一致性提示词也走这里，避免道具丢失） */
export function injectPropsContext(prompt: string, props: PromptProp[] = []): string {
  const propLines = (props || []).map(describeProp).filter((line) => line.trim())
  if (!propLines.length) return prompt
  return `道具：${propLines.join('；')}。\n\n${prompt}`
}

/**
 * 把角色、场景、道具信息拼到提示词前面。
 * 顺序是「场景 → 角色 → 道具 → 原提示词」，越靠前越像全局设定。
 */
export function injectPromptContext(
  prompt: string,
  characters: PromptCharacter[] = [],
  scene?: PromptScene | null,
  props: PromptProp[] = [],
): string {
  let out = injectPropsContext(prompt, props)
  const charLines = characters.map(describeCharacter).filter((line) => line.trim())
  if (charLines.length > 0) {
    out = `出场角色：${charLines.join('；')}。\n\n${out}`
  }
  if (scene) {
    const sceneLine = describeScene(scene)
    if (sceneLine.trim()) out = `场景：${sceneLine}。\n\n${out}`
  }
  return out
}

/** 收集角色参考图：新字段优先，老字段兜底，去重后最多 5 张 */
export function collectCharacterRefImages(
  characters: PromptCharacter[] = [],
  max = 5,
): string[] {
  const all: string[] = []
  for (const char of characters) {
    if (Array.isArray(char.referenceImages)) all.push(...char.referenceImages)
    if (char.referenceImage) all.push(char.referenceImage)
    if (char.imageUrl) all.push(char.imageUrl)
    if (char.imagePath) all.push(char.imagePath)
    if (char.avatar) all.push(char.avatar)
  }
  return capRefImages(all, max)
}

/** 收集道具参考图：新字段优先，image 兜底，去重后按上限返回 */
export function collectPropRefImages(
  props: PromptProp[] = [],
  max = 2,
): string[] {
  const all: string[] = []
  for (const prop of props) {
    if (Array.isArray(prop.referenceImages)) all.push(...prop.referenceImages)
    if (prop.image) all.push(prop.image)
  }
  return capRefImages(all, max)
}
