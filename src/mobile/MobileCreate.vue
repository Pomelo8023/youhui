<template>
  <div class="m-create m-page">
    <!-- 顶部项目栏 -->
    <div v-if="!noProject" class="m-card m-project-card">
      <div class="m-row m-between" style="align-items:flex-end">
        <div class="m-grow">
          <label class="m-eyebrow">当前项目</label>
          <input class="m-input m-title-input" :value="store.project.title" :disabled="loadFailed" @input="renameProject($event)" placeholder="短剧名称" />
        </div>
        <button class="m-btn sm soft" @click="createNewProject" :disabled="loading || loadFailed || creatingProject"><MobileIcon name="plus" :size="15" />新建</button>
      </div>
      <div class="m-project-foot">
        <div class="m-project-stats">
          <span>{{ store.shots.length }} 镜 · 第 {{ store.currentEpisode }}/{{ store.episodeCount }} 集</span>
          <i class="m-dot" />
          <span class="m-save-state">{{ saveStatus }}</span>
        </div>
        <button class="m-btn sm" @click="loadFailed ? initProject() : saveProjectNow(false)" :disabled="saving || loading">{{ loadFailed ? '重新载入' : '保存' }}</button>
      </div>
    </div>

    <div v-if="loading" class="m-empty"><span class="m-spinner" />正在载入项目...</div>

    <div v-else-if="loadFailed" class="m-empty m-empty-card">
      <div class="m-empty-ico"><MobileIcon name="alert" :size="24" /></div>
      <div class="m-empty-title">项目载入失败</div>
      <div class="m-empty-desc">已暂停保存，避免覆盖或新建重复项目。请检查与电脑端的连接后重试。</div>
      <div class="m-action-row" style="justify-content:center">
        <button class="m-btn sm primary" @click="initProject"><MobileIcon name="refresh" :size="14" />重新载入</button>
        <button class="m-btn sm" @click="router.push('/m/projects')"><MobileIcon name="folder" :size="14" />返回项目列表</button>
      </div>
    </div>

    <div v-else-if="noProject" class="m-empty m-empty-card">
      <div class="m-empty-ico"><MobileIcon name="film" :size="24" /></div>
      <div class="m-empty-title">还没有短剧项目</div>
      <div class="m-empty-desc">新建一个项目开始写剧本、拆分镜和生成视频，也可以先在电脑端创建后同步过来。</div>
      <button class="m-btn primary" @click="createNewProject" :disabled="creatingProject">
        <span v-if="creatingProject" class="m-spinner" /><MobileIcon v-else name="plus" :size="16" />{{ creatingProject ? '正在创建...' : '新建短剧项目' }}
      </button>
    </div>

    <template v-else>
      <div class="m-seg-sticky">
        <div class="m-seg" role="tablist" aria-label="创作步骤">
          <button :class="{ active: tab === 'script' }" role="tab" :aria-selected="tab === 'script'" @click="tab = 'script'"><MobileIcon name="edit" :size="15" />剧本</button>
          <button :class="{ active: tab === 'shots' }" role="tab" :aria-selected="tab === 'shots'" @click="tab = 'shots'"><MobileIcon name="film" :size="15" />分镜<span class="m-seg-count">{{ episodeShots.length }}</span></button>
          <button :class="{ active: tab === 'compose' }" role="tab" :aria-selected="tab === 'compose'" @click="tab = 'compose'"><MobileIcon name="play" :size="15" />成片</button>
        </div>
      </div>

      <!-- 剧本 -->
      <div v-if="tab === 'script'" class="m-stack">
        <div class="m-chip-row" style="margin-bottom:0">
          <button v-for="ep in store.project.episodes || []" :key="ep.index" class="m-chip" :class="{ active: store.currentEpisode === ep.index }" @click="switchEpisode(ep.index)">第 {{ ep.index }} 集</button>
          <button class="m-chip m-chip-add" @click="addEpisode"><MobileIcon name="plus" :size="14" />加一集</button>
        </div>

        <div class="m-card">
          <div class="m-card-head">
            <div>
              <div class="m-h2">本集梗概</div>
              <div class="m-hint">会作为下一集的前情提要</div>
            </div>
          </div>
          <textarea class="m-textarea" rows="2" :value="store.currentEpisodeSummary" @input="onSummaryInput" placeholder="这一集讲了什么，会作为下一集的前情提要..." />
        </div>

        <div class="m-card">
          <div class="m-card-head">
            <div>
              <div class="m-h2">剧本正文<span class="m-h2-sub">第 {{ store.currentEpisode }} 集</span></div>
              <div class="m-hint">支持【场景】标题与「角色：台词」格式</div>
            </div>
            <span class="m-text-count">{{ scriptDraft.length }} 字</span>
          </div>
          <textarea class="m-textarea m-script-area" rows="12" v-model="scriptDraft" placeholder="把剧本粘贴到这里，支持【场景】标题和「角色：台词」格式..." />
          <div class="m-action-row m-mt10">
            <button class="m-btn primary" style="flex:1" @click="splitScriptLocal" :disabled="splitting"><MobileIcon name="scissors" :size="16" />智能拆分分镜</button>
            <button class="m-btn soft" style="flex:1" @click="splitScriptAI" :disabled="splitting"><MobileIcon name="sparkles" :size="16" />{{ splitting ? '拆分中...' : 'AI 智能分镜' }}</button>
          </div>
          <div class="m-footnote">拆分会替换当前集的镜头，其他集不受影响。</div>
        </div>

        <div class="m-card">
          <div class="m-card-head">
            <div class="m-h2" style="margin-bottom:0">画面风格</div>
            <span class="m-count-tag">全剧统一</span>
          </div>
          <textarea class="m-textarea" rows="2" v-model="stylePrompt" placeholder="全剧统一风格，例如：电影感、冷色调、雨夜霓虹..." />
        </div>
      </div>

      <!-- 分镜 -->
      <div v-if="tab === 'shots'">
        <div class="m-chip-row">
          <button v-for="ep in store.project.episodes || []" :key="ep.index" class="m-chip" :class="{ active: store.currentEpisode === ep.index }" @click="switchEpisode(ep.index)">第 {{ ep.index }} 集</button>
        </div>

        <div class="m-toolbar">
          <button class="m-btn primary" @click="quickAddShot"><MobileIcon name="plus" :size="16" />新增镜头</button>
          <button class="m-btn soft" @click="generateAllShots" :disabled="gen.isGenerating.value || batchBusy"><MobileIcon name="sparkles" :size="16" />{{ generatingAll ? '提交中...' : gen.isGenerating.value ? '生成中...' : '生成未完成' }}</button>
          <button v-if="episodeShots.length" class="m-btn m-toolbar-batch" :class="{ 'is-on': selectMode }" :aria-pressed="selectMode" :disabled="batchBusy" @click="toggleSelectMode">
            <MobileIcon name="check" :size="15" />{{ selectMode ? '完成' : '批量' }}
          </button>
        </div>

        <div v-if="selectMode && episodeShots.length" class="m-batch-bar">
          <div class="m-batch-head">
            <span class="m-batch-count">已选 <b>{{ selectedCount }}</b> / {{ episodeShots.length }} 个镜头</span>
            <button class="m-batch-all" @click="toggleSelectAllEpisode">{{ allEpisodeSelected ? '取消全选' : '全选本集' }}</button>
          </div>
          <div class="m-batch-actions">
            <button class="m-btn sm primary" :disabled="!selectedCount || batchBusy || gen.isGenerating.value" @click="batchGenerateSelected">
              <MobileIcon name="sparkles" :size="14" />{{ batchBusy ? '提交中...' : '生成所选' }}
            </button>
            <button class="m-btn sm danger" :disabled="!selectedCount || batchBusy" @click="batchDeleteSelected">
              <MobileIcon name="trash" :size="14" />删除所选
            </button>
          </div>
        </div>

        <div v-if="!episodeShots.length" class="m-empty m-empty-card">
          <div class="m-empty-ico"><MobileIcon name="film" :size="24" /></div>
          <div class="m-empty-title">这一集还没有镜头</div>
          <div class="m-empty-desc">先去「剧本」智能拆分，或点上方「新增镜头」开始。</div>
          <button class="m-btn sm soft" @click="tab = 'script'"><MobileIcon name="edit" :size="14" />去拆剧本</button>
        </div>

        <article
          v-for="item in episodeShots"
          :key="item.shot.id"
          class="m-card m-shot-card"
          :class="{ 'is-selected': selectMode && isShotSelected(item.shot.id) }"
          @click="selectMode ? toggleShotSelected(item.shot.id) : undefined"
        >
          <div class="m-shot-top">
            <div class="m-shot-thumb" @click.stop="selectMode ? toggleShotSelected(item.shot.id) : openEditor(item.shot.index)">
              <span class="m-shot-num">{{ item.shot.index + 1 }}</span>
              <span v-if="selectMode" class="m-shot-check" :class="{ on: isShotSelected(item.shot.id) }">
                <MobileIcon v-if="isShotSelected(item.shot.id)" name="check" :size="13" :stroke-width="2.6" />
              </span>
              <template v-if="shotThumb(item.shot)">
                <video v-if="isVideoShot(item.shot)" :src="shotThumb(item.shot)" muted playsinline preload="metadata" />
                <img v-else :src="shotThumb(item.shot)" alt="镜头缩略图" />
              </template>
              <span v-else class="m-thumb-placeholder"><MobileIcon name="image" :size="18" />无预览</span>
            </div>
            <div class="m-grow" @click.stop="selectMode ? toggleShotSelected(item.shot.id) : openEditor(item.shot.index)">
              <div class="m-row m-between m-shot-head">
                <div class="m-shot-title m-ellipsis2">{{ item.shot.title || `镜头 ${item.shot.index + 1}` }}</div>
                <span class="m-badge" :class="statusClass(item.shot.status)">{{ statusText(item.shot.status) }}</span>
              </div>
              <div class="m-muted m-ellipsis2 m-shot-prompt">{{ item.shot.prompt || '（未填写画面描述）' }}</div>
              <div v-if="item.shot.error" class="m-error-text" style="margin-top:6px">生成失败：{{ item.shot.error }}</div>
              <div v-if="item.shot.status === 'generating'" class="m-progress" style="margin-top:6px"><i :style="{ width: (item.shot.progress || 0) + '%' }" /></div>
              <div v-if="item.shot.status === 'generating' && shotMessage(item.shot)" class="m-hint" style="margin-top:4px">{{ shotMessage(item.shot) }}<template v-if="item.shot.progress"> · {{ Math.round(item.shot.progress) }}%</template></div>
            </div>
          </div>
          <div v-if="!selectMode" class="m-shot-actions">
            <button class="m-btn sm soft" @click="openEditor(item.shot.index)"><MobileIcon name="edit" :size="14" />编辑</button>
            <button class="m-btn sm primary" @click="generateOne(item.shot.index)" :disabled="gen.isGenerating.value || item.shot.status === 'generating'"><MobileIcon name="sparkles" :size="14" />{{ item.shot.status === 'success' ? '重生成' : '生成' }}</button>
            <button v-if="shotDownloadUrl(item.shot)" class="m-btn sm" @click="downloadShot(item.shot)"><MobileIcon name="download" :size="14" />下载</button>
            <button class="m-btn sm danger" @click="removeShot(item.shot.index)"><MobileIcon name="trash" :size="14" />删除</button>
          </div>
        </article>
      </div>

      <!-- 成片 -->
      <div v-if="tab === 'compose'">
        <div class="m-card">
          <div class="m-card-head">
            <div class="m-h2" style="margin-bottom:0">成片概览</div>
            <span class="m-count-tag">进度 {{ store.overallProgress }}%</span>
          </div>
          <div class="m-stat-grid">
            <div class="m-stat-tile"><div class="m-stat-label">总镜头</div><div class="m-stat-value">{{ store.shots.length }}</div></div>
            <div class="m-stat-tile is-ok"><div class="m-stat-label">已完成</div><div class="m-stat-value">{{ store.completedCount }}</div></div>
            <div class="m-stat-tile"><div class="m-stat-label">总时长</div><div class="m-stat-value">{{ store.totalDuration }}<span class="m-stat-unit">s</span></div></div>
            <div class="m-stat-tile"><div class="m-stat-label">总进度</div><div class="m-stat-value">{{ store.overallProgress }}<span class="m-stat-unit">%</span></div></div>
          </div>
          <label class="m-check-row">
            <input type="checkbox" v-model="addSubtitles" />
            <span>合成时自动烧录字幕</span>
          </label>
          <button class="m-btn primary block m-mt12" @click="composeAll" :disabled="composing || !finishedShots.length"><MobileIcon name="film" :size="16" />{{ composing ? '正在合成...' : finishedShots.length ? '一键合成成片' : '暂无可合成镜头' }}</button>
          <div v-if="!finishedShots.length" class="m-footnote">至少先生成一个镜头，才能合成成片。</div>
          <div v-if="!finishedShots.length" class="m-footnote">先到「分镜」页点击生成的按钮；本地轻量模型 5 秒镜头约 7–9 分钟。</div>
          <div class="m-action-row m-mt8">
            <button class="m-btn soft" style="flex:1" @click="saveVersion"><MobileIcon name="save" :size="15" />保存版本</button>
            <button class="m-btn" style="flex:1" @click="exportProjectJson"><MobileIcon name="package" :size="15" />导出 JSON</button>
          </div>
          <div v-if="composeError" class="m-error-text">{{ composeError }}</div>
        </div>

        <div v-if="composeResult?.url" class="m-card">
          <div class="m-card-head">
            <div class="m-h2" style="margin-bottom:0">成片预览</div>
            <span v-if="composeResult.sizeMb" class="m-count-tag">{{ composeResult.sizeMb }} MB</span>
          </div>
          <video :src="resolveMediaUrl(composeResult.url)" class="m-video" controls playsinline preload="metadata" />
          <button class="m-btn primary block m-mt10" @click="downloadCompose"><MobileIcon name="download" :size="16" />下载成片到手机</button>
        </div>

        <div class="m-card">
          <div class="m-card-head">
            <div class="m-h2" style="margin-bottom:0">本集成片镜头</div>
            <span class="m-count-tag">{{ finishedShots.length }} 个</span>
          </div>
          <div v-if="!finishedShots.length" class="m-empty" style="padding:16px 8px 8px">
            <div class="m-empty-desc" style="margin-bottom:0">还没有生成的视频，去「分镜」里点生成。</div>
          </div>
          <div v-for="s in finishedShots" :key="s.id" class="m-finished-item">
            <div class="m-finished-thumb" @click="openEditor(s.index)">
              <video v-if="shotThumb(s)" :src="shotThumb(s)" muted playsinline preload="metadata" />
            </div>
            <div class="m-grow" @click="openEditor(s.index)">
              <div style="font-size:13.5px;font-weight:700">{{ s.index + 1 }}. {{ s.title || '镜头' }}</div>
              <div class="m-muted" style="margin-top:2px">{{ s.duration || 5 }} 秒</div>
            </div>
            <button class="m-btn sm" @click="downloadShot(s)" aria-label="下载镜头"><MobileIcon name="download" :size="14" />下载</button>
          </div>
        </div>
      </div>
    </template>

    <MobileShotEditor v-if="editingIndex >= 0" :index="editingIndex" @close="editingIndex = -1" @generate="generateOne" @saved="scheduleSave" />
    <div v-if="toastMsg" class="m-toast">{{ toastMsg }}</div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { useShortDramaStore } from '../stores/shortDrama'
import { useAssetLibraryStore } from '../stores/assetLibrary'
import { useSettingsStore } from '../stores/settings'
import { useCreativeStore } from '../stores/creative'
import { apiFetch } from '../lib/api-base'
import { resolveMediaUrl } from '../api/http'
import { localSplit, normalizeParsedScenes, cleanCharacterName, type ParsedShot } from '../lib/scriptSplit'
import { useShotGeneration } from '../composables/useShotGeneration'
import { composeShotVideos } from '../composables/useVideoCompose'
import { downloadMediaToDevice, onSync, publishContext } from '../lib/mobile-sync'
import { mediaKindFromUrl } from '../lib/media-url'
import { reconcileTasksToShots, waitForMobileAssetsSync } from '../lib/mobile-project-sync'
import { getGenerationService } from '../services/generationService'
import MobileShotEditor from './MobileShotEditor.vue'
import MobileIcon from './MobileIcon.vue'
import { mobileConfirm, mobilePrompt } from './useMobileDialog'

const store = useShortDramaStore()
const library = useAssetLibraryStore()
const settingsStore = useSettingsStore()
const creative = useCreativeStore()
const router = useRouter()
const generationService = getGenerationService()

const loading = ref(true)
const loadFailed = ref(false)
const noProject = ref(false)
const creatingProject = ref(false)
const tab = ref<'script' | 'shots' | 'compose'>('script')
const scriptDraft = ref('')
const stylePrompt = ref('')
const editingIndex = ref(-1)
const selectMode = ref(false)
const selectedShotIds = ref<string[]>([])
const batchBusy = ref(false)
const generatingAll = ref(false)
const splitting = ref(false)
const composing = ref(false)
const composeError = ref('')
const composeResult = ref<any>(null)
const addSubtitles = ref(true)
const toastMsg = ref('')
let toastTimer: any = null

const saveStatus = ref('已同步')
let hydrated = false
let saveTimer: any = null
let saving = false
let saveQueued = false
let serverProjectId = ''
let lastSyncedScript = ''
let lastSyncedStyle = ''
let recoveringDeleted = false

function showToast(msg: string, ms = 2400) {
  toastMsg.value = msg
  if (toastTimer) clearTimeout(toastTimer)
  toastTimer = setTimeout(() => { toastMsg.value = '' }, ms)
}

const episodeShots = computed(() =>
  store.shots
    .map((shot, index) => ({ shot, index }))
    .filter((x) => (x.shot.episode || 1) === store.currentEpisode),
)

const finishedShots = computed(() =>
  episodeShots.value
    .filter((x) => {
      const s = x.shot
      if (s.status !== 'success' && !s.outputUrl && !s.resultUrl && !s.video_path) return false
      return isVideoShot(s)
    })
    .map((x) => x.shot),
)
const selectedEpisodeShots = computed(() => episodeShots.value.filter((x) => selectedShotIds.value.includes(String(x.shot.id))))
const selectedCount = computed(() => selectedEpisodeShots.value.length)
const allEpisodeSelected = computed(() => episodeShots.value.length > 0 && selectedEpisodeShots.value.length === episodeShots.value.length)

function isShotSelected(id: unknown): boolean {
  return selectedShotIds.value.includes(String(id))
}
function toggleSelectMode() {
  selectMode.value = !selectMode.value
  if (!selectMode.value) selectedShotIds.value = []
}
function toggleShotSelected(id: unknown) {
  const key = String(id)
  selectedShotIds.value = selectedShotIds.value.includes(key)
    ? selectedShotIds.value.filter((x) => x !== key)
    : [...selectedShotIds.value, key]
}
function toggleSelectAllEpisode() {
  const episodeIds = episodeShots.value.map((x) => String(x.shot.id))
  if (allEpisodeSelected.value) {
    selectedShotIds.value = selectedShotIds.value.filter((id) => !episodeIds.includes(id))
  } else {
    selectedShotIds.value = Array.from(new Set([...selectedShotIds.value, ...episodeIds]))
  }
}

const gen = useShotGeneration<any>({
  shots: computed(() => store.shots as any[]) as any,
  activeShot: () => store.activeShot as any,
  activeShotIndex: () => store.activeShotIndex,
  getCharacter: (id: string) => library.getCharacter(id),
  getScene: (key: string) => library.getScene(key) || (library.scenes || []).find((s: any) => s.name === key),
  getProp: (key: string) => library.getProp(key) || (library.props || []).find((p: any) => p.name === key),
  settings: () => settingsStore.settings as any,
  selectedModelId: () => settingsStore.settings.defaultModel,
  requireStill: () => false,
  getStoryMemory: () => store.storyMemoryBefore(store.currentEpisode),
  updateShot: (index: number, patch: Record<string, unknown>) => store.updateShot(index, patch as any),
  notify: (msg: string) => showToast(msg),
})

const statusText = (s: string) => ({ idle: '待生成', waiting: '排队中', generating: '生成中', success: '已完成', error: '失败', cancelled: '已取消' } as any)[s || 'idle'] || s
const statusClass = (s: string) => s === 'success' ? 'ok' : s === 'error' ? 'err' : (s === 'generating' || s === 'waiting') ? 'run' : ''

function shotThumb(s: any): string {
  return resolveMediaUrl(s.outputUrl || s.resultUrl || s.video_path || s.stillUrl || s.stillRemoteUrl || s.thumbnail || s.firstFrame || '')
}
function isVideoShot(s: any): boolean {
  const url = String(s.outputUrl || s.resultUrl || s.video_path || s.videoUrl || s.outputPath || '')
  if (s.video_path || s.videoUrl || /\.(mp4|mov|webm|mkv|m4v|avi)$/i.test(String(s.outputPath || ''))) return true
  const kind = mediaKindFromUrl(url)
  return kind === 'video'
}
function shotDownloadUrl(s: any): string {
  return s.outputUrl || s.resultUrl || s.video_path || s.stillUrl || ''
}
function shotMessage(s: any): string {
  return String((s as any)?.message || '')
}

function normalizeShots(raw: any[]): any[] {
  const now = Date.now()
  return raw.map((s, idx) => ({
    ...s,
    id: s.id || `shot_${now}_${idx}`,
    index: idx,
    episode: s.episode || 1,
    status: s.status || (s.outputUrl || s.outputPath ? 'success' : 'idle'),
    progress: s.status === 'success' ? 100 : (s.progress || 0),
  }))
}

function applyDetail(detail: any) {
  if (!detail) return
  serverProjectId = detail.id
  const mobileState = detail.settings?.__mobileState
  // 服务端项目镜头字段存在时以它为准（空数组代表已删光），只有旧项目没有该字段才回退本地状态
  const hasServerShots = Array.isArray(detail.shots)
  const serverShots = hasServerShots ? detail.shots : []
  const shotsSource = hasServerShots ? serverShots : (mobileState?.shots || [])
  if (mobileState && typeof mobileState === 'object') {
    const merged = {
      ...store.project,
      ...mobileState,
      id: detail.id,
      title: detail.name || mobileState.title || '未命名短剧',
      description: detail.description ?? mobileState.description ?? '',
      shots: normalizeShots(shotsSource),
    }
    if (!Array.isArray(merged.episodes) || !merged.episodes.length) merged.episodes = [{ index: 1, title: '第 1 集', summary: '', updatedAt: Date.now() }]
    store.importProject(JSON.stringify(merged))
  } else {
    store.newProject()
    store.updateProject({
      id: detail.id,
      title: detail.name || '未命名短剧',
      description: detail.description || '',
      shots: normalizeShots(shotsSource),
    })
  }
  // 空数组表示电脑端已清空素材，同步清掉手机本地
  if (Array.isArray(detail.characters)) library.importAll({ characters: detail.characters })
  if (Array.isArray(detail.scenes)) library.importAll({ scenes: detail.scenes })
  store.activeShotIndex = 0
  const ep = Number(store.project.currentEpisode || 1)
  store.setCurrentEpisode(Math.min(Math.max(1, ep), store.episodeCount))
  scriptDraft.value = store.project.script || ''
  stylePrompt.value = store.project.stylePrompt || ''
  lastSyncedScript = scriptDraft.value
  lastSyncedStyle = stylePrompt.value
  saveStatus.value = '已同步'
  loadFailed.value = false
  noProject.value = false
  creative.selectProject(detail.id)
  try { localStorage.setItem('youhui_mobile_last_project', detail.id) } catch { /* ignore */ }
  hydrated = true
}

async function fetchDetail(id: string) {
  // 素材页刚保存的角色/场景可能还在写入服务端，等它完成再读项目，避免被旧快照覆盖
  await waitForMobileAssetsSync()
  const res = await apiFetch(`/creative/projects/${encodeURIComponent(id)}?_=${Date.now()}`, { silent: true, cache: 'no-store' })
  if (res.status === 404) return null
  if (!res.ok) throw new Error('读取项目失败，请检查与电脑端的连接')
  const body: any = await res.json()
  return body?.data || null
}

async function fetchProjectList(): Promise<any[]> {
  const res = await apiFetch(`/creative/projects?_=${Date.now()}`, { silent: true, cache: 'no-store' })
  if (!res.ok) throw new Error('读取项目列表失败')
  const body: any = await res.json().catch(() => ({}))
  const list = body?.data || body?.projects || []
  return Array.isArray(list) ? list : []
}

async function tryLoadFromList(list: any[]): Promise<boolean> {
  let last = ''
  try { last = localStorage.getItem('youhui_mobile_last_project') || '' } catch { /* ignore */ }
  const ids = list.map((p) => String(p?.id || '')).filter(Boolean)
  const ordered = last && ids.includes(last) ? [last, ...ids.filter((id) => id !== last)] : ids
  for (const id of ordered) {
    const detail = await fetchDetail(id)
    if (detail) {
      applyDetail(detail)
      return true
    }
    // 列表里的项目已被删除（404）：清掉本地旧指针，继续试下一个
    try { if (localStorage.getItem('youhui_mobile_last_project') === id) localStorage.removeItem('youhui_mobile_last_project') } catch { /* ignore */ }
  }
  return false
}

/** 项目被删除后的统一恢复：先停掉自动保存，再重新选项目或新建，避免持续 404 */
function recoverDeletedProject(message: string) {
  if (recoveringDeleted) return
  recoveringDeleted = true
  hydrated = false
  saveQueued = false
  if (saveTimer) { clearTimeout(saveTimer); saveTimer = null }
  showToast(message, 3200)
  setTimeout(async () => {
    try {
      await initProject()
    } finally {
      recoveringDeleted = false
    }
  }, 0)
}

async function createProjectOnServer(title: string) {
  const res = await apiFetch('/creative/projects/create', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ name: title || '手机短剧', type: 'drama', description: '' }),
    silent: true,
  })
  const body: any = await res.json().catch(() => ({}))
  if (!res.ok || !body?.data?.id) throw new Error(body?.detail || '创建项目失败')
  return String(body.data.id)
}

async function initProject() {
  loading.value = true
  loadFailed.value = false
  noProject.value = false
  hydrated = false
  if (saveTimer) { clearTimeout(saveTimer); saveTimer = null }
  saveStatus.value = '载入中...'
  try {
    const list = await fetchProjectList()
    if (await tryLoadFromList(list)) return
    // 列表里全是已删除项目时，再拉一次最新列表确认，避免旧缓存误判
    const fresh = await fetchProjectList()
    if (fresh.length !== list.length || fresh.some((p, i) => String(p?.id || '') !== String(list[i]?.id || ''))) {
      if (await tryLoadFromList(fresh)) return
    }
    // 确实没有任何项目：显示空状态由用户决定是否新建，避免一进创作页就悄悄建出“手机短剧”
    noProject.value = true
    hydrated = false
    saveStatus.value = '等待新建'
  } catch (e: any) {
    loadFailed.value = true
    noProject.value = false
    hydrated = false
    saveStatus.value = '载入失败，未同步'
    showToast(e?.message || '载入项目失败', 3200)
  } finally {
    loading.value = false
  }
}

async function createNewProject() {
  const name = await mobilePrompt('新项目名称', '未命名短剧', {
    title: '新建短剧项目',
    placeholder: '例如：雨夜便利店',
    confirmText: '创建',
  })
  if (name === null) return
  try {
    creatingProject.value = true
    const id = await createProjectOnServer(name.trim() || '未命名短剧')
    store.newProject()
    store.updateProject({ id, title: name.trim() || '未命名短剧' })
    serverProjectId = id
    creative.selectProject(id)
    try { localStorage.setItem('youhui_mobile_last_project', id) } catch { /* ignore */ }
    scriptDraft.value = ''
    stylePrompt.value = ''
    lastSyncedScript = ''
    lastSyncedStyle = ''
    loadFailed.value = false
    noProject.value = false
    saveStatus.value = '已同步'
    hydrated = true
    // 旧项目可能还有保存请求在途，等它结束再保存新项目，避免排队后又被清掉
    for (let i = 0; i < 100 && saving; i++) await new Promise((resolve) => setTimeout(resolve, 50))
    await saveProjectNow(false)
    showToast('已创建新项目')
    tab.value = 'script'
  } catch (e: any) {
    showToast(e?.message || '创建失败')
  } finally {
    creatingProject.value = false
  }
}

function renameProject(ev: Event) {
  const val = (ev.target as HTMLInputElement).value
  store.updateProject({ title: val })
  scheduleSave()
}

function onSummaryInput(ev: Event) {
  store.setEpisodeSummary(store.currentEpisode, (ev.target as HTMLTextAreaElement).value)
  scheduleSave()
}

function addEpisode() {
  store.addEpisode()
  scheduleSave()
  showToast(`已添加第 ${store.episodeCount} 集`)
}

function switchEpisode(n: number) {
  store.setCurrentEpisode(n)
  scriptDraft.value = store.project.script || ''
  scheduleSave()
  publishContext({ projectId: store.project.id, episode: n, workspace: tab.value })
}

watch(tab, (v) => publishContext({ projectId: store.project.id, episode: store.currentEpisode, shotIndex: store.activeShotIndex, workspace: v }))
watch([tab, () => store.currentEpisode], ([v]) => {
  if (v !== 'shots') selectMode.value = false
  selectedShotIds.value = []
})
watch(scriptDraft, (v) => {
  if (!hydrated) return
  if ((store.project.script || '') !== v) { store.project.script = v; scheduleSave() }
})
watch(stylePrompt, (v) => {
  if (!hydrated) return
  if ((store.project.stylePrompt || '') !== v) { store.project.stylePrompt = v; scheduleSave() }
})
// 不再深度监听整个 project：只在显式操作时 scheduleSave，避免生成进度刷新触发保存风暴

function scheduleSave() {
  saveStatus.value = '编辑中...'
  if (saveTimer) clearTimeout(saveTimer)
  saveTimer = setTimeout(() => saveProjectNow(true), 1200)
}

async function saveProjectNow(silent = true) {
  if (!hydrated || loadFailed.value) return false
  if (saving) { saveQueued = true; return false }
  saving = true
  try {
    if (!serverProjectId) {
      serverProjectId = await createProjectOnServer(store.project.title || '手机短剧')
      store.project.id = serverProjectId
    }
    const targetId = serverProjectId
    const mobileState = {
      title: store.project.title,
      description: store.project.description,
      script: store.project.script || scriptDraft.value || '',
      episodes: store.project.episodes,
      currentEpisode: store.currentEpisode,
      stylePrompt: store.project.stylePrompt || stylePrompt.value,
      globalParams: store.project.globalParams,
      characterIds: store.project.characterIds,
      sceneIds: store.project.sceneIds,
      status: store.project.status,
      createdAt: store.project.createdAt,
      shots: store.project.shots,
    }
    const res = await apiFetch('/creative/projects/save', {
      method: 'POST',
      cache: 'no-store',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        id: targetId,
        name: store.project.title || '未命名短剧',
        description: store.project.description || '',
        shots: store.shots,
        characters: library.characters,
        scenes: library.scenes,
        settings: { __mobileState: mobileState },
      }),
      silent,
    })
    // 保存期间项目已被切换/重建：丢弃这次旧响应，避免把旧项目 ID 写回本地指针
    if (targetId !== serverProjectId) return false
    if (res.status === 404) {
      saveStatus.value = '项目已删除'
      recoverDeletedProject('当前项目已被删除，正在载入其他项目')
      return false
    }
    if (!res.ok) throw new Error('保存失败')
    const body: any = await res.json().catch(() => ({}))
    if (body && body.success === false) throw new Error('保存失败')
    saveStatus.value = '已保存 ' + new Date().toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' })
    lastSyncedScript = store.project.script || ''
    lastSyncedStyle = store.project.stylePrompt || ''
    try { localStorage.setItem('youhui_mobile_last_project', targetId) } catch { /* ignore */ }
    publishContext({
      projectId: targetId,
      episode: store.currentEpisode,
      shotIndex: store.activeShotIndex,
      workspace: tab.value,
      page: 'create',
    })
    return true
  } catch (e: any) {
    saveStatus.value = '保存失败，稍后重试'
    if (!silent) showToast(e?.message || '保存失败')
    return false
  } finally {
    saving = false
    if (saveQueued) { saveQueued = false; scheduleSave() }
  }
}

const NOT_CHARACTER_NAMES = /^(场景|内景|外景|旁白|字幕|时间|地点|时长|画面|默认场景|未指定)$/
const CAMERA_MOVEMENT_MAP: Record<string, string> = {
  推镜: '推近', 拉镜: '拉远', 上仰: '上摇', 下俯: '下摇', 前移: '推近', 后移: '拉远', 跟随: '跟拍',
}

/** 拆分剧本后，把剧本里出现但素材库还没有的角色/场景自动补进素材库，保证连续短剧能直接绑定 */
function ensureParsedAssets(parsed: ParsedShot[]): string {
  const charNames = new Set<string>()
  const sceneNames = new Set<string>()
  for (const p of parsed) {
    const names = p.characters?.length ? p.characters : (p.character ? [p.character] : [])
    for (const raw of names) {
      const name = cleanCharacterName(String(raw || ''))
      if (name && !NOT_CHARACTER_NAMES.test(name)) charNames.add(name)
    }
    const scene = String(p.scene || '').trim()
    if (scene && scene !== '未指定' && scene !== '默认场景') sceneNames.add(scene)
  }
  let newChars = 0
  let newScenes = 0
  for (const name of charNames) {
    if (!(library.characters || []).some((c: any) => String(c.name || '').trim() === name)) {
      library.addCharacter({ name, tags: ['剧本提取'] } as any)
      newChars++
    }
  }
  for (const name of sceneNames) {
    if (!(library.scenes || []).some((s: any) => String(s.name || '').trim() === name)) {
      library.addScene({ name, tags: ['剧本提取'] } as any)
      newScenes++
    }
  }
  const parts: string[] = []
  if (newChars) parts.push(`新建 ${newChars} 个角色`)
  if (newScenes) parts.push(`新建 ${newScenes} 个场景`)
  return parts.length ? `，已${parts.join('、')}，可在素材页补充设定` : ''
}

function parsedToShots(parsed: ParsedShot[]): any[] {
  const now = Date.now()
  const ep = store.currentEpisode
  return parsed.map((p, i) => {
    const names = p.characters?.length ? p.characters : (p.character ? [p.character] : [])
    const matched = (library.characters || []).filter((c: any) => c.name && names.some((n) => n && (n === c.name || n.includes(c.name) || c.name.includes(n))))
    const matchedIds = Array.from(new Set(matched.map((c: any) => c.id)))
    const sceneName = String(p.scene || '').trim()
    const matchedScene = sceneName ? (library.scenes || []).find((s: any) => String(s.name || '').trim() === sceneName) : undefined
    const duration = Number(p.duration)
    return {
      id: `shot_${now}_${i}`,
      index: 0,
      episode: ep,
      title: sceneName ? `${sceneName} · ${i + 1}` : `镜头 ${i + 1}`,
      type: p.type === 'dialogue' ? 'dialogue' : 'normal',
      prompt: p.description || p.dialogue || '',
      negativePrompt: '',
      resolution: settingsStore.settings.defaultResolution || '720p',
      duration: Number.isFinite(duration) && duration > 0 ? Math.max(2, Math.min(15, Math.round(duration))) : 5,
      steps: settingsStore.settings.defaultSteps || 12,
      seed: -1,
      mode: 'T2VA',
      shotSize: p.shotType || p.camera || '中景',
      cameraAngle: p.cameraAngle || '未指定',
      cameraMovement: (p.cameraMovement && CAMERA_MOVEMENT_MAP[p.cameraMovement]) || p.cameraMovement || '无',
      dialogue: p.dialogue || '',
      action: p.description || '',
      scene: matchedScene ? matchedScene.name : (sceneName || '未指定'),
      sceneId: matchedScene?.id || '',
      characterIds: matchedIds,
      ambientSound: '', sfx: '', foley: '', transitionSound: '', bgm: '',
      refAudios: [], characterVoice: '', supportingVoice: '', narratorVoice: '',
      status: 'idle', progress: 0, createdAt: Date.now(), updatedAt: Date.now(), notes: '', tags: [],
    }
  })
}

function replaceEpisodeShots(newShots: any[], note = '') {
  if (!newShots.length) { showToast('没有可拆分的内容'); return }
  const others = store.shots.filter((s) => (s.episode || 1) !== store.currentEpisode)
  const merged = [...others, ...newShots].map((s, idx) => ({ ...s, index: idx }))
  store.setShots(merged as any)
  store.activeShotIndex = merged.findIndex((s) => (s.episode || 1) === store.currentEpisode)
  store.project.updatedAt = Date.now()
  scheduleSave()
  showToast(`已生成 ${newShots.length} 个镜头${note}`)
  tab.value = 'shots'
}

function splitScriptLocal() {
  const text = (scriptDraft.value || store.project.script || '').trim()
  if (!text) { showToast('先写或粘贴剧本'); return }
  const parsed = localSplit(text)
  const note = ensureParsedAssets(parsed)
  replaceEpisodeShots(parsedToShots(parsed), note)
}

async function splitScriptAI() {
  const text = (scriptDraft.value || store.project.script || '').trim()
  if (!text) { showToast('先写或粘贴剧本'); return }
  splitting.value = true
  try {
    const res = await apiFetch('/creative/storyboard/generate', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ script: text, style: 'cinematic', shot_count: 10, duration_per_shot: 5, use_llm: true }),
      timeout: 120000,
      silent: true,
    })
    const body: any = await res.json().catch(() => ({}))
    const data = body?.data || body || {}
    let parsed: ParsedShot[] = []
    if (Array.isArray(data.scenes)) parsed = normalizeParsedScenes(data.scenes)
    else if (Array.isArray(data.shots)) parsed = normalizeParsedScenes([{ title: '', shots: data.shots }])
    if (!parsed.length) {
      parsed = localSplit(text)
      showToast('AI 未返回可用分镜，已用本地规则拆分')
    }
    const note = ensureParsedAssets(parsed)
    replaceEpisodeShots(parsedToShots(parsed), note)
  } catch (e: any) {
    showToast('AI 拆分失败，已用本地规则兜底')
    const parsed = localSplit(text)
    replaceEpisodeShots(parsedToShots(parsed), ensureParsedAssets(parsed))
  } finally {
    splitting.value = false
  }
}

function quickAddShot() {
  store.addShot()
  scheduleSave()
  openEditor(store.activeShotIndex)
}

async function removeShot(index: number) {
  const ok = await mobileConfirm(`删除镜头 ${index + 1}？删除后无法恢复。`, {
    title: '删除镜头',
    confirmText: '删除',
    danger: true,
  })
  if (!ok) return
  store.removeShot(index)
  scheduleSave()
  showToast('已删除镜头')
}

async function batchGenerateSelected() {
  const selected = selectedEpisodeShots.value
  const targets = selected.filter((x) => x.shot.status !== 'generating')
  if (!targets.length) { showToast('请选择可生成的镜头'); return }
  const noPrompt = targets.filter((x) => !String(x.shot.prompt || '').trim()).length
  const ok = await mobileConfirm(
    noPrompt
      ? `将提交 ${targets.length} 个镜头，其中 ${noPrompt} 个没有画面描述可能失败。本地 5 秒镜头每个约 7–9 分钟，确认继续？`
      : `将提交 ${targets.length} 个镜头生成。本地 5 秒镜头每个约 7–9 分钟，任务会排队执行，确认继续？`,
    { title: '批量生成确认', confirmText: `生成 ${targets.length} 个` },
  )
  if (!ok) return
  batchBusy.value = true
  let started = 0
  let failed = 0
  try {
    for (const item of targets) {
      if (!String(item.shot.prompt || '').trim()) {
        showToast(`镜头 ${item.index + 1} 未填写画面描述，已跳过`)
        continue
      }
      const prevTaskId = store.shots[item.index]?.taskId
      store.activeShotIndex = item.index
      await gen.generateShot()
      if (shotSubmissionAccepted(item.index, prevTaskId)) {
        started++
        showToast(`已提交 ${started}/${targets.length} 个镜头`)
      } else {
        failed++
      }
    }
    if (!started && !failed) showToast('所选镜头均未填写画面描述')
    else if (failed) showToast(`已提交 ${started} 个，${failed} 个未提交`, 3200)
    else showToast(`已提交 ${started} 个镜头生成`)
  } catch (e: any) {
    showToast(e?.message || '批量生成中断')
  } finally {
    batchBusy.value = false
    selectMode.value = false
    selectedShotIds.value = []
    scheduleSave()
  }
}

async function batchDeleteSelected() {
  const ids = new Set(selectedEpisodeShots.value.map((x) => String(x.shot.id)))
  if (!ids.size) { showToast('请先选择镜头'); return }
  const ok = await mobileConfirm(`删除所选 ${ids.size} 个镜头？此操作不可恢复。`, {
    title: '批量删除镜头',
    confirmText: '删除',
    danger: true,
  })
  if (!ok) return
  const remaining = store.shots
    .filter((s) => !ids.has(String(s.id)))
    .map((s, index) => ({ ...s, index }))
  store.setShots(remaining as any)
  const firstOfEpisode = remaining.findIndex((s) => (s.episode || 1) === store.currentEpisode)
  store.activeShotIndex = firstOfEpisode >= 0 ? firstOfEpisode : 0
  selectMode.value = false
  selectedShotIds.value = []
  scheduleSave()
  showToast(`已删除 ${ids.size} 个镜头`)
}

function openEditor(index: number) {
  editingIndex.value = index
}

async function generateOne(index: number) {
  store.activeShotIndex = index
  try {
    await gen.generateShot()
  } catch (e: any) {
    showToast(e?.message || '生成失败')
  } finally {
    scheduleSave()
  }
}

function shotSubmissionAccepted(index: number, prevTaskId: unknown): boolean {
  const s = store.shots[index]
  if (!s?.taskId || String(s.taskId) === String(prevTaskId ?? '')) return false
  return s.status === 'waiting' || s.status === 'generating' || s.status === 'success'
}

async function generateAllShots() {
  if (generatingAll.value) return
  const pending = episodeShots.value.filter((x) => (x.shot.status === 'idle' || x.shot.status === 'error') && String(x.shot.prompt || '').trim())
  if (!pending.length) { showToast('本集没有待生成且填写了画面描述的镜头'); return }
  const ok = await mobileConfirm(`将提交 ${pending.length} 个未完成镜头。本地 5 秒镜头每个约 7–9 分钟，任务会依次排队，确认继续？`, {
    title: '生成未完成镜头',
    confirmText: `生成 ${pending.length} 个`,
  })
  if (!ok) return
  generatingAll.value = true
  let started = 0
  let failed = 0
  try {
    for (const item of pending) {
      const prevTaskId = store.shots[item.index]?.taskId
      store.activeShotIndex = item.index
      await gen.generateShot()
      if (shotSubmissionAccepted(item.index, prevTaskId)) {
        started++
        showToast(`已提交 ${started}/${pending.length} 个镜头`)
      } else {
        failed++
      }
    }
    showToast(failed ? `已提交 ${started} 个，${failed} 个未提交` : `已提交 ${started} 个镜头生成`, 3200)
  } catch (e: any) {
    showToast(e?.message || '批量生成中断')
  } finally {
    generatingAll.value = false
    scheduleSave()
  }
}

async function composeAll() {
  composing.value = true
  composeError.value = ''
  try {
    const result = await composeShotVideos(finishedShots.value as any, { addSubtitles: addSubtitles.value })
    if (result.success) {
      composeResult.value = result
      showToast('成片合成完成')
    } else {
      composeError.value = result.error || '合成失败'
    }
  } catch (e: any) {
    composeError.value = e?.message || '合成失败'
  } finally {
    composing.value = false
  }
}

async function downloadCompose() {
  if (!composeResult.value?.url) return
  const ok = await downloadMediaToDevice(composeResult.value.url, `${store.project.title || '柚绘成片'}.mp4`)
  if (!ok) showToast('下载失败，请检查网络后重试')
}

async function downloadShot(s: any) {
  const url = shotDownloadUrl(s)
  if (!url) return
  const name = `${s.title || `镜头_${s.index + 1}`}${isVideoShot(s) ? '.mp4' : '.png'}`
  const ok = await downloadMediaToDevice(url, name)
  if (!ok) showToast('下载失败，请检查网络后重试')
}

async function saveVersion() {
  if (!serverProjectId) { showToast('项目尚未载入完成'); return }
  // 自动保存可能正在进行中，等它落盘后再主动保存一次，避免把排队误判成保存失败
  for (let i = 0; i < 120 && saving; i++) await new Promise((resolve) => setTimeout(resolve, 50))
  const saved = await saveProjectNow(true)
  if (!saved) { showToast('当前项目保存失败，未创建版本'); return }
  try {
    const res = await apiFetch(`/creative/projects/${encodeURIComponent(serverProjectId)}/versions/create`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name: `手机保存 ${new Date().toLocaleString('zh-CN')}` }),
      silent: true,
    })
    const body: any = await res.json().catch(() => ({}))
    showToast(body?.success ? '已保存版本' : '版本保存失败')
  } catch { showToast('版本保存失败') }
}

function exportProjectJson() {
  const data = {
    project: store.project,
    characters: library.characters,
    scenes: library.scenes,
    exportedAt: new Date().toISOString(),
  }
  const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = `${store.project.title || '柚绘项目'}_${new Date().toISOString().slice(0, 10)}.json`
  document.body.appendChild(a)
  a.click()
  setTimeout(() => { try { document.body.removeChild(a) } catch { /* ignore */ } URL.revokeObjectURL(url) }, 800)
  showToast('项目 JSON 已导出')
}

let offProjectSync: (() => void) | null = null
let onRemoteProject: ((ev: Event) => void) | null = null

onMounted(async () => {
  await initProject()
  if (!loadFailed.value) {
    try {
      await generationService.ensureSynced()
      const changed = reconcileTasksToShots(store, generationService.tasksRef.value)
      if (changed) scheduleSave()
    } catch (e) {
      console.warn('[MobileCreate] 同步生成任务失败:', e)
    }
  }
  offProjectSync = onSync('project_changed', (ev) => {
    if (ev.origin === undefined) return
    if (ev.project_id && ev.project_id !== serverProjectId && ev.action !== 'created' && ev.action !== 'deleted') return
    if (ev.action === 'deleted' && ev.project_id === serverProjectId) {
      try { if (localStorage.getItem('youhui_mobile_last_project') === serverProjectId) localStorage.removeItem('youhui_mobile_last_project') } catch { /* ignore */ }
      recoverDeletedProject('当前项目已在其他设备删除，正在载入其他项目')
    }
  })
  onRemoteProject = (ev: Event) => {
    const detail = (ev as CustomEvent)?.detail
    if (detail?.projectId !== serverProjectId || !detail?.project) return
    const remoteScript = store.project.script || ''
    const remoteStyle = store.project.stylePrompt || ''
    const scriptDirtyLocally = scriptDraft.value !== lastSyncedScript
    const styleDirtyLocally = stylePrompt.value !== lastSyncedStyle
    // 电脑端保存时，如果手机上有未同步的草稿，不覆盖用户正在输入的内容
    if (detail.action !== 'saved' || !scriptDirtyLocally) scriptDraft.value = remoteScript
    if (detail.action !== 'saved' || !styleDirtyLocally) stylePrompt.value = remoteStyle
    lastSyncedScript = remoteScript
    lastSyncedStyle = remoteStyle
  }
  window.addEventListener('youhui:project-changed', onRemoteProject)
  if (!loading.value) {
    publishContext({ projectId: serverProjectId, episode: store.currentEpisode, shotIndex: store.activeShotIndex, workspace: tab.value, page: 'create' })
  }
})

watch(() => store.currentEpisode, (n) => {
  scriptDraft.value = store.project.script || ''
  publishContext({ projectId: serverProjectId || store.project.id, episode: n, workspace: tab.value })
})

onUnmounted(() => {
  offProjectSync?.()
  if (onRemoteProject) window.removeEventListener('youhui:project-changed', onRemoteProject)
  if (saveTimer) clearTimeout(saveTimer)
  if (toastTimer) clearTimeout(toastTimer)
  if (hydrated && !loadFailed.value) saveProjectNow(true)
})
</script>

<style scoped>
.grow { flex: 1; }
</style>