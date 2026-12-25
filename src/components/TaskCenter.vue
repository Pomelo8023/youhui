<!--
  生成任务中心
  统一收口所有生成任务：进度、状态、取消、重试、清理。
  之前进度散落在各页面自己的定时器里，这里做单一入口。
-->
<template>
  <Teleport to="body">
    <Transition name="tc-fade">
      <div v-if="open" class="tc-overlay" @click.self="close">
        <aside class="tc-drawer" role="dialog" aria-label="任务中心">
          <header class="tc-header">
            <div class="tc-title-group">
              <h3 class="tc-title">任务中心</h3>
              <span class="tc-summary">{{ summaryText }}</span>
            </div>
            <div class="tc-header-actions">
              <button
                v-if="finishedCount > 0"
                class="tc-ghost-btn"
                @click="clearFinished"
                title="清空已完成任务"
              >
                清空已完成
              </button>
              <button class="tc-icon-btn" @click="close" title="关闭">×</button>
            </div>
          </header>

          <div class="tc-filters">
            <button
              v-for="f in filters"
              :key="f.key"
              class="tc-filter"
              :class="{ active: filter === f.key }"
              @click="filter = f.key"
            >
              {{ f.label }}
              <span v-if="countOf(f.key) > 0" class="tc-filter-count">{{ countOf(f.key) }}</span>
            </button>
          </div>

          <div class="tc-list">
            <div v-if="visibleTasks.length === 0" class="tc-empty">
              <p class="tc-empty-title">{{ emptyTitle }}</p>
              <p class="tc-empty-desc">{{ emptyDesc }}</p>
            </div>

            <article v-for="task in visibleTasks" :key="task.taskId" class="tc-item">
              <div class="tc-item-top">
                <span class="tc-item-name" :title="taskName(task)">{{ taskName(task) }}</span>
                <span class="tc-status" :class="task.status">{{ statusText(task.status) }}</span>
              </div>

              <div v-if="isRunning(task)" class="tc-progress">
                <div class="tc-progress-track">
                  <div class="tc-progress-fill" :style="{ width: progressOf(task) + '%' }"></div>
                </div>
                <span class="tc-progress-text">{{ progressOf(task) }}%</span>
              </div>

              <p v-if="task.error" class="tc-error" :title="task.error">{{ task.error }}</p>

              <div class="tc-item-foot">
                <span class="tc-meta">
                  {{ task.modelId }}<template v-if="task.retryCount > 0"> · 重试 {{ task.retryCount }} 次</template>
                </span>
                <span class="tc-meta">{{ timeAgo(task.updatedAt) }}</span>
                <div class="tc-actions">
                  <button v-if="isRunning(task)" class="tc-action danger" @click="cancelTask(task.taskId)">
                    取消
                  </button>
                  <button v-if="task.status === 'error'" class="tc-action" @click="retryTask(task.taskId)">
                    重试
                  </button>
                  <button v-if="!isRunning(task)" class="tc-action ghost" @click="removeTask(task.taskId)">
                    移除
                  </button>
                </div>
              </div>
            </article>
          </div>
        </aside>
      </div>
    </Transition>
  </Teleport>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { getGenerationService, type GenerationTask } from '../services/generationService'
import type { GenerationStatus } from '../types'
import { toast } from '../lib/toast'

const props = defineProps<{ open: boolean }>()
const emit = defineEmits<{ (e: 'update:open', value: boolean): void }>()

const generationService = getGenerationService()
const filter = ref<'all' | 'running' | 'error' | 'done'>('all')

const filters = [
  { key: 'all', label: '全部' },
  { key: 'running', label: '进行中' },
  { key: 'error', label: '失败' },
  { key: 'done', label: '已完成' },
] as const

const tasks = computed<GenerationTask[]>(() => generationService.allTasks.value)

/** 按更新时间倒序，最新任务在最上面 */
const sortedTasks = computed(() =>
  [...tasks.value].sort((a, b) => (b.updatedAt || b.createdAt) - (a.updatedAt || a.createdAt))
)

const isRunning = (t: GenerationTask) => t.status === 'waiting' || t.status === 'generating'

const runningCount = computed(() => tasks.value.filter(isRunning).length)
const finishedCount = computed(() => tasks.value.filter(t => t.status === 'success').length)

const summaryText = computed(() => {
  if (!tasks.value.length) return '暂无任务'
  return runningCount.value > 0 ? `${runningCount.value} 个进行中` : '当前空闲'
})

const visibleTasks = computed(() => {
  switch (filter.value) {
    case 'running':
      return sortedTasks.value.filter(isRunning)
    case 'error':
      return sortedTasks.value.filter(t => t.status === 'error')
    case 'done':
      return sortedTasks.value.filter(t => t.status === 'success')
    default:
      return sortedTasks.value
  }
})

function countOf(key: 'all' | 'running' | 'error' | 'done'): number {
  switch (key) {
    case 'running':
      return runningCount.value
    case 'error':
      return tasks.value.filter(t => t.status === 'error').length
    case 'done':
      return finishedCount.value
    default:
      return tasks.value.length
  }
}

const emptyTitle = computed(() => {
  switch (filter.value) {
    case 'running':
      return '没有正在跑的任务'
    case 'error':
      return '没有失败的任务'
    case 'done':
      return '还没有完成的任务'
    default:
      return '暂无生成任务'
  }
})

const emptyDesc = computed(() =>
  filter.value === 'all' ? '在短剧或漫剧工作区点生成，任务会自动出现在这里' : '换个筛选看看其他任务'
)

function progressOf(task: GenerationTask): number {
  const value = Number(task.progress || 0)
  if (!Number.isFinite(value)) return 0
  return Math.max(0, Math.min(100, Math.round(value)))
}

function statusText(status: GenerationStatus): string {
  const map: Record<GenerationStatus, string> = {
    idle: '待提交',
    waiting: '排队中',
    generating: '生成中',
    success: '已完成',
    error: '失败',
    cancelled: '已取消',
  }
  return map[status] || status
}

function taskName(task: GenerationTask): string {
  const prompt = (task.params as { prompt?: string } | undefined)?.prompt
  if (prompt) return prompt
  return task.taskId
}

function timeAgo(timestamp: number): string {
  if (!timestamp) return ''
  const diff = Date.now() - timestamp
  if (diff < 60_000) return '刚刚'
  if (diff < 3_600_000) return `${Math.floor(diff / 60_000)} 分钟前`
  if (diff < 86_400_000) return `${Math.floor(diff / 3_600_000)} 小时前`
  return `${Math.floor(diff / 86_400_000)} 天前`
}

async function cancelTask(taskId: string) {
  const ok = await generationService.cancel(taskId)
  if (ok) toast.success('已取消任务')
  else toast.warning('取消失败', '任务可能已经结束')
}

async function retryTask(taskId: string) {
  try {
    await generationService.retry(taskId)
    toast.success('已重新提交')
  } catch (e) {
    toast.error('重试失败', (e as Error).message)
  }
}

function removeTask(taskId: string) {
  generationService.removeTask(taskId)
}

function clearFinished() {
  const done = tasks.value.filter(t => t.status === 'success')
  done.forEach(t => generationService.removeTask(t.taskId))
  toast.success(`已清理 ${done.length} 个已完成任务`)
}

function close() {
  emit('update:open', false)
}

defineExpose({ runningCount })
void props
</script>

<style scoped>
.tc-overlay {
  position: fixed;
  inset: 0;
  background: rgba(20, 24, 18, 0.42);
  z-index: 3000;
  display: flex;
  justify-content: flex-end;
}

.tc-drawer {
  width: 400px;
  max-width: 92vw;
  height: 100%;
  background: var(--color-bg-card, #fff);
  display: flex;
  flex-direction: column;
  box-shadow: -8px 0 32px rgba(20, 24, 18, 0.18);
}

.tc-header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  padding: 18px 20px 12px;
  border-bottom: 1px solid var(--color-border, #e8ede0);
}

.tc-title {
  margin: 0;
  font-size: 16px;
  font-weight: 700;
  color: var(--color-text, #2c3323);
}

.tc-summary {
  font-size: 11px;
  color: var(--color-text-muted, #6e7a6a);
}

.tc-header-actions {
  display: flex;
  align-items: center;
  gap: 6px;
}

.tc-ghost-btn {
  padding: 5px 10px;
  border: 1px solid var(--color-border, #e8ede0);
  background: transparent;
  border-radius: 8px;
  font-size: 11px;
  color: var(--color-text-secondary, #55604f);
  cursor: pointer;
}

.tc-ghost-btn:hover {
  border-color: var(--color-primary, #8aae3c);
  color: var(--color-primary-dark, #6b8a2e);
}

.tc-icon-btn {
  width: 28px;
  height: 28px;
  border: none;
  background: transparent;
  border-radius: 8px;
  font-size: 18px;
  line-height: 1;
  color: var(--color-text-muted, #6e7a6a);
  cursor: pointer;
}

.tc-icon-btn:hover {
  background: var(--color-bg-hover, #f5f3ee);
  color: var(--color-text, #2c3323);
}

.tc-filters {
  display: flex;
  gap: 6px;
  padding: 10px 16px;
  border-bottom: 1px solid var(--color-border-light, #edf0e5);
}

.tc-filter {
  display: flex;
  align-items: center;
  gap: 5px;
  padding: 5px 10px;
  border: none;
  background: transparent;
  border-radius: 8px;
  font-size: 12px;
  color: var(--color-text-secondary, #55604f);
  cursor: pointer;
}

.tc-filter:hover {
  background: var(--color-bg-hover, #f5f3ee);
}

.tc-filter.active {
  background: var(--color-primary-bg, #f0f5e6);
  color: var(--color-primary-dark, #6b8a2e);
  font-weight: 600;
}

.tc-filter-count {
  font-size: 10px;
  padding: 0 5px;
  border-radius: 999px;
  background: var(--color-bg-active, #edebe5);
}

.tc-list {
  flex: 1;
  overflow-y: auto;
  padding: 12px 16px 20px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.tc-empty {
  padding: 60px 12px;
  text-align: center;
}

.tc-empty-title {
  margin: 0 0 6px;
  font-size: 14px;
  font-weight: 600;
  color: var(--color-text-secondary, #55604f);
}

.tc-empty-desc {
  margin: 0;
  font-size: 12px;
  color: var(--color-text-muted, #6e7a6a);
  line-height: 1.6;
}

.tc-item {
  padding: 12px;
  border: 1px solid var(--color-border, #e8ede0);
  border-radius: 10px;
  background: var(--color-bg-card, #fff);
}

.tc-item-top {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 8px;
}

.tc-item-name {
  flex: 1;
  min-width: 0;
  font-size: 13px;
  line-height: 1.5;
  color: var(--color-text, #2c3323);
  overflow: hidden;
  text-overflow: ellipsis;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
}

.tc-status {
  flex-shrink: 0;
  font-size: 10px;
  font-weight: 600;
  padding: 2px 8px;
  border-radius: 999px;
}

.tc-status.waiting { background: #fef3c7; color: #92400e; }
.tc-status.generating { background: #dbeafe; color: #1e40af; }
.tc-status.success { background: #dcf5e3; color: #1f6b3a; }
.tc-status.error { background: #fde2e1; color: #9b1c1c; }
.tc-status.cancelled { background: #e5e7eb; color: #4b5563; }
.tc-status.idle { background: #eef0ea; color: #55604f; }

.tc-progress {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-top: 8px;
}

.tc-progress-track {
  flex: 1;
  height: 6px;
  border-radius: 3px;
  background: var(--color-bg-active, #edebe5);
  overflow: hidden;
}

.tc-progress-fill {
  height: 100%;
  border-radius: 3px;
  background: linear-gradient(90deg, #8aae3c 0%, #6b8a2e 100%);
  transition: width 0.3s ease;
}

.tc-progress-text {
  font-size: 10px;
  color: var(--color-text-muted, #6e7a6a);
  min-width: 30px;
  text-align: right;
}

.tc-error {
  margin: 8px 0 0;
  font-size: 11px;
  color: #c25e1a;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.tc-item-foot {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-top: 10px;
}

.tc-meta {
  font-size: 10px;
  color: var(--color-text-muted, #6e7a6a);
}

.tc-actions {
  margin-left: auto;
  display: flex;
  gap: 6px;
}

.tc-action {
  padding: 4px 10px;
  border: 1px solid var(--color-border, #e8ede0);
  background: transparent;
  border-radius: 6px;
  font-size: 11px;
  color: var(--color-text-secondary, #55604f);
  cursor: pointer;
}

.tc-action:hover {
  border-color: var(--color-primary, #8aae3c);
  color: var(--color-primary-dark, #6b8a2e);
}

.tc-action.danger {
  color: #c25e1a;
  border-color: #f0d5c4;
}

.tc-action.danger:hover {
  background: #fdf3ed;
}

.tc-fade-enter-active,
.tc-fade-leave-active {
  transition: opacity 0.18s ease;
}

.tc-fade-enter-from,
.tc-fade-leave-to {
  opacity: 0;
}/* 深色模式：因为会 Teleport 到 body，用 html.dark-mode 兜底 */
:global(html.dark-mode .tc-drawer){
  background: #22271c;
  box-shadow: -8px 0 32px rgba(0, 0, 0, 0.5);
}

:global(html.dark-mode .tc-title){ color: #e8ede0; }

:global(html.dark-mode .tc-summary),
:global(html.dark-mode .tc-meta),
:global(html.dark-mode .tc-progress-text),
:global(html.dark-mode .tc-empty-desc){ color: #8e9a80; }

:global(html.dark-mode .tc-header),
:global(html.dark-mode .tc-filters){ border-color: #333a28; }

:global(html.dark-mode .tc-item){
  background: #252a1e;
  border-color: #333a28;
}

:global(html.dark-mode .tc-item-name){ color: #e8ede0; }

:global(html.dark-mode .tc-filter){ color: #a9b39a; }

:global(html.dark-mode .tc-filter:hover){ background: #2e3425; }

:global(html.dark-mode .tc-filter.active){ background: rgba(138, 174, 60, 0.16); color: #b8d86c; }

:global(html.dark-mode .tc-filter-count){ background: #2e3425; color: #a9b39a; }

:global(html.dark-mode .tc-progress-track){ background: #2e3425; }

:global(html.dark-mode .tc-empty-title){ color: #b5bfa5; }

:global(html.dark-mode .tc-action){ color: #a9b39a; border-color: #3d4530; }

:global(html.dark-mode .tc-action:hover){ border-color: #8aae3c; color: #b8d86c; }

:global(html.dark-mode .tc-action.danger){ color: #f0ab7e; border-color: #5c3d28; }

:global(html.dark-mode .tc-action.danger:hover){ background: #3a2a22; }

:global(html.dark-mode .tc-status.waiting){ background: rgba(255, 152, 0, 0.18); color: #f0ab7e; }

:global(html.dark-mode .tc-status.generating){ background: rgba(60, 126, 174, 0.2); color: #7fb6db; }

:global(html.dark-mode .tc-status.success){ background: rgba(122, 174, 60, 0.18); color: #9bd07a; }

:global(html.dark-mode .tc-status.error){ background: rgba(198, 40, 40, 0.2); color: #f5836a; }

:global(html.dark-mode .tc-status.cancelled),
:global(html.dark-mode .tc-status.idle){ background: #2e3425; color: #a9b39a; }

:global(html.dark-mode .tc-icon-btn){ color: #8e9a80; }

:global(html.dark-mode .tc-icon-btn:hover){ background: #2e3425; color: #e8ede0; }

:global(html.dark-mode .tc-ghost-btn){ color: #a9b39a; border-color: #3d4530; }
</style>
