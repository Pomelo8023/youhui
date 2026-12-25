<template>
  <div class="batch-operation-bar" v-if="visible">
    <div class="bob-info">
      <span class="bob-count">已选择 {{ selectedCount }} 个镜头</span>
      <button class="bob-clear" @click="$emit('clear-selection')">
        <span v-html="getIcon('x', 12)"></span> 取消选择
      </button>
    </div>
    <div class="bob-actions">
      <button class="bob-btn" @click="$emit('batch-generate')">
        <span v-html="getIcon('play', 14)"></span> 批量生成
      </button>
      <button class="bob-btn" @click="$emit('batch-duplicate')">
        <span v-html="getIcon('copy', 14)"></span> 批量复制
      </button>
      <button class="bob-btn" @click="$emit('batch-export')">
        <span v-html="getIcon('download', 14)"></span> 批量导出
      </button>
      <button class="bob-btn bob-btn--danger" @click="$emit('batch-delete')">
        <span v-html="getIcon('trash', 14)"></span> 批量删除
      </button>
    </div>
  </div>
</template>

<script setup lang="ts">
import { getIconSvg } from '../assets/icons'

defineProps<{
  visible: boolean
  selectedCount: number
}>()

defineEmits<{
  (e: 'clear-selection'): void
  (e: 'batch-generate'): void
  (e: 'batch-duplicate'): void
  (e: 'batch-export'): void
  (e: 'batch-delete'): void
}>()

function getIcon(name: string, size: number = 20, color: string = 'currentColor') {
  return getIconSvg(name, size, color)
}
</script>

<style scoped>
.batch-operation-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 10px 16px;
  background: linear-gradient(135deg, var(--color-primary, #8AAE3C) 0%, var(--color-primary-dark, #6B8A2E) 100%);
  color: #fff;
  border-radius: 8px;
  margin-bottom: 12px;
  box-shadow: 0 2px 8px rgba(138, 174, 60, 0.3);
}

.bob-info {
  display: flex;
  align-items: center;
  gap: 12px;
}

.bob-count {
  font-size: 14px;
  font-weight: 600;
}

.bob-clear {
  display: flex;
  align-items: center;
  gap: 4px;
  padding: 4px 8px;
  font-size: 12px;
  border: 1px solid rgba(255, 255, 255, 0.3);
  border-radius: 4px;
  background: transparent;
  color: #fff;
  cursor: pointer;
  transition: all 0.2s ease;
}

.bob-clear:hover {
  background: rgba(255, 255, 255, 0.2);
}

.bob-actions {
  display: flex;
  gap: 8px;
}

.bob-btn {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 6px 12px;
  font-size: 12px;
  font-weight: 500;
  border: none;
  border-radius: 6px;
  background: rgba(255, 255, 255, 0.2);
  color: #fff;
  cursor: pointer;
  transition: all 0.2s ease;
}

.bob-btn:hover {
  background: rgba(255, 255, 255, 0.3);
  transform: translateY(-1px);
}

.bob-btn--danger {
  background: rgba(194, 94, 26, 0.8);
}

.bob-btn--danger:hover {
  background: rgba(194, 94, 26, 1);
}
</style>
