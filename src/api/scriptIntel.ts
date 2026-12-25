/**
 * 柚绘 - 剧本智能（script-intel）接口层
 *
 * 原来这些请求散落在 ShortDrama.vue 里，每处都要自己拼 URL、写 header、
 * 自己 res.json()。现在统一收在这里：改接口只改一个文件，页面只调方法名。
 */

import { apiJson } from './http'

/** 后端统一返回结构：{ success, data, detail } */
export interface IntelResult<T = any> {
  success: boolean
  data?: T
  detail?: string
  message?: string
  [key: string]: unknown
}

/** 剧本拆解出的角色/场景/道具 */
export interface ExtractedEntity {
  name: string
  [key: string]: unknown
}

export interface ExtractResult {
  characters?: ExtractedEntity[]
  scenes?: ExtractedEntity[]
  props?: ExtractedEntity[]
  summary?: string
}

const BASE = '/script-intel'

function post<T = any>(path: string, body?: unknown): Promise<IntelResult<T>> {
  return apiJson<IntelResult<T>>(`${BASE}${path}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
  })
}

export const scriptIntel = {
  /** 从剧本文本里抽取角色、场景、道具 */
  extract(scriptText: string) {
    return post<ExtractResult>('/extract', { script_text: scriptText })
  },

  /**
   * 剧本分析（统一入口）：云端主、本地副，结果永远是草稿。
   * 传 provider=auto 时后端先试云端、失败再试本地。
   */
  analyze(payload: {
    text: string
    provider?: 'auto' | 'cloud' | 'local'
    base_url?: string
    api_key?: string
    model?: string
  }) {
    return post<ExtractResult>('/analyze', {
      text: payload.text,
      provider: payload.provider || 'auto',
      base_url: payload.base_url || '',
      api_key: payload.api_key || '',
      model: payload.model || '',
    })
  },

  /** 给角色批量生成参考图 */
  generateReferences(characters: unknown[]) {
    return post('/generate-references', { characters })
  },

  /** 把角色/场景绑定到分镜 */
  bindShots(payload: {
    shots: unknown[]
    characters: unknown[]
    scenes: unknown[]
    props: unknown[]
  }) {
    return post('/bind-shots', payload)
  },

  /** 匹配音色 */
  matchVoices(characters: unknown[]) {
    return post('/match-voices', { characters })
  },

  /**
   * 一致性注入：角色/场景参考图 + 固定描述拼进提示词。
   * characters/scene 要用后端认的 snake_case（见 lib/consistency.ts 的 toIntel*）。
   */
  injectConsistency(payload: {
    prompt: string
    characters: unknown[]
    scene?: unknown
    props?: unknown[]
    backend?: 'auto' | 'agnes' | 'comfyui'
  }) {
    return post<{ prompt: string; ref_images: string[]; mode: string; warnings: string[] }>(
      '/inject-consistency',
      { props: [], backend: 'auto', ...payload },
    )
  },

  /** 角色一致性检查（人脸/外观） */
  checkConsistency(payload: { shots: unknown[]; characters: unknown[]; threshold: number }) {
    return post('/check-consistency', payload)
  },

  /** 成本预估 */
  estimateCost(payload: {
    shot_count: number
    seconds_per_shot: number
    character_count: number
    reference_images_per_shot: number
    [key: string]: unknown
  }) {
    return post('/estimate-cost', payload)
  },

  /** 一键生产：抽取 → 参考图 → 音色 → 绑定 */
  oneClick(payload: Record<string, unknown>) {
    return post('/one-click', payload)
  },

  /** 剧本一致性检查（文字层） */
  checkScriptConsistency(shots: unknown[]) {
    return post('/check-script-consistency', { shots })
  },

  /** 给单个镜头生成最终提示词 */
  buildPrompt(payload: Record<string, unknown>) {
    return post('/build-prompt', payload)
  },

  /** 角色转面表 */
  generateCharacterSheet(payload: Record<string, unknown>) {
    return post('/generate-character-sheet', payload)
  },

  /** 场景环绕表 */
  generateSceneSheet(payload: Record<string, unknown>) {
    return post('/generate-scene-sheet', payload)
  },

  /** 参考图编号 */
  numberReferences(payload: Record<string, unknown>) {
    return post('/number-references', payload)
  },

  /** 剧本结构校验 */
  validateScript(shots: unknown[]) {
    return post('/validate-script', { shots })
  },

  /** 生成准入检查（分辨率/时长/参考数） */
  checkAdmission(payload: Record<string, unknown>) {
    return post('/check-admission', payload)
  },

  /** 套用提示词规则 */
  applyPromptRules(payload: Record<string, unknown>) {
    return post('/apply-prompt-rules', payload)
  },

  /** 项目概览 */
  projectSummary() {
    return apiJson<IntelResult>(`${BASE}/project/summary`)
  },

  /** 演示打包 */
  createPresentationBundle(payload: Record<string, unknown>) {
    return post('/presentation-bundle/create', payload)
  },

  /** 检索项目记忆（原来 URL 少了个问号，一直 404） */
  searchMemory(keyword: string, projectId = 'default') {
    const query = new URLSearchParams({ keyword, project_id: projectId })
    return apiJson<IntelResult>(`${BASE}/memory/search?${query.toString()}`)
  },

  /** 可用画风列表 */
  styles() {
    return apiJson<IntelResult<{ styles: unknown[]; current: string }>>(`${BASE}/styles`)
  },

  /** 切换当前画风 */
  setStyle(styleId: string) {
    return post('/styles/set', { style_id: styleId })
  },

  /** 导入剧本并按场次拆分 */
  importScript(text: string) {
    return post('/import-script', { text })
  },

  /** 导出剪映草稿 */
  exportJianying(clips: unknown[], draftName = '柚绘导出') {
    return post('/export-jianying', { clips, draft_name: draftName })
  },

  /** 从已生成视频里抽尾帧 */
  captureEndFrame(shotId: string, videoPath: string) {
    return post('/capture-end-frame', { shot_id: shotId, video_path: videoPath })
  },

  /** 取首尾帧串联参数 */
  getKeyframeParams(payload: Record<string, unknown>) {
    return post('/get-keyframe-params', payload)
  },
}

export default scriptIntel
