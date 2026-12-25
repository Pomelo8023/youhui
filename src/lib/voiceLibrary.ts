/**
 * 柚绘 - 音色库的工具函数
 *
 * 材料库里的「音色」是独立资产：一个音色可以被多个角色共用，
 * 一个角色也可以换音色。预设音色（/tts/voices 返回的 14 个）默认灌进库里，
 * 让用户「选」而不是「猜 id」。
 */

export interface VoicePresetLike {
  id: string
  name: string
  gender?: string
  description?: string
}

export interface VoiceSeed {
  name: string
  voiceId: string
  gender: 'male' | 'female' | 'neutral'
  description: string
  tags: string[]
}

/** 预设音色对应的标签，用来区分「系统预设」和「自己建的」 */
export const PRESET_TAG = 'preset'

function normalizeGender(g?: string): 'male' | 'female' | 'neutral' {
  if (g === 'male') return 'male'
  if (g === 'female') return 'female'
  return 'neutral'
}

/**
 * 算出还需要补进库里的预设音色。
 *
 * 已经存在的（voiceId 相同且带 preset 标签）跳过，所以可以每次启动都调，
 * 不会重复堆卡片。
 */
export function missingPresetVoices(
  presets: VoicePresetLike[],
  existing: { voiceId?: string; tags?: string[] }[],
): VoiceSeed[] {
  const exists = new Set(
    existing
      .filter((v) => (v.tags || []).includes(PRESET_TAG))
      .map((v) => v.voiceId || ''),
  )
  const seeds: VoiceSeed[] = []
  for (const p of presets) {
    if (!p?.id || exists.has(p.id)) continue
    exists.add(p.id)
    seeds.push({
      name: p.name || p.id,
      voiceId: p.id,
      gender: normalizeGender(p.gender),
      description: p.description || '',
      tags: [PRESET_TAG],
    })
  }
  return seeds
}

/** 音色显示名：优先用户在库里起的名字，其次预设中文名，最后才是 id */
export function displayVoiceName(
  voiceId: string,
  voices: { voiceId?: string; name?: string }[],
  presetNames: Record<string, string> = {},
): string {
  if (!voiceId) return '未锁音色'
  const hit = voices.find((v) => v.voiceId === voiceId)
  if (hit?.name) return hit.name
  return presetNames[voiceId] || voiceId
}
