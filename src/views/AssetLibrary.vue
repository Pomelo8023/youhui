<template>
  <div class="asset-library">
    <!-- 左侧分类 -->
    <aside class="sidebar">
      <div class="sidebar-header">
        <h3>素材库</h3>
      </div>
      <nav class="category-list">
        <button
          v-for="cat in categories"
          :key="cat.id"
          class="category-item"
          :class="{ active: activeCategory === cat.id }"
          @click="activeCategory = cat.id"
        >
          <span class="cat-icon" v-html="getIconSvg(cat.icon, 16)"></span>
          <span class="cat-name">{{ cat.name }}</span>
          <span class="cat-count">{{ getCount(cat.id) }}</span>
        </button>
      </nav>
    </aside>

    <!-- 主内容区 -->
    <main class="main-content">
      <!-- 工具栏 -->
      <div class="toolbar">
        <div class="search-box">
          <span class="search-icon" v-html="getIconSvg('search', 16)"></span>
          <input
            v-model="searchQuery"
            type="text"
            :placeholder="`搜索${currentCategoryName}...`"
            class="search-input"
          />
        </div>
        <div class="toolbar-actions">
          <button class="btn btn-primary" @click="handleAdd">
            <span v-html="getIconSvg('plus', 14)"></span>
            <span>新建{{ currentCategoryName }}</span>
          </button>
          <button class="btn btn-ai" @click="openAIGenerate" :disabled="!canAIGenerate">
            <span class="ai-badge" v-html="getIconSvg('robot', 12)"></span>
            <span>AI生成{{ currentCategoryName }}</span>
          </button>
          <button class="btn btn-secondary" @click="handleImport">
            <span v-html="getIconSvg('import', 14)"></span>
            <span>导入</span>
          </button>
          <button class="btn btn-secondary" @click="handleExport">
            <span v-html="getIconSvg('export', 14)"></span>
            <span>导出</span>
          </button>
        </div>
      </div>

      <!-- 内容区 -->
      <div class="content-area">
        <!-- 角色列表 -->
        <div v-if="activeCategory === 'characters'" class="grid-view">
          <div
            v-for="char in filteredCharacters"
            :key="char.id"
            class="card character-card"
            @click="handleSelect(char)"
          >
            <div class="card-avatar">
              <img v-if="char.avatar" :src="resolveMediaUrl(char.avatar)" :alt="char.name" />
              <span v-else v-html="getIconSvg('user', 32, '#8AAE3C')"></span>
            </div>
            <div class="card-info">
              <h4 class="card-title">{{ char.name }}</h4>
              <p class="card-desc">{{ char.gender === 'male' ? '男' : char.gender === 'female' ? '女' : '其他' }} · {{ char.age }}岁</p>
              <p class="card-desc truncate">{{ char.description || '暂无描述' }}</p>
            </div>
            <div class="card-actions">
              <button class="icon-btn" @click.stop="handleEdit(char)">
                <span v-html="getIconSvg('edit', 14)"></span>
              </button>
              <button class="icon-btn danger" @click.stop="handleDelete(char.id)">
                <span v-html="getIconSvg('trash', 14)"></span>
              </button>
            </div>
          </div>
        </div>

        <!-- 场景列表 -->
        <div v-else-if="activeCategory === 'scenes'" class="grid-view">
          <div
            v-for="scene in filteredScenes"
            :key="scene.id"
            class="card scene-card"
            @click="handleSelect(scene)"
          >
            <div class="card-cover">
              <img v-if="scene.conceptImage" :src="resolveMediaUrl(scene.conceptImage)" :alt="scene.name" />
              <span v-else v-html="getIconSvg('scene', 32, '#8AAE3C')"></span>
            </div>
            <div class="card-info">
              <h4 class="card-title">{{ scene.name }}</h4>
              <p class="card-desc">{{ scene.timeOfDay }} · {{ scene.weather }}</p>
              <p class="card-desc truncate">{{ scene.description || '暂无描述' }}</p>
            </div>
            <div class="card-actions">
              <button class="icon-btn" @click.stop="handleEdit(scene)">
                <span v-html="getIconSvg('edit', 14)"></span>
              </button>
              <button class="icon-btn danger" @click.stop="handleDelete(scene.id)">
                <span v-html="getIconSvg('trash', 14)"></span>
              </button>
            </div>
          </div>
        </div>

        <!-- 道具列表 -->
        <div v-else-if="activeCategory === 'props'" class="grid-view">
          <div
            v-for="prop in assetLibraryStore.props"
            :key="prop.id"
            class="card prop-card"
            @click="handleSelect(prop)"
          >
            <div class="card-icon">
              <span v-html="getIconSvg('package', 32, '#8AAE3C')"></span>
            </div>
            <div class="card-info">
              <h4 class="card-title">{{ prop.name }}</h4>
              <p class="card-desc">{{ prop.category }}</p>
              <p class="card-desc truncate">{{ prop.description || '暂无描述' }}</p>
            </div>
            <div class="card-actions">
              <button class="icon-btn" @click.stop="handleEdit(prop)">
                <span v-html="getIconSvg('edit', 14)"></span>
              </button>
              <button class="icon-btn danger" @click.stop="handleDelete(prop.id)">
                <span v-html="getIconSvg('trash', 14)"></span>
              </button>
            </div>
          </div>
        </div>

        <!-- 图片素材 -->
        <div v-else-if="activeCategory === 'images'" class="grid-view image-grid">
          <div
            v-for="asset in imageAssets"
            :key="asset.id"
            class="image-card"
          >
            <img :src="resolveMediaUrl(asset.url)" :alt="asset.name" class="image-thumb" />
            <div class="image-overlay">
              <p class="image-name">{{ asset.name }}</p>
              <div class="image-actions">
                <button class="icon-btn" @click="handleEdit(asset)">
                  <span v-html="getIconSvg('edit', 14)"></span>
                </button>
                <button class="icon-btn danger" @click="handleDelete(asset.id)">
                  <span v-html="getIconSvg('trash', 14)"></span>
                </button>
              </div>
            </div>
          </div>
        </div>

        <!-- 视频素材 -->
        <div v-else-if="activeCategory === 'videos'" class="grid-view video-grid">
          <div
            v-for="asset in videoAssets"
            :key="asset.id"
            class="video-card"
          >
            <video :src="resolveMediaUrl(asset.url)" class="video-thumb" controls></video>
            <div class="video-info">
              <p class="video-name">{{ asset.name }}</p>
              <p class="video-meta">{{ asset.duration }}s · {{ asset.resolution }}</p>
            </div>
          </div>
        </div>

        <!-- 音色库 -->
        <div v-else-if="activeCategory === 'voices'" class="grid-view">
          <div
            v-for="voice in filteredVoices"
            :key="voice.id"
            class="card voice-card"
          >
            <div class="voice-head">
              <span class="voice-avatar" v-html="getIconSvg('mic', 20, '#8AAE3C')"></span>
              <div class="voice-title">
                <h4 class="card-title">{{ voice.name }}</h4>
                <p class="card-desc">
                  {{ voice.gender === 'male' ? '男声' : voice.gender === 'female' ? '女声' : '中性' }}
                  · {{ presetNames[voice.voiceId] || voice.voiceId }}
                </p>
              </div>
              <button
                class="voice-play"
                :class="{ playing: previewingVoice === voice.id }"
                @click.stop="auditionByVoiceId(voice.voiceId, '我是' + voice.name + '，这就是我的声音。', voice.id)"
              >
                <span v-html="getIconSvg(previewingVoice === voice.id ? 'pause' : 'play', 14)"></span>
              </button>
            </div>
            <p class="voice-desc">{{ voice.description || '暂无音色描述' }}</p>
            <p v-if="voice.refAudioPath" class="voice-ref">参考音频已上传（克隆待接入）</p>
            <div class="card-actions">
              <button class="icon-btn" @click.stop="handleEdit(voice)">
                <span v-html="getIconSvg('edit', 14)"></span>
              </button>
              <button class="icon-btn danger" @click.stop="handleDelete(voice.id)">
                <span v-html="getIconSvg('trash', 14)"></span>
              </button>
            </div>
          </div>
        </div>

        <!-- 音频素材 -->
        <div v-else-if="activeCategory === 'audios'" class="list-view">
          <div
            v-for="audio in assetLibraryStore.audioAssets"
            :key="audio.id"
            class="audio-item"
          >
            <div class="audio-icon">
              <span v-html="getIconSvg('music', 20, '#8AAE3C')"></span>
            </div>
            <div class="audio-info">
              <p class="audio-name">{{ audio.name }}</p>
              <p class="audio-meta">{{ audio.category }} · {{ audio.duration }}s</p>
            </div>
            <audio :src="resolveMediaUrl(audio.url)" controls class="audio-player"></audio>
            <div class="audio-actions">
              <button class="icon-btn danger" @click="handleDelete(audio.id)">
                <span v-html="getIconSvg('trash', 14)"></span>
              </button>
            </div>
          </div>
        </div>

        <!-- 空状态 -->
        <div v-if="isEmpty" class="empty-state">
          <span class="empty-icon" v-html="getIconSvg('folder-open', 48, '#D8E0C8')"></span>
          <p class="empty-text">暂无{{ currentCategoryName }}</p>
          <button class="btn btn-primary" @click="handleAdd">
            <span v-html="getIconSvg('plus', 14)"></span>
            <span>新建{{ currentCategoryName }}</span>
          </button>
        </div>
      </div>
    </main>

    <!-- 音色编辑弹窗 -->
    <div v-if="showVoiceEditor" class="modal-overlay" @click.self="showVoiceEditor = false">
      <div class="modal">
        <div class="modal-header">
          <h3>{{ editingVoice ? '编辑音色' : '新建音色' }}</h3>
          <button class="modal-close" @click="showVoiceEditor = false">×</button>
        </div>
        <div class="modal-body">
          <div class="form-group">
            <label>音色名称</label>
            <input v-model="voiceForm.name" class="form-input" placeholder="例如：林晚-清冷女王音" />
          </div>
          <div class="form-group">
            <label>底嗓（用哪个声音说话）</label>
            <select v-model="voiceForm.voiceId" class="form-select">
              <option v-for="p in voicePresets" :key="p.id" :value="p.id">
                {{ p.name }}{{ p.available === false ? '（当前不可用）' : '' }}
              </option>
            </select>
          </div>
          <div class="form-group">
            <label>语气描述（给分析模型看，也给自己看）</label>
            <textarea
              v-model="voiceForm.description"
              class="form-textarea"
              placeholder="例如：语速偏慢，尾音下沉，生气时不吼只是更冷"
            ></textarea>
          </div>
          <div class="form-group">
            <label>克隆参考音频（本地 TTS 接入后启用，现在可先留空）</label>
            <input v-model="voiceForm.refAudioPath" class="form-input" placeholder="参考音频路径 / URL" />
          </div>
          <div class="voice-preview-row">
            <button
              class="btn btn-secondary"
              @click="auditionByVoiceId(voiceForm.voiceId, previewText(), 'form')"
            >
              <span v-html="getIconSvg(previewingVoice === 'form' ? 'pause' : 'play', 14)"></span>
              <span>{{ previewingVoice === 'form' ? '停止' : '试听这句' }}</span>
            </button>
            <span class="voice-preview-text">{{ previewText() }}</span>
          </div>
        </div>
        <div class="modal-footer">
          <button class="btn btn-secondary" @click="showVoiceEditor = false">取消</button>
          <button class="btn btn-primary" @click="saveVoice">保存</button>
        </div>
      </div>
    </div>

    <!-- 角色编辑弹窗 -->
    <AssetEditor
      :visible="showAssetEditor"
      :type="editingAssetType"
      :data="editingAsset"
      @close="showAssetEditor = false"
      @save="handleAssetSave"
    />
    <CharacterEditor
      v-model:visible="showCharacterEditor"
      :character="editingCharacter"
      @save="handleCharacterSave"
    />
  </div>

        <!-- AI生成弹窗 -->
        <div class="modal-overlay" v-if="showAIGenerate" @click.self="showAIGenerate = false">
          <div class="modal ai-generate-modal">
            <div class="modal-header">
              <h3>AI生成{{ currentCategoryName }}</h3>
              <button class="modal-close" @click="showAIGenerate = false">×</button>
            </div>
            <div class="modal-body">
              <div class="form-group">
                <label>名称</label>
                <input v-model="aiForm.name" type="text" class="form-input" :placeholder="'输入' + currentCategoryName + '名称'" />
              </div>
              <div class="form-group">
                <label>外观描述</label>
                <textarea v-model="aiForm.description" rows="3" class="form-textarea" :placeholder="'描述' + currentCategoryName + '的外观、特征、风格...'"></textarea>
              </div>
              <div class="form-group">
                <label>生成风格</label>
                <select v-model="aiForm.style" class="form-select">
                  <option value="cinematic">电影感写实</option>
                  <option value="anime">动漫风格</option>
                  <option value="realistic">超写实照片</option>
                  <option value="illustration">插画风格</option>
                  <option value="concept">概念艺术</option>
                </select>
              </div>
              <div class="form-group">
                <label>画面比例</label>
                <select v-model="aiForm.ratio" class="form-select">
                  <option value="1:1">方形 1:1</option>
                  <option value="3:4">竖版 3:4</option>
                  <option value="4:3">横版 4:3</option>
                  <option value="16:9">宽屏 16:9</option>
                  <option value="9:16">竖屏 9:16</option>
                </select>
              </div>
              <div v-if="aiGeneratedImage" class="ai-preview">
                <p class="preview-label">生成预览：</p>
                <img :src="resolveMediaUrl(aiGeneratedImage)" alt="AI生成预览" class="preview-image" />
              </div>
              <div class="ai-actions">
                <button class="btn btn-primary" @click="runAIGenerate" :disabled="aiGenerating">
                  {{ aiGenerating ? '生成中...' : '开始生成' }}
                </button>
                <button class="btn btn-secondary" @click="applyAIGenerated" :disabled="!aiGeneratedImage">
                  保存到素材库
                </button>
                <button class="btn btn-secondary" @click="showAIGenerate = false">关闭</button>
              </div>
              <p v-if="aiError" class="ai-error">{{ aiError }}</p>
            </div>
          </div>
        </div>
</template>

<script setup lang="ts">
import { toast } from '../lib/toast'
import { ref, computed, onMounted, onUnmounted } from 'vue'
import { API_BASE_URL, WS_BASE_URL, apiFetch } from '../lib/api-base'
import { resolveMediaUrl } from '../api/http'
import { useAssetLibraryStore } from '../stores/assetLibrary'
import { getIconSvg } from '../assets/icons'
import type { Character, Scene, Prop, Asset, VoiceAsset } from '../types'
import CharacterEditor from '../components/CharacterEditor.vue'
import AssetEditor from '../components/AssetEditor.vue'
import { tts } from '../api/tts'
import { missingPresetVoices } from '../lib/voiceLibrary'

const assetLibraryStore = useAssetLibraryStore()

const activeCategory = ref('characters')
const searchQuery = ref('')

// 角色编辑弹窗
const showCharacterEditor = ref(false)
const showAssetEditor = ref(false)
const editingAssetType = ref<'scene' | 'prop'>('scene')
const editingAsset = ref<any>(null)
const editingCharacter = ref<Character | null>(null)

// 音色库
const voicePresets = ref<{ id: string; name: string; gender?: string; description?: string; available?: boolean }[]>([])
const presetNames = computed<Record<string, string>>(() => {
  const map: Record<string, string> = {}
  for (const p of voicePresets.value) map[p.id] = p.name
  return map
})
const showVoiceEditor = ref(false)
const editingVoice = ref<VoiceAsset | null>(null)
const voiceForm = ref({
  name: '',
  voiceId: 'neutral_narrator',
  gender: 'neutral' as 'male' | 'female' | 'neutral',
  description: '',
  refAudioPath: '',
})
const previewingVoice = ref('')
let previewAudio: HTMLAudioElement | null = null

function openVoiceEditor(voice?: VoiceAsset) {
  editingVoice.value = voice || null
  voiceForm.value = voice
    ? {
        name: voice.name,
        voiceId: voice.voiceId,
        gender: voice.gender,
        description: voice.description,
        refAudioPath: voice.refAudioPath || '',
      }
    : { name: '', voiceId: voicePresets.value[0]?.id || 'neutral_narrator', gender: 'neutral', description: '', refAudioPath: '' }
  showVoiceEditor.value = true
}

function saveVoice() {
  const f = voiceForm.value
  if (!f.name.trim()) { toast.notify('给这个音色起个名字'); return }
  const preset = voicePresets.value.find((p) => p.id === f.voiceId)
  const patch = {
    name: f.name.trim(),
    voiceId: f.voiceId,
    gender: (preset?.gender as any) || f.gender,
    description: f.description,
    refAudioPath: f.refAudioPath,
  }
  if (editingVoice.value) {
    assetLibraryStore.updateVoice(editingVoice.value.id, patch)
  } else {
    assetLibraryStore.addVoice(patch)
  }
  showVoiceEditor.value = false
}

function previewText() {
  const v = editingVoice.value
  return `我是${voiceForm.value.name || v?.name || '这个角色的'}，这就是我的声音。`
}

async function auditionByVoiceId(voiceId: string, text: string, key: string) {
  if (previewingVoice.value === key) {
    previewAudio?.pause()
    previewAudio = null
    previewingVoice.value = ''
    return
  }
  previewingVoice.value = key
  try {
    const res = await tts.synth({ text, voice_id: voiceId })
    if (!res?.url) throw new Error('合成失败，检查后端 /tts 是否在运行')
    previewAudio?.pause()
    previewAudio = new Audio(resolveMediaUrl(res.url))
    previewAudio.onended = () => { previewingVoice.value = '' }
    await previewAudio.play()
  } catch (e: any) {
    toast.error('试听失败：' + e.message)
    previewingVoice.value = ''
  }
}

async function loadVoicePresets() {
  try {
    const res = await tts.voices()
    voicePresets.value = res.presets || []
    // 预设音色自动灌进库，用户「选」而不是「猜 id」
    const seeds = missingPresetVoices(voicePresets.value, assetLibraryStore.voices)
    for (const s of seeds) assetLibraryStore.addVoice(s)
  } catch (e) {
    console.warn('[素材库] 音色清单拉取失败', e)
  }
}

onMounted(loadVoicePresets)
onUnmounted(() => previewAudio?.pause())

// AI生成相关
const showAIGenerate = ref(false)
const aiGenerating = ref(false)
const aiGeneratedImage = ref('')
const aiError = ref('')
const aiForm = ref({
  name: '',
  description: '',
  style: 'cinematic',
  ratio: '1:1',
})

const canAIGenerate = computed(() => {
  return ['characters', 'scenes', 'props', 'images'].includes(activeCategory.value)
})

const stylePrompts: Record<string, string> = {
  cinematic: '电影感写实风格，专业布光，景深效果，高细节',
  anime: '动漫风格，赛璐璐上色，干净线条，明亮色彩',
  realistic: '超写实照片级，自然光影，真实材质，8K高清',
  illustration: '插画风格，手绘质感，温暖色调，艺术感',
  concept: '概念艺术，奇幻风格，丰富细节，电影级构图',
}

function openAIGenerate() {
  aiForm.value = { name: '', description: '', style: 'cinematic', ratio: '1:1' }
  aiGeneratedImage.value = ''
  aiError.value = ''
  showAIGenerate.value = true
}

async function runAIGenerate() {
  if (!aiForm.value.description.trim()) {
    aiError.value = '请输入外观描述'
    return
  }
  aiGenerating.value = true
  aiError.value = ''
  try {
    const styleDesc = stylePrompts[aiForm.value.style] || ''
    const categoryPrefix: Record<string, string> = {
      characters: '人物角色立绘，',
      scenes: '场景概念图，',
      props: '道具物品，',
      images: '',
    }
    const prefix = categoryPrefix[activeCategory.value] || ''
    const fullPrompt = prefix + aiForm.value.description + '，' + styleDesc

    const response = await apiFetch(`${API_BASE_URL}/agnes/image/generate`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        prompt: fullPrompt,
        size: '2K',
        ratio: aiForm.value.ratio,
      }),
    })
    const data = await response.json()
    if (data.success && data.data?.url) {
      aiGeneratedImage.value = data.data.url
    } else {
      aiError.value = data.detail || data.message || '生成失败，请重试'
    }
  } catch (e: any) {
    aiError.value = '生成失败：' + e.message
  } finally {
    aiGenerating.value = false
  }
}

function applyAIGenerated() {
  if (!aiGeneratedImage.value) return
  const name = aiForm.value.name.trim() || 'AI生成' + currentCategoryName.value
  const desc = aiForm.value.description.trim()

  if (activeCategory.value === 'characters') {
    assetLibraryStore.addCharacter({
      name,
      avatar: aiGeneratedImage.value,
      description: desc,
      gender: 'other',
      age: 25,
    })
  } else if (activeCategory.value === 'scenes') {
    assetLibraryStore.addScene({
      name,
      conceptImage: aiGeneratedImage.value,
      description: desc,
      timeOfDay: '白天',
      weather: '晴',
    })
  } else if (activeCategory.value === 'props') {
    assetLibraryStore.addProp({
      name,
      image: aiGeneratedImage.value,
      description: desc,
      category: '通用',
    })
  }
  showAIGenerate.value = false
}

const categories = [
  { id: 'characters', name: '角色', icon: 'user' },
  { id: 'scenes', name: '场景', icon: 'scene' },
  { id: 'voices', name: '音色', icon: 'mic' },
  { id: 'props', name: '道具', icon: 'package' },
  { id: 'images', name: '图片', icon: 'image' },
  { id: 'videos', name: '视频', icon: 'video' },
  { id: 'audios', name: '音频', icon: 'music' },
]

const currentCategoryName = computed(() => {
  const cat = categories.find(c => c.id === activeCategory.value)
  return cat ? cat.name : ''
})

const filteredCharacters = computed(() => {
  let list = assetLibraryStore.characters
  if (searchQuery.value) {
    const q = searchQuery.value.toLowerCase()
    list = list.filter((c: Character) =>
      c.name.toLowerCase().includes(q) || c.description.toLowerCase().includes(q)
    )
  }
  return list
})

const filteredScenes = computed(() => {
  let list = assetLibraryStore.scenes
  if (searchQuery.value) {
    const q = searchQuery.value.toLowerCase()
    list = list.filter((s: Scene) =>
      s.name.toLowerCase().includes(q) || s.description.toLowerCase().includes(q)
    )
  }
  return list
})

const filteredVoices = computed(() => assetLibraryStore.filteredVoices)
const imageAssets = computed(() => assetLibraryStore.assets.filter((a: Asset) => a.type === 'image'))
const videoAssets = computed(() => assetLibraryStore.assets.filter((a: Asset) => a.type === 'video'))

const isEmpty = computed(() => {
  switch (activeCategory.value) {
    case 'characters': return filteredCharacters.value.length === 0
    case 'scenes': return filteredScenes.value.length === 0
    case 'voices': return assetLibraryStore.voices.length === 0
    case 'props': return assetLibraryStore.props.length === 0
    case 'images': return imageAssets.value.length === 0
    case 'videos': return videoAssets.value.length === 0
    case 'audios': return assetLibraryStore.audioAssets.length === 0
    default: return true
  }
})

function getCount(category: string): number {
  switch (category) {
    case 'characters': return assetLibraryStore.characters.length
    case 'scenes': return assetLibraryStore.scenes.length
    case 'voices': return assetLibraryStore.voices.length
    case 'props': return assetLibraryStore.props.length
    case 'images': return imageAssets.value.length
    case 'videos': return videoAssets.value.length
    case 'audios': return assetLibraryStore.audioAssets.length
    default: return 0
  }
}



function handleAdd() {
  switch (activeCategory.value) {
    case 'characters':
      assetLibraryStore.addCharacter({ name: '新角色' })
      break
    case 'scenes':
      assetLibraryStore.addScene({ name: '新场景' })
      break
    case 'voices':
      openVoiceEditor()
      break
    case 'props':
      assetLibraryStore.addProp({ name: '新道具' })
      break
    default:
      toast.notify('请选择要添加的类型')
  }
}

function handleEdit(item: Character | Scene | Prop | Asset | VoiceAsset) {
  if (activeCategory.value === 'voices') {
    openVoiceEditor(item as VoiceAsset)
    return
  }
  // 检查是否是角色类型
  if ('gender' in item || 'age' in item || 'appearance' in item) {
    editingCharacter.value = item as Character
    showCharacterEditor.value = true
  } else if (activeCategory.value === 'characters') {
    editingCharacter.value = item as unknown as Character
    showCharacterEditor.value = true
  } else if (activeCategory.value === 'scenes') {
    editingAssetType.value = 'scene'
    editingAsset.value = item
    showAssetEditor.value = true
  } else if (activeCategory.value === 'props') {
    editingAssetType.value = 'prop'
    editingAsset.value = item
    showAssetEditor.value = true
  } else {
    toast.notify('图片/视频/音频素材不支持改名，可直接下载或删除')
  }
}

function handleCharacterSave(character: Character) {
  assetLibraryStore.updateCharacter(character.id, character)
  // console.log('角色已保存:', character.name)
}

function handleAssetSave(data: any) {
  if (editingAssetType.value === 'scene') {
    assetLibraryStore.updateScene(data.id, data)
    // console.log('场景已保存:', data.name)
  } else {
    assetLibraryStore.updateProp(data.id, data)
    // console.log('道具已保存:', data.name)
  }
  showAssetEditor.value = false
}

function handleDelete(id: string) {
  if (!confirm('确定要删除吗？')) return
  switch (activeCategory.value) {
    case 'characters':
      assetLibraryStore.removeCharacter(id)
      break
    case 'scenes':
      assetLibraryStore.removeScene(id)
      break
    case 'props':
      assetLibraryStore.removeProp(id)
      break
    case 'images':
    case 'videos':
      assetLibraryStore.removeAsset(id)
      break
    case 'audios':
      assetLibraryStore.removeAudioAsset(id)
      break
    case 'voices':
      assetLibraryStore.removeVoice(id)
      break
  }
}

function handleSelect(item: Character | Scene | Prop | Asset) {
  // console.log('选中:', item)
}

function handleImport() {
  const input = document.createElement('input')
  input.type = 'file'
  input.accept = '.json,application/json'
  input.onchange = () => {
    const file = input.files?.[0]
    if (!file) return
    const reader = new FileReader()
    reader.onload = () => {
      const ok = assetLibraryStore.importData(String(reader.result || ''))
      toast.notify(ok ? `已导入：${file.name}` : '导入失败：不是有效的素材库 JSON')
    }
    reader.onerror = () => toast.notify('读取文件失败')
    reader.readAsText(file)
  }
  input.click()
}

function handleExport() {
  const data = assetLibraryStore.exportData()
  const blob = new Blob([data], { type: 'application/json' })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = '素材库导出.json'
  a.click()
  URL.revokeObjectURL(url)
}

const showVideoPreview = ref(false)
const selectedVideo = ref<any>(null)

function formatDuration(seconds?: number): string {
  if (!seconds) return '0:00'
  const m = Math.floor(seconds / 60)
  const s = Math.floor(seconds % 60)
  return m + ':' + s.toString().padStart(2, '0')
}

function formatSize(bytes?: number): string {
  if (!bytes) return '0 B'
  if (bytes < 1024) return bytes + ' B'
  if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + ' KB'
  if (bytes < 1024 * 1024 * 1024) return (bytes / (1024 * 1024)).toFixed(1) + ' MB'
  return (bytes / (1024 * 1024 * 1024)).toFixed(2) + ' GB'
}

function playVideo(video: any) {
  selectedVideo.value = video
  showVideoPreview.value = true
}

function closeVideoPreview() {
  showVideoPreview.value = false
}


</script>

<style scoped>
.modal-overlay {
  position: fixed; inset: 0; background: rgba(20, 26, 14, 0.45);
  display: flex; align-items: center; justify-content: center; z-index: 200;
}
.modal {
  width: 460px; max-width: calc(100vw - 40px); max-height: 86vh; overflow: auto;
  background: #fff; border-radius: 12px; box-shadow: 0 12px 40px rgba(0,0,0,0.18);
}
.modal-header {
  display: flex; align-items: center; justify-content: space-between;
  padding: 16px 20px; border-bottom: 1px solid #EDF0E5;
}
.modal-header h3 { margin: 0; font-size: 15px; color: #2C3323; }
.modal-footer {
  display: flex; justify-content: flex-end; gap: 10px;
  padding: 14px 20px; border-top: 1px solid #EDF0E5;
}
.voice-card {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 14px;
  position: relative;
}
.voice-head { display: flex; align-items: center; gap: 10px; }
.voice-avatar {
  width: 38px; height: 38px; border-radius: 10px;
  display: flex; align-items: center; justify-content: center;
  background: #F5F8EE; flex-shrink: 0;
}
.voice-title { flex: 1; min-width: 0; }
.voice-title .card-title { margin: 0 0 2px; }
.voice-play {
  width: 30px; height: 30px; border-radius: 50%;
  border: 1px solid #D8E0C8; background: #fff; color: #6B7A52;
  display: flex; align-items: center; justify-content: center; cursor: pointer;
  flex-shrink: 0;
}
.voice-play:hover { background: #F5F8EE; border-color: #8AAE3C; color: #8AAE3C; }
.voice-play.playing { background: #8AAE3C; border-color: #8AAE3C; color: #fff; }
.voice-desc { font-size: 12px; color: #777; margin: 0; line-height: 1.5; }
.voice-ref { font-size: 11px; color: #8AAE3C; margin: 0; }
.voice-preview-row {
  display: flex; align-items: center; gap: 10px;
  padding: 10px; background: #F7F9F2; border-radius: 8px;
}
.voice-preview-text { font-size: 12px; color: #6B7A52; flex: 1; }
.btn-ai {
  display: flex;
  align-items: center;
  gap: 6px;
  background: linear-gradient(135deg, #8AAE3C, #6B8E23);
  color: #fff;
  border: none;
  border-radius: 8px;
  padding: 8px 14px;
  font-size: 13px;
  cursor: pointer;
  transition: all 0.2s;
}
.btn-ai:hover:not(:disabled) {
  transform: translateY(-1px);
  box-shadow: 0 4px 12px rgba(138, 174, 60, 0.35);
}
.btn-ai:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}
.ai-badge {
  background: rgba(255,255,255,0.25);
  padding: 1px 6px;
  border-radius: 4px;
  font-size: 11px;
  font-weight: 700;
}
.ai-generate-modal {
  max-width: 520px;
}
.ai-preview {
  margin: 12px 0;
  text-align: center;
}
.preview-label {
  font-size: 13px;
  color: #666;
  margin-bottom: 8px;
}
.preview-image {
  max-width: 100%;
  max-height: 300px;
  border-radius: 8px;
  border: 1px solid #e0e0e0;
}
.ai-actions {
  display: flex;
  gap: 8px;
  margin-top: 16px;
}
.ai-error {
  color: #C25E1A;
  font-size: 13px;
  margin-top: 8px;
}

/* 弹窗样式 */
.modal-overlay {
  position: fixed;
  top: 0;
  left: 0;
  width: 100%;
  height: 100%;
  background: rgba(0, 0, 0, 0.5);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 9999;
  backdrop-filter: blur(2px);
}

.modal {
  background: #fff;
  border-radius: 12px;
  box-shadow: 0 20px 60px rgba(0, 0, 0, 0.2);
  max-width: 520px;
  width: 90%;
  max-height: 85vh;
  overflow-y: auto;
  animation: modalFadeIn 0.2s ease;
}

@keyframes modalFadeIn {
  from { opacity: 0; transform: translateY(-20px) scale(0.95); }
  to { opacity: 1; transform: translateY(0) scale(1); }
}

.modal-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 16px 20px;
  border-bottom: 1px solid #f0f0f0;
}

.modal-header h3 {
  margin: 0;
  font-size: 16px;
  font-weight: 600;
  color: #333;
}

.modal-close {
  background: none;
  border: none;
  font-size: 24px;
  color: #999;
  cursor: pointer;
  line-height: 1;
  padding: 0 4px;
}

.modal-close:hover {
  color: #333;
}

.modal-body {
  padding: 20px;
}

.form-group {
  margin-bottom: 16px;
}

.form-group label {
  display: block;
  font-size: 13px;
  font-weight: 500;
  color: #555;
  margin-bottom: 6px;
}

.form-input,
.form-select,
.form-textarea {
  width: 100%;
  padding: 8px 12px;
  border: 1px solid #ddd;
  border-radius: 6px;
  font-size: 14px;
  box-sizing: border-box;
  transition: border-color 0.2s;
}

.form-input:focus,
.form-select:focus,
.form-textarea:focus {
  outline: none;
  border-color: #8AAE3C;
}

.form-textarea {
  resize: vertical;
  min-height: 80px;
  font-family: inherit;
}
.asset-library {
  display: flex;
  width: 100%;
  height: 100%;
  background: #F1F3EE;
}

.sidebar {
  width: 200px;
  background: var(--color-bg-card, #fff);
  border-right: 1px solid #D8E0C8;
  display: flex;
  flex-direction: column;
  flex-shrink: 0;
}

.sidebar-header {
  padding: 16px;
  border-bottom: 1px solid #EDF0E5;
}

.sidebar-header h3 {
  font-size: 15px;
  font-weight: 600;
  color: #2C3323;
  margin: 0;
}

.category-list {
  padding: 8px;
  display: flex;
  flex-direction: column;
  gap: 2px;
  overflow-y: auto;
}

.category-item {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 12px;
  border-radius: 8px;
  border: none;
  background: transparent;
  cursor: pointer;
  transition: all 0.2s;
  text-align: left;
}

.category-item:hover {
  background: #F5F8EE;
}

.category-item.active {
  background: #8AAE3C;
  color: #fff;
}

.cat-icon {
  display: flex;
  align-items: center;
}

.cat-name {
  flex: 1;
  font-size: 13px;
  font-weight: 500;
}

.cat-count {
  font-size: 11px;
  background: rgba(0,0,0,0.08);
  padding: 2px 8px;
  border-radius: 10px;
}

.category-item.active .cat-count {
  background: rgba(255,255,255,0.2);
}

.main-content {
  flex: 1;
  display: flex;
  flex-direction: column;
  overflow: hidden;
}

.toolbar {
  padding: 12px 20px;
  background: var(--color-bg-card, #fff);
  border-bottom: 1px solid #EDF0E5;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  flex-shrink: 0;
}

.search-box {
  position: relative;
  flex: 1;
  max-width: 400px;
}

.search-icon {
  position: absolute;
  left: 12px;
  top: 50%;
  transform: translateY(-50%);
  color: #9CA3AF;
  display: flex;
  align-items: center;
}

.search-input {
  width: 100%;
  padding: 8px 12px 8px 36px;
  border: 1px solid #D8E0C8;
  border-radius: 8px;
  font-size: 13px;
  outline: none;
  transition: all 0.2s;
}

.search-input:focus {
  border-color: #8AAE3C;
  box-shadow: 0 0 0 3px rgba(138, 174, 60, 0.15);
}

.toolbar-actions {
  display: flex;
  gap: 8px;
}

.btn {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 8px 14px;
  border-radius: 8px;
  font-size: 13px;
  font-weight: 500;
  cursor: pointer;
  transition: all 0.2s;
  border: none;
}

.btn-primary {
  background: #8AAE3C;
  color: #fff;
}

.btn-primary:hover {
  background: #6B8A2E;
}

.btn-secondary {
  background: #F5F8EE;
  color: #6B8A2E;
  border: 1px solid #D8E0C8;
}

.btn-secondary:hover {
  background: #EDF2E3;
}

.content-area {
  flex: 1;
  overflow-y: auto;
  padding: 20px;
}

.grid-view {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(240px, 1fr));
  gap: 16px;
}

.card {
  background: var(--color-bg-card, #fff);
  border-radius: 12px;
  border: 1px solid #EDF0E5;
  overflow: hidden;
  cursor: pointer;
  transition: all 0.2s;
  position: relative;
}

.card:hover {
  box-shadow: 0 4px 12px rgba(44, 51, 35, 0.1);
  transform: translateY(-2px);
}

.card-avatar, .card-cover, .card-icon {
  height: 120px;
  background: #F5F8EE;
  display: flex;
  align-items: center;
  justify-content: center;
}

.card-avatar img, .card-cover img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.card-info {
  padding: 12px;
}

.card-title {
  font-size: 14px;
  font-weight: 600;
  color: #2C3323;
  margin: 0 0 4px 0;
}

.card-desc {
  font-size: 12px;
  color: #6B7280;
  margin: 0 0 2px 0;
}

.truncate {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.card-actions {
  position: absolute;
  top: 8px;
  right: 8px;
  display: flex;
  gap: 4px;
  opacity: 0;
  transition: opacity 0.2s;
}

.card:hover .card-actions {
  opacity: 1;
}

.icon-btn {
  width: 28px;
  height: 28px;
  border-radius: 6px;
  background: rgba(255,255,255,0.9);
  border: 1px solid #D8E0C8;
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  color: #6B7280;
  transition: all 0.2s;
}

.icon-btn:hover {
  background: #F5F8EE;
  color: #6B8A2E;
}

.icon-btn.danger:hover {
  background: #FEF0E0;
  color: #C25E1A;
  border-color: #F5D5B8;
}

.image-grid {
  grid-template-columns: repeat(auto-fill, minmax(180px, 1fr));
}

.image-card {
  position: relative;
  border-radius: 8px;
  overflow: hidden;
  cursor: pointer;
  aspect-ratio: 1;
}

.image-thumb {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.image-overlay {
  position: absolute;
  bottom: 0;
  left: 0;
  right: 0;
  padding: 12px;
  background: linear-gradient(transparent, rgba(0,0,0,0.7));
  color: #fff;
  opacity: 0;
  transition: opacity 0.2s;
}

.image-card:hover .image-overlay {
  opacity: 1;
}

.image-name {
  font-size: 12px;
  margin: 0 0 8px 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.image-actions {
  display: flex;
  gap: 4px;
}

.video-grid {
  grid-template-columns: repeat(auto-fill, minmax(280px, 1fr));
}

.video-card {
  background: var(--color-bg-card, #fff);
  border-radius: 12px;
  border: 1px solid #EDF0E5;
  overflow: hidden;
}

.video-thumb {
  width: 100%;
  aspect-ratio: 16/9;
  object-fit: cover;
  background: #000;
}

.video-info {
  padding: 12px;
}

.video-name {
  font-size: 13px;
  font-weight: 500;
  margin: 0 0 4px 0;
}

.video-meta {
  font-size: 11px;
  color: #9CA3AF;
  margin: 0;
}

.list-view {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.audio-item {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 12px 16px;
  background: var(--color-bg-card, #fff);
  border-radius: 10px;
  border: 1px solid #EDF0E5;
}

.audio-icon {
  width: 40px;
  height: 40px;
  border-radius: 8px;
  background: #F5F8EE;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

.audio-info {
  flex: 1;
  min-width: 0;
}

.audio-name {
  font-size: 13px;
  font-weight: 500;
  margin: 0 0 2px 0;
}

.audio-meta {
  font-size: 11px;
  color: #9CA3AF;
  margin: 0;
}

.audio-player {
  height: 32px;
  flex-shrink: 0;
}

.audio-actions {
  display: flex;
  gap: 4px;
}

.empty-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  padding: 60px 20px;
  text-align: center;
}

.empty-icon {
  margin-bottom: 16px;
  display: flex;
}

.empty-text {
  font-size: 14px;
  color: var(--color-text-muted);
  margin: 0 0 16px 0;
}

/* ========== 手机（≤767px）：左侧分类变成顶部横排 ========== */
@media (max-width: 767px) {
  .asset-library {
    flex-direction: column;
    height: auto;
    min-height: 0;
  }

  .asset-library > .sidebar {
    width: 100%;
    flex-direction: row;
    border-right: none;
    border-bottom: 1px solid #D8E0C8;
    overflow-x: auto;
    overflow-y: hidden;
  }

  .asset-library .sidebar-header {
    display: none;
  }

  .asset-library .category-list {
    display: flex;
    flex-direction: row;
    align-items: center;
    gap: 8px;
    padding: 8px 10px;
    overflow-x: auto;
    flex: 1 1 auto;
  }

  .asset-library .category-item {
    flex: 0 0 auto;
    min-height: 40px;
    white-space: nowrap;
  }

  .asset-library .main-content {
    width: 100%;
    min-width: 0;
    overflow: visible;
  }

  /* 素材网格：手机上两列就够，三列会挤成一条竖线 */
  .asset-library .asset-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr)) !important;
  }

  /* 工具栏：搜索框占一行，按钮换行，别把「导出」挤到屏幕外 */
  .asset-library .toolbar {
    flex-wrap: wrap;
    gap: 8px;
    padding: 8px 10px;
  }
  .asset-library .search-box {
    flex: 1 1 100%;
    min-width: 0;
  }
  .asset-library .toolbar-actions {
    flex-wrap: wrap;
    width: 100%;
  }
}
</style>
