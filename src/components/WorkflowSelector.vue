<template>
  <div class="workflow-selector">
    <div class="selector-row">
      <select v-model="selectedModelId" @change="onModelChange" class="model-select">
        <option value="" disabled>选择模型...</option>
        <optgroup label="视频生成">
          <option v-for="m in videoModels" :key="m.id" :value="m.id">{{ m.name }}</option>
        </optgroup>
        <optgroup label="图片生成/编辑">
          <option v-for="m in imageModels" :key="m.id" :value="m.id">{{ m.name }}</option>
        </optgroup>
        <optgroup label="数字人">
          <option v-for="m in digitalHumanModels" :key="m.id" :value="m.id">{{ m.name }}</option>
        </optgroup>
        <optgroup label="音频">
          <option v-for="m in audioModels" :key="m.id" :value="m.id">{{ m.name }}</option>
        </optgroup>
      </select>

      <select v-model="selectedTier" @change="onTierChange" class="tier-select" :disabled="!selectedModelId">
        <option value="">全部档位</option>
        <option value="turbo">极速档</option>
        <option value="balanced">平衡档</option>
        <option value="high_quality">高质量档</option>
      </select>
    </div>

    <div class="workflow-list" v-if="filteredSpecs.length > 0">
      <div
        v-for="spec in filteredSpecs"
        :key="spec.id"
        class="workflow-card"
        :class="{ active: selectedSpecId === spec.id }"
        @click="selectSpec(spec)"
      >
        <div class="wf-header">
          <span class="wf-name">{{ spec.name }}</span>
          <div class="wf-header-right">
            <span class="wf-tier" :class="spec.tier">{{ tierLabel(spec.tier) }}</span>
            <span class="wf-model-status" :class="getModelStatusClass(spec)" v-if="spec.required_models && spec.required_models.length > 0">
              {{ getInstalledCount(spec) }}/{{ spec.required_models.length }}模型
            </span>
          </div>
        </div>
        <div class="wf-desc">{{ spec.description }}</div>
        <div class="wf-meta">
          <span class="meta-item">{{ spec.steps }}步</span>
          <span class="meta-item">{{ spec.resolution }}</span>
          <span class="meta-item" v-if="spec.has_second_pass">二采</span>
          <span class="meta-item" v-if="spec.has_upscale">放大</span>
          <span class="meta-item perf">~{{ spec.estimated_seconds_per_5s }}s/5s</span>
          <span class="meta-item vram">{{ spec.min_vram_gb }}GB+</span>
        </div>
        <div class="wf-scores">
          <div class="score-bar" title="质量">
            <span class="score-label">质量</span>
            <div class="score-track"><div class="score-fill quality" :style="{width: (spec.quality_score*10)+'%'}"></div></div>
          </div>
          <div class="score-bar" title="速度">
            <span class="score-label">速度</span>
            <div class="score-track"><div class="score-fill speed" :style="{width: (spec.speed_score*10)+'%'}"></div></div>
          </div>
          <div class="score-bar" title="稳定">
            <span class="score-label">稳定</span>
            <div class="score-track"><div class="score-fill stability" :style="{width: (spec.stability_score*10)+'%'}"></div></div>
          </div>
        </div>

        <!-- 模型依赖展开区 -->
        <div class="wf-deps" v-if="selectedSpecId === spec.id && spec.required_models && spec.required_models.length > 0">
          <div class="deps-header">
            <span class="deps-title">所需模型 ({{ spec.required_models.length }}个)</span>
            <button class="deps-action-btn" @click.stop="checkInstalled(spec)" v-if="!checkingStatus[spec.id]">
              检查安装
            </button>
            <span class="deps-checking" v-else-if="checkingStatus[spec.id]">检查中...</span>
            <button class="deps-action-btn" @click.stop="copyDownloadLinks(spec)" title="复制所有下载链接">
              复制链接
            </button>
          </div>
          <div class="deps-list">
            <div v-for="m in spec.required_models" :key="m.name" class="dep-item">
              <div class="dep-status" :class="getDepStatusClass(m)">
                <span v-html="getIconSvg(m.installed === true ? 'check' : (m.installed === false ? 'x' : 'help'), 12)"></span>
              </div>
              <div class="dep-info">
                <div class="dep-name">{{ m.name }}</div>
                <div class="dep-meta">
                  <span class="dep-dir">models/{{ m.comfyui_dir }}</span>
                  <span class="dep-size" v-if="m.size_gb > 0">{{ m.size_gb }}GB</span>
                  <span class="dep-source" v-if="m.source && m.source !== '未知'">{{ m.source }}</span>
                </div>
              </div>
              <a v-if="m.url" :href="m.url" target="_blank" class="dep-download" @click.stop>下载</a>
            </div>
          </div>
          <div class="deps-summary" v-if="installResults[spec.id]">
            <span :class="installResults[spec.id].ready ? 'ready' : 'not-ready'">
              <span v-html="getIconSvg(installResults[spec.id].ready ? 'check' : 'x', 12, installResults[spec.id].ready ? '#5A9E3C' : '#D9534F')"></span> {{ installResults[spec.id].ready ? '全部模型已安装，可以使用' : '缺少 ' + installResults[spec.id].missing + ' 个模型' }}
            </span>
          </div>
        </div>
      </div>
    </div>

    <div class="empty-state" v-else-if="selectedModelId">
      该模型暂无可用工作流规格
    </div>
    <div class="empty-state" v-else>
      请先选择模型
    </div>
  </div>
</template>

<script setup lang="ts">
import { toast } from '../lib/toast'
import { ref, computed, onMounted, watch } from 'vue'
import { API_BASE_URL, WS_BASE_URL, apiFetch } from '../lib/api-base'
import { getIconSvg } from '../assets/icons'

const props = defineProps<{
  modelValue?: string
  defaultModel?: string
  comfyuiPath?: string
}>()

const emit = defineEmits<{
  (e: 'update:modelValue', value: string): void
  (e: 'change', spec: any): void
  (e: 'model-change', model: any): void
}>()

const API_BASE = API_BASE_URL

const models = ref<any[]>([])
const specs = ref<any[]>([])
const selectedModelId = ref(props.modelValue || props.defaultModel || 'minimax-h3')
const selectedTier = ref('')
const selectedSpecId = ref('')
const loading = ref(false)
const checkingStatus = ref<Record<string, boolean>>({})
const installResults = ref<Record<string, any>>({})

const videoModels = computed(() => models.value.filter(m => m.category === 'video'))
const imageModels = computed(() => models.value.filter(m => m.category === 'image'))
const digitalHumanModels = computed(() => models.value.filter(m => m.category === 'digital_human'))
const audioModels = computed(() => models.value.filter(m => m.category === 'audio'))

const filteredSpecs = computed(() => {
  let result = specs.value
  if (selectedModelId.value) {
    result = result.filter(s => s.model_id === selectedModelId.value)
  }
  if (selectedTier.value) {
    result = result.filter(s => s.tier === selectedTier.value)
  }
  return result
})

function tierLabel(tier: string) {
  const map: Record<string, string> = { turbo: '极速', balanced: '平衡', high_quality: '高质' }
  return map[tier] || tier
}

function getInstalledCount(spec: any) {
  const result = installResults.value[spec.id]
  if (result) return result.installed
  return spec.required_models?.filter((m: any) => m.installed === true).length || 0
}

function getModelStatusClass(spec: any) {
  const result = installResults.value[spec.id]
  if (result) {
    return result.ready ? 'status-ready' : 'status-missing'
  }
  return 'status-unknown'
}

function getDepStatusClass(m: any) {
  if (m.installed === true) return 'dep-installed'
  if (m.installed === false) return 'dep-missing'
  return 'dep-unknown'
}

async function checkInstalled(spec: any) {
  checkingStatus.value[spec.id] = true
  try {
    const params = new URLSearchParams()
    if (props.comfyuiPath) params.set('comfyui_path', props.comfyuiPath)
    params.set('spec_id', spec.id)
    const resp = await apiFetch(`${API_BASE}/workflows/library/check-installed?${params}`, { method: 'POST' })
    const data = await resp.json()
    if (data.success) {
      installResults.value[spec.id] = data
      // 更新spec中的模型安装状态
      const specIdx = specs.value.findIndex((s: any) => s.id === spec.id)
      if (specIdx >= 0) {
        specs.value[specIdx].required_models = data.results
      }
    }
  } catch (e) {
    console.error('检查安装状态失败:', e)
  } finally {
    checkingStatus.value[spec.id] = false
  }
}

function copyDownloadLinks(spec: any) {
  const links = spec.required_models
    .filter((m: any) => m.url)
    .map((m: any) => `${m.name}: ${m.url}`)
    .join('\n')
  if (links) {
    navigator.clipboard.writeText(links).then(() => {
      toast.notify('已复制 ' + spec.required_models.filter((m: any) => m.url).length + ' 个下载链接到剪贴板')
    })
  } else {
    toast.notify('该工作流的模型暂无已知下载链接')
  }
}

async function loadModels() {
  loading.value = true
  try {
    const resp = await apiFetch(`${API_BASE}/workflows/library/models`)
    const data = await resp.json()
    if (data.success) {
      models.value = data.models
    }
  } catch (e) {
    console.error('加载模型列表失败:', e)
    models.value = [
      { id: 'minimax-h3-local', name: 'MiniMax H3', category: 'video' },
      { id: 'ltx', name: 'LTX 2.3/2.5', category: 'video' },
      { id: 'wan2.2', name: 'WAN 2.2', category: 'video' },
      { id: 'qwen-image', name: 'Qwen-Image', category: 'image' },
      { id: 'infinitetalk', name: 'InfiniteTalk', category: 'digital_human' },
    ]
  } finally {
    loading.value = false
  }
}

async function loadSpecs() {
  if (!selectedModelId.value) return
  try {
    const resp = await apiFetch(`${API_BASE}/workflows/library/specs?model_id=${selectedModelId.value}`)
    const data = await resp.json()
    if (data.success) {
      specs.value = data.specs
    }
  } catch (e) {
    console.error('加载工作流规格失败:', e)
  }
}

function onModelChange() {
  selectedSpecId.value = ''
  const model = models.value.find(m => m.id === selectedModelId.value)
  emit('model-change', model)
  loadSpecs()
}

function onTierChange() {
  selectedSpecId.value = ''
}

function selectSpec(spec: any) {
  selectedSpecId.value = spec.id
  emit('update:modelValue', spec.id)
  emit('change', spec)
}

watch(() => props.modelValue, (newVal) => {
  if (newVal) selectedSpecId.value = newVal
})

onMounted(() => {
  loadModels().then(() => loadSpecs())
})
</script>

<style scoped>
.workflow-selector {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.selector-row {
  display: flex;
  gap: 8px;
}

.model-select, .tier-select {
  padding: 8px 12px;
  border: 1px solid #ddd;
  border-radius: 8px;
  font-size: 13px;
  background: white;
  cursor: pointer;
  transition: border-color 0.2s;
}

.model-select { flex: 1; min-width: 200px; }
.tier-select { width: 120px; }

.model-select:hover, .tier-select:hover { border-color: #8AAE3C; }
.model-select:focus, .tier-select:focus {
  outline: none;
  border-color: #8AAE3C;
  box-shadow: 0 0 0 3px rgba(138, 174, 60, 0.1);
}

.workflow-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
  max-height: 500px;
  overflow-y: auto;
}

.workflow-card {
  border: 1px solid #e0e0e0;
  border-radius: 10px;
  padding: 12px;
  cursor: pointer;
  transition: all 0.2s;
  background: white;
}

.workflow-card:hover {
  border-color: #8AAE3C;
  box-shadow: 0 2px 8px rgba(138, 174, 60, 0.15);
}

.workflow-card.active {
  border-color: #8AAE3C;
  background: #f5f9f0;
  box-shadow: 0 0 0 2px rgba(138, 174, 60, 0.2);
}

.wf-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 4px;
}

.wf-header-right {
  display: flex;
  align-items: center;
  gap: 6px;
}

.wf-name {
  font-weight: 600;
  font-size: 14px;
  color: #333;
}

.wf-tier {
  font-size: 11px;
  padding: 2px 8px;
  border-radius: 10px;
  font-weight: 500;
}
.wf-tier.turbo { background: #e3f2fd; color: #1565c0; }
.wf-tier.balanced { background: #e8f5e9; color: #2e7d32; }
.wf-tier.high_quality { background: #fff3e0; color: #e65100; }

.wf-model-status {
  font-size: 11px;
  padding: 2px 8px;
  border-radius: 10px;
  font-weight: 500;
}
.wf-model-status.status-ready { background: #e8f5e9; color: #2e7d32; }
.wf-model-status.status-missing { background: #ffebee; color: #c62828; }
.wf-model-status.status-unknown { background: #f5f5f5; color: #757575; }

.wf-desc {
  font-size: 12px;
  color: #666;
  margin-bottom: 8px;
  line-height: 1.4;
}

.wf-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-bottom: 8px;
}

.meta-item {
  font-size: 11px;
  padding: 2px 6px;
  background: #f5f5f5;
  border-radius: 4px;
  color: #555;
}

.meta-item.perf { background: #e3f2fd; color: #1565c0; }
.meta-item.vram { background: #fce4ec; color: #c62828; }

.wf-scores {
  display: flex;
  gap: 8px;
}

.score-bar {
  flex: 1;
  display: flex;
  align-items: center;
  gap: 4px;
}

.score-label {
  font-size: 10px;
  color: #999;
  width: 24px;
}

.score-track {
  flex: 1;
  height: 4px;
  background: #eee;
  border-radius: 2px;
  overflow: hidden;
}

.score-fill {
  height: 100%;
  border-radius: 2px;
  transition: width 0.3s;
}
.score-fill.quality { background: #8AAE3C; }
.score-fill.speed { background: #42a5f5; }
.score-fill.stability { background: #ffa726; }

/* 模型依赖区 */
.wf-deps {
  margin-top: 10px;
  padding-top: 10px;
  border-top: 1px solid #e0e0e0;
}

.deps-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 8px;
}

.deps-title {
  font-size: 12px;
  font-weight: 600;
  color: #555;
}

.deps-action-btn {
  font-size: 11px;
  padding: 3px 10px;
  border: 1px solid #8AAE3C;
  border-radius: 6px;
  background: white;
  color: #8AAE3C;
  cursor: pointer;
  transition: all 0.2s;
  margin-left: 6px;
}

.deps-action-btn:hover {
  background: #8AAE3C;
  color: white;
}

.deps-checking {
  font-size: 11px;
  color: #999;
}

.deps-list {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.dep-item {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 6px 8px;
  background: #fafafa;
  border-radius: 6px;
}

.dep-status {
  width: 20px;
  height: 20px;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 12px;
  font-weight: bold;
  flex-shrink: 0;
}
.dep-status.dep-installed { background: #e8f5e9; color: #2e7d32; }
.dep-status.dep-missing { background: #ffebee; color: #c62828; }
.dep-status.dep-unknown { background: #f5f5f5; color: #999; }

.dep-info {
  flex: 1;
  min-width: 0;
}

.dep-name {
  font-size: 11px;
  color: #333;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  font-family: monospace;
}

.dep-meta {
  display: flex;
  gap: 8px;
  font-size: 10px;
  color: #999;
  margin-top: 2px;
}

.dep-dir { color: #1565c0; }
.dep-size { color: #e65100; }
.dep-source { color: #6a1b9a; }

.dep-download {
  font-size: 11px;
  color: #8AAE3C;
  text-decoration: none;
  padding: 2px 8px;
  border: 1px solid #8AAE3C;
  border-radius: 4px;
  flex-shrink: 0;
}

.dep-download:hover {
  background: #8AAE3C;
  color: white;
}

.deps-summary {
  margin-top: 8px;
  font-size: 12px;
  font-weight: 600;
}
.deps-summary .ready { color: #2e7d32; }
.deps-summary .not-ready { color: #c62828; }

.empty-state {
  text-align: center;
  padding: 24px;
  color: #999;
  font-size: 13px;
}

:global(.dark-mode .model-select),
:global(.dark-mode .tier-select),
:global(.dark-mode .workflow-card){
  background: #2a2a2a;
  border-color: #444;
  color: #e0e0e0;
}

:global(.dark-mode .wf-name){ color: #e0e0e0; }

:global(.dark-mode .wf-desc){ color: #aaa; }

:global(.dark-mode .meta-item){ background: #333; color: #bbb; }

:global(.dark-mode .workflow-card.active){ background: #1a2e1a; }

:global(.dark-mode .dep-item){ background: #333; }

:global(.dark-mode .dep-name){ color: #ddd; }
</style>
