<template>
  <div class="m-page">
    <div class="m-page-toolbar">
      <div>
        <div class="m-page-title">项目列表</div>
        <div class="m-hint">共 {{ projects.length }} 个项目 · 点卡片即可继续创作</div>
      </div>
      <button class="m-btn sm primary" @click="createProject"><MobileIcon name="plus" :size="15" />新建</button>
    </div>

    <div v-if="loading" class="m-skeleton-list" aria-label="正在加载项目">
      <div v-for="i in 3" :key="i" class="m-card m-project-item">
        <div class="m-row" style="gap:10px">
          <div class="m-skeleton" style="width:42px;height:42px;border-radius:12px" />
          <div class="m-grow">
            <div class="m-skeleton" style="width:58%;height:15px;margin-bottom:8px" />
            <div class="m-skeleton" style="width:40%;height:11px" />
          </div>
        </div>
      </div>
    </div>
    <div v-else-if="!projects.length" class="m-empty m-empty-card">
      <div class="m-empty-ico"><MobileIcon name="folder" :size="24" /></div>
      <div class="m-empty-title">还没有项目</div>
      <div class="m-empty-desc">新建短剧项目，或从电脑端同步已有项目。</div>
      <button class="m-btn primary" @click="createProject"><MobileIcon name="plus" :size="16" />新建项目</button>
    </div>

    <div v-else class="m-search-box m-mb10">
      <MobileIcon name="search" :size="16" class="m-search-ico" />
      <input v-model.trim="query" class="m-input m-search-input" type="search" placeholder="搜索项目名称" enterkeyhint="search" />
      <button v-if="query" class="m-search-clear" aria-label="清空搜索" @click="query = ''"><MobileIcon name="close" :size="13" /></button>
    </div>
    <div v-if="!loading && projects.length && !filteredProjects.length" class="m-empty m-empty-card">
      <div class="m-empty-title">没有匹配的项目</div>
      <div class="m-empty-desc">换个关键词试试。</div>
    </div>

    <article v-for="p in filteredProjects" :key="p.id" class="m-card m-project-item" :class="{ 'is-current': activeId === p.id }">
      <div class="m-project-top" @click="openProject(p.id)">
        <div class="m-project-ico"><MobileIcon name="film" :size="20" /></div>
        <div class="m-grow">
          <div class="m-project-name-row">
            <div class="m-project-name">{{ p.name || '未命名项目' }}</div>
            <span v-if="activeId === p.id" class="m-badge ok">当前</span>
          </div>
          <div class="m-meta-line" style="margin-top:4px">
            <span>{{ p.shot_count ?? p.shots?.length ?? 0 }} 个镜头</span>
            <i class="m-dot" />
            <span>更新于 {{ formatDate(p.updated_at) }}</span>
          </div>
        </div>
        <MobileIcon name="chevron-right" :size="18" class="m-chevron" />
      </div>
      <div class="m-project-actions">
        <button class="m-btn sm primary" @click.stop="openProject(p.id)"><MobileIcon name="play" :size="14" />进入创作</button>
        <button class="m-btn sm" @click.stop="renameProject(p)"><MobileIcon name="edit" :size="14" />重命名</button>
        <button class="m-btn sm danger" :disabled="deletingId === p.id" @click.stop="deleteProject(p)" :aria-label="deletingId === p.id ? '删除中' : '删除项目'"><MobileIcon :name="deletingId === p.id ? 'refresh' : 'trash'" :size="14" :class="{ 'm-icon-spin': deletingId === p.id }" /></button>
      </div>
    </article>
    <div v-if="toastMsg" class="m-toast">{{ toastMsg }}</div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { apiFetch } from '../lib/api-base'
import { useCreativeStore } from '../stores/creative'
import { useShortDramaStore } from '../stores/shortDrama'
import { useAssetLibraryStore } from '../stores/assetLibrary'
import { onSync } from '../lib/mobile-sync'
import { isServerProjectId } from '../lib/mobile-project-sync'
import MobileIcon from './MobileIcon.vue'
import { mobileConfirm, mobilePrompt } from './useMobileDialog'

const router = useRouter()
const creative = useCreativeStore()
const store = useShortDramaStore()
const library = useAssetLibraryStore()

const projects = ref<any[]>([])
const query = ref('')
const loading = ref(true)
const activeId = ref('')
const deletingId = ref('')
const toastMsg = ref('')
let toastTimer: any = null
let syncTimer: any = null
let offSync: (() => void) | null = null

const filteredProjects = computed(() => {
  const q = query.value.toLowerCase()
  if (!q) return projects.value
  return projects.value.filter((p) => String(p.name || '未命名项目').toLowerCase().includes(q))
})

function toast(msg: string) {
  toastMsg.value = msg
  if (toastTimer) clearTimeout(toastTimer)
  toastTimer = setTimeout(() => { toastMsg.value = '' }, 2200)
}

function formatDate(ts: any): string {
  if (!ts) return '-'
  const ms = Number(ts) > 1e12 ? Number(ts) : Number(ts) * 1000
  return new Date(ms).toLocaleString('zh-CN', { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' })
}

function readLastProject(): string {
  try { return localStorage.getItem('youhui_mobile_last_project') || '' } catch { return '' }
}
function writeLastProject(id: string) {
  try {
    if (id) localStorage.setItem('youhui_mobile_last_project', id)
    else localStorage.removeItem('youhui_mobile_last_project')
  } catch { /* ignore */ }
}

async function fetchProjects(): Promise<any[]> {
  // 带时间戳 + no-store，绕过手机浏览器/旧 Service Worker 里的项目列表缓存
  const res = await apiFetch(`/creative/projects?_=${Date.now()}`, { silent: true, cache: 'no-store' })
  if (!res.ok) throw new Error('读取项目列表失败')
  const body: any = await res.json().catch(() => ({}))
  const list = body?.data ?? body?.projects ?? []
  return Array.isArray(list) ? list : []
}

async function loadProjects(showLoading = true) {
  if (showLoading) loading.value = true
  try {
    const list = await fetchProjects()
    projects.value = list
    const last = readLastProject()
    const preferred = last || creative.currentProjectId || ''
    const nextActive = list.some((p) => p.id === preferred) ? preferred : (list[0]?.id || '')
    activeId.value = nextActive
    if (nextActive && nextActive !== last) writeLastProject(nextActive)
    if (!nextActive) {
      if (last) writeLastProject('')
      if (creative.currentProjectId) creative.selectProject('')
    }
    // 本地还停在已不存在的服务端项目时，清成空状态，避免后续快照继续往被删项目保存
    const storeId = String(store.project?.id || '').trim()
    if (isServerProjectId(storeId) && !list.some((p) => String(p.id) === storeId)) {
      store.newProject()
      store.updateProject({ id: '' })
    }
  } catch (e: any) {
    toast('加载项目失败，请检查电脑端是否在线')
  } finally {
    if (showLoading) loading.value = false
  }
}

async function createProject() {
  const name = await mobilePrompt('请输入新项目名称', '未命名短剧', {
    title: '新建项目',
    placeholder: '项目名称',
    confirmText: '创建',
  })
  if (name === null) return
  try {
    const res = await apiFetch('/creative/projects/create', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name: name.trim() || '未命名短剧', type: 'drama', description: '' }),
    })
    const body: any = await res.json().catch(() => ({}))
    if (!res.ok || !body?.data?.id) throw new Error(body?.detail || '创建失败')
    const id = String(body.data.id)
    try { localStorage.setItem('youhui_mobile_last_project', id) } catch { /* ignore */ }
    toast('已创建项目')
    await loadProjects()
    await openProject(id)
  } catch (e: any) {
    toast(e?.message || '创建失败')
  }
}

async function renameProject(p: any) {
  const name = await mobilePrompt('请输入新的项目名称', p.name || '', {
    title: '重命名项目',
    placeholder: '项目名称',
    confirmText: '保存',
  })
  if (name === null || !name.trim()) return
  try {
    const res = await apiFetch('/creative/projects/save', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ id: p.id, name: name.trim() }),
    })
    if (!res.ok) throw new Error('保存失败')
    toast('已重命名')
    await loadProjects()
  } catch (e: any) {
    toast(e?.message || '重命名失败')
  }
}

async function deleteProject(p: any) {
  if (deletingId.value) return
  const ok = await mobileConfirm(`确定删除项目「${p.name || '未命名'}」？删除后不可恢复。`, {
    title: '删除项目',
    confirmText: '删除',
    danger: true,
  })
  if (!ok) return
  const id = String(p.id)
  deletingId.value = id
  try {
    const res = await apiFetch(`/creative/projects/${encodeURIComponent(id)}`, { method: 'DELETE', silent: true, cache: 'no-store' })
    const body: any = await res.json().catch(() => ({}))
    if (!res.ok) throw new Error(body?.detail || '删除失败')

    // 后端对已删除项目可能返回 success=false；以最新列表为准确认一次
    let deleted = body?.success !== false
    if (!deleted) {
      const latest = await fetchProjects()
      deleted = !latest.some((x) => String(x.id) === id)
      if (deleted) projects.value = latest
    }
    if (!deleted) throw new Error('删除失败，请稍后重试')

    // 先本地移除，刷新列表失败也不会留下已删项目
    projects.value = projects.value.filter((x) => String(x.id) !== id)
    const wasCurrent = activeId.value === id || creative.currentProjectId === id || readLastProject() === id
    if (wasCurrent) {
      if (readLastProject() === id) writeLastProject('')
      if (creative.currentProjectId === id) creative.selectProject('')
      // 清掉本地短剧草稿，并把 id 置空，避免留下 project_ 本地占位 ID 被当成服务端项目自动保存
      if (String(store.project?.id || '') === id) {
        store.newProject()
        store.updateProject({ id: '' })
      }
    }
    toast('已删除')
    await loadProjects(false)
  } catch (e: any) {
    toast(e?.message || '删除失败')
    // 删除接口报错时也刷新一次列表，校正本地状态
    void loadProjects(false)
  } finally {
    deletingId.value = ''
  }
}

async function openProject(id: string) {
  try {
    const res = await apiFetch(`/creative/projects/${encodeURIComponent(id)}?_=${Date.now()}`, { silent: true, cache: 'no-store' })
    const body: any = await res.json().catch(() => ({}))
    const detail = body?.data
    if (res.status === 404) {
      projects.value = projects.value.filter((x) => String(x.id) !== id)
      if (readLastProject() === id) writeLastProject('')
      if (creative.currentProjectId === id) creative.selectProject('')
      if (String(store.project?.id || '') === id) {
        store.newProject()
        store.updateProject({ id: '' })
      }
      toast('项目已被删除，列表已刷新')
      await loadProjects(false)
      return
    }
    if (!res.ok || !detail) throw new Error(body?.detail || '读取失败')
    const mobileState = detail.settings?.__mobileState
    const serverShots = Array.isArray(detail.shots) ? detail.shots : []
    const normalize = (arr: any[]) => arr.map((s: any, idx: number) => ({
      ...s,
      id: s.id || `shot_${Date.now()}_${idx}`,
      index: idx,
      status: s.status || (s.outputUrl || s.outputPath ? 'success' : 'idle'),
      progress: s.status === 'success' ? 100 : (s.progress || 0),
    }))
    if (mobileState && typeof mobileState === 'object') {
      const merged = {
        ...store.project,
        ...mobileState,
        id: detail.id,
        title: detail.name || mobileState.title || '未命名短剧',
        description: detail.description ?? mobileState.description ?? '',
        shots: normalize(serverShots.length ? serverShots : (mobileState.shots || [])),
      }
      if (!Array.isArray(merged.episodes) || !merged.episodes.length) merged.episodes = [{ index: 1, title: '第 1 集', summary: '', updatedAt: Date.now() }]
      store.importProject(JSON.stringify(merged))
    } else {
      store.newProject()
      store.updateProject({
        id: detail.id,
        title: detail.name || '未命名短剧',
        description: detail.description || '',
        shots: normalize(serverShots.length ? serverShots : store.shots),
      })
    }
    if (Array.isArray(detail.characters) && detail.characters.length) library.importAll({ characters: detail.characters })
    if (Array.isArray(detail.scenes) && detail.scenes.length) library.importAll({ scenes: detail.scenes })
    store.activeShotIndex = 0
    store.setCurrentEpisode(Math.min(Math.max(1, Number(store.project.currentEpisode || 1)), store.episodeCount))
    creative.selectProject(detail.id)
    try { localStorage.setItem('youhui_mobile_last_project', detail.id) } catch { /* ignore */ }
    router.push('/m/create')
  } catch (e: any) {
    toast(e?.message || '打开失败')
  }
}

onMounted(async () => {
  await loadProjects()
  offSync = onSync('project_changed', () => {
    if (syncTimer) clearTimeout(syncTimer)
    syncTimer = setTimeout(() => { void loadProjects(false) }, 300)
  })
})
onUnmounted(() => {
  offSync?.()
  if (syncTimer) clearTimeout(syncTimer)
  if (toastTimer) clearTimeout(toastTimer)
})
</script>