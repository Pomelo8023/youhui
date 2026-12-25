/**
 * 通用动态适配器
 * 用于用户添加的模型，根据模型配置自动调用后端API
 */

import { BaseModelAdapter, GenerateParams, JobStatus, ModelResult, ModelCapabilities } from './baseAdapter'
import type { GenerationStatus } from '../../types'
import { apiClient } from '../client'

/** 模型配置类型 */
interface ModelConfig {
  name?: string
  type?: 'local' | 'cloud'
  description?: string
  capability?: ModelCapabilities
  [key: string]: unknown
}

/** 生成响应 */
interface GenerateResponse {
  success: boolean
  data?: { job_id?: string }
  job_id?: string
  message?: string
  error?: string
}

/** 状态响应 */
interface StatusResponse {
  success: boolean
  data?: {
    status?: GenerationStatus
    progress?: number
    message?: string
  }
  status?: GenerationStatus
  progress?: number
  message?: string
}

/** 结果响应 */
interface ResultResponse {
  success: boolean
  /** 后端 /generate/{id}/result 的真实结构 */
  result?: {
    type?: 'video' | 'image' | 'audio'
    url?: string
    video_url?: string
    local_path?: string
    path?: string
    metadata?: Record<string, unknown>
  }
  data?: {
    type?: 'video' | 'image' | 'audio'
    url?: string
    video_url?: string
    local_path?: string
    path?: string
    metadata?: Record<string, unknown>
  }
  message?: string
}

export class GenericAdapter extends BaseModelAdapter {
  private _modelId: string
  private _modelName: string
  private _modelType: 'local' | 'cloud'
  private modelConfig: ModelConfig | null = null

  constructor(modelId: string, modelConfig: ModelConfig | null = null) {
    super()
    this._modelId = modelId
    this._modelName = modelConfig?.name || modelId
    this._modelType = modelConfig?.type === 'cloud' ? 'cloud' : 'local'
    this.modelConfig = modelConfig
  }

  get modelId(): string {
    return this._modelId
  }

  get modelName(): string {
    return this._modelName
  }

  get modelType(): 'local' | 'cloud' {
    return this._modelType
  }

  /**
   * 更新模型配置
   */
  updateConfig(config: ModelConfig): void {
    this.modelConfig = config
    if (config?.name) this._modelName = config.name
    if (config?.type) this._modelType = config.type === 'cloud' ? 'cloud' : 'local'
  }

  /**
   * 生成视频
   */
  async generate(params: GenerateParams): Promise<{ job_id: string; status: GenerationStatus }> {
    try {
      const data = await apiClient.post<GenerateResponse>('/generate', {
        model_id: this._modelId,
        ...params,
      }, 180000)

      if (data.success) {
        const jobId = data.data?.job_id || data.job_id || `generic_${Date.now()}`
        return {
          job_id: jobId,
          status: 'waiting' as GenerationStatus,
        }
      } else {
        throw new Error(data.message || data.error || '生成失败')
      }
    } catch (error) {
      console.error(`[GenericAdapter] 生成失败:`, error)
      throw error
    }
  }

  /**
   * 获取任务状态
   */
  async getStatus(jobId: string): Promise<JobStatus> {
    try {
      const data = await apiClient.get<StatusResponse>(`/generate/${jobId}/status?model_id=${this._modelId}`)

      if (data.success) {
        return {
          job_id: jobId,
          status: (data.data?.status || data.status || 'unknown') as GenerationStatus,
          progress: data.data?.progress || data.progress || 0,
          message: data.data?.message || data.message,
        }
      }
      return {
        job_id: jobId,
        status: 'error' as GenerationStatus,
        progress: 0,
        message: data.message || '获取状态失败',
      }
    } catch (error: any) {
      const httpStatus = typeof error?.status === 'number' ? error.status : 0
      // 4xx（任务不存在/参数错）直接判失败；网络抖动、超时、5xx 抛出去交给轮询的指数退避重试
      if (httpStatus >= 400 && httpStatus < 500) {
        console.error(`[GenericAdapter] 获取状态失败:`, error)
        return {
          job_id: jobId,
          status: 'error' as GenerationStatus,
          progress: 0,
          message: error?.message || '获取状态失败',
        }
      }
      console.warn(`[GenericAdapter] 获取状态暂时失败，稍后重试:`, error?.message || error)
      throw error
    }
  }

  /**
   * 获取任务结果
   */
  async getResult(jobId: string): Promise<ModelResult> {
    try {
      const data = await apiClient.get<ResultResponse>(`/generate/${jobId}/result?model_id=${this._modelId}`)

      if (data.success) {
        // 后端返回 { success, job_id, result }；这里兼容旧的 data 包裹结构
        const result = data.result || data.data || {}
        return {
          type: (result.type || 'video') as 'video' | 'image' | 'audio',
          url: result.url || result.video_url,
          local_path: result.local_path || result.path,
          metadata: result.metadata as Record<string, unknown> | undefined,
        }
      }
      throw new Error(data.message || '获取结果失败')
    } catch (error) {
      console.error(`[GenericAdapter] 获取结果失败:`, error)
      throw error
    }
  }

  /**
   * 获取模型能力声明
   */
  async getCapabilities(): Promise<ModelCapabilities> {
    if (this.modelConfig?.capability) {
      return this.modelConfig.capability
    }

    // 默认能力
    return {
      name: this._modelName,
      type: this._modelType,
      description: this.modelConfig?.description || '',
      params: {
        prompt: { type: 'string', required: true, label: '画面描述' },
        steps: { type: 'int', required: false, label: '采样步数', default: 12, min: 4, max: 30 },
        seed: { type: 'int', required: false, label: '随机种子', default: -1 },
      },
      output: {
        type: 'video',
        format: 'mp4',
        has_audio: true,
      },
    }
  }

  /**
   * 取消任务
   */
  async cancel(jobId: string): Promise<boolean> {
    try {
      await apiClient.post(`/queue/${jobId}/cancel`, {})
      return true
    } catch (error) {
      console.error(`[GenericAdapter] 取消任务失败:`, error)
      return false
    }
  }
}

export default GenericAdapter
