<template>
  <div class="workflow-manager">
    <!-- 头部 -->
    <div class="wm-header">
      <div class="wm-title">
        <span v-html="getIconSvg('workflow', 18, '#8AAE3C')"></span>
        <span>工作流管理</span>
      </div>
      <div class="wm-filters">
        <select v-model="filterModel" class="wm-select" @change="loadWorkflows">
          <option value="">全部模型</option>
          <option value="minimax-h3">MiniMax H3</option>
        </select>
      </div>
    </div>

    <!-- 工作流列表 -->
    <div class="wm-list" v-if="workflows.length > 0">
      <div
        v-for="wf in workflows"
        :key="wf.id"
        class="wm-workflow-card"
      >
        <div class="wm-workflow-info">
          <h4 class="wm-workflow-name">{{ wf.name }}</h4>
          <p class="wm-workflow-desc">{{ wf.description || '暂无描述' }}</p>
          <div class="wm-workflow-meta">
            <span class="wm-tag">{{ wf.model_id }}</span>
            <span>{{ wf.nodes_count }} 节点</span>
          </div>
        </div>
        <div class="wm-workflow-actions">
          <button
            class="wm-btn small"
            :class="{ testing: testingId === wf.id }"
            :disabled="testingId === wf.id"
            @click="testWorkflow(wf)"
          >
            <span v-if="testingId === wf.id" v-html="getIconSvg('loading', 12)"></span>
            <span v-else v-html="getIconSvg('check', 12)"></span>
            <span>{{ testingId === wf.id ? '测试中' : '测试' }}</span>
          </button>
          <button
            class="wm-btn small"
            :class="{ checking: checkingId === wf.id }"
            :disabled="checkingId === wf.id"
            @click="checkModels(wf)"
          >
            <span v-if="checkingId === wf.id" v-html="getIconSvg('loading', 12)"></span>
            <span v-else v-html="getIconSvg('cpu', 12)"></span>
            <span>{{ checkingId === wf.id ? '检查中' : '模型检查' }}</span>
          </button>
        </div>

        <!-- 测试结果 -->
        <div v-if="testResults[wf.id]" class="wm-test-result" :class="testResults[wf.id]?.success ? 'success' : 'error'">
          <span v-html="getIconSvg(testResults[wf.id]?.success ? 'check' : 'warning', 14)"></span>
          <span>{{ testResults[wf.id]?.message }}</span>
          <div v-if="testResults[wf.id]?.missing_models?.length" class="wm-missing-models">
            缺少模型: {{ testResults[wf.id]?.missing_models.join(', ') }}
          </div>
        </div>

        <!-- 模型检查结果 -->
        <div v-if="modelCheckResults[wf.id]" class="wm-model-check" :class="modelCheckResults[wf.id]?.all_present ? 'success' : 'warning'">
          <div class="wm-check-summary">
            <span v-html="getIconSvg(modelCheckResults[wf.id]?.all_present ? 'check' : 'warning', 14)"></span>
            <span>{{ modelCheckResults[wf.id]?.all_present ? '所有模型已就绪' : `缺少 ${modelCheckResults[wf.id]?.missing_count} 个模型` }}</span>
          </div>
          <div class="wm-model-list">
            <div
              v-for="model in modelCheckResults[wf.id]?.required_models || []"
              :key="model.name"
              class="wm-model-item"
              :class="{ present: model.exists, missing: !model.exists }"
            >
              <span v-html="getIconSvg(model.exists ? 'check' : 'close', 12)"></span>
              <span>{{ model.name }}</span>
              <span class="wm-model-type">{{ model.type }}</span>
            </div>
          </div>
        </div>
      </div>
    </div>

    <!-- 空状态 -->
    <div v-else class="wm-empty">
      <span v-html="getIconSvg('workflow', 48, '#D8E0C8')"></span>
      <h4>暂无工作流</h4>
      <p>工作流模板将自动扫描显示</p>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted, reactive } from 'vue'
import { getIconSvg } from '../assets/icons'
import {
  listWorkflows,
  testWorkflow as apiTestWorkflow,
  checkWorkflowModels,
} from '../lib/api-services'

const workflows = ref<any[]>([])
const filterModel = ref('')
const testingId = ref<string | null>(null)
const checkingId = ref<string | null>(null)
const testResults = reactive<Record<string, any>>({})
const modelCheckResults = reactive<Record<string, any>>({})

async function loadWorkflows() {
  try {
    workflows.value = await listWorkflows(filterModel.value || undefined)
  } catch (e: any) {
    console.error('加载工作流列表失败:', e)
  }
}

async function testWorkflow(wf: any) {
  testingId.value = wf.id
  delete testResults[wf.id]
  try {
    const result = await apiTestWorkflow(wf.id, {
      prompt: '测试工作流',
      resolution: '768原生',
      duration: 5,
      steps: 8,
      seed: 42,
    })
    testResults[wf.id] = result
  } catch (e: any) {
    testResults[wf.id] = {
      success: false,
      message: e.message || '测试失败',
    }
  } finally {
    testingId.value = null
  }
}

async function checkModels(wf: any) {
  checkingId.value = wf.id
  delete modelCheckResults[wf.id]
  try {
    const result = await checkWorkflowModels(wf.id)
    modelCheckResults[wf.id] = result
  } catch (e: any) {
    console.error('模型检查失败:', e)
  } finally {
    checkingId.value = null
  }
}

onMounted(() => {
  loadWorkflows()
})
</script>

<style scoped>
.workflow-manager {
  background: var(--color-bg-card, #fff);
  border-radius: 12px;
  border: 1px solid #E8EDE0;
  overflow: hidden;
}

.wm-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 14px 16px;
  background: linear-gradient(135deg, #F5F8EE 0%, #EDF2E3 100%);
  border-bottom: 1px solid #E8EDE0;
}

.wm-title {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 14px;
  font-weight: 700;
  color: #2C3323;
}

.wm-select {
  padding: 6px 10px;
  border: 1px solid #D8E0C8;
  border-radius: 6px;
  font-size: 12px;
  color: #4A6320;
  background: var(--color-bg-card, #fff);
  cursor: pointer;
  outline: none;
}

.wm-list {
  padding: 12px;
  display: flex;
  flex-direction: column;
  gap: 10px;
  max-height: 600px;
  overflow-y: auto;
}

.wm-workflow-card {
  padding: 14px;
  border: 1px solid #EDF0E5;
  border-radius: 10px;
  transition: all 0.2s;
}

.wm-workflow-card:hover {
  border-color: #D0D8C0;
  background: #FAFCF7;
}

.wm-workflow-info {
  display: flex;
  flex-direction: column;
  gap: 4px;
  margin-bottom: 10px;
}

.wm-workflow-name {
  margin: 0;
  font-size: 14px;
  font-weight: 700;
  color: #2C3323;
}

.wm-workflow-desc {
  margin: 0;
  font-size: 12px;
  color: #8A9278;
}

.wm-workflow-meta {
  display: flex;
  gap: 8px;
  align-items: center;
  font-size: 11px;
  color: #A0A890;
}

.wm-tag {
  background: rgba(138, 174, 60, 0.1);
  color: #4A6320;
  padding: 2px 8px;
  border-radius: 4px;
  font-weight: 600;
}

.wm-workflow-actions {
  display: flex;
  gap: 8px;
}

.wm-btn {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 7px 12px;
  border: 1px solid #D8E0C8;
  background: var(--color-bg-card, #fff);
  border-radius: 6px;
  font-size: 12px;
  font-weight: 600;
  color: #4A6320;
  cursor: pointer;
  transition: all 0.2s;
}

.wm-btn:hover { background: #F5F8EE; }
.wm-btn:disabled { opacity: 0.6; cursor: not-allowed; }
.wm-btn.small { padding: 6px 10px; font-size: 11px; }
.wm-btn.testing { background: rgba(232, 168, 56, 0.1); border-color: #E8A838; color: #8A6A20; }
.wm-btn.checking { background: rgba(138, 174, 60, 0.1); border-color: #8AAE3C; color: #4A6320; }

.wm-test-result {
  margin-top: 10px;
  padding: 10px 12px;
  border-radius: 8px;
  font-size: 12px;
  display: flex;
  align-items: flex-start;
  gap: 8px;
}

.wm-test-result.success {
  background: rgba(138, 174, 60, 0.1);
  color: #4A6320;
  border: 1px solid rgba(138, 174, 60, 0.2);
}

.wm-test-result.error {
  background: rgba(194, 94, 26, 0.1);
  color: #C25E1A;
  border: 1px solid rgba(194, 94, 26, 0.2);
}

.wm-missing-models {
  margin-top: 4px;
  font-size: 11px;
  color: #C25E1A;
}

.wm-model-check {
  margin-top: 10px;
  padding: 12px;
  border-radius: 8px;
  background: #F5F7F2;
  border: 1px solid #E8EDE0;
}

.wm-model-check.success { border-color: rgba(138, 174, 60, 0.3); }
.wm-model-check.warning { border-color: rgba(232, 168, 56, 0.3); }

.wm-check-summary {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 12px;
  font-weight: 600;
  color: #2C3323;
  margin-bottom: 8px;
}

.wm-model-list {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.wm-model-item {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 6px 10px;
  border-radius: 6px;
  font-size: 11px;
}

.wm-model-item.present {
  background: rgba(138, 174, 60, 0.08);
  color: #4A6320;
}

.wm-model-item.missing {
  background: rgba(194, 94, 26, 0.08);
  color: #C25E1A;
}

.wm-model-type {
  margin-left: auto;
  color: #8A9278;
  font-size: 10px;
}

.wm-empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  padding: 60px 20px;
  gap: 8px;
  color: #8A9278;
}

.wm-empty h4 { margin: 8px 0 0; font-size: 16px; color: #2C3323; }
.wm-empty p { margin: 0; font-size: 13px; }
</style>
