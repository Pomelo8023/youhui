<template>
  <div v-if="visible" class="modal-overlay" @click.self="handleClose">
    <div class="modal character-editor">
      <div class="modal-header">
        <h3>编辑角色</h3>
        <button class="close-btn" @click="handleClose">
          <span v-html="getIconSvg('close', 16)"></span>
        </button>
      </div>
      <div class="modal-body">
        <div class="form-grid">
          <!-- 基本信息 -->
          <div class="form-section">
            <h4>基本信息</h4>
            <div class="form-group">
              <label>角色名称</label>
              <input v-model="form.name" type="text" placeholder="请输入角色名称" />
            </div>
            <div class="form-row">
              <div class="form-group">
                <label>性别</label>
                <select v-model="form.gender">
                  <option value="male">男</option>
                  <option value="female">女</option>
                  <option value="other">其他</option>
                </select>
              </div>
              <div class="form-group">
                <label>年龄</label>
                <input v-model.number="form.age" type="number" min="0" max="150" />
              </div>
            </div>
            <div class="form-group">
              <label>昵称</label>
              <input v-model="form.nickname" type="text" placeholder="请输入昵称（可选）" />
            </div>
          </div>

          <!-- 声音 -->
          <div class="form-section">
            <h4>声音</h4>
            <div class="form-group">
              <label>默认音色（全剧这个角色都用它）</label>
              <select
                :value="form.voiceId || ''"
                @change="onPickVoice(($event.target as HTMLSelectElement).value)"
              >
                <option value="">未设置（配音时按性别兜底）</option>
                <option
                  v-for="v in voiceOptions.filter((x: any) => x.voiceId)"
                  :key="v.id"
                  :value="v.voiceId"
                >
                  {{ v.name }}{{ v.description ? ' · ' + v.description.slice(0, 12) : '' }}
                </option>
              </select>
            </div>
            <div class="form-group">
              <label>音色描述（可手写，给分析/试听参考）</label>
              <input v-model="form.voiceType" type="text" placeholder="如：低沉沙哑，语速偏慢" />
            </div>
          </div>

          <!-- 描述信息 -->
          <div class="form-section">
            <h4>描述信息</h4>
            <div class="form-group">
              <label>角色描述</label>
              <textarea v-model="form.description" rows="2" placeholder="简要描述角色"></textarea>
            </div>
            <div class="form-group">
              <label>外貌特征</label>
              <textarea v-model="form.appearance" rows="3" placeholder="详细描述外貌特征，如发型、服装、身材等"></textarea>
            </div>
            <div class="form-group">
              <label>性格特点</label>
              <textarea v-model="form.personality" rows="2" placeholder="描述角色性格特点"></textarea>
            </div>
            <div class="form-group">
              <label>背景故事</label>
              <textarea v-model="form.background" rows="3" placeholder="角色的背景故事"></textarea>
            </div>
            <div class="form-group">
              <label>外貌变化（全生命周期）</label>
              <textarea v-model="form.appearance_changes" rows="2" placeholder="如：第3集起受伤留疤、第10集变老"></textarea>
            </div>
            <div class="form-group">
              <label>服装变化（全生命周期）</label>
              <textarea v-model="form.clothing_changes" rows="2" placeholder="如：第5集换战袍、第8集穿婚纱"></textarea>
            </div>
          </div>

          <!-- 参考图 -->
          <div class="form-section">
            <h4>参考图片</h4>
            <div class="form-group">
              <label>头像</label>
              <div class="image-upload">
                <div v-if="form.avatar" class="image-preview">
                  <img :src="resolveMediaUrl(form.avatar)" alt="头像" />
                  <button class="remove-btn" @click="form.avatar = ''">
                    <span v-html="getIconSvg('close', 12)"></span>
                  </button>
                </div>
                <label v-else class="upload-placeholder" @click="triggerUpload('avatar')">
                  <span v-html="getIconSvg('upload', 24, '#8AAE3C')"></span>
                  <span>点击上传头像</span>
                </label>
                <input ref="avatarInput" type="file" accept="image/*" style="display:none" @change="handleImageUpload($event, 'avatar')" />
              </div>
            </div>
            <div class="form-group">
              <label>参考图（多张）</label>
              <div class="reference-images">
                <div v-for="(img, idx) in form.referenceImages" :key="idx" class="ref-image">
                  <img :src="resolveMediaUrl(img)" alt="参考图" />
                  <button class="remove-btn" @click="removeReferenceImage(idx)">
                    <span v-html="getIconSvg('close', 12)"></span>
                  </button>
                </div>
                <label class="upload-placeholder small" @click="triggerUpload('reference')">
                  <span v-html="getIconSvg('plus', 20, '#8AAE3C')"></span>
                </label>
                <input ref="referenceInput" type="file" accept="image/*" multiple style="display:none" @change="handleImageUpload($event, 'reference')" />
              </div>
            </div>

            <!-- 五视图：一次锁住这个人的正/侧/背，后面每镜都拿它当锚点 -->
            <div class="form-group">
              <label>五视图（锁脸）</label>
              <div class="sheet-box">
                <div v-if="sheetPreview" class="sheet-preview">
                  <img :src="resolveMediaUrl(sheetPreview)" alt="五视图" />
                </div>
                <div class="sheet-side">
                  <button class="sheet-btn" :disabled="generatingSheet" @click="generateSheet">
                    {{ generatingSheet ? '生成中…约 30 秒' : (sheetPreview ? '重新生成五视图' : '生成五视图') }}
                  </button>
                  <p class="sheet-hint">
                    用「外貌特征 + 角色描述」出同一人的五个角度，生成后自动加进参考图。
                  </p>
                </div>
              </div>
            </div>
          </div>

          <!-- 标签 -->
          <div class="form-section">
            <h4>标签</h4>
            <div class="form-group">
              <label>角色标签</label>
              <div class="tags-input">
                <span v-for="(tag, idx) in form.tags" :key="idx" class="tag">
                  {{ tag }}
                  <button @click="removeTag(idx)">×</button>
                </span>
                <input
                  v-model="newTag"
                  type="text"
                  placeholder="输入标签后按回车添加"
                  @keyup.enter="addTag"
                />
              </div>
            </div>
          </div>
        </div>
      </div>
      <div class="modal-footer">
        <button class="btn btn-secondary" @click="handleClose">取消</button>
        <button class="btn btn-primary" @click="handleSave">保存</button>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { toast } from '../lib/toast'
import { apiPost, resolveMediaUrl } from '../api/http'
import { ref, watch, computed } from 'vue'
import type { Character } from '../types'
import { useAssetLibraryStore } from '../stores/assetLibrary'

const assetLibraryStore = useAssetLibraryStore()

/** 可选音色：来自素材库「音色」分类；角色锁的是 voiceId，名字一起存便于展示 */
const voiceOptions = computed(() => assetLibraryStore.voices)

function onPickVoice(voiceId: string) {
  const v = assetLibraryStore.voices.find((x: any) => x.voiceId === voiceId)
  form.value.voiceId = voiceId
  form.value.voiceName = v?.name || ''
}

const props = defineProps<{
  visible: boolean
  character: Character | null
}>()

const emit = defineEmits<{
  (e: 'update:visible', value: boolean): void
  (e: 'save', character: Character): void
}>()

// 五视图：一次出同一个人五个角度，作为后面每镜的身份锚点
const generatingSheet = ref(false)
const sheetPreview = ref('')

async function generateSheet() {
  const desc = [form.value.appearance, form.value.description]
    .map((s) => (s || '').trim())
    .filter(Boolean)
    .join('，')
  if (!desc) {
    toast.notify('先填「外貌特征」，五视图才知道这个人长什么样')
    return
  }
  generatingSheet.value = true
  try {
    const data = await apiPost<{ success: boolean; local_url?: string; remote_url?: string; error?: string }>(
      '/character-sheet',
      { description: desc, name: form.value.name || '' },
    )
    if (!data?.success) {
      toast.error('五视图生成失败', data?.error || '稍后再试')
      return
    }
    const url = resolveMediaUrl(data.local_url || data.remote_url || '')
    sheetPreview.value = url
    form.value.threeViewImage = url
    if (!form.value.referenceImages) form.value.referenceImages = []
    if (url && !form.value.referenceImages.includes(url)) form.value.referenceImages.unshift(url)
    toast.success('五视图已生成', '已加入参考图，记得点保存')
  } catch (e) {
    toast.error('五视图生成失败', e instanceof Error ? e.message : '稍后再试')
  } finally {
    generatingSheet.value = false
  }
}

const getIconSvg = (name: string, size: number = 16, color: string = 'currentColor') => {
  const icons: Record<string, string> = {
    close: `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="${color}" stroke-width="2"><path d="M18 6L6 18M6 6l12 12"/></svg>`,
    upload: `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="${color}" stroke-width="2"><path d="M21 15v4a2 2 0 01-2 2H5a2 2 0 01-2-2v-4M17 8l-5-5-5 5M12 3v12"/></svg>`,
    plus: `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="${color}" stroke-width="2"><path d="M12 5v14M5 12h14"/></svg>`,
  }
  return icons[name] || ''
}

const form = ref<Partial<Character>>({
  name: '',
  gender: 'other',
  age: 25,
  nickname: '',
  description: '',
  appearance: '',
  personality: '',
  background: '',
  appearance_changes: '',
  clothing_changes: '',
  avatar: '',
  referenceImages: [],
  tags: [],
})

const newTag = ref('')
const avatarInput = ref<HTMLInputElement | null>(null)
const referenceInput = ref<HTMLInputElement | null>(null)

watch(() => props.character, (char) => {
  if (char) {
    // 深拷一份数组，取消编辑时不会把上传/删除直接写回素材库
    form.value = {
      ...char,
      referenceImages: [...(char.referenceImages || [])],
      tags: [...(char.tags || [])],
    }
    sheetPreview.value = (char as any).threeViewImage || ''
  } else {
    form.value = {
      name: '', gender: 'other', age: 25, nickname: '', description: '', appearance: '',
      personality: '', background: '', appearance_changes: '', clothing_changes: '',
      avatar: '', referenceImages: [], threeViewImage: '', tags: [],
    }
    sheetPreview.value = ''
  }
}, { immediate: true })

const visible = computed({
  get: () => props.visible,
  set: (val) => emit('update:visible', val)
})

function handleClose() {
  visible.value = false
}

function handleSave() {
  if (!form.value.name?.trim()) {
    toast.notify('请输入角色名称')
    return
  }
  emit('save', form.value as Character)
  visible.value = false
}

function triggerUpload(type: 'avatar' | 'reference') {
  if (type === 'avatar') {
    avatarInput.value?.click()
  } else {
    referenceInput.value?.click()
  }
}

function handleImageUpload(event: Event, type: 'avatar' | 'reference') {
  const input = event.target as HTMLInputElement
  const files = input.files
  if (!files || files.length === 0) return

  const processFile = (file: File) => {
    return new Promise<string>((resolve) => {
      const reader = new FileReader()
      reader.onload = (e) => resolve(e.target?.result as string)
      reader.readAsDataURL(file)
    })
  }

  if (type === 'avatar') {
    processFile(files[0]).then((dataUrl) => {
      form.value.avatar = dataUrl
    })
  } else {
    Array.from(files).forEach((file) => {
      processFile(file).then((dataUrl) => {
        if (!form.value.referenceImages) form.value.referenceImages = []
        form.value.referenceImages.push(dataUrl)
      })
    })
  }
  input.value = ''
}

function removeReferenceImage(index: number) {
  form.value.referenceImages?.splice(index, 1)
}

function addTag() {
  const tag = newTag.value.trim()
  if (tag && !form.value.tags?.includes(tag)) {
    if (!form.value.tags) form.value.tags = []
    form.value.tags.push(tag)
  }
  newTag.value = ''
}

function removeTag(index: number) {
  form.value.tags?.splice(index, 1)
}
</script>

<style scoped>
/* 五视图 */
.sheet-box {
  display: flex;
  gap: 10px;
  align-items: flex-start;
  flex-wrap: wrap;
}
.sheet-preview {
  width: 100%;
  max-width: 320px;
  border: 1px solid var(--color-border, #E3E6DA);
  border-radius: 8px;
  overflow: hidden;
  background: #fff;
}
.sheet-preview img {
  display: block;
  width: 100%;
  height: auto;
}
.sheet-side {
  flex: 1;
  min-width: 160px;
}
.sheet-btn {
  padding: 7px 12px;
  border: 1px solid #8AAE3C;
  background: #8AAE3C;
  color: #fff;
  border-radius: 8px;
  font-size: 13px;
  cursor: pointer;
}
.sheet-btn:disabled {
  opacity: 0.6;
  cursor: default;
}
.sheet-hint {
  margin: 6px 0 0;
  font-size: 12px;
  line-height: 1.6;
  color: var(--color-text-muted, #6B735F);
}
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
  background: var(--card-bg, #fff);
  border-radius: 12px;
  width: 90%;
  max-width: 800px;
  max-height: 85vh;
  display: flex;
  flex-direction: column;
  box-shadow: 0 20px 60px rgba(0, 0, 0, 0.3);
}

.modal-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 16px 20px;
  border-bottom: 1px solid var(--border-color, #e5e7eb);
}

.modal-header h3 {
  margin: 0;
  font-size: 18px;
  color: var(--text-primary, #1f2937);
}

.close-btn {
  background: none;
  border: none;
  cursor: pointer;
  padding: 4px;
  border-radius: 4px;
  color: var(--text-secondary, #6b7280);
}

.close-btn:hover {
  background: var(--hover-bg, #f3f4f6);
}

.modal-body {
  flex: 1;
  overflow-y: auto;
  padding: 20px;
}

.form-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 20px;
}

.form-section {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.form-section h4 {
  margin: 0 0 4px 0;
  font-size: 14px;
  color: var(--text-primary, #1f2937);
  border-bottom: 2px solid var(--brand-color, #8AAE3C);
  padding-bottom: 4px;
  display: inline-block;
}

.form-group {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.form-group label {
  font-size: 13px;
  color: var(--text-secondary, #6b7280);
  font-weight: 500;
}

.form-group input,
.form-group select,
.form-group textarea {
  padding: 8px 12px;
  border: 1px solid var(--border-color, #d1d5db);
  border-radius: 8px;
  font-size: 14px;
  color: var(--text-primary, #1f2937);
  background: var(--input-bg, #fff);
  transition: border-color 0.2s;
}

.form-group input:focus,
.form-group select:focus,
.form-group textarea:focus {
  outline: none;
  border-color: var(--brand-color, #8AAE3C);
}

.form-group textarea {
  resize: vertical;
  min-height: 60px;
}

.form-row {
  display: flex;
  gap: 12px;
}

.form-row .form-group {
  flex: 1;
}

.image-upload {
  display: flex;
  gap: 12px;
  flex-wrap: wrap;
}

.image-preview,
.upload-placeholder {
  width: 100px;
  height: 100px;
  border-radius: 8px;
  border: 2px dashed var(--border-color, #d1d5db);
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  position: relative;
  overflow: hidden;
  background: var(--surface-bg, #f9fafb);
}

.upload-placeholder:hover {
  border-color: var(--brand-color, #8AAE3C);
}

.upload-placeholder span:last-child {
  font-size: 11px;
  color: var(--text-secondary, #6b7280);
  margin-top: 4px;
}

.upload-placeholder.small {
  width: 80px;
  height: 80px;
}

.image-preview img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.remove-btn {
  position: absolute;
  top: 2px;
  right: 2px;
  background: rgba(0, 0, 0, 0.6);
  border: none;
  border-radius: 50%;
  width: 20px;
  height: 20px;
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  color: white;
}

.reference-images {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}

.ref-image {
  width: 80px;
  height: 80px;
  border-radius: 8px;
  overflow: hidden;
  position: relative;
}

.ref-image img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.tags-input {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  padding: 8px;
  border: 1px solid var(--border-color, #d1d5db);
  border-radius: 8px;
  min-height: 40px;
}

.tag {
  background: var(--brand-color, #8AAE3C);
  color: white;
  padding: 2px 8px;
  border-radius: 12px;
  font-size: 12px;
  display: flex;
  align-items: center;
  gap: 4px;
}

.tag button {
  background: none;
  border: none;
  color: white;
  cursor: pointer;
  font-size: 14px;
  line-height: 1;
}

.tags-input input {
  flex: 1;
  min-width: 100px;
  border: none;
  outline: none;
  font-size: 13px;
  background: transparent;
}

.modal-footer {
  display: flex;
  justify-content: flex-end;
  gap: 12px;
  padding: 16px 20px;
  border-top: 1px solid var(--border-color, #e5e7eb);
}

.btn {
  padding: 8px 20px;
  border-radius: 8px;
  font-size: 14px;
  cursor: pointer;
  border: none;
  transition: all 0.2s;
}

.btn-primary {
  background: var(--brand-color, #8AAE3C);
  color: white;
}

.btn-primary:hover {
  background: var(--brand-hover, #7a9e2c);
}

.btn-secondary {
  background: var(--surface-bg, #f3f4f6);
  color: var(--text-primary, #1f2937);
}

.btn-secondary:hover {
  background: var(--hover-bg, #e5e7eb);
}

@media (max-width: 640px) {
  .form-grid {
    grid-template-columns: 1fr;
  }
}
</style>
