/**
 * 柚绘 - 创作工具API服务
 * 封装：智能分镜、项目管理、模板库、视频编辑、批量导出、高级功能
 */

import { API_BASE_URL, API_ENDPOINTS, apiRequest } from './api-base'

// ============================================================
// 类型定义
// ============================================================

export interface StoryboardShot {
  index: number
  shot_type: string
  camera_movement: string
  camera_angle: string
  duration: number
  prompt: string
  dialogue: string
  characters: string[]
  scene: string
  transition: string
}

export interface Project {
  id: string
  name: string
  description: string
  type: 'drama' | 'comic'
  created_at: number
  updated_at: number
  shots: any[]
  characters: any[]
  scenes: any[]
  settings: any
  versions: any[]
}

export interface Template {
  id: string
  name: string
  description: string
  category: string
  tags: string[]
  created_at: number
  shot_count: number
  shots?: any[]
  characters?: any[]
  scenes?: any[]
  settings?: any
}

export interface VideoInfo {
  duration: number
  size: number
  bit_rate: number
  width: number
  height: number
  fps: number
  codec: string
}

// ============================================================
// 智能分镜API
// ============================================================

export async function generateStoryboard(
  script: string,
  options: {
    style?: string
    shotCount?: number
    durationPerShot?: number
    useLLM?: boolean
  } = {}
): Promise<{ shots: StoryboardShot[]; count: number; llmPrompt?: string }> {
  const res = await apiRequest(API_ENDPOINTS.STORYBOARD_GENERATE, {
    method: 'POST',
    body: {
      script,
      style: options.style || 'cinematic',
      shot_count: options.shotCount || 10,
      duration_per_shot: options.durationPerShot || 5.0,
      use_llm: options.useLLM || false
    }
  })

  if (!res.ok) {
    throw new Error(res.data?.detail || '智能分镜失败，检查后端是否在线')
  }

  // 后端把结果包在 data 里：{ success, mode, data: { shots, count } }
  const payload = res.data?.data || res.data || {}

  if (res.data?.mode === 'llm') {
    return { shots: [], count: 0, llmPrompt: res.data.llm_prompt }
  }

  const shots: StoryboardShot[] = Array.isArray(payload.shots) ? payload.shots : []
  return {
    shots,
    count: payload.count ?? shots.length
  }
}

export async function parseStoryboardFromLLM(llmResponse: string): Promise<StoryboardShot[]> {
  const res = await apiRequest(API_ENDPOINTS.STORYBOARD_PARSE, {
    method: 'POST',
    body: { llm_response: llmResponse }
  })
  return res.data?.data?.shots || res.data?.shots || []
}

// ============================================================
// 项目管理API
// ============================================================

export async function listProjects(): Promise<any[]> {
  const res = await apiRequest(API_ENDPOINTS.PROJECTS)
  return res.data.data
}

export async function createProject(
  name: string,
  type: 'drama' | 'comic' = 'drama',
  description: string = ''
): Promise<Project> {
  const res = await apiRequest(API_ENDPOINTS.PROJECT_CREATE, {
    method: 'POST',
    body: { name, type, description }
  })
  return res.data.data
}

export async function getProject(projectId: string): Promise<Project> {
  const res = await apiRequest(API_ENDPOINTS.PROJECT(projectId))
  return res.data.data
}

export async function saveProject(
  projectId: string,
  data: {
    name?: string
    description?: string
    shots?: any[]
    characters?: any[]
    scenes?: any[]
    settings?: any
  }
): Promise<boolean> {
  const res = await apiRequest(API_ENDPOINTS.PROJECT_SAVE, {
    method: 'POST',
    body: { id: projectId, ...data }
  })
  return Boolean(res.ok && res.data?.success)
}

export async function deleteProject(projectId: string): Promise<boolean> {
  const res = await apiRequest(API_ENDPOINTS.PROJECT(projectId), {
    method: 'DELETE'
  })
  return Boolean(res.ok && res.data?.success)
}

export async function createProjectVersion(projectId: string, name: string = ''): Promise<boolean> {
  const res = await apiRequest(API_ENDPOINTS.PROJECT_VERSION_CREATE(projectId), {
    method: 'POST',
    body: { name }
  })
  return Boolean(res.ok && res.data?.success)
}

export async function restoreProjectVersion(projectId: string, versionIndex: number): Promise<boolean> {
  const res = await apiRequest(API_ENDPOINTS.PROJECT_VERSION_RESTORE(projectId, versionIndex), {
    method: 'POST'
  })
  return Boolean(res.ok && res.data?.success)
}

// ============================================================
// 模板库API
// ============================================================

export async function listTemplates(category?: string): Promise<Template[]> {
  const url = category 
    ? `${API_ENDPOINTS.TEMPLATES}?category=${category}`
    : API_ENDPOINTS.TEMPLATES
  const res = await apiRequest(url)
  return res.data.data
}

export async function getTemplate(templateId: string): Promise<Template> {
  const res = await apiRequest(API_ENDPOINTS.TEMPLATE(templateId))
  return res.data.data
}

export async function createTemplateFromProject(
  name: string,
  projectId: string,
  category: string = 'general'
): Promise<boolean> {
  const res = await apiRequest(API_ENDPOINTS.TEMPLATE_CREATE, {
    method: 'POST',
    body: { name, project_id: projectId, category }
  })
  return res.data.success
}

// ============================================================
// 视频编辑API
// ============================================================

export async function changeVideoSpeed(
  inputPath: string,
  speed: '0.25x' | '0.5x' | '1x' | '1.5x' | '2x' | '4x' = '1x',
  outputPath?: string,
  keepAudio: boolean = true
): Promise<{ success: boolean; outputPath?: string }> {
  const res = await apiRequest(API_ENDPOINTS.VIDEO_SPEED, {
    method: 'POST',
    body: {
      input_path: inputPath,
      output_path: outputPath,
      speed,
      keep_audio: keepAudio
    }
  })
  return { success: res.data.success, outputPath: res.data.data?.output_path }
}

export async function trimVideo(
  inputPath: string,
  startTime: number,
  duration?: number,
  endTime?: number,
  outputPath?: string
): Promise<{ success: boolean; outputPath?: string }> {
  const res = await apiRequest(API_ENDPOINTS.VIDEO_TRIM, {
    method: 'POST',
    body: {
      input_path: inputPath,
      output_path: outputPath,
      start_time: startTime,
      duration,
      end_time: endTime
    }
  })
  return { success: res.data.success, outputPath: res.data.data?.output_path }
}

export async function concatVideos(
  inputPaths: string[],
  transition: string = 'none',
  transitionDuration: number = 0.5,
  outputPath?: string
): Promise<{ success: boolean; outputPath?: string }> {
  const res = await apiRequest(API_ENDPOINTS.VIDEO_CONCAT, {
    method: 'POST',
    body: {
      input_paths: inputPaths,
      output_path: outputPath,
      transition,
      transition_duration: transitionDuration
    }
  })
  return { success: res.data.success, outputPath: res.data.data?.output_path }
}

export async function getVideoInfo(videoPath: string): Promise<VideoInfo> {
  const url = `${API_ENDPOINTS.VIDEO_INFO}?video_path=${encodeURIComponent(videoPath)}`
  const res = await apiRequest(url)
  return res.data.data
}

// ============================================================
// 批量导出API
// ============================================================

export async function exportProject(
  projectId: string,
  includeVideos: boolean = false
): Promise<{ success: boolean; zipPath?: string }> {
  const url = `${API_ENDPOINTS.EXPORT_PROJECT(projectId)}?include_videos=${includeVideos}`
  const res = await apiRequest(url, { method: 'POST' })
  return { success: res.data.success, zipPath: res.data.data?.zip_path }
}

// ============================================================
// 高级功能API
// ============================================================

export async function getAdvancedCapabilities(): Promise<any> {
  const res = await apiRequest(API_ENDPOINTS.ADVANCED_CAPABILITIES)
  return res.data.data
}

export async function getTransitions(): Promise<{ id: string; label: string }[]> {
  const res = await apiRequest(API_ENDPOINTS.TRANSITIONS)
  return res.data.data
}

export async function getCameraMovements(): Promise<{ id: string; label: string }[]> {
  const res = await apiRequest(API_ENDPOINTS.CAMERA_MOVEMENTS)
  return res.data.data
}

export async function generateSubtitles(
  text?: string,
  dialogues?: any[],
  duration: number = 10,
  maxCharsPerLine: number = 20,
  exportFormat: 'srt' | 'vtt' | 'ass' = 'srt'
): Promise<{ subtitles: any[]; srtPath?: string; count: number }> {
  const res = await apiRequest(API_ENDPOINTS.SUBTITLES_GENERATE, {
    method: 'POST',
    body: {
      text,
      dialogues,
      duration,
      max_chars_per_line: maxCharsPerLine,
      export_format: exportFormat
    }
  })
  return res.data.data
}

export async function composeWithTransition(
  videoPaths: string[],
  transition: string = 'none',
  transitionDuration: number = 0.5,
  outputPath?: string
): Promise<{ success: boolean; outputPath?: string }> {
  const res = await apiRequest(API_ENDPOINTS.COMPOSE_WITH_TRANSITION, {
    method: 'POST',
    body: {
      video_paths: videoPaths,
      transition,
      transition_duration: transitionDuration,
      output_path: outputPath
    }
  })
  return { success: res.data.success, outputPath: res.data.data?.output_path }
}
