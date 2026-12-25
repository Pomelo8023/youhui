<template>
  <div class="shot-grid-view">
    <!-- 空状态 -->
    <div v-if="shots.length === 0" class="sgv-empty">
      <span v-html="getIcon('film', 48, '#D8E0C8')"></span>
      <p class="sgv-empty-title">暂无分镜</p>
      <p class="sgv-empty-desc">点击上方"添加镜头"按钮创建第一个镜头</p>
    </div>

    <!-- 镜头网格 -->
    <div v-else class="sgv-container">
      <!-- 视图密度切换 -->
      <div class="sgv-density-bar">
        <button class="density-btn" :class="{active: gridMode==='compact'}" @click="gridMode='compact'" title="紧凑列表">紧凑</button>
        <button class="density-btn" :class="{active: gridMode==='storyboard'}" @click="gridMode='storyboard'" title="九宫格故事板">故事板</button>
      </div>
      <!-- 场景分组 -->
      <div v-for="group in sceneGroups" :key="group.name" class="sgv-scene-group">
        <div class="sgv-scene-header">
          <span class="sgv-scene-name">{{ group.name }}</span>
          <span class="sgv-scene-stats">{{ group.completed }}/{{ group.total }} 完成</span>
        </div>

        <div class="sgv-grid" :class="{ 'sgv-grid--storyboard': gridMode==='storyboard' }">
          <div
            v-for="shot in group.shots"
            :key="shot.id"
            class="sgv-cell"
            :class="[
              `sgv-cell--${statusClass(shot.status)}`,
              { 'sgv-cell--active': activeShotId === shot.id },
              { 'sgv-cell--checked': selectedShotIds.includes(shot.id) }
            ]"
            @click="handleCellClick(shot)"
          >
            <!-- 编号 -->
            <span class="sgv-cell-number">{{ String(shot.index + 1).padStart(3, '0') }}</span>

            <!-- 预览图/视频 -->
            <img
              v-if="shot.outputUrl"
              :src="resolveMediaUrl(shot.outputUrl)"
              class="sgv-cell-image"
              loading="lazy"
              decoding="async"
            />
            <div v-else class="sgv-cell-placeholder">
              <span v-html="getIcon('image', 24, '#8A9378')"></span>
            </div>

            <!-- 时长 -->
            <span class="sgv-cell-duration">{{ shot.duration || 5 }}s</span>

            <!-- 标题（非首集时标出集号） -->
            <span class="sgv-cell-title">
              <span v-if="(shot as any).episode > 1" class="sgv-cell-ep">第{{ (shot as any).episode }}集</span>
              {{ shot.title || `镜头 ${shot.index + 1}` }}
            </span>

            <!-- 状态 -->
            <span class="sgv-cell-status" :class="statusClass(shot.status)">
              {{ getStatusText(shot.status) }}
            </span>

            <!-- 进度条 -->
            <div v-if="shot.status === 'generating'" class="sgv-cell-progress">
              <div class="sgv-progress-fill" :style="{ width: (shot.progress || 0) + '%' }"></div>
            </div>

            <!-- 重试按钮 -->
            <button
              v-if="shot.status === 'error' || shot.status === 'failed'"
              class="sgv-retry-btn"
              @click.stop="$emit('retry-shot', shot)"
            >
              <span v-html="getIcon('refresh', 10)"></span> 重试
            </button>

            <!-- 批量选择复选框 -->
            <span v-if="batchMode" class="sgv-checkbox" :class="{ checked: selectedShotIds.includes(shot.id) }">
              <span v-if="selectedShotIds.includes(shot.id)" v-html="getIcon('check', 12, '#fff')"></span>
            </span>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { getIconSvg } from '../assets/icons'
import { resolveMediaUrl } from '../api/http'

const gridMode = ref<'compact'|'storyboard'>('compact')

interface Shot {
  id: string
  index: number
  title?: string
  prompt?: string
  status?: string
  progress?: number
  outputUrl?: string
  outputPath?: string
  duration?: number
  scene?: string
  character?: string
  camera?: string
}

const props = withDefaults(defineProps<{
  shots: Shot[]
  activeShotId?: string
  selectedShotIds?: string[]
  batchMode?: boolean
}>(), {
  selectedShotIds: () => [],
  batchMode: false
})

const emit = defineEmits<{
  (e: 'select-shot', shot: Shot): void
  (e: 'retry-shot', shot: Shot): void
}>()

function getIcon(name: string, size: number = 20, color: string = 'currentColor') {
  return getIconSvg(name, size, color)
}

// 状态词表统一：生成服务用 success/error/cancelled，旧数据里可能是 completed/failed
function statusClass(status?: string) {
  const s = status || 'idle'
  if (s === 'success') return 'completed'
  if (s === 'error') return 'failed'
  return s
}

function getStatusText(status?: string) {
  const map: Record<string, string> = {
    idle: '待生成',
    waiting: '排队中',
    generating: '生成中',
    success: '已完成',
    completed: '已完成',
    error: '失败',
    failed: '失败',
    cancelled: '已取消'
  }
  return map[status || 'idle'] || '待生成'
}

// 按场景分组
const sceneGroups = computed(() => {
  const groups: Record<string, Shot[]> = {}
  
  props.shots.forEach(shot => {
    const scene = shot.scene || '默认场景'
    if (!groups[scene]) {
      groups[scene] = []
    }
    groups[scene].push(shot)
  })
  
  return Object.entries(groups).map(([name, shots]) => ({
    name,
    shots,
    total: shots.length,
    completed: shots.filter(s => s.status === 'success' || s.status === 'completed').length
  }))
})

function handleCellClick(shot: Shot) {
  emit('select-shot', shot)
}
</script>

<style scoped>
.shot-grid-view {
  width: 100%;
  height: 100%;
  overflow-y: auto;
  padding: 16px;
}

.sgv-empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  height: 100%;
  gap: 12px;
  color: var(--color-text-muted, #8A9378);
}

.sgv-empty-title {
  font-size: 16px;
  font-weight: 600;
  color: var(--color-text, #2C3323);
  margin: 0;
}

.sgv-empty-desc {
  font-size: 13px;
  margin: 0;
}

.sgv-container {
  display: flex;
  flex-direction: column;
  gap: 20px;
}

.sgv-scene-group {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.sgv-scene-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding-bottom: 8px;
  border-bottom: 2px solid var(--color-primary, #8AAE3C);
}

.sgv-scene-name {
  font-size: 14px;
  font-weight: 600;
  color: var(--color-text, #2C3323);
}

.sgv-scene-stats {
  font-size: 12px;
  color: var(--color-text-secondary, #5A6348);
  background: var(--color-primary-bg, #F5F8EE);
  padding: 2px 8px;
  border-radius: 10px;
}


.sgv-density-bar { display:flex; gap:6px; margin-bottom:10px; }
.density-btn { padding:4px 12px; font-size:12px; background:transparent; border:1px solid #334155; color:#94a3b8; border-radius:4px; cursor:pointer; }
.density-btn.active { background:#6366f1; color:#fff; border-color:#6366f1; }
.sgv-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(160px, 1fr));
  gap: 12px;
}

.sgv-cell {
  position: relative;
  border: 2px solid var(--color-border, #E0E5D5);
  border-radius: 8px;
  overflow: hidden;
  cursor: pointer;
  transition: all 0.2s ease;
  background: var(--color-bg-card, #fff);
  display: flex;
  flex-direction: column;
}

.sgv-cell:hover {
  border-color: var(--color-primary, #8AAE3C);
  transform: translateY(-2px);
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.1);
}

.sgv-cell--active {
  border-color: var(--color-primary, #8AAE3C);
  box-shadow: 0 0 0 3px rgba(138, 174, 60, 0.2);
}

.sgv-cell--completed {
  border-color: var(--color-success, #5A9E3C);
}

.sgv-cell--failed {
  border-color: var(--color-danger, #C25E1A);
}

.sgv-cell--generating {
  border-color: var(--color-info, #3C7EAE);
}

.sgv-cell-number {
  position: absolute;
  top: 6px;
  left: 6px;
  z-index: 2;
  background: rgba(0, 0, 0, 0.6);
  color: #fff;
  font-size: 11px;
  font-weight: 600;
  padding: 2px 6px;
  border-radius: 4px;
}

.sgv-cell-image {
  width: 100%;
  height: 100px;
  object-fit: cover;
  display: block;
}

.sgv-cell-placeholder {
  width: 100%;
  height: 100px;
  display: flex;
  align-items: center;
  justify-content: center;
  background: var(--color-bg-hover, #F8FAF5);
}

.sgv-cell-duration {
  position: absolute;
  top: 6px;
  right: 6px;
  z-index: 2;
  background: rgba(0, 0, 0, 0.6);
  color: #fff;
  font-size: 10px;
  padding: 2px 4px;
  border-radius: 3px;
}

.sgv-cell-title {
  padding: 8px 8px 4px;
  font-size: 12px;
  font-weight: 500;
  color: var(--color-text, #2C3323);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.sgv-cell-status {
  margin: 0 8px 8px;
  font-size: 10px;
  padding: 2px 6px;
  border-radius: 3px;
  text-align: center;
  background: var(--color-bg-hover, #F8FAF5);
  color: var(--color-text-muted, #8A9378);
}

.sgv-cell-status.generating {
  background: var(--color-info-bg, #E0F0F8);
  color: var(--color-info, #3C7EAE);
}

.sgv-cell-status.completed {
  background: var(--color-success-bg, #E8F5E0);
  color: var(--color-success, #5A9E3C);
}

.sgv-cell-status.failed {
  background: var(--color-danger-bg, #FEF0E0);
  color: var(--color-danger, #C25E1A);
}

.sgv-cell-progress {
  position: absolute;
  bottom: 0;
  left: 0;
  right: 0;
  height: 3px;
  background: var(--color-border, #E0E5D5);
}

.sgv-progress-fill {
  height: 100%;
  background: var(--color-primary, #8AAE3C);
  transition: width 0.3s ease;
}

.sgv-retry-btn {
  position: absolute;
  bottom: 8px;
  left: 50%;
  transform: translateX(-50%);
  display: flex;
  align-items: center;
  gap: 4px;
  padding: 4px 8px;
  font-size: 10px;
  border: none;
  border-radius: 4px;
  background: var(--color-danger, #C25E1A);
  color: #fff;
  cursor: pointer;
  z-index: 3;
}

.sgv-retry-btn:hover {
  background: #A84E15;
}

.sgv-checkbox {
  position: absolute;
  top: 6px;
  left: 50%;
  transform: translateX(-50%);
  width: 18px;
  height: 18px;
  border: 2px solid var(--color-border, #E0E5D5);
  border-radius: 4px;
  background: var(--color-bg-card, #fff);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 3;
}

.sgv-checkbox.checked {
  background: var(--color-primary, #8AAE3C);
  border-color: var(--color-primary, #8AAE3C);
}

/* 暗色模式 */
.dark-mode .sgv-cell {
  background: var(--color-bg-card, #262822);
}

.dark-mode .sgv-cell-placeholder {
  background: var(--color-bg-hover, #2E3028);
}

.sgv-cell-ep {
  display: inline-block;
  margin-right: 4px;
  padding: 0 4px;
  border-radius: 4px;
  font-size: 10px;
  font-weight: 600;
  line-height: 15px;
  vertical-align: 1px;
  color: #6E8B2E;
  background: rgba(138, 174, 60, 0.14);
}
.dark-mode .sgv-cell-ep { color: #C6E08A; background: rgba(138, 174, 60, 0.24); }
.dark-mode .sgv-cell-title {
  color: var(--color-text, #E0E2DC);
}

.dark-mode .sgv-empty-title {
  color: var(--color-text, #E0E2DC);
}
.sgv-grid--storyboard { grid-template-columns: repeat(3, 1fr) !important; gap: 12px !important; }
.sgv-grid--storyboard .sgv-cell { min-height: 180px !important; }
</style>
