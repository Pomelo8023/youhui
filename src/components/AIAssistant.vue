<template>
  <div class="ai-assistant-float">
    <!-- 助手面板 -->
    <Transition name="ai-slide">
      <div v-if="isOpen" class="ai-assistant-panel">
        <!-- 头部 -->
        <div class="ai-panel-header">
          <div class="ai-header-title">
            <span class="ai-header-icon"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" width="18" height="18"><rect x="3" y="8" width="18" height="12" rx="2" /><circle cx="8.5" cy="14" r="1.5" fill="currentColor" /><circle cx="15.5" cy="14" r="1.5" fill="currentColor" /><path d="M12 8V4" /><circle cx="12" cy="3" r="1" fill="currentColor" /><path d="M8 20v2" /><path d="M16 20v2" /></svg></span>
            <span>柚绘助手</span>
          </div>
          <div class="ai-header-actions">
            <button class="ai-icon-btn" @click="clearMessages" title="清空对话">
              <span class="ai-icon">清空</span>
            </button>
            <button class="ai-icon-btn" @click="toggleAssistant" title="关闭">
              <span class="ai-icon">×</span>
            </button>
          </div>
        </div>

        <!-- 上下文 -->
        <div v-if="context" class="ai-context-bar">
          <span class="ai-context-dot"></span>
          <span class="ai-context-text">{{ contextLabel }}</span>
        </div>

        <!-- 模式切换 -->
        <div class="ai-mode-bar">
          <button
            v-for="mode in modes"
            :key="mode.key"
            class="ai-mode-btn"
            :class="{ 'ai-mode-btn--active': currentMode === mode.key }"
            @click="currentMode = mode.key"
          >
            {{ mode.label }}
          </button>
        </div>

        <!-- 消息列表 -->
        <div ref="messageContainer" class="ai-messages">
          <div v-if="messages.length === 0" class="ai-empty">
            <p class="ai-empty-title">柚绘AI助手</p>
            <p class="ai-empty-desc">对话即创作，输入提示词开始</p>
            <div class="ai-quick-actions">
              <button class="ai-quick-btn" @click="quickAction('prompt')">生成提示词</button>
              <button class="ai-quick-btn" @click="quickAction('script')">生成剧本</button>
              <button class="ai-quick-btn" @click="quickAction('negative')">反向提示词</button>
            </div>
          </div>

          <div v-for="msg in messages" :key="msg.id" class="ai-message" :class="`ai-message--${msg.role}`">
            <div v-if="msg.role === 'user'" class="ai-user-bubble">{{ msg.content }}</div>
            <div v-else class="ai-ai-row">
              <div class="ai-ai-avatar">AI</div>
              <div class="ai-ai-body">
                <div class="ai-ai-bubble" v-if="msg.type === 'text'">{{ msg.content }}</div>
                <div class="ai-ai-bubble ai-ai-bubble--error" v-else-if="msg.type === 'error'">{{ msg.content }}</div>
                <div v-if="msg.type === 'text' && context?.shotIndex !== undefined" class="ai-bubble-actions">
                  <button class="ai-bubble-btn" @click="applyToShot(msg.content)">
                    写回第 {{ (context.shotIndex ?? 0) + 1 }} 镜提示词
                  </button>
                  <button class="ai-bubble-btn" @click="copyText(msg.content)">复制</button>
                </div>
              </div>
            </div>
          </div>

          <div v-if="isGenerating" class="ai-message ai-message--assistant">
            <div class="ai-ai-row">
              <div class="ai-ai-avatar">AI</div>
              <div class="ai-generating">
                <span class="ai-dot"></span>
                <span class="ai-dot"></span>
                <span class="ai-dot"></span>
              </div>
            </div>
          </div>
        </div>

        <!-- 输入区 -->
        <div class="ai-input-area">
          <textarea
            v-model="inputText"
            class="ai-text-input"
            :placeholder="placeholderText"
            rows="1"
            @keydown.enter.exact.prevent="handleSend"
            @input="autoResize"
            ref="textareaRef"
          ></textarea>
          <button
            class="ai-send-btn"
            :disabled="!canSend || isGenerating"
            @click="handleSend"
          >
            发送
          </button>
        </div>
      </div>
    </Transition>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, nextTick, onMounted } from 'vue'
import { API_BASE_URL, WS_BASE_URL, apiFetch } from '../lib/api-base'
import { toast } from '../lib/toast'

// 从localStorage读取AI助手配置（设置 store 实际写入的键是 youhui_settings）
function getLLMConfig() {
  try {
    const saved =
      localStorage.getItem('youhui_settings') || localStorage.getItem('youhui-settings')
    if (saved) {
      const settings = JSON.parse(saved)
      return settings.llmConfig || {}
    }
  } catch (e: any) {}
  return {}
}

const API_BASE = API_BASE_URL
const llmConfig = getLLMConfig()

export interface AssistantContext {
  projectName?: string
  projectId?: string
  shotIndex?: number
  shotSize?: string
  cameraAngle?: string
  duration?: number
  style?: string
  prompt?: string
}

const props = defineProps<{ isOpen?: boolean; context?: AssistantContext | null }>()
const emit = defineEmits<{
  (e: 'close'): void
  (e: 'apply-prompt', payload: { text: string; shotIndex: number }): void
}>()

const context = computed(() => props.context || null)

const contextLabel = computed(() => {
  const c = context.value
  if (!c) return ''
  const parts: string[] = []
  if (c.projectName) parts.push(c.projectName)
  if (c.shotIndex !== undefined) parts.push(`第 ${c.shotIndex + 1} 镜`)
  if (c.shotSize) parts.push(c.shotSize)
  if (c.cameraAngle) parts.push(c.cameraAngle)
  if (c.duration) parts.push(`${c.duration}s`)
  if (c.style) parts.push(c.style)
  return parts.join(' · ') || '未打开镜头'
})

/** 把当前镜头信息拼成一句给模型的上下文提示 */
function contextHint(): string {
  const c = context.value
  if (!c) return ''
  const bits: string[] = []
  if (c.projectName) bits.push(`项目《${c.projectName}》`)
  if (c.shotIndex !== undefined) bits.push(`第 ${c.shotIndex + 1} 镜`)
  if (c.shotSize) bits.push(`景别 ${c.shotSize}`)
  if (c.cameraAngle) bits.push(`视角 ${c.cameraAngle}`)
  if (c.duration) bits.push(`时长 ${c.duration}s`)
  if (c.style) bits.push(`画风 ${c.style}`)
  if (c.prompt) bits.push(`当前提示词：${c.prompt}`)
  return bits.length ? `【当前镜头】${bits.join('，')}` : ''
}

function applyToShot(text: string) {
  const index = context.value?.shotIndex
  if (index === undefined) return
  emit('apply-prompt', { text, shotIndex: index })
}

async function copyText(text: string) {
  try {
    await navigator.clipboard.writeText(text)
    toast.success('已复制')
  } catch {
    toast.error('复制失败', '系统剪贴板不可用')
  }
}
const isOpen = computed(() => !!props.isOpen)
const currentMode = ref('chat')
const inputText = ref('')
const messages = ref<any[]>([])
const isGenerating = ref(false)
const textareaRef = ref<HTMLTextAreaElement>()
const messageContainer = ref<HTMLDivElement>()

const modes = [
  { key: 'chat', label: '聊天' },
  { key: 'prompt', label: '提示词' },
  { key: 'script', label: '剧本' },
]

const canSend = computed(() => inputText.value.trim().length > 0)

const placeholderText = computed(() => {
  switch (currentMode.value) {
    case 'prompt': return '描述你想要的画面，AI帮你生成提示词...'
    case 'script': return '输入剧本主题，AI帮你生成完整剧本...'
    default: return '输入消息，和AI助手对话...'
  }
})

function toggleAssistant() { emit('close') }

function clearMessages() {
  messages.value = []
}

function quickAction(type: string) {
  currentMode.value = type
  if (type === 'negative') {
    handleSend()
  }
}

async function handleSend() {
  if (!canSend.value || isGenerating.value) return

  const content = inputText.value.trim()
  inputText.value = ''
  
  // 添加用户消息
  const userMsg = {
    id: Date.now().toString(),
    role: 'user',
    type: 'text',
    content
  }
  messages.value.push(userMsg)
  scrollToBottom()

  isGenerating.value = true

  try {
    let result = ''
    const hint = contextHint()

    if (currentMode.value === 'prompt') {
      // 生成提示词：带上当前镜头信息，生成结果更贴合这一镜
      const description = hint ? `${content}\n${hint}` : content
      const response = await apiFetch(`${API_BASE}/ai-assistant/generate-prompt`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ description, language: 'english' })
      })
      const data = await response.json()
      result = data.data?.prompt || '生成失败'
    } else if (currentMode.value === 'script') {
      // 生成剧本
      const response = await apiFetch(`${API_BASE}/ai-assistant/generate-script`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ theme: content, genre: '剧情', episode_count: 1, duration_per_episode: 60 })
      })
      const data = await response.json()
      result = data.data?.script || '生成失败'
    } else if (currentMode.value === 'chat' && content === '') {
      // 反向提示词（快捷操作）
      const response = await apiFetch(`${API_BASE}/ai-assistant/generate-negative-prompt`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' }
      })
      const data = await response.json()
      result = data.data?.negative_prompt || '生成失败'
    } else {
      // 普通聊天：附带当前镜头上下文，便于"这一镜该怎么写"这类追问
      const history = messages.value
        .filter(m => m.type === 'text')
        .slice(-10)
        .map(m => ({ role: m.role === 'user' ? 'user' : 'assistant', content: m.content }))
      if (hint && history.length) {
        const last = history[history.length - 1]
        if (last.role === 'user') last.content = `${last.content}\n\n${hint}`
      }

      const response = await apiFetch(`${API_BASE}/ai-assistant/chat`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ messages: history, temperature: 0.7 })
      })
      const data = await response.json()
      result = data.data?.content || data.detail || '模型没返回内容，检查设置里的 API Key 与模型名'
    }

    // 添加AI回复
    const aiMsg = {
      id: (Date.now() + 1).toString(),
      role: 'assistant',
      type: 'text',
      content: result
    }
    messages.value.push(aiMsg)
  } catch (error: any) {
    const errorMsg = {
      id: (Date.now() + 1).toString(),
      role: 'assistant',
      type: 'error',
      content: `出错了：${error.message || '请检查后端服务和API配置'}`
    }
    messages.value.push(errorMsg)
  } finally {
    isGenerating.value = false
    scrollToBottom()
    autoResize()
  }
}

function autoResize() {
  nextTick(() => {
    if (textareaRef.value) {
      textareaRef.value.style.height = 'auto'
      textareaRef.value.style.height = Math.min(textareaRef.value.scrollHeight, 120) + 'px'
    }
  })
}

function scrollToBottom() {
  nextTick(() => {
    if (messageContainer.value) {
      messageContainer.value.scrollTop = messageContainer.value.scrollHeight
    }
  })
}

// 暴露方法
defineExpose({
  toggleAssistant,
  isOpen
})
</script>

<style scoped>
.ai-assistant-float {
  position: fixed;
  bottom: 24px;
  right: 24px;
  z-index: 9999;
}

.ai-float-btn {
  width: 56px;
  height: 56px;
  border-radius: 50%;
  background: linear-gradient(135deg, #7A9B7A 0%, #5F7D5F 100%);
  color: white;
  border: none;
  cursor: pointer;
  box-shadow: 0 4px 16px rgba(122, 155, 122, 0.4);
  transition: all 0.2s ease;
  display: flex;
  align-items: center;
  justify-content: center;
}

.ai-float-btn:hover {
  transform: scale(1.05);
  box-shadow: 0 6px 20px rgba(122, 155, 122, 0.5);
}

.ai-float-icon {
  font-size: 16px;
  font-weight: 700;
}

.ai-assistant-panel {
  width: 400px;
  height: 600px;
  background: #FFFEFC;
  border-radius: 16px;
  box-shadow: 0 8px 32px rgba(0, 0, 0, 0.15);
  display: flex;
  flex-direction: column;
  overflow: hidden;
  border: 1px solid rgba(122, 155, 122, 0.2);
}

.ai-panel-header {
  padding: 12px 16px;
  background: linear-gradient(135deg, #7A9B7A 0%, #5F7D5F 100%);
  color: white;
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.ai-header-title {
  display: flex;
  align-items: center;
  gap: 8px;
  font-weight: 600;
  font-size: 15px;
}

.ai-header-icon {
  width: 28px;
  height: 28px;
  background: rgba(255, 255, 255, 0.2);
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 12px;
  font-weight: 700;
}

.ai-header-actions {
  display: flex;
  gap: 4px;
}

.ai-icon-btn {
  width: 28px;
  height: 28px;
  background: rgba(255, 255, 255, 0.15);
  border: none;
  border-radius: 6px;
  color: white;
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 12px;
  transition: background 0.2s;
}

.ai-icon-btn:hover {
  background: rgba(255, 255, 255, 0.25);
}

.ai-mode-bar {
  display: flex;
  padding: 8px 12px;
  gap: 4px;
  background: #F7F5F0;
  border-bottom: 1px solid rgba(122, 155, 122, 0.1);
}

.ai-mode-btn {
  flex: 1;
  padding: 6px 12px;
  border: none;
  background: transparent;
  border-radius: 8px;
  cursor: pointer;
  font-size: 13px;
  color: #5A635A;
  transition: all 0.2s;
}

.ai-mode-btn--active {
  background: #7A9B7A;
  color: white;
}

.ai-messages {
  flex: 1;
  overflow-y: auto;
  padding: 16px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.ai-empty {
  text-align: center;
  padding: 40px 20px;
}

.ai-empty-title {
  font-size: 18px;
  font-weight: 600;
  color: #2D332D;
  margin: 0 0 8px 0;
}

.ai-empty-desc {
  font-size: 13px;
  color: #8A938A;
  margin: 0 0 20px 0;
}

.ai-quick-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  justify-content: center;
}

.ai-quick-btn {
  padding: 8px 16px;
  background: #F0F4EE;
  border: 1px solid rgba(122, 155, 122, 0.2);
  border-radius: 20px;
  cursor: pointer;
  font-size: 12px;
  color: #5F7D5F;
  transition: all 0.2s;
}

.ai-quick-btn:hover {
  background: #7A9B7A;
  color: white;
}

.ai-message {
  display: flex;
  flex-direction: column;
}

.ai-message--user {
  align-items: flex-end;
}

.ai-message--assistant {
  align-items: flex-start;
}

.ai-user-bubble {
  max-width: 80%;
  padding: 10px 14px;
  background: #7A9B7A;
  color: white;
  border-radius: 16px 16px 4px 16px;
  font-size: 14px;
  line-height: 1.5;
  word-break: break-word;
}

.ai-ai-row {
  display: flex;
  gap: 8px;
  max-width: 85%;
}

.ai-ai-body {
  display: flex;
  flex-direction: column;
  gap: 6px;
  min-width: 0;
}

.ai-bubble-actions {
  display: flex;
  gap: 6px;
}

.ai-bubble-btn {
  padding: 4px 10px;
  border: 1px solid #D8E0C8;
  background: #FFFFFF;
  border-radius: 6px;
  font-size: 11px;
  font-weight: 600;
  color: #4A6320;
  cursor: pointer;
  transition: all 0.2s;
}

.ai-bubble-btn:hover {
  background: #F5F8EE;
  border-color: #8AAE3C;
}

.ai-context-bar {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 8px 16px;
  background: #F0F5E6;
  border-bottom: 1px solid #E8EDE0;
  font-size: 11px;
  color: #4A6320;
  font-weight: 600;
}

.ai-context-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: #8AAE3C;
  flex-shrink: 0;
}

.ai-context-text {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.ai-ai-avatar {
  width: 28px;
  height: 28px;
  background: linear-gradient(135deg, #7A9B7A 0%, #5F7D5F 100%);
  color: white;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 11px;
  font-weight: 700;
  flex-shrink: 0;
}

.ai-ai-bubble {
  padding: 10px 14px;
  background: #F0F4EE;
  color: #2D332D;
  border-radius: 16px 16px 16px 4px;
  font-size: 14px;
  line-height: 1.6;
  word-break: break-word;
  white-space: pre-wrap;
}

.ai-ai-bubble--error {
  background: #FDF5EE;
  color: #E8925A;
}

.ai-generating {
  display: flex;
  gap: 4px;
  padding: 12px 16px;
  background: #F0F4EE;
  border-radius: 16px 16px 16px 4px;
}

.ai-dot {
  width: 6px;
  height: 6px;
  background: #7A9B7A;
  border-radius: 50%;
  animation: ai-bounce 1.4s infinite ease-in-out both;
}

.ai-dot:nth-child(1) { animation-delay: -0.32s; }
.ai-dot:nth-child(2) { animation-delay: -0.16s; }

@keyframes ai-bounce {
  0%, 80%, 100% { transform: scale(0); }
  40% { transform: scale(1); }
}

.ai-input-area {
  padding: 12px;
  border-top: 1px solid rgba(122, 155, 122, 0.1);
  background: #F7F5F0;
  display: flex;
  gap: 8px;
  align-items: flex-end;
}

.ai-text-input {
  flex: 1;
  padding: 10px 12px;
  border: 1px solid rgba(122, 155, 122, 0.2);
  border-radius: 12px;
  font-size: 14px;
  resize: none;
  outline: none;
  background: white;
  max-height: 120px;
  font-family: inherit;
  transition: border-color 0.2s;
}

.ai-text-input:focus {
  border-color: #7A9B7A;
}

.ai-send-btn {
  padding: 10px 16px;
  background: #7A9B7A;
  color: white;
  border: none;
  border-radius: 12px;
  cursor: pointer;
  font-size: 13px;
  font-weight: 500;
  transition: all 0.2s;
}

.ai-send-btn:hover:not(:disabled) {
  background: #5F7D5F;
}

.ai-send-btn:disabled {
  background: #B8CC80;
  cursor: not-allowed;
}

/* 动画 */
.ai-slide-enter-active,
.ai-slide-leave-active {
  transition: all 0.3s ease;
}

.ai-slide-enter-from,
.ai-slide-leave-to {
  opacity: 0;
  transform: translateY(20px) scale(0.95);
}

/* 暗色模式
   注意：整条选择器必须塞进 :global(...) 里一起写，否则 Vue 会把它编译成
   裸的 .dark-mode 规则，后代元素收不到样式（助手面板之前一直是白的就这原因）。 */
:global(.dark-mode .ai-assistant-panel) {
  background: #262822;
  border-color: #363832;
  box-shadow: 0 8px 32px rgba(0, 0, 0, 0.5);
}
:global(.dark-mode .ai-panel-header) {
  background: linear-gradient(135deg, #3f4a2c 0%, #2e3620 100%);
}
:global(.dark-mode .ai-mode-bar) {
  background: #1e201c;
  border-bottom-color: #363832;
}
:global(.dark-mode .ai-mode-btn) {
  color: #9a9c94;
}
:global(.dark-mode .ai-mode-btn--active) {
  background: #8aae3c;
  color: #1a1c16;
}
:global(.dark-mode .ai-messages) {
  background: #262822;
}
:global(.dark-mode .ai-empty-title) {
  color: #e0e2dc;
}
:global(.dark-mode .ai-empty-desc) {
  color: #8b8e84;
}
:global(.dark-mode .ai-quick-btn) {
  background: #2f3328;
  border-color: #3d4530;
  color: #c8d6ae;
}
:global(.dark-mode .ai-quick-btn:hover) {
  background: #8aae3c;
  color: #1a1c16;
}
:global(.dark-mode .ai-user-bubble) {
  background: #6b8a2e;
  color: #fff;
}
:global(.dark-mode .ai-ai-bubble) {
  background: #303428;
  color: #e0e2dc;
}
:global(.dark-mode .ai-ai-bubble--error) {
  background: rgba(220, 80, 80, 0.15);
  color: #f0a8a8;
}
:global(.dark-mode .ai-context-bar) {
  background: rgba(138, 174, 60, 0.12);
  border-bottom-color: #363832;
  color: #b8d86c;
}
:global(.dark-mode .ai-context-text) {
  color: #b8d86c;
}
:global(.dark-mode .ai-bubble-btn) {
  background: #2a3022;
  border-color: #3d4530;
  color: #b8d86c;
}
:global(.dark-mode .ai-bubble-btn:hover) {
  background: #333a28;
  border-color: #8aae3c;
}
:global(.dark-mode .ai-input-area) {
  background: #1e201c;
  border-top-color: #363832;
}
:global(.dark-mode .ai-text-input) {
  background: #303428;
  color: #e0e2dc;
  border-color: #3d4530;
}
:global(.dark-mode .ai-text-input::placeholder) {
  color: #7d8078;
}
:global(.dark-mode .ai-send-btn) {
  background: #8aae3c;
  color: #1a1c16;
}
:global(.dark-mode .ai-float-btn) {
  background: linear-gradient(135deg, #4a552f 0%, #39421f 100%);
}
</style>
