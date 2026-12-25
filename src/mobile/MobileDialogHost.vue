<template>
  <Teleport to="body">
    <div v-if="state.open" class="m-dialog-mask" role="presentation" @click.self="cancel" @keydown.esc="cancel">
      <div class="m-dialog" role="dialog" aria-modal="true" :aria-label="state.title">
        <div class="m-dialog-head">
          <div class="m-dialog-title">{{ state.title }}</div>
          <button class="m-dialog-x" aria-label="关闭" @click="cancel"><MobileIcon name="close" :size="16" /></button>
        </div>
        <div class="m-dialog-body">
          <div class="m-dialog-message">{{ state.message }}</div>
          <input
            v-if="state.mode === 'prompt'"
            ref="inputRef"
            v-model="state.value"
            class="m-input m-dialog-input"
            :placeholder="state.placeholder"
            enterkeyhint="done"
            @keyup.enter="confirm"
          />
        </div>
        <div class="m-dialog-actions">
          <button v-if="state.mode !== 'alert'" class="m-btn grow" @click="cancel">{{ state.cancelText }}</button>
          <button class="m-btn grow" :class="state.danger ? 'danger' : 'primary'" @click="confirm">{{ state.confirmText }}</button>
        </div>
      </div>
    </div>
  </Teleport>
</template>

<script setup lang="ts">
import { nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import MobileIcon from './MobileIcon.vue'
import { mobileDialogState as state, resolveMobileDialog } from './useMobileDialog'

const inputRef = ref<HTMLInputElement | null>(null)

function confirm() {
  resolveMobileDialog(true)
}
function cancel() {
  resolveMobileDialog(false)
}
function onKeydown(ev: KeyboardEvent) {
  if (ev.key === 'Escape' && state.open) {
    ev.preventDefault()
    cancel()
  }
}

watch(() => state.open, (open) => {
  document.documentElement.classList.toggle('m-dialog-open', Boolean(open))
  if (!open) return
  if (state.mode === 'prompt') {
    void nextTick(() => {
      inputRef.value?.focus()
      inputRef.value?.select()
    })
  }
}, { immediate: true })

onMounted(() => window.addEventListener('keydown', onKeydown))
onUnmounted(() => {
  window.removeEventListener('keydown', onKeydown)
  document.documentElement.classList.remove('m-dialog-open')
})
</script>