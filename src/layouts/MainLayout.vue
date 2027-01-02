<!--
柚绘 - 主布局组件
设计参考：即梦（左侧工具栏+画布）、Runway（专业三栏）、Pika（极简）
设计理念：专业、精致、有品牌感，抹茶绿为主，橘色为强调色
-->
<template>
  <div class="app-shell" :class="{ 'dark-mode': isDarkMode, 'is-collapsed': sidebarCollapsed }">
    <!-- 左侧导航栏 -->
    <aside class="app-sidebar">
      <!-- 品牌区域 -->
      <div class="sidebar-brand">
        <div class="brand-logo-wrapper">
          <div class="brand-logo">
            <img src="../assets/logo.svg" alt="柚绘" class="brand-logo-img" />
          </div>
          <div class="brand-glow"></div>
        </div>
        <div class="brand-info">
          <span class="brand-name">柚绘</span>
          <span class="brand-tagline">AI视频创作工作台</span>
        </div>
      </div>

      <!-- 导航分组标题 -->
      <div class="nav-section-title">创作</div>

      <!-- 主导航 -->
      <nav class="sidebar-nav">
        <router-link
          v-for="item in navItems"
          :key="item.path"
          :to="item.path"
          class="nav-item"
          :class="{ active: currentRoute === item.path }"
          :title="sidebarCollapsed ? item.label : undefined"
        >
          <div class="nav-item-inner">
            <span class="nav-icon" v-html="getIconSvg(item.icon, 18)"></span>
            <span class="nav-label">{{ item.label }}</span>
          </div>
          <div v-if="currentRoute === item.path && !sidebarCollapsed" class="nav-indicator"></div>
        </router-link>
      </nav>

      <!-- 底部区域 -->
      <div class="sidebar-footer">
        <!-- 版本信息 -->
        <div class="version-badge">
          <span class="version-dot"></span>
          <span class="version-text">v{{ APP_VERSION }} 稳定版</span>
        </div>

        <!-- 折叠 / 展开 -->
        <button class="nav-item collapse-toggle" @click="toggleSidebar" :title="sidebarCollapsed ? '展开侧栏' : '收起侧栏'">
          <div class="nav-item-inner">
            <span class="nav-icon" v-html="getIconSvg(sidebarCollapsed ? 'chevron-right' : 'chevron-left', 18)"></span>
            <span class="nav-label">收起侧栏</span>
          </div>
        </button>
      </div>
    </aside>

    <!-- 主内容区 -->
    <div class="app-main">
      <!-- 顶部标题栏 -->
      <header class="app-topbar">
        <div class="topbar-left">
          <div class="page-title-group">
            <h1 class="page-title">{{ currentPageTitle }}</h1>
            <span class="page-subtitle">{{ currentPageSubtitle }}</span>
          </div>
        </div>
        <div class="topbar-center">
          <button class="ask-entry" @click="openAIAssistant" title="唤起助手（Ctrl/⌘ + K）">
            <span class="ask-icon" v-html="getIconSvg('robot', 14)"></span>
            <span class="ask-text">问点什么…</span>
            <span class="ask-kbd">{{ isMac ? '⌘K' : 'Ctrl K' }}</span>
          </button>
          <div class="model-selector" :class="'status-' + connectionStatus" @click="testConnection" title="点击重新检测后端连接">
            <span class="model-icon" v-html="getIconSvg('cpu', 14, statusColor)"></span>
            <span class="model-name">{{ currentModel }}</span>
            <span class="model-status">
              <span class="status-dot" :class="'dot-' + connectionStatus"></span>
              {{ statusText }}
              <span v-if="connectionStatus === 'connected' && latencyMs" class="latency">{{ latencyMs }}ms</span>
            </span>
          </div>
          <!-- ComfyUI 自己的连接状态：自动发现 + 一键启动，别让用户去猜端口 -->
          <ComfyStatusPill />
        </div>
        <div class="topbar-right">
          <button class="topbar-btn ghost task-trigger" @click="showTaskCenter = true" title="任务中心">
            <span v-html="getIconSvg('list', 16)"></span>
            <span class="icon-text">任务</span>
            <span v-if="runningTaskCount > 0" class="task-badge">{{ runningTaskCount }}</span>
          </button>
          <button class="topbar-btn ghost" @click="importProject">
            <span v-html="getIconSvg('import', 16)"></span>
            <span class="icon-text">导入</span>
          </button>
          <button class="topbar-btn ghost" @click="exportProject">
            <span v-html="getIconSvg('export', 16)"></span>
            <span class="icon-text">导出</span>
          </button>
          <button class="topbar-btn primary" @click="saveProject">
            <span v-html="getIconSvg('save', 16)"></span>
            <span>保存项目</span>
          </button>
        </div>
      </header>

      <!-- 页面内容 -->
      <main class="app-content">
        <slot />
      </main>
    </div>

    <!-- 手机底部导航（≤767px 才显示，替代左侧栏） -->
    <nav class="mobile-tabbar">
      <router-link
        v-for="item in mobileNav"
        :key="item.path"
        :to="item.path"
        class="mobile-tab"
        :class="{ active: currentRoute === item.path }"
      >
        <span class="mobile-tab-icon" v-html="getIconSvg(item.icon, 20)"></span>
        <span class="mobile-tab-label">{{ item.label }}</span>
      </router-link>
      <button class="mobile-tab" :class="{ active: showTaskCenter }" @click="showTaskCenter = true">
        <span class="mobile-tab-icon">
          <span v-html="getIconSvg('list', 20)"></span>
          <span v-if="runningTaskCount > 0" class="mobile-tab-badge">{{ runningTaskCount }}</span>
        </span>
        <span class="mobile-tab-label">任务</span>
      </button>
    </nav>

    <!-- AI助手悬浮窗 -->
    <AIAssistant
      :is-open="showAIAssistant"
      :context="assistantContext"
      @close="showAIAssistant = false"
      @apply-prompt="handleApplyPrompt"
    />

    <!-- 生成任务中心 -->
    <TaskCenter v-model:open="showTaskCenter" />
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted, onUnmounted, watch } from 'vue'
import { API_BASE_URL, WS_BASE_URL, apiFetch } from '../lib/api-base'
import { applyTheme } from '../lib/theme'
import { toast } from '../lib/toast'
import { useRoute } from 'vue-router'
import { useSettingsStore } from '../stores/settings'
import AIAssistant from '../components/AIAssistant.vue'
import TaskCenter from '../components/TaskCenter.vue'
import ComfyStatusPill from '../components/ComfyStatusPill.vue'
import { getIconSvg } from '../assets/icons'
import { useShortDramaStore } from '../stores/shortDrama'
import { getGenerationService } from '../services/generationService'
import { APP_VERSION } from '../lib/version'

const route = useRoute()
const settingsStore = useSettingsStore()
const shortDramaStore = useShortDramaStore()
const generationService = getGenerationService()

const showAIAssistant = ref(false)
const showTaskCenter = ref(false)
const isMac = /mac/i.test(navigator.platform || navigator.userAgent)

/* ---------- 侧栏折叠 ---------- */
const SIDEBAR_KEY = 'youhui_sidebar_collapsed'

function readSidebarCollapsed(): boolean {
  try {
    const saved = localStorage.getItem(SIDEBAR_KEY)
    if (saved === '1') return true
    if (saved === '0') return false
  } catch {
    // 读不到就按窗口宽度决定
  }
  // 窄窗口默认收起，避免把主内容区挤爆
  return window.innerWidth < 1280
}

const sidebarCollapsed = ref(readSidebarCollapsed())

function toggleSidebar() {
  sidebarCollapsed.value = !sidebarCollapsed.value
  try {
    localStorage.setItem(SIDEBAR_KEY, sidebarCollapsed.value ? '1' : '0')
  } catch {
    // 私密模式下写不进去，忽略
  }
}


const runningTaskCount = computed(
  () => generationService.allTasks.value.filter(t => t.status === 'waiting' || t.status === 'generating').length
)

const isShortWorkspace = computed(() => route.path === '/create' || route.path === '/short')

/** 助手能看到的当前上下文：仅在创作页且有镜头时提供 */
const assistantContext = computed(() => {
  if (!isShortWorkspace.value) return null
  const project = shortDramaStore.project
  const shot = shortDramaStore.activeShot
  if (!shot) return { projectName: project?.title }
  return {
    projectName: project?.title,
    shotIndex: shortDramaStore.activeShotIndex,
    shotSize: shot.shotSize,
    cameraAngle: shot.cameraAngle,
    duration: shot.duration,
    prompt: shot.prompt,
  }
})

function handleApplyPrompt(payload: { text: string; shotIndex: number }) {
  if (!isShortWorkspace.value) {
    toast.warning('请先打开短剧工作区', '切到创作页的「短剧」模式后再写回')
    return
  }
  shortDramaStore.updateShot(payload.shotIndex, { prompt: payload.text })
  toast.success(`已写回第 ${payload.shotIndex + 1} 镜提示词`)
}

const isDarkMode = computed(() => settingsStore.settings.theme === 'dark')
// 主题必须落到 <html> 上：Teleport 到 body 的弹窗、Toast 才能跟着变暗
watch(isDarkMode, (dark) => applyTheme(dark ? 'dark' : 'light'), { immediate: true })
const currentRoute = computed(() => route.path)
const currentModel = computed(() => {
  let model = settingsStore.settings.defaultModel
  // 兜底读 localStorage（设置 store 写的是扁平结构，键名 youhui_settings）
  try {
    const raw =
      localStorage.getItem('youhui_settings') ||
      localStorage.getItem('youhui-settings') ||
      ''
    if (raw) {
      const obj = JSON.parse(raw)
      if (obj?.defaultModel) model = obj.defaultModel
      else if (obj?.settings?.defaultModel) model = obj.settings.defaultModel
    }
  } catch {}
  if (model === 'minimax-h3-local') return 'MiniMax H3'
  if (model === 'minimax-h3-cloud') return 'MiniMax H3 云端'
  if (model === 'agnes-video-cloud') return 'Agnes Video 2.5'
  if (model === 'agnes-video-2.5-flash') return 'Agnes Video 2.5'
  if (model === 'agnes-image-2.5-flash') return 'Agnes Image 2.5'
  if (model === 'agnes-3.0-flash') return 'Agnes 3.0'
  return model || 'Agnes Video 2.5'
})

type ConnStatus = 'checking' | 'connected' | 'offline' | 'error'
const connectionStatus = ref<ConnStatus>('checking')
const latencyMs = ref<number | null>(null)
let checkTimer: number | null = null

const statusText = computed(() => {
  // 这里说的是"柚绘后端"，不要和 ComfyUI 混在一起
  const map: Record<ConnStatus, string> = { checking: '检测中', connected: '就绪', offline: '后端未连接', error: '后端异常' }
  return map[connectionStatus.value]
})

const statusColor = computed(() => {
  const map: Record<ConnStatus, string> = { checking: '#C29A1A', connected: '#8AAE3C', offline: '#999', error: '#D9534F' }
  return map[connectionStatus.value]
})

async function testConnection() {
  connectionStatus.value = 'checking'
  latencyMs.value = null
  const start = Date.now()
  try {
    const controller = new AbortController()
    const timeout = setTimeout(() => controller.abort(), 5000)
    const res = await apiFetch(`${API_BASE_URL}/script-intel/styles`, { method: 'GET', signal: controller.signal })
    clearTimeout(timeout)
    latencyMs.value = Date.now() - start
    connectionStatus.value = res.ok ? 'connected' : 'error'
  } catch (e) {
    connectionStatus.value = 'offline'
  }
}

/** 用户没手动选过折叠状态时，跟随窗口宽度自动收起/展开 */
function handleResize() {
  try {
    if (localStorage.getItem(SIDEBAR_KEY) !== null) return
  } catch {
    // 忽略
  }
  sidebarCollapsed.value = window.innerWidth < 1280
}

onMounted(() => {
  testConnection()
  checkTimer = window.setInterval(() => testConnection(), 30000)
  window.addEventListener('keydown', handleGlobalKeydown)
  window.addEventListener('resize', handleResize)
})

onUnmounted(() => {
  if (checkTimer) clearInterval(checkTimer)
  window.removeEventListener('keydown', handleGlobalKeydown)
  window.removeEventListener('resize', handleResize)
})

/** Ctrl/⌘+K 唤起助手；Esc 关闭 */
function handleGlobalKeydown(e: KeyboardEvent) {
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
    e.preventDefault()
    showAIAssistant.value = !showAIAssistant.value
  } else if (e.key === 'Escape' && showAIAssistant.value) {
    showAIAssistant.value = false
  }
}

const navItems = [
  { path: '/create', label: '创作', icon: 'drama', subtitle: '写剧本 → 自动分镜 → 生成成片' },
  { path: '/canvas', label: '无限画布', icon: 'layers', subtitle: '节点画布、分镜布局与创作调度' },
  { path: '/projects', label: '项目管理', icon: 'folder', subtitle: '批量跑项目、版本管理、质检' },
  { path: '/assets', label: '素材库', icon: 'assets', subtitle: '角色/场景/道具统一管理' },
  { path: '/models', label: '模型管理', icon: 'cpu', subtitle: '添加管理AI模型' },
  { path: '/tools', label: '工具箱', icon: 'tools', subtitle: '提示词优化/工作流调试' },
  { path: '/settings', label: '设置', icon: 'settings', subtitle: '系统参数配置' },
]

// 手机上只留遥控最常用的四页，其余进设置里找
const mobileNav = [
  { path: '/create', label: '创作', icon: 'drama' },
  { path: '/projects', label: '项目', icon: 'folder' },
  { path: '/assets', label: '素材', icon: 'assets' },
  { path: '/settings', label: '设置', icon: 'settings' },
]

const currentPageTitle = computed(() => {
  const item = navItems.find(i => i.path === currentRoute.value)
  return item?.label || '柚绘'
})

const currentPageSubtitle = computed(() => {
  const item = navItems.find(i => i.path === currentRoute.value)
  return item?.subtitle || ''
})

function openAIAssistant() {
  showAIAssistant.value = true
}

function saveProject() {
  // 各 store 已自动持久化到 localStorage，这里做一次显式刷写并给出反馈
  try {
    settingsStore.save()
    toast.success('已保存到本地')
  } catch (e) {
    toast.error('保存失败', (e as Error).message)
  }
}

function importProject() {
  const input = document.createElement('input')
  input.type = 'file'
  input.accept = 'application/json,.json'
  input.onchange = async () => {
    const file = input.files?.[0]
    if (!file) return
    try {
      const data = JSON.parse(await file.text())
      if (!data || typeof data !== 'object') throw new Error('不是有效的备份文件')
      let count = 0
      for (const [key, value] of Object.entries(data as Record<string, unknown>)) {
        if (key === '_meta' || key === 'youhui_pair_token' || !key.startsWith('youhui')) continue
        if (key === 'youhui_settings' && value && typeof value === 'object') {
          const settingsData = value as Record<string, any>
          const next = { ...settingsData }
          if (next.llmConfig && typeof next.llmConfig === 'object') {
            next.llmConfig = { ...next.llmConfig, apiKey: '' }
          }
          // 导入备份不恢复 API Key（避免 Secret 随备份传播），保留当前会话已填的 Key
          const currentKey = settingsStore.settings.llmConfig?.apiKey || ''
          if (currentKey && next.llmConfig) next.llmConfig.apiKey = currentKey
          localStorage.setItem(key, JSON.stringify(next))
        } else {
          localStorage.setItem(key, JSON.stringify(value))
        }
        count++
      }
      if (count === 0) throw new Error('备份里没有可导入的数据')
      toast.success(`已导入 ${count} 项数据`, '即将重新加载以生效')
      setTimeout(() => window.location.reload(), 900)
    } catch (e) {
      toast.error('导入失败', (e as Error).message)
    }
  }
  input.click()
}

function exportProject() {
  try {
    const payload: Record<string, unknown> = {
      _meta: { app: '柚绘', version: APP_VERSION, exportedAt: new Date().toISOString(), secretsOmitted: true },
    }
    for (const key of Object.keys(localStorage)) {
      if (!key.startsWith('youhui')) continue
      // 配对令牌不进备份；设置里的 API Key 脱敏
      if (key === 'youhui_pair_token') continue
      const raw = localStorage.getItem(key)
      try {
        const parsed = raw ? JSON.parse(raw) : null
        if (key === 'youhui_settings' && parsed && typeof parsed === 'object') {
          if (parsed.llmConfig) parsed.llmConfig.apiKey = ''
          parsed.__secretsOmitted = true
        }
        payload[key] = parsed
      } catch {
        payload[key] = raw
      }
    }
    const blob = new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json' })
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = `youhui-backup-${new Date().toISOString().slice(0, 10)}.json`
    link.click()
    URL.revokeObjectURL(url)
    toast.success('已导出数据备份')
  } catch (e) {
    toast.error('导出失败', (e as Error).message)
  }
}
</script>

<style scoped>
/* ========== 全局 ========== */
.app-shell {
  display: flex;
  height: 100vh;
  overflow: hidden;
  background: #F5F7F2;
  color: #2C3323;
  font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'PingFang SC', 'Microsoft YaHei', sans-serif;
}

/* ========== 左侧导航栏 ========== */
.app-sidebar {
  width: 200px;
  background: linear-gradient(180deg, #FFFFFF 0%, #FAFCF7 100%);
  border-right: 1px solid #E8EDE0;
  display: flex;
  flex-direction: column;
  flex-shrink: 0;
  padding: 20px 14px 16px;
  box-shadow: 2px 0 12px rgba(138, 174, 60, 0.04);
  transition: width 0.22s ease, padding 0.22s ease;
}

/* ========== 折叠态（窄窗口 / 手动收起） ========== */
.app-shell.is-collapsed .app-sidebar {
  width: 64px;
  padding: 16px 8px 12px;
}

.app-shell.is-collapsed .brand-info,
.app-shell.is-collapsed .nav-section-title,
.app-shell.is-collapsed .nav-label,
.app-shell.is-collapsed .version-text,
.app-shell.is-collapsed .nav-indicator {
  display: none;
}

.app-shell.is-collapsed .sidebar-brand {
  padding: 8px;
  margin-bottom: 14px;
  justify-content: center;
}

.app-shell.is-collapsed .brand-glow {
  width: 44px;
  height: 44px;
}

.app-shell.is-collapsed .nav-item-inner {
  justify-content: center;
  padding: 10px 0;
  gap: 0;
}

.app-shell.is-collapsed .sidebar-footer {
  align-items: stretch;
}

.app-shell.is-collapsed .version-badge {
  justify-content: center;
  padding: 8px 0;
  margin-top: 8px;
}

.app-shell.is-collapsed .nav-item:hover::before {
  height: 16px;
}

.collapse-toggle {
  margin-top: 6px;
  opacity: 0.75;
}

.collapse-toggle:hover {
  opacity: 1;
}


/* 品牌区域 */
.sidebar-brand {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 12px;
  margin-bottom: 24px;
  background: linear-gradient(135deg, #F0F5E6 0%, #E8F0D8 100%);
  border-radius: 14px;
  position: relative;
  overflow: hidden;
}

.sidebar-brand::before {
  content: '';
  position: absolute;
  top: -20px;
  right: -20px;
  width: 60px;
  height: 60px;
  background: radial-gradient(circle, rgba(138, 174, 60, 0.15) 0%, transparent 70%);
  border-radius: 50%;
}

.brand-logo-wrapper {
  position: relative;
  flex-shrink: 0;
}

.brand-logo-img {
  width: 36px;
  height: 36px;
  object-fit: contain;
  display: block;
}

.brand-logo {
  width: 48px;
  height: 48px;
  display: flex;
  align-items: center;
  justify-content: center;
  background: transparent;
  border-radius: 12px;
  position: relative;
  z-index: 1;
}

.brand-logo :deep(svg) {
  width: 36px;
  height: 36px;
}

.brand-glow {
  position: absolute;
  top: 50%;
  left: 50%;
  transform: translate(-50%, -50%);
  width: 56px;
  height: 56px;
  background: radial-gradient(circle, rgba(138, 174, 60, 0.25) 0%, transparent 70%);
  border-radius: 50%;
  filter: blur(6px);
  z-index: 0;
}

.brand-info {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
  position: relative;
  z-index: 1;
}

.brand-name {
  font-size: 22px;
  font-weight: 800;
  background: linear-gradient(135deg, #8AAE3C 0%, #6B8A2E 100%);
  -webkit-background-clip: text;
  -webkit-text-fill-color: transparent;
  background-clip: text;
  line-height: 1.1;
  letter-spacing: 1px;
}

.brand-tagline {
  font-size: 10px;
  color: #7A8A5A;
  font-weight: 500;
  letter-spacing: 0.3px;
}

/* 导航分组标题 */
.nav-section-title {
  font-size: 10px;
  font-weight: 700;
  color: #A0A890;
  text-transform: uppercase;
  letter-spacing: 1.5px;
  padding: 0 12px;
  margin-bottom: 8px;
}

/* 导航 */
.sidebar-nav {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.sidebar-footer {
  display: flex;
  flex-direction: column;
  gap: 2px;
  border-top: 1px solid #E8EDE0;
  padding-top: 16px;
  margin-top: 8px;
}

.nav-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0;
  border-radius: 10px;
  text-decoration: none;
  color: #6B7558;
  transition: all 0.25s cubic-bezier(0.4, 0, 0.2, 1);
  cursor: pointer;
  border: none;
  background: transparent;
  width: 100%;
  position: relative;
  overflow: hidden;
}

.nav-item::before {
  content: '';
  position: absolute;
  left: 0;
  top: 50%;
  transform: translateY(-50%);
  width: 3px;
  height: 0;
  background: linear-gradient(180deg, #8AAE3C 0%, #6B8A2E 100%);
  border-radius: 0 3px 3px 0;
  transition: height 0.25s ease;
}

.nav-item:hover {
  background: rgba(138, 174, 60, 0.08);
  color: #4A6320;
}

.nav-item:hover::before {
  height: 20px;
}

.nav-item.active {
  background: linear-gradient(135deg, rgba(138, 174, 60, 0.12) 0%, rgba(107, 138, 46, 0.08) 100%);
  color: #4A6320;
  font-weight: 600;
}

.nav-item.active::before {
  height: 28px;
}

.nav-item-inner {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 12px;
  width: 100%;
}

.nav-icon {
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  width: 18px;
  height: 18px;
  opacity: 0.85;
}

.nav-item.active .nav-icon {
  opacity: 1;
}

.nav-icon :deep(svg) {
  width: 18px;
  height: 18px;
}

.nav-label {
  font-size: 13px;
  font-weight: 500;
  white-space: nowrap;
}

.nav-indicator {
  width: 6px;
  height: 6px;
  background: #8AAE3C;
  border-radius: 50%;
  margin-right: 12px;
  box-shadow: 0 0 8px rgba(138, 174, 60, 0.6);
}

/* 版本徽章 */
.version-badge {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 8px 12px;
  margin-top: 12px;
  background: rgba(138, 174, 60, 0.06);
  border-radius: 8px;
  font-size: 10px;
  color: #7A8A5A;
  font-weight: 600;
}

.version-dot {
  width: 6px;
  height: 6px;
  background: #8AAE3C;
  border-radius: 50%;
  animation: pulse 2s ease-in-out infinite;
}

@keyframes pulse {
  0%, 100% { opacity: 1; transform: scale(1); }
  50% { opacity: 0.6; transform: scale(0.8); }
}

/* ========== 主内容区 ========== */
.app-main {
  flex: 1;
  display: flex;
  flex-direction: column;
  min-width: 0;
  overflow: hidden;
}

/* 顶部标题栏 */
.app-topbar {
  height: 60px;
  flex-shrink: 0;
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0 24px;
  background: rgba(255, 255, 255, 0.85);
  backdrop-filter: blur(12px);
  border-bottom: 1px solid #E8EDE0;
  box-shadow: 0 1px 4px rgba(0, 0, 0, 0.02);
  position: relative;
  z-index: 10;
}

.topbar-left {
  display: flex;
  align-items: center;
  flex: 0 1 200px;
  min-width: 110px;
  overflow: hidden;
}

.page-title-group {
  display: flex;
  flex-direction: column;
  gap: 1px;
  min-width: 0;
}

.page-title {
  font-size: 18px;
  font-weight: 700;
  color: #2C3323;
  margin: 0;
  letter-spacing: 0.3px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.page-subtitle {
  font-size: 11px;
  color: #8A9278;
  font-weight: 500;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.topbar-center {
  display: flex;
  align-items: center;
  gap: 8px;
  flex: 1 1 0;
  min-width: 0;
  justify-content: center;
  overflow: hidden;
}

/* 助手入口：顶栏搜索框样式，Ctrl/⌘+K 唤起 */
.ask-entry {
  display: flex;
  align-items: center;
  gap: 8px;
  flex: 0 1 220px;
  width: auto;
  min-width: 104px;
  padding: 7px 10px 7px 12px;
  background: #F7F9F2;
  border: 1px solid #E4EAD8;
  border-radius: 10px;
  cursor: pointer;
  transition: all 0.2s ease;
  color: #7A8A5A;
  overflow: hidden;
}

.ask-entry:hover {
  border-color: #C8D8A8;
  background: #FFFFFF;
  box-shadow: 0 2px 8px rgba(138, 174, 60, 0.12);
}

.ask-icon {
  display: flex;
  align-items: center;
  color: #8AAE3C;
}

.ask-text {
  flex: 1;
  min-width: 0;
  text-align: left;
  font-size: 12px;
  color: #8A9278;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.ask-kbd {
  font-size: 10px;
  font-weight: 600;
  padding: 1px 6px;
  border-radius: 4px;
  background: #FFFFFF;
  border: 1px solid #E4EAD8;
  color: #8A9278;
}

/* 任务中心触发器 */
.task-trigger {
  position: relative;
}

.task-badge {
  min-width: 16px;
  height: 16px;
  padding: 0 4px;
  margin-left: 2px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border-radius: 999px;
  background: #8AAE3C;
  color: #FFFFFF;
  font-size: 10px;
  font-weight: 700;
}

.model-selector {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 6px 14px;
  background: linear-gradient(135deg, #F5F8EE 0%, #EDF2E3 100%);
  border: 1px solid #D8E0C8;
  border-radius: 20px;
  font-size: 12px;
  flex-shrink: 0;
  white-space: nowrap;
}

.model-icon {
  display: flex;
  align-items: center;
}

.model-name {
  font-weight: 700;
  color: #4A6320;
  max-width: clamp(80px, 9vw, 150px);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.model-selector { cursor: pointer; transition: all 0.2s ease; }
.model-selector:hover { transform: translateY(-1px); box-shadow: 0 2px 8px rgba(138,174,60,0.15); }
.model-status {
  font-size: 10px;
  color: #8AAE3C;
  font-weight: 600;
  display: flex;
  align-items: center;
  gap: 4px;
  white-space: nowrap;
  flex-shrink: 0;
}
.status-dot { width: 6px; height: 6px; border-radius: 50%; display: inline-block; }
.dot-checking { background: #C29A1A; animation: pulse-dot 1s ease-in-out infinite; }
.dot-connected { background: #8AAE3C; box-shadow: 0 0 6px rgba(138,174,60,0.6); }
.dot-offline { background: #999; }
.dot-error { background: #D9534F; animation: pulse-dot 0.8s ease-in-out infinite; }
@keyframes pulse-dot { 0%,100% { opacity: 1; } 50% { opacity: 0.4; } }
.latency { font-size: 9px; opacity: 0.7; margin-left: 2px; }
.model-selector.status-offline .model-status, .model-selector.status-error .model-status { color: #D9534F; }
.model-selector.status-checking .model-status { color: #C29A1A; }

.topbar-right {
  display: flex;
  align-items: center;
  gap: 6px;
  flex: 0 0 auto;
  justify-content: flex-end;
}

.topbar-btn {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-shrink: 0;
  white-space: nowrap;
  padding: 8px 12px;
  border-radius: 10px;
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.2s ease;
  border: 1px solid transparent;
}

.topbar-btn.ghost {
  background: transparent;
  color: #6B7558;
  border-color: #D8E0C8;
}

.topbar-btn.ghost:hover {
  background: #F5F8EE;
  color: #4A6320;
  border-color: #C8D0B8;
  transform: translateY(-1px);
}

.topbar-btn.primary {
  background: linear-gradient(135deg, #8AAE3C 0%, #6B8A2E 100%);
  color: #fff;
  box-shadow: 0 2px 8px rgba(138, 174, 60, 0.3), inset 0 1px 0 rgba(255,255,255,0.2);
}

.topbar-btn.primary:hover {
  background: linear-gradient(135deg, #7A9E2C 0%, #5B7A1E 100%);
  box-shadow: 0 4px 12px rgba(138, 174, 60, 0.4), inset 0 1px 0 rgba(255,255,255,0.2);
  transform: translateY(-1px);
}

.topbar-btn:active {
  transform: translateY(0);
}

/* 页面内容 */
.app-content {
  flex: 1;
  overflow: hidden;
  min-height: 0;
  background: #F5F7F2;
}

/* ========== 深色模式 ========== */
.dark-mode {
  background: #1E201C;
  color: #E0E2DC;
}

.dark-mode .app-sidebar {
  background: linear-gradient(180deg, #262822 0%, #22241E 100%);
  border-color: #363832;
}

.dark-mode .sidebar-brand {
  background: linear-gradient(135deg, #32342E 0%, #2A2C26 100%);
}

.dark-mode .brand-name {
  color: #A8C85C;
}

.dark-mode .brand-tagline {
  color: #9AA38C;
}

.dark-mode .nav-section-title {
  color: #9AA38C;
}

.dark-mode .nav-item {
  color: #7A8568;
}

.dark-mode .nav-item:hover {
  background: rgba(138, 174, 60, 0.1);
  color: #A8C85C;
}

.dark-mode .nav-item.active {
  background: linear-gradient(135deg, rgba(138, 174, 60, 0.18) 0%, rgba(107, 138, 46, 0.12) 100%);
  color: #B8D86C;
}

.dark-mode .version-badge {
  background: rgba(138, 174, 60, 0.1);
  color: #9AA38C;
}

.dark-mode .app-topbar {
  background: rgba(38, 40, 34, 0.9);
  border-color: #363832;
}

.dark-mode .page-title {
  color: #E8EADF;
}

.dark-mode .page-subtitle {
  color: #A0A995;
}

.dark-mode .model-selector {
  background: linear-gradient(135deg, #32342E 0%, #2A2C26 100%);
  border-color: #42443C;
}

.dark-mode .model-name {
  color: #A8C85C;
}

.dark-mode .topbar-btn.ghost {
  color: #7A8568;
  border-color: #3A3E32;
}

.dark-mode .topbar-btn.ghost:hover {
  background: #2A2E22;
  color: #A8C85C;
}

.dark-mode .app-main {
  background: #1E201C;
}

.dark-mode .app-content {
  background: linear-gradient(180deg, #22241E 0%, #1E201C 100%);
}

.dark-mode .ask-entry {
  background: #2A2E22;
  border-color: #3A3E32;
  color: #7A8568;
}

.dark-mode .ask-entry:hover {
  background: #323428;
  border-color: #4A5040;
}

.dark-mode .ask-text {
  color: #A8B09C;
}

.dark-mode .ask-kbd {
  background: #22241E;
  border-color: #3A3E32;
  color: #A8B09C;
}

/* 中小尺寸桌面窗口：优先保证顶栏右侧操作完整，不把“保存项目”挤到换行/裁切 */
@media (max-width: 1280px) and (min-width: 768px) {
  .app-topbar {
    padding: 0 16px;
  }

  .ask-entry {
    display: none;
  }

  .topbar-left {
    flex-basis: 160px;
  }

  .topbar-btn {
    padding: 8px 10px;
  }
}

@media (max-width: 1024px) and (min-width: 768px) {
  .topbar-right .topbar-btn.ghost .icon-text {
    display: none;
  }
}

/* ========== 手机（≤767px）：侧栏换底部标签栏 ========== */
.mobile-tabbar {
  display: none;
}

@media (max-width: 767px) {
  .app-shell {
    flex-direction: column;
    height: 100dvh;
    min-height: 100dvh;
  }

  /* 桌面侧栏整块隐藏，导航交给底部标签栏 */
  .app-sidebar {
    display: none;
  }

  .app-main {
    flex: 1;
    min-height: 0;
  }

  .app-topbar {
    height: 52px;
    padding: 0 12px;
    gap: 8px;
  }

  .page-title {
    font-size: 16px;
  }

  .page-subtitle,
  .topbar-center,
  .topbar-right .task-trigger,
  .topbar-right .topbar-btn.ghost {
    display: none;
  }

  .topbar-right {
    flex: 0 0 auto;
  }

  .topbar-right .topbar-btn.primary {
    padding: 6px 10px;
    font-size: 12px;
  }

  .app-content {
    padding: 10px;
    padding-bottom: calc(64px + env(safe-area-inset-bottom, 0px));
    overflow-y: auto;
    -webkit-overflow-scrolling: touch;
    overflow-x: hidden;
  }

  .mobile-tabbar {
    display: flex;
    position: fixed;
    left: 0;
    right: 0;
    bottom: 0;
    z-index: 60;
    background: rgba(255, 255, 255, 0.96);
    backdrop-filter: blur(12px);
    border-top: 1px solid #E8EDE0;
    padding-bottom: env(safe-area-inset-bottom, 0px);
    box-shadow: 0 -2px 12px rgba(0, 0, 0, 0.05);
  }

  .mobile-tab {
    flex: 1;
    min-height: 56px;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    gap: 2px;
    background: none;
    border: none;
    color: #8A9278;
    font-size: 11px;
    text-decoration: none;
    cursor: pointer;
    -webkit-tap-highlight-color: transparent;
  }

  .mobile-tab.active {
    color: #8AAE3C;
    font-weight: 600;
  }

  .mobile-tab-icon {
    position: relative;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    width: 24px;
    height: 24px;
  }

  .mobile-tab-badge {
    position: absolute;
    top: -4px;
    right: -8px;
    min-width: 15px;
    height: 15px;
    padding: 0 4px;
    border-radius: 8px;
    background: #E8703A;
    color: #fff;
    font-size: 10px;
    line-height: 15px;
    text-align: center;
  }

  /* 触控热区：桌面靠 hover 的图标按钮，手机上一律给足 42px */
  .app-content button.icon-btn,
  .app-content .btn {
    min-height: 40px;
  }

  .dark-mode .mobile-tabbar {
    background: rgba(26, 28, 22, 0.96);
    border-top-color: #33372C;
  }

  .dark-mode .mobile-tab {
    color: #8E9A80;
  }

  .dark-mode .mobile-tab.active {
    color: #A8CE55;
  }
}
</style>
