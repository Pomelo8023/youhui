/**
 * 柚绘 - 一致性（角色 / 场景 / 声音）的工具函数
 *
 * 三条一致性各自靠什么保证：
 * - 角色：角色卡锁 appearance + 参考图，生成时注入 <Picture N>
 * - 场景：场景卡锁环境描述 + 参考图，同一场戏所有镜头共用
 * - 声音：角色卡锁 voice_id，同一角色的所有台词都用这个音色合成
 *
 * 这里只放纯函数，方便单测；请求在页面里发。
 */

export interface CharacterLike {
  id: string
  name: string
  gender?: string
  appearance?: string
  voiceId?: string
  voiceType?: string
  referenceImages?: string[] | null
}

export interface ShotLike {
  id: string
  index: number
  characterIds?: string[] | null
  dialogue?: string
  characterVoice?: string
  voiceUrl?: string
  scene?: string
  /** 该镜头用 H3 原生声音，TTS 不要插手 */
  useNativeAudio?: boolean
}

export interface VoiceJob {
  text: string
  voice_id: string
  out_name: string
  gender: string
}

/** 没有锁定音色时按性别兜底；不认识的性别给旁白音，避免女角色配出男声 */
export function fallbackVoiceId(gender?: string): string {
  const g = (gender || '').trim().toLowerCase()
  if (g === 'male' || g === '男' || g === 'm') return 'male_warm'
  if (g === 'female' || g === '女' || g === 'f') return 'female_bright'
  return 'neutral_narrator'
}

/** 角色锁定的音色：角色卡优先，其次按性别兜底 */
export function voiceIdForCharacter(char?: CharacterLike | null): string {
  if (!char) return fallbackVoiceId('')
  return char.voiceId || fallbackVoiceId(char.gender)
}

/** 找出镜头的主说台词角色（第一个绑定的角色） */
export function primaryCharacter(
  shot: ShotLike,
  characters: CharacterLike[],
): CharacterLike | null {
  const ids = shot.characterIds || []
  for (const id of ids) {
    const found = characters.find((c) => c.id === id || c.name === id)
    if (found) return found
  }
  return null
}

/** 配音文件名：稳定可复现，同一个镜头重复配音会覆盖同一份 */
export function voiceFileName(tag: string, shotIndex: number): string {
  const safe = String(tag || 'take').replace(/[^\w-]/g, '') || 'take'
  return `${safe}_shot${shotIndex}.mp3`
}

/**
 * 组装批量配音任务。
 *
 * 只处理「有台词」的镜头；同一个角色在整集里永远是同一个 voice_id，
 * 这就是声音一致性的实现方式。
 */
export function buildVoiceJobs(
  shots: ShotLike[],
  characters: CharacterLike[],
  tag: string,
): { items: VoiceJob[]; shotIds: string[] } {
  const items: VoiceJob[] = []
  const shotIds: string[] = []
  for (const shot of shots) {
    const text = (shot.dialogue || '').trim()
    if (!text) continue
    // 音画一体镜头的声音由视频生成负责，跳过 TTS，避免两套声音打架
    if (shot.useNativeAudio) continue
    const char = primaryCharacter(shot, characters)
    // 角色卡锁定的音色最优先；没绑角色时用镜头自己的声线；都没有按性别/旁白兜底
    const voiceId = char ? voiceIdForCharacter(char) : (shot.characterVoice || fallbackVoiceId(''))
    items.push({
      text,
      voice_id: voiceId,
      out_name: voiceFileName(tag, shot.index),
      gender: char?.gender || '',
    })
    shotIds.push(shot.id)
  }
  return { items, shotIds }
}

/** 把批量配音结果按顺序回填到镜头 */
export function applyVoiceResults<T extends { voiceUrl?: string; voiceStatus?: string }>(
  shots: T[],
  shotIds: string[],
  results: { index: number; success: boolean; url?: string; error?: string }[],
  idOf: (shot: T) => string,
): number {
  let ok = 0
  for (const r of results) {
    const shotId = shotIds[r.index]
    const shot = shots.find((s) => idOf(s) === shotId)
    if (!shot) continue
    if (r.success && r.url) {
      shot.voiceUrl = r.url
      shot.voiceStatus = 'success'
      ok++
    } else {
      shot.voiceStatus = 'error'
    }
  }
  return ok
}

/** 参考图上限：H3 一次最多认 5 张，超了等于白送 token，还要排队 */
export const MAX_REF_IMAGES = 5

/** 参考图取舍：优先用户手动上传的，再补自动生成的；去重、限 5 张 */
export function capRefImages(images?: string[] | null, max = MAX_REF_IMAGES): string[] {
  const seen = new Set<string>()
  const out: string[] = []
  for (const img of images || []) {
    if (!img || seen.has(img)) continue
    seen.add(img)
    out.push(img)
    if (out.length >= max) break
  }
  return out
}

/** 前端 camelCase 角色卡 → 后端 inject/check 认的 snake_case */
export function toIntelCharacter(char: CharacterLike): Record<string, unknown> {
  return {
    name: char.name,
    gender: char.gender || '',
    appearance: char.appearance || '',
    voice_description: char.voiceType || '',
    voice_id: char.voiceId || '',
    reference_images: capRefImages(char.referenceImages),
  }
}

/** 前端场景卡 → 后端认的 snake_case */
export function toIntelScene(scene: {
  name: string
  environment?: string
  description?: string
  referenceImages?: string[] | null
}): Record<string, unknown> {
  const refs = capRefImages(scene.referenceImages)
  return {
    name: scene.name,
    environment: scene.environment || scene.description || '',
    description: scene.description || '',
    reference_image: refs[0] || '',
  }
}
