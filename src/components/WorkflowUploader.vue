<template>
  <div class="wf-uploader">
    <!-- 上传区域 -->
    <div
      class="upload-zone"
      :class="{ dragging: isDragging, loaded: workflowData }"
      @dragover.prevent="isDragging = true"
      @dragleave.prevent="isDragging = false"
      @drop.prevent="handleDrop"
      @click="triggerFileInput"
    >
      <input
        ref="fileInput"
        type="file"
        accept=".json"
        class="hidden-input"
        @change="handleFileSelect"
      />
      <div v-if="!workflowData" class="upload-placeholder">
        <div class="upload-icon">⬆</div>
        <div class="upload-text">
          <span class="upload-title">拖拽工作流JSON到这里</span>
          <span class="upload-sub">或点击选择文件 · 自动识别档位</span>
        </div>
      </div>
      <div v-else class="upload-loaded">
        <div class="loaded-icon" v-html="getIconSvg('check', 16, '#5A9E3C')"></div>
        <div class="loaded-info">
          <span class="loaded-name">{{ fileName }}</span>
          <span class="loaded-nodes">{{ nodeCount }} 个节点</span>
        </div>
        <button class="reselect-btn" @click.stop="resetUpload">重新选择</button>
      </div>
    </div>

    <!-- 分类结果 -->
    <div v-if="classification" class="classification-result">
      <div class="class-header">
        <span class="class-title">自动档位识别</span>
        <span class="class-confidence" :class="confidenceLevel">
          置信度 {{ (classification.confidence * 100).toFixed(0) }}%
        </span>
      </div>

      <!-- 三档选择 -->
      <div class="tier-selector">
        <div
          v-for="tier in tierOptions"
          :key="tier.id"
          class="tier-option"
          :class="{ active: selectedTier === tier.id, recommended: classification.recommended_tier === tier.id }"
          @click="selectedTier = tier.id"
        >
          <div class="tier-badge" :class="tier.id">{{ tier.short }}</div>
          <div class="tier-info">
            <span class="tier-name">{{ tier.name }}</span>
            <span class="tier-score">{{ (classification.scores[tier.id] * 100).toFixed(0) }}%</span>
          </div>
          <div v-if="classification.recommended_tier === tier.id" class="recommend-tag">推荐</div>
        </div>
      </div>

      <!-- 特征详情 -->
      <div class="feature-details">
        <div class="feature-row" v-if="classification.features.steps">
          <span class="feature-label">步数</span>
          <span class="feature-value">{{ classification.features.steps }} 步</span>
        </div>
        <div class="feature-row" v-if="classification.features.resolution">
          <span class="feature-label">分辨率</span>
          <span class="feature-value">{{ classification.features.resolution }}</span>
        </div>
        <div class="feature-row" v-if="classification.features.cfg">
          <span class="feature-label">CFG</span>
          <span class="feature-value">{{ classification.features.cfg }}</span>
        </div>
        <div class="feature-row">
          <span class="feature-label">节点数</span>
          <span class="feature-value">{{ classification.features.node_count }}</span>
        </div>
        <div class="feature-row" v-if="classification.features.is_quantized">
          <span class="feature-label">模型类型</span>
          <span class="feature-value quantized">量化/蒸馏版</span>
        </div>
        <div class="feature-row" v-if="classification.features.has_upscale">
          <span class="feature-label">后处理</span>
          <span class="feature-value upscale">含放大</span>
        </div>
        <div class="feature-row" v-if="classification.features.has_second_pass">
          <span class="feature-label">采样</span>
          <span class="feature-value second-pass">含二采/精修</span>
        </div>
      </div>

      <!-- 分类理由 -->
      <div class="class-reason">
        <span class="reason-label">判断依据：</span>
        <span class="reason-text">{{ classification.reason }}</span>
      </div>
    </div>

    <!-- 分类中 -->
    <div v-if="classifying" class="classifying">
      <span class="spinner"></span>
      <span>正在分析工作流特征...</span>
    </div>

    <!-- 导入按钮 -->
    <div class="import-actions" v-if="workflowData">
      <button class="import-btn" :disabled="importing || !selectedTier" @click="confirmImport">
        <span v-if="importing" class="spinner small"></span>
        <span>{{ importing ? '导入中...' : '确认导入到「' + tierName + '」' }}</span>
      </button>
    </div>

    <!-- 导入结果 -->
    <div v-if="importResult" class="import-result" :class="importResult.success ? 'success' : 'error'">
      <span><span v-html="getIconSvg(importResult.success ? 'check' : 'x', 12, importResult.success ? '#5A9E3C' : '#D9534F')"></span> {{ importResult.success ? '导入成功' : '导入失败' }}</span>
      <span v-if="importResult.message" class="result-msg">{{ importResult.message }}</span>
    </div>
  </div>
</template>

<script setup lang="ts">
import { toast } from '../lib/toast'
import { ref, computed } from 'vue'
import { API_BASE_URL, WS_BASE_URL, apiFetch } from '../lib/api-base'
import { getIconSvg } from '../assets/icons'

const API_BASE = API_BASE_URL

const emit = defineEmits<{
  (e: 'imported', result: any): void
}>()

const fileInput = ref<HTMLInputElement | null>(null)
const isDragging = ref(false)
const workflowData = ref<any>(null)
const fileName = ref('')
const nodeCount = ref(0)
const classification = ref<any>(null)
const classifying = ref(false)
const selectedTier = ref('')
const importing = ref(false)
const importResult = ref<any>(null)

const tierOptions = [
  { id: 'turbo', name: '极速档', short: '极速', desc: '快速预览、批量生成' },
  { id: 'balanced', name: '平衡档', short: '平衡', desc: '日常使用、质量速度兼顾' },
  { id: 'high_quality', name: '高质量档', short: '高质', desc: '最终成片、二采放大' },
]

const tierName = computed(() => {
  const t = tierOptions.find(t => t.id === selectedTier.value)
  return t ? t.name : ''
})

const confidenceLevel = computed(() => {
  if (!classification.value) return ''
  const c = classification.value.confidence
  if (c >= 0.6) return 'high'
  if (c >= 0.4) return 'medium'
  return 'low'
})

function triggerFileInput() {
  fileInput.value?.click()
}

function handleFileSelect(e: Event) {
  const input = e.target as HTMLInputElement
  const file = input.files?.[0]
  if (file) loadFile(file)
}

function handleDrop(e: DragEvent) {
  isDragging.value = false
  const file = e.dataTransfer?.files?.[0]
  if (file && file.name.endsWith('.json')) {
    loadFile(file)
  }
}

async function loadFile(file: File) {
  fileName.value = file.name
  importResult.value = null
  try {
    const text = await file.text()
    const data = JSON.parse(text)
    workflowData.value = data

    // 统计节点数
    if (data.nodes) {
      nodeCount.value = data.nodes.length
    } else if (data.workflow) {
      nodeCount.value = Object.keys(data.workflow).length
    } else {
      nodeCount.value = Object.keys(data).filter(k => !isNaN(Number(k))).length
    }

    // 自动分类
    await classifyWorkflow(data)
  } catch (e) {
    toast.notify('文件解析失败，请确认是有效的ComfyUI工作流JSON')
  }
}

async function classifyWorkflow(data: any) {
  classifying.value = true
  classification.value = null
  try {
    const resp = await apiFetch(`${API_BASE}/workflows/classify-tier`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ template: data }),
    })
    const result = await resp.json()
    if (result.success) {
      classification.value = result
      selectedTier.value = result.recommended_tier
    }
  } catch (e) {
    console.error('分类失败:', e)
    // 降级：默认平衡档
    selectedTier.value = 'balanced'
  } finally {
    classifying.value = false
  }
}

async function confirmImport() {
  importing.value = true
  importResult.value = null
  try {
    const resp = await apiFetch(`${API_BASE}/workflows/import`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        template: workflowData.value,
        tier: selectedTier.value,
        auto_classify: false,
      }),
    })
    const result = await resp.json()
    importResult.value = result
    if (result.success) {
      emit('imported', result)
    }
  } catch (e: any) {
    importResult.value = { success: false, message: e.message || '导入失败' }
  } finally {
    importing.value = false
  }
}

function resetUpload() {
  workflowData.value = null
  fileName.value = ''
  nodeCount.value = 0
  classification.value = null
  selectedTier.value = ''
  importResult.value = null
  if (fileInput.value) fileInput.value.value = ''
}
</script>

<style scoped>
.wf-uploader {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.upload-zone {
  border: 2px dashed #D8E0C8;
  border-radius: 12px;
  padding: 32px;
  text-align: center;
  cursor: pointer;
  transition: all 0.2s;
  background: #FAFCF7;
}

.upload-zone:hover, .upload-zone.dragging {
  border-color: #8AAE3C;
  background: #F5F8EE;
}

.upload-zone.loaded {
  border-style: solid;
  border-color: #8AAE3C;
  background: #F5F8EE;
  cursor: default;
}

.upload-placeholder, .upload-loaded {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 12px;
}

.upload-loaded {
  flex-direction: row;
  justify-content: center;
  gap: 16px;
}

.upload-icon { font-size: 32px; color: #8AAE3C; }
.loaded-icon {
  width: 36px; height: 36px;
  background: #8AAE3C; color: white;
  border-radius: 50%;
  display: flex; align-items: center; justify-content: center;
  font-weight: bold;
}

.upload-title { font-size: 14px; font-weight: 600; color: #2C3323; display: block; }
.upload-sub { font-size: 12px; color: #8A9278; display: block; margin-top: 4px; }
.loaded-name { font-size: 14px; font-weight: 600; color: #2C3323; }
.loaded-nodes { font-size: 12px; color: #8A9278; }

.reselect-btn {
  padding: 6px 14px;
  border: 1px solid #D8E0C8;
  border-radius: 6px;
  background: white;
  font-size: 12px;
  color: #4A6320;
  cursor: pointer;
}
.reselect-btn:hover { background: #F5F8EE; }

.hidden-input { display: none; }

.classification-result {
  background: white;
  border: 1px solid #E8EDE0;
  border-radius: 12px;
  padding: 16px;
}

.class-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 12px;
}

.class-title { font-size: 14px; font-weight: 700; color: #2C3323; }

.class-confidence {
  font-size: 12px;
  padding: 3px 10px;
  border-radius: 10px;
  font-weight: 600;
}
.class-confidence.high { background: #E8F5E9; color: #2E7D32; }
.class-confidence.medium { background: #FFF3E0; color: #E65100; }
.class-confidence.low { background: #FFEBEE; color: #C62828; }

.tier-selector {
  display: flex;
  gap: 8px;
  margin-bottom: 14px;
}

.tier-option {
  flex: 1;
  border: 2px solid #E8EDE0;
  border-radius: 10px;
  padding: 12px;
  cursor: pointer;
  transition: all 0.2s;
  position: relative;
  text-align: center;
}

.tier-option:hover { border-color: #B8C8A0; }
.tier-option.active { border-color: #8AAE3C; background: #F5F8EE; }

.tier-badge {
  display: inline-block;
  font-size: 12px;
  font-weight: 700;
  padding: 2px 10px;
  border-radius: 8px;
  margin-bottom: 6px;
}
.tier-badge.turbo { background: #E3F2FD; color: #1565C0; }
.tier-badge.balanced { background: #E8F5E9; color: #2E7D32; }
.tier-badge.high_quality { background: #FFF3E0; color: #E65100; }

.tier-info { display: flex; flex-direction: column; gap: 2px; }
.tier-name { font-size: 13px; font-weight: 600; color: #2C3323; }
.tier-score { font-size: 11px; color: #8A9278; }

.recommend-tag {
  position: absolute;
  top: -8px; right: 8px;
  background: #8AAE3C;
  color: white;
  font-size: 10px;
  padding: 2px 8px;
  border-radius: 8px;
  font-weight: 600;
}

.feature-details {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 6px 16px;
  margin-bottom: 12px;
  padding: 10px;
  background: #FAFCF7;
  border-radius: 8px;
}

.feature-row {
  display: flex;
  justify-content: space-between;
  font-size: 12px;
}

.feature-label { color: #8A9278; }
.feature-value { color: #2C3323; font-weight: 500; }
.feature-value.quantized { color: #1565C0; }
.feature-value.upscale { color: #E65100; }
.feature-value.second-pass { color: #6A1B9A; }

.class-reason {
  font-size: 12px;
  color: #6A7260;
  line-height: 1.5;
  padding-top: 10px;
  border-top: 1px solid #EDF0E5;
}
.reason-label { font-weight: 600; color: #4A6320; }

.classifying {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  padding: 20px;
  color: #8A9278;
  font-size: 13px;
}

.spinner {
  width: 16px; height: 16px;
  border: 2px solid #D8E0C8;
  border-top-color: #8AAE3C;
  border-radius: 50%;
  animation: spin 0.8s linear infinite;
}
.spinner.small { width: 12px; height: 12px; }

@keyframes spin { to { transform: rotate(360deg); } }

.import-actions { display: flex; justify-content: center; }

.import-btn {
  padding: 12px 32px;
  background: #8AAE3C;
  color: white;
  border: none;
  border-radius: 10px;
  font-size: 14px;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.2s;
  display: flex;
  align-items: center;
  gap: 8px;
}
.import-btn:hover:not(:disabled) { background: #7A9E2C; }
.import-btn:disabled { opacity: 0.6; cursor: not-allowed; }

.import-result {
  padding: 12px 16px;
  border-radius: 8px;
  font-size: 13px;
  font-weight: 600;
  text-align: center;
}
.import-result.success { background: #E8F5E9; color: #2E7D32; }
.import-result.error { background: #FFEBEE; color: #C62828; }
.result-msg { margin-left: 8px; font-weight: 400; }

/* ========== 深色模式 ========== */
.dark-mode .upload-zone {
  background: #22271C;
  border-color: #3D4530;
}
.dark-mode .upload-zone:hover,
.dark-mode .upload-zone.dragging,
.dark-mode .upload-zone.loaded { background: #262B1F; border-color: #8AAE3C; }

.dark-mode .upload-title,
.dark-mode .loaded-name,
.dark-mode .class-title,
.dark-mode .tier-name,
.dark-mode .feature-value { color: var(--color-text, #E8EDE0); }

.dark-mode .upload-sub,
.dark-mode .loaded-nodes,
.dark-mode .tier-score,
.dark-mode .feature-label,
.dark-mode .classifying { color: var(--color-text-muted, #7A8568); }

.dark-mode .reselect-btn {
  background: #2A3022;
  border-color: #3D4530;
  color: #B8D86C;
}
.dark-mode .reselect-btn:hover { background: #333A28; }

.dark-mode .classification-result {
  background: var(--color-bg-card, #252A1E);
  border-color: var(--color-border, #3D4530);
}

.dark-mode .tier-option { border-color: #3D4530; }
.dark-mode .tier-option:hover { border-color: #56613F; }
.dark-mode .tier-option.active { border-color: #8AAE3C; background: #262B1F; }

.dark-mode .tier-badge.turbo { background: rgba(60, 126, 174, 0.18); color: #7FB6DB; }
.dark-mode .tier-badge.balanced,
.dark-mode .class-confidence.high { background: rgba(122, 174, 60, 0.16); color: #9BD07A; }
.dark-mode .tier-badge.high_quality,
.dark-mode .class-confidence.medium { background: rgba(255, 152, 0, 0.18); color: #F0AB7E; }
.dark-mode .class-confidence.low { background: rgba(198, 40, 40, 0.2); color: #F5836A; }

.dark-mode .feature-details { background: #1E2318; }
.dark-mode .feature-value.quantized { color: #7FB6DB; }
.dark-mode .feature-value.upscale { color: #F0AB7E; }
.dark-mode .feature-value.second-pass { color: #C79BE0; }

.dark-mode .class-reason {
  color: var(--color-text-secondary, #B5BFA5);
  border-top-color: var(--color-border, #3D4530);
}
.dark-mode .reason-label { color: #B8D86C; }

.dark-mode .spinner { border-color: #3D4530; border-top-color: #8AAE3C; }

.dark-mode .import-result.success { background: rgba(122, 174, 60, 0.16); color: #9BD07A; }
.dark-mode .import-result.error { background: rgba(198, 40, 40, 0.2); color: #F5836A; }
</style>
