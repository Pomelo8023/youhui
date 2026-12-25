/**
 * 模型适配器注册表
 * 对应后端的ModelRegistry
 */

import { BaseModelAdapter } from './baseAdapter'
import { MiniMaxH3Adapter } from './minimaxH3Adapter'
import { AgnesVideoAdapter } from './agnesVideoAdapter'
import { GenericAdapter } from './genericAdapter'

class ModelAdapterRegistry {
  private adapters: Map<string, BaseModelAdapter> = new Map()

  constructor() {
    // 注册默认适配器
    this.register(new MiniMaxH3Adapter('local'))
    this.register(new MiniMaxH3Adapter('cloud'))
    this.register(new AgnesVideoAdapter())
  }

  /**
   * 注册适配器
   */
  register(adapter: BaseModelAdapter): void {
    this.adapters.set(adapter.modelId, adapter)
  }

  /**
   * 动态注册用户添加的模型
   */
  registerUserModel(modelId: string, modelConfig: any = null): void {
    if (this.hasAdapter(modelId)) {
      // 如果已存在，更新配置
      const existing = this.getAdapter(modelId)
      if (existing instanceof GenericAdapter) {
        existing.updateConfig(modelConfig)
      }
      return
    }
    const adapter = new GenericAdapter(modelId, modelConfig)
    this.register(adapter)
    // console.log(`[ModelAdapterRegistry] 动态注册用户模型: ${modelId}`)
  }

  /**
   * 批量注册用户模型
   */
  registerUserModels(models: any[]): void {
    models.forEach(model => {
      this.registerUserModel(model.id, model)
    })
  }

  /**
   * 获取适配器
   */
  getAdapter(modelId: string): BaseModelAdapter {
    const adapter = this.adapters.get(modelId)
    if (!adapter) {
      // 如果不存在，尝试动态注册
      console.warn(`[ModelAdapterRegistry] 适配器不存在，尝试动态注册: ${modelId}`)
      this.registerUserModel(modelId)
      return this.adapters.get(modelId)!
    }
    return adapter
  }

  /**
   * 检查适配器是否存在
   */
  hasAdapter(modelId: string): boolean {
    return this.adapters.has(modelId)
  }

  /**
   * 获取所有已注册的适配器
   */
  listAdapters(): BaseModelAdapter[] {
    return Array.from(this.adapters.values())
  }

  /**
   * 获取所有模型ID
   */
  listModelIds(): string[] {
    return Array.from(this.adapters.keys())
  }

  /**
   * 移除适配器
   */
  unregister(modelId: string): boolean {
    return this.adapters.delete(modelId)
  }
}

// 单例
let registry: ModelAdapterRegistry | null = null

export function getModelAdapterRegistry(): ModelAdapterRegistry {
  if (!registry) {
    registry = new ModelAdapterRegistry()
  }
  return registry
}

export function getAdapter(modelId: string): BaseModelAdapter {
  return getModelAdapterRegistry().getAdapter(modelId)
}

export function registerUserModel(modelId: string, modelConfig: any = null): void {
  getModelAdapterRegistry().registerUserModel(modelId, modelConfig)
}

export function registerUserModels(models: any[]): void {
  getModelAdapterRegistry().registerUserModels(models)
}

export function listAdapters(): BaseModelAdapter[] {
  return getModelAdapterRegistry().listAdapters()
}

export default ModelAdapterRegistry
