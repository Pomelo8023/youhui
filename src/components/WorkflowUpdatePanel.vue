<template>
  <div class="workflow-update-panel">
    <div class="wup-header">
      <div class="wup-title">
        <span v-html="getIconSvg('download', 18, '#8AAE3C')"></span>
        <span>工作流仓库更新</span>
      </div>
      <button class="wup-btn primary" :disabled="checking || applying" @click="manualCheck">
        <span v-if="checking" v-html="getIconSvg('refresh', 13)"></span>
        <span v-else v-html="getIconSvg('refresh', 13)"></span>
        <span>{{ checking ? '检查中…' : '检查更新' }}</span>
      </button>
    </div>

    <p class="wup-desc">
      只自动更新官方内置和官方收录模板，不碰你导入或改过的模板；缺模型/节点或版本不兼容时保留旧版并挂起。关闭“自动应用”后，检查到的更新会先列在“可用更新”里，由你手动点击应用。
    </p>

    <div class="wup-card">
      <div class="wup-row">
        <span class="wup-label">更新源</span>
        <span class="wup-value">{{ sourceText }}</span>
      </div>
      <div class="wup-row">
        <span class="wup-label">上次检查</span>
        <span class="wup-value">{{ formatTime(status?.last_check_at) || '尚未检查' }}</span>
      </div>
      <div class="wup-row">
        <span class="wup-label">最近成功</span>
        <span class="wup-value">{{ formatTime(status?.last_success_at) || '—' }}</span>
      </div>
      <div class="wup-row" v-if="status?.installed_count">
        <span class="wup-label">已接管</span>
        <span class="wup-value">{{ status.installed_count }} 个模板（社区 {{ status.community_installed?.length || 0 }} 个）</span>
      </div>
      <div class="wup-error" v-if="status?.last_error">
        <span v-html="getIconSvg('alert', 14)"></span>
        <span>{{ status.last_error }}<template v-if="status?.next_retry_at">（下次自动重试：{{ formatTime(status.next_retry_at) }}）</template></span>
      </div>
    </div>

    <div class="wup-prefs">
      <label class="wup-check">
        <input type="checkbox" :checked="status?.preferences?.auto_check !== false" :disabled="savingPrefs" @change="togglePref('auto_check', $event)" />
        <span>启动 / 回前台自动检查</span>
      </label>
      <label class="wup-check">
        <input type="checkbox" :checked="status?.preferences?.auto_apply !== false" :disabled="savingPrefs" @change="togglePref('auto_apply', $event)" />
        <span>通过校验后自动应用</span>
      </label>
    </div>

    <div class="wup-section" v-if="availableUpdates.length">
      <div class="wup-section-title">
        可用更新（{{ availableUpdates.length }}）
        <button class="wup-link" :disabled="applying || checking" @click="applyUpdates">{{ applying ? '更新中…' : '立即更新' }}</button>
      </div>
      <div v-for="item in availableUpdates" :key="item.id" class="wup-item available">
        <div class="wup-item-main">
          <strong>{{ item.name || item.id }}</strong>
          <span class="wup-version">{{ item.current_version ? `v${item.current_version} → v${item.version}` : `v${item.version}` }}</span>
          <span class="wup-badge">{{ item.category_label || item.category || '未分类' }}</span>
          <span class="wup-badge author" v-if="item.author">{{ item.author }}</span>
        </div>
        <div class="wup-item-detail" v-if="item.changelog">{{ item.changelog }}</div>
      </div>
    </div>

    <div class="wup-section" v-if="pending.length">
      <div class="wup-section-title">
        待启用（{{ pending.length }}）
        <button class="wup-link" :disabled="applying || checking" @click="applyUpdates">{{ applying ? '检查中…' : '重新检查依赖' }}</button>
      </div>
      <div v-for="item in pending" :key="item.id" class="wup-item pending">
        <div class="wup-item-main">
          <strong>{{ item.name || item.id }}</strong>
          <span class="wup-version">v{{ item.version }}</span>
          <span class="wup-badge">{{ item.category_label || item.category }}</span>
          <span class="wup-badge author" v-if="item.author">{{ item.author }}</span>
        </div>
        <div class="wup-item-detail">
          {{ item.detail || '依赖尚未满足' }}
          <template v-if="item.missing_models?.length">；缺模型：{{ item.missing_models.slice(0, 3).join('、') }}{{ item.missing_models.length > 3 ? ' 等' : '' }}</template>
          <template v-if="item.missing_nodes?.length">；缺节点：{{ item.missing_nodes.slice(0, 3).join('、') }}{{ item.missing_nodes.length > 3 ? ' 等' : '' }}</template>
        </div>
      </div>
    </div>

    <div class="wup-section" v-if="recentUpdates.length">
      <div class="wup-section-title">
        最近更新（{{ recentUpdates.length }}）
        <button class="wup-link" :disabled="busy" @click="rollbackAll">全部回滚</button>
      </div>
      <div v-for="item in recentUpdates" :key="item.id + (item.new_version || '')" class="wup-item">
        <div class="wup-item-main">
          <strong>{{ item.name || item.id }}</strong>
          <span class="wup-version">
            {{ item.old_version ? `v${item.old_version} → v${item.new_version}` : `v${item.new_version}` }}
          </span>
          <span class="wup-badge">{{ item.category_label || item.category || '未分类' }}</span>
          <span class="wup-badge author" v-if="item.author">{{ item.author }}</span>
        </div>
      </div>
    </div>

    <div class="wup-section" v-if="rollbackAvailable.length">
      <div class="wup-section-title">可单独回滚旧版（{{ rollbackAvailable.length }}）</div>
      <div v-for="item in rollbackAvailable" :key="item.id" class="wup-item">
        <div class="wup-item-main">
          <strong>{{ item.name || item.id }}</strong>
          <span class="wup-version">当前 v{{ item.current_version || '?' }} / 备份 v{{ item.backup_version || '?' }}</span>
          <button class="wup-link" :disabled="busy" @click="rollbackOne(item.id)">回滚</button>
        </div>
      </div>
    </div>

    <div class="wup-empty" v-if="!availableUpdates.length && !pending.length && !recentUpdates.length && !rollbackAvailable.length">
      暂无更新记录，点击「检查更新」从仓库拉取最新模板清单。
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { getIconSvg } from '../assets/icons'
import { toast } from '../lib/toast'
import {
  getWorkflowUpdateStatus,
  checkWorkflowUpdates,
  rollbackWorkflowUpdates,
  updateWorkflowUpdatePreferences,
} from '../lib/api-services'

const emit = defineEmits<{ (e: 'updated'): void }>()

const status = ref<any>(null)
const checking = ref(false)
const applying = ref(false)
const busy = ref(false)
const savingPrefs = ref(false)

const availableUpdates = computed(() => status.value?.last_result?.available || [])
const pending = computed(() => status.value?.pending || [])
const recentUpdates = computed(() => status.value?.recent_updates || [])
const rollbackAvailable = computed(() => status.value?.rollback_available || [])
const sourceText = computed(() => {
  const s = status.value?.source
  return s ? `${s.repo} · ${s.branch}` : 'Pomelo8023/youhui · main'
})

function formatTime(value?: string | null): string {
  if (!value) return ''
  const d = new Date(value)
  if (Number.isNaN(d.getTime())) return String(value)
  return d.toLocaleString('zh-CN', { hour12: false })
}

async function loadStatus() {
  try {
    status.value = await getWorkflowUpdateStatus()
  } catch (e: any) {
    console.warn('读取工作流更新状态失败:', e)
  }
}

function showUpdateResult(result: any) {
  if (result?.success === false) {
    toast.error('检查更新失败', result.error || result.message || '')
    return
  }
  const updated = result?.updated?.length || 0
  const availableCount = result?.available?.length || 0
  const pendingCount = result?.pending?.length || 0
  const failed = result?.failed?.length || 0
  if (updated > 0) {
    toast.success(`已更新 ${updated} 个工作流模板`)
    emit('updated')
  } else if (availableCount > 0) {
    toast.info(`发现 ${availableCount} 个可用更新，点击「立即更新」应用`)
  } else if (pendingCount > 0) {
    toast.info(`有 ${pendingCount} 个更新待满足依赖后启用`)
  } else if (failed > 0) {
    toast.warning(`检查完成，${failed} 个模板未通过校验`)
  } else {
    toast.info(result?.message || '工作流已是最新')
  }
}

async function manualCheck() {
  if (checking.value || applying.value) return
  checking.value = true
  try {
    // 不显式传 apply：由后端按“通过校验后自动应用”偏好决定，
    // 关闭自动应用时只列出可用更新，不会偷偷替换
    const result = await checkWorkflowUpdates({ trigger: 'manual', force: true })
    showUpdateResult(result)
  } catch (e: any) {
    toast.error('检查更新失败', e?.message || '')
  } finally {
    checking.value = false
    await loadStatus()
  }
}

async function applyUpdates() {
  if (applying.value || checking.value) return
  applying.value = true
  try {
    const result = await checkWorkflowUpdates({ trigger: 'manual', apply: true, force: true })
    showUpdateResult(result)
  } catch (e: any) {
    toast.error('应用更新失败', e?.message || '')
  } finally {
    applying.value = false
    await loadStatus()
  }
}

async function togglePref(key: 'auto_check' | 'auto_apply', event: Event) {
  const checked = (event.target as HTMLInputElement).checked
  savingPrefs.value = true
  try {
    const res = await updateWorkflowUpdatePreferences({ [key]: checked })
    status.value = res?.success ? res : await getWorkflowUpdateStatus()
  } catch (e: any) {
    toast.error('保存更新设置失败', e?.message || '')
    await loadStatus()
  } finally {
    savingPrefs.value = false
  }
}

async function rollbackOne(templateId: string) {
  if (busy.value) return
  busy.value = true
  try {
    const res = await rollbackWorkflowUpdates(templateId)
    if (res?.success === false) toast.error('回滚失败', res.error || '')
    else {
      toast.success('已回滚到上一版')
      emit('updated')
    }
  } catch (e: any) {
    toast.error('回滚失败', e?.message || '')
  } finally {
    busy.value = false
    await loadStatus()
  }
}

async function rollbackAll() {
  if (busy.value) return
  busy.value = true
  try {
    const res = await rollbackWorkflowUpdates()
    if (res?.success === false) toast.error('回滚失败', res.error || '')
    else {
      toast.success('已回滚最近一次更新')
      emit('updated')
    }
  } catch (e: any) {
    toast.error('回滚失败', e?.message || '')
  } finally {
    busy.value = false
    await loadStatus()
  }
}

function onExternalUpdate() {
  void loadStatus()
  emit('updated')
}

onMounted(() => {
  void loadStatus()
  window.addEventListener('youhui:workflows-updated', onExternalUpdate)
})

onUnmounted(() => {
  window.removeEventListener('youhui:workflows-updated', onExternalUpdate)
})
</script>

<style scoped>
.workflow-update-panel { margin-bottom: 18px; padding: 16px; background: #FFFFFF; border: 1px solid #E8EDE0; border-radius: 12px; }
.wup-header { display: flex; align-items: center; justify-content: space-between; gap: 12px; }
.wup-title { display: flex; align-items: center; gap: 8px; font-size: 15px; font-weight: 700; color: #2C3323; }
.wup-desc { margin: 8px 0 12px; font-size: 12px; line-height: 1.6; color: #8A9278; }
.wup-btn { display: inline-flex; align-items: center; gap: 6px; padding: 7px 12px; border-radius: 8px; border: 1px solid #E0E7D5; background: #FFFFFF; color: #2C3323; font-size: 12px; cursor: pointer; }
.wup-btn.primary { border-color: #8AAE3C; color: #4A6320; background: #F5F8EE; font-weight: 600; }
.wup-btn:disabled { opacity: 0.6; cursor: not-allowed; }
.wup-card { padding: 10px 12px; border-radius: 8px; background: #F5F7F2; border: 1px solid #E8EDE0; }
.wup-row { display: flex; gap: 12px; padding: 3px 0; font-size: 12px; }
.wup-label { width: 70px; flex: none; color: #8A9278; }
.wup-value { color: #2C3323; word-break: break-all; }
.wup-error { display: flex; gap: 6px; margin-top: 6px; padding-top: 6px; border-top: 1px dashed #E0D5C5; color: #C25E1A; font-size: 12px; }
.wup-prefs { display: flex; flex-wrap: wrap; gap: 14px; margin: 12px 0; }
.wup-check { display: inline-flex; align-items: center; gap: 6px; font-size: 12px; color: #2C3323; cursor: pointer; }
.wup-section { margin-top: 12px; }
.wup-section-title { display: flex; align-items: center; justify-content: space-between; margin-bottom: 6px; font-size: 12px; font-weight: 600; color: #5A6547; }
.wup-item { padding: 8px 10px; border-radius: 8px; background: #FAFBF8; border: 1px solid #EDF1E6; margin-bottom: 6px; }
.wup-item.available { border-color: #CFE0B0; background: #F8FBF3; }
.wup-item.pending { border-color: #F0DDB7; background: #FFF9EE; }
.wup-item-main { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; font-size: 12px; color: #2C3323; }
.wup-item-detail { margin-top: 4px; font-size: 11px; color: #9A7A3A; line-height: 1.5; }
.wup-version { color: #4A6320; }
.wup-badge { padding: 1px 6px; border-radius: 4px; background: rgba(138, 174, 60, 0.12); color: #4A6320; font-size: 10px; }
.wup-badge.author { background: rgba(120, 140, 170, 0.12); color: #4B5F7A; }
.wup-link { border: none; background: transparent; color: #4A6320; font-size: 11px; cursor: pointer; text-decoration: underline; }
.wup-link:disabled { opacity: 0.5; cursor: not-allowed; }
.wup-empty { padding: 12px 0 2px; font-size: 12px; color: #8A9278; }
</style>