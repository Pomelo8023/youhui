<template>
  <div class="upload-manager">
    <!-- 上传类型Tab -->
    <div class="upload-tabs">
      <button
        v-for="tab in tabs"
        :key="tab.key"
        class="upload-tab"
        :class="{ active: activeTab === tab.key }"
        @click="activeTab = tab.key"
      >
        <span v-html="getIcon(tab.icon, 16)"></span>
        <span>{{ tab.label }}</span>
      </button>
    </div>

    <!-- 工作流上传 -->
    <div v-if="activeTab === 'workflow'" class="upload-content">
      <div class="upload-area" @click="triggerUpload('workflow')" @dragover.prevent @drop.prevent="handleDrop($event, 'workflow')">
        <div class="upload-icon">
          <span v-html="getIcon('upload', 48, '#8AAE3C')"></span>
        </div>
        <h3>拖拽工作流文件到这里</h3>
        <p>或点击选择文件（支持JSON格式）</p>
        <input ref="workflowInput" type="file" accept=".json" class="hidden-input" @change="handleFileSelect($event, 'workflow')" />
      </div>

      <!-- 上传参数 -->
      <div class="upload-params">
        <div class="param-item">
          <label>模板ID（可选）</label>
          <input v-model="workflowParams.template_id" type="text" placeholder="留空自动生成" />
        </div>
        <div class="param-item">
          <label>模型ID（可选）</label>
          <input v-model="workflowParams.model_id" type="text" placeholder="如：minimax-h3-local" />
        </div>
      </div>

      <!-- 已上传列表 -->
      <div class="uploaded-list">
        <h4>已上传工作流（{{ uploadedWorkflows.length }}）</h4>
        <div v-if="loadingWorkflows" class="loading">加载中...</div>
        <div v-else-if="uploadedWorkflows.length === 0" class="empty">暂无上传的工作流</div>
        <div v-else class="list-items">
          <div v-for="item in uploadedWorkflows" :key="item.id" class="list-item">
            <span v-html="getIcon('file', 16)"></span>
            <div class="item-info">
              <span class="item-name">{{ item.name }}</span>
              <span class="item-meta">{{ item.model_id || '未指定模型' }} · {{ formatSize(item.size) }}</span>
            </div>
          </div>
        </div>
      </div>
    </div>

    <!-- 插件上传 -->
    <div v-if="activeTab === 'plugin'" class="upload-content">
      <div class="upload-area" @click="triggerUpload('plugin')" @dragover.prevent @drop.prevent="handleDrop($event, 'plugin')">
        <div class="upload-icon">
          <span v-html="getIcon('folder', 48, '#8AAE3C')"></span>
        </div>
        <h3>拖拽插件包到这里</h3>
        <p>或点击选择文件（支持ZIP格式）</p>
        <input ref="pluginInput" type="file" accept=".zip" class="hidden-input" @change="handleFileSelect($event, 'plugin')" />
      </div>

      <!-- 上传参数 -->
      <div class="upload-params">
        <p class="upload-note">
          插件与模型上传仅允许在本机确认后执行，手机/局域网设备无法调用。插件依赖出于安全考虑不再自动安装，请使用 ComfyUI 的 Python 手动安装 requirements.txt。
        </p>
      </div>

      <!-- 已安装列表 -->
      <div class="uploaded-list">
        <h4>已安装插件（{{ installedPlugins.length }}）</h4>
        <div v-if="loadingPlugins" class="loading">加载中...</div>
        <div v-else-if="installedPlugins.length === 0" class="empty">暂无已安装插件</div>
        <div v-else class="list-items">
          <div v-for="item in installedPlugins" :key="item.name" class="list-item">
            <span v-html="getIcon('folder', 16)"></span>
            <div class="item-info">
              <span class="item-name">{{ item.name }}</span>
              <span class="item-meta">
                {{ item.has_init ? '有效插件' : '缺少__init__.py' }}
                {{ item.has_requirements ? ' · 有依赖' : '' }}
              </span>
            </div>
          </div>
        </div>
      </div>
    </div>

    <!-- 模型上传 -->
    <div v-if="activeTab === 'model'" class="upload-content">
      <div class="upload-area" @click="triggerUpload('model')" @dragover.prevent @drop.prevent="handleDrop($event, 'model')">
        <div class="upload-icon">
          <span v-html="getIcon('zap', 48, '#8AAE3C')"></span>
        </div>
        <h3>拖拽模型文件到这里</h3>
        <p>或点击选择文件（支持 .safetensors .gguf .onnx 安全格式）</p>
        <input ref="modelInput" type="file" accept=".safetensors,.gguf,.onnx" class="hidden-input" @change="handleFileSelect($event, 'model')" />
      </div>

      <!-- 上传参数 -->
      <div class="upload-params">
        <div class="param-item">
          <label>模型类型</label>
          <select v-model="modelParams.model_type">
            <option v-for="t in modelTypes" :key="t" :value="t">{{ t }}</option>
          </select>
        </div>
        <div class="param-item">
          <label>子目录（可选）</label>
          <input v-model="modelParams.subfolder" type="text" placeholder="如：MiniMax-H3" />
        </div>
      </div>

      <!-- 已安装列表 -->
      <div class="uploaded-list">
        <h4>已安装模型（{{ totalModels }}）</h4>
        <div v-if="loadingModels" class="loading">加载中...</div>
        <div v-else-if="totalModels === 0" class="empty">暂无已安装模型</div>
        <div v-else class="model-groups">
          <div v-for="(models, type) in installedModels" :key="type" class="model-group">
            <h5>{{ type }}（{{ models.length }}）</h5>
            <div class="list-items">
              <div v-for="item in models" :key="item.path" class="list-item">
                <span v-html="getIcon('zap', 16)"></span>
                <div class="item-info">
                  <span class="item-name">{{ item.name }}</span>
                  <span class="item-meta">{{ item.size_mb }} MB</span>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>

    <!-- 上传进度弹窗 -->
    <div v-if="uploading" class="upload-progress-modal">
      <div class="progress-content">
        <h3>正在上传...</h3>
        <div class="progress-bar">
          <div class="progress-fill" :style="{ width: uploadProgress + '%' }"></div>
        </div>
        <p>{{ uploadProgress }}%</p>
        <p class="upload-filename">{{ currentUploadFile }}</p>
      </div>
    </div>

    <!-- 结果提示 -->
    <div v-if="resultMessage" class="result-toast" :class="{ success: resultSuccess, error: !resultSuccess }">
      {{ resultMessage }}
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted, onUnmounted } from 'vue'
import { API_BASE_URL, WS_BASE_URL, apiFetch } from '../lib/api-base'
import { getIconSvg } from '../assets/icons'

const API_BASE = API_BASE_URL

// Tab配置
const tabs = [
  { key: 'workflow', label: '工作流', icon: 'file' },
  { key: 'plugin', label: '插件', icon: 'folder' },
  { key: 'model', label: '模型', icon: 'zap' },
]

const activeTab = ref('workflow')

// 上传状态
const uploading = ref(false)
const uploadProgress = ref(0)
const currentUploadFile = ref('')
const resultMessage = ref('')
let messageTimer: ReturnType<typeof setTimeout> | null = null
const resultSuccess = ref(true)

// 文件输入引用
const workflowInput = ref<HTMLInputElement>()
const pluginInput = ref<HTMLInputElement>()
const modelInput = ref<HTMLInputElement>()

// 上传参数
const workflowParams = ref({ template_id: '', model_id: '' })
const modelParams = ref({ model_type: 'checkpoint', subfolder: '' })
const ADMIN_CONFIRM_HEADER = 'X-Youhui-Admin-Confirm'

// 已上传/已安装列表
const uploadedWorkflows = ref<any[]>([])
const installedPlugins = ref<any[]>([])
const installedModels = ref<Record<string, any[]>>({})
const totalModels = ref(0)
const modelTypes = ref<string[]>([])

// 加载状态
const loadingWorkflows = ref(false)
const loadingPlugins = ref(false)
const loadingModels = ref(false)

function getIcon(name: string, size: number = 20, color: string = 'currentColor') {
  return getIconSvg(name, size, color)
}

function formatSize(bytes: number): string {
  if (bytes < 1024) return bytes + ' B'
  if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + ' KB'
  return (bytes / (1024 * 1024)).toFixed(1) + ' MB'
}

function triggerUpload(type: string) {
  if (type === 'workflow') workflowInput.value?.click()
  if (type === 'plugin') pluginInput.value?.click()
  if (type === 'model') modelInput.value?.click()
}

function handleDrop(e: DragEvent, type: string) {
  const files = e.dataTransfer?.files
  if (files && files.length > 0) {
    uploadFile(files[0], type)
  }
}

function handleFileSelect(e: Event, type: string) {
  const input = e.target as HTMLInputElement
  if (input.files && input.files.length > 0) {
    uploadFile(input.files[0], type)
  }
}

async function uploadFile(file: File, type: string) {
  if (type === 'plugin' || type === 'model') {
    const label = type === 'plugin' ? '插件' : '模型'
    const ok = window.confirm(
      `此操作会写入本机 ComfyUI 的${label}目录，并可能在该进程加载时执行代码/反序列化数据。\n仅确认文件来源可信时继续。是否继续？`
    )
    if (!ok) {
      if (type === 'plugin' && pluginInput.value) pluginInput.value.value = ''
      if (type === 'model' && modelInput.value) modelInput.value.value = ''
      return
    }
  }

  uploading.value = true
  uploadProgress.value = 0
  currentUploadFile.value = file.name

  try {
    const formData = new FormData()
    formData.append('file', file)

    let url = ''
    if (type === 'workflow') {
      url = `${API_BASE}/upload/workflow`
      if (workflowParams.value.template_id) formData.append('template_id', workflowParams.value.template_id)
      if (workflowParams.value.model_id) formData.append('model_id', workflowParams.value.model_id)
    } else if (type === 'plugin') {
      url = `${API_BASE}/upload/plugin`
      formData.append('auto_install_deps', 'false')
    } else if (type === 'model') {
      url = `${API_BASE}/upload/model`
      formData.append('model_type', modelParams.value.model_type)
      if (modelParams.value.subfolder) formData.append('subfolder', modelParams.value.subfolder)
    }

    // 使用XMLHttpRequest以支持进度
    const xhr = new XMLHttpRequest()
    xhr.open('POST', url)
    if (type === 'plugin' || type === 'model') {
      xhr.setRequestHeader(ADMIN_CONFIRM_HEADER, '1')
    }

    xhr.upload.onprogress = (e) => {
      if (e.lengthComputable) {
        uploadProgress.value = Math.round((e.loaded / e.total) * 100)
      }
    }

    const response = await new Promise<{ status: number; data: any }>((resolve, reject) => {
      xhr.onload = () => {
        try {
          resolve({ status: xhr.status, data: JSON.parse(xhr.responseText) })
        } catch (e: any) {
          reject(e)
        }
      }
      xhr.onerror = () => reject(new Error('上传失败'))
      xhr.send(formData)
    })
    const result = response.data || {}

    if (result.success) {
      resultSuccess.value = true
      resultMessage.value = result.message
      // 刷新列表
      if (type === 'workflow') loadWorkflows()
      if (type === 'plugin') loadPlugins()
      if (type === 'model') loadModels()
    } else {
      resultSuccess.value = false
      resultMessage.value = result.message || result.detail || `上传失败 (${response.status})`
    }
  } catch (error: any) {
    resultSuccess.value = false
    resultMessage.value = `上传失败: ${error.message}`
  } finally {
    uploading.value = false
    uploadProgress.value = 0
    // 清空input
    if (workflowInput.value) workflowInput.value.value = ''
    if (pluginInput.value) pluginInput.value.value = ''
    if (modelInput.value) modelInput.value.value = ''
    // 3秒后隐藏提示
    if (messageTimer) clearTimeout(messageTimer)
messageTimer = setTimeout(() => { resultMessage.value = ''; messageTimer = null }, 3000)
  }
}

async function loadWorkflows() {
  loadingWorkflows.value = true
  try {
    const res = await apiFetch(`${API_BASE}/upload/workflows`)
    const data = await res.json()
    if (data.success) {
      uploadedWorkflows.value = data.data.workflows || []
    }
  } catch (e: any) {
    console.error('加载工作流列表失败', e)
  } finally {
    loadingWorkflows.value = false
  }
}

async function loadPlugins() {
  loadingPlugins.value = true
  try {
    const res = await apiFetch(`${API_BASE}/upload/plugins`)
    const data = await res.json()
    if (data.success) {
      installedPlugins.value = data.data.plugins || []
    }
  } catch (e: any) {
    console.error('加载插件列表失败', e)
  } finally {
    loadingPlugins.value = false
  }
}

async function loadModels() {
  loadingModels.value = true
  try {
    const res = await apiFetch(`${API_BASE}/upload/models`)
    const data = await res.json()
    if (data.success) {
      installedModels.value = data.data.models || {}
      totalModels.value = data.data.total || 0
    }
  } catch (e: any) {
    console.error('加载模型列表失败', e)
  } finally {
    loadingModels.value = false
  }
}

async function loadModelTypes() {
  try {
    const res = await apiFetch(`${API_BASE}/upload/model-types`)
    const data = await res.json()
    if (data.success) {
      modelTypes.value = data.data.types || []
    }
  } catch (e: any) {
    console.error('加载模型类型失败', e)
  }
}

onMounted(() => {
  loadWorkflows()
  loadPlugins()
  loadModels()
  loadModelTypes()
})

// 组件卸载时清理定时器
onUnmounted(() => {
  if (messageTimer) {
    clearTimeout(messageTimer)
    messageTimer = null
  }
})

</script>

<style scoped>
.upload-manager {
  padding: 20px;
}

.upload-tabs {
  display: flex;
  gap: 8px;
  margin-bottom: 20px;
  border-bottom: 2px solid #EDF0E5;
  padding-bottom: 0;
}

.upload-tab {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 10px 16px;
  border: none;
  background: transparent;
  color: #6B7280;
  font-size: 14px;
  font-weight: 500;
  cursor: pointer;
  border-bottom: 2px solid transparent;
  margin-bottom: -2px;
  transition: all 0.2s;
}

.upload-tab:hover {
  color: #8AAE3C;
}

.upload-tab.active {
  color: #8AAE3C;
  border-bottom-color: #8AAE3C;
}

.upload-content {
  display: flex;
  flex-direction: column;
  gap: 20px;
}

.upload-area {
  border: 2px dashed #D8E0C8;
  border-radius: 12px;
  padding: 40px;
  text-align: center;
  cursor: pointer;
  transition: all 0.2s;
  background: #FAFCF5;
}

.upload-area:hover {
  border-color: #8AAE3C;
  background: #F5F8EE;
}

.upload-icon {
  margin-bottom: 12px;
}

.upload-area h3 {
  margin: 0 0 8px 0;
  font-size: 16px;
  color: #2C3323;
}

.upload-area p {
  margin: 0;
  font-size: 13px;
  color: #9CA3AF;
}

.hidden-input {
  display: none;
}

.upload-params {
  display: flex;
  gap: 16px;
  flex-wrap: wrap;
}

.param-item {
  flex: 1;
  min-width: 200px;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.param-item label {
  font-size: 13px;
  font-weight: 500;
  color: #4B5563;
}

.param-item input,
.param-item select {
  padding: 8px 12px;
  border: 1px solid #D8E0C8;
  border-radius: 6px;
  font-size: 13px;
  background: #fff;
}

.checkbox-label {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 13px;
  color: #4B5563;
  cursor: pointer;
}

.uploaded-list {
  background: #fff;
  border: 1px solid #EDF0E5;
  border-radius: 8px;
  padding: 16px;
}

.uploaded-list h4 {
  margin: 0 0 12px 0;
  font-size: 14px;
  color: #2C3323;
}

.loading,
.empty {
  text-align: center;
  padding: 20px;
  color: #9CA3AF;
  font-size: 13px;
}

.list-items {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.list-item {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 12px;
  background: #F9FBF4;
  border-radius: 6px;
}

.item-info {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.item-name {
  font-size: 13px;
  font-weight: 500;
  color: #2C3323;
}

.item-meta {
  font-size: 11px;
  color: #9CA3AF;
}

.model-groups {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.model-group h5 {
  margin: 0 0 8px 0;
  font-size: 13px;
  color: #6B7280;
  text-transform: uppercase;
}

.upload-progress-modal {
  position: fixed;
  top: 0;
  left: 0;
  right: 0;
  bottom: 0;
  background: rgba(0, 0, 0, 0.5);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 1000;
}

.progress-content {
  background: #fff;
  padding: 30px;
  border-radius: 12px;
  text-align: center;
  min-width: 300px;
}

.progress-content h3 {
  margin: 0 0 16px 0;
  font-size: 16px;
  color: #2C3323;
}

.progress-bar {
  width: 100%;
  height: 8px;
  background: #EDF0E5;
  border-radius: 4px;
  overflow: hidden;
  margin-bottom: 8px;
}

.progress-fill {
  height: 100%;
  background: linear-gradient(90deg, #8AAE3C, #6B8A2E);
  transition: width 0.3s;
}

.progress-content p {
  margin: 4px 0;
  font-size: 13px;
  color: #6B7280;
}

.upload-filename {
  font-size: 12px !important;
  color: #9CA3AF !important;
  word-break: break-all;
}

.result-toast {
  position: fixed;
  top: 20px;
  right: 20px;
  padding: 12px 20px;
  border-radius: 8px;
  font-size: 14px;
  z-index: 1001;
  animation: slideIn 0.3s ease;
}

.result-toast.success {
  background: #EDF2E3;
  color: #4B5F1F;
  border: 1px solid #8AAE3C;
}

.result-toast.error {
  background: #FEE2E2;
  color: #991B1B;
  border: 1px solid #EF4444;
}

@keyframes slideIn {
  from {
    transform: translateX(100%);
    opacity: 0;
  }
  to {
    transform: translateX(0);
    opacity: 1;
  }
}
</style>
