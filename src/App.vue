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

// 关窗/刷新前落一次盘，避免最后几次编辑只停在内存里
onMounted(() => {
  window.addEventListener('beforeunload', saveAll)
  initMultiDeviceSync()
  // 电脑端/手机端启动都与后端任务表对齐，恢复未完成轮询与历史成片
  void getGenerationService().ensureSynced().catch((e) => {
    console.warn('[任务同步] 启动同步失败:', e)
  })
})

onUnmounted(() => {
  window.removeEventListener('beforeunload', saveAll)
})

defineExpose({ saveAll })
</script>

<style scoped>
.app-root {
  width: 100%;
  height: 100%;
}
</style>
