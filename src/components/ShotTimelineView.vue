<template>
  <div class="shot-timeline-view">
    <!-- 时间轴头部 -->
    <div class="stv-header">
      <div class="stv-time-ruler">
        <span v-for="tick in timeTicks" :key="tick" class="stv-tick">
          {{ tick }}s
        </span>
      </div>
    </div>

    <!-- 时间轴内容 -->
    <div class="stv-content">
      <!-- 空状态 -->
      <div v-if="shots.length === 0" class="stv-empty">
        <span v-html="getIcon('film', 48, '#D8E0C8')"></span>
        <p>暂无分镜</p>
      </div>

      <!-- 镜头轨道 -->
      <div v-else class="stv-track">
        <div
          v-for="(shot, index) in shots"
          :key="shot.id"
          class="stv-clip"
          :class="[
            `stv-clip--${shot.status || 'idle'}`,
            { 'stv-clip--active': activeShotId === shot.id }
          ]"
          :style="{ width: (shot.duration || 5) * 40 + 'px' }"
          @click="$emit('select-shot', shot)"
        >
          <div class="stv-clip-header">
            <span class="stv-clip-number">{{ index + 1 }}</span>
            <span class="stv-clip-duration">{{ shot.duration || 5 }}s</span>
          </div>
          <div class="stv-clip-thumbnail">
            <img v-if="shot.outputUrl" :src="resolveMediaUrl(shot.outputUrl)" class="stv-clip-image" />
            <span v-else v-html="getIcon('image', 20, '#8A9378')"></span>
          </div>
          <div class="stv-clip-title">{{ shot.title || `镜头 ${index + 1}` }}</div>
          <!-- 进度条 -->
          <div v-if="shot.status === 'generating'" class="stv-clip-progress">
            <div class="stv-progress-fill" :style="{ width: (shot.progress || 0) + '%' }"></div>
          </div>
        </div>

        <!-- 播放头 -->
        <div class="stv-playhead" :style="{ left: playheadPosition + 'px' }">
          <div class="stv-playhead-line"></div>
          <div class="stv-playhead-handle"></div>
        </div>
      </div>
    </div>

    <!-- 底部控制栏 -->
    <div class="stv-controls">
      <button class="stv-control-btn" @click="$emit('play')" title="播放">
        <span v-html="getIcon('play', 16)"></span>
      </button>
      <button class="stv-control-btn" @click="$emit('pause')" title="暂停">
        <span v-html="getIcon('pause', 16)"></span>
      </button>
      <button class="stv-control-btn" @click="$emit('stop')" title="停止">
        <span v-html="getIcon('square', 16)"></span>
      </button>
      <div class="stv-time-display">
        {{ formatTime(currentTime) }} / {{ formatTime(totalDuration) }}
      </div>
      <div class="stv-stats">
        <span>{{ shots.length }} 镜</span>
        <span>{{ totalDuration }}s</span>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { getIconSvg } from '../assets/icons'
import { resolveMediaUrl } from '../api/http'

interface Shot {
  id: string
  index: number
  title?: string
  status?: string
  progress?: number
  outputUrl?: string
  duration?: number
}

const props = defineProps<{
  shots: Shot[]
  activeShotId?: string
}>()

defineEmits<{
  (e: 'select-shot', shot: Shot): void
  (e: 'play'): void
  (e: 'pause'): void
  (e: 'stop'): void
}>()

const currentTime = ref(0)
const playheadPosition = ref(0)

function getIcon(name: string, size: number = 20, color: string = 'currentColor') {
  return getIconSvg(name, size, color)
}

const totalDuration = computed(() => {
  return props.shots.reduce((sum, shot) => sum + (shot.duration || 5), 0)
})

const timeTicks = computed(() => {
  const ticks: number[] = []
  const max = Math.max(totalDuration.value, 10)
  for (let i = 0; i <= max; i += 5) {
    ticks.push(i)
  }
  return ticks
})

function formatTime(seconds: number) {
  const mins = Math.floor(seconds / 60)
  const secs = Math.floor(seconds % 60)
  return `${mins.toString().padStart(2, '0')}:${secs.toString().padStart(2, '0')}`
}
</script>

<style scoped>
.shot-timeline-view {
  display: flex;
  flex-direction: column;
  width: 100%;
  height: 100%;
  background: var(--color-bg, #F1F3EE);
}

.stv-header {
  flex-shrink: 0;
  padding: 8px 16px;
  background: var(--color-bg-card, #fff);
  border-bottom: 1px solid var(--color-border, #E0E5D5);
}

.stv-time-ruler {
  display: flex;
  position: relative;
  height: 24px;
}

.stv-tick {
  position: absolute;
  font-size: 10px;
  color: var(--color-text-muted, #8A9378);
  transform: translateX(-50%);
}

.stv-content {
  flex: 1;
  overflow-x: auto;
  overflow-y: hidden;
  padding: 16px;
}

.stv-empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  height: 100%;
  gap: 12px;
  color: var(--color-text-muted, #8A9378);
}

.stv-track {
  position: relative;
  display: flex;
  gap: 4px;
  min-width: 100%;
  height: 120px;
  padding: 8px 0;
}

.stv-clip {
  position: relative;
  flex-shrink: 0;
  display: flex;
  flex-direction: column;
  border: 2px solid var(--color-border, #E0E5D5);
  border-radius: 6px;
  background: var(--color-bg-card, #fff);
  cursor: pointer;
  transition: all 0.2s ease;
  overflow: hidden;
}

.stv-clip:hover {
  border-color: var(--color-primary, #8AAE3C);
  transform: translateY(-2px);
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.1);
}

.stv-clip--active {
  border-color: var(--color-primary, #8AAE3C);
  box-shadow: 0 0 0 3px rgba(138, 174, 60, 0.2);
}

.stv-clip--completed {
  border-left: 4px solid var(--color-success, #5A9E3C);
}

.stv-clip--failed {
  border-left: 4px solid var(--color-danger, #C25E1A);
}

.stv-clip--generating {
  border-left: 4px solid var(--color-info, #3C7EAE);
}

.stv-clip-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 4px 6px;
  background: var(--color-primary, #8AAE3C);
  color: #fff;
  font-size: 10px;
}

.stv-clip-number {
  font-weight: 600;
}

.stv-clip-thumbnail {
  flex: 1;
  display: flex;
  align-items: center;
  justify-content: center;
  background: var(--color-bg-hover, #F8FAF5);
  min-height: 40px;
}

.stv-clip-image {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.stv-clip-title {
  padding: 4px 6px;
  font-size: 10px;
  color: var(--color-text, #2C3323);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  text-align: center;
}

.stv-clip-progress {
  position: absolute;
  bottom: 0;
  left: 0;
  right: 0;
  height: 3px;
  background: var(--color-border, #E0E5D5);
}

.stv-progress-fill {
  height: 100%;
  background: var(--color-primary, #8AAE3C);
  transition: width 0.3s ease;
}

.stv-playhead {
  position: absolute;
  top: 0;
  bottom: 0;
  width: 2px;
  background: var(--color-danger, #C25E1A);
  z-index: 10;
  pointer-events: none;
}

.stv-playhead-line {
  position: absolute;
  top: 0;
  bottom: 0;
  left: 50%;
  transform: translateX(-50%);
  width: 2px;
  background: var(--color-danger, #C25E1A);
}

.stv-playhead-handle {
  position: absolute;
  top: -4px;
  left: 50%;
  transform: translateX(-50%);
  width: 12px;
  height: 12px;
  background: var(--color-danger, #C25E1A);
  border-radius: 50%;
  border: 2px solid #fff;
}

.stv-controls {
  flex-shrink: 0;
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 16px;
  background: var(--color-bg-card, #fff);
  border-top: 1px solid var(--color-border, #E0E5D5);
}

.stv-control-btn {
  width: 32px;
  height: 32px;
  display: flex;
  align-items: center;
  justify-content: center;
  border: none;
  border-radius: 6px;
  background: var(--color-bg-hover, #F8FAF5);
  color: var(--color-text, #2C3323);
  cursor: pointer;
  transition: all 0.2s ease;
}

.stv-control-btn:hover {
  background: var(--color-primary, #8AAE3C);
  color: #fff;
}

.stv-time-display {
  font-size: 12px;
  font-family: monospace;
  color: var(--color-text, #2C3323);
  padding: 4px 8px;
  background: var(--color-bg-hover, #F8FAF5);
  border-radius: 4px;
}

.stv-stats {
  margin-left: auto;
  display: flex;
  gap: 12px;
  font-size: 12px;
  color: var(--color-text-secondary, #5A6348);
}

/* 暗色模式 */
.dark-mode .stv-clip {
  background: var(--color-bg-card, #262822);
}

.dark-mode .stv-clip-thumbnail {
  background: var(--color-bg-hover, #2E3028);
}

.dark-mode .stv-clip-title {
  color: var(--color-text, #E0E2DC);
}
</style>
