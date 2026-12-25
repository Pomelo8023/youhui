/**
 * MiniMax H3 模型适配器
 * 支持本地和云端两种模式
 */

import { BaseModelAdapter, GenerateParams, JobStatus, ModelResult, ModelCapabilities } from './baseAdapter'
import { apiClient } from '../client'
import type { GenerationStatus } from '../../types'

export class MiniMaxH3Adapter extends BaseModelAdapter {
  readonly modelId: string
  readonly modelName: string
  readonly modelType: 'local' | 'cloud'

  constructor(type: 'local' | 'cloud' = 'local') {
    super()
    this.modelType = type
    this.modelId = type === 'local' ? 'minimax-h3-local' : 'minimax-h3-cloud'
    this.modelName = type === 'local' ? 'MiniMax H3 (本地)' : 'MiniMax H3 (云端)'
  }

  async generate(params: GenerateParams): Promise<{ job_id: string; status: GenerationStatus }> {
    const response = await apiClient.post<{
      success: boolean
      job_id: string
      model_id: string
      status: GenerationStatus
      message: string
      error?: { code: string; message: string; category: string }
    }>('/generate', {
      model_id: this.modelId,
      prompt: params.prompt,
      resolution: params.resolution,
      duration: params.duration,
      steps: params.steps,
      seed: params.seed,
      first_frame: params.first_frame,
      last_frame: params.last_frame,
      ref_images: params.ref_images,
      extra_params: params.extra_params,
    }, 180000)  // 后端提交前要上传参考图/首帧，30 秒默认超时不够

    // 检查后端返回是否成功，如果失败则抛出异常
    if (!response.success) {
      const errorMessage = response.error?.message || response.message || '生成失败'
      throw new Error(errorMessage)
    }

    return {
      job_id: response.job_id,
      status: response.status,
    }
  }

  async getStatus(jobId: string): Promise<JobStatus> {
    const response = await apiClient.get<{
      success: boolean
      job_id: string
      status: GenerationStatus
      progress: number
      message: string
    }>(`/generate/${jobId}/status`, {
      model_id: this.modelId,
    })

    return {
      job_id: response.job_id,
      status: response.status,
      progress: response.progress,
      message: response.message,
    }
  }

  async getResult(jobId: string): Promise<ModelResult> {
    const response = await apiClient.get<{
      success: boolean
      job_id: string
      result: {
        type: string
        url?: string
        local_path?: string
        metadata?: Record<string, any>
      }
    }>(`/generate/${jobId}/result`, {
      model_id: this.modelId,
    })

    return {
      type: response.result.type as 'video' | 'image' | 'audio',
      url: response.result.url,
      local_path: response.result.local_path,
      metadata: response.result.metadata,
    }
  }

  async getCapabilities(): Promise<ModelCapabilities> {
    const response = await apiClient.get<{
      success: boolean
      model_id: string
      capabilities: ModelCapabilities
    }>(`/models/${this.modelId}/capabilities`)

    return response.capabilities
  }

  async cancel(jobId: string): Promise<boolean> {
    // 后端已实现：删队列 + /interrupt + 释放显存；本地 H3 取消后不再继续烧卡
    try {
      const res = await apiClient.post<{ success: boolean }>(`/queue/${jobId}/cancel`, {})
      return Boolean(res?.success)
    } catch (e) {
      console.warn('[MiniMaxH3Adapter] 取消任务失败:', e)
      return false
    }
  }
}

export default MiniMaxH3Adapter
