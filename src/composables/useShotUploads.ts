/**
 * 分镜参考图 / 首帧 / 尾帧上传
 *
 * 从 ShortDrama.vue 抽出来：压缩、写回镜头、store 持久化三步原先散在页面里，
 * 现在统一在这里，页面只保留 DOM input 的触发。
 */

import { ref, type Ref } from 'vue'

/** 只约束用到的字段，避免把 Shot 全量类型拖进来 */
export interface UploadableShot {
  refImages?: string[]
  firstFrame?: string
  mode?: string
  [key: string]: any
}

export interface UseShotUploadsOptions {
  activeShot: Ref<UploadableShot | null | undefined>
  activeShotIndex: Ref<number>
  updateShot: (index: number, patch: Record<string, any>) => void
  save: () => void
  notify?: (message: string) => void
  error?: (title: string, detail?: string) => void
  /** 单测注入，默认走 canvas 压缩 */
  compress?: (file: File) => Promise<string>
}

/**
 * 上传的图先压一道：2K PNG 直接塞 localStorage 会撑爆 5MB 配额，之后整个项目存不进去
 */
export function compressImage(file: File, maxEdge = 1280, quality = 0.86): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onerror = () => reject(new Error('读取图片失败'))
    reader.onload = () => {
      const img = new Image()
      img.onerror = () => reject(new Error('图片解析失败'))
      img.onload = () => {
        const scale = Math.min(1, maxEdge / Math.max(img.width, img.height))
        const w = Math.max(1, Math.round(img.width * scale))
        const h = Math.max(1, Math.round(img.height * scale))
        const canvas = document.createElement('canvas')
        canvas.width = w
        canvas.height = h
        const ctx = canvas.getContext('2d')
        if (!ctx) {
          resolve(String(reader.result))
          return
        }
        ctx.drawImage(img, 0, 0, w, h)
        resolve(canvas.toDataURL('image/jpeg', quality))
      }
      img.src = String(reader.result)
    }
    reader.readAsDataURL(file)
  })
}

export function useShotUploads(options: UseShotUploadsOptions) {
  const isUploading = ref(false)
  const compress = options.compress || ((file: File) => compressImage(file))

  async function handleImageUpload(event: Event, type: string) {
    const input = event.target as HTMLInputElement
    const file = input.files?.[0]
    if (!file) return
    const shot = options.activeShot.value
    if (!shot) {
      input.value = ''
      return
    }

    isUploading.value = true
    let dataUrl: string
    try {
      dataUrl = await compress(file)
    } catch {
      options.error?.('这张图读不出来', '换个格式（jpg/png）再试')
      input.value = ''
      return
    } finally {
      isUploading.value = false
    }

    if (type === 'refImages') {
      const refImages = shot.refImages || []
      if (refImages.length < 5) {
        refImages.push(dataUrl)
        shot.refImages = refImages
      }
    } else if (type === 'firstFrame') {
      // 自己上传的首帧（比如豆包出的图）也算静帧：能预览、能确认，开拍门槛才放行
      shot.firstFrame = dataUrl
      // 纯文生视频模式下首帧不生效，传了图就顺手切成首帧生，省得用户以为“传了没用”
      if (shot.mode === 'T2VA') {
        shot.mode = 'I2VA'
      }
      options.updateShot(options.activeShotIndex.value, {
        stillUrl: dataUrl,
        stillRemoteUrl: '',
        stillConfirmed: false,
      })
      options.notify?.('首帧已就位，看着没问题就点「确认这帧」再开拍')
    } else {
      shot[type] = dataUrl
    }
    options.save()
    input.value = ''
  }

  function removeRefImage(index: number) {
    const shot = options.activeShot.value
    if (!shot) return
    const refImages = shot.refImages || []
    refImages.splice(index, 1)
    shot.refImages = refImages
    options.save()
  }

  return { isUploading, handleImageUpload, removeRefImage }
}
