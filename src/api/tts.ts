/**
 * 柚绘 - TTS 配音接口层（后端 /tts）
 *
 * 声音一致性只有一条路径：角色卡上锁定的 voiceId → 镜头台词 → 音频。
 * 页面不再自己拼 URL。
 */
import { apiJson } from './http'

export interface VoicePreset {
  id: string
  name: string
  gender: 'male' | 'female' | 'neutral'
  age_range: string
  tone: string
  description: string
  edge_voice: string
  available: boolean
}

export interface VoicesResult {
  presets: VoicePreset[]
  voices: { id: string; edge_voice: string }[]
  default: string
}

export interface TTSItem {
  text: string
  voice_id: string
  out_name?: string
  gender?: string
}

export interface TTSItemResult {
  index: number
  success: boolean
  url?: string
  path?: string
  error?: string
}

export interface TTSBatchResult {
  success: boolean
  results: TTSItemResult[]
  total: number
  ok: number
  failed: number
}

export const tts = {
  /** 音色清单：预设（中文名 + 性别 + 是否可直接发声） */
  voices() {
    return apiJson<VoicesResult>('/tts/voices', { method: 'GET' })
  },

  /** 合成单条（试听 / 单镜重配） */
  synth(item: TTSItem) {
    return apiJson<{ success: boolean; url: string; path: string }>('/tts/synth', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(item),
      timeout: 120000,
    })
  },

  /** 批量合成整集台词；单条失败不影响其他条 */
  synthBatch(items: TTSItem[]) {
    return apiJson<TTSBatchResult>('/tts/synth-batch', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ items }),
      // 整集配音比较慢，给足时间
      timeout: 0,
    })
  },
}
