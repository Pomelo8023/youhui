<template>
  <div class="m-page">
    <div class="m-tab-seg" role="tablist" aria-label="素材分类">
      <button v-for="t in tabs" :key="t.key" :class="{ active: tab === t.key }" role="tab" :aria-selected="tab === t.key" @click="tab = t.key">
        <span>{{ t.label }}</span>
        <span class="m-tab-seg-count">{{ countOf(t.key) }}</span>
      </button>
    </div>

    <div v-if="uploadingId" class="m-upload-status" role="status" aria-live="polite">
      <div class="m-upload-head">
        <span>{{ uploadStatusText }}</span>
        <button class="m-btn sm danger" :disabled="cancelling" @click="cancelUpload">{{ cancelling ? '取消中…' : '取消上传' }}</button>
      </div>
      <div class="m-progress"><i :style="{ width: Math.max(0, Math.min(100, uploadingProgress)) + '%' }" /></div>
    </div>
    <div v-if="hasAnyInTab" class="m-search-box m-mb10">
      <MobileIcon name="search" :size="16" class="m-search-ico" />
      <input v-model.trim="query" class="m-input m-search-input" type="search" :placeholder="`搜索${currentTabLabel}`" enterkeyhint="search" />
      <button v-if="query" class="m-search-clear" aria-label="清空搜索" @click="query = ''"><MobileIcon name="close" :size="13" /></button>
    </div>
    <div v-if="query && hasAnyInTab && !currentFilteredCount" class="m-empty m-empty-card">
      <div class="m-empty-title">没有匹配的{{ currentTabLabel }}</div>
      <div class="m-empty-desc">换个关键词试试。</div>
    </div>

    <!-- 角色 -->
    <template v-if="tab === 'characters'">
      <button class="m-btn primary block m-add-btn" @click="openEditor('character')"><MobileIcon name="plus" :size="16" />新建角色</button>
      <div v-if="!library.characters.length" class="m-empty m-empty-card">
        <div class="m-empty-ico"><MobileIcon name="layers" :size="24" /></div>
        <div class="m-empty-title">还没有角色</div>
        <div class="m-empty-desc">新建角色，填写完整人设并上传参考图，电脑端同步可见。</div>
      </div>
      <article v-for="c in filteredCharacters" :key="c.id" class="m-card m-entity-card">
        <div class="m-entity-top" @click="openEditor('character', c)">
          <div class="m-avatar">
            <img v-if="c.avatar || c.referenceImages?.[0]" :src="resolveMediaUrl(c.avatar || c.referenceImages?.[0])" alt="角色头像" />
            <span v-else>{{ (c.name || '角').slice(0, 1) }}</span>
          </div>
          <div class="m-grow">
            <div class="m-entity-name-row">
              <span class="m-name-text">{{ c.name || '未命名角色' }}</span>
              <span v-if="c.nickname" class="m-name-sub">{{ c.nickname }}</span>
            </div>
            <div class="m-meta-line" style="margin-top:6px">
              <span>{{ genderLabel(c.gender) }}</span>
              <i class="m-dot" />
              <span>{{ c.age ?? '-' }} 岁</span>
              <template v-if="c.voiceName || c.voiceType">
                <i class="m-dot" />
                <span>{{ c.voiceName || c.voiceType }}</span>
              </template>
            </div>
            <div v-if="c.tags?.length" class="m-tag-row">
              <span v-for="t in c.tags.slice(0, 4)" :key="t" class="m-tag">{{ t }}</span>
            </div>
          </div>
          <MobileIcon name="chevron-right" :size="18" class="m-chevron" />
        </div>
        <div v-if="c.description || c.appearance" class="m-entity-desc">{{ c.description || c.appearance }}</div>
        <div v-if="characterExtraRefs(c).length" class="m-ref-strip">
          <img v-for="(img, i) in characterExtraRefs(c).slice(0, 4)" :key="i" :src="resolveMediaUrl(img)" alt="角色参考图" />
          <span v-if="characterExtraRefs(c).length > 4" class="m-ref-more">+{{ characterExtraRefs(c).length - 4 }}</span>
        </div>
        <div class="m-entity-actions">
          <button class="m-btn sm primary" @click="openEditor('character', c)"><MobileIcon name="edit" :size="14" />编辑设定</button>
          <button v-if="c.avatar || c.referenceImages?.[0]" class="m-btn sm" @click="downloadMedia(c.avatar || c.referenceImages?.[0], c.name)"><MobileIcon name="download" :size="14" />下载形象</button>
          <button class="m-btn sm danger" @click="removeCharacter(c)"><MobileIcon name="trash" :size="14" />删除</button>
        </div>
      </article>
    </template>

    <!-- 场景 -->
    <template v-if="tab === 'scenes'">
      <button class="m-btn primary block m-add-btn" @click="openEditor('scene')"><MobileIcon name="plus" :size="16" />新建场景</button>
      <div v-if="!library.scenes.length" class="m-empty m-empty-card">
        <div class="m-empty-ico"><MobileIcon name="image" :size="24" /></div>
        <div class="m-empty-title">还没有场景</div>
        <div class="m-empty-desc">新建场景，补充时间段、天气、光照与概念图，保持画风统一。</div>
      </div>
      <article v-for="s in filteredScenes" :key="s.id" class="m-card m-entity-card">
        <img v-if="s.conceptImage || s.referenceImages?.[0]" :src="resolveMediaUrl(s.conceptImage || s.referenceImages?.[0])" class="m-cover-media" alt="场景概念图" @click="openEditor('scene', s)" />
        <div class="m-entity-top m-mt10" @click="openEditor('scene', s)">
          <div class="m-grow">
            <div class="m-entity-name-row">
              <span class="m-name-text">{{ s.name || '未命名场景' }}</span>
              <span v-if="sceneLocation(s)" class="m-name-sub">{{ sceneLocation(s) }}</span>
            </div>
            <div class="m-meta-line" style="margin-top:6px">
              <span>{{ s.timeOfDay || '未设时间' }}</span>
              <i class="m-dot" />
              <span>{{ s.weather || '未设天气' }}</span>
            </div>
            <div v-if="s.tags?.length" class="m-tag-row">
              <span v-for="t in s.tags.slice(0, 4)" :key="t" class="m-tag">{{ t }}</span>
            </div>
          </div>
          <MobileIcon name="chevron-right" :size="18" class="m-chevron" />
        </div>
        <div v-if="s.description || s.environment || s.lighting" class="m-entity-desc">{{ s.description || s.environment || s.lighting }}</div>
        <div v-if="sceneRefs(s).length > 1" class="m-ref-strip">
          <img v-for="(img, i) in sceneRefs(s).slice(1, 5)" :key="i" :src="resolveMediaUrl(img)" alt="场景参考图" />
          <span v-if="sceneRefs(s).length > 5" class="m-ref-more">+{{ sceneRefs(s).length - 5 }}</span>
        </div>
        <div class="m-entity-actions">
          <button class="m-btn sm primary" @click="openEditor('scene', s)"><MobileIcon name="edit" :size="14" />编辑设定</button>
          <button v-if="s.conceptImage || s.referenceImages?.[0]" class="m-btn sm" @click="downloadMedia(s.conceptImage || s.referenceImages?.[0], s.name)"><MobileIcon name="download" :size="14" />下载场景图</button>
          <button class="m-btn sm danger" @click="removeScene(s)"><MobileIcon name="trash" :size="14" />删除</button>
        </div>
      </article>
    </template>

    <!-- 道具 -->
    <template v-if="tab === 'props'">
      <button class="m-btn primary block m-add-btn" @click="openEditor('prop')"><MobileIcon name="plus" :size="16" />新建道具</button>
      <div v-if="!library.props.length" class="m-empty m-empty-card">
        <div class="m-empty-ico"><MobileIcon name="package" :size="24" /></div>
        <div class="m-empty-title">还没有道具</div>
        <div class="m-empty-desc">新建关键道具并上传参考图，保持细节一致。</div>
      </div>
      <article v-for="p in filteredProps" :key="p.id" class="m-card m-entity-card">
        <img v-if="propRefs(p).length" :src="resolveMediaUrl(propRefs(p)[0])" class="m-cover-media" alt="道具参考图" @click="openEditor('prop', p)" />
        <div class="m-entity-top m-mt10" @click="openEditor('prop', p)">
          <div class="m-grow">
            <div class="m-entity-name-row">
              <span class="m-name-text">{{ p.name || '未命名道具' }}</span>
              <span v-if="propCategory(p)" class="m-name-sub">{{ propCategory(p) }}</span>
            </div>
            <div v-if="p.tags?.length" class="m-tag-row">
              <span v-for="t in p.tags.slice(0, 4)" :key="t" class="m-tag">{{ t }}</span>
            </div>
          </div>
          <MobileIcon name="chevron-right" :size="18" class="m-chevron" />
        </div>
        <div v-if="p.description || p.appearance" class="m-entity-desc">{{ p.description || p.appearance }}</div>
        <div v-if="propRefs(p).length > 1" class="m-ref-strip">
          <img v-for="(img, i) in propRefs(p).slice(1, 5)" :key="i" :src="resolveMediaUrl(img)" alt="道具参考图" />
          <span v-if="propRefs(p).length > 5" class="m-ref-more">+{{ propRefs(p).length - 5 }}</span>
        </div>
        <div class="m-entity-actions">
          <button class="m-btn sm primary" @click="openEditor('prop', p)"><MobileIcon name="edit" :size="14" />编辑设定</button>
          <button v-if="propRefs(p).length" class="m-btn sm" @click="downloadMedia(propRefs(p)[0], p.name)"><MobileIcon name="download" :size="14" />下载道具图</button>
          <button class="m-btn sm danger" @click="removeProp(p)"><MobileIcon name="trash" :size="14" />删除</button>
        </div>
      </article>
    </template>

    <!-- 图片/视频素材 -->
    <template v-if="tab === 'assets'">
      <label class="m-btn primary block m-add-btn">
        <MobileIcon name="upload" :size="16" />{{ uploadLabel('assets', '从手机上传图片 / 视频') }}
        <input type="file" accept="image/*,video/*" multiple style="display:none" :disabled="uploadingId === 'assets'" @change="uploadGenericAssets" />
      </label>
      <div v-if="!library.assets.length" class="m-empty m-empty-card">
        <div class="m-empty-ico"><MobileIcon name="upload" :size="24" /></div>
        <div class="m-empty-title">素材库还是空的</div>
        <div class="m-empty-desc">从相册上传图片或视频，电脑端同步可见。</div>
      </div>
      <article v-for="a in filteredAssets" :key="a.id" class="m-card m-media-card">
        <img v-if="a.type === 'image'" :src="resolveMediaUrl(a.thumbnail || a.url)" class="m-media-preview" alt="素材" />
        <video v-else-if="a.type === 'video'" :src="resolveMediaUrl(a.url)" class="m-media-preview" controls playsinline preload="metadata" />
        <div class="m-media-body">
          <div class="m-media-title-row">
            <div class="m-media-name">{{ a.name }}</div>
            <span class="m-badge">{{ a.type === 'video' ? '视频' : '图片' }}</span>
          </div>
          <div class="m-meta-line" style="margin-top:4px">
            <span>{{ a.category || '未分类' }}</span>
            <i class="m-dot" />
            <span>{{ formatSize(a.fileSize) }}</span>
          </div>
          <div class="m-media-actions">
            <button class="m-btn sm primary" @click="downloadMedia(a.url || a.thumbnail || '', a.name)"><MobileIcon name="download" :size="14" />保存到手机</button>
            <button class="m-btn sm danger" @click="library.removeAsset(a.id)"><MobileIcon name="trash" :size="14" />删除</button>
          </div>
        </div>
      </article>
    </template>

    <!-- 音频素材 -->
    <template v-if="tab === 'audio'">
      <label class="m-btn primary block m-add-btn">
        <MobileIcon name="upload" :size="16" />{{ uploadLabel('audio', '从手机上传音频') }}
        <input type="file" accept="audio/*" multiple style="display:none" :disabled="uploadingId === 'audio'" @change="uploadGenericAudio" />
      </label>
      <div v-if="!library.audioAssets.length" class="m-empty m-empty-card">
        <div class="m-empty-ico"><MobileIcon name="music" :size="24" /></div>
        <div class="m-empty-title">还没有音频素材</div>
        <div class="m-empty-desc">上传 BGM、配音或音效，创作时可直接选用。</div>
      </div>
      <article v-for="a in filteredAudio" :key="a.id" class="m-card">
        <div class="m-audio-head">
          <div class="m-audio-ico"><MobileIcon name="music" :size="18" /></div>
          <div class="m-grow">
            <div class="m-media-name">{{ a.name }}</div>
            <div class="m-meta-line" style="margin-top:2px"><span>{{ a.category || '音频' }}</span></div>
          </div>
        </div>
        <audio :src="resolveMediaUrl(a.url)" class="m-audio-player" controls preload="metadata" />
        <div class="m-media-actions">
          <button class="m-btn sm primary" @click="downloadMedia(a.url || '', a.name)"><MobileIcon name="download" :size="14" />保存到手机</button>
          <button class="m-btn sm danger" @click="library.removeAudioAsset(a.id)"><MobileIcon name="trash" :size="14" />删除</button>
        </div>
      </article>
    </template>

    <MobileAssetEditor v-if="editor" :key="editor.key" :type="editor.type" :item="editor.item" @close="editor = null" @save="handleEditorSave" />

    <div v-if="toastMsg" class="m-toast">{{ toastMsg }}</div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { useAssetLibraryStore } from '../stores/assetLibrary'
import { resolveMediaUrl } from '../api/http'
import { downloadMediaToDevice, onSync, uploadMediaFile } from '../lib/mobile-sync'
import { saveMobileAssetsSnapshot } from '../lib/mobile-project-sync'
import MobileIcon from './MobileIcon.vue'
import MobileAssetEditor from './MobileAssetEditor.vue'
import { mobileConfirm } from './useMobileDialog'

const library = useAssetLibraryStore()
type TabKey = 'characters' | 'scenes' | 'props' | 'assets' | 'audio'
const tabs: Array<{ key: TabKey; label: string }> = [
  { key: 'characters', label: '角色' },
  { key: 'scenes', label: '场景' },
  { key: 'props', label: '道具' },
  { key: 'assets', label: '图/视频' },
  { key: 'audio', label: '音频' },
]
const tab = ref<TabKey>('characters')
const query = ref('')
const uploadingId = ref('')
const uploadingProgress = ref(0)
const uploadingTotal = ref(0)
const uploadingDone = ref(0)
const cancelling = ref(false)
const toastMsg = ref('')
let toastTimer: any = null
let offSync: (() => void) | null = null
let uploadController: AbortController | null = null
type EditorType = 'character' | 'scene' | 'prop'
const editor = ref<{ key: number; type: EditorType; item: any | null } | null>(null)
let editorKey = 0

const TAB_LABELS: Record<TabKey, string> = {
  characters: '角色',
  scenes: '场景',
  props: '道具',
  assets: '图/视频',
  audio: '音频',
}
const currentTabLabel = computed(() => TAB_LABELS[tab.value])

function matchQuery(item: any): boolean {
  const q = query.value.toLowerCase()
  if (!q) return true
  return [item?.name, item?.nickname, item?.description, item?.category, item?.propType, item?.type, item?.locationType, item?.timeOfDay, item?.weather, ...(Array.isArray(item?.tags) ? item.tags : [])]
    .some((v) => String(v || '').toLowerCase().includes(q))
}

const filteredCharacters = computed(() => library.characters.filter(matchQuery))
const filteredScenes = computed(() => library.scenes.filter(matchQuery))
const filteredProps = computed(() => library.props.filter(matchQuery))
const filteredAssets = computed(() => library.assets.filter(matchQuery))
const filteredAudio = computed(() => library.audioAssets.filter(matchQuery))
const hasAnyInTab = computed(() => {
  if (tab.value === 'characters') return library.characters.length > 0
  if (tab.value === 'scenes') return library.scenes.length > 0
  if (tab.value === 'props') return library.props.length > 0
  if (tab.value === 'assets') return library.assets.length > 0
  return library.audioAssets.length > 0
})
const currentFilteredCount = computed(() => {
  if (tab.value === 'characters') return filteredCharacters.value.length
  if (tab.value === 'scenes') return filteredScenes.value.length
  if (tab.value === 'props') return filteredProps.value.length
  if (tab.value === 'assets') return filteredAssets.value.length
  return filteredAudio.value.length
})
const uploadStatusText = computed(() => {
  if (!uploadingId.value) return ''
  const multi = uploadingTotal.value > 1
  const prefix = multi ? `正在上传第 ${Math.min(uploadingDone.value + 1, uploadingTotal.value)}/${uploadingTotal.value} 个文件 · ` : '正在上传 · '
  return `${prefix}${Math.max(0, Math.min(100, uploadingProgress.value))}%`
})

function uploadLabel(id: string, fallback: string): string {
  if (uploadingId.value !== id) return fallback
  return `上传中 ${Math.max(0, Math.min(100, uploadingProgress.value))}%`
}

function cancelUpload() {
  if (!uploadController) return
  cancelling.value = true
  try { uploadController.abort() } catch { /* ignore */ }
}


function toast(msg: string) {
  toastMsg.value = msg
  if (toastTimer) clearTimeout(toastTimer)
  toastTimer = setTimeout(() => { toastMsg.value = '' }, 2400)
}

function countOf(key: TabKey): number {
  if (key === 'characters') return library.characters.length
  if (key === 'scenes') return library.scenes.length
  if (key === 'props') return library.props.length
  if (key === 'assets') return library.assets.length
  return library.audioAssets.length
}

function formatSize(bytes?: number): string {
  if (!bytes) return '未知大小'
  if (bytes < 1024 * 1024) return `${Math.max(1, Math.round(bytes / 1024))} KB`
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`
}

function genderLabel(g?: string): string {
  if (g === 'male') return '男'
  if (g === 'female') return '女'
  return '其他'
}

function sceneLocation(s: any): string {
  return String(s?.locationType || '')
}
function propCategory(p: any): string {
  return String(p?.category || p?.propType || '')
}

function uniqueUrls(list: Array<string | undefined | null>): string[] {
  return Array.from(new Set(list.map((x) => String(x || '').trim()).filter(Boolean)))
}

function characterRefs(c: any): string[] {
  return uniqueUrls([c.avatar, c.threeViewImage, ...(c.referenceImages || [])])
}
function characterExtraRefs(c: any): string[] {
  const cover = c.avatar || c.referenceImages?.[0] || ''
  return characterRefs(c).filter((u) => u !== cover)
}
function sceneRefs(s: any): string[] {
  return uniqueUrls([s.conceptImage, ...(s.referenceImages || [])])
}
function propRefs(p: any): string[] {
  return uniqueUrls([p.image, ...(p.referenceImages || [])])
}

function openEditor(type: EditorType, item: any = null) {
  editorKey += 1
  editor.value = { key: editorKey, type, item: item ? JSON.parse(JSON.stringify(item)) : null }
}

async function syncAssetsAfterChange(okMessage: string, failMessage = '已保存到素材库，但未同步到当前项目') {
  const synced = await saveMobileAssetsSnapshot()
  toast(synced ? okMessage : failMessage)
}

async function handleEditorSave(payload: Record<string, any>) {
  const current = editor.value
  if (!current) return
  const id = current.item?.id
  if (current.type === 'character') {
    if (id) library.updateCharacter(id, payload as any)
    else library.addCharacter(payload as any)
  } else if (current.type === 'scene') {
    if (id) library.updateScene(id, payload as any)
    else library.addScene(payload as any)
  } else if (id) {
    library.updateProp(id, payload as any)
  } else {
    library.addProp(payload as any)
  }
  editor.value = null
  await syncAssetsAfterChange('已保存，电脑端同步可见')
}

async function removeCharacter(c: any) {
  const ok = await mobileConfirm(`删除角色「${c.name}」？`, { title: '删除角色', confirmText: '删除', danger: true })
  if (!ok) return
  library.removeCharacter(c.id)
  await syncAssetsAfterChange('已删除角色', '已删除角色，但未同步到当前项目')
}
async function removeScene(s: any) {
  const ok = await mobileConfirm(`删除场景「${s.name}」？`, { title: '删除场景', confirmText: '删除', danger: true })
  if (!ok) return
  library.removeScene(s.id)
  await syncAssetsAfterChange('已删除场景', '已删除场景，但未同步到当前项目')
}
async function removeProp(p: any) {
  const ok = await mobileConfirm(`删除道具「${p.name}」？`, { title: '删除道具', confirmText: '删除', danger: true })
  if (!ok) return
  library.removeProp(p.id)
  await syncAssetsAfterChange('已删除道具', '已删除道具，但未同步到当前项目')
}
function startUpload(id: string, total: number) {
  uploadingId.value = id
  uploadingProgress.value = 0
  uploadingTotal.value = total
  uploadingDone.value = 0
  cancelling.value = false
  uploadController = new AbortController()
}
function uploadOptions() {
  return {
    onProgress: (p: number) => { uploadingProgress.value = p },
    signal: uploadController?.signal,
  }
}
function finishUpload() {
  uploadingId.value = ''
  uploadingProgress.value = 0
  uploadingTotal.value = 0
  uploadingDone.value = 0
  cancelling.value = false
  uploadController = null
}

async function uploadGenericAssets(ev: Event) {
  const input = ev.target as HTMLInputElement
  const files = Array.from(input.files || [])
  input.value = ''
  if (!files.length || uploadingId.value) return
  startUpload('assets', files.length)
  let ok = 0
  try {
    for (const file of files) {
      uploadingDone.value = ok
      uploadingProgress.value = 0
      const res = await uploadMediaFile(file, uploadOptions())
      const isVideo = file.type.startsWith('video/') || /\.(mp4|mov|webm|mkv)$/i.test(file.name)
      library.addAsset({
        name: res.name || file.name,
        type: isVideo ? 'video' : 'image',
        category: '手机上传',
        url: res.url,
        thumbnail: isVideo ? '' : res.url,
        description: '',
        tags: ['手机上传'],
        fileSize: res.size,
      })
      ok++
    }
    toast(`已上传 ${ok} 个素材，电脑端同步可见`)
  } catch (e: any) {
    toast(ok > 0 ? `已上传 ${ok} 个，第 ${ok + 1} 个失败：${e?.message || '上传失败'}` : (e?.message || '上传失败'))
  } finally { finishUpload() }
}

async function uploadGenericAudio(ev: Event) {
  const input = ev.target as HTMLInputElement
  const files = Array.from(input.files || [])
  input.value = ''
  if (!files.length || uploadingId.value) return
  startUpload('audio', files.length)
  let ok = 0
  try {
    for (const file of files) {
      uploadingDone.value = ok
      uploadingProgress.value = 0
      const res = await uploadMediaFile(file, uploadOptions())
      library.addAudioAsset({
        name: res.name || file.name,
        category: 'bgm',
        url: res.url,
        duration: 0,
        description: '',
        tags: ['手机上传'],
      })
      ok++
    }
    toast(`已上传 ${ok} 个音频`)
  } catch (e: any) {
    toast(ok > 0 ? `已上传 ${ok} 个，第 ${ok + 1} 个失败：${e?.message || '上传失败'}` : (e?.message || '上传失败'))
  } finally { finishUpload() }
}

async function downloadMedia(url: string, name: string) {
  if (!url) return
  const ok = await downloadMediaToDevice(url, name || '素材')
  if (!ok) toast('下载失败')
}

onMounted(() => {
  offSync = onSync('media_uploaded', () => { /* 其他设备上传的素材通过 KV 同步刷新 */ })
})
onUnmounted(() => {
  offSync?.()
  if (toastTimer) clearTimeout(toastTimer)
  try { uploadController?.abort() } catch { /* ignore */ }
})
</script>