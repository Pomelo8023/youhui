/**
 * 手机端项目快照保存与任务结果回填镜头。
 *
 * 任务在「任务」页后台完成时也要把镜头结果写回服务端项目，
 * 这样电脑端刷新/同步时能直接看到手机生成出来的视频，反过来也一样。
 */
import { apiFetch } from './api-base'
import { mediaKindFromUrl } from './media-url'
import { useShortDramaStore } from '../stores/shortDrama'
import { useAssetLibraryStore } from '../stores/assetLibrary'

/** 把单条生成任务的状态/结果回填到对应镜头（按 shot.taskId 关联） */
export function applyGenerationTaskToShots(store: any, taskId: string, task: any): boolean {
  if (!task) return false
  const idx = store.shots.findIndex((s: any) => s.taskId === taskId || (task.jobId && s.taskId === task.jobId))
  if (idx < 0) return false
  const shot: any = store.shots[idx]
  let patched: Record<string, unknown> | null = null
  if (task.status === 'success') {
    const url = task.result?.url || task.result?.videoUrl || shot.outputUrl || shot.resultUrl || ''
    const localPath = task.result?.local_path || task.result?.localPath || shot.outputPath || shot.video_path || ''
    const resultType = String(task.result?.type || task.type || '').toLowerCase()
    const isImage = resultType === 'image' || resultType === 'audio' || mediaKindFromUrl(url) === 'image'
    if (
      shot.status !== 'success' ||
      shot.progress !== 100 ||
      (url && url !== (shot.outputUrl || '')) ||
      (localPath && localPath !== (shot.outputPath || '')) ||
      (isImage && shot.video_path)
    ) {
      patched = {
        status: 'success',
        progress: 100,
        error: undefined,
        outputUrl: url,
        resultUrl: url,
        outputPath: localPath,
        // 图片/音频结果不能写入 video_path，否则手机端会把它当视频来播放和合成
        video_path: isImage ? '' : localPath,
        ...(isImage ? { outputType: resultType || 'image' } : {}),
      }
    }
  } else if (task.status === 'error' || task.status === 'cancelled') {
    const err = task.error || task.message || '生成失败'
    if (shot.status !== 'error' || shot.error !== err || shot.progress !== task.progress) {
      patched = { status: 'error', progress: 0, error: err }
    }
  } else if (shot.status !== task.status || shot.progress !== task.progress) {
    patched = { status: task.status, progress: task.progress || 0, error: undefined }
  }
  if (!patched) return false
  store.updateShot(idx, patched)
  return true
}

/** 把当前任务表全量回填到镜头，返回是否有变化 */
export function reconcileTasksToShots(store: any, tasks: Map<string, any>, onChange?: (changed: boolean, terminal: boolean) => void): boolean {
  let changed = false
  let terminal = false
  tasks.forEach((task: any, taskId: string) => {
    const idx = store.shots.findIndex((s: any) => s.taskId === taskId || (task?.jobId && s.taskId === task.jobId))
    if (idx < 0) return
    const prevStatus = store.shots[idx]?.status
    if (applyGenerationTaskToShots(store, taskId, task)) {
      changed = true
      if ((task.status === 'success' || task.status === 'error' || task.status === 'cancelled') && prevStatus !== task.status) {
        terminal = true
      }
    }
  })
  if (changed) onChange?.(changed, terminal)
  return changed
}

/** 服务端项目 ID 统一以 proj_ 开头；本地占位项目是 project_ 时间戳 */
export function isServerProjectId(id: unknown): boolean {
  return /^proj_/.test(String(id || '').trim())
}

export function getMobileProjectId(): string {
  const store = useShortDramaStore()
  const fromStore = String(store.project?.id || '').trim()
  if (isServerProjectId(fromStore)) return fromStore
  try {
    const fromStorage = String(localStorage.getItem('youhui_mobile_last_project') || '').trim()
    return isServerProjectId(fromStorage) ? fromStorage : ''
  } catch {
    return ''
  }
}

let assetSyncChain: Promise<unknown> = Promise.resolve()

/** 只同步素材到当前服务端项目，带上 characters/scenes，避免手机刚改的素材被旧项目快照覆盖；不碰镜头 */
export function saveMobileAssetsSnapshot(): Promise<boolean> {
  const run = async (): Promise<boolean> => {
    const id = String(getMobileProjectId() || '')
    if (!id) return false
    const library = useAssetLibraryStore()
    try {
      const res = await apiFetch('/creative/projects/save', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          id,
          characters: library.characters,
          scenes: library.scenes,
        }),
        silent: true,
      })
      if (!res.ok) return false
      const body: any = await res.json().catch(() => ({}))
      if (body && body.success === false) return false
      return true
    } catch {
      return false
    }
  }
  const task = assetSyncChain.catch(() => undefined).then(run)
  assetSyncChain = task.catch(() => false)
  return task
}

/** 打开创作页读取项目前，等素材同步任务落盘，避免刚在素材页改的角色/场景被旧项目详情覆盖 */
export function waitForMobileAssetsSync(): Promise<void> {
  return assetSyncChain.then(() => undefined, () => undefined)
}

export async function saveMobileProjectSnapshot(projectId?: string): Promise<boolean> {
  const store = useShortDramaStore()
  const library = useAssetLibraryStore()
  const explicitId = String(projectId || '').trim()
  const id = isServerProjectId(explicitId) ? explicitId : getMobileProjectId()
  if (!id) return false
  const project: any = store.project
  const mobileState = {
    title: project.title,
    description: project.description,
    script: project.script || '',
    episodes: project.episodes,
    currentEpisode: store.currentEpisode,
    stylePrompt: project.stylePrompt || '',
    globalParams: project.globalParams,
    characterIds: project.characterIds,
    sceneIds: project.sceneIds,
    status: project.status,
    createdAt: project.createdAt,
    shots: project.shots,
  }
  try {
    const res = await apiFetch('/creative/projects/save', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        id,
        name: project.title || '未命名短剧',
        description: project.description || '',
        shots: store.shots,
        characters: library.characters,
        scenes: library.scenes,
        settings: { __mobileState: mobileState },
      }),
      silent: true,
    })
    if (!res.ok) return false
    const body: any = await res.json().catch(() => ({}))
    if (body && body.success === false) return false
    try { localStorage.setItem('youhui_mobile_last_project', id) } catch { /* ignore */ }
    return true
  } catch {
    return false
  }
}