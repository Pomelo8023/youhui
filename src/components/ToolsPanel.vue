<template>
  <div class="tools-panel">
    <!-- 标签页导航 -->
    <div class="tools-tabs">
      <button
        v-for="tab in tabs"
        :key="tab.id"
        class="tab-btn"
        :class="{ active: activeTab === tab.id }"
        @click="activeTab = tab.id"
      >
        <span class="tab-icon" v-html="getIconSvg(tab.icon, 16)"></span>
        <span class="tab-label">{{ tab.name }}</span>
      </button>
    </div>

    <!-- 内容区 -->
    <div class="tools-content">
      <!-- 提示词优化 -->
      <div v-if="activeTab === 'optimizer'" class="tab-content">
        <PromptOptimizer />
      </div>

      <!-- 工作流库 -->
      <div v-if="activeTab === 'workflows'" class="tab-content">
        <div class="section-header">
          <h3>工作流库</h3>
          <span class="badge">{{ workflowCount }}个工作流</span>
        </div>
        <WorkflowSelector @select="handleWorkflowSelect" />
      </div>

      <!-- 模型选择 -->
      <div v-if="activeTab === 'models'" class="tab-content">
        <div class="section-header">
          <h3>模型管理</h3>
          <span class="badge">{{ modelCount }}个模型</span>
        </div>
        <ModelSelector @select="handleModelSelect" />
      </div>

      <!-- 工作流上传 -->
      <div v-if="activeTab === 'upload'" class="tab-content">
        <WorkflowUploader />
      </div>

      <!-- 生产工具 -->
      <div v-if="activeTab === 'production'" class="tab-content">
        <ProductionPanel />
      </div>

      <!-- 提示词审查（隐藏标签，通过事件触发） -->
      <PromptReviewDialog
        v-model:visible="showReviewDialog"
        :auto-poll="true"
        @review-submitted="handleReviewSubmitted"
      />
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import { API_BASE_URL, WS_BASE_URL, apiFetch } from '../lib/api-base'
import { getIconSvg } from '../assets/icons'
import PromptOptimizer from './PromptOptimizer.vue'
import WorkflowSelector from './WorkflowSelector.vue'
import ModelSelector from './ModelSelector.vue'
import WorkflowUploader from './WorkflowUploader.vue'
import ProductionPanel from './ProductionPanel.vue'
import PromptReviewDialog from './PromptReviewDialog.vue'

const API_BASE = API_BASE_URL

const activeTab = ref('optimizer')
const showReviewDialog = ref(false)
const workflowCount = ref(0)
const modelCount = ref(0)

const tabs = [
  { id: 'optimizer', name: '提示词优化', icon: 'sparkles' },
  { id: 'workflows', name: '工作流库', icon: 'layers' },
  { id: 'models', name: '模型', icon: 'cpu' },
  { id: 'upload', name: '上传工作流', icon: 'upload' },
  { id: 'production', name: '生产工具', icon: 'film' },
]

const currentTabName = computed(() => {
  const tab = tabs.find(t => t.id === activeTab.value)
  return tab?.name || ''
})

async function loadCounts() {
  try {
    const [wfResp, modelResp] = await Promise.all([
      apiFetch(`${API_BASE}/workflows/library/specs`),
      apiFetch(`${API_BASE}/workflows/library/models`),
    ])
    const wfData = await wfResp.json()
    const modelData = await modelResp.json()
    workflowCount.value = wfData.data?.length || wfData.length || 0
    modelCount.value = modelData.data?.length || modelData.length || 0
  } catch (e) {
    console.error('加载计数失败', e)
  }
}

function handleWorkflowSelect(workflow: any) {
  console.log('选中工作流:', workflow)
  // 可以触发事件给父组件
}

function handleModelSelect(model: any) {
  console.log('选中模型:', model)
}

function handleReviewSubmitted(result: any) {
  console.log('审查提交:', result)
}

// 暴露方法给父组件
defineExpose({
  switchTab: (tabId: string) => { activeTab.value = tabId },
  showReview: () => { showReviewDialog.value = true },
  getCurrentTab: () => activeTab.value,
})

onMounted(() => {
  loadCounts()
})
</script>

<style scoped>
.tools-panel {
  display: flex;
  flex-direction: column;
  height: 100%;
  background: white;
}

.tools-tabs {
  display: flex;
  gap: 4px;
  padding: 8px 12px;
  background: #F5F7F2;
  border-bottom: 1px solid #E8EDE0;
  overflow-x: auto;
}

.tab-btn {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 8px 14px;
  border: none;
  background: transparent;
  border-radius: 8px;
  font-size: 13px;
  font-weight: 500;
  color: #6A7260;
  cursor: pointer;
  white-space: nowrap;
  transition: all 0.2s;
}
.tab-btn:hover { background: #E8EDE0; }
.tab-btn.active {
  background: #8AAE3C;
  color: white;
}

.tab-icon { font-size: 14px; }

.tools-content {
  flex: 1;
  overflow-y: auto;
  padding: 16px;
}

.tab-content {
  animation: fadeIn 0.2s;
}
@keyframes fadeIn { from { opacity: 0; } to { opacity: 1; } }

.section-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 16px;
}
.section-header h3 {
  margin: 0;
  font-size: 16px;
  font-weight: 700;
  color: #2C3323;
}
.badge {
  background: #E8EDE0;
  color: #4A6320;
  font-size: 11px;
  font-weight: 600;
  padding: 3px 10px;
  border-radius: 10px;
}
</style>
