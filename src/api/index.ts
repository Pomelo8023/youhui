/**
 * API统一出口（仅导出模型适配器与 generationService 实际使用的入口；
 * 旧 modelsApi / healthApi / workflowsApi 重复封装已移除，通用接口走 @/lib/api-base / @/api/http）
 */

export { apiClient, ApiError } from './client'
export { BaseModelAdapter } from './adapters/baseAdapter'
export type { GenerateParams, JobStatus, ModelResult } from './adapters/baseAdapter'
export {
  default as ModelAdapterRegistry,
  getModelAdapterRegistry,
  getAdapter,
  listAdapters,
  registerUserModel,
  registerUserModels,
} from './adapters/registry'
