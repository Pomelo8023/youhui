<template>
  <div class="preview-workspace">
    <!-- 主预览区 -->
    <div class="pw-main">
      <div class="pw-video-container">
        <video
          v-if="currentVideo"
          ref="videoRef"
          :src="currentVideo"
          class="pw-video"
          controls
          autoplay
          loop
          playsinline
        ></video>
        <div v-else class="pw-placeholder">
          <span v-html="getIcon('play', 64, '#D8E0C8')"></span>
          <p>选择一个镜头预览视频</p>
        </div>
      </div>
      
      <!-- 播放控制栏 -->
      <div class="pw-controls" v-if="currentVideo">
        <button class="pw-control-btn" @click="playPrevious">
          <span v-html="getIcon('chevron-left', 16)"></span>
        </button>
        <button class="pw-control-btn pw-control-btn--primary" @click="togglePlay">
          <span v-html="getIcon(isPlaying ? 'pause' : 'play', 20)"></span>
        </button>
        <button class="pw-control-btn" @click="playNext">
          <span v-html="getIcon('chevron-right', 16)"></span>
        </button>
        <div class="pw-time">
          <span>{{ formatTime(currentTime) }}</span>
          <span class="pw-time-separator">/</span>
          <span>{{ formatTime(duration) }}</span>
        </div>
        <div class="pw-progress">
          <input type="range" :value="progress" @input="seek" class="pw-progress-input" />
        </div>
        <button class="pw-control-btn" @click="toggleMute">
          <span v-html="getIcon(isMuted ? 'volume-off' : 'volume', 16)"></span>
        </button>
        <button class="pw-control-btn" @click="toggleFullscreen">
          <span v-html="getIcon('maximize', 16)"></span>
        </button>
      </div>
    </div>

    <!-- 侧边栏：镜头列表 -->
    <div class="pw-sidebar">
      <div class="pw-sidebar-header">
        <span class="pw-sidebar-title">镜头列表</span>
        <span class="pw-sidebar-count">{{ shots.length }} 镜</span>
      </div>
      <div class="pw-shot-list">
        <div
          v-for="(shot, index) in shots"
          :key="shot.id"
          class="pw-shot-item"
          :class="{ 'pw-shot-item--active': activeShotId === shot.id }"
          @click="selectShot(shot, index)"
        >
          <div class="pw-shot-thumbnail">
            <img v-if="shot.outputUrl" :src="resolveMediaUrl(shot.outputUrl)" class="pw-shot-image" />
            <div v-else class="pw-shot-placeholder">
              <span v-html="getIcon('image', 16, '#8A9378')"></span>
            </div>
            <span class="pw-shot-number">{{ index + 1 }}</span>
          </div>
          <div class="pw-shot-info">
            <span class="pw-shot-title">{{ shot.title || `镜头 ${index + 1}` }}</span>
            <span class="pw-shot-status" :class="shot.status || 'idle'">
              {{ getStatusText(shot.status) }}
            </span>
          </div>
          <span class="pw-shot-duration">{{ shot.duration || 5 }}s</span>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, watch, onMounted, onUnmounted } from 'vue'
import { getIconSvg } from '../assets/icons'
import { resolveMediaUrl } from '../api/http'

interface Shot {
  id: string
  title?: string
  status?: string
  outputUrl?: string
  outputPath?: string
  duration?: number
}

const props = defineProps<{
  shots: Shot[]
  activeShotId?: string
}>()

const emit = defineEmits<{
  (e: 'select-shot', shot: Shot): void
}>()

const videoRef = ref<HTMLVideoElement | null>(null)
const isPlaying = ref(false)
const isMuted = ref(false)
const currentTime = ref(0)
const duration = ref(0)
const currentIndex = ref(0)

const currentVideo = computed(() => {
  const shot = props.shots.find(s => s.id === props.activeShotId)
  // 后端产物是 /generate/file?... 相对接口地址，开发态要补成绝对地址
  return resolveMediaUrl(shot?.outputUrl || '') || shot?.outputPath
})

const progress = computed(() => {
  return duration.value > 0 ? (currentTime.value / duration.value) * 100 : 0
})

function getIcon(name: string, size: number = 20, color: string = 'currentColor') {
  return getIconSvg(name, size, color)
}

function getStatusText(status?: string) {
  const map: Record<string, string> = {
    idle: '待生成',
    waiting: '排队中',
    generating: '生成中',
    completed: '已完成',
    failed: '失败'
  }
  return map[status || 'idle'] || '待生成'
}

function selectShot(shot: Shot, index: number) {
  currentIndex.value = index
  emit('select-shot', shot)
}

function togglePlay() {
  if (videoRef.value) {
    if (isPlaying.value) {
      videoRef.value.pause()
    } else {
      videoRef.value.play()
    }
  }
}

function playPrevious() {
  if (currentIndex.value > 0) {
    const prevShot = props.shots[currentIndex.value - 1]
    selectShot(prevShot, currentIndex.value - 1)
  }
}

function playNext() {
  if (currentIndex.value < props.shots.length - 1) {
    const nextShot = props.shots[currentIndex.value + 1]
    selectShot(nextShot, currentIndex.value + 1)
  }
}

function seek(event: Event) {
  const target = event.target as HTMLInputElement
  const time = (parseFloat(target.value) / 100) * duration.value
  if (videoRef.value) {
    videoRef.value.currentTime = time
  }
}

function toggleMute() {
  if (videoRef.value) {
    videoRef.value.muted = !videoRef.value.muted
    isMuted.value = videoRef.value.muted
  }
}

function toggleFullscreen() {
  if (videoRef.value) {
    if (document.fullscreenElement) {
      document.exitFullscreen()
    } else {
      videoRef.value.requestFullscreen()
    }
  }
}

function formatTime(seconds: number) {
  const mins = Math.floor(seconds / 60)
  const secs = Math.floor(seconds % 60)
  return `${mins.toString().padStart(2, '0')}:${secs.toString().padStart(2, '0')}`
}

function updateTime() {
  if (videoRef.value) {
    currentTime.value = videoRef.value.currentTime
    duration.value = videoRef.value.duration || 0
  }
}

function handlePlay() {
  isPlaying.value = true
}

function handlePause() {
  isPlaying.value = false
}

onMounted(() => {
  if (videoRef.value) {
    videoRef.value.addEventListener('timeupdate', updateTime)
    videoRef.value.addEventListener('play', handlePlay)
    videoRef.value.addEventListener('pause', handlePause)
  }
})

onUnmounted(() => {
  if (videoRef.value) {
    videoRef.value.removeEventListener('timeupdate', updateTime)
    videoRef.value.removeEventListener('play', handlePlay)
    videoRef.value.removeEventListener('pause', handlePause)
  }
})

watch(() => props.activeShotId, (newId) => {
  const index = props.shots.findIndex(s => s.id === newId)
  if (index !== -1) {
    currentIndex.value = index
  }
})
</script>

<style scoped>
.preview-workspace {
  display: flex;
  width: 100%;
  height: 100%;
  background: var(--color-bg, #F1F3EE);
}

.pw-main {
  flex: 1;
  display: flex;
  flex-direction: column;
  min-width: 0;
}

.pw-video-container {
  flex: 1;
  display: flex;
  align-items: center;
  justify-content: center;
  background: #000;
  position: relative;
}

.pw-video {
  max-width: 100%;
  max-height: 100%;
  object-fit: contain;
}

.pw-placeholder {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 16px;
  color: var(--color-text-secondary, #666);
}

.pw-placeholder p {
  margin: 0;
  font-size: 14px;
}

.pw-controls {
  flex-shrink: 0;
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 12px 16px;
  background: var(--color-bg-card, #fff);
  border-top: 1px solid var(--color-border, #E0E5D5);
}

.pw-control-btn {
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

.pw-control-btn:hover {
  background: var(--color-primary, #8AAE3C);
  color: #fff;
}

.pw-control-btn--primary {
  width: 40px;
  height: 40px;
  background: var(--color-primary, #8AAE3C);
  color: #fff;
}

.pw-control-btn--primary:hover {
  background: var(--color-primary-dark, #6B8A2E);
}

.pw-time {
  display: flex;
  align-items: center;
  gap: 4px;
  font-size: 12px;
  font-family: monospace;
  color: var(--color-text, #2C3323);
  min-width: 100px;
}

.pw-time-separator {
  color: var(--color-text-muted, #8A9378);
}

.pw-progress {
  flex: 1;
}

.pw-progress-input {
  width: 100%;
  height: 4px;
  -webkit-appearance: none;
  appearance: none;
  background: var(--color-border, #E0E5D5);
  border-radius: 2px;
  outline: none;
  cursor: pointer;
}

.pw-progress-input::-webkit-slider-thumb {
  -webkit-appearance: none;
  appearance: none;
  width: 12px;
  height: 12px;
  background: var(--color-primary, #8AAE3C);
  border-radius: 50%;
  cursor: pointer;
}

.pw-sidebar {
  width: 280px;
  display: flex;
  flex-direction: column;
  background: var(--color-bg-card, #fff);
  border-left: 1px solid var(--color-border, #E0E5D5);
  flex-shrink: 0;
}

.pw-sidebar-header {
  flex-shrink: 0;
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 12px 16px;
  border-bottom: 1px solid var(--color-border, #E0E5D5);
}

.pw-sidebar-title {
  font-size: 14px;
  font-weight: 600;
  color: var(--color-text, #2C3323);
}

.pw-sidebar-count {
  font-size: 12px;
  color: var(--color-text-muted, #8A9378);
}

.pw-shot-list {
  flex: 1;
  overflow-y: auto;
  padding: 8px;
}

.pw-shot-item {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 8px;
  border-radius: 6px;
  cursor: pointer;
  transition: all 0.2s ease;
  margin-bottom: 4px;
}

.pw-shot-item:hover {
  background: var(--color-bg-hover, #F8FAF5);
}

.pw-shot-item--active {
  background: var(--color-primary-bg, #F5F8EE);
  border: 1px solid var(--color-primary, #8AAE3C);
}

.pw-shot-thumbnail {
  position: relative;
  width: 60px;
  height: 40px;
  border-radius: 4px;
  overflow: hidden;
  flex-shrink: 0;
}

.pw-shot-image {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.pw-shot-placeholder {
  width: 100%;
  height: 100%;
  display: flex;
  align-items: center;
  justify-content: center;
  background: var(--color-bg-hover, #F8FAF5);
}

.pw-shot-number {
  position: absolute;
  top: 2px;
  left: 2px;
  background: rgba(0, 0, 0, 0.6);
  color: #fff;
  font-size: 9px;
  padding: 1px 4px;
  border-radius: 2px;
}

.pw-shot-info {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.pw-shot-title {
  font-size: 12px;
  font-weight: 500;
  color: var(--color-text, #2C3323);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.pw-shot-status {
  font-size: 10px;
  color: var(--color-text-muted, #8A9378);
}

.pw-shot-status.completed {
  color: var(--color-success, #5A9E3C);
}

.pw-shot-status.failed {
  color: var(--color-danger, #C25E1A);
}

.pw-shot-duration {
  font-size: 11px;
  color: var(--color-text-muted, #8A9378);
  flex-shrink: 0;
}
</style>
