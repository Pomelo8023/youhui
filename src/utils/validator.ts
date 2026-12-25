/**
 * 参数校验工具
 * 借鉴导演台的validator.ts思路，重写实现
 */

export interface ValidationResult {
  valid: boolean
  errors: string[]
  warnings: string[]
}

export class Validator {
  private errors: string[] = []
  private warnings: string[] = []

  /**
   * 校验提示词
   */
  validatePrompt(prompt: string, maxLength: number = 2000): this {
    if (!prompt || !prompt.trim()) {
      this.errors.push('画面描述不能为空')
    } else if (prompt.length > maxLength) {
      this.errors.push(`画面描述不能超过${maxLength}个字符，当前${prompt.length}个字符`)
    } else if (prompt.length < 10) {
      this.warnings.push('画面描述较短，建议补充更多细节以获得更好的生成效果')
    }
    return this
  }

  /**
   * 校验分辨率
   */
  validateResolution(resolution: string, allowed: string[] = ['768原生', '720p', '1080P高质', '1080p']): this {
    if (!resolution) {
      this.errors.push('分辨率不能为空')
    } else if (!allowed.includes(resolution)) {
      this.errors.push(`不支持的分辨率: ${resolution}，支持的分辨率: ${allowed.join(', ')}`)
    }
    return this
  }

  /**
   * 校验时长
   */
  validateDuration(duration: number, min: number = 4, max: number = 12): this {
    if (duration === undefined || duration === null) {
      this.errors.push('时长不能为空')
    } else if (duration < min) {
      this.errors.push(`时长不能小于${min}秒，当前${duration}秒`)
    } else if (duration > max) {
      this.errors.push(`时长不能大于${max}秒，当前${duration}秒`)
    }
    return this
  }

  /**
   * 校验采样步数
   */
  validateSteps(steps: number, min: number = 4, max: number = 30): this {
    if (steps === undefined || steps === null) {
      this.warnings.push('未设置采样步数，将使用默认值12')
    } else if (steps < min) {
      this.warnings.push(`采样步数较少(${steps})，生成速度快但质量可能下降，建议${min}-${max}步`)
    } else if (steps > max) {
      this.warnings.push(`采样步数较多(${steps})，生成质量高但速度慢，建议${min}-${max}步`)
    }
    return this
  }

  /**
   * 校验种子
   */
  validateSeed(seed: number): this {
    if (seed !== undefined && seed !== null && seed < -1) {
      this.errors.push('种子不能小于-1，-1表示随机种子')
    }
    return this
  }

  /**
   * 校验API Key
   */
  validateApiKey(apiKey: string): this {
    if (!apiKey || !apiKey.trim()) {
      this.errors.push('API Key不能为空')
    } else if (!apiKey.startsWith('sk-')) {
      this.warnings.push('API Key格式可能不正确，通常以sk-开头')
    } else if (apiKey.length < 20) {
      this.warnings.push('API Key长度较短，可能不完整')
    }
    return this
  }

  /**
   * 校验接口地址
   */
  validateBaseUrl(baseUrl: string): this {
    if (!baseUrl || !baseUrl.trim()) {
      this.errors.push('接口地址不能为空')
    } else {
      try {
        const url = new URL(baseUrl)
        if (!url.protocol.startsWith('http')) {
          this.errors.push('接口地址必须是HTTP或HTTPS协议')
        }
      } catch {
        this.errors.push('接口地址格式不正确')
      }
    }
    return this
  }

  /**
   * 校验模型名称
   */
  validateModelName(model: string, allowed: string[] = []): this {
    if (!model || !model.trim()) {
      this.errors.push('模型名称不能为空')
    } else if (allowed.length > 0 && !allowed.includes(model)) {
      this.warnings.push(`模型${model}不在推荐列表中，推荐: ${allowed.join(', ')}`)
    }
    return this
  }

  /**
   * 校验图片URL
   */
  validateImageUrl(url: string): this {
    if (!url || !url.trim()) {
      return this
    }
    try {
      const parsed = new URL(url)
      if (!parsed.protocol.startsWith('http') && !url.startsWith('data:')) {
        this.errors.push('图片地址必须是HTTP/HTTPS URL或Data URI')
      }
    } catch {
      if (!url.startsWith('data:')) {
        this.errors.push('图片地址格式不正确')
      }
    }
    return this
  }

  /**
   * 校验生成参数（综合校验）
   */
  validateGenerationParams(params: {
    prompt: string
    resolution?: string
    duration?: number
    steps?: number
    seed?: number
    first_frame?: string
    last_frame?: string
    ref_images?: string[]
  }): this {
    this.validatePrompt(params.prompt)
    if (params.resolution) this.validateResolution(params.resolution)
    if (params.duration !== undefined) this.validateDuration(params.duration)
    if (params.steps !== undefined) this.validateSteps(params.steps)
    if (params.seed !== undefined) this.validateSeed(params.seed)
    if (params.first_frame) this.validateImageUrl(params.first_frame)
    if (params.last_frame) this.validateImageUrl(params.last_frame)
    if (params.ref_images) {
      params.ref_images.forEach((url, index) => {
        this.validateImageUrl(url)
        if (this.errors.length > 0) {
          this.errors[this.errors.length - 1] = `参考图${index + 1}: ${this.errors[this.errors.length - 1]}`
        }
      })
    }
    return this
  }

  /**
   * 获取校验结果
   */
  getResult(): ValidationResult {
    return {
      valid: this.errors.length === 0,
      errors: [...this.errors],
      warnings: [...this.warnings],
    }
  }

  /**
   * 重置校验器
   */
  reset(): this {
    this.errors = []
    this.warnings = []
    return this
  }
}

/**
 * 便捷函数：校验生成参数
 */
export function validateGenerationParams(params: {
  prompt: string
  resolution?: string
  duration?: number
  steps?: number
  seed?: number
}): ValidationResult {
  const validator = new Validator()
  return validator.validateGenerationParams(params).getResult()
}

/**
 * 便捷函数：校验LLM配置
 */
export function validateLLMConfig(config: {
  baseUrl: string
  apiKey: string
  model: string
}): ValidationResult {
  const validator = new Validator()
  validator.validateBaseUrl(config.baseUrl)
  validator.validateApiKey(config.apiKey)
  validator.validateModelName(config.model)
  return validator.getResult()
}

export default Validator
