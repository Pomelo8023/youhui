<template>
  <div class="m-page">
    <div class="m-page-toolbar">
      <div>
        <div class="m-page-title">生成任务</div>
        <div class="m-hint">实时查看生成进度、结果预览与失败原因</div>
      </div>
      <button class="m-btn sm" :disabled="syncing" @click="refresh">
        <MobileIcon name="refresh" :size="14" />{{ syncing ? '同步中…' : '刷新' }}
      </button>
    </div>

    <div class="m-card m-stats-card">
      <div class="m-stat-grid">
        <div class="m-stat-tile">
          <div class="m-stat-label">待处理</div>
          <div class="m-stat-value">{{ counts.pending }}</div>
        </div>
        <div class="m-stat-tile is-run">
          <div class="m-stat-label">生成中</div>
          <div class="m-stat-value">{{ counts.running }}</div>
        </div>
        <div class="m-stat-tile is-ok">
          <div class="m-stat-label">已完成</div>
          <div class="m-stat-value">{{ counts.success }}</div>
        </div>
        <div class="m-stat-tile is-err">
          <div class="m-stat-label">失败</div>
          <div class="m-stat-value">{{ counts.error }}</div>
        </div>
      </div>
    </div>

    <div v-if="!allTasks.length && !activeShots.length" class="m-empty m-empty-card">
      <div class="m-empty-ico"><MobileIcon name="clock" :size="24" /></div>
      <div class="m-empty-title">还没有生成任务</div>
      <div class="m-empty-desc">去创作页生成镜头，进度和成片都会自动同步到这里。</div>
      <RouterLink to="/m/create" class="m-btn sm soft"><MobileIcon name="sparkles" :size="14" />去创作</RouterLink>
    </div>

    <template v-else>
      <!-- 未提交草稿 -->
      <template v-if="draftTasks.length">
        <div class="m-section-title">待提交草稿 <span>{{ draftTasks.length }} 条</span></div>
        <article v-for="t in draftTasks" :key="t.taskId" class="m-card m-task-card">
          <div class="m-task-head">
            <div class="m-task-ico"><MobileIcon name="edit" :size="18" /></div>
            <div class="m-grow">
              <div class="m-task-title m-ellipsis2">{{ taskTitle(t) }}</div>
              <div class="m-meta-line" style="margin-top:3px">
                <span>{{ taskTypeLabel(t) }}</span>
                <i class="m-dot" />
                <span>{{ formatTime(t.createdAt) }}</span>
              </div>
            </div>
            <span class="m-badge">待提交</span>
          </div>
          <div class="m-task-actions">
            <button class="m-btn sm danger" @click="removeTask(t)"><MobileIcon name="trash" :size="14" />删除草稿</button>
          </div>
        </article>
      </template>

      <!-- 进行中 -->
      <template v-if="activeTasks.length">
        <div class="m-section-title">进行中的队列 <span>{{ activeTasks.length }} 条</span></div>
        <article v-for="t in activeTasks" :key="t.taskId" class="m-card m-task-card">
          <div class="m-task-head">
            <div class="m-task-ico" :class="taskClass(t.status)">
              <MobileIcon :name="taskIcon(t)" :size="18" />
            </div>
            <div class="m-grow">
              <div class="m-task-title m-ellipsis2">{{ taskTitle(t) }}</div>
              <div class="m-meta-line" style="margin-top:3px">
                <span>{{ taskTypeLabel(t) }}</span>
                <i class="m-dot" />
                <span>{{ formatTime(t.createdAt) }}</span>
              </div>
            </div>
            <span class="m-badge" :class="taskClass(t.status)">{{ taskLabel(t.status) }}</span>
          </div>
          <div class="m-progress" style="margin-top:10px">
            <i :style="{ width: Math.max(0, Math.min(100, Math.round(t.progress || 0))) + '%' }" />
          </div>
          <div class="m-meta-line" style="margin-top:6px;justify-content:space-between">
            <span>{{ Math.round(t.progress || 0) }}%</span>
            <span class="m-muted m-ellipsis">{{ t.message || (t.status === 'waiting' ? '排队中…' : '正在生成…') }}</span>
          </div>
          <div v-if="t.error" class="m-error-text">{{ t.error }}</div>
        </article>
      </template>

      <!-- 失败 -->
      <template v-if="failedTasks.length">
        <div class="m-section-title">失败 / 已取消 <span>{{ failedTasks.length }} 条</span></div>
        <article v-for="t in failedTasks" :key="t.taskId" class="m-card m-task-card">
          <div class="m-task-head">
            <div class="m-task-ico err"><MobileIcon :name="taskIcon(t)" :size="18" /></div>
            <div class="m-grow">
              <div class="m-task-title m-ellipsis2">{{ taskTitle(t) }}</div>
              <div class="m-meta-line" style="margin-top:3px">
                <span>{{ taskTypeLabel(t) }}</span>
                <i class="m-dot" />
                <span>{{ formatTime(t.createdAt) }}</span>
              </div>
            </div>
            <span class="m-badge err">{{ taskLabel(t.status) }}</span>
          </div>
          <div v-if="t.error || t.message" class="m-error-text">{{ t.error || t.message }}</div>
          <div class="m-task-actions">
            <button class="m-btn sm primary" :disabled="retryingId === t.taskId" @click="retryTask(t)">
              <MobileIcon name="refresh" :size="14" />{{ retryingId === t.taskId ? '提交中…' : '重试' }}
            </button>
            <button class="m-btn sm danger" @click="removeTask(t)"><MobileIcon name="trash" :size="14" />删除</button>
          </div>
        </article>
      </template>

      <!-- 已完成（手机端直接预览 + 下载成片） -->
      <template v-if="doneTasks.length">
        <div class="m-section-title">
          <span>已完成 <span class="m-count-inline">{{ counts.success }} 条<template v-if="counts.success > doneTasks.length">（显示最近 {{ doneTasks.length }} 条）</template></span></span>
          <button class="m-link-btn" @click="clearDoneTasks">清空已完成</button>
        </div>
        <article v-for="t in doneTasks" :key="t.taskId" class="m-card m-task-card">
          <div class="m-task-head">
            <div class="m-task-ico ok">
              <MobileIcon :name="taskIcon(t)" :size="18" />
            </div>
            <div class="m-grow">
              <div class="m-task-title m-ellipsis2">{{ taskTitle(t) }}</div>
              <div class="m-meta-line" style="margin-top:3px">
                <span>{{ taskTypeLabel(t) }}</span>
                <i class="m-dot" />
                <span>{{ formatTime(t.createdAt) }}</span>
              </div>
            </div>
            <span class="m-badge ok">已完成</span>
          </div>

          <template v-if="taskResultUrl(t)">
            <video
              v-if="isVideoTask(t)"
              :src="resolveMediaUrl(taskResultUrl(t))"
              class="m-video"
              controls
              playsinline
              preload="metadata"
              style="margin-top:10px"
            />
            <img
              v-else
              :src="resolveMediaUrl(taskResultUrl(t))"
              alt="生成结果"
              style="width:100%;border-radius:12px;margin-top:10px;display:block"
            />
            <div class="m-task-actions">
              <button class="m-btn sm primary" @click="downloadUrl(taskResultUrl(t), downloadName(t))">
                <MobileIcon name="download" :size="14" />下载到手机
              </button>
              <button class="m-btn sm" @click="removeTask(t)"><MobileIcon name="trash" :size="14" />移除记录</button>
            </div>
          </template>
          <div v-else class="m-muted" style="margin-top:8px">任务已完成，但未返回可预览的媒体地址。</div>
        </article>
      </template>

      <!-- 项目里尚未关联到任务的进行中 / 失败镜头 -->
      <div v-if="activeShots.length" class="m-card">
        <div class="m-card-head">
          <div class="m-h2" style="margin-bottom:0">项目内进行中 / 失败镜头</div>
          <span class="m-count-tag">{{ activeShots.length }} 个</span>
        </div>
        <div class="m-task-list">
          <div v-for="s in activeShots" :key="s.id" class="m-list-item m-row">
            <div class="m-grow">
              <div class="m-task-title">{{ (s.index ?? 0) + 1 }}. {{ s.title || '镜头' }}</div>
              <div class="m-muted" style="margin-top:2px">第 {{ s.episode || 1 }} 集 · {{ s.error || (s.status === 'generating' ? `生成中 ${Math.round(s.progress || 0)}%` : '待处理') }}</div>
            </div>
            <span class="m-badge" :class="taskClass(s.status)">{{ taskLabel(s.status) }}</span>
          </div>
        </div>
      </div>
    </template>

    <div v-if="toastMsg" class="m-toast">{{ toastMsg }}</div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { getGenerationService } from '../services/generationService'
import { useShortDramaStore } from '../stores/shortDrama'
import { downloadMediaToDevice } from '../lib/mobile-sync'
import { reconcileTasksToShots, saveMobileProjectSnapshot } from '../lib/mobile-project-sync'
import { resolveMediaUrl } from '../api/http'
import { mediaKindFromUrl } from '../lib/media-url'
import { apiFetch } from '../lib/api-base'
import MobileIcon from './MobileIcon.vue'
import { mobileConfirm } from './useMobileDialog'

const service = getGenerationService()
const store = useShortDramaStore()
const tick = ref(0)
const syncing = ref(false)
const toastMsg = ref('')
const retryingId = ref('')
let timer: any = null
let syncTimer: any = null
let toastTimer: any = null
let didInitialSync = false

function showToast(msg: string) {
  toastMsg.value = msg
  if (toastTimer) clearTimeout(toastTimer)
  toastTimer = setTimeout(() => { toastMsg.value = '' }, 2000)
}

const allTasks = computed(() => {
  void tick.value
  try {
    const map = (service as any).tasksRef?.value as Map<string, any>
    return Array.from(map?.values?.() || []).sort((a, b) => Number(b.createdAt || 0) - Number(a.createdAt || 0))
  } catch {
    return []
  }
})

const isActiveStatus = (s: string) => s === 'generating' || s === 'waiting' || s === 'pending'
const draftTasks = computed(() => allTasks.value.filter((t) => t.status === 'idle'))
const activeTasks = computed(() => allTasks.value.filter((t) => isActiveStatus(t.status)))
const failedTasks = computed(() => allTasks.value.filter((t) => t.status === 'error' || t.status === 'failed' || t.status === 'cancelled').slice(0, 20))
const doneTasks = computed(() => allTasks.value.filter((t) => t.status === 'success').slice(0, 30))

// 没有任何任务记录的镜头才单独列出来，避免和任务列表重复
const activeShots = computed(() =>
  store.shots.filter((s: any) => {
    if (!(s.status === 'generating' || s.status === 'waiting' || s.status === 'error')) return false
    if (!s.taskId) return true
    return !allTasks.value.some((t: any) => t.taskId === s.taskId || t.jobId === s.taskId)
  })
)

// 统计全部以后端同步回来的任务为准，避免只读 store.shots 出现「正在跑却显示生成中 0」
const counts = computed(() => ({
  pending: allTasks.value.filter((t) => t.status === 'idle' || t.status === 'waiting' || t.status === 'pending').length,
  running: allTasks.value.filter((t) => t.status === 'generating').length,
  success: allTasks.value.filter((t) => t.status === 'success').length,
  error: allTasks.value.filter((t) => t.status === 'error' || t.status === 'failed' || t.status === 'cancelled').length,
}))

function taskLabel(s: string) {
  return ({ idle: '待生成', waiting: '排队中', generating: '生成中', success: '已完成', error: '失败', failed: '失败', cancelled: '已取消', pending: '排队中' } as any)[s || 'idle'] || s || '未知'
}
function taskClass(s: string) {
  return s === 'success' ? 'ok' : s === 'error' || s === 'failed' || s === 'cancelled' ? 'err' : (s === 'generating' || s === 'waiting' || s === 'pending') ? 'run' : ''
}
function taskTitle(t: any): string {
  const p = t.params || {}
  const prompt = p.prompt || p.text || p.positive_prompt || t.prompt
  return t.title || t.shotTitle || (typeof prompt === 'string' && prompt.trim() ? prompt.trim().slice(0, 48) : '') || t.name || '生成任务'
}
function taskIcon(t: any): string {
  const type = t.type || ''
  if (type === 'audio' || type === 'tts') return 'music'
  if (type === 'image') return 'image'
  return 'film'
}
function taskTypeLabel(t: any): string {
  const type = t.type || ''
  const mapped = ({ video: '视频生成', image: '图片生成', audio: '音频生成', tts: '配音', compose: '视频合成' } as any)[type]
  if (mapped) return mapped
  const modelId = String(t.modelId || t.model_id || '').toLowerCase()
  if (modelId.includes('image') || modelId.includes('flux') || modelId.includes('seedream')) return '图片生成'
  if (modelId.includes('audio') || modelId.includes('tts') || modelId.includes('music')) return '音频生成'
  return '视频生成'
}
function taskResultUrl(t: any): string {
  return t.resultUrl || t.url || t.outputUrl || t.result?.url || t.result?.videoUrl || t.result?.outputUrl || ''
}
function isVideoTask(t: any): boolean {
  const type = String(t.type || '').toLowerCase()
  const resultType = String(t.result?.type || t.outputType || '').toLowerCase()
  if (type === 'image' || resultType === 'image') return false
  if (type === 'audio' || type === 'tts') return false
  const kind = mediaKindFromUrl(taskResultUrl(t))
  if (kind) return kind === 'video'
  if (resultType === 'video') return true
  return true
}
function downloadName(t: any): string {
  const url = taskResultUrl(t)
  try {
    const fn = new URL(url, 'http://local').searchParams.get('filename')
    if (fn && /\.[a-z0-9]{2,5}$/i.test(fn)) return fn
  } catch { /* ignore */ }
  const fromUrl = url.split('?')[0].split('/').pop()
  if (fromUrl && /\.[a-z0-9]{2,5}$/i.test(fromUrl)) return fromUrl
  return `${taskTitle(t).slice(0, 24) || '柚绘成片'}${isVideoTask(t) ? '.mp4' : '.png'}`
}
function formatTime(ts: any): string {
  if (!ts) return '-'
  const n = Number(ts)
  let ms = Number.isFinite(n) && n > 0 ? (n > 1e12 ? n : n * 1000) : Date.parse(String(ts))
  if (!Number.isFinite(ms)) ms = Date.now()
  return new Date(ms).toLocaleString('zh-CN', { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' })
}
async function downloadUrl(url: string, name: string) {
  showToast('正在准备下载…')
  const ok = await downloadMediaToDevice(url, name || '任务结果')
  showToast(ok ? '已开始下载，请查看手机下载目录' : '下载失败，请检查网络')
}

async function syncTasks(manual = false) {
  if (syncing.value) return
  syncing.value = true
  try {
    if (!didInitialSync) {
      await service.ensureSynced()
      didInitialSync = true
    }
    await service.syncFromServer()
    const changed = reconcileTasksToShots(store, service.tasksRef.value, (_c, terminal) => {
      if (terminal) void saveMobileProjectSnapshot()
    })
    if (changed) tick.value++
    if (manual) showToast('已同步最新任务')
  } catch {
    if (manual) showToast('同步失败，请稍后重试')
  } finally {
    syncing.value = false
  }
}
function refresh() { void syncTasks(true) }

async function retryTask(t: any) {
  if (retryingId.value) return
  retryingId.value = t.taskId
  try {
    await service.retry(t.taskId)
    tick.value++
    showToast('已重新提交任务')
    void syncTasks(false)
  } catch (e: any) {
    showToast(e?.message || '重试失败，请回到创作页重新生成')
  } finally {
    retryingId.value = ''
  }
}

async function deleteServerTask(jobId: string): Promise<boolean> {
  if (!jobId) return true
  try {
    const res = await apiFetch(`/tasks/${encodeURIComponent(jobId)}`, { method: 'DELETE', silent: true })
    return res.ok || res.status === 404
  } catch {
    return false
  }
}

async function removeTask(t: any) {
  if (t?.jobId) {
    const ok = await deleteServerTask(String(t.jobId))
    if (!ok) {
      showToast('删除失败，请检查与电脑端的连接后重试')
      return
    }
  }
  service.removeTask(t.taskId)
  tick.value++
  showToast('已删除任务记录')
}

async function clearDoneTasks() {
  const total = counts.value.success
  if (!total) return
  const ok = await mobileConfirm(`清空 ${total} 条已完成任务记录？视频文件仍保留在电脑端。`, {
    title: '清空已完成',
    confirmText: '清空',
    danger: true,
  })
  if (!ok) return
  try {
    const res = await apiFetch('/tasks/clear-completed', { method: 'POST', silent: true })
    if (!res.ok) throw new Error('clear failed')
  } catch {
    showToast('清空失败，请检查与电脑端的连接后重试')
    return
  }
  const ids = allTasks.value.filter((t) => t.status === 'success').map((t) => t.taskId)
  ids.forEach((id) => service.removeTask(id))
  tick.value++
  showToast('已清空已完成记录')
}

onMounted(() => {
  timer = setInterval(() => { tick.value++ }, 1500)
  // 任务页自己定时与后端对齐，手机上停留时也能看到电脑端新任务和实时进度
  syncTimer = setInterval(() => { void syncTasks(false) }, 5000)
  void syncTasks(false)
})
onUnmounted(() => {
  if (timer) clearInterval(timer)
  if (syncTimer) clearInterval(syncTimer)
  if (toastTimer) clearTimeout(toastTimer)
})
</script>