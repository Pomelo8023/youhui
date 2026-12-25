<template>
  <div class="env-diag">
    <div class="diag-head">
      <div>
        <h3 class="panel-title">环境诊断</h3>
        <p class="panel-desc">检查 ComfyUI、FFmpeg、目录、磁盘、依赖是否就绪；有问题会直接给出修复提示</p>
      </div>
      <div class="diag-actions">
        <button class="btn btn-secondary" @click="reload" :disabled="loading">
          {{ loading ? '检测中...' : '重新检测' }}
        </button>
        <button class="btn btn-secondary" @click="copyReport" :disabled="loading || !checkItems.length">
          {{ copyTip || '复制报告' }}
        </button>
        <button class="btn btn-secondary" @click="checkWorkflows" :disabled="wfLoading">
          {{ wfLoading ? '校验中...' : '校验内置工作流' }}
        </button>
      </div>
    </div>

    <div v-if="summary" class="diag-summary" :class="ready ? 'ok' : 'bad'">
      <span class="dot"></span>
      <span>{{ summary }}</span>
    </div>

    <div class="check-list">
      <div v-for="item in checkItems" :key="item.key" class="check-row" :class="item.status">
        <div class="check-main">
          <span class="check-name">{{ item.name }}</span>
          <div class="check-text">
            <span class="check-msg">{{ item.message }}</span>
            <div v-if="item.details && item.details.length" class="check-details">
              <span v-for="d in item.details" :key="d" class="check-detail">{{ d }}</span>
            </div>
          </div>
        </div>
        <div class="check-side">
          <span class="badge" :class="item.status">{{ statusText(item.status) }}</span>
          <span v-if="item.hint" class="check-hint">{{ item.hint }}</span>
        </div>
      </div>
      <div v-if="!checkItems.length && !loading" class="empty">暂无数据，点击「重新检测」</div>
    </div>

    <div v-if="wfResult" class="wf-result">
      <div class="wf-title">
        工作流体检：共 {{ wfResult.checked }} 个，异常 {{ wfResult.invalid }} 个
      </div>
      <div v-if="wfResult.items && wfResult.items.length" class="wf-list">
        <div v-for="wf in wfResult.items" :key="wf.file" class="wf-item">
          <div class="wf-file">{{ wf.file }}</div>
          <div v-for="issue in (wf.issues || [])" :key="issue.code + issue.message" class="wf-issue">
            · {{ issue.message }}<span v-if="issue.hint" class="wf-hint">（{{ issue.hint }}）</span>
          </div>
        </div>
      </div>
      <div v-else class="wf-ok">所有内置工作流结构正常</div>
    </div>

    <div class="diag-settings">
      <h4 class="sub-title">运行参数</h4>
      <div class="form-grid">
        <div class="form-item">
          <label class="form-label">ComfyUI 地址</label>
          <input v-model="form.comfyui_url" class="form-input" placeholder="http://127.0.0.1:8188" />
        </div>
        <div class="form-item">
          <label class="form-label">FFmpeg 路径</label>
          <input v-model="form.ffmpeg_path" class="form-input" placeholder="ffmpeg（或完整路径）" />
        </div>
        <div class="form-item">
          <label class="form-label">本地并发上限</label>
          <input v-model.number="form.max_concurrent_local" type="number" min="1" max="4" class="form-input" />
        </div>
        <div class="form-item">
          <label class="form-label">任务超时（秒）</label>
          <input v-model.number="form.task_timeout" type="number" min="60" step="60" class="form-input" />
        </div>
      </div>
      <div class="form-actions">
        <button class="btn btn-primary" @click="save" :disabled="saving">
          {{ saving ? '保存中...' : '保存并生效' }}
        </button>
        <span v-if="saveMsg" class="save-msg">{{ saveMsg }}</span>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import {
  getDiagnostics,
  validateAllWorkflows,
  getSettings,
  updateSettings,
} from '../lib/api-services'

interface CheckItem {
  key: string
  name: string
  status: string
  message: string
  hint?: string
  details?: string[]
}

const loading = ref(false)
const wfLoading = ref(false)
const saving = ref(false)
const saveMsg = ref('')
const copyTip = ref('')
const reportText = ref('')
const ready = ref(false)
const summary = ref('')
const checks = ref<Record<string, any>>({})
const wfResult = ref<any>(null)

const form = ref({
  comfyui_url: '',
  ffmpeg_path: '',
  max_concurrent_local: 1,
  task_timeout: 1800,
})

const NAMES: Record<string, string> = {
  comfyui: 'ComfyUI 服务',
  ffmpeg: 'FFmpeg',
  system: '系统资源',
  models: '模型盘点',
  directories: '数据目录',
  disk: '磁盘空间',
  dependencies: 'Python 依赖',
  api_keys: '云端密钥',
}

function buildDetails(key: string, val: any): string[] {
  if (!val || typeof val !== 'object') return []
  if (key === 'comfyui' && val.status !== 'error') {
    const out: string[] = []
    if (val.version) out.push(`版本 ${val.version}`)
    if (val.device?.name) out.push(val.device.name)
    if (val.device?.vram_total_mb) {
      out.push(`显存 ${val.device.vram_free_mb ?? '?'} / ${val.device.vram_total_mb} MB 可用`)
    }
    if (val.queue) out.push(`队列 运行 ${val.queue.running || 0} / 等待 ${val.queue.pending || 0}`)
    return out
  }
  if (key === 'models' && val.counts) {
    return Object.entries(val.counts).map(([k, v]) => `${k} ${v}`)
  }
  return []
}

const checkItems = computed<CheckItem[]>(() => {
  return Object.entries(checks.value).map(([key, val]: [string, any]) => ({
    key,
    name: NAMES[key] || key,
    status: val?.status || 'warn',
    message: val?.message || '',
    hint: val?.hint || (val?.warnings && val.warnings[0]) || '',
    details: buildDetails(key, val),
  }))
})

function localReport() {
  const lines = [
    '柚绘环境体检报告',
    `生成时间：${new Date().toLocaleString()}`,
    `结论：${summary.value || ''}`,
    '',
  ]
  for (const item of checkItems.value) {
    lines.push(`[${statusText(item.status)}] ${item.name}：${item.message}`)
    if (item.hint) lines.push(`      提示：${item.hint}`)
  }
  return lines.join('\n')
}

async function copyReport() {
  const text = reportText.value || localReport()
  try {
    await navigator.clipboard.writeText(text)
    copyTip.value = '已复制'
  } catch {
    const ta = document.createElement('textarea')
    ta.value = text
    ta.style.position = 'fixed'
    ta.style.opacity = '0'
    document.body.appendChild(ta)
    ta.select()
    let ok: boolean
    try { ok = document.execCommand('copy') } catch { ok = false }
    document.body.removeChild(ta)
    copyTip.value = ok ? '已复制' : '复制失败'
  }
  window.setTimeout(() => { copyTip.value = '' }, 1800)
}

function statusText(status: string) {
  return status === 'ok' ? '正常' : status === 'warn' ? '注意' : '异常'
}

async function reload() {
  loading.value = true
  try {
    const data = await getDiagnostics()
    checks.value = data?.checks || {}
    ready.value = Boolean(data?.ready)
    summary.value = data?.summary || ''
    reportText.value = data?.report || ''
  } catch (e: any) {
    summary.value = `诊断请求失败：${e.message}`
    ready.value = false
  } finally {
    loading.value = false
  }
}

async function checkWorkflows() {
  wfLoading.value = true
  try {
    wfResult.value = await validateAllWorkflows(50)
  } catch (e: any) {
    wfResult.value = { checked: 0, invalid: 0, items: [], error: e.message }
  } finally {
    wfLoading.value = false
  }
}

async function loadSettings() {
  try {
    const data = await getSettings()
    form.value = {
      comfyui_url: data?.comfyui_url || '',
      ffmpeg_path: data?.ffmpeg_path || 'ffmpeg',
      max_concurrent_local: data?.max_concurrent_local || 1,
      task_timeout: data?.task_timeout || 1800,
    }
  } catch {
    /* 忽略：诊断仍可用 */
  }
}

async function save() {
  saving.value = true
  saveMsg.value = ''
  try {
    await updateSettings({ ...form.value })
    saveMsg.value = '已保存，重新检测中…'
    await reload()
    saveMsg.value = '已保存并生效'
  } catch (e: any) {
    saveMsg.value = `保存失败：${e.message}`
  } finally {
    saving.value = false
  }
}

onMounted(() => {
  loadSettings()
  reload()
})
</script>

<style scoped>
.env-diag {
  display: flex;
  flex-direction: column;
  gap: 16px;
}
.diag-head {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 12px;
}
.diag-actions {
  display: flex;
  gap: 8px;
  flex-shrink: 0;
}
.diag-summary {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 12px;
  border-radius: 8px;
  font-size: 13px;
}
.diag-summary.ok {
  background: rgba(138, 174, 60, 0.12);
  color: #4d6b13;
}
.diag-summary.bad {
  background: rgba(220, 100, 100, 0.12);
  color: #a33;
}
.dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: currentColor;
}
.check-list {
  display: flex;
  flex-direction: column;
  border: 1px solid var(--color-border, #e6e6e6);
  border-radius: 10px;
  overflow: hidden;
}
.check-row {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  padding: 10px 14px;
  border-bottom: 1px solid var(--color-border, #f0f0f0);
  font-size: 13px;
}
.check-row:last-child {
  border-bottom: none;
}
.check-main {
  display: flex;
  gap: 10px;
  min-width: 0;
}
.check-name {
  font-weight: 600;
  flex-shrink: 0;
}
.check-msg {
  opacity: 0.8;
  word-break: break-all;
}
.check-text {
  display: flex;
  flex-direction: column;
  gap: 5px;
  min-width: 0;
}
.check-details {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
}
.check-detail {
  font-size: 11px;
  padding: 1px 7px;
  border-radius: 999px;
  background: rgba(128, 128, 128, 0.13);
  opacity: 0.85;
  white-space: nowrap;
}
.check-side {
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  gap: 2px;
  flex-shrink: 0;
  max-width: 45%;
}
.badge {
  font-size: 11px;
  padding: 1px 8px;
  border-radius: 10px;
  background: rgba(128, 128, 128, 0.15);
}
.badge.ok {
  background: rgba(138, 174, 60, 0.18);
  color: #4d6b13;
}
.badge.error {
  background: rgba(220, 100, 100, 0.18);
  color: #a33;
}
.check-hint {
  font-size: 11px;
  opacity: 0.6;
  text-align: right;
}
.empty {
  padding: 16px;
  text-align: center;
  opacity: 0.6;
  font-size: 13px;
}
.wf-result {
  border: 1px solid var(--color-border, #e6e6e6);
  border-radius: 10px;
  padding: 12px 14px;
  font-size: 13px;
}
.wf-title {
  font-weight: 600;
  margin-bottom: 8px;
}
.wf-item {
  padding: 6px 0;
  border-top: 1px dashed var(--color-border, #eee);
}
.wf-file {
  font-family: monospace;
  font-size: 12px;
  opacity: 0.75;
}
.wf-issue {
  color: #a33;
  font-size: 12px;
  margin-top: 2px;
}
.wf-hint {
  color: #888;
}
.wf-ok {
  color: #4d6b13;
}
.diag-settings {
  border-top: 1px solid var(--color-border, #eee);
  padding-top: 12px;
}
.sub-title {
  font-size: 14px;
  margin: 0 0 10px;
}
.form-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(220px, 1fr));
  gap: 12px;
}
.form-item {
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.form-label {
  font-size: 12px;
  opacity: 0.7;
}
.form-input {
  padding: 6px 10px;
  border: 1px solid var(--color-border, #ddd);
  border-radius: 6px;
  font-size: 13px;
  background: transparent;
  color: inherit;
}
.form-actions {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-top: 12px;
}
.save-msg {
  font-size: 12px;
  color: #4d6b13;
}
</style>
