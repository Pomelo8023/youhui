/**
 * 柚绘 - 创作工具Store
 * 包含：智能分镜、项目管理、模板库、视频编辑、批量导出
 */

import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import * as creativeApi from '../lib/api-creative'
import type { StoryboardShot, Project, Template, VideoInfo } from '../lib/api-creative'

export const useCreativeStore = defineStore('creative', () => {
  // ============================================================
  // 状态
  // ============================================================

  // 智能分镜
  const storyboardShots = ref<StoryboardShot[]>([])
  const isGeneratingStoryboard = ref(false)
  const storyboardLLMPrompt = ref('')

  // 项目管理
  const projects = ref<any[]>([])
  const currentProjectId = ref<string | null>(null)
  const isLoadingProjects = ref(false)

  // 模板库
  const templates = ref<Template[]>([])
  const isLoadingTemplates = ref(false)
  const selectedTemplateId = ref<string | null>(null)

  // 视频编辑
  const isProcessingVideo = ref(false)
  const videoProcessingProgress = ref(0)

  // 转场效果
  const transitions = ref<{ id: string; label: string }[]>([])
  const cameraMovements = ref<{ id: string; label: string }[]>([])

  // ============================================================
  // 计算属性
  // ============================================================

  const currentProject = computed(() => {
    return projects.value.find(p => p.id === currentProjectId.value) || null
  })

  const hasStoryboard = computed(() => storyboardShots.value.length > 0)

  // ============================================================
  // 智能分镜
  // ============================================================

  async function generateStoryboard(
    script: string,
    options: {
      style?: string
      shotCount?: number
      durationPerShot?: number
      useLLM?: boolean
    } = {}
  ) {
    isGeneratingStoryboard.value = true
    try {
      const result = await creativeApi.generateStoryboard(script, options)
      if (result.llmPrompt) {
        storyboardLLMPrompt.value = result.llmPrompt
      } else {
        storyboardShots.value = result.shots
      }
      return result
    } finally {
      isGeneratingStoryboard.value = false
    }
  }

  async function parseStoryboardFromLLM(llmResponse: string) {
    const shots = await creativeApi.parseStoryboardFromLLM(llmResponse)
    storyboardShots.value = shots
    return shots
  }

  function clearStoryboard() {
    storyboardShots.value = []
    storyboardLLMPrompt.value = ''
  }

  // ============================================================
  // 项目管理
  // ============================================================

  async function loadProjects() {
    isLoadingProjects.value = true
    try {
      projects.value = await creativeApi.listProjects()
    } finally {
      isLoadingProjects.value = false
    }
  }

  async function createProject(name: string, type: 'drama' | 'comic' = 'drama', description: string = '') {
    const project = await creativeApi.createProject(name, type, description)
    projects.value.unshift({
      id: project.id,
      name: project.name,
      type: project.type,
      created_at: project.created_at,
      updated_at: project.updated_at,
      shot_count: 0,
      character_count: 0
    })
    currentProjectId.value = project.id
    return project
  }

  async function saveCurrentProject(data: {
    name?: string
    description?: string
    shots?: unknown[]
    characters?: unknown[]
    scenes?: unknown[]
    settings?: Record<string, unknown>
  }) {
    if (!currentProjectId.value) return false
    return await creativeApi.saveProject(currentProjectId.value, data)
  }

  async function deleteProject(projectId: string) {
    const success = await creativeApi.deleteProject(projectId)
    if (success) {
      projects.value = projects.value.filter(p => p.id !== projectId)
      if (currentProjectId.value === projectId) {
        currentProjectId.value = null
      }
    }
    return success
  }

  function selectProject(projectId: string) {
    currentProjectId.value = projectId
  }

  /** 读取项目完整内容（镜头/角色/场景），用于切换项目时回填编辑器 */
  async function getProjectDetail(projectId: string) {
    return await creativeApi.getProject(projectId)
  }

  async function createVersion(name: string = '') {
    if (!currentProjectId.value) return false
    return await creativeApi.createProjectVersion(currentProjectId.value, name)
  }

  async function restoreVersion(versionIndex: number) {
    if (!currentProjectId.value) return false
    return await creativeApi.restoreProjectVersion(currentProjectId.value, versionIndex)
  }

  // ============================================================
  // 模板库
  // ============================================================

  async function loadTemplates(category?: string) {
    isLoadingTemplates.value = true
    try {
      templates.value = await creativeApi.listTemplates(category)
    } finally {
      isLoadingTemplates.value = false
    }
  }

  async function getTemplateDetail(templateId: string) {
    return await creativeApi.getTemplate(templateId)
  }

  async function createTemplateFromProject(name: string, category: string = 'general') {
    if (!currentProjectId.value) return false
    return await creativeApi.createTemplateFromProject(name, currentProjectId.value, category)
  }

  function selectTemplate(templateId: string) {
    selectedTemplateId.value = templateId
  }

  // ============================================================
  // 视频编辑
  // ============================================================

  async function changeVideoSpeed(
    inputPath: string,
    speed: '0.25x' | '0.5x' | '1x' | '1.5x' | '2x' | '4x' = '1x',
    outputPath?: string
  ) {
    isProcessingVideo.value = true
    videoProcessingProgress.value = 10
    try {
      const result = await creativeApi.changeVideoSpeed(inputPath, speed, outputPath)
      videoProcessingProgress.value = 100
      return result
    } finally {
      isProcessingVideo.value = false
      setTimeout(() => { videoProcessingProgress.value = 0 }, 1000)
    }
  }

  async function trimVideo(
    inputPath: string,
    startTime: number,
    duration?: number,
    endTime?: number,
    outputPath?: string
  ) {
    isProcessingVideo.value = true
    try {
      return await creativeApi.trimVideo(inputPath, startTime, duration, endTime, outputPath)
    } finally {
      isProcessingVideo.value = false
    }
  }

  async function concatVideos(
    inputPaths: string[],
    transition: string = 'none',
    transitionDuration: number = 0.5,
    outputPath?: string
  ) {
    isProcessingVideo.value = true
    try {
      return await creativeApi.concatVideos(inputPaths, transition, transitionDuration, outputPath)
    } finally {
      isProcessingVideo.value = false
    }
  }

  async function getVideoInfo(videoPath: string): Promise<VideoInfo | null> {
    try {
      return await creativeApi.getVideoInfo(videoPath)
    } catch {
      return null
    }
  }

  // ============================================================
  // 转场和摄像机
  // ============================================================

  async function loadTransitions() {
    transitions.value = await creativeApi.getTransitions()
  }

  async function loadCameraMovements() {
    cameraMovements.value = await creativeApi.getCameraMovements()
  }

  // ============================================================
  // 批量导出
  // ============================================================

  async function exportProject(includeVideos: boolean = false) {
    if (!currentProjectId.value) return null
    return await creativeApi.exportProject(currentProjectId.value, includeVideos)
  }

  // ============================================================
  // 字幕生成
  // ============================================================

  async function generateSubtitles(
    text?: string,
    dialogues?: unknown[],
    duration: number = 10,
    maxCharsPerLine: number = 20
  ) {
    return await creativeApi.generateSubtitles(text, dialogues, duration, maxCharsPerLine)
  }

  // ============================================================
  // 初始化
  // ============================================================

  async function init() {
    await Promise.all([
      loadProjects(),
      loadTemplates(),
      loadTransitions(),
      loadCameraMovements()
    ])
  }

  return {
    // 状态
    storyboardShots,
    isGeneratingStoryboard,
    storyboardLLMPrompt,
    projects,
    currentProjectId,
    isLoadingProjects,
    templates,
    isLoadingTemplates,
    selectedTemplateId,
    isProcessingVideo,
    videoProcessingProgress,
    transitions,
    cameraMovements,

    // 计算属性
    currentProject,
    hasStoryboard,

    // 智能分镜
    generateStoryboard,
    parseStoryboardFromLLM,
    clearStoryboard,

    // 项目管理
    loadProjects,
    createProject,
    saveCurrentProject,
    deleteProject,
    selectProject,
    getProjectDetail,
    createVersion,
    restoreVersion,

    // 模板库
    loadTemplates,
    getTemplateDetail,
    createTemplateFromProject,
    selectTemplate,

    // 视频编辑
    changeVideoSpeed,
    trimVideo,
    concatVideos,
    getVideoInfo,

    // 转场和摄像机
    loadTransitions,
    loadCameraMovements,

    // 批量导出
    exportProject,

    // 字幕生成
    generateSubtitles,

    // 初始化
    init
  }
})
