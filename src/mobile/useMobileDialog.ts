import { reactive } from 'vue'

export type MobileDialogMode = 'confirm' | 'prompt' | 'alert'

export interface MobileDialogOptions {
  title?: string
  placeholder?: string
  confirmText?: string
  cancelText?: string
  danger?: boolean
}

interface MobileDialogState {
  open: boolean
  mode: MobileDialogMode
  title: string
  message: string
  value: string
  placeholder: string
  confirmText: string
  cancelText: string
  danger: boolean
  resolve: ((value: any) => void) | null
}

export const mobileDialogState = reactive<MobileDialogState>({
  open: false,
  mode: 'confirm',
  title: '',
  message: '',
  value: '',
  placeholder: '',
  confirmText: '确定',
  cancelText: '取消',
  danger: false,
  resolve: null,
})

function openDialog(mode: MobileDialogMode, message: string, options: MobileDialogOptions = {}, defaultValue = ''): Promise<any> {
  // 上一次弹窗还没结束就被新弹窗覆盖时，先把旧弹窗按取消处理
  if (mobileDialogState.resolve) {
    try { mobileDialogState.resolve(mode === 'prompt' ? null : false) } catch { /* ignore */ }
  }
  return new Promise((resolve) => {
    mobileDialogState.open = true
    mobileDialogState.mode = mode
    mobileDialogState.title = options.title || ({ confirm: '请确认', prompt: '请输入', alert: '提示' } as Record<string, string>)[mode]
    mobileDialogState.message = message
    mobileDialogState.value = defaultValue
    mobileDialogState.placeholder = options.placeholder || ''
    mobileDialogState.confirmText = options.confirmText || '确定'
    mobileDialogState.cancelText = options.cancelText || '取消'
    mobileDialogState.danger = Boolean(options.danger)
    mobileDialogState.resolve = resolve
  })
}

export function mobileConfirm(message: string, options: MobileDialogOptions = {}): Promise<boolean> {
  return openDialog('confirm', message, options)
}

export function mobilePrompt(message: string, defaultValue = '', options: MobileDialogOptions = {}): Promise<string | null> {
  return openDialog('prompt', message, options, defaultValue)
}

export function mobileAlert(message: string, options: MobileDialogOptions = {}): Promise<void> {
  return openDialog('alert', message, options).then(() => undefined)
}

export function resolveMobileDialog(confirmed: boolean): void {
  const state = mobileDialogState
  if (!state.open) return
  const resolver = state.resolve
  const result = state.mode === 'prompt' ? (confirmed ? state.value.trim() : null) : confirmed
  state.open = false
  state.resolve = null
  try { resolver?.(result) } catch { /* ignore */ }
}