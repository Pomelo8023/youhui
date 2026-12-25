<template>
  <div class="m-shell">
    <header class="m-header">
      <div class="m-brand">
        <span class="m-logo"><img src="../assets/logo.svg" alt="柚绘" /></span>
        <div class="m-brand-text">
          <span class="m-brand-name">柚绘工作台</span>
          <h1 class="m-title">{{ title }}</h1>
        </div>
      </div>
      <span class="m-conn" :class="{ online: syncConnected }" role="status" aria-live="polite">
        <i class="m-status-dot" :class="{ online: syncConnected }" />
        {{ syncConnected ? '已联动' : '连接中' }}
      </span>
    </header>
    <div v-if="showOffline" class="m-offline-banner" role="alert">
      <span>电脑端未连接，修改可能无法同步</span>
      <button class="m-offline-retry" :disabled="retrying" @click="retryConnect">{{ retrying ? '重试中…' : '重试' }}</button>
    </div>
    <main class="m-main">
      <router-view />
    </main>
    <MobileDialogHost />
    <nav class="m-tabbar" :class="{ hidden: tabbarHidden }" aria-label="主导航">
      <router-link
        v-for="t in tabs"
        :key="t.path"
        :to="t.path"
        class="m-tab"
        :class="{ active: isActive(t.path) }"
        :aria-label="t.label"
        :aria-current="isActive(t.path) ? 'page' : undefined"
      >
        <span class="m-tab-ico"><MobileIcon :name="t.icon" :size="20" /></span>
        <span>{{ t.label }}</span>
      </router-link>
    </nav>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { connectSync, syncConnected } from '../lib/mobile-sync'
import { reconcileTasksToShots, saveMobileProjectSnapshot } from '../lib/mobile-project-sync'
import { getGenerationService } from '../services/generationService'
import { useShortDramaStore } from '../stores/shortDrama'
import { applyTheme, isMobileClient, readStoredTheme } from '../lib/theme'
import MobileIcon from './MobileIcon.vue'
import MobileDialogHost from './MobileDialogHost.vue'
import './mobile.css'

const route = useRoute()
const store = useShortDramaStore()
const generationService = getGenerationService()
const tabbarHidden = ref(false)
const showOffline = ref(false)
const retrying = ref(false)
let offlineTimer: any = null
let retryTimer: any = null
let lastScrollY = 0
let scrollTicking = false

watch(syncConnected, (connected) => {
  if (offlineTimer) { clearTimeout(offlineTimer); offlineTimer = null }
  if (connected) {
    showOffline.value = false
    retrying.value = false
    if (retryTimer) { clearTimeout(retryTimer); retryTimer = null }
    return
  }
  // 刚进入页面时给 WebSocket 一点连接时间，避免闪一下断线横幅
  offlineTimer = setTimeout(() => {
    if (!syncConnected.value) showOffline.value = true
  }, 3000)
}, { immediate: true })

function retryConnect() {
  if (retrying.value) return
  retrying.value = true
  if (offlineTimer) { clearTimeout(offlineTimer); offlineTimer = null }
  connectSync(true)
  if (retryTimer) clearTimeout(retryTimer)
  retryTimer = setTimeout(() => {
    retrying.value = false
    if (!syncConnected.value) showOffline.value = true
  }, 2500)
}

const tabs = [
  { path: '/m/create', label: '创作', icon: 'create' },
  { path: '/m/projects', label: '项目', icon: 'folder' },
  { path: '/m/assets', label: '素材', icon: 'grid' },
  { path: '/m/tasks', label: '任务', icon: 'clock' },
  { path: '/m/more', label: '更多', icon: 'more' },
]

function isActive(path: string) {
  return route.path === path || route.path.startsWith(path + '/')
}

const title = computed(() => String(route.meta?.title || '柚绘'))

function updateTabbar() {
  scrollTicking = false
  const y = window.scrollY || document.documentElement.scrollTop || 0
  const delta = y - lastScrollY
  if (y < 80) tabbarHidden.value = false
  else if (delta > 10 && y > 160) tabbarHidden.value = true
  else if (delta < -10) tabbarHidden.value = false
  lastScrollY = y
}

function onScroll() {
  if (scrollTicking) return
  scrollTicking = true
  requestAnimationFrame(updateTabbar)
}

// 任务状态 -> 项目镜头 & 服务端项目同步（不管用户在手机哪个 tab，都能收到成片结果）
let shotSaveTimer: any = null
function scheduleProjectSnapshotSave() {
  if (shotSaveTimer) clearTimeout(shotSaveTimer)
  shotSaveTimer = setTimeout(() => {
    void saveMobileProjectSnapshot()
  }, 500)
}

watch(
  () => generationService.tasksRef.value,
  (tasks) => {
    reconcileTasksToShots(store, tasks, (changed, terminal) => {
      if (changed && terminal) scheduleProjectSnapshotSave()
    })
  },
  { deep: true }
)

onMounted(() => {
  void generationService.ensureSynced().catch(() => {})
  document.documentElement.classList.add('mobile-mode')
  // 手机端统一使用暗色主题，与电脑端默认主题保持一致
  applyTheme('dark')
  lastScrollY = window.scrollY || 0
  window.addEventListener('scroll', onScroll, { passive: true })
})
onUnmounted(() => {
  if (shotSaveTimer) clearTimeout(shotSaveTimer)
  if (offlineTimer) clearTimeout(offlineTimer)
  if (retryTimer) clearTimeout(retryTimer)
  document.documentElement.classList.remove('mobile-mode', 'm-modal-open')
  window.removeEventListener('scroll', onScroll)
  // 离开手机端路由时：手机端仍强制暗色，桌面端才恢复用户保存的主题
  applyTheme(isMobileClient() ? 'dark' : readStoredTheme())
})
watch(() => route.path, () => {
  tabbarHidden.value = false
  lastScrollY = 0
  window.scrollTo({ top: 0, behavior: 'auto' })
})
</script>