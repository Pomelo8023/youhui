<!--
  ComfyUI 状态条

  以前"连不上"只表现为一句红色 toast，用户不知道该点哪。
  这里把状态说清楚：已连接 / 正在启动（带秒数）/ 未启动（一键启动）/ 未找到（自动扫描）。
  在线时只显示一个安静的小圆点，不抢注意力。
-->
<template>
  <div class="comfy-pill" :class="['state-' + status.state, { busy }]" @click="onPrimary">
    <span class="dot"></span>
    <span class="text">{{ label }}</span>
    <span v-if="showVram" class="meta">{{ vramText }}</span>

    <button
      v-if="status.state === 'offline' || status.state === 'missing'"
      class="action"
      :disabled="busy"
      @click.stop="onPrimary"
    >
      {{ busy ? '处理中…' : status.state === 'offline' ? '启动' : '扫描' }}
    </button>

    <button
      v-else-if="status.state === 'online'"
      class="action ghost"
      :disabled="busy"
      title="卸载模型、回收显存（上一轮任务占住显存时用）"
      @click.stop="onFree"
    >
      释放显存
    </button>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, onUnmounted } from 'vue'
import { toast } from '../lib/toast'
import { useComfyuiStatus } from '../composables/useComfyuiStatus'

const comfy = useComfyuiStatus()
const { status, label, vramText, busy } = comfy

const showVram = computed(() => status.state === 'online' && Boolean(vramText.value))

async function onPrimary() {
  if (busy.value) return
  if (status.state === 'online') {
    toast.info('ComfyUI 已连接', status.url || '')
    return
  }
  if (status.state === 'starting') {
    toast.info('正在启动 ComfyUI', '首次加载节点通常 30~90 秒，启动完这里会自动变绿')
    return
  }
  if (status.state === 'offline') {
    const result = await comfy.start()
    toast[result.success ? 'info' : 'error'](
      result.success ? '正在启动 ComfyUI' : '启动失败',
      result.message,
    )
    return
  }
  // missing：先扫，扫不到再让后端试启动
  const found = await comfy.scan(true)
  if (!found && status.can_start) {
    const result = await comfy.start()
    toast[result.success ? 'info' : 'error'](result.success ? '正在启动 ComfyUI' : '启动失败', result.message)
    return
  }
  toast[found ? 'success' : 'error'](
    found ? '已找到 ComfyUI' : '没找到 ComfyUI',
    found ? '地址已自动记住，下次启动直接连' : '请确认已安装 ComfyUI，或在设置里填写安装目录',
  )
}

async function onFree() {
  if (busy.value) return
  const result = await comfy.freeVram()
  toast[result.success ? 'success' : 'error'](result.success ? '已释放显存' : '释放失败', result.message)
}

onMounted(() => comfy.mount(true))
onUnmounted(() => comfy.unmount())
</script>

<style scoped>
.comfy-pill {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  height: 30px;
  padding: 0 10px;
  border-radius: 15px;
  border: 1px solid var(--color-border);
  background: var(--color-bg-card);
  color: var(--color-text-secondary);
  font-size: 12px;
  cursor: pointer;
  user-select: none;
  white-space: nowrap;
  transition: border-color 0.2s, background 0.2s;
}
.comfy-pill:hover { background: var(--color-bg-hover); }
.comfy-pill.busy { opacity: 0.75; cursor: progress; }

.dot { width: 7px; height: 7px; border-radius: 50%; background: var(--color-text-muted); flex: none; }
.state-online .dot { background: var(--color-success); }
.state-starting .dot { background: var(--color-warning); animation: comfy-pulse 1.2s ease-in-out infinite; }
.state-offline .dot { background: var(--color-danger); }
.state-missing .dot { background: var(--color-text-muted); }

.meta { color: var(--color-text-muted); font-size: 11px; }

.action {
  border: none;
  border-radius: 10px;
  height: 20px;
  padding: 0 8px;
  font-size: 11px;
  background: var(--color-primary);
  color: var(--color-text-inverse);
  cursor: pointer;
}
.action:disabled { opacity: 0.6; cursor: progress; }
.action.ghost { background: transparent; color: var(--color-text-muted); }
.action.ghost:hover { color: var(--color-primary); }

@keyframes comfy-pulse {
  0%, 100% { opacity: 1; }
  50% { opacity: 0.35; }
}

@media (max-width: 767px) {
  .meta { display: none; }
  .comfy-pill { height: 26px; font-size: 11px; }
}
</style>
