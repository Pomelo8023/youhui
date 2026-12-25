<template>
  <div class="m-page">
    <!-- 连接与设备 -->
    <div class="m-card m-connect-card">
      <div class="m-row m-between">
        <div class="m-row">
          <span class="m-ico-tile"><MobileIcon name="link" :size="18" /></span>
          <div>
            <div class="m-h2" style="margin-bottom:0">连接与设备</div>
            <div class="m-hint">手机与电脑实时同步，即改即达</div>
          </div>
        </div>
        <span class="m-badge" :class="syncConnected ? 'ok' : 'run'">{{ syncConnected ? '实时同步' : '已断开' }}</span>
      </div>
      <div class="m-url-box">
        <span class="m-url-text">{{ currentUrl }}</span>
        <button class="m-btn sm soft m-url-copy" @click="copyUrl"><MobileIcon name="copy" :size="13" />复制</button>
      </div>
    </div>

    <!-- 工具箱 -->
    <div class="m-card">
      <div class="m-card-head">
        <div>
          <div class="m-h2" style="margin-bottom:0">快捷工具</div>
          <div class="m-hint">项目版本、备份与运行诊断</div>
        </div>
      </div>
      <div class="m-tool-grid">
        <button class="m-tool-tile" @click="saveVersion">
          <span class="m-tool-ico"><MobileIcon name="save" :size="16" /></span>
          <span>保存版本</span>
        </button>
        <button class="m-tool-tile" @click="exportAllData">
          <span class="m-tool-ico"><MobileIcon name="package" :size="16" /></span>
          <span>导出全部数据</span>
        </button>
        <button class="m-tool-tile" @click="checkDiagnostics">
          <span class="m-tool-ico"><MobileIcon name="activity" :size="16" /></span>
          <span>系统诊断</span>
        </button>
        <button class="m-tool-tile" @click="checkComfyUI">
          <span class="m-tool-ico"><MobileIcon name="tool" :size="16" /></span>
          <span>检查 ComfyUI</span>
        </button>
      </div>
      <div v-if="toolResult" class="m-result-box">{{ toolResult }}</div>
      <div v-if="diagItems.length" class="m-diag-list">
        <div v-for="d in diagItems" :key="d.label" class="m-diag-item">
          <span class="m-diag-dot" :class="d.level" />
          <div class="m-grow">
            <div class="m-diag-label">{{ d.label }}</div>
            <div class="m-diag-value">{{ d.value }}</div>
          </div>
        </div>
      </div>
      <details v-if="rawResult" class="m-raw-fold">
        <summary>查看原始诊断数据</summary>
        <pre class="m-result-pre">{{ rawResult }}</pre>
        <button class="m-btn sm soft block m-mt8" @click="copyRawResult"><MobileIcon name="copy" :size="13" />复制诊断数据</button>
      </details>
    </div>

    <!-- 全局设置 -->
    <details class="m-card m-fold">
      <summary>
        <span class="m-fold-ico"><MobileIcon name="sliders" :size="18" /></span>
        <span class="m-fold-text">
          <span class="m-fold-title">全局设置</span>
          <span class="m-fold-desc">默认模型、分辨率、时长、风格提示词</span>
        </span>
        <span class="m-fold-arrow"><MobileIcon name="chevron-down" :size="18" /></span>
      </summary>
      <div class="m-fold-body">
        <div class="m-grid2">
          <div class="m-field">
            <label class="m-label">默认模型</label>
            <select class="m-select" v-model="settings.defaultModel">
              <option value="">跟随模型管理默认</option>
              <option v-for="m in models" :key="m.id" :value="m.id">{{ m.name || m.id }}</option>
              <option v-if="settings.defaultModel && !models.some((m) => m.id === settings.defaultModel)" :value="settings.defaultModel">{{ settings.defaultModel }}（当前值）</option>
            </select>
          </div>
          <div class="m-field">
            <label class="m-label">默认引擎</label>
            <select class="m-select" v-model="settings.defaultEngine">
              <option value="cloud">云端</option>
              <option value="local">本地</option>
            </select>
          </div>
          <div class="m-field">
            <label class="m-label">默认分辨率</label>
            <select class="m-select" v-model="settings.defaultResolution">
              <option value="480p">480p</option>
              <option value="720p">720p</option>
              <option value="768原生">768 原生</option>
              <option value="1080p">1080p</option>
            </select>
          </div>
          <div class="m-field">
            <label class="m-label">默认时长（秒）</label>
            <input class="m-input" type="number" v-model.number="settings.defaultDuration" />
          </div>
          <div class="m-field">
            <label class="m-label">默认步数</label>
            <input class="m-input" type="number" v-model.number="settings.defaultSteps" />
          </div>
          <div class="m-field">
            <label class="m-label">默认种子</label>
            <input class="m-input" type="number" v-model.number="settings.defaultSeed" />
          </div>
        </div>
        <div class="m-field">
          <label class="m-label">全局风格提示词</label>
          <textarea class="m-textarea" rows="2" v-model="settings.shortDramaStylePrompt" placeholder="全剧统一的画面风格..." />
        </div>
        <div class="m-check-inline-row">
          <label class="m-check-label"><input type="checkbox" v-model="settings.autoSave" />自动保存</label>
          <label class="m-check-label"><input type="checkbox" v-model="settings.showTips" />显示提示</label>
        </div>
        <button class="m-btn primary block" @click="saveSettings"><MobileIcon name="save" :size="15" />保存设置</button>
      </div>
    </details>

    <!-- AI / LLM 配置 -->
    <details class="m-card m-fold">
      <summary>
        <span class="m-fold-ico"><MobileIcon name="sparkles" :size="18" /></span>
        <span class="m-fold-text">
          <span class="m-fold-title">AI 模型与 LLM 配置</span>
          <span class="m-fold-desc">接口地址、API Key 与图片 / 视频模型</span>
        </span>
        <span class="m-fold-arrow"><MobileIcon name="chevron-down" :size="18" /></span>
      </summary>
      <div class="m-fold-body">
        <div class="m-field">
          <label class="m-label">LLM 接口地址</label>
          <input class="m-input" v-model="settings.llmConfig.baseUrl" placeholder="https://..." />
        </div>
        <div class="m-field">
          <label class="m-label">LLM API Key</label>
          <input class="m-input" type="password" autocomplete="off" v-model="settings.llmConfig.apiKey" placeholder="sk-..." />
        </div>
        <div class="m-grid2">
          <div class="m-field">
            <label class="m-label">LLM 模型</label>
            <input class="m-input" v-model="settings.llmConfig.model" />
          </div>
          <div class="m-field">
            <label class="m-label">图片模型</label>
            <input class="m-input" v-model="settings.imageModel" />
          </div>
          <div class="m-field">
            <label class="m-label">视频模型</label>
            <input class="m-input" v-model="settings.videoModel" />
          </div>
          <div class="m-field">
            <label class="m-label">Temperature</label>
            <input class="m-input" type="number" step="0.1" v-model.number="settings.llmConfig.temperature" />
          </div>
        </div>
        <button class="m-btn primary block" @click="saveSettings"><MobileIcon name="save" :size="15" />保存设置</button>
      </div>
    </details>

    <!-- 模型管理 -->
    <details class="m-card m-fold">
      <summary>
        <span class="m-fold-ico"><MobileIcon name="layers" :size="18" /></span>
        <span class="m-fold-text">
          <span class="m-fold-title">模型管理</span>
          <span class="m-fold-desc">查看可用模型，设置默认或启用状态</span>
        </span>
        <span v-if="models.length" class="m-count-tag">{{ models.length }}</span>
        <span class="m-fold-arrow"><MobileIcon name="chevron-down" :size="18" /></span>
      </summary>
      <div class="m-fold-body">
        <div class="m-row m-between m-mb10">
          <span class="m-hint" style="margin-top:0">共 {{ models.length }} 个模型</span>
          <button class="m-btn sm soft" @click="loadModels"><MobileIcon name="refresh" :size="13" />刷新</button>
        </div>
        <div class="m-search-box">
          <MobileIcon name="search" :size="16" class="m-search-ico" />
          <input v-model.trim="modelQuery" class="m-input m-search-input" type="search" placeholder="搜索模型名称、ID 或说明" enterkeyhint="search" />
          <button v-if="modelQuery" class="m-search-clear" aria-label="清空搜索" @click="modelQuery = ''"><MobileIcon name="close" :size="13" /></button>
        </div>
        <div class="m-filter-row">
          <button v-for="f in modelTypeFilters" :key="f.key" class="m-chip" :class="{ active: modelType === f.key }" @click="modelType = f.key">{{ f.label }}</button>
          <span class="m-filter-count">显示 {{ filteredModels.length }} / {{ models.length }}</span>
        </div>
        <div v-if="modelsLoading" class="m-empty" style="padding:16px 0"><span class="m-spinner" />加载模型中...</div>
        <div v-else-if="!models.length" class="m-empty" style="padding:16px 0">没有获取到模型列表。</div>
        <div v-else-if="!filteredModels.length" class="m-empty" style="padding:16px 0">没有匹配的模型，换个关键词试试。</div>
        <div v-for="m in filteredModels" :key="m.id" class="m-model-item">
          <div class="m-model-head">
            <span class="m-model-ico"><MobileIcon :name="modelIcon(m)" :size="15" /></span>
            <div class="m-grow">
              <div class="m-model-name">{{ m.name || m.id }}</div>
              <div class="m-model-meta">{{ modelTypeLabel(m.type) }}<template v-if="modelOutputLabel(m)"> · {{ modelOutputLabel(m) }}</template> · {{ m.id }}<template v-if="m.description"> · {{ m.description }}</template></div>
            </div>
            <span v-if="settings.defaultModel === m.id" class="m-badge ok">默认</span>
          </div>
          <div class="m-model-actions">
            <button class="m-btn sm soft" @click="setDefaultModel(m.id)">设为默认</button>
            <button class="m-btn sm" @click="toggleModel(m)">{{ (m.enabled === false || m.is_enabled === false) ? '启用' : '停用' }}</button>
          </div>
        </div>
      </div>
    </details>

    <!-- AI 助手 -->
    <details class="m-card m-fold">
      <summary>
        <span class="m-fold-ico"><MobileIcon name="bot" :size="18" /></span>
        <span class="m-fold-text">
          <span class="m-fold-title">AI 助手</span>
          <span class="m-fold-desc">写剧本、提示词与分镜建议</span>
        </span>
        <span class="m-fold-arrow"><MobileIcon name="chevron-down" :size="18" /></span>
      </summary>
      <div class="m-fold-body">
        <div v-if="chat.length" class="m-chat-list">
          <div v-for="(msg, i) in chat" :key="i" class="m-chat-msg" :class="msg.role">
            <span class="m-chat-role">{{ msg.role === 'user' ? '你' : 'AI 助手' }}</span>{{ msg.content }}
          </div>
        </div>
        <textarea class="m-textarea" rows="2" v-model="chatInput" placeholder="让 AI 帮你写剧本、提示词、分镜建议..." />
        <div class="m-chat-actions">
          <button class="m-btn primary" @click="sendChat" :disabled="chatSending"><MobileIcon name="send" :size="15" />{{ chatSending ? '思考中...' : '发送' }}</button>
          <button class="m-btn sm ghost" @click="clearChat">清空</button>
        </div>
      </div>
    </details>

    <div v-if="toastMsg" class="m-toast">{{ toastMsg }}</div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { useSettingsStore } from '../stores/settings'
import { useShortDramaStore } from '../stores/shortDrama'
import { useAssetLibraryStore } from '../stores/assetLibrary'
import { apiFetch } from '../lib/api-base'
import { syncConnected } from '../lib/mobile-sync'
import { getMobileProjectId, saveMobileProjectSnapshot } from '../lib/mobile-project-sync'
import MobileIcon from './MobileIcon.vue'
import { mobileConfirm } from './useMobileDialog'

const settingsStore = useSettingsStore()
const store = useShortDramaStore()
const library = useAssetLibraryStore()
const settings = computed(() => settingsStore.settings)

function shareUrl(): string {
  try {
    const u = new URL(window.location.href)
    return u.origin + u.pathname + u.search
  } catch {
    return window.location.href
  }
}

const currentUrl = ref(shareUrl())
const models = ref<any[]>([])
const modelsLoading = ref(false)
const modelQuery = ref('')
type ModelTypeFilter = 'all' | 'image' | 'video' | 'audio'
const modelType = ref<ModelTypeFilter>('all')
const modelTypeFilters: Array<{ key: ModelTypeFilter; label: string }> = [
  { key: 'all', label: '全部' },
  { key: 'image', label: '图片' },
  { key: 'video', label: '视频' },
  { key: 'audio', label: '音频' },
]
const MODEL_TYPE_LABELS: Record<string, string> = {
  t2i: '文生图', i2i: '图生图', t2v: '文生视频', i2v: '图生视频', fl2v: '首尾帧',
  tts: '语音合成', lora: 'LoRA', cloud: '云端', local: '本地',
}
function modelTypeLabel(type: unknown): string {
  const key = String(type || '').toLowerCase()
  return MODEL_TYPE_LABELS[key] || (key ? key.toUpperCase() : '模型')
}
function modelOutputLabel(m: any): string {
  const output = String(m?.capability?.output_type || '').toLowerCase()
  return ({ image: '图片', video: '视频', audio: '音频', text: '文本' } as Record<string, string>)[output] || ''
}
function modelCategory(m: any): Exclude<ModelTypeFilter, 'all'> | 'other' {
  const type = String(m?.type || '').toLowerCase()
  const output = String(m?.capability?.output_type || '').toLowerCase()
  if (['t2i', 'i2i'].includes(type) || output === 'image') return 'image'
  if (['t2v', 'i2v', 'fl2v', 'video'].includes(type) || output === 'video') return 'video'
  if (['tts', 'audio'].includes(type) || output === 'audio') return 'audio'
  return 'other'
}
function modelIcon(m: any): string {
  if (m?.type === 'cloud') return 'sparkles'
  const category = modelCategory(m)
  if (category === 'video') return 'film'
  if (category === 'image') return 'image'
  return 'tool'
}
const filteredModels = computed(() => {
  const q = modelQuery.value.trim().toLowerCase()
  return models.value.filter((m) => {
    if (modelType.value !== 'all' && modelCategory(m) !== modelType.value) return false
    if (!q) return true
    return [m.name, m.id, m.type, m.description, m.capability?.name, m.capability?.description]
      .some((v) => String(v || '').toLowerCase().includes(q))
  })
})
const chatInput = ref('')
const chatSending = ref(false)
const chat = ref<Array<{ role: string; content: string }>>([])
const toolResult = ref('')
const rawResult = ref('')
type DiagLevel = 'ok' | 'warn' | 'error' | 'info'
const diagItems = ref<Array<{ label: string; value: string; level: DiagLevel }>>([])
const toastMsg = ref('')
let toastTimer: any = null

function toast(msg: string) {
  toastMsg.value = msg
  if (toastTimer) clearTimeout(toastTimer)
  toastTimer = setTimeout(() => { toastMsg.value = '' }, 2400)
}

async function copyUrl() {
  try {
    await navigator.clipboard.writeText(currentUrl.value)
    toast('地址已复制')
  } catch {
    const ta = document.createElement('textarea')
    ta.value = currentUrl.value
    document.body.appendChild(ta)
    ta.select()
    try { document.execCommand('copy'); toast('地址已复制') } catch { toast('请手动复制上方地址') }
    document.body.removeChild(ta)
  }
}



async function saveSettings() {
  settingsStore.save()
  let llmSynced: boolean
  try {
    const res = await apiFetch('/ai-assistant/config', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        base_url: settings.value.llmConfig.baseUrl,
        api_key: settings.value.llmConfig.apiKey,
        model: settings.value.llmConfig.model,
        temperature: settings.value.llmConfig.temperature,
      }),
      silent: true,
    })
    llmSynced = res.ok
  } catch {
    llmSynced = false
  }
  if (!syncConnected.value || !llmSynced) {
    toast(llmSynced ? '已保存到本机，电脑端暂未同步' : '已保存到本机，AI 配置暂未同步到电脑端')
  } else {
    toast('设置已保存并同步')
  }
}

async function copyRawResult() {
  try {
    await navigator.clipboard.writeText(rawResult.value)
    toast('诊断数据已复制')
  } catch {
    const ta = document.createElement('textarea')
    ta.value = rawResult.value
    document.body.appendChild(ta)
    ta.select()
    try { document.execCommand('copy'); toast('诊断数据已复制') } catch { toast('复制失败，请长按选择文本复制') }
    document.body.removeChild(ta)
  }
}

async function loadModels() {
  modelsLoading.value = true
  try {
    const res = await apiFetch('/models/list', { silent: true })
    const body: any = await res.json().catch(() => ({}))
    const list = Array.isArray(body) ? body : body?.data || body?.models || []
    models.value = list.map((m: any) => ({ ...m, id: m.id || m.name })).filter((m: any) => m.id)
  } catch { models.value = [] }
  finally { modelsLoading.value = false }
}

function setDefaultModel(id: string) {
  settingsStore.settings.defaultModel = id
  settingsStore.save()
  toast(`默认模型已设为 ${id}`)
}

async function toggleModel(m: any) {
  const action = (m.enabled === false || m.is_enabled === false) ? 'enable' : 'disable'
  try {
    const res = await apiFetch(`/models/${encodeURIComponent(m.id)}/${action}`, { method: 'POST', silent: true })
    if (res.ok) {
      m.enabled = action === 'enable'
      m.is_enabled = action === 'enable'
      if (action === 'disable' && settingsStore.settings.defaultModel === m.id) {
        toast('已停用；但当前默认模型仍是它，请在下方改选其他模型')
      } else {
        toast(action === 'enable' ? '已启用' : '已停用')
      }
    } else {
      toast('操作失败（该模型可能由供应商托管）')
    }
  } catch { toast('操作失败') }
}

async function sendChat() {
  const text = chatInput.value.trim()
  if (!text || chatSending.value) return
  chat.value.push({ role: 'user', content: text })
  chatInput.value = ''
  chatSending.value = true
  try {
    const res = await apiFetch('/ai-assistant/chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ messages: chat.value.map((m) => ({ role: m.role, content: m.content })), temperature: 0.7 }),
      timeout: 120000,
      silent: true,
    })
    const body: any = await res.json().catch(() => ({}))
    const reply = body?.data?.content || body?.content || body?.data?.message || body?.message || body?.data?.response || ''
    if (!res.ok) throw new Error(body?.detail || 'AI 助手调用失败')
    chat.value.push({ role: 'assistant', content: reply || '（没有返回内容）' })
  } catch (e: any) {
    chat.value.push({ role: 'assistant', content: '调用失败：' + (e?.message || '请检查 LLM 配置') })
  } finally {
    chatSending.value = false
  }
}

async function saveVersion() {
  try {
    const id = getMobileProjectId()
    if (!id) { toast('没有当前项目'); return }
    toolResult.value = '正在保存当前版本...'
    const saved = await saveMobileProjectSnapshot(id)
    if (!saved) {
      toolResult.value = '当前项目保存失败，未创建版本'
      toast('保存当前项目失败，未创建版本')
      return
    }
    const res = await apiFetch(`/creative/projects/${encodeURIComponent(id)}/versions/create`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name: `手机保存 ${new Date().toLocaleString('zh-CN')}` }),
      silent: true,
    })
    const body: any = await res.json().catch(() => ({}))
    diagItems.value = []
    rawResult.value = ''
    toolResult.value = body?.success ? '版本已保存' : '版本保存失败'
    toast(body?.success ? '已保存项目版本' : '版本保存失败')
  } catch {
    toolResult.value = '版本保存失败'
    toast('版本保存失败')
  }
}

function exportAllData() {
  const payload = {
    project: store.project,
    assets: library.data,
    settings: settingsStore.settings,
    exportedAt: new Date().toISOString(),
  }
  const blob = new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json' })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = `柚绘全量备份_${new Date().toISOString().slice(0, 10)}.json`
  document.body.appendChild(a)
  a.click()
  setTimeout(() => { try { document.body.removeChild(a) } catch { /* ignore */ } URL.revokeObjectURL(url) }, 800)
  toast('已导出全部数据')
}

async function checkDiagnostics() {
  toolResult.value = '检查中...'
  try {
    const [d, h] = await Promise.all([
      apiFetch('/system/diagnostics', { silent: true }).then((r) => r.json()).catch(() => null),
      apiFetch('/health', { silent: true }).then((r) => r.json()).catch(() => null),
    ])
    const data = (d as any)?.data || {}
    diagItems.value = Object.entries(data.checks || {}).map(([key, check]: [string, any]) => ({
      label: ({ comfyui: 'ComfyUI', ffmpeg: 'FFmpeg', directories: '数据目录', disk: '磁盘空间', dependencies: '依赖版本', api_keys: 'API 密钥' } as any)[key] || key,
      value: check?.message || (check?.status === 'ok' ? '正常' : check?.status || '未知'),
      level: (check?.status === 'ok' ? 'ok' : check?.status === 'warn' ? 'warn' : 'error') as DiagLevel,
    }))
    toolResult.value = data.summary ? `${data.ready ? '✅ 就绪' : '⚠️ 需处理'} · ${data.summary}` : (d ? '诊断完成' : '诊断返回异常')
    rawResult.value = JSON.stringify({ health: h, diagnostics: d }, null, 2).slice(0, 6000)
  } catch (e: any) {
    diagItems.value = []
    rawResult.value = ''
    toolResult.value = '检查失败：' + (e?.message || '')
  }
}

async function checkComfyUI() {
  toolResult.value = '检查 ComfyUI 中...'
  diagItems.value = []
  rawResult.value = ''
  try {
    const res = await apiFetch('/system/comfyui/check', { silent: true })
    const body = await res.json().catch(() => ({}))
    const data = body?.data || {}
    const level: DiagLevel = data.status === 'ok' ? 'ok' : data.status === 'warn' ? 'warn' : data.status === 'error' ? 'error' : 'info'
    diagItems.value = [{ label: 'ComfyUI 状态', value: data.message || '未知', level }]
    if (data.url) diagItems.value.push({ label: '接口地址', value: data.url, level: 'info' })
    if (data.version) diagItems.value.push({ label: '版本', value: data.version, level: 'info' })
    if (data.device?.name) {
      const total = data.device.vram_total_mb
      const free = data.device.vram_free_mb
      const hasVram = (total !== null && total !== undefined) || (free !== null && free !== undefined)
      const vram = hasVram ? `（显存 ${data.device.vram_free_mb ?? '-'}/${data.device.vram_total_mb ?? '-'} MB 可用）` : ''
      diagItems.value.push({ label: '运算设备', value: `${data.device.name}${vram}`, level: 'info' })
    }
    if (data.queue) diagItems.value.push({ label: '队列', value: `运行 ${data.queue.running || 0} · 等待 ${data.queue.pending || 0}${data.queue.message ? ' · ' + data.queue.message : ''}`, level: 'info' })
    toolResult.value = data.status === 'ok' ? 'ComfyUI 连接正常' : (data.status === 'warn' ? 'ComfyUI 有提醒' : 'ComfyUI 异常')
    rawResult.value = JSON.stringify(body, null, 2).slice(0, 4000)
  } catch (e: any) {
    toolResult.value = '检查失败：' + (e?.message || '')
  }
}

async function clearChat() {
  if (!chat.value.length) return
  const ok = await mobileConfirm('清空当前 AI 助手对话记录？', { title: '清空对话', confirmText: '清空', danger: true })
  if (ok) chat.value = []
}

onMounted(() => {
  currentUrl.value = shareUrl()
  loadModels()
})

onUnmounted(() => {
  if (toastTimer) clearTimeout(toastTimer)
})
</script>