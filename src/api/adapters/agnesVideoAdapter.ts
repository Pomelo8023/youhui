/**
 * Agnes Video 2.5 Flash 模型适配器
 * 云端视频生成，支持文生视频/首尾帧/参考图
 */

import { BaseModelAdapter, GenerateParams, JobStatus, ModelResult, ModelCapabilities } from './baseAdapter'
import { apiClient } from '../client'
import type { GenerationStatus } from '../../types'

export class AgnesVideoAdapter extends BaseModelAdapter {
  readonly modelId = 'agnes-video-cloud'
  readonly modelName = 'Agnes Video 2.5 Flash'
  readonly modelType: 'local' | 'cloud' = 'cloud'

  async generate(params: GenerateParams): Promise<{ job_id: string; status: GenerationStatus }> {
    // 映射参数到Agnes API格式
    // Agnes 只认 text / keyframe / reference；镜头里的 T2VA、I2VA 不能直接透传
    const refImages = Array.isArray(params.ref_images) ? params.ref_images.filter(Boolean) : []
    let mode: 'text' | 'keyframe' | 'reference' = 'text'
    if (params.first_frame || params.last_frame) mode = 'keyframe'
    else if (refImages.length > 0) mode = 'reference'

    const extras = (params.extra_params && typeof params.extra_params === 'object') ? params.extra_params : {}
    const secondsRaw = Number(extras.seconds ?? params.duration ?? 5)
    const seconds = Number.isFinite(secondsRaw) ? Math.min(12, Math.max(4, Math.round(secondsRaw))) : 5
    const arRaw = String(extras.aspect_ratio || '')
    const aspectRatio = ['16:9', '9:16', '1:1', '4:3', '3:4', '21:9'].includes(arRaw)
      ? arRaw
      : this._mapResolution(String(extras.resolution || params.resolution || ''))

    const body: any = {
      prompt: params.prompt,
      mode,
      seconds,
      aspect_ratio: aspectRatio,
    }

    if (params.seed && params.seed > 0) {
      body.seed = params.seed
    }

    // 首尾帧模式
    if (mode === 'keyframe') {
      if (params.first_frame) body.first_frame = params.first_frame
      if (params.last_frame) body.last_frame = params.last_frame
    }

    // 参考图模式（角色一致性靠它，不能丢）
    if (refImages.length > 0) {
      body.images = refImages.slice(0, 5)
    }

    const response = await apiClient.post<{
      success: boolean
      data: {
        task_id: string
        video_id: string
        status: string
      }
      message?: string
    }>('/agnes/video/generate', body)

    if (!response.success) {
      throw new Error(response.message || 'Agnes视频生成失败')
    }

    return {
      job_id: response.data.task_id,
      status: 'waiting' as GenerationStatus,
    }
  }

  async getStatus(jobId: string): Promise<JobStatus> {
    const response = await apiClient.get<{
      success: boolean
      data: {
        status: string
        progress: number
        video_url?: string
        message?: string
      }
    }>(`/agnes/video/status/${jobId}`)

    if (!response.success) {
      return {
        job_id: jobId,
        status: 'error' as GenerationStatus,
        progress: 0,
        message: '查询状态失败',
      }
    }

    // 映射Agnes状态到GenerationStatus
    const statusMap: Record<string, GenerationStatus> = {
      pending: 'waiting',
      queued: 'waiting',
      processing: 'generating',
      running: 'generating',
      in_progress: 'generating',
      completed: 'success',
      success: 'success',
      failed: 'error',
      error: 'error',
      cancelled: 'cancelled',
      timeout: 'error',
    }

    const agnesStatus = response.data.status || 'pending'
    const status = statusMap[agnesStatus] || 'generating'

    return {
      job_id: jobId,
      status,
      progress: response.data.progress || 0,
      message: response.data.message || agnesStatus,
    }
  }

  async getResult(jobId: string): Promise<ModelResult> {
    const response = await apiClient.get<{
      success: boolean
      data: {
        status: string
        progress: number
        video_url?: string
        message?: string
      }
    }>(`/agnes/video/status/${jobId}`)

    return {
      type: 'video',
      url: response.data.video_url,
      metadata: {
        engine: 'agnes-video-2.5-flash',
        resolution: '720P',
        task_id: jobId,
      },
    }
  }

  async getCapabilities(): Promise<ModelCapabilities> {
    return {
      name: this.modelName,
      type: 'cloud',
      description: 'Agnes Video 2.5 Flash 云端视频生成，支持文生视频/首尾帧/参考图，720P，限时免费',
      params: {
        prompt: { type: 'string', required: true, label: '画面描述' },
        mode: {
          type: 'string',
          required: false,
          label: '生成模式',
          options: ['text', 'keyframe', 'reference'],
          default: 'text',
        },
        duration: { type: 'number', required: false, label: '时长(秒)', min: 4, max: 12, default: 5 },
        aspect_ratio: {
          type: 'select',
          required: false,
          label: '画幅',
          options: ['16:9', '9:16', '1:1', '4:3', '3:4', '21:9'],
          default: '16:9',
        },
        seed: { type: 'number', required: false, label: '随机种子', default: -1 },
      },
      output: {
        type: 'video',
        format: 'mp4',
        has_audio: true,
      },
    }
  }

  async cancel(jobId: string): Promise<boolean> {
    console.warn('[AgnesVideoAdapter] Agnes API暂不支持取消任务')
    return false
  }

  /**
   * 将分辨率字符串映射为宽高比
   */
  private _mapResolution(resolution?: string): string {
    if (!resolution) return '16:9'
    const r = resolution.toLowerCase()
    if (r.includes('9:16') || r.includes('竖屏')) return '9:16'
    if (r.includes('1:1') || r.includes('方形')) return '1:1'
    if (r.includes('4:3')) return '4:3'
    if (r.includes('3:4')) return '3:4'
    if (r.includes('21:9')) return '21:9'
    return '16:9'
  }
}

export default AgnesVideoAdapter
