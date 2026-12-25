<template>
  <div v-if="visible" class="editor-overlay" @click.self="handleClose">
    <div class="editor-modal">
      <div class="editor-header">
        <h3>{{ title }}</h3>
        <button class="close-btn" @click="handleClose">
          <span v-html="getIconSvg('close', 18)"></span>
        </button>
      </div>
      
      <div class="editor-body">
        <div class="form-group">
          <label>名称</label>
          <input v-model="formData.name" type="text" placeholder="请输入名称" />
        </div>
        
        <div class="form-group">
          <label>描述</label>
          <textarea v-model="formData.description" rows="3" placeholder="请输入描述"></textarea>
        </div>
        
        <div class="form-group" v-if="type === 'scene'">
          <label>时间段</label>
          <select v-model="formData.timeOfDay">
            <option value="早晨">早晨</option>
            <option value="上午">上午</option>
            <option value="中午">中午</option>
            <option value="下午">下午</option>
            <option value="傍晚">傍晚</option>
            <option value="夜晚">夜晚</option>
            <option value="深夜">深夜</option>
          </select>
        </div>
        
        <div class="form-group" v-if="type === 'scene'">
          <label>天气</label>
          <select v-model="formData.weather">
            <option value="晴天">晴天</option>
            <option value="多云">多云</option>
            <option value="阴天">阴天</option>
            <option value="雨天">雨天</option>
            <option value="雪天">雪天</option>
            <option value="雾天">雾天</option>
            <option value="风天">风天</option>
          </select>
        </div>
        
        <div class="form-group" v-if="type === 'scene'">
          <label>地点类型</label>
          <input v-model="formData.locationType" type="text" placeholder="如：室内/室外/城市/乡村" />
        </div>
        
        <div class="form-group" v-if="type === 'prop'">
          <label>道具类型</label>
          <input v-model="formData.propType" type="text" placeholder="如：武器/家具/食物/交通工具" />
        </div>
        
        <div class="form-group">
          <label>概念图URL</label>
          <input v-model="formData.conceptImage" type="text" placeholder="请输入图片URL" />
        </div>
        
        <div class="form-group">
          <label>标签（用逗号分隔）</label>
          <input v-model="formData.tags" type="text" placeholder="如：现代,城市,白天" />
        </div>
      </div>
      
      <div class="editor-footer">
        <button class="btn btn-secondary" @click="handleClose">取消</button>
        <button class="btn btn-primary" @click="handleSave">保存</button>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, watch, computed } from 'vue'
import { getIconSvg } from '../assets/icons'

interface SceneData {
  id: string
  name: string
  description?: string
  conceptImage?: string
  timeOfDay?: string
  weather?: string
  locationType?: string
  tags?: string[]
}

interface PropData {
  id: string
  name: string
  description?: string
  conceptImage?: string
  propType?: string
  tags?: string[]
}

const props = defineProps<{
  visible: boolean
  type: 'scene' | 'prop'
  data: SceneData | PropData | null
}>()

const emit = defineEmits<{
  (e: 'close'): void
  (e: 'save', data: SceneData | PropData): void
}>()

const formData = ref<Record<string, any>>({
  name: '',
  description: '',
  conceptImage: '',
  timeOfDay: '白天',
  weather: '晴天',
  locationType: '',
  propType: '',
  tags: ''
})

const title = computed(() => {
  return props.type === 'scene' ? '编辑场景' : '编辑道具'
})

watch(() => props.visible, (newVal) => {
  if (newVal && props.data) {
    formData.value = {
      name: props.data.name || '',
      description: (props.data as any).description || '',
      conceptImage: (props.data as any).conceptImage || '',
      timeOfDay: (props.data as any).timeOfDay || '白天',
      weather: (props.data as any).weather || '晴天',
      locationType: (props.data as any).locationType || '',
      propType: (props.data as any).propType || '',
      tags: Array.isArray((props.data as any).tags) ? (props.data as any).tags.join(', ') : ''
    }
  }
})

function handleClose() {
  emit('close')
}

function handleSave() {
  const tags = formData.value.tags
    .split(/[,，]/)
    .map((t: string) => t.trim())
    .filter((t: string) => t)
  
  const savedData = {
    ...props.data,
    name: formData.value.name,
    description: formData.value.description,
    conceptImage: formData.value.conceptImage,
    tags
  } as SceneData | PropData
  
  if (props.type === 'scene') {
    (savedData as SceneData).timeOfDay = formData.value.timeOfDay
    (savedData as SceneData).weather = formData.value.weather
    (savedData as SceneData).locationType = formData.value.locationType
  } else {
    (savedData as PropData).propType = formData.value.propType
  }
  
  emit('save', savedData)
}
</script>

<style scoped>
.editor-overlay {
  position: fixed;
  top: 0;
  left: 0;
  right: 0;
  bottom: 0;
  background: rgba(0, 0, 0, 0.5);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 1000;
}

.editor-modal {
  background: var(--card-bg, #fff);
  border-radius: 16px;
  width: 90%;
  max-width: 560px;
  max-height: 85vh;
  display: flex;
  flex-direction: column;
  box-shadow: 0 20px 60px rgba(0, 0, 0, 0.3);
}

.editor-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 20px 24px;
  border-bottom: 1px solid var(--border-color, #eee);
}

.editor-header h3 {
  margin: 0;
  font-size: 18px;
  font-weight: 600;
}

.close-btn {
  background: none;
  border: none;
  cursor: pointer;
  padding: 4px;
  border-radius: 6px;
  display: flex;
  align-items: center;
  justify-content: center;
}

.close-btn:hover {
  background: var(--hover-bg, #f5f5f5);
}

.editor-body {
  padding: 24px;
  overflow-y: auto;
  flex: 1;
}

.form-group {
  margin-bottom: 16px;
}

.form-group label {
  display: block;
  margin-bottom: 6px;
  font-size: 14px;
  font-weight: 500;
  color: var(--text-primary, #333);
}

.form-group input,
.form-group textarea,
.form-group select {
  width: 100%;
  padding: 10px 12px;
  border: 1px solid var(--border-color, #ddd);
  border-radius: 8px;
  font-size: 14px;
  background: var(--input-bg, #fff);
  color: var(--text-primary, #333);
  box-sizing: border-box;
}

.form-group input:focus,
.form-group textarea:focus,
.form-group select:focus {
  outline: none;
  border-color: var(--primary-color, #7A9B7A);
}

.form-group textarea {
  resize: vertical;
  min-height: 80px;
}

.editor-footer {
  display: flex;
  justify-content: flex-end;
  gap: 12px;
  padding: 16px 24px;
  border-top: 1px solid var(--border-color, #eee);
}

.btn {
  padding: 10px 20px;
  border-radius: 8px;
  font-size: 14px;
  font-weight: 500;
  cursor: pointer;
  border: none;
  transition: all 0.2s;
}

.btn-primary {
  background: var(--primary-color, #7A9B7A);
  color: white;
}

.btn-primary:hover {
  opacity: 0.9;
}

.btn-secondary {
  background: var(--hover-bg, #f5f5f5);
  color: var(--text-primary, #333);
}

.btn-secondary:hover {
  background: var(--border-color, #e5e5e5);
}
</style>
