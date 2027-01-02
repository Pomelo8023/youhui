<template>
  <div class="shot-node" :class="[statusClass, { 'is-selected': selected, 'is-empty': !shot }]">
    <Handle id="in" type="target" :position="Position.Left" class="canvas-handle" />
    <Handle id="out" type="source" :position="Position.Right" class="canvas-handle" />

    <div class="node-accent" />

    <template v-if="shot">
      <header class="node-head">
        <span class="node-index">镜 {{ localIndex + 1 }}</span>
        <span class="node-status" :class="statusClass">
          <i class="status-dot" />
          {{ statusText }}
        </span>
        <span class="node-duration">{{ shot.duration || 5 }}s</span>
      </header>

      <div class="node-preview">
        <img v-if="thumb" :src="thumb" alt="" draggable="false" @error="thumbFailed = true" v-show="!thumbFailed" />
        <video
          v-else-if="videoUrl"
          :src="videoUrl"
          muted
          preload="metadata"
          playsinline
          draggable="false"
        />
        <div v-else class="preview-placeholder">
          <span v-html="getIconSvg('image', 30)" />
          <em>待生成画面</em>
        </div>
        <span v-if="shot.shotSize && shot.shotSize !== '未指定'" class="preview-badge">{{ shot.shotSize }}</span>
        <span v-if="shot.status === 'generating'" class="preview-progress">{{ Math.round(shot.progress || 0) }}%</span>
        <span v-if="videoUrl" class="preview-video-badge">▶ 成片</span>
      </div>

      <div class="node-body">
        <h4>{{ shot.title || `镜头 ${localIndex + 1}` }}</h4>
        <p>{{ excerpt }}</p>
      </div>

      <footer class="node-foot">
        <span class="foot-chip">{{ shot.mode || 'T2VA' }}</span>
        <span v-if="characterCount > 0" class="foot-chip">角色 {{ characterCount }}</span>
        <span v-if="shot.scene && shot.scene !== '未指定'" class="foot-chip foot-scene">{{ shot.scene }}</span>
        <span class="node-open">双击编辑</span>
      </footer>

      <div v-if="shot.status === 'generating'" class="node-progress">
        <span :style="{ width: `${Math.min(100, Math.max(0, shot.progress || 0))}%` }" />
      </div>
    </template>

    <div v-else class="node-missing">
      <span v-html="getIconSvg('alert', 26)" />
      <strong>分镜已不存在</strong>
      <p>它可能已在项目里被删除，刷新画布即可清理。</p>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { Handle, Position } from '@xyflow/vue'
import { useShortDramaStore } from '../../stores/shortDrama'
import { getIconSvg } from '../../assets/icons'
import { resolveMediaUrl } from '../../api/http'

const props = defineProps<{
  id: string
  data?: any
  selected?: boolean
}>()

const shortDramaStore = useShortDramaStore()
const thumbFailed = ref(false)

const shot = computed(() => {
  const shotId = props.data?.shotId
  if (!shotId) return null
  return shortDramaStore.shots.find((item) => item.id === shotId) || null
})

const localIndex = computed(() => {
  if (!shot.value) return -1
  return shortDramaStore.episodeShots.findIndex((item) => item.id === shot.value?.id)
})

const thumb = computed(() => {
  const s = shot.value
  if (!s) return ''
  const raw = s.stillUrl || s.thumbnail || s.firstFrame || ''
  return raw ? resolveMediaUrl(String(raw)) : ''
})

const videoUrl = computed(() => {
  const s = shot.value
  if (!s) return ''
  const raw = s.outputUrl || s.outputPath || s.video_path || ''
  return raw ? resolveMediaUrl(String(raw)) : ''
})

const excerpt = computed(() => {
  const s = shot.value
  if (!s) return ''
  const text = (s.prompt || s.action || s.dialogue || '').trim()
  if (!text) return '暂无画面描述，双击节点补全提示词'
  return text.length > 56 ? `${text.slice(0, 56)}…` : text
})

const characterCount = computed(() => shot.value?.characterIds?.length || 0)

const statusClass = computed(() => {
  const status = shot.value?.status || 'idle'
  return `status-${status}`
})

const statusText = computed(() => {
  const map: Record<string, string> = {
    idle: '待生成',
    waiting: '排队中',
    generating: '生成中',
    success: '已完成',
    error: '失败',
    cancelled: '已取消',
  }
  return map[shot.value?.status || 'idle'] || '待生成'
})

watch(
  thumb,
  () => {
    thumbFailed.value = false
  },
)
</script>

<style scoped>
.shot-node {
  position: relative;
  width: 100%;
  height: 100%;
  display: flex;
  flex-direction: column;
  overflow: hidden;
  border-radius: 14px;
  border: 1px solid rgba(138, 174, 60, 0.18);
  background: var(--color-bg-card, #fffefc);
  color: var(--color-text, #2d332d);
  box-shadow: 0 4px 18px rgba(45, 51, 45, 0.07);
  transition: border-color 0.18s ease, box-shadow 0.18s ease, transform 0.18s ease;
  cursor: pointer;
  user-select: none;
}

.shot-node:hover {
  border-color: rgba(138, 174, 60, 0.5);
  box-shadow: 0 10px 28px rgba(45, 51, 45, 0.12);
}

.shot-node.is-selected {
  border-color: var(--color-primary, #8aae3c);
  box-shadow: 0 0 0 3px rgba(138, 174, 60, 0.16), 0 12px 30px rgba(45, 51, 45, 0.14);
}

.node-accent {
  height: 3px;
  flex-shrink: 0;
  background: linear-gradient(90deg, #a8c46a, #e8925a);
  opacity: 0.85;
}

.status-success .node-accent {
  background: linear-gradient(90deg, #8aae3c, #5a9e3c);
}

.status-error .node-accent {
  background: linear-gradient(90deg, #e8925a, #c25e1a);
}

.status-generating .node-accent,
.status-waiting .node-accent {
  background: linear-gradient(90deg, #e8b84a, #e8925a);
}

.node-head {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 12px 8px;
  flex-shrink: 0;
}

.node-index {
  display: inline-flex;
  align-items: center;
  height: 22px;
  padding: 0 8px;
  border-radius: 999px;
  background: var(--color-primary-bg, #f0f5e6);
  color: var(--color-primary-dark, #6b8a2e);
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0.02em;
}

.node-status {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  font-size: 11px;
  color: var(--color-text-muted, #6b7668);
}

.status-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: #b9b9ac;
}

.status-success .status-dot { background: #5a9e3c; }
.status-error .status-dot { background: #d9534f; }
.status-generating .status-dot,
.status-waiting .status-dot { background: #e8a838; }

.node-duration {
  margin-left: auto;
  font-size: 11px;
  font-weight: 600;
  color: var(--color-text-secondary, #5a635a);
  font-variant-numeric: tabular-nums;
}

.node-preview {
  position: relative;
  margin: 0 12px;
  height: 128px;
  flex-shrink: 0;
  border-radius: 9px;
  overflow: hidden;
  background: linear-gradient(135deg, #f2f6ea 0%, #ece8dc 100%);
  display: flex;
  align-items: center;
  justify-content: center;
}

.node-preview img,
.node-preview video {
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
}

.preview-placeholder {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 6px;
  color: rgba(107, 138, 46, 0.55);
}

.preview-placeholder em {
  font-style: normal;
  font-size: 11px;
  color: var(--color-text-muted, #6b7668);
}

.preview-badge {
  position: absolute;
  left: 8px;
  top: 8px;
  padding: 3px 7px;
  border-radius: 5px;
  background: rgba(35, 38, 32, 0.62);
  color: #fff;
  font-size: 10px;
  font-weight: 600;
  backdrop-filter: blur(4px);
}

.preview-progress {
  position: absolute;
  right: 8px;
  bottom: 8px;
  padding: 3px 7px;
  border-radius: 5px;
  background: rgba(232, 146, 90, 0.92);
  color: #fff;
  font-size: 10px;
  font-weight: 700;
}

.preview-video-badge {
  position: absolute;
  left: 8px;
  bottom: 8px;
  padding: 3px 7px;
  border-radius: 5px;
  background: rgba(90, 158, 60, 0.92);
  color: #fff;
  font-size: 10px;
  font-weight: 700;
  backdrop-filter: blur(4px);
}

.node-body {
  padding: 10px 12px 6px;
  min-height: 0;
  flex: 1;
}

.node-body h4 {
  margin: 0 0 5px;
  font-size: 13px;
  font-weight: 700;
  line-height: 1.35;
  color: var(--color-text, #2d332d);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.node-body p {
  margin: 0;
  font-size: 11px;
  line-height: 1.55;
  color: var(--color-text-secondary, #5a635a);
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

.node-foot {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 7px 12px 10px;
  flex-shrink: 0;
  min-width: 0;
}

.foot-chip {
  padding: 2px 6px;
  border-radius: 5px;
  background: var(--color-bg-hover, #f5f3ee);
  color: var(--color-text-muted, #6b7668);
  font-size: 10px;
  line-height: 1.5;
  white-space: nowrap;
}

.foot-scene {
  max-width: 86px;
  overflow: hidden;
  text-overflow: ellipsis;
}

.node-open {
  margin-left: auto;
  font-size: 10px;
  color: var(--color-primary, #8aae3c);
  white-space: nowrap;
  opacity: 0;
  transition: opacity 0.15s ease;
}

.shot-node:hover .node-open,
.shot-node.is-selected .node-open {
  opacity: 1;
}

.node-progress {
  position: absolute;
  left: 0;
  right: 0;
  bottom: 0;
  height: 3px;
  background: rgba(232, 146, 90, 0.15);
}

.node-progress span {
  display: block;
  height: 100%;
  background: linear-gradient(90deg, #e8b84a, #e8925a);
  transition: width 0.3s ease;
}

.node-missing {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  height: 100%;
  gap: 6px;
  color: var(--color-text-muted, #6b7668);
  text-align: center;
  padding: 16px;
}

.node-missing strong {
  font-size: 13px;
  color: var(--color-text, #2d332d);
}

.node-missing p {
  margin: 0;
  font-size: 11px;
  line-height: 1.5;
}

.canvas-handle {
  width: 9px !important;
  height: 9px !important;
  background: var(--color-primary, #8aae3c) !important;
  border: 2px solid var(--color-bg-card, #fffefc) !important;
  box-shadow: 0 0 0 1px rgba(138, 174, 60, 0.4);
  opacity: 0.9;
}

.canvas-handle:hover {
  opacity: 1;
}

.dark-mode .node-preview {
  background: linear-gradient(135deg, #2b3024 0%, #262820 100%);
}

.dark-mode .preview-badge {
  background: rgba(0, 0, 0, 0.6);
}
</style>
