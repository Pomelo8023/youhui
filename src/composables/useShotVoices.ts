/**
 * 分镜配音
 *
 * 从 ShortDrama.vue 抽出来的配音能力：单镜重配、整集一键配音、试听、改音色后重配。
 * 只依赖外部传进来的镜头数组和素材/通知回调，自己不认识页面，方便单测和复用。
 */

import { ref, type Ref } from 'vue'
import { tts } from '../api/tts'
import { API_BASE_URL } from '../lib/api-base'
import { buildVoiceJobs, applyVoiceResults, voiceIdForCharacter } from '../lib/consistency'

export interface VoiceShotLite {
  id: string
  index: number
  dialogue?: string
  characterIds?: string[]
  characterVoice?: string
  voiceUrl?: string
  voiceStatus?: 'idle' | 'generating' | 'success' | 'error'
}

export interface VoiceCharacterLite {
  id: string
  name: string
  gender?: string
  voiceId?: string
  voiceName?: string
  [key: string]: unknown
}

export interface UseShotVoicesOptions<T extends VoiceShotLite> {
  shots: Ref<T[]>
  /** 用来给音频命名，一般是项目 id */
  projectId: () => string
  characters: () => VoiceCharacterLite[]
  /** 配音结果落库 */
  save?: () => void
  notify?: (message: string) => void
  /** 音频绝对地址拼装，默认拼 API_BASE_URL */
  resolveAudioUrl?: (url: string) => string
}

export function useShotVoices<T extends VoiceShotLite>(options: UseShotVoicesOptions<T>) {
  const { shots, projectId, characters, save, notify, resolveAudioUrl } = options

  const isDubbing = ref(false)
  const dubProgress = ref('配音中…')
  /** 音色 id → 中文名，用来在卡片上显示「清冷女王音」而不是 female_cold */
  const voiceNames = ref<Record<string, string>>({})
  let playingAudio: HTMLAudioElement | null = null

  function notifyUser(message: string) {
    notify?.(message)
  }

  async function loadVoiceNames() {
    try {
      const data = await tts.voices()
      const map: Record<string, string> = {}
      for (const p of data.presets || []) map[p.id] = p.name
      voiceNames.value = map
    } catch {
      // 音色表拉不到不影响主流程，卡片上显示 id 即可
    }
  }

  function playAudio(url: string) {
    try {
      if (playingAudio) {
        playingAudio.pause()
        playingAudio = null
      }
      const src = resolveAudioUrl
        ? resolveAudioUrl(url)
        : url.startsWith('http') || url.startsWith('data:')
          ? url
          : `${API_BASE_URL}${url}`
      playingAudio = new Audio(src)
      void playingAudio.play()
    } catch {
      notifyUser('音频播放失败')
    }
  }

  /** 给一个镜头配音，返回是否成功 */
  async function dubOneShot(shot: T): Promise<boolean> {
    const text = (shot.dialogue || '').trim()
    if (!text) return false
    const chars = characters()
    const char = (shot.characterIds || [])
      .map((id) => chars.find((c) => c.id === id || c.name === id))
      .find(Boolean)
    const voiceId = char ? voiceIdForCharacter(char) : shot.characterVoice || voiceIdForCharacter(null)
    shot.voiceStatus = 'generating'
    try {
      const res = await tts.synth({
        text,
        voice_id: voiceId,
        out_name: `${projectId()}_shot${shot.index}.mp3`,
        gender: char?.gender || '',
      })
      if (res?.url) {
        shot.voiceUrl = res.url
        shot.voiceStatus = 'success'
        shot.characterVoice = voiceId
        return true
      }
      shot.voiceStatus = 'error'
      return false
    } catch {
      shot.voiceStatus = 'error'
      return false
    }
  }

  /** 一键配音：整集所有有台词的镜头，一条请求发过去 */
  async function dubAllShots() {
    if (isDubbing.value) return
    const { items, shotIds } = buildVoiceJobs(shots.value as any[], characters() as any[], projectId())
    if (items.length === 0) {
      notifyUser('没有台词可配音，先在剧本里写「角色：台词」')
      return
    }
    isDubbing.value = true
    for (const s of shots.value) {
      if (shotIds.includes(s.id)) s.voiceStatus = 'generating'
    }
    try {
      const res = await tts.synthBatch(items)
      const ok = applyVoiceResults(
        shots.value as any[],
        shotIds,
        res.results || [],
        (s: any) => s.id,
      )
      // 把实际用的音色写回镜头，方便编辑页显示
      for (const s of shots.value) {
        if (shotIds.includes(s.id)) {
          const idx = shotIds.indexOf(s.id)
          s.characterVoice = items[idx]?.voice_id || s.characterVoice
        }
      }
      save?.()
      notifyUser(`配音完成 ${ok}/${items.length}` + (res.failed ? `，${res.failed} 条失败` : ''))
    } catch {
      for (const s of shots.value) {
        if (shotIds.includes(s.id)) s.voiceStatus = 'error'
      }
      notifyUser('配音失败，检查后端是否启动')
    } finally {
      isDubbing.value = false
      dubProgress.value = '配音中…'
    }
  }

  /** 卡片传过来的是精简视图，按 id 找回真正的镜头 */
  function findShotById(ref0: { id: string }): T | undefined {
    return shots.value.find((s) => s.id === ref0.id)
  }

  /** 卡片上点播放：已有音频直接放，没有就先配 */
  async function auditionShot(ref0: { id: string }) {
    const shot = findShotById(ref0)
    if (!shot) return
    if (shot.voiceUrl) {
      playAudio(shot.voiceUrl)
      return
    }
    notifyUser('这镜还没有配音，先合一条')
    if (await dubOneShot(shot)) {
      save?.()
      if (shot.voiceUrl) playAudio(shot.voiceUrl)
    } else {
      notifyUser('配音失败，检查台词与后端')
    }
  }

  /** 改完音色后单独重配这一镜 */
  async function redubShot(ref0: { id: string }) {
    const shot = findShotById(ref0)
    if (!shot) return
    if (!(shot.dialogue || '').trim()) {
      notifyUser('这镜没台词')
      return
    }
    const ok = await dubOneShot(shot)
    save?.()
    notifyUser(ok ? '已重新配音' : '重配失败')
  }

  return {
    isDubbing,
    dubProgress,
    voiceNames,
    loadVoiceNames,
    playAudio,
    dubOneShot,
    dubAllShots,
    findShotById,
    auditionShot,
    redubShot,
  }
}
