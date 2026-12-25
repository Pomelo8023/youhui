<template>
  <div class="m-modal" v-if="shot">
    <div class="m-modal-head">
      <button class="m-btn sm ghost m-back-btn" @click="requestClose" aria-label="返回"><MobileIcon name="arrow-left" :size="19" /></button>
      <div class="m-grow">
        <div class="m-modal-title">镜头 {{ props.index + 1 }} · 工作台</div>
        <div class="m-hint">第 {{ shot.episode || 1 }} 集 · {{ statusText(shot.status) }}</div>
      </div>
      <span class="m-badge" :class="statusClass(shot.status)">{{ Math.round(shot.progress || 0) }}%</span>
    </div>

    <div class="m-modal-body">
      <div class="m-card m-preview-card" v-if="previewUrl">
        <video v-if="isVideo" :src="previewUrl" class="m-video" controls playsinline preload="metadata" />
        <img v-else :src="previewUrl" class="m-img-thumb" alt="镜头预览" />
        <div class="m-row m-mt10">
          <button class="m-btn sm soft" style="flex:1" @click="downloadPreview"><MobileIcon name="download" :size="14" />下载到手机</button>
          <button class="m-btn sm" style="flex:1" @click="generateNow"><MobileIcon name="refresh" :size="14" />重新生成此镜</button>
        </div>
      </div>

      <div class="m-card">
        <div class="m-card-head">
          <div class="m-h2" style="margin-bottom:0">镜头内容</div>
          <span class="m-hint" style="margin-top:3px">先把画面描述写清楚</span>
        </div>
        <div class="m-field">
          <label class="m-label">镜头标题</label>
          <input class="m-input" v-model="form.title" placeholder="例如：雨夜巷口对峙" />
        </div>
        <div class="m-field">
          <label class="m-label">画面描述 / 提示词</label>
          <textarea class="m-textarea" rows="4" v-model="form.prompt" placeholder="描述画面内容、人物动作、环境光影..." />
        </div>
      </div>

      <div class="m-card">
        <div class="m-card-head">
          <div class="m-h2" style="margin-bottom:0">场景 · 角色 · 道具</div>
          <span class="m-count-tag">自动带入画面</span>
        </div>
        <div class="m-hint" style="margin-bottom:10px">绑定后生成时自动带入设定与参考图，不用再手写外貌。</div>

        <div class="m-field">
          <label class="m-label">场景</label>
          <div class="m-row" style="gap:6px;align-items:stretch">
            <select class="m-select m-grow" v-model="form.sceneId" @change="onSceneSelect">
              <option value="">不绑定场景库</option>
              <option v-for="s in allScenes" :key="s.id" :value="s.id">{{ s.name }}</option>
            </select>
            <button class="m-btn sm soft" type="button" style="flex:none" @click="quickAddScene"><MobileIcon name="plus" :size="14" />新建场景</button>
          </div>
          <input class="m-input m-mt8" v-model="form.scene" placeholder="或手动填写场景名称" />
          <div v-if="boundScene" class="m-hint" style="margin-top:6px">
            已绑定：{{ boundScene.name }}{{ boundScene.timeOfDay ? ' · ' + boundScene.timeOfDay : '' }}{{ boundScene.weather ? ' · ' + boundScene.weather : '' }}
          </div>
        </div>

        <div class="m-field">
          <div class="m-row m-between">
            <label class="m-label" style="margin-bottom:0">出场角色</label>
            <button class="m-link-btn" type="button" @click="quickAddCharacter"><MobileIcon name="plus" :size="13" />新建角色</button>
          </div>
          <div v-if="allCharacters.length" class="m-chip-wrap">
            <button v-for="c in allCharacters" :key="c.id" class="m-chip" :class="{ active: form.characterIds?.includes(c.id) }" @click="toggleCharacter(c.id)">{{ c.name }}</button>
          </div>
          <div v-else class="m-hint" style="margin-top:6px">还没有角色，点右上角「新建角色」快速添加，设定会自动带入镜头。</div>
          <div v-if="selectedCharacters.length" class="m-hint" style="margin-top:6px">
            已选：{{ selectedCharacters.map((c: any) => c.name).join('、') }}（生成时会带入外貌、性格与参考图）
          </div>
        </div>

        <div class="m-field">
          <div class="m-row m-between">
            <label class="m-label" style="margin-bottom:0">出场道具</label>
            <button class="m-link-btn" type="button" @click="quickAddProp"><MobileIcon name="plus" :size="13" />新建道具</button>
          </div>
          <div v-if="allProps.length" class="m-chip-wrap">
            <button v-for="p in allProps" :key="p.id" class="m-chip" :class="{ active: form.propIds?.includes(p.id) }" @click="toggleProp(p.id)">{{ p.name }}</button>
          </div>
          <div v-else class="m-hint" style="margin-top:6px">还没有道具，点右上角「新建道具」快速添加，生成时会带入道具外观与参考图。</div>
          <div v-if="selectedProps.length" class="m-hint" style="margin-top:6px">
            已选：{{ selectedProps.map((p: any) => p.name).join('、') }}（生成时会带入道具外观与参考图）
          </div>
        </div>
      </div>

      <div class="m-card" v-if="showRefCard">
        <div class="m-card-head">
          <div class="m-h2" style="margin-bottom:0">参考图 / 首尾帧</div>
          <span class="m-count-tag">手机相册上传</span>
        </div>
        <div v-if="uploading" class="m-upload-status">
          <div class="m-upload-head">
            <span>{{ uploading === 'ref' ? '正在上传参考图' : uploading === 'first' ? '正在上传首帧' : '正在上传尾帧' }} {{ uploadPercent }}%</span>
            <button class="m-link-btn" @click="cancelUpload">取消上传</button>
          </div>
          <div class="m-progress"><i :style="{ width: uploadPercent + '%' }" /></div>
        </div>
        <div class="m-grid2">
          <div v-if="showFirstFrame">
            <label class="m-label">首帧图</label>
            <div v-if="form.firstFrame" class="m-upload-frame m-mb8">
              <img :src="resolveMediaUrl(form.firstFrame)" class="m-img-thumb" style="aspect-ratio:1/1" alt="首帧" />
              <button class="m-thumb-remove" aria-label="移除首帧" @click="form.firstFrame = ''"><MobileIcon name="close" :size="13" /></button>
            </div>
            <label class="m-btn sm soft block">
              <MobileIcon name="camera" :size="14" />{{ uploading === 'first' ? `上传中 ${uploadPercent}%` : '上传首帧' }}
              <input type="file" accept="image/*" style="display:none" :disabled="uploading !== ''" @change="pickImage($event, 'firstFrame', 'first')" />
            </label>
          </div>
          <div v-if="showLastFrame">
            <label class="m-label">尾帧图</label>
            <div v-if="form.lastFrame" class="m-upload-frame m-mb8">
              <img :src="resolveMediaUrl(form.lastFrame)" class="m-img-thumb" style="aspect-ratio:1/1" alt="尾帧" />
              <button class="m-thumb-remove" aria-label="移除尾帧" @click="form.lastFrame = ''"><MobileIcon name="close" :size="13" /></button>
            </div>
            <label class="m-btn sm soft block">
              <MobileIcon name="camera" :size="14" />{{ uploading === 'last' ? `上传中 ${uploadPercent}%` : '上传尾帧' }}
              <input type="file" accept="image/*" style="display:none" :disabled="uploading !== ''" @change="pickImage($event, 'lastFrame', 'last')" />
            </label>
          </div>
        </div>
        <div class="m-mt10" v-if="showRefImages">
          <label class="m-label">参考图（可多张）</label>
          <div class="m-ref-grid m-mb8" v-if="(form.refImages || []).length">
            <div v-for="(img, i) in form.refImages" :key="i" class="m-ref-item">
              <img :src="resolveMediaUrl(img)" alt="参考图" />
              <button class="m-thumb-remove" aria-label="移除参考图" @click="form.refImages.splice(i, 1)"><MobileIcon name="close" :size="13" /></button>
            </div>
          </div>
          <label class="m-btn sm soft block">
            <MobileIcon name="image" :size="14" />{{ uploading === 'ref' ? `上传中 ${uploadPercent}%` : '添加参考图' }}
            <input type="file" accept="image/*" multiple style="display:none" :disabled="uploading !== ''" @change="pickRefImages" />
          </label>
        </div>
      </div>

      <div class="m-card">
        <div class="m-card-head">
          <div class="m-h2" style="margin-bottom:0">生成参数</div>
          <span class="m-count-tag">按模型能力显示</span>
        </div>
        <div class="m-grid2">
          <div class="m-field">
            <label class="m-label">模型</label>
            <select class="m-select" v-model="selectedModel">
              <option v-for="m in modelOptions" :key="m.id" :value="m.id">{{ m.name || m.id }}</option>
            </select>
          </div>
          <div class="m-field" v-if="showDuration">
            <label class="m-label">时长（秒）</label>
            <input class="m-input" type="number" :min="durationRange.min" :max="durationRange.max" v-model.number="form.duration" />
          </div>
          <div class="m-field" v-if="showResolution">
            <label class="m-label">分辨率</label>
            <select class="m-select" v-model="form.resolution">
              <option v-for="opt in resolutionOptions" :key="opt" :value="opt">{{ opt }}</option>
            </select>
          </div>
          <div class="m-field" v-if="showSteps">
            <label class="m-label">步数</label>
            <input class="m-input" type="number" min="1" max="100" v-model.number="form.steps" />
          </div>
          <div class="m-field" v-if="showSeed">
            <label class="m-label">随机种子（-1 随机）</label>
            <input class="m-input" type="number" v-model.number="form.seed" />
          </div>
          <div class="m-field" v-for="p in extraSelectParams" :key="p.name">
            <label class="m-label">{{ p.label }}</label>
            <select class="m-select" v-model="form.modelParams[p.name]">
              <option value="">默认{{ p.default ? `（${p.default}）` : '' }}</option>
              <option v-for="opt in p.options" :key="String(opt)" :value="opt">{{ opt }}</option>
            </select>
          </div>
        </div>
        <div v-if="!extraSelectParams.some((p) => p.name === 'mode' || p.name === 'generation_mode')" class="m-hint" style="margin-top:8px">生成模式会根据首帧、尾帧和参考图自动判断，不需要手动选。</div>
        <div v-if="modelNote" class="m-model-note">{{ modelNote }}</div>
      </div>

      <div class="m-alert" v-if="shot.error"><MobileIcon name="alert" :size="16" /><span>上次错误：{{ shot.error }}</span></div>

      <details class="m-card m-fold m-editor-advanced">
        <summary>
          <span class="m-fold-ico"><MobileIcon name="sliders" :size="18" /></span>
          <span class="m-fold-text">
            <span class="m-fold-title">高级设置</span>
            <span class="m-fold-desc">负面提示词、镜头语言、声音与一致性</span>
          </span>
          <span class="m-fold-arrow"><MobileIcon name="chevron-down" :size="18" /></span>
        </summary>
        <div class="m-fold-body">
          <div class="m-field">
            <label class="m-label">负面提示词</label>
            <textarea class="m-textarea" rows="2" v-model="form.negativePrompt" placeholder="不想出现的元素，例如：模糊、畸形手指" />
          </div>

          <div class="m-subsection-title">镜头语言</div>
          <div class="m-grid2">
            <div class="m-field">
              <label class="m-label">景别</label>
              <select class="m-select" v-model="form.shotSize">
                <option v-for="v in shotSizes" :key="v" :value="v">{{ v }}</option>
              </select>
            </div>
            <div class="m-field">
              <label class="m-label">视角</label>
              <select class="m-select" v-model="form.cameraAngle">
                <option v-for="v in cameraAngles" :key="v" :value="v">{{ v }}</option>
              </select>
            </div>
            <div class="m-field">
              <label class="m-label">运镜</label>
              <select class="m-select" v-model="form.cameraMovement">
                <option v-for="v in cameraMovements" :key="v" :value="v">{{ v }}</option>
              </select>
            </div>
          </div>

          <div class="m-subsection-title">剧情内容</div>
          <div class="m-field">
            <label class="m-label">台词 / 旁白</label>
            <textarea class="m-textarea" rows="2" v-model="form.dialogue" />
          </div>
          <div class="m-field">
            <label class="m-label">人物动作</label>
            <textarea class="m-textarea" rows="2" v-model="form.action" />
          </div>

          <div class="m-subsection-title">声音设计</div>
          <div class="m-field">
            <label class="m-label">环境音</label>
            <input class="m-input" v-model="form.ambientSound" placeholder="雨声、风声、街道嘈杂..." />
          </div>
          <div class="m-grid2">
            <div class="m-field">
              <label class="m-label">特殊音效</label>
              <input class="m-input" v-model="form.sfx" />
            </div>
            <div class="m-field">
              <label class="m-label">拟音</label>
              <input class="m-input" v-model="form.foley" />
            </div>
            <div class="m-field">
              <label class="m-label">过渡音</label>
              <input class="m-input" v-model="form.transitionSound" />
            </div>
            <div class="m-field">
              <label class="m-label">BGM</label>
              <input class="m-input" v-model="form.bgm" />
            </div>
            <div class="m-field">
              <label class="m-label">主角声线</label>
              <input class="m-input" v-model="form.characterVoice" />
            </div>
            <div class="m-field">
              <label class="m-label">配角声线</label>
              <input class="m-input" v-model="form.supportingVoice" />
            </div>
          </div>
          <div class="m-field">
            <label class="m-label">旁白声线</label>
            <input class="m-input" v-model="form.narratorVoice" />
          </div>

          <div class="m-subsection-title">一致性与备注</div>
          <div class="m-field">
            <label class="m-label">一致性提示词</label>
            <textarea class="m-textarea" rows="2" v-model="form.consistencyPrompt" />
          </div>
          <div class="m-field">
            <label class="m-label">备注</label>
            <textarea class="m-textarea" rows="2" v-model="form.notes" />
          </div>
        </div>
      </details>
    </div>

    <div class="m-modal-foot">
      <button class="m-btn grow" @click="requestClose">取消</button>
      <button class="m-btn soft grow" @click="save(false)" :disabled="saving || uploading !== ''">仅保存</button>
      <button class="m-btn primary grow" @click="save(true)" :disabled="saving || uploading !== ''">保存并生成</button>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, onUnmounted, reactive, ref, watch } from 'vue'
import { useShortDramaStore } from '../stores/shortDrama'
import { useAssetLibraryStore } from '../stores/assetLibrary'
import { useSettingsStore } from '../stores/settings'
import { apiFetch } from '../lib/api-base'
import { resolveMediaUrl } from '../api/http'
import { downloadMediaToDevice, uploadMediaFile } from '../lib/mobile-sync'
import { mediaKindFromUrl } from '../lib/media-url'
import MobileIcon from './MobileIcon.vue'
import { mobileAlert, mobileConfirm, mobilePrompt } from './useMobileDialog'

const props = defineProps<{ index: number }>()
const emit = defineEmits<{ (e: 'close'): void; (e: 'generate', index: number): void; (e: 'saved'): void }>()

const store = useShortDramaStore()
const library = useAssetLibraryStore()
const settingsStore = useSettingsStore()

const shot = computed(() => store.project.shots[props.index])
const form = reactive<any>({})
const initialSnapshot = ref('')
const uploading = ref('')
const uploadPercent = ref(0)
let uploadAbort: AbortController | null = null
const saving = ref(false)
const modelList = ref<any[]>([])

const shotSizes = ['未指定', '大远景', '远景', '全景', '中景', '近景', '特写', '大特写']
const cameraAngles = ['未指定', '平视', '俯视', '仰视', '侧面', '背面', '主观视角']
const cameraMovements = ['无', '推近', '拉远', '左摇', '右摇', '上摇', '下摇', '跟拍', '环绕', '手持']

const allCharacters = computed(() => library.characters || [])
const allScenes = computed(() => library.scenes || [])
const allProps = computed(() => library.props || [])
const boundScene = computed(() => allScenes.value.find((s: any) => s.id === form.sceneId) || null)
const selectedCharacters = computed(() => allCharacters.value.filter((c: any) => (form.characterIds || []).includes(c.id)))
const selectedProps = computed(() => allProps.value.filter((p: any) => (form.propIds || []).includes(p.id)))

function loadForm() {
  const s = shot.value
  if (!s) return
  Object.keys(form).forEach((k) => delete form[k])
  Object.assign(form, JSON.parse(JSON.stringify(s)))
  if (!Array.isArray(form.characterIds)) form.characterIds = []
  if (!Array.isArray(form.propIds)) form.propIds = []
  if (!Array.isArray(form.refImages)) form.refImages = []
  if (typeof form.sceneId !== 'string') form.sceneId = ''
  // 老镜头只存了场景名或场景 id，进入编辑器时尽量回填到场景库绑定
  if (!form.sceneId && form.scene) {
    const hit = allScenes.value.find((x: any) => x.id === form.scene || x.name === form.scene)
    if (hit) form.sceneId = hit.id
  }
  if (!form.modelParams || typeof form.modelParams !== 'object' || Array.isArray(form.modelParams)) form.modelParams = {}
  initialSnapshot.value = JSON.stringify(form)
}

watch(() => props.index, loadForm, { immediate: true })

const isDirty = computed(() => Boolean(initialSnapshot.value) && JSON.stringify(form) !== initialSnapshot.value)

function isVideoShotModel(m: any): boolean {
  const cap = m?.capability
  if (!cap) return true
  if (cap.output_type && cap.output_type !== 'video') return false
  const params = cap.params
  if (!params) return true
  const keys = Array.isArray(params) ? params.map((p: any) => p?.name) : Object.keys(params)
  // 镜头生成需要提示词；排除音乐/修图/图片类被误标成 video 的工具模型
  if (!keys.includes('prompt')) return false
  const id = String(m?.id || m?.name || '')
  if (/image|music|audio|tts|voice/i.test(id)) return false
  return true
}

const modelOptions = computed(() => {
  let source = modelList.value.filter((m) => m && (m.id || m.name))
  const videoOnly = source.filter(isVideoShotModel)
  if (videoOnly.length) source = videoOnly
  const list = source.map((m) => ({ id: String(m.id || m.name), name: String(m.name || m.id) }))
  if (!list.length) list.push({ id: 'minimax-h3-local', name: 'MiniMax H3 (本地)' })
  const current = form.modelId || (shot.value as any)?.modelId || settingsStore.settings.defaultModel
  if (current && !list.some((m) => m.id === String(current))) {
    list.unshift({ id: String(current), name: `${current}（当前配置）` })
  }
  return list
})

const selectedModel = computed({
  get() {
    return form.modelId || (shot.value as any)?.modelId || settingsStore.settings.defaultModel || 'minimax-h3-local'
  },
  set(v: string) {
    form.modelId = v
  },
})

const selectedModelMeta = computed(() =>
  modelList.value.find((m) => String(m.id || m.name) === String(selectedModel.value)),
)

function modelParam(name: string): any {
  const cap = selectedModelMeta.value?.capability
  const params = cap?.params
  if (!params) return undefined
  if (Array.isArray(params)) return params.find((p: any) => p?.name === name)
  return params[name]
}
function hasModelParam(name: string): boolean {
  const cap = selectedModelMeta.value?.capability
  if (!cap || !cap.params) return true
  return Boolean(modelParam(name))
}

const durationParam = computed(() => {
  const cap = selectedModelMeta.value?.capability
  const params = cap?.params
  if (!params) return { name: 'duration', min: 1, max: 30 }
  return modelParam('duration') || modelParam('seconds') || null
})
const durationParamName = computed(() => {
  const cap = selectedModelMeta.value?.capability
  if (cap?.params && modelParam('seconds') && !modelParam('duration')) return 'seconds'
  return 'duration'
})

const showResolution = computed(() => hasModelParam('resolution'))
const resolutionOptions = computed(() => {
  const p = modelParam('resolution')
  const fallback = ['480p', '720p', '768原生', '1080p', '2K']
  const opts = Array.isArray(p?.options) && p.options.length ? [...p.options] : fallback
  if (form.resolution && !opts.includes(form.resolution)) opts.unshift(form.resolution)
  return opts
})
const showSteps = computed(() => hasModelParam('steps'))
const showSeed = computed(() => hasModelParam('seed'))
const showDuration = computed(() => hasModelParam('duration') || hasModelParam('seconds'))
const durationRange = computed(() => {
  const p = durationParam.value
  return { min: Number(p?.min) > 0 ? Number(p.min) : 1, max: Number(p?.max) > 0 ? Number(p.max) : 30 }
})

const EXTRA_SKIP = new Set(['prompt', 'negative_prompt', 'resolution', 'duration', 'seconds', 'steps', 'seed', 'first_frame', 'last_frame', 'ref_images', 'ref_audios'])
const extraSelectParams = computed(() => {
  const params = selectedModelMeta.value?.capability?.params
  if (!params || Array.isArray(params)) return []
  return Object.values(params)
    .filter((p: any) => p && p.type === 'select' && Array.isArray(p.options) && p.options.length && !EXTRA_SKIP.has(String(p.name)))
    .map((p: any) => ({ name: String(p.name), label: String(p.label || p.name), options: p.options, default: p.default }))
})

const showFirstFrame = computed(() => {
  const cap = selectedModelMeta.value?.capability
  if (!cap || !cap.params) return true
  return Boolean(modelParam('first_frame') || modelParam('image_url'))
})
const showLastFrame = computed(() => hasModelParam('last_frame'))
const showRefImages = computed(() => hasModelParam('ref_images'))
const showRefCard = computed(() => showFirstFrame.value || showLastFrame.value || showRefImages.value)

const modelNote = computed(() => {
  const cap = selectedModelMeta.value?.capability
  if (!cap || !cap.params) return ''
  const hidden: string[] = []
  if (!hasModelParam('resolution') && !extraSelectParams.value.some((p) => ['size', 'ratio', 'aspect_ratio'].includes(p.name))) hidden.push('分辨率/画幅')
  if (!hasModelParam('steps')) hidden.push('采样步数')
  if (!showFirstFrame.value && !showLastFrame.value && !showRefImages.value) hidden.push('参考图')
  if (!hidden.length) return ''
  return `当前模型不开放这些参数，已自动隐藏：${hidden.join('、')}。`
})

const statusText = (s: string) => ({ idle: '待生成', waiting: '排队中', generating: '生成中', success: '已完成', error: '生成失败', cancelled: '已取消' } as any)[s || 'idle'] || s
const statusClass = (s: string) => s === 'success' ? 'ok' : s === 'error' ? 'err' : (s === 'generating' || s === 'waiting') ? 'run' : ''

const previewUrl = computed(() => {
  const s = shot.value
  if (!s) return ''
  return resolveMediaUrl(s.outputUrl || s.resultUrl || s.video_path || s.stillUrl || s.thumbnail || '')
})
const isVideo = computed(() => {
  const s = shot.value
  if (!s) return false
  const kind = mediaKindFromUrl(previewUrl.value || s.outputUrl || s.resultUrl || s.video_path || '')
  if (kind) return kind === 'video'
  return Boolean(s.video_path) || /\.(mp4|mov|webm|mkv|m4v|avi)$/i.test(String(s.outputPath || ''))
})

async function requestClose() {
  if (saving.value) return
  if (uploading.value) {
    const ok = await mobileConfirm('正在上传图片，确定取消上传并关闭吗？', {
      title: '取消上传',
      confirmText: '取消并关闭',
      cancelText: '继续上传',
      danger: true,
    })
    if (!ok) return
    uploadAbort?.abort()
  }
  if (isDirty.value) {
    const ok = await mobileConfirm('当前修改还没有保存，确定放弃吗？', {
      title: '放弃修改',
      confirmText: '放弃修改',
      cancelText: '继续编辑',
      danger: true,
    })
    if (!ok) return
  }
  emit('close')
}

function cancelUpload() {
  uploadAbort?.abort()
}

async function uploadOne(file: File): Promise<string> {
  uploadPercent.value = 0
  uploadAbort = new AbortController()
  try {
    const res = await uploadMediaFile(file, {
      signal: uploadAbort.signal,
      onProgress: (p) => { uploadPercent.value = p },
    })
    return res.url
  } finally {
    uploadAbort = null
  }
}

async function pickImage(ev: Event, field: string, tag: string) {
  const input = ev.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file) return
  uploading.value = tag
  try {
    form[field] = await uploadOne(file)
  } catch (e: any) {
    if (e?.message !== '已取消上传') await mobileAlert(e?.message || '上传失败', { title: '上传失败' })
  } finally {
    uploading.value = ''
    uploadPercent.value = 0
  }
}

async function pickRefImages(ev: Event) {
  const input = ev.target as HTMLInputElement
  const files = Array.from(input.files || [])
  input.value = ''
  if (!files.length) return
  uploading.value = 'ref'
  try {
    for (const f of files) {
      const url = await uploadOne(f)
      form.refImages = [...(form.refImages || []), url]
    }
  } catch (e: any) {
    if (e?.message !== '已取消上传') await mobileAlert(e?.message || '上传失败', { title: '上传失败' })
  } finally {
    uploading.value = ''
    uploadPercent.value = 0
  }
}

function toggleCharacter(id: string) {
  const list: string[] = form.characterIds || []
  form.characterIds = list.includes(id) ? list.filter((x) => x !== id) : [...list, id]
}

function toggleProp(id: string) {
  const list: string[] = form.propIds || []
  form.propIds = list.includes(id) ? list.filter((x) => x !== id) : [...list, id]
}

async function quickAddProp() {
  const input = await mobilePrompt('输入道具名称，创建后可在「素材」页补充外观、材质和参考图。', '', {
    title: '新建道具',
    placeholder: '道具名称，例如：旧怀表',
    confirmText: '创建并选中',
  })
  if (input === null) return
  const name = input.trim()
  if (!name) return
  const existing = allProps.value.find((p: any) => String(p.name || '').trim() === name)
  const target = existing || library.addProp({ name })
  if (!(form.propIds || []).includes(target.id)) {
    form.propIds = [...(form.propIds || []), target.id]
  }
}

function onSceneSelect() {
  const hit = allScenes.value.find((s: any) => s.id === form.sceneId)
  if (hit) form.scene = hit.name
}

async function quickAddCharacter() {
  const input = await mobilePrompt('输入角色名称，创建后可在「素材」页补充外貌、性格和参考图。', '', {
    title: '新建角色',
    placeholder: '角色名称',
    confirmText: '创建并选中',
  })
  if (input === null) return
  const name = input.trim()
  if (!name) return
  const existing = allCharacters.value.find((c: any) => String(c.name || '').trim() === name)
  const target = existing || library.addCharacter({ name })
  if (!(form.characterIds || []).includes(target.id)) {
    form.characterIds = [...(form.characterIds || []), target.id]
  }
}

async function quickAddScene() {
  const input = await mobilePrompt('输入场景名称，创建后可在「素材」页补充时间段、光照和概念图。', '', {
    title: '新建场景',
    placeholder: '场景名称',
    confirmText: '创建并绑定',
  })
  if (input === null) return
  const name = input.trim()
  if (!name) return
  const existing = allScenes.value.find((s: any) => String(s.name || '').trim() === name)
  const target = existing || library.addScene({ name })
  form.sceneId = target.id
  form.scene = target.name
}

function save(generate: boolean) {
  if (!shot.value || saving.value || uploading.value) return
  saving.value = true
  try {
    form.modelId = selectedModel.value
    // 切换模型后清掉当前模型不支持的隐藏参数，避免它们被带到下一次生成
    if (!showResolution.value) delete form.resolution
    if (!showSteps.value) delete form.steps
    if (!showFirstFrame.value) form.firstFrame = ''
    if (!showLastFrame.value) form.lastFrame = ''
    if (!showRefImages.value) form.refImages = []
    if (showDuration.value) {
      const min = durationRange.value.min
      const max = durationRange.value.max
      const defaultVal = Number(durationParam.value?.default)
      const d = Number(form.duration)
      form.duration = Number.isFinite(d) && d > 0
        ? Math.min(max, Math.max(min, Math.round(d)))
        : Math.min(max, Math.max(min, Number.isFinite(defaultVal) && defaultVal > 0 ? defaultVal : 5))
    }
    const cleanParams: Record<string, any> = {}
    for (const [k, v] of Object.entries(form.modelParams || {})) {
      if (v !== '' && v !== null && v !== undefined) cleanParams[k] = v
    }
    if (selectedModelMeta.value) {
      const allowed = new Set(extraSelectParams.value.map((p) => p.name))
      for (const k of Object.keys(cleanParams)) {
        if (k !== 'seconds' && !allowed.has(k)) delete cleanParams[k]
      }
    }
    if (showDuration.value && durationParamName.value === 'seconds') {
      cleanParams.seconds = form.duration
      delete cleanParams.duration
    } else {
      delete cleanParams.seconds
    }
    for (const p of extraSelectParams.value) {
      if (cleanParams[p.name] === '' || cleanParams[p.name] === undefined) delete cleanParams[p.name]
    }
    form.modelParams = cleanParams
    // 模式由素材自动判断，避免界面里出现不参与生成的死控件
    if (form.lastFrame && form.firstFrame) form.mode = 'FL2VA'
    else if (form.firstFrame) form.mode = 'I2VA'
    else if (form.lastFrame) form.mode = 'L2VA'
    else if ((form.refImages || []).length) form.mode = 'Ref2VA'
    else form.mode = 'T2VA'
    store.updateShot(props.index, JSON.parse(JSON.stringify(form)))
    store.save()
    initialSnapshot.value = JSON.stringify(form)
    emit('saved')
    if (generate) {
      emit('generate', props.index)
      emit('close')
    } else {
      emit('close')
    }
  } finally {
    saving.value = false
  }
}

function generateNow() {
  save(true)
}

async function downloadPreview() {
  const s = shot.value
  const url = s?.outputUrl || s?.resultUrl || s?.video_path || s?.stillUrl || ''
  if (!url) return
  await downloadMediaToDevice(url, `镜头_${props.index + 1}_${s.title || '素材'}`)
}

onMounted(async () => {
  document.documentElement.classList.add('m-modal-open')
  try {
    const res = await apiFetch('/models/list', { silent: true })
    const body: any = await res.json()
    const list = Array.isArray(body) ? body : body?.data || body?.models || []
    modelList.value = list.filter((m: any) => m && (m.id || m.name))
  } catch { /* ignore */ }
  if (!modelList.value.length) modelList.value = [{ id: 'minimax-h3-local', name: 'MiniMax H3 (本地)' }]
})

onUnmounted(() => {
  uploadAbort?.abort()
  document.documentElement.classList.remove('m-modal-open')
})
</script>