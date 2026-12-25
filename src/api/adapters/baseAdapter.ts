/**
 * 基础模型适配器接口
 * 对应后端的BaseModelAdapter
 */

import type { GenerationStatus } from '../../types'

export interface GenerateParams {
  prompt: string
  resolution?: string
  duration?: number
  steps?: number
  seed?: number
  first_frame?: string
  last_frame?: string
  ref_images?: string[]
  [key: string]: any
}

export interface JobStatus {
  job_id: string
  status: GenerationStatus
  progress: number
  message?: string
}

export interface ModelResult {
  type: 'video' | 'image' | 'audio'
  url?: string
  local_path?: string
  metadata?: Record<string, any>
}

export interface ModelCapabilities {
  name: string
  type: 'local' | 'cloud'
  description?: string
  params: Record<string, {
    type: string
    required?: boolean
    label?: string
    options?: string[]
    default?: any
    min?: number
    max?: number
  }>
  output?: {
    type: string
    format?: string
    has_audio?: boolean
  }
}

export abstract class BaseModelAdapter {
  abstract readonly modelId: string
  abstract readonly modelName: string
  abstract readonly modelType: 'local' | 'cloud'

  /**
   * 提交生成任务
   */
  abstract generate(params: GenerateParams): Promise<{ job_id: string; status: GenerationStatus }>

  /**
   * 获取任务状态
   */
  abstract getStatus(jobId: string): Promise<JobStatus>

  /**
   * 获取生成结果
   */
  abstract getResult(jobId: string): Promise<ModelResult>

  /**
   * 获取模型能力声明
   */
  abstract getCapabilities(): Promise<ModelCapabilities>

  /**
   * 取消任务
   */
  abstract cancel(jobId: string): Promise<boolean>
}

export default BaseModelAdapter
