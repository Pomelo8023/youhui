<template>
  <div class="model-selector">
    <select v-model="selectedModelId" @change="handleModelChange" class="model-select">
      <option value="" disabled>选择模型...</option>
      <optgroup label="视频生成">
        <option v-for="model in videoModels" :key="model.id" :value="model.id">
          {{ model.name }}
        </option>
      </optgroup>
      <optgroup label="图片生成/编辑">
        <option v-for="model in imageModels" :key="model.id" :value="model.id">
          {{ model.name }}
        </option>
      </optgroup>
      <optgroup label="数字人">
        <option v-for="model in digitalHumanModels" :key="model.id" :value="model.id">
          {{ model.name }}
        </option>
      </optgroup>
      <optgroup label="音频">
        <option v-for="model in audioModels" :key="model.id" :value="model.id">
          {{ model.name }}
        </option>
      </optgroup>
      <optgroup label="我的模型" v-if="userOnlyModels.length > 0">
        <option v-for="model in userOnlyModels" :key="model.id" :value="model.id">
          {{ model.name }}
        </option>
      </optgroup>
    </select>
    <button class="refresh-btn" @click="loadModels" title="刷新模型列表">
      ↻
    </button>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted, watch } from 'vue'
import { API_BASE_URL, WS_BASE_URL, apiFetch } from '../lib/api-base'
import { registerUserModels } from '../api/adapters/registry'

const props = defineProps<{
  modelValue?: string
  defaultModel?: string
}>()

const emit = defineEmits<{
  (e: 'update:modelValue', value: string): void
  (e: 'change', model: any): void
}>()

const API_BASE = API_BASE_URL

// 内置兜底列表（后端 /models 拉不到时才用，正常情况以后端注册表为准）
const fallbackModels = ref<any[]>([
  // 视频生成
  { id: 'minimax-h3-local', name: 'MiniMax H3 (本地)', category: 'video', type: 'local' },
  { id: 'minimax-h3-cloud', name: 'MiniMax H3 (云端)', category: 'video', type: 'cloud' },
  { id: 'agnes-video-cloud', name: 'Agnes Video 2.5 Flash (云端)', category: 'video', type: 'cloud' },
  { id: 'ltx', name: 'LTX 2.3/2.5', category: 'video', type: 'local' },
  { id: 'wan2.2', name: 'WAN 2.2', category: 'video', type: 'local' },
  { id: 'scail2', name: 'Scail2 (人物替换/动作迁移)', category: 'video', type: 'local' },
  // 图片生成/编辑
  { id: 'qwen-image', name: 'Qwen-Image 2512/2511', category: 'image', type: 'local' },
  { id: 'flux2', name: 'Flux 2 (图片编辑)', category: 'image', type: 'local' },
  { id: 'anima', name: 'Anima (文生图)', category: 'image', type: 'local' },
  { id: 'boogu', name: 'Boogu (文生图/编辑)', category: 'image', type: 'local' },
  { id: 'z-image', name: 'Z-Image (文生图)', category: 'image', type: 'local' },
  // 数字人
  { id: 'infinitetalk', name: 'InfiniteTalk (数字人对口型)', category: 'digital_human', type: 'local' },
  // 音频
  { id: 'cosyvoice', name: 'CosyVoice (TTS/声音克隆)', category: 'audio', type: 'local' },
])

const builtinModels = ref<any[]>([])
const userModels = ref<any[]>([])
const selectedModelId = ref(props.modelValue || props.defaultModel || 'minimax-h3-local')
const loading = ref(false)

const videoModels = computed(() => builtinModels.value.filter(m => m.category === 'video'))
const imageModels = computed(() => builtinModels.value.filter(m => m.category === 'image'))
const digitalHumanModels = computed(() => builtinModels.value.filter(m => m.category === 'digital_human'))
const audioModels = computed(() => builtinModels.value.filter(m => m.category === 'audio'))

const userOnlyModels = computed(() => {
  const builtinIds = new Set(builtinModels.value.map(m => m.id))
  return userModels.value.filter(m => !builtinIds.has(m.id))
})
const allModels = computed(() => [...builtinModels.value, ...userOnlyModels.value])

const selectedModel = computed(() => {
  return allModels.value.find(m => m.id === selectedModelId.value)
})

const DIGITAL_HUMAN_IDS = ['infinitetalk', 'relayvsr', 'seethrough']

/** 后端注册表 → 下拉项（category 用输出类型 + 少量特例判定） */
function toOption(model: any) {
  const output = model?.capability?.output_type || 'video'
  let category = 'video'
  if (output === 'audio') category = 'audio'
  else if (output === 'image') category = 'image'
  if (DIGITAL_HUMAN_IDS.includes(model.id)) category = 'digital_human'
  return { id: model.id, name: model.name || model.id, category, type: model.type || 'local' }
}

async function loadServerModels() {
  try {
    const response = await apiFetch(`${API_BASE}/models`)
    const data = await response.json()
    const list = data?.models
    if (Array.isArray(list) && list.length > 0) {
      builtinModels.value = list.map(toOption)
      // 选中的模型如果已经不在列表里（比如被下线），回落到第一个可用视频模型
      if (!allModels.value.some(m => m.id === selectedModelId.value)) {
        const first = videoModels.value[0] || builtinModels.value[0]
        if (first) selectedModelId.value = first.id
      }
      return
    }
    builtinModels.value = [...fallbackModels.value]
  } catch (error) {
    console.warn('加载后端模型注册表失败，使用内置列表:', error)
    builtinModels.value = [...fallbackModels.value]
  }
}

async function loadModels() {
  loading.value = true
  await loadServerModels()
  try {
    const response = await apiFetch(`${API_BASE}/model-management/list`)
    const data = await response.json()
    if (data.success) {
      userModels.value = data.data.models || []
      if (userModels.value.length > 0) {
        registerUserModels(userModels.value)
      }
    }
  } catch (error) {
    console.error('加载模型列表失败:', error)
  } finally {
    loading.value = false
  }
}

function handleModelChange() {
  emit('update:modelValue', selectedModelId.value)
  emit('change', selectedModel.value)
}

watch(() => props.modelValue, (newVal) => {
  if (newVal) {
    selectedModelId.value = newVal
  }
})

onMounted(() => {
  loadModels()
})

defineExpose({
  loadModels,
  selectedModel,
})
</script>

<style scoped>
.model-selector {
  display: flex;
  align-items: center;
  gap: 8px;
}

.model-select {
  padding: 8px 12px;
  border: 1px solid #ddd;
  border-radius: 8px;
  font-size: 13px;
  background: white;
  cursor: pointer;
  min-width: 240px;
  transition: border-color 0.2s;
}

.model-select:hover {
  border-color: #8AAE3C;
}

.model-select:focus {
  outline: none;
  border-color: #8AAE3C;
  box-shadow: 0 0 0 3px rgba(138, 174, 60, 0.1);
}

.refresh-btn {
  width: 32px;
  height: 32px;
  border: 1px solid #ddd;
  border-radius: 8px;
  background: white;
  cursor: pointer;
  font-size: 16px;
  display: flex;
  align-items: center;
  justify-content: center;
  transition: all 0.2s;
}

.refresh-btn:hover {
  border-color: #8AAE3C;
  background: #f5f9f0;
  transform: rotate(180deg);
}

:global(.dark-mode .model-select){
  background: #2a2a2a;
  border-color: #444;
  color: #e0e0e0;
}

:global(.dark-mode .model-select:hover){
  border-color: #8AAE3C;
}

:global(.dark-mode .refresh-btn){
  background: #2a2a2a;
  border-color: #444;
  color: #e0e0e0;
}

:global(.dark-mode .refresh-btn:hover){
  border-color: #8AAE3C;
  background: #333;
}
</style>
