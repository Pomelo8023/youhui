<template>
  <div class="model-manager">
    <!-- 页面标题 -->
    <div class="page-header">
      <h2 class="page-title">模型管理</h2>
      <p class="page-desc">全自动添加模型，只需要填配置+传工作流，不需要写代码</p>
      <button class="btn-primary" @click="showAddModal = true">
        <span class="btn-icon">+</span>
        添加新模型
      </button>
    </div>

    <!-- 模型列表 -->
    <div class="model-list" v-if="models.length > 0">
      <div class="model-card" v-for="model in models" :key="model.id">
        <div class="model-card-header">
          <div class="model-icon" :class="model.type">
            {{ model.type === 'local' ? '本地' : '云端' }}
          </div>
          <div class="model-info">
            <h3 class="model-name">{{ model.name }}</h3>
            <p class="model-id">{{ model.id }}</p>
          </div>
          <div class="model-status" :class="model.enabled ? 'enabled' : 'disabled'">
            {{ model.enabled ? '已启用' : '已禁用' }}
          </div>
        </div>
        <div class="model-card-body">
          <p class="model-desc">{{ model.description || '暂无描述' }}</p>
          <div class="model-meta">
            <span class="meta-item">适配器: {{ model.adapter_type || 'generic' }}</span>
            <span class="meta-item" v-if="model.workflow_template">工作流: 已配置</span>
            <span class="meta-item" v-else-if="model.type === 'local'">工作流: 未配置</span>
          </div>
        </div>
        <div class="model-card-footer">
          <button class="btn-small" @click="exportModel(model.id)">导出</button>
          <button class="btn-small" @click="testModel(model.id)">测试连接</button>
          <button class="btn-small" @click="editModel(model)">编辑</button>
          <button class="btn-small" v-if="model.type === 'local'" @click="openWorkflowManager(model)">管理工作流</button>
          <button class="btn-small btn-danger" @click="deleteModel(model.id)">删除</button>
        </div>
      </div>
    </div>

    <!-- 预置模型库：始终展示，自建模型在上面 -->
    <div class="builtin-section">
      <h3 style="margin-bottom: 8px;">预置模型库（{{ builtinModels.length }} 个模型）</h3>
      <p class="builtin-desc">
        {{ models.length > 0 ? '以上为自建模型，下面是系统按工作流模板自动注册的预置模型' : '以下为系统预置模型，点击可查看详情和下载链接' }}
      </p>
      <div class="builtin-models-grid">
        <div class="builtin-model-card" v-for="m in builtinModels" :key="m.id" @click="selectBuiltinModel(m)">
          <div class="builtin-model-icon" :class="m.category">{{ m.category === 'video' ? '视频' : m.category === 'image' ? '图片' : m.category === 'digital_human' ? '数字人' : '音频' }}</div>
          <div class="builtin-model-info">
            <h4>{{ m.name }}</h4>
            <span class="builtin-model-id">{{ m.id }}</span>
          </div>
          <div class="builtin-model-status">预置</div>
        </div>
      </div>
    </div>

    <!-- 模型详情弹窗 -->
    <div class="modal-overlay" v-if="selectedBuiltinModel" @click.self="selectedBuiltinModel = null">
      <div class="modal" style="max-width: 500px;">
        <div class="modal-header">
          <h3>{{ selectedBuiltinModel.name }}</h3>
          <button class="modal-close" @click="selectedBuiltinModel = null">×</button>
        </div>
        <div class="modal-body">
          <div class="form-group">
            <label>模型ID</label>
            <input type="text" :value="selectedBuiltinModel.id" readonly />
          </div>
          <div class="form-group">
            <label>类型</label>
            <input type="text" :value="selectedBuiltinModel.category" readonly />
          </div>
          <div class="form-group">
            <label>下载来源</label>
            <p class="mm-hint">推荐从 ModelScope（魔塔）下载，搜索模型ID即可找到对应文件</p>
            <a href="https://modelscope.cn/models" target="_blank" style="color: #8AAE3C; text-decoration: underline;">前往 ModelScope 下载</a>
          </div>
          <div class="form-group">
            <label>工作流</label>
            <p class="mm-hint">系统已预置该模型的工作流模板，在工具箱-工作流库中查看</p>
          </div>
        </div>
        <div class="modal-footer">
          <button class="btn-primary" @click="selectedBuiltinModel = null">关闭</button>
        </div>
      </div>
    </div>

    <!-- 添加/编辑模型弹窗 -->
    <div class="modal-overlay" v-if="showAddModal" @click.self="showAddModal = false">
      <div class="modal">
        <div class="modal-header">
          <h3>{{ editingModel ? '编辑模型' : '添加新模型' }}</h3>
          <button class="modal-close" @click="showAddModal = false">×</button>
        </div>
        <div class="modal-body">
          <!-- 基本信息 -->
          <div class="form-section">
            <h4 class="section-title">基本信息</h4>
            <div class="form-row">
              <div class="form-group">
                <label>模型ID *</label>
                <input type="text" v-model="form.id" placeholder="如: my-model" :disabled="!!editingModel" />
              </div>
              <div class="form-group">
                <label>模型名称 *</label>
                <input type="text" v-model="form.name" placeholder="如: 我的模型" />
              </div>
            </div>
            <div class="form-row">
              <div class="form-group">
                <label>模型类型 *</label>
                <select v-model="form.type">
                  <option value="local">本地模型 (ComfyUI)</option>
                  <option value="cloud">云端模型 (API)</option>
                </select>
              </div>
              <div class="form-group">
                <label>输出类型</label>
                <select v-model="form.output_type">
                  <option value="video">视频</option>
                  <option value="image">图片</option>
                  <option value="audio">音频</option>
                  <option value="text">文本</option>
                </select>
              </div>
              <div class="form-group">
                <label>适配器类型</label>
                <select v-model="form.adapter_type">
                  <option value="generic">通用适配器 (推荐)</option>
                  <option value="custom">自定义适配器 (高级)</option>
                </select>
              </div>
            </div>
            <div class="form-group">
              <label>模型描述</label>
              <textarea v-model="form.description" rows="2" placeholder="简单描述这个模型"></textarea>
            </div>
          </div>

          <!-- 本地模型配置 -->
          <div class="form-section" v-if="form.type === 'local'">
            <h4 class="section-title">本地模型配置</h4>
            <div class="form-group">
              <label>工作流模板路径</label>
              <input type="text" v-model="form.workflow_template" placeholder="如: workflow_templates/my-model/t2v.json" />
              <p class="form-hint">可以先留空，添加模型后再上传工作流模板</p>
            </div>
          </div>

          <!-- 云端模型配置 -->
          <div class="form-section" v-if="form.type === 'cloud'">
            <h4 class="section-title">云端模型配置</h4>
            <div class="form-group">
              <label>API地址</label>
              <input type="text" v-model="form.api_base" placeholder="如: https://api.example.com/v1" />
            </div>
            <div class="form-group">
              <label>API密钥</label>
              <input type="password" v-model="form.api_key" placeholder="输入API密钥" />
            </div>
            <div class="form-row">
              <div class="form-group">
                <label>接口协议</label>
                <select v-model="form.protocol">
                  <option value="auto">自动识别 (推荐)</option>
                  <option value="generic">通用异步接口 (/generate → 轮询)</option>
                  <option value="openai_images">OpenAI 兼容图片 (/images/generations)</option>
                  <option value="openai_chat">OpenAI 兼容文本 (/chat/completions)</option>
                  <option value="runninghub">RunningHub 预设</option>
                  <option value="comfyui_cloud">ComfyUI Cloud 预设</option>
                </select>
              </div>
            </div>
            <div class="form-row" v-if="['auto', 'generic'].includes(form.protocol)">
              <div class="form-group">
                <label>提交路径（可选）</label>
                <input type="text" v-model="form.submit_path" placeholder="默认 /generate" />
              </div>
              <div class="form-group">
                <label>状态路径（可选，{id} 为任务ID占位）</label>
                <input type="text" v-model="form.status_path" placeholder="默认 /tasks/{id}" />
              </div>
            </div>
            <div class="form-group" v-if="['auto', 'generic'].includes(form.protocol)">
              <label>结果路径（可选）</label>
              <input type="text" v-model="form.result_path" placeholder="状态返回完成但没结果地址时，再请求该路径，如 /result/{id}" />
            </div>
            <p class="form-hint">协议与路径留空会自动推断；内网/回环地址会被拦截，仅支持公网 http/https。</p>
          </div>

          <!-- 模型能力配置 -->
          <div class="form-section">
            <h4 class="section-title">模型能力配置</h4>
            <p class="form-hint">配置模型支持的参数，前端会根据这个自动渲染参数表单</p>
            <div class="form-group">
              <label>支持的生成模式</label>
              <div class="checkbox-group">
                <label class="checkbox-item">
                  <input type="checkbox" value="text" v-model="form.supported_modes" />
                  <span>文生视频</span>
                </label>
                <label class="checkbox-item">
                  <input type="checkbox" value="image" v-model="form.supported_modes" />
                  <span>图生视频</span>
                </label>
                <label class="checkbox-item">
                  <input type="checkbox" value="first_last" v-model="form.supported_modes" />
                  <span>首尾帧</span>
                </label>
              </div>
            </div>
          </div>
        </div>
        <div class="modal-footer">
          <button class="btn-secondary" @click="showAddModal = false">取消</button>
          <button class="btn-primary" @click="saveModel">{{ editingModel ? '保存修改' : '添加模型' }}</button>
        </div>
      </div>
    </div>

    <!-- 测试结果弹窗 -->
    <div class="modal-overlay" v-if="showTestResult" @click.self="showTestResult = false">
      <div class="modal modal-small">
        <div class="modal-header">
          <h3>模型测试结果</h3>
          <button class="modal-close" @click="showTestResult = false">×</button>
        </div>
        <div class="modal-body">
          <div class="test-result" :class="testResult.success ? 'success' : 'error'">
            <div class="test-icon" v-html="getIconSvg(testResult.success ? 'check' : 'x', 18, testResult.success ? '#5A9E3C' : '#D9534F')"></div>
            <div class="test-message">{{ testResult.message }}</div>
          </div>
          <div class="test-details" v-if="Object.keys(testResult.details).length > 0">
            <h4>详细信息</h4>
            <pre>{{ JSON.stringify(testResult.details, null, 2) }}</pre>
          </div>
        </div>
        <div class="modal-footer">
          <button class="btn-primary" @click="showTestResult = false">确定</button>
        </div>
      </div>
    </div>

    <!-- 工作流管理弹窗 -->
    <div class="modal-overlay" v-if="showWorkflowModal" @click.self="showWorkflowModal = false">
      <div class="modal">
        <div class="modal-header">
          <h3>工作流模板管理 - {{ currentWorkflowModel?.name }}</h3>
          <button class="modal-close" @click="showWorkflowModal = false">×</button>
        </div>
        <div class="modal-body">
          <!-- 上传工作流 -->
          <div class="upload-section">
            <h4 class="section-title">上传工作流模板</h4>
            <div class="upload-area" @click="triggerWorkflowUpload" @dragover.prevent @drop.prevent="handleWorkflowDrop">
              <div class="upload-icon" v-html="getIconSvg('upload', 32, '#8AAE3C')"></div>
              <p class="upload-text">点击或拖拽JSON文件到这里上传</p>
              <p class="upload-hint">支持ComfyUI工作流JSON格式</p>
              <input type="file" ref="workflowFileInput" accept=".json" style="display:none" @change="handleWorkflowFileChange" />
            </div>
            <div class="upload-progress" v-if="workflowUploading">
              <div class="progress-bar">
                <div class="progress-fill" :style="{ width: workflowUploadProgress + '%' }"></div>
              </div>
              <span>上传中... {{ workflowUploadProgress }}%</span>
            </div>
          </div>

          <!-- 工作流列表 -->
          <div class="workflow-list-section">
            <h4 class="section-title">已上传的工作流 ({{ workflowList.length }})</h4>
            <div class="workflow-list" v-if="workflowList.length > 0">
              <div class="workflow-item" v-for="wf in workflowList" :key="wf.filename">
                <div class="workflow-info">
                  <div class="workflow-name">{{ wf.filename }}</div>
                  <div class="workflow-meta">
                    <span>{{ (wf.size / 1024).toFixed(1) }} KB</span>
                    <span v-if="wf.nodes_count">节点数: {{ wf.nodes_count }}</span>
                  </div>
                </div>
                <div class="workflow-actions">
                  <button class="btn-small" @click="useWorkflow(wf)">使用</button>
                  <button class="btn-small btn-danger" @click="deleteWorkflow(wf)">删除</button>
                </div>
              </div>
            </div>
            <div class="empty-workflow" v-else>
              <p>还没有上传工作流模板</p>
            </div>
          </div>
        </div>
        <div class="modal-footer">
          <button class="btn-primary" @click="showWorkflowModal = false">完成</button>
        </div>
      </div>
    </div>

    <!-- 加载状态 -->
    <div class="loading-overlay" v-if="loading">
      <div class="loading-spinner"></div>
      <p>加载中...</p>
    </div>
  </div>

  <!-- 导入模型弹窗 -->
  <div v-if="showImportModal" class="modal-overlay" @click.self="showImportModal = false">
    <div class="modal">
      <h3>导入模型配置</h3>
      <p class="mm-hint" style="margin: 0 0 12px;">把别人分享的模型配置JSON粘贴进来，一键导入就能用</p>
      <textarea
        v-model="importConfigText"
        placeholder="粘贴模型配置JSON..."
        style="width: 100%; height: 200px; padding: 10px; border: 1px solid #ddd; border-radius: 6px; font-family: monospace; font-size: 12px; resize: vertical;"
      ></textarea>
      <div class="modal-actions">
        <button class="btn-secondary" @click="showImportModal = false">取消</button>
        <button class="btn-primary" @click="importModel">导入</button>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { toast } from '../lib/toast'
import { ref, onMounted } from 'vue'
import { API_BASE_URL, WS_BASE_URL, apiFetch } from '../lib/api-base'
import { getIconSvg } from '../assets/icons'

// 状态
const models = ref<any[]>([])
const loading = ref(false)
const showAddModal = ref(false)
const showImportModal = ref(false)
const importConfigText = ref('')
const showTestResult = ref(false)
const editingModel = ref<any>(null)
const testResult = ref({ success: false, message: '', details: {} })

// 工作流管理相关状态
const showWorkflowModal = ref(false)
const currentWorkflowModel = ref<any>(null)
const workflowList = ref<any[]>([])
const workflowUploading = ref(false)
const workflowUploadProgress = ref(0)
const workflowFileInput = ref<HTMLInputElement | null>(null)

// 表单
const form = ref({
  id: '',
  name: '',
  type: 'local',
  adapter_type: 'generic',
  description: '',
  workflow_template: '',
  api_base: '',
  api_key: '',
  protocol: 'auto',
  submit_path: '',
  status_path: '',
  result_path: '',
  output_type: 'video',
  supported_modes: ['text'] as string[],
})

// API基础地址
const API_BASE = API_BASE_URL

// 预置模型库：正常从后端 /models 注册表生成（避免展示一堆跑不了的假模型），离线时用这份兜底
const FALLBACK_MODELS = [
  { id: 'minimax-h3-local', name: 'MiniMax H3 (本地)', category: 'video', desc: '本地 ComfyUI 工作流' },
  { id: 'minimax-h3-cloud', name: 'MiniMax H3 (云端)', category: 'video', desc: '云端 API' },
  { id: 'agnes-video-cloud', name: 'Agnes Video 2.5 Flash', category: 'video', desc: '云端 API' },
  { id: 'ltx', name: 'LTX 2.3/2.5', category: 'video', desc: '本地 ComfyUI 工作流' },
  { id: 'wan2.2', name: 'WAN 2.2', category: 'video', desc: '本地 ComfyUI 工作流' },
  { id: 'scail2', name: 'Scail2', category: 'video', desc: '人物替换/动作迁移' },
  { id: 'qwen-image', name: 'Qwen-Image', category: 'image', desc: '本地文生图/编辑' },
  { id: 'flux2', name: 'Flux 2', category: 'image', desc: '图片编辑' },
  { id: 'anima', name: 'Anima', category: 'image', desc: '文生图' },
  { id: 'boogu', name: 'Boogu', category: 'image', desc: '文生图/编辑' },
  { id: 'z-image', name: 'Z-Image', category: 'image', desc: '文生图' },
  { id: 'infinitetalk', name: 'InfiniteTalk', category: 'digital_human', desc: '数字人对口型' },
  { id: 'cosyvoice', name: 'CosyVoice', category: 'audio', desc: 'TTS/声音克隆' },
]
const builtinModels = ref([...FALLBACK_MODELS])
const selectedBuiltinModel = ref<any>(null)

const BUILTIN_HUMAN_IDS = ['infinitetalk', 'relayvsr', 'seethrough']

async function loadBuiltinModels() {
  try {
    const response = await apiFetch(`${API_BASE}/models`)
    const data = await response.json()
    const list = data?.models
    if (!Array.isArray(list) || !list.length) return
    builtinModels.value = list.filter((m: any) => m.source !== 'custom').map((m: any) => {
      const output = m?.capability?.output_type || 'video'
      let category = output === 'audio' ? 'audio' : output === 'image' ? 'image' : 'video'
      if (BUILTIN_HUMAN_IDS.includes(m.id)) category = 'digital_human'
      return {
        id: m.id,
        name: m.name || m.id,
        category,
        desc: m.description || m?.capability?.description || '',
      }
    })
  } catch (error) {
    console.warn('预置模型库改用本地兜底列表:', error)
  }
}

function selectBuiltinModel(m: any) {
  selectedBuiltinModel.value = m
}


// 加载模型列表
async function loadModels() {
  loading.value = true
  try {
    const response = await apiFetch(`${API_BASE}/model-management/list`)
    const data = await response.json()
    if (data.success) {
      models.value = data.data.models || []
    }
  } catch (error) {
    console.error('加载模型列表失败:', error)
  } finally {
    loading.value = false
  }
}

// 打开工作流管理
async function openWorkflowManager(model: any) {
  currentWorkflowModel.value = model
  showWorkflowModal.value = true
  await loadWorkflowList(model.id)
}

// 加载工作流列表
async function loadWorkflowList(modelId: string) {
  try {
    const response = await apiFetch(`${API_BASE}/model-management/workflows/${modelId}`)
    const data = await response.json()
    if (data.success) {
      workflowList.value = data.data.workflows || []
    }
  } catch (error) {
    console.error('加载工作流列表失败:', error)
  }
}

// 触发工作流上传
function triggerWorkflowUpload() {
  workflowFileInput.value?.click()
}

// 处理工作流文件选择
async function handleWorkflowFileChange(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  if (file) {
    await uploadWorkflow(file)
  }
}

// 处理工作流拖拽
async function handleWorkflowDrop(event: DragEvent) {
  const file = event.dataTransfer?.files?.[0]
  if (file && file.name.endsWith('.json')) {
    await uploadWorkflow(file)
  } else {
    toast.notify('请上传JSON格式的工作流文件')
  }
}

// 上传工作流
async function uploadWorkflow(file: File) {
  if (!currentWorkflowModel.value) return

  workflowUploading.value = true
  workflowUploadProgress.value = 0

  try {
    const formData = new FormData()
    formData.append('file', file)

    const response = await apiFetch(`${API_BASE}/model-management/upload-workflow/${currentWorkflowModel.value.id}`, {
      method: 'POST',
      body: formData,
    })
    const data = await response.json()

    if (data.success) {
      toast.notify('工作流上传成功！')
      await loadWorkflowList(currentWorkflowModel.value.id)
    } else {
      toast.notify('上传失败: ' + (data.message || data.detail || '未知错误'))
    }
  } catch (error) {
    console.error('上传工作流失败:', error)
    toast.notify('上传工作流失败')
  } finally {
    workflowUploading.value = false
    workflowUploadProgress.value = 100
  }
}

// 使用工作流
async function useWorkflow(workflow: any) {
  if (!currentWorkflowModel.value) return

  if (!confirm(`确定要使用工作流 "${workflow.filename}" 吗？`)) {
    return
  }

  try {
    const response = await apiFetch(`${API_BASE}/model-management/update/${currentWorkflowModel.value.id}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ workflow_template: workflow.path }),
    })
    const data = await response.json()

    if (data.success) {
      toast.notify('已设置为默认工作流！')
      loadModels()
    } else {
      toast.notify('设置失败: ' + (data.message || data.detail || '未知错误'))
    }
  } catch (error) {
    console.error('设置工作流失败:', error)
    toast.notify('设置工作流失败')
  }
}

// 删除工作流
async function deleteWorkflow(workflow: any) {
  if (!confirm(`确定要删除工作流 "${workflow.filename}" 吗？此操作不可恢复。`)) {
    return
  }

  try {
    // 删除文件
    const response = await apiFetch(`${API_BASE}/upload/delete`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ type: 'workflow', path: workflow.path }),
    })
    const data = await response.json()

    if (data.success) {
      toast.notify('工作流删除成功！')
      await loadWorkflowList(currentWorkflowModel.value.id)
    } else {
      // 如果删除API不存在，直接从列表移除
      workflowList.value = workflowList.value.filter(w => w.filename !== workflow.filename)
      toast.notify('工作流已从列表移除')
    }
  } catch (error) {
    console.error('删除工作流失败:', error)
    // 如果删除API不存在，直接从列表移除
    workflowList.value = workflowList.value.filter(w => w.filename !== workflow.filename)
    toast.notify('工作流已从列表移除')
  }
}

// 保存模型
async function saveModel() {
  if (!form.value.id || !form.value.name) {
    toast.notify('请填写模型ID和名称')
    return
  }

  loading.value = true
  try {
    const modelData = {
      ...form.value,
      capability: {
        name: form.value.name,
        type: form.value.type,
        description: form.value.description,
        supported_modes: form.value.supported_modes,
        params: {
          prompt: { type: 'string', required: true, label: '画面描述', max_length: 2000 },
          steps: { type: 'int', required: false, label: '采样步数', min: 4, max: 20, default: 12 },
          seed: { type: 'int', required: false, label: '随机种子', default: -1 },
        },
        output_type: form.value.output_type,
        output_format: ({ video: 'mp4', image: 'png', audio: 'wav', text: 'markdown' } as Record<string, string>)[form.value.output_type] || 'mp4',
      },
    }

    let url = `${API_BASE}/model-management/add`
    let method = 'POST'

    if (editingModel.value) {
      url = `${API_BASE}/model-management/update/${editingModel.value.id}`
      method = 'PUT'
    }

    const response = await apiFetch(url, {
      method,
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(modelData),
    })
    const data = await response.json()

    if (data.success) {
      toast.notify(editingModel.value ? '模型更新成功' : '模型添加成功')
      showAddModal.value = false
      resetForm()
      loadModels()
    } else {
      toast.notify('操作失败: ' + (data.message || data.detail || '未知错误'))
    }
  } catch (error) {
    console.error('保存模型失败:', error)
    toast.notify('保存模型失败')
  } finally {
    loading.value = false
  }
}

// 编辑模型
function editModel(model: any) {
  editingModel.value = model
  form.value = {
    id: model.id,
    name: model.name,
    type: model.type,
    adapter_type: model.adapter_type || 'generic',
    description: model.description || '',
    workflow_template: model.workflow_template || '',
    api_base: model.api_base || '',
    api_key: model.api_key || '',
    protocol: model.protocol || 'auto',
    submit_path: model.submit_path || '',
    status_path: model.status_path || '',
    result_path: model.result_path || '',
    output_type: model.capability?.output_type || model.capability?.output?.type || 'video',
    supported_modes: model.capability?.supported_modes || ['text'],
  }
  showAddModal.value = true
}

// 删除模型
async function deleteModel(modelId: string) {
  if (!confirm(`确定要删除模型 ${modelId} 吗？此操作不可恢复。`)) {
    return
  }

  loading.value = true
  try {
    const response = await apiFetch(`${API_BASE}/model-management/delete/${modelId}`, {
      method: 'DELETE',
    })
    const data = await response.json()

    if (data.success) {
      toast.notify('模型删除成功')
      loadModels()
    } else {
      toast.notify('删除失败: ' + (data.message || data.detail || '未知错误'))
    }
  } catch (error) {
    console.error('删除模型失败:', error)
    toast.notify('删除模型失败')
  } finally {
    loading.value = false
  }
}

// 测试模型
async function testModel(modelId: string) {
  loading.value = true
  try {
    const response = await apiFetch(`${API_BASE}/model-management/test/${modelId}`, {
      method: 'POST',
    })
    const data = await response.json()

    testResult.value = {
      success: data.success,
      message: data.message,
      details: data.data || {},
    }
    showTestResult.value = true
  } catch (error) {
    console.error('测试模型失败:', error)
    testResult.value = {
      success: false,
      message: '测试失败: ' + error,
      details: {},
    }
    showTestResult.value = true
  } finally {
    loading.value = false
  }
}

function openImportModal() {
  importConfigText.value = ''
  showImportModal.value = true
}

async function exportModel(modelId: string) {
  try {
    const response = await apiFetch(API_BASE + '/model-management/export/' + modelId)
    const data = await response.json()
    if (data.success) {
      const configJson = JSON.stringify(data.data, null, 2)
      const blob = new Blob([configJson], { type: 'application/json' })
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = modelId + '_config.json'
      a.click()
      URL.revokeObjectURL(url)
      toast.notify('导出成功，已下载为JSON文件')
    } else {
      toast.notify('导出失败：' + (data.message || data.error))
    }
  } catch (error) {
    toast.notify('导出失败：' + error)
  }
}

async function importModel() {
  try {
    if (!importConfigText.value.trim()) {
      toast.notify('请先粘贴模型配置JSON')
      return
    }
    const config = JSON.parse(importConfigText.value)
    const response = await apiFetch(API_BASE + '/model-management/import', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(config)
    })
    const data = await response.json()
    if (data.success) {
      toast.notify('导入成功：' + data.data.name)
      showImportModal.value = false
      loadModels()
    } else {
      toast.notify('导入失败：' + (data.message || data.error))
    }
  } catch (error) {
    toast.notify('导入失败：JSON格式错误或网络问题 - ' + error)
  }
}

// 重置表单
function resetForm() {
  editingModel.value = null
  form.value = {
    id: '',
    name: '',
    type: 'local',
    adapter_type: 'generic',
    description: '',
    workflow_template: '',
    api_base: '',
    api_key: '',
    protocol: 'auto',
    submit_path: '',
    status_path: '',
    result_path: '',
    output_type: 'video',
    supported_modes: ['text'],
  }
}

// 生命周期
onMounted(() => {
  loadModels()
  loadBuiltinModels()
})
</script>

<style scoped>
.model-manager {
  padding: 24px;
  width: 100%;
  max-width: 1200px;
  margin: 0 auto;
}

.page-header {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  margin-bottom: 24px;
}

.page-title {
  font-size: 24px;
  font-weight: 600;
  margin: 0 0 8px 0;
  color: #1a1a1a;
}

.page-desc {
  color: #666;
  margin: 0;
  font-size: 14px;
}

.builtin-desc {
  color: #8a9a7b;
  margin-bottom: 20px;
}

.mm-hint {
  color: #666;
  font-size: 13px;
  margin: 4px 0;
}

:global(html.dark-mode .builtin-section h3) {
  color: #E8EAE3;
}

:global(html.dark-mode .builtin-desc) {
  color: #A8AD9D;
}

:global(html.dark-mode .mm-hint) {
  color: #B8BCAE;
}

.btn-primary {
  background: linear-gradient(135deg, #8AAE3C 0%, #6B8E23 100%);
  color: white;
  border: none;
  padding: 10px 20px;
  border-radius: 8px;
  cursor: pointer;
  font-size: 14px;
  font-weight: 500;
  display: flex;
  align-items: center;
  gap: 6px;
  transition: all 0.2s;
}

.btn-primary:hover {
  transform: translateY(-1px);
  box-shadow: 0 4px 12px rgba(138, 174, 60, 0.3);
}

.btn-secondary {
  background: #f5f5f5;
  color: #333;
  border: 1px solid #ddd;
  padding: 10px 20px;
  border-radius: 8px;
  cursor: pointer;
  font-size: 14px;
}

.btn-small {
  background: #f5f5f5;
  color: #333;
  border: 1px solid #ddd;
  padding: 6px 12px;
  border-radius: 6px;
  cursor: pointer;
  font-size: 12px;
}

.btn-small:hover {
  background: #e8e8e8;
}

.btn-danger {
  background: #fff0f0;
  color: #e53935;
  border-color: #ffcdd2;
}

.btn-danger:hover {
  background: #ffe0e0;
}

.model-list {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(350px, 1fr));
  gap: 16px;
}

.model-card {
  background: white;
  border-radius: 12px;
  border: 1px solid #e8e8e8;
  overflow: hidden;
  transition: all 0.2s;
}

.model-card:hover {
  box-shadow: 0 4px 16px rgba(0, 0, 0, 0.08);
  transform: translateY(-2px);
}

.model-card-header {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 16px;
  border-bottom: 1px solid #f0f0f0;
}

.model-icon {
  width: 48px;
  height: 48px;
  border-radius: 10px;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 12px;
  font-weight: 600;
  color: white;
}

.model-icon.local {
  background: linear-gradient(135deg, #8AAE3C 0%, #6B8E23 100%);
}

.model-icon.cloud {
  background: linear-gradient(135deg, #FF8C00 0%, #FF6600 100%);
}

.model-info {
  flex: 1;
}

.model-name {
  font-size: 16px;
  font-weight: 600;
  margin: 0 0 4px 0;
  color: #1a1a1a;
}

.model-id {
  font-size: 12px;
  color: #999;
  margin: 0;
  font-family: monospace;
}

.model-status {
  font-size: 12px;
  padding: 4px 8px;
  border-radius: 4px;
}

.model-status.enabled {
  background: #e8f5e9;
  color: #2e7d32;
}

.model-status.disabled {
  background: #f5f5f5;
  color: #999;
}

.model-card-body {
  padding: 16px;
}

.model-desc {
  font-size: 13px;
  color: #666;
  margin: 0 0 12px 0;
  line-height: 1.5;
}

.model-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.meta-item {
  font-size: 11px;
  background: #f5f5f5;
  color: #666;
  padding: 4px 8px;
  border-radius: 4px;
}

.model-card-footer {
  display: flex;
  gap: 8px;
  padding: 12px 16px;
  border-top: 1px solid #f0f0f0;
  background: #fafafa;
}

.builtin-section {
  text-align: left;
  padding: 40px 0 20px;
  color: #999;
  width: 100%;
}

.empty-icon {
  font-size: 64px;
  margin-bottom: 16px;
}

.builtin-section h3 {
  font-size: 18px;
  margin: 0 0 8px 0;
  color: #666;
}

.builtin-section p {
  font-size: 14px;
  margin: 0;
}

/* 预置模型库网格 */
.builtin-models-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(240px, 1fr));
  gap: 12px;
  margin-top: 20px;
  text-align: left;
}

.builtin-model-card {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 12px 14px;
  background: #fff;
  border: 1px solid #E8EDE0;
  border-radius: 10px;
  cursor: pointer;
  transition: all 0.2s ease;
}

.builtin-model-card:hover {
  border-color: #8AAE3C;
  box-shadow: 0 2px 10px rgba(138, 174, 60, 0.12);
  transform: translateY(-1px);
}

.builtin-model-icon {
  flex-shrink: 0;
  width: 40px;
  height: 40px;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: 8px;
  font-size: 11px;
  font-weight: 700;
  color: #4A6320;
  background: #EDF2E3;
}

.builtin-model-icon.image { background: #E9F0FA; color: #33557E; }
.builtin-model-icon.audio { background: #FBF0E4; color: #8A5320; }
.builtin-model-icon.digital_human { background: #F1EAF8; color: #5C3F7A; }

.builtin-model-info {
  min-width: 0;
  flex: 1;
}

.builtin-model-info h4 {
  margin: 0 0 2px;
  font-size: 13px;
  font-weight: 700;
  color: #2C3323;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.builtin-model-id {
  display: block;
  font-size: 11px;
  color: #98A08C;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.builtin-model-status {
  flex-shrink: 0;
  padding: 2px 8px;
  border-radius: 10px;
  font-size: 11px;
  color: #8AAE3C;
  background: #F1F6E4;
}

/* 弹窗样式 */
.modal-overlay {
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

.modal {
  background: white;
  border-radius: 16px;
  width: 90%;
  max-width: 600px;
  max-height: 80vh;
  overflow-y: auto;
}

.modal-small {
  max-width: 400px;
}

.modal-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 20px 24px;
  border-bottom: 1px solid #f0f0f0;
}

.modal-header h3 {
  margin: 0;
  font-size: 18px;
  font-weight: 600;
}

.modal-close {
  background: none;
  border: none;
  font-size: 24px;
  cursor: pointer;
  color: #999;
  line-height: 1;
}

.modal-body {
  padding: 24px;
}

.modal-footer {
  display: flex;
  justify-content: flex-end;
  gap: 12px;
  padding: 16px 24px;
  border-top: 1px solid #f0f0f0;
}

/* 表单样式 */
.form-section {
  margin-bottom: 24px;
}

.section-title {
  font-size: 14px;
  font-weight: 600;
  color: #333;
  margin: 0 0 16px 0;
  padding-bottom: 8px;
  border-bottom: 2px solid #8AAE3C;
  display: inline-block;
}

.form-row {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 16px;
  margin-bottom: 16px;
}

.form-group {
  margin-bottom: 16px;
}

.form-group label {
  display: block;
  font-size: 13px;
  font-weight: 500;
  color: #333;
  margin-bottom: 6px;
}

.form-group input,
.form-group select,
.form-group textarea {
  width: 100%;
  padding: 10px 12px;
  border: 1px solid #ddd;
  border-radius: 8px;
  font-size: 14px;
  box-sizing: border-box;
  transition: border-color 0.2s;
}

.form-group input:focus,
.form-group select:focus,
.form-group textarea:focus {
  outline: none;
  border-color: #8AAE3C;
}

.form-hint {
  font-size: 12px;
  color: #999;
  margin: 4px 0 0 0;
}

.checkbox-group {
  display: flex;
  gap: 16px;
}

.checkbox-item {
  display: flex;
  align-items: center;
  gap: 6px;
  cursor: pointer;
  font-size: 13px;
}

/* 测试结果样式 */
.test-result {
  text-align: center;
  padding: 24px;
  border-radius: 12px;
  margin-bottom: 16px;
}

.test-result.success {
  background: #e8f5e9;
}

.test-result.error {
  background: #ffebee;
}

.test-icon {
  font-size: 48px;
  font-weight: bold;
  margin-bottom: 8px;
}

.test-result.success .test-icon {
  color: #2e7d32;
}

.test-result.error .test-icon {
  color: #c62828;
}

.test-message {
  font-size: 16px;
  font-weight: 500;
}

.test-details h4 {
  font-size: 14px;
  margin: 0 0 8px 0;
  color: #333;
}

.test-details pre {
  background: #f5f5f5;
  padding: 12px;
  border-radius: 8px;
  font-size: 12px;
  overflow-x: auto;
  max-height: 200px;
  overflow-y: auto;
}

/* 加载状态 */
.loading-overlay {
  position: fixed;
  top: 0;
  left: 0;
  right: 0;
  bottom: 0;
  background: rgba(255, 255, 255, 0.8);
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  z-index: 2000;
}

.loading-spinner {
  width: 40px;
  height: 40px;
  border: 4px solid #f0f0f0;
  border-top-color: #8AAE3C;
  border-radius: 50%;
  animation: spin 1s linear infinite;
  margin-bottom: 16px;
}

@keyframes spin {
  to {
    transform: rotate(360deg);
  }
}

/* 工作流管理样式 */
.upload-section {
  margin-bottom: 24px;
}

.upload-area {
  border: 2px dashed #ddd;
  border-radius: 12px;
  padding: 32px;
  text-align: center;
  cursor: pointer;
  transition: all 0.2s;
  background: #fafafa;
}

.upload-area:hover {
  border-color: #8AAE3C;
  background: #f5f9f0;
}

.upload-icon {
  font-size: 48px;
  margin-bottom: 12px;
}

.upload-text {
  font-size: 14px;
  color: #333;
  margin: 0 0 4px 0;
}

.upload-hint {
  font-size: 12px;
  color: #999;
  margin: 0;
}

.upload-progress {
  margin-top: 16px;
  display: flex;
  align-items: center;
  gap: 12px;
}

.progress-bar {
  flex: 1;
  height: 8px;
  background: #f0f0f0;
  border-radius: 4px;
  overflow: hidden;
}

.progress-fill {
  height: 100%;
  background: linear-gradient(90deg, #8AAE3C, #6B8E23);
  border-radius: 4px;
  transition: width 0.3s;
}

.workflow-list-section {
  margin-top: 24px;
}

.workflow-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.workflow-item {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 12px 16px;
  background: #f9f9f9;
  border-radius: 8px;
  border: 1px solid #eee;
}

.workflow-info {
  flex: 1;
}

.workflow-name {
  font-size: 14px;
  font-weight: 500;
  color: #333;
  margin-bottom: 4px;
}

.workflow-meta {
  display: flex;
  gap: 16px;
  font-size: 12px;
  color: #999;
}

.workflow-actions {
  display: flex;
  gap: 8px;
}

.empty-workflow {
  text-align: center;
  padding: 32px;
  color: #999;
  font-size: 14px;
}
</style>
