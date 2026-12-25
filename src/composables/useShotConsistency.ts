/**
 * 角色 / 场景一致性锁定
 *
 * 从 ShortDrama.vue 抽出来：把每个镜头的角色卡、场景卡送给后端注入一致性提示词，
 * 回填 consistencyPrompt / refImages。页面只负责调一次，不看内部流程。
 */

import { ref, type Ref } from 'vue'
import { scriptIntel } from '../api/scriptIntel'
import { toIntelCharacter, toIntelScene } from '../lib/consistency'

export interface ConsistencyShot {
  id: string
  prompt?: string
  action?: string
  scene?: string
  sceneId?: string
  characterIds?: string[]
  consistencyPrompt?: string
  refImages?: string[]
}

export interface ConsistencyCharacter {
  id: string
  name: string
  [key: string]: unknown
}

export interface ConsistencyScene {
  id: string
  name: string
  [key: string]: unknown
}

export interface UseShotConsistencyOptions<T extends ConsistencyShot> {
  shots: Ref<T[]>
  characters: () => ConsistencyCharacter[]
  scenes: () => ConsistencyScene[]
  save?: () => void
  notify?: (message: string) => void
  /** 默认走后端 auto；单测可以注入假实现 */
  inject?: typeof scriptIntel.injectConsistency
}

export function useShotConsistency<T extends ConsistencyShot>(options: UseShotConsistencyOptions<T>) {
  const { shots, characters, scenes, save, notify } = options
  const inject = options.inject || ((payload) => scriptIntel.injectConsistency(payload))

  const isLockingConsistency = ref(false)
  /** 上一次锁定的统计，用于按钮旁显示 */
  const lastLockResult = ref<{ locked: number; total: number; warned: number } | null>(null)

  /** 找出镜头对应的场景卡：@场景 的 id 优先，老数据退回名字 */
  function resolveScene(shot: T, sceneList: ConsistencyScene[]) {
    const sceneName = shot.scene || ''
    return (
      sceneList.find((s) => shot.sceneId && s.id === shot.sceneId) ||
      sceneList.find((s) => s.name === sceneName || s.id === sceneName)
    )
  }

  async function lockConsistency() {
    if (isLockingConsistency.value) return
    if (shots.value.length === 0) {
      notify?.('先拆镜再锁一致性')
      return
    }
    const charList = characters()
    const sceneList = scenes()
    isLockingConsistency.value = true
    let locked = 0
    let warned = 0
    try {
      for (const shot of shots.value) {
        const shotChars = (shot.characterIds || [])
          .map((id) => charList.find((c) => c.id === id || c.name === id))
          .filter(Boolean) as ConsistencyCharacter[]
        const scene = resolveScene(shot, sceneList)
        const res = await inject({
          prompt: shot.prompt || shot.action || '',
          characters: shotChars.map((c) => toIntelCharacter(c as any)),
          scene: scene ? toIntelScene(scene as any) : undefined,
          backend: 'auto',
        })
        const data = res?.data
        if (data?.prompt) {
          shot.consistencyPrompt = data.prompt
          locked++
        }
        if (Array.isArray(data?.ref_images) && data.ref_images.length) {
          shot.refImages = data.ref_images
        }
        if (Array.isArray(data?.warnings) && data.warnings.length) warned++
      }
      lastLockResult.value = { locked, total: shots.value.length, warned }
      save?.()
      notify?.(
        `已锁定 ${locked}/${shots.value.length} 个镜头` +
          (warned ? `，${warned} 个缺公开参考图（本地图只能走 ComfyUI）` : ''),
      )
    } catch {
      notify?.('锁一致性失败，检查后端与角色参考图')
    } finally {
      isLockingConsistency.value = false
    }
  }

  return { isLockingConsistency, lastLockResult, lockConsistency, resolveScene }
}
