<template>
  <Teleport to="body">
    <div class="toast-container" :class="position">
      <TransitionGroup name="toast">
        <div
          v-for="toast in toasts"
          :key="toast.id"
          class="toast"
          :class="[toast.type, { 'toast-leaving': toast.leaving }]"
          @click="dismiss(toast.id)"
        >
          <span class="toast-icon" v-html="getIcon(toast.type)"></span>
          <div class="toast-content">
            <div class="toast-title">{{ toast.title }}</div>
            <div v-if="toast.message" class="toast-message">{{ toast.message }}</div>
          </div>
          <span class="toast-close" v-html="getIcon('close')"></span>
        </div>
      </TransitionGroup>
    </div>
  </Teleport>
</template>

<script setup lang="ts">
import { ref, onMounted, onUnmounted } from 'vue'
import { getIconSvg } from '../assets/icons'

export interface ToastItem {
  id: number
  type: 'success' | 'error' | 'warning' | 'info'
  title: string
  message?: string
  duration?: number
  leaving?: boolean
}

const props = withDefaults(defineProps<{
  position?: 'top-right' | 'top-left' | 'bottom-right' | 'bottom-left' | 'top-center' | 'bottom-center'
  maxToasts?: number
}>(), {
  position: 'top-right',
  maxToasts: 5
})

const toasts = ref<ToastItem[]>([])
let toastId = 0
const activeTimers = new Set<ReturnType<typeof setTimeout>>()

function getIcon(type: string): string {
  const iconMap: Record<string, string> = {
    success: 'check-circle',
    error: 'x-circle',
    warning: 'alert',
    info: 'info'
  }
  return getIconSvg(iconMap[type] || 'info', 18)
}

function show(type: ToastItem['type'], title: string, message?: string, duration: number = 3000): number {
  const id = ++toastId
  const toast: ToastItem = { id, type, title, message, duration, leaving: false }
  
  // 超过最大数量时，移除最早的
  if (toasts.value.length >= props.maxToasts) {
    const oldest = toasts.value[0]
    if (oldest) dismiss(oldest.id)
  }
  
  toasts.value.push(toast)
  
  // 自动关闭
  if (duration > 0) {
    const timer = setTimeout(() => dismiss(id), duration)
    activeTimers.add(timer)
  }
  
  return id
}

function dismiss(id: number): void {
  const toast = toasts.value.find(t => t.id === id)
  if (toast) {
    toast.leaving = true
    const removeTimer = setTimeout(() => {
      toasts.value = toasts.value.filter(t => t.id !== id)
      activeTimers.delete(removeTimer)
    }, 300)
    activeTimers.add(removeTimer)
  }
}

function clearAll(): void {
  toasts.value.forEach(t => dismiss(t.id))
}

// 全局方法
const toast = {
  success: (title: string, message?: string, duration?: number) => show('success', title, message, duration),
  error: (title: string, message?: string, duration?: number) => show('error', title, message, duration),
  warning: (title: string, message?: string, duration?: number) => show('warning', title, message, duration),
  info: (title: string, message?: string, duration?: number) => show('info', title, message, duration),
  dismiss,
  clearAll
}

// 挂载到全局
onMounted(() => {
  (window as any).$toast = toast
})

// 组件卸载时清理所有定时器和全局引用
onUnmounted(() => {
  activeTimers.forEach(timer => clearTimeout(timer))
  activeTimers.clear()
  if ((window as any).$toast === toast) {
    delete (window as any).$toast
  }
})

defineExpose({ show, dismiss, clearAll, toast })
</script>

<style scoped>
.toast-container {
  position: fixed;
  z-index: 9999;
  display: flex;
  flex-direction: column;
  gap: 12px;
  pointer-events: none;
  max-width: 400px;
}

.toast-container.top-right { top: 20px; right: 20px; }
.toast-container.top-left { top: 20px; left: 20px; }
.toast-container.bottom-right { bottom: 20px; right: 20px; }
.toast-container.bottom-left { bottom: 20px; left: 20px; }
.toast-container.top-center { top: 20px; left: 50%; transform: translateX(-50%); }
.toast-container.bottom-center { bottom: 20px; left: 50%; transform: translateX(-50%); }

.toast {
  display: flex;
  align-items: flex-start;
  gap: 12px;
  padding: 14px 16px;
  background: var(--color-bg-card, #fff);
  border-radius: 10px;
  box-shadow: 0 4px 20px rgba(0, 0, 0, 0.12);
  border-left: 4px solid;
  cursor: pointer;
  pointer-events: auto;
  transition: all 0.3s ease;
  min-width: 280px;
}

.toast:hover {
  transform: translateX(-4px);
  box-shadow: 0 6px 24px rgba(0, 0, 0, 0.16);
}

.toast.success { border-left-color: #8AAE3C; }
.toast.success .toast-icon { color: #8AAE3C; }

.toast.error { border-left-color: #C25E1A; }
.toast.error .toast-icon { color: #C25E1A; }

.toast.warning { border-left-color: #E8A838; }
.toast.warning .toast-icon { color: #E8A838; }

.toast.info { border-left-color: #4A90D9; }
.toast.info .toast-icon { color: #4A90D9; }

.toast-icon {
  flex-shrink: 0;
  display: flex;
  align-items: center;
  margin-top: 1px;
}

.toast-content {
  flex: 1;
  min-width: 0;
}

.toast-title {
  font-size: 14px;
  font-weight: 600;
  color: #2C3323;
  margin-bottom: 2px;
}

.toast-message {
  font-size: 13px;
  color: #6B7280;
  line-height: 1.4;
  word-break: break-word;
}

.toast-close {
  flex-shrink: 0;
  color: #9CA3AF;
  cursor: pointer;
  opacity: 0.6;
  transition: opacity 0.2s;
  display: flex;
  align-items: center;
}

.toast-close:hover {
  opacity: 1;
}

/* 动画 */
.toast-enter-active {
  transition: all 0.3s ease;
}

.toast-leave-active {
  transition: all 0.3s ease;
  position: absolute;
}

.toast-enter-from {
  opacity: 0;
  transform: translateX(100%);
}

.toast-leave-to {
  opacity: 0;
  transform: translateX(100%);
}

.toast-leaving {
  opacity: 0.5;
}

/* 深色模式 */
.dark-mode .toast {
  background: #252A1E;
  box-shadow: 0 4px 20px rgba(0, 0, 0, 0.4);
}

.dark-mode .toast-title {
  color: #E8EDE0;
}

.dark-mode .toast-message {
  color: #9CA3AF;
}
</style>
