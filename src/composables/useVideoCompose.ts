/**
 * 分镜视频合成
 *
 * 从 ShortDrama.vue 抽出来：一键成片、合成成片、传统合成三个入口
 * 都在做同一件事——把 Shot 映射成后端 shots 数组，再解析同一种响应。
 * 页面只拿结果，不再各写一遍字段兼容和错误文案。
 */

import { apiFetch, type ApiFetchOptions } from '../lib/api-base'
import { resolveApiUrl } from '../api/http'

/** 只依赖合成需要的字段，便于单测传轻量对象 */
export interface ComposableShot {
  status?: string
  outputUrl?: string
  outputPath?: string
  resultUrl?: string
  video_path?: string
  dialogue?: string
  duration?: number
}

export interface ComposeShotPayload {
  video_path: string
  dialogue: string
  duration: number
}

export interface ComposeOutcome {
  success: boolean
  outputPath: string
  url: string
  sizeMb: number
  duration: number
  warnings: string[]
  error: string
}

export interface ComposeOptions {
  addSubtitles?: boolean
  /** 单测注入，默认走统一网络层 */
  fetcher?: (input: string, init?: ApiFetchOptions) => Promise<Response>
}

/** 有生成结果、且能拿到视频地址的镜头才算可合成 */
export function isComposableShot(shot: ComposableShot): boolean {
  return shot.status === 'success' && Boolean(shot.outputUrl || shot.outputPath || shot.video_path || shot.resultUrl)
}

/** 镜头 → 后端 shots 数组元素 */
export function toComposeShot(shot: ComposableShot): ComposeShotPayload {
  // 本地绝对路径最可靠：合成/质检都直接读文件；没有才退接口地址
  const local = shot.outputPath || shot.video_path
  const remote = shot.resultUrl || shot.outputUrl
  return {
    video_path: local || (remote ? resolveApiUrl(remote) : ''),
    dialogue: shot.dialogue || '',
    duration: shot.duration || 5,
  }
}

export function collectComposeShots(shots: ComposableShot[]): ComposeShotPayload[] {
  return shots.filter(isComposableShot).map(toComposeShot)
}

function emptyOutcome(error = ''): ComposeOutcome {
  return {
    success: false,
    outputPath: '',
    url: '',
    sizeMb: 0,
    duration: 0,
    warnings: [],
    error,
  }
}

/**
 * 调后端把多个分镜拼成整片。
 * 永远返回 ComposeOutcome，不抛异常：调用方只需要判 success。
 */
export async function composeShotVideos(
  shots: ComposableShot[],
  options: ComposeOptions = {},
): Promise<ComposeOutcome> {
  const payloadShots = collectComposeShots(shots)
  if (payloadShots.length === 0) {
    return emptyOutcome('没有可合成的分镜视频')
  }

  const fetcher = options.fetcher || apiFetch
  try {
    const res = await fetcher('/video-compose/compose-from-shots', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        shots: payloadShots,
        add_subtitles: options.addSubtitles !== false,
      }),
      // 失败提示由调用方统一给，避免 apiFetch 和页面各弹一次
      silent: true,
    })
    const data: any = await res.json()
    const body: any = data?.data || {}
    if (data?.success && body?.success) {
      return {
        success: true,
        outputPath: body.output_path || '',
        url: body.url || '',
        sizeMb: Number(body.size_mb || 0),
        duration: Number(body.duration || 0),
        warnings: Array.isArray(body.warnings) ? body.warnings : [],
        error: '',
      }
    }
    return emptyOutcome(String(data?.detail || body?.error || '未知错误'))
  } catch (e) {
    return emptyOutcome(e instanceof Error ? e.message : String(e))
  }
}

/** 合成结果的可读提示，三个入口共用 */
export function describeComposeResult(outcome: ComposeOutcome, title = '合成完成！'): string {
  if (!outcome.success) return `${title.replace('完成！', '失败')}: ${outcome.error}`
  let msg = `${title}\n输出: ${outcome.outputPath}\n时长: ${outcome.duration.toFixed(1)}秒\n大小: ${outcome.sizeMb.toFixed(1)}MB`
  if (outcome.warnings.length > 0) {
    msg += `\n\n注意: ${outcome.warnings.join('\n')}`
  }
  return msg
}
