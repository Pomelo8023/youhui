<template>
  <div class="app-root">
    <!-- 手机端使用独立全功能界面，电脑端保持原 MainLayout 界面 -->
    <MobileLayout v-if="route.meta.mobile">
      <router-view />
    </MobileLayout>
    <MainLayout v-else>
      <router-view />
    </MainLayout>

    <!-- 全局Toast提示 -->
    <Toast position="top-right" :max-toasts="5" />
  </div>
</template>

<script setup lang="ts">
import { onMounted, onUnmounted } from 'vue'
import MainLayout from './layouts/MainLayout.vue'
import MobileLayout from './mobile/MobileLayout.vue'
import { useRoute } from 'vue-router'
import { initMultiDeviceSync } from './lib/mobile-sync'
import { getGenerationService } from './services/generationService'
import { checkWorkflowUpdates } from './lib/api-services'
import { toast } from './lib/toast'
import Toast from './components/Toast.vue'
import { useSettingsStore } from './stores/settings'
import { useShortDramaStore } from './stores/shortDrama'
import { useAssetLibraryStore } from './stores/assetLibrary'

const route = useRoute()
const settingsStore = useSettingsStore()
const shortDramaStore = useShortDramaStore()
const assetLibraryStore = useAssetLibraryStore()

function saveAll() {
  shortDramaStore.save()
  assetLibraryStore.save()
  settingsStore.save()
}

let lastWorkflowUpdateTriggerAt = 0
let workflowUpdateTimer: ReturnType<typeof setTimeout> | null = null

function runWorkflowUpdateCheck(trigger: 'startup' | 'foreground') {
  // 后端还有 15 秒节流与失败退避，这里再挡一层，避免频繁 focus 发请求
  const now = Date.now()
  if (now - lastWorkflowUpdateTriggerAt < 15000) return
  lastWorkflowUpdateTriggerAt = now
  void checkWorkflowUpdates({ trigger, apply: undefined, force: false })
    .then((result) => {
      if (result?.skipped) return
      const updated = result?.updated?.length || 0
      if (updated > 0) {
        toast.success(`已自动更新 ${updated} 个工作流模板`)
        window.dispatchEvent(new CustomEvent('youhui:workflows-updated'))
      }
    })
    .catch((e) => {
      console.warn('[工作流更新] 自动检查失败:', e)
    })
}

function onAppForeground() {
  if (document.visibilityState !== 'visible') return
  if (workflowUpdateTimer) clearTimeout(workflowUpdateTimer)
  workflowUpdateTimer = setTimeout(() => runWorkflowUpdateCheck('foreground'), 800)
}

// 关窗/刷新前落一次盘，避免最后几次编辑只停在内存里
onMounted(() => {
  window.addEventListener('beforeunload', saveAll)
  initMultiDeviceSync()
  // 电脑端/手机端启动都与后端任务表对齐，恢复未完成轮询与历史成片
  void getGenerationService().ensureSynced().catch((e) => {
    console.warn('[任务同步] 启动同步失败:', e)
  })
  // 冷启动自动检查工作流仓库更新（不阻塞界面）
  workflowUpdateTimer = setTimeout(() => runWorkflowUpdateCheck('startup'), 3000)
  document.addEventListener('visibilitychange', onAppForeground)
  window.addEventListener('focus', onAppForeground)
})

onUnmounted(() => {
  window.removeEventListener('beforeunload', saveAll)
  document.removeEventListener('visibilitychange', onAppForeground)
  window.removeEventListener('focus', onAppForeground)
  if (workflowUpdateTimer) clearTimeout(workflowUpdateTimer)
})

defineExpose({ saveAll })
</script>

<style scoped>
.app-root {
  width: 100%;
  height: 100%;
}
</style>
