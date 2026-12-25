<template>
  <Teleport to="body">
    <div v-if="visible" class="pr-overlay" @click.self="handleOverlayClick">
      <div class="pr-dialog">
        <!-- 头部 -->
        <div class="pr-header">
          <div class="pr-title">
            <span class="pr-icon">✎</span>
            <span>提示词审查</span>
            <span class="pr-shot" v-if="currentReview">镜头 {{ currentReview.shot_index + 1 }}</span>
          </div>
          <div class="pr-timer" v-if="currentReview">
            <span :class="{ warning: remainingTime < 30 }">{{ remainingTime }}s</span>
          </div>
        </div>

        <!-- 待审查列表 -->
        <div class="pr-queue" v-if="pendingReviews.length > 1">
          <span class="queue-label">队列：</span>
          <span
            v-for="r in pendingReviews"
            :key="r.review_id"
            class="queue-item"
            :class="{ active: r.review_id === currentReview?.review_id }"
            @click="selectReview(r.review_id)"
          >
            {{ r.shot_index + 1 }}
          </span>
        </div>

        <!-- 原始提示词 -->
        <div class="pr-section" v-if="currentReview">
          <div class="pr-label">原始提示词</div>
          <div class="pr-original">{{ currentReview.original_prompt }}</div>
        </div>

        <!-- 编辑区 -->
        <div class="pr-section" v-if="currentReview">
          <div class="pr-label">
            修改提示词
            <span class="pr-hint">（可直接编辑，修改后点"修改通过"）</span>
          </div>
          <textarea
            v-model="editedPrompt"
            class="pr-textarea"
            rows="6"
            :disabled="submitting"
          ></textarea>
          <div class="pr-chars">{{ editedPrompt.length }} 字</div>
        </div>

        <!-- 差异提示 -->
        <div class="pr-diff" v-if="currentReview && editedPrompt !== currentReview.original_prompt">
          <span class="diff-tag">已修改</span>
          <span>提示词已被编辑，将使用修改后的版本继续生成</span>
        </div>

        <!-- 操作按钮 -->
        <div class="pr-actions" v-if="currentReview">
          <button class="pr-btn reject" :disabled="submitting" @click="submitReview('reject')">
            拒绝生成
          </button>
          <button class="pr-btn approve" :disabled="submitting" @click="submitReview('approve')">
            直接通过
          </button>
          <button
            class="pr-btn modify primary"
            :disabled="submitting || editedPrompt === currentReview.original_prompt"
            @click="submitReview('modify')"
          >
            修改通过
          </button>
        </div>

        <!-- 提交中 -->
        <div class="pr-loading" v-if="submitting">
          <span class="spinner"></span>
          <span>提交中...</span>
        </div>

        <!-- 空状态 -->
        <div class="pr-empty" v-if="!currentReview && !loading">
          <span class="empty-icon">⏳</span>
          <span>暂无待审查的提示词</span>
          <span class="empty-hint">生成流程执行到审查节点时会自动弹出</span>
        </div>

        <!-- 加载中 -->
        <div class="pr-empty" v-if="loading">
          <span class="spinner"></span>
          <span>加载中...</span>
        </div>
      </div>
    </div>
  </Teleport>
</template>

<script setup lang="ts">
import { ref, computed, onMounted, onUnmounted, watch } from 'vue'
import { API_BASE_URL, WS_BASE_URL, apiFetch } from '../lib/api-base'

const API_BASE = API_BASE_URL

const props = defineProps<{
  visible: boolean
  autoPoll?: boolean
  pollInterval?: number
}>()

const emit = defineEmits<{
  (e: 'update:visible', v: boolean): void
  (e: 'review-submitted', result: any): void
  (e: 'review-created', review: any): void
}>()

const pendingReviews = ref<any[]>([])
const currentReviewId = ref<string>('')
const editedPrompt = ref('')
const submitting = ref(false)
const loading = ref(false)
const remainingTime = ref(300)
let pollTimer: any = null
let countdownTimer: any = null

const currentReview = computed(() =>
  pendingReviews.value.find(r => r.review_id === currentReviewId.value)
)

watch(() => props.visible, (v) => {
  if (v) {
    loadPending()
    startPolling()
  } else {
    stopPolling()
  }
})

watch(currentReview, (r) => {
  if (r) {
    editedPrompt.value = r.original_prompt
    remainingTime.value = r.timeout_seconds || 300
    startCountdown()
  }
})

async function loadPending() {
  loading.value = true
  try {
    const resp = await apiFetch(`${API_BASE}/workflows/prompt-review/pending`)
    const data = await resp.json()
    pendingReviews.value = data.reviews || []
    if (pendingReviews.value.length > 0 && !currentReviewId.value) {
      currentReviewId.value = pendingReviews.value[0].review_id
    }
    // 通知父组件有新审查
    if (pendingReviews.value.length > 0) {
      emit('review-created', pendingReviews.value[0])
    }
  } catch (e) {
    console.error('加载待审查列表失败', e)
  } finally {
    loading.value = false
  }
}

function selectReview(reviewId: string) {
  currentReviewId.value = reviewId
}

async function submitReview(action: string) {
  if (!currentReview.value || submitting.value) return
  submitting.value = true
  try {
    const resp = await apiFetch(`${API_BASE}/workflows/prompt-review/submit`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        review_id: currentReview.value.review_id,
        action,
        modified_prompt: action === 'modify' ? editedPrompt.value : undefined,
      }),
    })
    const result = await resp.json()
    emit('review-submitted', result)

    // 从队列移除
    pendingReviews.value = pendingReviews.value.filter(
      r => r.review_id !== currentReview.value.review_id
    )
    currentReviewId.value = ''

    // 如果还有待审查，选下一个
    if (pendingReviews.value.length > 0) {
      currentReviewId.value = pendingReviews.value[0].review_id
    } else {
      emit('update:visible', false)
    }
  } catch (e) {
    console.error('提交审查失败', e)
  } finally {
    submitting.value = false
  }
}

function handleOverlayClick() {
  // 不允许点击遮罩关闭（必须做出选择）
}

function startPolling() {
  if (!props.autoPoll) return
  const interval = props.pollInterval || 3000
  pollTimer = setInterval(loadPending, interval)
}

function stopPolling() {
  if (pollTimer) {
    clearInterval(pollTimer)
    pollTimer = null
  }
  stopCountdown()
}

function startCountdown() {
  stopCountdown()
  countdownTimer = setInterval(() => {
    if (remainingTime.value > 0) {
      remainingTime.value--
    }
  }, 1000)
}

function stopCountdown() {
  if (countdownTimer) {
    clearInterval(countdownTimer)
    countdownTimer = null
  }
}

// 暴露方法给父组件
defineExpose({
  loadPending,
  show: () => emit('update:visible', true),
  hide: () => emit('update:visible', false),
})

onMounted(() => {
  if (props.visible) {
    loadPending()
    startPolling()
  }
})

onUnmounted(() => {
  stopPolling()
})
</script>

<style scoped>
.pr-overlay {
  position: fixed;
  top: 0; left: 0; right: 0; bottom: 0;
  background: rgba(0, 0, 0, 0.5);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 9999;
  animation: fadeIn 0.2s;
}

@keyframes fadeIn { from { opacity: 0; } to { opacity: 1; } }

.pr-dialog {
  background: white;
  border-radius: 16px;
  width: 640px;
  max-width: 90vw;
  max-height: 85vh;
  overflow-y: auto;
  box-shadow: 0 20px 60px rgba(0, 0, 0, 0.3);
  animation: slideUp 0.3s;
}

@keyframes slideUp {
  from { transform: translateY(20px); opacity: 0; }
  to { transform: translateY(0); opacity: 1; }
}

.pr-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 16px 20px;
  background: linear-gradient(135deg, #F5F8EE 0%, #EDF2E3 100%);
  border-bottom: 1px solid #E8EDE0;
  border-radius: 16px 16px 0 0;
}

.pr-title {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 16px;
  font-weight: 700;
  color: #2C3323;
}

.pr-icon { font-size: 18px; }

.pr-shot {
  background: #8AAE3C;
  color: white;
  font-size: 11px;
  padding: 2px 8px;
  border-radius: 8px;
  font-weight: 600;
}

.pr-timer {
  font-size: 14px;
  font-weight: 700;
  color: #4A6320;
  background: white;
  padding: 4px 12px;
  border-radius: 8px;
}
.pr-timer .warning { color: #C62828; }

.pr-queue {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 10px 20px;
  background: #FAFCF7;
  border-bottom: 1px solid #EDF0E5;
}
.queue-label { font-size: 12px; color: #8A9278; }
.queue-item {
  width: 24px; height: 24px;
  display: flex; align-items: center; justify-content: center;
  border-radius: 6px;
  font-size: 12px;
  font-weight: 600;
  background: #E8EDE0;
  color: #6A7260;
  cursor: pointer;
}
.queue-item.active { background: #8AAE3C; color: white; }

.pr-section { padding: 14px 20px; }
.pr-label {
  font-size: 12px;
  font-weight: 600;
  color: #4A6320;
  margin-bottom: 8px;
  display: flex;
  align-items: center;
  gap: 8px;
}
.pr-hint { font-weight: 400; color: #8A9278; font-size: 11px; }

.pr-original {
  background: #F5F7F2;
  border: 1px solid #E8EDE0;
  border-radius: 8px;
  padding: 12px;
  font-size: 13px;
  color: #2C3323;
  line-height: 1.6;
  max-height: 120px;
  overflow-y: auto;
}

.pr-textarea {
  width: 100%;
  padding: 12px;
  border: 2px solid #D8E0C8;
  border-radius: 8px;
  font-size: 13px;
  font-family: inherit;
  line-height: 1.6;
  resize: vertical;
  box-sizing: border-box;
  outline: none;
  transition: border-color 0.2s;
}
.pr-textarea:focus { border-color: #8AAE3C; }
.pr-textarea:disabled { background: #F5F5F5; color: #999; }

.pr-chars {
  text-align: right;
  font-size: 11px;
  color: #8A9278;
  margin-top: 4px;
}

.pr-diff {
  display: flex;
  align-items: center;
  gap: 8px;
  margin: 0 20px 14px;
  padding: 8px 12px;
  background: #FFF3E0;
  border-radius: 6px;
  font-size: 12px;
  color: #E65100;
}
.diff-tag {
  background: #FF9800;
  color: white;
  padding: 2px 8px;
  border-radius: 4px;
  font-weight: 600;
  font-size: 10px;
}

.pr-actions {
  display: flex;
  gap: 10px;
  padding: 16px 20px;
  border-top: 1px solid #E8EDE0;
  background: #FAFCF7;
  border-radius: 0 0 16px 16px;
}

.pr-btn {
  flex: 1;
  padding: 12px;
  border: 1px solid #D8E0C8;
  border-radius: 10px;
  font-size: 14px;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.2s;
}
.pr-btn:disabled { opacity: 0.5; cursor: not-allowed; }

.pr-btn.reject {
  background: white;
  color: #C62828;
  border-color: #FFCDD2;
}
.pr-btn.reject:hover:not(:disabled) { background: #FFEBEE; }

.pr-btn.approve {
  background: white;
  color: #2E7D32;
  border-color: #C8E6C9;
}
.pr-btn.approve:hover:not(:disabled) { background: #E8F5E9; }

.pr-btn.modify.primary {
  background: #8AAE3C;
  color: white;
  border-color: #8AAE3C;
}
.pr-btn.modify.primary:hover:not(:disabled) { background: #7A9E2C; }

.pr-loading {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  padding: 20px;
  color: #8A9278;
  font-size: 13px;
}

.pr-empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 8px;
  padding: 40px 20px;
  color: #8A9278;
}
.empty-icon { font-size: 32px; }
.empty-hint { font-size: 12px; color: #B0B8A0; }

.spinner {
  width: 16px; height: 16px;
  border: 2px solid #D8E0C8;
  border-top-color: #8AAE3C;
  border-radius: 50%;
  animation: spin 0.8s linear infinite;
}
@keyframes spin { to { transform: rotate(360deg); } }

/* ========== 深色模式 ========== */
.dark-mode .pr-overlay { background: rgba(0, 0, 0, 0.72); }

.dark-mode .pr-dialog {
  background: var(--color-bg-card, #252A1E);
  color: var(--color-text, #E8EDE0);
  box-shadow: 0 20px 60px rgba(0, 0, 0, 0.55);
}

.dark-mode .pr-header {
  background: linear-gradient(135deg, #2E3425 0%, #262B1F 100%);
  border-bottom-color: var(--color-border, #3D4530);
}

.dark-mode .pr-title { color: var(--color-text, #E8EDE0); }

.dark-mode .pr-timer {
  background: rgba(138, 174, 60, 0.14);
  color: #B8D86C;
}
.dark-mode .pr-timer .warning { color: #F5836A; }

.dark-mode .pr-queue {
  background: #22271C;
  border-bottom-color: var(--color-border, #3D4530);
}
.dark-mode .queue-label { color: var(--color-text-muted, #7A8568); }
.dark-mode .queue-item { background: #2E3425; color: #A9B39A; }
.dark-mode .queue-item.active { background: #8AAE3C; color: #10140C; }

.dark-mode .pr-label { color: #B8D86C; }
.dark-mode .pr-hint { color: var(--color-text-muted, #7A8568); }

.dark-mode .pr-original {
  background: #1E2318;
  border-color: var(--color-border, #3D4530);
  color: var(--color-text-secondary, #B5BFA5);
}

.dark-mode .pr-textarea {
  background: #1E2318;
  border-color: #3D4530;
  color: var(--color-text, #E8EDE0);
}
.dark-mode .pr-textarea:focus { border-color: #8AAE3C; }
.dark-mode .pr-textarea:disabled { background: #262B1F; color: #6A7260; }

.dark-mode .pr-chars { color: var(--color-text-muted, #7A8568); }

.dark-mode .pr-diff {
  background: rgba(232, 146, 90, 0.14);
  color: #F0AB7E;
}

.dark-mode .pr-actions {
  background: #22271C;
  border-top-color: var(--color-border, #3D4530);
}

.dark-mode .pr-btn {
  background: #2A3022;
  border-color: #3D4530;
  color: var(--color-text-secondary, #B5BFA5);
}

.dark-mode .pr-btn.reject {
  background: #2E211C;
  color: #F5836A;
  border-color: #5C3D28;
}
.dark-mode .pr-btn.reject:hover:not(:disabled) { background: #3A2A22; }

.dark-mode .pr-btn.approve {
  background: #1E2C1A;
  color: #9BD07A;
  border-color: #35502C;
}
.dark-mode .pr-btn.approve:hover:not(:disabled) { background: #26361F; }

.dark-mode .pr-btn.modify.primary {
  background: #8AAE3C;
  color: #10140C;
  border-color: #8AAE3C;
}
.dark-mode .pr-btn.modify.primary:hover:not(:disabled) { background: #9BC04C; }

.dark-mode .pr-loading,
.dark-mode .pr-empty { color: var(--color-text-muted, #7A8568); }
.dark-mode .empty-hint { color: #6A7260; }

.dark-mode .spinner {
  border-color: #3D4530;
  border-top-color: #8AAE3C;
}
</style>
