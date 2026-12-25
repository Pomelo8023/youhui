<template>
  <div class="project-view">
    <!-- 左侧项目列表 -->
    <aside class="pv-sidebar">
      <div class="pv-sidebar-head">
        <div class="pv-sidebar-title">
          <h2>短剧项目</h2>
          <span class="pv-count" v-if="projects.length">{{ projects.length }} 个</span>
        </div>
        <button class="pv-btn pv-btn-primary" @click="showCreate = !showCreate">
          {{ showCreate ? '收起' : '+ 新建' }}
        </button>
      </div>

      <div v-if="showCreate" class="pv-create">
        <input
          v-model="newName"
          class="pv-input"
          placeholder="项目名，如：重生之都市修仙"
          @keydown.enter="createProject"
        />
        <div class="pv-create-actions">
          <button class="pv-btn pv-btn-primary" @click="createProject" :disabled="!newName.trim()">创建</button>
          <button class="pv-btn pv-btn-ghost" @click="showCreate = false">取消</button>
        </div>
      </div>

      <div class="pv-list">
        <div
          v-for="p in projects"
          :key="p.project_id"
          class="pv-item"
          :class="{ active: p.project_id === currentId }"
          @click="selectProject(p.project_id)"
        >
          <div class="pv-item-name">{{ p.name }}</div>
          <div class="pv-item-meta">
            <span class="pv-dot" :class="p.status"></span>
            <span>{{ statusLabel(p.status) }}</span>
            <span class="pv-sep">·</span>
            <span>{{ modelLabel(p.model_id) }}</span>
          </div>
        </div>
        <div v-if="!projects.length" class="pv-list-empty">还没有项目</div>
      </div>
    </aside>

    <!-- 右侧主区域 -->
    <main class="pv-main">
      <!-- 未选中：说清楚这个页面是干什么的 -->
      <div v-if="!current" class="pv-guide">
        <div class="pv-guide-icon" v-html="getIconSvg('film', 40, 'var(--color-primary)')"></div>
        <h2>一条流水线，把剧本变成成片</h2>
        <p class="pv-guide-desc">
          这里和「短剧创作」的区别：短剧创作里逐镜手调；项目管理里按「项目」批量跑完整流程，适合一次做 10～20 镜。
        </p>
        <ol class="pv-steps">
          <li>
            <span class="pv-step-no">1</span>
            <div>
              <strong>贴剧本，自动拆</strong>
              <p>粘贴小说或剧本片段，点「自动拆角色+分镜」，一次得到角色表和分镜表。</p>
            </div>
          </li>
          <li>
            <span class="pv-step-no">2</span>
            <div>
              <strong>锁角色脸</strong>
              <p>给主要角色传 5～20 张参考图，训练 LoRA，避免跨镜头换脸。</p>
            </div>
          </li>
          <li>
            <span class="pv-step-no">3</span>
            <div>
              <strong>批量出片</strong>
              <p>一键跑完全部分镜，进度实时回报，成片直接在页面里播放。</p>
            </div>
          </li>
        </ol>
        <button class="pv-btn pv-btn-primary pv-btn-lg" @click="startCreate">
          + 新建第一个短剧项目
        </button>
        <div v-if="error" class="pv-alert">{{ error }}</div>
      </div>

      <!-- 已选中：项目详情 -->
      <div v-else class="pv-detail">
        <header class="pv-head">
          <div class="pv-head-left">
            <h2>{{ current.name }}</h2>
            <div class="pv-head-meta">
              <span class="pv-badge" :class="current.status">{{ statusLabel(current.status) }}</span>
              <span v-if="current.shots?.length">{{ current.shots.length }} 镜</span>
              <span v-if="saveState" class="pv-save-state">{{ saveState }}</span>
            </div>
          </div>
          <div class="pv-head-actions">
            <select v-model="current.model_id" class="pv-select" @change="saveBasic">
              <option value="minimax-h3">MiniMax H3</option>
              <option value="ltx">LTX 2.3/2.5</option>
              <option value="wan2.2">WAN 2.2</option>
              <option value="qwen-image">Qwen Image</option>
            </select>
            <button class="pv-btn pv-btn-primary" @click="doSplit" :disabled="splitting || !current.script?.trim()">
              {{ splitting ? '拆分中…' : '自动拆角色+分镜' }}
            </button>
            <button
              class="pv-btn pv-btn-run"
              @click="runProject"
              :disabled="!current.shots?.length || running"
            >
              {{ running ? '批量生成中…' : '批量跑全部镜头' }}
            </button>
            <button class="pv-btn pv-btn-ghost pv-btn-danger" @click="deleteProject">
              {{ confirmDelete ? '再点一次确认删除' : '删除项目' }}
            </button>
          </div>
        </header>

        <div v-if="current.notes" class="pv-alert">{{ current.notes }}</div>

        <!-- 进度 -->
        <section v-if="current.shots?.length" class="pv-panel pv-progress">
          <div class="pv-progress-info">
            <span>{{ progressText }}</span>
            <span class="pv-progress-pct">{{ progressPct }}%</span>
          </div>
          <div class="pv-progress-bar">
            <div class="pv-progress-fill" :style="{ width: progressPct + '%' }"></div>
          </div>
        </section>

        <!-- 成片 -->
        <section v-if="current.output_video" class="pv-panel">
          <h3 class="pv-panel-title">成片</h3>
          <video :src="resolveMediaUrl(current.output_video)" controls class="pv-video"></video>
        </section>

        <!-- 剧本 -->
        <section class="pv-panel">
          <h3 class="pv-panel-title">
            剧本
            <span class="pv-hint">{{ current.script?.length || 0 }} 字 · 自动保存</span>
          </h3>
          <textarea
            v-model="current.script"
            class="pv-textarea"
            rows="6"
            placeholder="粘贴小说/剧本片段，然后点右上角「自动拆角色+分镜」"
            @input="queueSave"
            @blur="saveBasic"
          ></textarea>
        </section>

        <!-- 角色表 -->
        <section v-if="current.characters?.length" class="pv-panel">
          <h3 class="pv-panel-title">
            角色表
            <span class="pv-hint">{{ current.characters.length }} 个 · LoRA 锁脸</span>
          </h3>
          <div class="pv-char-grid">
            <article v-for="c in current.characters" :key="c.name" class="pv-char">
              <div class="pv-char-head">
                <span class="pv-char-name">{{ c.name }}</span>
                <span class="pv-char-role">{{ c.role_type }}</span>
              </div>
              <p class="pv-char-desc">{{ c.appearance?.slice(0, 70) || '暂无外观描述' }}</p>
              <div class="pv-lora" :class="c.lora_status || 'none'">{{ loraText(c) }}</div>
              <div class="pv-char-actions">
                <label class="pv-btn pv-btn-sm">
                  上传参考图（{{ c.reference_images?.length || 0 }}）
                  <input type="file" multiple accept="image/*" hidden @change="uploadRefs(c, $event)" />
                </label>
                <button
                  class="pv-btn pv-btn-sm"
                  @click="trainLora(c)"
                  :disabled="(c.reference_images?.length || 0) < 5 || c.lora_status === 'training'"
                  :title="(c.reference_images?.length || 0) < 5 ? '至少 5 张参考图才能训练' : '开始训练 LoRA'"
                >
                  训练 LoRA
                </button>
              </div>
            </article>
          </div>
        </section>

        <!-- 分镜表 -->
        <section v-if="current.shots?.length" class="pv-panel">
          <h3 class="pv-panel-title">
            分镜
            <span class="pv-hint">{{ current.shots.length }} 镜</span>
          </h3>
          <div class="pv-shots">
            <div v-for="(s, i) in current.shots" :key="i" class="pv-shot">
              <div class="pv-shot-idx">{{ i + 1 }}</div>
              <div class="pv-shot-body">
                <div class="pv-shot-title">{{ s.title || '未命名镜头' }}</div>
                <div class="pv-shot-prompt">{{ s.prompt?.slice(0, 120) || '暂无提示词' }}</div>
                <div v-if="s.dialogue" class="pv-shot-dialogue">🎙 {{ s.dialogue }}</div>
              </div>
              <div class="pv-shot-status">
                <span class="pv-badge" :class="s.status">{{ shotStatusLabel(s.status) }}</span>
                <span v-if="s.quality_score" class="pv-score" :class="qualityClass(s.quality_score)">
                  {{ s.quality_score }} 分
                </span>
              </div>
              <button class="pv-btn pv-btn-sm" @click="genShot(i)" :disabled="s.status === 'generating'">生成</button>
              <button class="pv-btn pv-btn-sm" @click="regenShot(i)" :disabled="s.status === 'generating'">重生成</button>
            </div>
          </div>
        </section>

        <div v-if="error" class="pv-alert">{{ error }}</div>
      </div>
    </main>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted, onUnmounted, computed } from 'vue'
import { API_BASE_URL, apiFetch } from '../lib/api-base'
import { resolveMediaUrl } from '../api/http'
import { toast } from '../lib/toast'
import { getIconSvg } from '../assets/icons'

const API_BASE = API_BASE_URL

interface ProjectItem {
  project_id: string
  name: string
  status: string
  model_id: string
  created_at: number
  updated_at: number
}

const projects = ref<ProjectItem[]>([])
const currentId = ref('')
const current = ref<any>(null)
const showCreate = ref(false)
const newName = ref('')
const splitting = ref(false)
const running = ref(false)
const error = ref('')
const saveState = ref('')
const confirmDelete = ref(false)
let pollTimer: any = null
let saveTimer: any = null

const progressPct = computed(() => {
  if (!current.value?.shots?.length) return 0
  const done = current.value.shots.filter((s: any) => s.status === 'completed').length
  return Math.round((done / current.value.shots.length) * 100)
})

const progressText = computed(() => {
  if (!current.value?.shots?.length) return ''
  const total = current.value.shots.length
  const done = current.value.shots.filter((s: any) => s.status === 'completed').length
  const failed = current.value.shots.filter((s: any) => s.status === 'failed').length
  const generating = current.value.shots.filter((s: any) => s.status === 'generating').length
  let text = `${done}/${total} 完成`
  if (generating) text += ` · ${generating} 生成中`
  if (failed) text += ` · ${failed} 失败`
  return text
})

function modelLabel(id: string) {
  const map: Record<string, string> = {
    'minimax-h3': 'MiniMax H3',
    'ltx': 'LTX 2.3/2.5',
    'wan2.2': 'WAN 2.2',
    'qwen-image': 'Qwen Image',
  }
  return map[id] || id || '未选模型'
}

function resolveMedia(url: string) {
  return resolveMediaUrl(url)
}

let pollInFlight = false

function startPolling() {
  stopPolling()
  pollTimer = setInterval(async () => {
    // 上一次轮询还没回来 / 页面在后台时不叠加并发请求，避免慢网络下请求越积越多
    if (!currentId.value || pollInFlight || document.hidden) return
    pollInFlight = true
    try {
      const res = await apiFetch(`${API_BASE}/projects/${currentId.value}/progress`, { silent: true })
      if (!res.ok) return
      const data = await res.json()
      if (data.success) {
        if (current.value) {
          current.value.shots = data.shots
          current.value.status = data.status
          current.value.output_video = data.output_video
        }
        if (data.status === 'completed' || data.status === 'failed') {
          stopPolling()
          running.value = false
          toast.notify(data.status === 'completed' ? '批量生成完成' : '批量生成结束（有失败镜头）')
        }
      }
    } catch {
      // 轮询失败静默，下一轮再试
    } finally {
      pollInFlight = false
    }
  }, 3000)
}

function stopPolling() {
  if (pollTimer) {
    clearInterval(pollTimer)
    pollTimer = null
  }
}

function statusLabel(s: string) {
  const map: Record<string, string> = {
    draft: '草稿', splitting: '拆分中', ready: '就绪',
    running: '生成中', completed: '已完成', failed: '失败',
  }
  return map[s] || s || '草稿'
}

function shotStatusLabel(s: string) {
  const map: Record<string, string> = {
    pending: '待生成', generating: '生成中', completed: '已完成',
    failed: '失败', skipped: '跳过',
  }
  return map[s] || s
}

function qualityClass(score: number) {
  if (score >= 70) return 'good'
  if (score >= 40) return 'ok'
  return 'bad'
}

function loraText(c: any) {
  if (!c.lora_status || c.lora_status === 'none') return '未训练 LoRA'
  if (c.lora_status === 'training') return '训练中…'
  if (c.lora_status === 'ready') return `LoRA 就绪（权重 ${c.lora_weight ?? 0.7}）`
  return '训练失败'
}

async function regenShot(idx: number) {
  if (!current.value) return
  try {
    await apiFetch(`${API_BASE}/projects/${currentId.value}/shots/${idx}/regenerate`, { method: 'POST' })
    startPolling()
  } catch (e: any) {
    error.value = '重生成失败：' + e.message
  }
}

async function uploadRefs(c: any, ev: Event) {
  const input = ev.target as HTMLInputElement
  if (!input.files?.length) return
  const fd = new FormData()
  for (const f of Array.from(input.files)) fd.append('files', f)
  try {
    const res = await apiFetch(
      `${API_BASE}/characters/${currentId.value}/characters/${encodeURIComponent(c.name)}/reference-images`,
      { method: 'POST', body: fd }
    )
    const data = await res.json()
    if (data.success) {
      await selectProject(currentId.value)
      toast.notify(`已上传 ${data.uploaded?.length || 0} 张参考图`)
    } else {
      error.value = data.detail || '上传失败'
    }
  } catch (e: any) {
    error.value = '上传失败：' + e.message
  } finally {
    input.value = ''
  }
}

async function trainLora(c: any) {
  if (!current.value) return
  try {
    const res = await apiFetch(
      `${API_BASE}/characters/${currentId.value}/characters/${encodeURIComponent(c.name)}/train-lora`,
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ character_name: c.name }),
      }
    )
    const data = await res.json()
    if (data.success) {
      await selectProject(currentId.value)
      toast.notify('LoRA 训练已提交')
    } else {
      error.value = data.detail || '训练提交失败'
    }
  } catch (e: any) {
    error.value = '训练失败：' + e.message
  }
}

async function loadProjects() {
  try {
    const res = await apiFetch(`${API_BASE}/projects`)
    const data = await res.json()
    if (data.success) projects.value = data.projects || []
  } catch (e: any) {
    error.value = '加载项目列表失败：' + e.message
  }
}

function startCreate() {
  showCreate.value = true
  newName.value = ''
}

async function createProject() {
  if (!newName.value.trim()) return
  try {
    const res = await apiFetch(`${API_BASE}/projects`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name: newName.value.trim(), script: '' }),
    })
    const data = await res.json()
    if (data.success) {
      showCreate.value = false
      newName.value = ''
      await loadProjects()
      await selectProject(data.project.project_id)
      toast.notify('项目已创建，先贴剧本吧')
    } else {
      error.value = data.detail || '创建失败'
    }
  } catch (e: any) {
    error.value = '创建失败：' + e.message
  }
}

async function selectProject(id: string) {
  currentId.value = id
  error.value = ''
  confirmDelete.value = false
  try {
    const res = await apiFetch(`${API_BASE}/projects/${id}`)
    const data = await res.json()
    if (data.success) current.value = data.project
    if (current.value?.status === 'running') startPolling()
  } catch (e: any) {
    error.value = '加载项目失败：' + e.message
  }
}

function queueSave() {
  saveState.value = '编辑中…'
  if (saveTimer) clearTimeout(saveTimer)
  saveTimer = setTimeout(saveBasic, 900)
}

async function saveBasic() {
  if (!current.value?.project_id) return
  if (saveTimer) {
    clearTimeout(saveTimer)
    saveTimer = null
  }
  saveState.value = '保存中…'
  try {
    await apiFetch(`${API_BASE}/projects/${current.value.project_id}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        name: current.value.name,
        script: current.value.script || '',
        model_id: current.value.model_id,
      }),
    })
    saveState.value = '已保存'
    setTimeout(() => {
      if (saveState.value === '已保存') saveState.value = ''
    }, 2000)
  } catch {
    saveState.value = '保存失败'
  }
}

async function deleteProject() {
  if (!current.value) return
  if (!confirmDelete.value) {
    confirmDelete.value = true
    setTimeout(() => {
      confirmDelete.value = false
    }, 4000)
    return
  }
  try {
    await apiFetch(`${API_BASE}/projects/${currentId.value}`, { method: 'DELETE' })
    confirmDelete.value = false
    current.value = null
    currentId.value = ''
    await loadProjects()
    toast.notify('项目已删除')
  } catch (e: any) {
    error.value = '删除失败：' + e.message
  }
}

async function doSplit() {
  if (!current.value) return
  splitting.value = true
  error.value = ''
  try {
    await saveBasic()
    const res = await apiFetch(`${API_BASE}/projects/${currentId.value}/split`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ max_shots: 12 }),
    })
    const data = await res.json()
    if (data.success) {
      await selectProject(currentId.value)
      await loadProjects()
      toast.notify(`已拆出 ${current.value?.shots?.length || 0} 个镜头`)
    } else {
      error.value = data.detail || '拆分失败'
    }
  } catch (e: any) {
    error.value = '拆分异常：' + e.message
  } finally {
    splitting.value = false
  }
}

async function runProject() {
  if (!current.value?.shots?.length) return
  running.value = true
  error.value = ''
  try {
    const res = await apiFetch(`${API_BASE}/projects/${currentId.value}/run`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ from_index: 0, to_index: -1 }),
    })
    const data = await res.json()
    if (!data.success) {
      error.value = data.detail || '启动失败'
      running.value = false
      return
    }
    startPolling()
  } catch (e: any) {
    error.value = '启动失败：' + e.message
    running.value = false
  }
}

async function genShot(idx: number) {
  if (!current.value) return
  try {
    await apiFetch(`${API_BASE}/projects/${currentId.value}/shots/${idx}/generate`, { method: 'POST' })
    startPolling()
  } catch (e: any) {
    error.value = '生成失败：' + e.message
  }
}

onMounted(loadProjects)
onUnmounted(() => {
  stopPolling()
  if (saveTimer) clearTimeout(saveTimer)
})
</script>

<style scoped>
.project-view {
  display: flex;
  height: 100%;
  min-height: 0;
  background: var(--color-bg);
  color: var(--color-text);
}

/* ---------- 左侧列表 ---------- */
.pv-sidebar {
  width: 288px;
  flex-shrink: 0;
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding: 20px 16px;
  background: var(--color-bg-card);
  border-right: 1px solid var(--color-border);
  overflow-y: auto;
}

.pv-sidebar-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.pv-sidebar-title {
  display: flex;
  align-items: baseline;
  gap: 8px;
  min-width: 0;
}

.pv-sidebar-title h2 {
  margin: 0;
  font-size: 16px;
  font-weight: 700;
  color: var(--color-text);
}

.pv-count {
  font-size: 11px;
  color: var(--color-text-muted);
}

.pv-create {
  padding: 12px;
  border-radius: 10px;
  background: var(--color-bg);
  border: 1px solid var(--color-border);
}

.pv-input {
  width: 100%;
  padding: 8px 10px;
  border-radius: 8px;
  border: 1px solid var(--color-border);
  background: var(--color-bg-card);
  color: var(--color-text);
  font-size: 13px;
  outline: none;
}

.pv-input:focus {
  border-color: var(--color-primary);
  box-shadow: 0 0 0 3px var(--color-primary-border);
}

.pv-create-actions {
  display: flex;
  gap: 8px;
  margin-top: 8px;
}

.pv-list {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.pv-item {
  padding: 10px 12px;
  border-radius: 10px;
  border: 1px solid transparent;
  cursor: pointer;
  transition: background 0.18s ease, border-color 0.18s ease;
}

.pv-item:hover {
  background: var(--color-bg-hover);
}

.pv-item.active {
  background: var(--color-primary-bg);
  border-color: var(--color-primary-border);
}

.pv-item-name {
  font-size: 14px;
  font-weight: 600;
  color: var(--color-text);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.pv-item-meta {
  display: flex;
  align-items: center;
  gap: 4px;
  margin-top: 4px;
  font-size: 11px;
  color: var(--color-text-muted);
}

.pv-sep {
  opacity: 0.6;
}

.pv-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--color-text-muted);
  flex-shrink: 0;
}

.pv-dot.ready { background: var(--color-info); }
.pv-dot.running { background: var(--color-primary); }
.pv-dot.completed { background: var(--color-success); }
.pv-dot.failed { background: var(--color-danger); }

.pv-list-empty {
  padding: 24px 0;
  text-align: center;
  font-size: 12px;
  color: var(--color-text-muted);
}

/* ---------- 右侧主区 ---------- */
.pv-main {
  flex: 1;
  min-width: 0;
  overflow-y: auto;
  padding: 24px 28px 40px;
}

.pv-detail {
  max-width: 1080px;
}

/* 引导态 */
.pv-guide {
  max-width: 640px;
  margin: 40px auto 0;
  padding: 32px;
  border-radius: 16px;
  background: var(--color-bg-card);
  border: 1px solid var(--color-border);
  box-shadow: var(--shadow-sm);
  text-align: center;
}

.pv-guide h2 {
  margin: 16px 0 8px;
  font-size: 20px;
  color: var(--color-text);
}

.pv-guide-desc {
  margin: 0 auto 24px;
  max-width: 480px;
  font-size: 13px;
  line-height: 1.7;
  color: var(--color-text-secondary);
}

.pv-steps {
  display: flex;
  flex-direction: column;
  gap: 14px;
  margin: 0 0 28px;
  padding: 0;
  list-style: none;
  text-align: left;
}

.pv-steps li {
  display: flex;
  gap: 12px;
  padding: 12px 14px;
  border-radius: 10px;
  background: var(--color-bg);
  border: 1px solid var(--color-border-light);
}

.pv-step-no {
  flex-shrink: 0;
  width: 22px;
  height: 22px;
  border-radius: 50%;
  background: var(--color-primary);
  color: #fff;
  font-size: 12px;
  font-weight: 700;
  display: flex;
  align-items: center;
  justify-content: center;
}

.pv-steps strong {
  display: block;
  font-size: 13px;
  color: var(--color-text);
  margin-bottom: 2px;
}

.pv-steps p {
  margin: 0;
  font-size: 12px;
  line-height: 1.6;
  color: var(--color-text-secondary);
}

/* 详情头部 */
.pv-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
  flex-wrap: wrap;
  margin-bottom: 16px;
}

.pv-head-left h2 {
  margin: 0 0 6px;
  font-size: 20px;
  color: var(--color-text);
}

.pv-head-meta {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 12px;
  color: var(--color-text-muted);
}

.pv-save-state {
  color: var(--color-primary);
}

.pv-head-actions {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

/* 面板 */
.pv-panel {
  margin-bottom: 16px;
  padding: 16px 18px;
  border-radius: 12px;
  background: var(--color-bg-card);
  border: 1px solid var(--color-border);
}

.pv-panel-title {
  display: flex;
  align-items: baseline;
  gap: 8px;
  margin: 0 0 12px;
  font-size: 14px;
  font-weight: 700;
  color: var(--color-text);
}

.pv-hint {
  font-size: 11px;
  font-weight: 400;
  color: var(--color-text-muted);
}

/* 按钮 */
.pv-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  padding: 7px 14px;
  border-radius: 8px;
  border: 1px solid var(--color-border);
  background: var(--color-bg-card);
  color: var(--color-text);
  font-size: 13px;
  cursor: pointer;
  transition: background 0.18s ease, border-color 0.18s ease, opacity 0.18s ease;
}

.pv-btn:hover {
  background: var(--color-bg-hover);
}

.pv-btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.pv-btn-primary {
  background: var(--color-primary);
  border-color: var(--color-primary);
  color: #fff;
  font-weight: 600;
}

.pv-btn-primary:hover {
  background: var(--color-primary-hover);
  border-color: var(--color-primary-hover);
}

.pv-btn-run {
  background: var(--color-primary-bg);
  border-color: var(--color-primary-border);
  color: var(--color-primary-active);
  font-weight: 600;
}

.pv-btn-run:hover {
  background: var(--color-primary-border);
}

.pv-btn-ghost {
  background: transparent;
  color: var(--color-text-secondary);
}

.pv-btn-danger:hover {
  background: var(--color-danger-bg);
  border-color: var(--color-danger-border);
  color: var(--color-danger);
}

.pv-btn-lg {
  padding: 10px 22px;
  font-size: 14px;
}

.pv-btn-sm {
  padding: 5px 10px;
  font-size: 12px;
}

.pv-select {
  padding: 7px 10px;
  border-radius: 8px;
  border: 1px solid var(--color-border);
  background: var(--color-bg-card);
  color: var(--color-text);
  font-size: 13px;
}

/* 进度 */
.pv-progress {
  padding: 14px 18px;
}

.pv-progress-info {
  display: flex;
  justify-content: space-between;
  font-size: 12px;
  color: var(--color-text-secondary);
  margin-bottom: 8px;
}

.pv-progress-pct {
  color: var(--color-primary);
  font-weight: 700;
}

.pv-progress-bar {
  height: 6px;
  border-radius: 3px;
  background: var(--color-bg-hover);
  overflow: hidden;
}

.pv-progress-fill {
  height: 100%;
  border-radius: 3px;
  background: var(--color-primary);
  transition: width 0.5s ease;
}

/* 剧本 */
.pv-textarea {
  width: 100%;
  box-sizing: border-box;
  padding: 12px 14px;
  border-radius: 10px;
  border: 1px solid var(--color-border);
  background: var(--color-bg);
  color: var(--color-text);
  font-size: 13px;
  line-height: 1.7;
  resize: vertical;
  outline: none;
}

.pv-textarea:focus {
  border-color: var(--color-primary);
  box-shadow: 0 0 0 3px var(--color-primary-border);
}

/* 角色 */
.pv-char-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(220px, 1fr));
  gap: 10px;
}

.pv-char {
  padding: 12px;
  border-radius: 10px;
  background: var(--color-bg);
  border: 1px solid var(--color-border-light);
}

.pv-char-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px;
}

.pv-char-name {
  font-size: 13px;
  font-weight: 700;
  color: var(--color-text);
}

.pv-char-role {
  font-size: 11px;
  color: var(--color-primary);
}

.pv-char-desc {
  margin: 6px 0 8px;
  font-size: 11px;
  line-height: 1.6;
  color: var(--color-text-secondary);
}

.pv-lora {
  display: inline-block;
  padding: 2px 8px;
  border-radius: 10px;
  font-size: 11px;
}

.pv-lora.none { background: var(--color-bg-hover); color: var(--color-text-muted); }
.pv-lora.training { background: var(--color-warning-bg); color: var(--color-warning); }
.pv-lora.ready { background: var(--color-success-bg); color: var(--color-success); }
.pv-lora.failed { background: var(--color-danger-bg); color: var(--color-danger); }

.pv-char-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 10px;
}

/* 分镜 */
.pv-shots {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.pv-shot {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 10px 12px;
  border-radius: 10px;
  background: var(--color-bg);
  border: 1px solid var(--color-border-light);
}

.pv-shot-idx {
  width: 26px;
  height: 26px;
  flex-shrink: 0;
  border-radius: 50%;
  background: var(--color-primary-bg);
  color: var(--color-primary-active);
  font-size: 12px;
  font-weight: 700;
  display: flex;
  align-items: center;
  justify-content: center;
}

.pv-shot-body {
  flex: 1;
  min-width: 0;
}

.pv-shot-title {
  font-size: 13px;
  font-weight: 600;
  color: var(--color-text);
}

.pv-shot-prompt {
  margin-top: 2px;
  font-size: 11px;
  color: var(--color-text-secondary);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.pv-shot-dialogue {
  margin-top: 2px;
  font-size: 11px;
  color: var(--color-primary-active);
}

.pv-shot-status {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-shrink: 0;
}

/* 徽标 */
.pv-badge {
  display: inline-block;
  padding: 2px 9px;
  border-radius: 10px;
  font-size: 11px;
  background: var(--color-bg-hover);
  color: var(--color-text-secondary);
}

.pv-badge.ready,
.pv-badge.draft { background: var(--color-bg-hover); color: var(--color-text-secondary); }
.pv-badge.splitting,
.pv-badge.running,
.pv-badge.generating { background: var(--color-warning-bg); color: var(--color-warning); }
.pv-badge.completed { background: var(--color-success-bg); color: var(--color-success); }
.pv-badge.failed { background: var(--color-danger-bg); color: var(--color-danger); }

.pv-score {
  padding: 2px 7px;
  border-radius: 8px;
  font-size: 11px;
}

.pv-score.good { background: var(--color-success-bg); color: var(--color-success); }
.pv-score.ok { background: var(--color-warning-bg); color: var(--color-warning); }
.pv-score.bad { background: var(--color-danger-bg); color: var(--color-danger); }

.pv-alert {
  margin: 12px 0;
  padding: 10px 14px;
  border-radius: 10px;
  font-size: 12px;
  background: var(--color-danger-bg);
  border: 1px solid var(--color-danger-border);
  color: var(--color-danger);
  word-break: break-word;
}

.pv-video {
  width: 100%;
  max-height: 420px;
  border-radius: 10px;
  background: #000;
}/* 暗色下主按钮与步骤编号：主按钮保持可读的绿色底，编号改用亮底深字 */
:global(html.dark-mode .pv-btn-primary){
  background: linear-gradient(135deg, #5F7D25, #4A661C) !important;
  border-color: #5F7D25 !important;
  color: #fff !important;
}

:global(html.dark-mode .pv-btn-primary:hover){
  background: linear-gradient(135deg, #6B8A2E, #55751F) !important;
  border-color: #6B8A2E !important;
}

:global(html.dark-mode .pv-step-no){
  background: #A2BD5A;
  color: #1A1C16;
}

/* ========== 手机（≤767px）：左列表 + 右详情改上下 ========== */
@media (max-width: 767px) {
  .project-view {
    flex-direction: column;
    height: auto;
    min-height: 0;
  }

  .pv-sidebar {
    width: 100%;
    max-height: none;
    border-right: none;
    border-bottom: 1px solid var(--color-border);
    padding: 12px;
    gap: 8px;
  }

  .pv-main {
    width: 100%;
    min-width: 0;
    overflow: visible;
  }

  /* 项目台账这类宽表在手机上横向滚，不要撑破页面 */
  .pv-main table {
    display: block;
    overflow-x: auto;
  }
}
</style>
