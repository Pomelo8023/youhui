<template>
  <div class="m-modal m-asset-editor" role="dialog" aria-modal="true" :aria-label="title">
    <div class="m-modal-head">
      <button class="m-btn sm ghost m-back-btn" aria-label="返回" @click="requestClose"><MobileIcon name="arrow-left" :size="19" /></button>
      <div class="m-grow">
        <div class="m-modal-title">{{ title }}</div>
        <div class="m-hint">{{ subtitle }}</div>
      </div>
    </div>

    <div class="m-modal-body">
      <div v-if="uploading" class="m-upload-status m-mb10" role="status" aria-live="polite">
        <div class="m-upload-head">
          <span>{{ uploadStatusText }}</span>
          <button class="m-link-btn" :disabled="cancelling" @click="cancelUpload">{{ cancelling ? '取消中…' : '取消上传' }}</button>
        </div>
        <div class="m-progress"><i :style="{ width: Math.max(0, Math.min(100, uploadPercent)) + '%' }" /></div>
      </div>

      <!-- 角色 -->
      <template v-if="type === 'character'">
        <div class="m-card">
          <div class="m-subsection-title m-first-sub">基本信息</div>
          <div class="m-field">
            <label class="m-label">角色名称</label>
            <input class="m-input" v-model="draft.name" maxlength="40" placeholder="例如：林晚" />
          </div>
          <div class="m-grid2">
            <div class="m-field">
              <label class="m-label">性别</label>
              <select class="m-select" v-model="draft.gender">
                <option value="male">男</option>
                <option value="female">女</option>
                <option value="other">其他</option>
              </select>
            </div>
            <div class="m-field">
              <label class="m-label">年龄</label>
              <input class="m-input" type="number" min="0" max="150" v-model.number="draft.age" />
            </div>
          </div>
          <div class="m-field">
            <label class="m-label">昵称</label>
            <input class="m-input" v-model="draft.nickname" maxlength="40" placeholder="可选，例如：晚晚" />
          </div>
        </div>

        <div class="m-card">
          <div class="m-subsection-title m-first-sub">形象参考</div>
          <div class="m-field">
            <label class="m-label">头像</label>
            <div v-if="draft.avatar" class="m-upload-frame m-mb8">
              <img :src="resolveMediaUrl(draft.avatar)" class="m-img-thumb m-asset-preview" alt="角色头像" />
              <button class="m-thumb-remove" aria-label="移除头像" @click="draft.avatar = ''"><MobileIcon name="close" :size="13" /></button>
            </div>
            <label class="m-btn sm soft block">
              <MobileIcon name="camera" :size="14" />{{ draft.avatar ? '更换头像' : '上传头像' }}
              <input type="file" accept="image/*" style="display:none" :disabled="uploading" @change="pickSingle('avatar', $event)" />
            </label>
          </div>
          <div class="m-field">
            <label class="m-label">参考图（可多张，用于锁定角色长相）</label>
            <div v-if="(draft.referenceImages || []).length" class="m-ref-grid m-mb8">
              <div v-for="(img, i) in draft.referenceImages" :key="img + '_' + i" class="m-ref-item">
                <img :src="resolveMediaUrl(img)" alt="角色参考图" />
                <button class="m-thumb-remove" aria-label="移除参考图" @click="draft.referenceImages.splice(i, 1)"><MobileIcon name="close" :size="13" /></button>
              </div>
            </div>
            <label class="m-btn sm soft block">
              <MobileIcon name="image" :size="14" />添加参考图（可多选）
              <input type="file" accept="image/*" multiple style="display:none" :disabled="uploading" @change="pickMultiple('referenceImages', $event)" />
            </label>
          </div>
          <div class="m-field">
            <label class="m-label">五视图（锁脸参考表）</label>
            <div v-if="draft.threeViewImage" class="m-upload-frame m-mb8">
              <img :src="resolveMediaUrl(draft.threeViewImage)" class="m-img-thumb m-asset-preview" alt="角色五视图" />
              <button class="m-thumb-remove" aria-label="移除五视图" @click="draft.threeViewImage = ''"><MobileIcon name="close" :size="13" /></button>
            </div>
            <label class="m-btn sm soft block">
              <MobileIcon name="camera" :size="14" />{{ draft.threeViewImage ? '更换五视图' : '上传五视图' }}
              <input type="file" accept="image/*" style="display:none" :disabled="uploading" @change="pickSingle('threeViewImage', $event)" />
            </label>
          </div>
        </div>

        <div class="m-card">
          <div class="m-subsection-title m-first-sub">角色设定</div>
          <div class="m-field">
            <label class="m-label">角色描述</label>
            <textarea class="m-textarea" rows="2" v-model="draft.description" placeholder="简要描述角色身份与定位" />
          </div>
          <div class="m-field">
            <label class="m-label">外貌特征</label>
            <textarea class="m-textarea" rows="3" v-model="draft.appearance" placeholder="发型、脸型、身材、常穿服装..." />
          </div>
          <div class="m-field">
            <label class="m-label">性格特点</label>
            <textarea class="m-textarea" rows="2" v-model="draft.personality" placeholder="角色性格与说话方式" />
          </div>
          <div class="m-field">
            <label class="m-label">背景故事</label>
            <textarea class="m-textarea" rows="3" v-model="draft.background" placeholder="角色经历、人物关系、动机" />
          </div>
          <div class="m-field">
            <label class="m-label">外貌变化（全生命周期）</label>
            <textarea class="m-textarea" rows="2" v-model="draft.appearance_changes" placeholder="如：第 3 集起受伤留疤、第 10 集变老" />
          </div>
          <div class="m-field">
            <label class="m-label">服装变化（全生命周期）</label>
            <textarea class="m-textarea" rows="2" v-model="draft.clothing_changes" placeholder="如：第 5 集换战袍、第 8 集穿婚纱" />
          </div>
        </div>

        <div class="m-card">
          <div class="m-subsection-title m-first-sub">声音</div>
          <div class="m-field" v-if="voiceOptions.length">
            <label class="m-label">默认音色（全剧这个角色都用它）</label>
            <select class="m-select" :value="draft.voiceId || ''" @change="onPickVoice(($event.target as HTMLSelectElement).value)">
              <option value="">未设置（配音时按性别兜底）</option>
              <option v-for="v in voiceOptions" :key="v.id || v.voiceId" :value="v.voiceId">{{ v.name }}{{ v.description ? ' · ' + v.description.slice(0, 12) : '' }}</option>
            </select>
          </div>
          <div class="m-field">
            <label class="m-label">音色描述</label>
            <input class="m-input" v-model="draft.voiceType" placeholder="如：低沉沙哑，语速偏慢" />
          </div>
          <div class="m-hint" v-if="!voiceOptions.length">素材库暂无音色资产，可先填写音色描述；电脑端添加音色后可在这里绑定。</div>
        </div>
      </template>

      <!-- 场景 -->
      <template v-else-if="type === 'scene'">
        <div class="m-card">
          <div class="m-subsection-title m-first-sub">场景设定</div>
          <div class="m-field">
            <label class="m-label">场景名称</label>
            <input class="m-input" v-model="draft.name" maxlength="60" placeholder="例如：便利店·夜" />
          </div>
          <div class="m-field">
            <label class="m-label">场景描述</label>
            <textarea class="m-textarea" rows="3" v-model="draft.description" placeholder="场景整体样貌与关键陈设" />
          </div>
          <div class="m-grid2">
            <div class="m-field">
              <label class="m-label">时间段</label>
              <select class="m-select" v-model="draft.timeOfDay">
                <option v-for="v in timeOptions" :key="v" :value="v">{{ v }}</option>
              </select>
            </div>
            <div class="m-field">
              <label class="m-label">天气</label>
              <select class="m-select" v-model="draft.weather">
                <option v-for="v in weatherOptions" :key="v" :value="v">{{ v }}</option>
              </select>
            </div>
          </div>
          <div class="m-field">
            <label class="m-label">地点类型</label>
            <input class="m-input" v-model="draft.locationType" placeholder="如：室内 / 室外 / 城市 / 乡村" />
          </div>
          <div class="m-field">
            <label class="m-label">环境描述</label>
            <textarea class="m-textarea" rows="2" v-model="draft.environment" placeholder="建筑、地面、背景物件等环境细节" />
          </div>
          <div class="m-field">
            <label class="m-label">光照描述</label>
            <textarea class="m-textarea" rows="2" v-model="draft.lighting" placeholder="如：暖黄顶灯、冷色月光从窗口斜射" />
          </div>
          <div class="m-field">
            <label class="m-label">氛围描述</label>
            <textarea class="m-textarea" rows="2" v-model="draft.atmosphere" placeholder="如：安静、压抑、烟火气" />
          </div>
        </div>

        <div class="m-card">
          <div class="m-subsection-title m-first-sub">场景图片</div>
          <div class="m-field">
            <label class="m-label">概念图（场景封面）</label>
            <div v-if="draft.conceptImage" class="m-upload-frame m-mb8">
              <img :src="resolveMediaUrl(draft.conceptImage)" class="m-img-thumb m-asset-preview" alt="场景概念图" />
              <button class="m-thumb-remove" aria-label="移除概念图" @click="draft.conceptImage = ''"><MobileIcon name="close" :size="13" /></button>
            </div>
            <label class="m-btn sm soft block">
              <MobileIcon name="camera" :size="14" />{{ draft.conceptImage ? '更换概念图' : '上传概念图' }}
              <input type="file" accept="image/*" style="display:none" :disabled="uploading" @change="pickSingle('conceptImage', $event)" />
            </label>
          </div>
          <div class="m-field">
            <label class="m-label">参考图（可多张，保持场景陈设一致）</label>
            <div v-if="(draft.referenceImages || []).length" class="m-ref-grid m-mb8">
              <div v-for="(img, i) in draft.referenceImages" :key="img + '_' + i" class="m-ref-item">
                <img :src="resolveMediaUrl(img)" alt="场景参考图" />
                <button class="m-thumb-remove" aria-label="移除参考图" @click="draft.referenceImages.splice(i, 1)"><MobileIcon name="close" :size="13" /></button>
              </div>
            </div>
            <label class="m-btn sm soft block">
              <MobileIcon name="image" :size="14" />添加参考图（可多选）
              <input type="file" accept="image/*" multiple style="display:none" :disabled="uploading" @change="pickMultiple('referenceImages', $event)" />
            </label>
          </div>
        </div>
      </template>

      <!-- 道具 -->
      <template v-else>
        <div class="m-card">
          <div class="m-subsection-title m-first-sub">道具设定</div>
          <div class="m-field">
            <label class="m-label">道具名称</label>
            <input class="m-input" v-model="draft.name" maxlength="60" placeholder="例如：旧怀表" />
          </div>
          <div class="m-field">
            <label class="m-label">道具类型</label>
            <input class="m-input" v-model="draft.category" placeholder="如：武器 / 家具 / 食物 / 交通工具" />
          </div>
          <div class="m-field">
            <label class="m-label">道具描述</label>
            <textarea class="m-textarea" rows="2" v-model="draft.description" placeholder="用途、来历、剧情意义" />
          </div>
          <div class="m-field">
            <label class="m-label">外观细节</label>
            <textarea class="m-textarea" rows="2" v-model="draft.appearance" placeholder="材质、颜色、磨损痕迹等" />
          </div>
        </div>

        <div class="m-card">
          <div class="m-subsection-title m-first-sub">道具图片</div>
          <div class="m-field">
            <label class="m-label">参考图（可多张，保持道具细节一致）</label>
            <div v-if="(draft.referenceImages || []).length" class="m-ref-grid m-mb8">
              <div v-for="(img, i) in draft.referenceImages" :key="img + '_' + i" class="m-ref-item">
                <img :src="resolveMediaUrl(img)" alt="道具参考图" />
                <button class="m-thumb-remove" aria-label="移除参考图" @click="draft.referenceImages.splice(i, 1)"><MobileIcon name="close" :size="13" /></button>
              </div>
            </div>
            <label class="m-btn sm soft block">
              <MobileIcon name="camera" :size="14" />添加参考图（可多选）
              <input type="file" accept="image/*" multiple style="display:none" :disabled="uploading" @change="pickMultiple('referenceImages', $event)" />
            </label>
          </div>
        </div>
      </template>

      <div class="m-card">
        <div class="m-subsection-title m-first-sub">标签</div>
        <div class="m-field">
          <label class="m-label">标签（用逗号分隔）</label>
          <input class="m-input" v-model="draft.tagsText" placeholder="如：主角,现代,冷色调" />
        </div>
        <div class="m-hint">设定会随每个镜头带入提示词，并在手机与电脑之间同步。</div>
      </div>
    </div>

    <div class="m-modal-foot">
      <button class="m-btn grow" @click="requestClose" :disabled="saving">取消</button>
      <button class="m-btn primary grow" @click="submit" :disabled="saving || uploading">
        <MobileIcon name="save" :size="15" />{{ saving ? '保存中...' : '保存' }}
      </button>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, onUnmounted, reactive, ref } from 'vue'
import { resolveMediaUrl } from '../api/http'
import { uploadMediaFile } from '../lib/mobile-sync'
import { useAssetLibraryStore } from '../stores/assetLibrary'
import MobileIcon from './MobileIcon.vue'
import { mobileAlert, mobileConfirm } from './useMobileDialog'

type AssetType = 'character' | 'scene' | 'prop'

const props = defineProps<{
  type: AssetType
  item?: any | null
}>()

const emit = defineEmits<{
  (e: 'close'): void
  (e: 'save', payload: Record<string, any>): void
}>()

const library = useAssetLibraryStore()

const timeOptions = ['白天', '早晨', '上午', '中午', '下午', '傍晚', '夜晚', '深夜']
const weatherOptions = ['晴', '晴天', '多云', '阴天', '雨天', '雪天', '雾天', '风天']

const isNew = computed(() => !props.item?.id)
const title = computed(() => `${isNew.value ? '新建' : '编辑'}${props.type === 'character' ? '角色' : props.type === 'scene' ? '场景' : '道具'}`)
const subtitle = computed(() => props.type === 'character' ? '设定越完整，跨集越不容易变脸、串声' : props.type === 'scene' ? '场景卡会随镜头带入，保持跨集画面统一' : '道具细节会随镜头带入，避免前后不一致')

function initialDraft(): Record<string, any> {
  const base = props.item ? JSON.parse(JSON.stringify(props.item)) : {}
  const tags = Array.isArray(base.tags) ? base.tags : []
  const common = {
    ...base,
    name: base.name || '',
    description: base.description || '',
    tagsText: tags.join(', '),
  }
  if (props.type === 'character') {
    const rawGender = String(base.gender || '')
    const gender = rawGender === '男' ? 'male' : rawGender === '女' ? 'female' : (['male', 'female', 'other'].includes(rawGender) ? rawGender : 'other')
    return {
      ...common,
      nickname: base.nickname || '',
      gender,
      age: typeof base.age === 'number' ? base.age : 25,
      ageTouched: false,
      appearance: base.appearance || '',
      personality: base.personality || '',
      background: base.background || '',
      appearance_changes: base.appearance_changes || '',
      clothing_changes: base.clothing_changes || '',
      avatar: base.avatar || '',
      referenceImages: Array.isArray(base.referenceImages) ? base.referenceImages.filter(Boolean) : [],
      threeViewImage: base.threeViewImage || '',
      voiceId: base.voiceId || '',
      voiceName: base.voiceName || '',
      voiceType: base.voiceType || '',
    }
  }
  if (props.type === 'scene') {
    const timeOfDay = base.timeOfDay || '白天'
    const weather = base.weather || '晴'
    return {
      ...common,
      environment: base.environment || '',
      lighting: base.lighting || '',
      atmosphere: base.atmosphere || '',
      timeOfDay: timeOptions.includes(timeOfDay) ? timeOfDay : '白天',
      weather: weatherOptions.includes(weather) ? weather : '晴',
      locationType: base.locationType || '',
      conceptImage: base.conceptImage || '',
      referenceImages: Array.isArray(base.referenceImages) ? base.referenceImages.filter(Boolean) : [],
    }
  }
  const propType = base.propType || base.category || ''
  return {
    ...common,
    category: propType,
    propType,
    appearance: base.appearance || '',
    referenceImages: Array.isArray(base.referenceImages) ? base.referenceImages.filter(Boolean) : [],
  }
}

const draft = reactive<Record<string, any>>(initialDraft())
const initialSnapshot = ref(JSON.stringify(draft))
const isDirty = computed(() => JSON.stringify(draft) !== initialSnapshot.value)
const saving = ref(false)

onMounted(() => document.documentElement.classList.add('m-modal-open'))
onUnmounted(() => {
  try { uploadAbort?.abort() } catch { /* ignore */ }
  document.documentElement.classList.remove('m-modal-open')
})

const voiceOptions = computed(() => {
  const list = (library.voices || []).filter((v: any) => v && v.voiceId)
  if (draft.voiceId && !list.some((v: any) => v.voiceId === draft.voiceId)) {
    return [{ id: `current_${draft.voiceId}`, voiceId: draft.voiceId, name: draft.voiceName || draft.voiceId, description: '' }, ...list]
  }
  return list
})

function onPickVoice(voiceId: string) {
  draft.voiceId = voiceId
  const hit = (library.voices || []).find((v: any) => v.voiceId === voiceId)
  draft.voiceName = hit?.name || ''
}

// ---------- 图片上传 ----------
const uploading = ref(false)
const uploadPercent = ref(0)
const uploadDone = ref(0)
const uploadTotal = ref(0)
const uploadText = ref('')
const cancelling = ref(false)
let uploadAbort: AbortController | null = null

const uploadStatusText = computed(() => {
  if (!uploading.value) return ''
  const multi = uploadTotal.value > 1
  return `${multi ? `正在上传第 ${Math.min(uploadDone.value + 1, uploadTotal.value)}/${uploadTotal.value} 张 · ` : ''}${uploadText.value} ${uploadPercent.value}%`
})

function cancelUpload() {
  if (!uploading.value) return
  cancelling.value = true
  try { uploadAbort?.abort() } catch { /* ignore */ }
}

async function uploadFiles(files: File[], folder: string, onUploaded: (url: string) => void) {
  if (!files.length || uploading.value) return
  uploading.value = true
  cancelling.value = false
  uploadTotal.value = files.length
  uploadDone.value = 0
  uploadPercent.value = 0
  uploadText.value = folder
  uploadAbort = new AbortController()
  let uploaded = 0
  try {
    for (const file of files) {
      uploadPercent.value = 0
      const res = await uploadMediaFile(file, {
        signal: uploadAbort.signal,
        onProgress: (p: number) => { uploadPercent.value = p },
      })
      onUploaded(res.url)
      uploaded++
      uploadDone.value = uploaded
    }
  } catch (e: any) {
    if (e?.message !== '已取消上传') await mobileAlert(e?.message || '上传失败', { title: '上传失败' })
  } finally {
    uploading.value = false
    uploadPercent.value = 0
    uploadTotal.value = 0
    uploadDone.value = 0
    cancelling.value = false
    uploadAbort = null
  }
}

async function pickSingle(field: string, ev: Event) {
  const input = ev.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file) return
  await uploadFiles([file], field === 'avatar' ? '头像' : field === 'threeViewImage' ? '五视图' : '场景概念图', (url) => { draft[field] = url })
}

async function pickMultiple(field: string, ev: Event) {
  const input = ev.target as HTMLInputElement
  const files = Array.from(input.files || [])
  input.value = ''
  if (!files.length) return
  await uploadFiles(files, '参考图', (url) => {
    if (!Array.isArray(draft[field])) draft[field] = []
    draft[field] = [...draft[field], url]
  })
}

async function requestClose() {
  if (saving.value) return
  if (uploading.value) {
    const ok = await mobileConfirm('图片还在上传，确定取消并放弃本次修改？', { title: '放弃修改', confirmText: '放弃', danger: true })
    if (!ok) return
    cancelUpload()
  } else if (isDirty.value) {
    const ok = await mobileConfirm('有未保存的修改，确定放弃？', { title: '放弃修改', confirmText: '放弃', danger: true })
    if (!ok) return
  }
  emit('close')
}

function splitTags(text: string): string[] {
  return Array.from(new Set(String(text || '').split(/[,，、\n]/).map((t) => t.trim()).filter(Boolean)))
}

async function submit() {
  if (saving.value || uploading.value) return
  const name = String(draft.name || '').trim()
  if (!name) {
    await mobileAlert(props.type === 'character' ? '请填写角色名称' : props.type === 'scene' ? '请填写场景名称' : '请填写道具名称', { title: '还差一步' })
    return
  }
  saving.value = true
  try {
    const tags = splitTags(draft.tagsText)
    let payload: Record<string, any> = {}
    if (props.type === 'character') {
      const age = Number(draft.age)
      payload = {
        name,
        nickname: String(draft.nickname || '').trim(),
        gender: draft.gender || 'other',
        age: Number.isFinite(age) && age >= 0 ? Math.min(150, Math.round(age)) : 25,
        description: String(draft.description || '').trim(),
        appearance: String(draft.appearance || '').trim(),
        personality: String(draft.personality || '').trim(),
        background: String(draft.background || '').trim(),
        appearance_changes: String(draft.appearance_changes || '').trim(),
        clothing_changes: String(draft.clothing_changes || '').trim(),
        avatar: draft.avatar || '',
        referenceImages: Array.isArray(draft.referenceImages) ? draft.referenceImages : [],
        threeViewImage: draft.threeViewImage || '',
        voiceId: draft.voiceId || '',
        voiceName: draft.voiceName || '',
        voiceType: String(draft.voiceType || '').trim(),
        tags,
      }
    } else if (props.type === 'scene') {
      const environment = String(draft.environment || '').trim()
      const lighting = String(draft.lighting || '').trim()
      const atmosphere = String(draft.atmosphere || '').trim()
      const description = String(draft.description || '').trim()
      payload = {
        name,
        description,
        environment,
        lighting,
        atmosphere,
        timeOfDay: draft.timeOfDay || '白天',
        weather: draft.weather || '晴',
        locationType: String(draft.locationType || '').trim(),
        conceptImage: draft.conceptImage || '',
        referenceImages: Array.isArray(draft.referenceImages) ? draft.referenceImages : [],
        tags,
      }
    } else {
      const category = String(draft.category || '').trim()
      payload = {
        name,
        description: String(draft.description || '').trim(),
        category: category || '通用',
        propType: category || '通用',
        appearance: String(draft.appearance || '').trim(),
        referenceImages: Array.isArray(draft.referenceImages) ? draft.referenceImages : [],
        tags,
      }
    }
    emit('save', payload)
  } finally {
    saving.value = false
  }
}
</script>

<style scoped>
.m-first-sub { margin-top: 0; padding-top: 0; border-top: none; }
.m-asset-preview { aspect-ratio: 4 / 3; }
</style>