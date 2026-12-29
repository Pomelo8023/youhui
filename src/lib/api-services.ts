/**
 * 柚绘 - 综合API服务
 */
import { apiRequest } from './api-base'

// 任务队列
export async function listTasks(status?: string, limit = 50, offset = 0): Promise<any> {
  const params = new URLSearchParams()
  if (status) params.set('status', status)
  params.set('limit', String(limit))
  params.set('offset', String(offset))
  const res = await apiRequest(`/tasks/list?${params.toString()}`)
  return res.data
}

export async function getTask(jobId: string): Promise<any> {
  const res = await apiRequest(`/tasks/${jobId}`)
  return res.data
}

export async function deleteTask(jobId: string): Promise<any> {
  const res = await apiRequest(`/tasks/${jobId}`, { method: 'DELETE' })
  return res.data
}

export async function cancelTask(jobId: string): Promise<any> {
  const res = await apiRequest(`/queue/${jobId}/cancel`, { method: 'POST' })
  return res.data
}

export async function clearCompletedTasks(): Promise<any> {
  const res = await apiRequest('/tasks/clear-completed', { method: 'POST' })
  return res.data
}

export async function getQueueStats(): Promise<any> {
  const res = await apiRequest('/queue/stats')
  return res.data
}

// 工作流管理
export async function listWorkflows(modelId?: string, category?: string): Promise<any> {
  const params = new URLSearchParams()
  if (modelId) params.set('model_id', modelId)
  if (category) params.set('category', category)
  const res = await apiRequest(`/workflows?${params.toString()}`)
  // 后端返回 { success, templates, stats, total }，这里统一取出模板数组
  if (Array.isArray(res.data)) return res.data
  if (Array.isArray(res.data?.templates)) return res.data.templates
  return []
}

export async function getWorkflow(templateId: string): Promise<any> {
  const res = await apiRequest(`/workflows/${templateId}`)
  return res.data
}

export async function testWorkflow(templateId: string, testParams?: any): Promise<any> {
  const res = await apiRequest(`/workflows/${templateId}/test`, {
    method: 'POST',
    body: testParams || {},
  })
  return res.data
}

export async function checkWorkflowModels(templateId: string, comfyuiBaseDir?: string): Promise<any> {
  const params = new URLSearchParams()
  if (comfyuiBaseDir) params.set('comfyui_base_dir', comfyuiBaseDir)
  const res = await apiRequest(`/workflows/${templateId}/check-models?${params.toString()}`)
  return res.data
}

export async function importWorkflow(name: string, workflowJson: any, modelId?: string, category?: string): Promise<any> {
  const res = await apiRequest('/workflows/import', {
    method: 'POST',
    body: { name, workflow_json: workflowJson, model_id: modelId, category },
  })
  return res.data
}

export async function deleteWorkflow(templateId: string): Promise<any> {
  const res = await apiRequest(`/workflows/${templateId}`, { method: 'DELETE' })
  return res.data
}

export async function getStructuredWorkflows(): Promise<any> {
  const res = await apiRequest('/workflows/structured')
  return res.data
}

// 工作流仓库自动更新（官方内置 + 官方收录社区模板）
export async function getWorkflowUpdateStatus(): Promise<any> {
  const res = await apiRequest('/workflows/updates/status')
  return res.data
}

export async function checkWorkflowUpdates(payload: { trigger?: string; apply?: boolean; force?: boolean } = {}): Promise<any> {
  // 不在这里硬塞 apply:true：自动检查按后端偏好决定是否应用，
  // 需要立即应用时由调用方显式传 apply: true
  const res = await apiRequest('/workflows/updates/check', {
    method: 'POST',
    body: payload,
  })
  return res.data
}

export async function rollbackWorkflowUpdates(templateId?: string): Promise<any> {
  const res = await apiRequest('/workflows/updates/rollback', {
    method: 'POST',
    body: { template_id: templateId || null },
  })
  return res.data
}

export async function updateWorkflowUpdatePreferences(prefs: { auto_check?: boolean; auto_apply?: boolean }): Promise<any> {
  const res = await apiRequest('/workflows/updates/preferences', {
    method: 'PUT',
    body: prefs,
  })
  return res.data
}

export async function addWorkflowSubscription(url: string, name?: string): Promise<any> {
  const res = await apiRequest('/workflows/updates/subscriptions', {
    method: 'POST',
    body: name ? { url, name } : { url },
  })
  return res.data
}

export async function updateWorkflowSubscription(
  subscriptionId: string,
  payload: { enabled?: boolean; name?: string },
): Promise<any> {
  const res = await apiRequest(`/workflows/updates/subscriptions/${encodeURIComponent(subscriptionId)}`, {
    method: 'PUT',
    body: payload,
  })
  return res.data
}

export async function removeWorkflowSubscription(subscriptionId: string): Promise<any> {
  const res = await apiRequest(`/workflows/updates/subscriptions/${encodeURIComponent(subscriptionId)}`, {
    method: 'DELETE',
  })
  return res.data
}

// 视频合成
export async function composeVideo(videoPaths: string[], outputPath?: string): Promise<any> {
  const res = await apiRequest('/video-compose/compose', {
    method: 'POST',
    body: { video_paths: videoPaths, output_path: outputPath },
  })
  return res.data
}

export async function composeWithTransition(videoPaths: string[], transition: string, transitionDuration = 0.5, outputPath?: string): Promise<any> {
  const res = await apiRequest('/advanced/compose/with-transition', {
    method: 'POST',
    body: { video_paths: videoPaths, transition, transition_duration: transitionDuration, output_path: outputPath },
  })
  return res.data
}

// 模型管理
export async function listModels(modelType?: string, onlyEnabled = true): Promise<any> {
  const params = new URLSearchParams()
  if (modelType) params.set('model_type', modelType)
  params.set('only_enabled', String(onlyEnabled))
  const res = await apiRequest(`/models?${params.toString()}`)
  return res.data
}

export async function getModelInfo(modelId: string): Promise<any> {
  const res = await apiRequest(`/models/${modelId}`)
  return res.data
}

export async function enableModel(modelId: string): Promise<any> {
  const res = await apiRequest(`/models/${modelId}/enable`, { method: 'POST' })
  return res.data
}

export async function disableModel(modelId: string): Promise<any> {
  const res = await apiRequest(`/models/${modelId}/disable`, { method: 'POST' })
  return res.data
}

// 高级功能
export async function extendVideo(videoPath: string, targetDuration: number, prompt?: string): Promise<any> {
  const res = await apiRequest('/advanced/video/extend', {
    method: 'POST',
    body: { video_path: videoPath, target_duration: targetDuration, prompt },
  })
  return res.data
}

export async function lipSync(videoPath: string, audioPath: string): Promise<any> {
  const res = await apiRequest('/advanced/lip-sync', {
    method: 'POST',
    body: { video_path: videoPath, audio_path: audioPath },
  })
  return res.data
}

export async function generateAudio(prompt: string, type: string = 'bgm', duration?: number): Promise<any> {
  const res = await apiRequest('/advanced/audio/generate', {
    method: 'POST',
    body: { prompt, type, duration },
  })
  return res.data
}

// 系统
export async function getHealth(): Promise<any> {
  const res = await apiRequest('/health')
  return res.data
}

export async function getConfig(): Promise<any> {
  const res = await apiRequest('/config')
  return res.data
}

export async function checkFFmpeg(): Promise<any> {
  const res = await apiRequest('/video-compose/status')
  return res.data
}

// 视频合成任务（可取消、有进度）
export async function submitComposeJob(payload: {
  video_paths: string[]
  output_path?: string
  add_subtitles?: boolean
  add_bgm?: boolean
  bgm_path?: string
  crf?: number
  timeout?: number
}): Promise<any> {
  const res = await apiRequest('/video-compose/jobs', { method: 'POST', body: payload })
  return res.data
}

export async function getComposeJob(jobId: string): Promise<any> {
  const res = await apiRequest(`/video-compose/jobs/${jobId}`)
  return res.data
}

export async function cancelComposeJob(jobId: string): Promise<any> {
  const res = await apiRequest(`/video-compose/jobs/${jobId}/cancel`, { method: 'POST' })
  return res.data
}

// 系统诊断
export async function getDiagnostics(): Promise<any> {
  const res = await apiRequest('/system/diagnostics')
  // 后端返回 { success, data: { ready, summary, checks } }，拆出内层业务数据
  if (res.data && typeof res.data === 'object' && res.data.data && typeof res.data.data === 'object') {
    return res.data.data
  }
  return res.data
}

export async function checkComfyUI(url?: string): Promise<any> {
  const q = url ? `?url=${encodeURIComponent(url)}` : ''
  const res = await apiRequest(`/system/comfyui/check${q}`)
  return res.data
}

export async function getMcpInfo(): Promise<any> {
  const res = await apiRequest('/system/mcp-info')
  if (res.data && typeof res.data === 'object' && res.data.data && typeof res.data.data === 'object') {
    return res.data.data
  }
  return res.data
}

export async function getGenerationPreflight(params: {
  resolution?: string
  duration?: number
  modelId?: string
}): Promise<any> {
  const q = new URLSearchParams()
  q.set('resolution', params.resolution || '480p')
  q.set('duration', String(params.duration || 5))
  if (params.modelId) q.set('model_id', params.modelId)
  const res = await apiRequest(`/system/preflight?${q.toString()}`)
  if (res.data && typeof res.data === 'object' && res.data.data && typeof res.data.data === 'object') {
    return res.data.data
  }
  return res.data
}

export async function checkFFmpegDetail(path?: string): Promise<any> {
  const q = path ? `?path=${encodeURIComponent(path)}` : ''
  const res = await apiRequest(`/system/ffmpeg/check${q}`)
  return res.data
}

export async function validateWorkflow(payload: { workflow?: any; path?: string }): Promise<any> {
  const res = await apiRequest('/system/workflow/validate', { method: 'POST', body: payload })
  return res.data
}

export async function validateAllWorkflows(limit = 50): Promise<any> {
  const res = await apiRequest(`/system/workflows/validate-all?limit=${limit}`)
  if (res.data && typeof res.data === 'object' && res.data.data && typeof res.data.data === 'object') {
    return res.data.data
  }
  return res.data
}

export async function getSettings(): Promise<any> {
  const res = await apiRequest('/system/settings')
  // 后端返回 { success, data: {...设置} }，拆出内层设置对象
  if (res.data && typeof res.data === 'object' && res.data.data && typeof res.data.data === 'object') {
    return res.data.data
  }
  return res.data
}

export async function updateSettings(payload: Record<string, any>): Promise<any> {
  const res = await apiRequest('/system/settings', { method: 'PUT', body: payload })
  if (!res.ok) {
    const detail = res.data?.detail || res.data?.message || `保存设置失败（HTTP ${res.status}）`
    throw new Error(typeof detail === 'string' ? detail : JSON.stringify(detail))
  }
  if (res.data && typeof res.data === 'object' && res.data.success === false) {
    throw new Error(res.data.detail || res.data.message || '保存设置失败')
  }
  return res.data?.data ?? res.data
}
