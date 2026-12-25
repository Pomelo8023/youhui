<template>
  <div class="script-workspace">
    <!-- 工具栏 -->
    <div class="sw-toolbar">
      <div class="sw-toolbar-left">
        <button class="sw-btn" @click="emit('new-script')">
          <span v-html="getIcon('plus', 14)"></span> 新建
        </button>
        <button class="sw-btn" @click="triggerImport">
          <span v-html="getIcon('upload', 14)"></span> 导入
        </button>
        <button class="sw-btn" @click="emit('export-script')" :disabled="!script.trim()">
          <span v-html="getIcon('download', 14)"></span> 导出
        </button>
        <input ref="fileInput" type="file" accept=".txt,.md" class="sw-file" @change="handleFile" />
      </div>
      <div class="sw-toolbar-right">
        <span class="sw-stat">{{ script.length }} 字 · {{ sceneCount }} 场 · {{ detected.length }} 角色</span>
        <button class="sw-btn sw-btn--primary" @click="emit('auto-split')" :disabled="!canSplit || splitting">
          <span v-html="getIcon('zap', 14)"></span> {{ splitting ? '拆镜中…' : '智能拆镜' }}
        </button>
      </div>
    </div>

    <!-- 内容区 -->
    <div class="sw-content">
      <!-- 剧本编辑器 -->
      <section class="sw-editor">
        <header class="sw-editor-header">
          <span class="sw-editor-title">剧本</span>
          <span class="sw-editor-hint">一行一句台词，写成「角色：台词」；【场景】标记分场；@ 可插入角色</span>
        </header>

        <div class="sw-editor-body">
          <ScriptEditor
            ref="editorRef"
            :model-value="script"
            :characters="characters"
            :scenes="scenes"
            :voices="voices"
            :prop-assets="propAssets"
            :min-height="420"
            @update:model-value="v => emit('update:script', v)"
          />
        </div>

        <!-- 快捷插入资产 -->
        <footer class="sw-character-bar">
          <span class="sw-character-label">插入</span>
          <button
            v-for="char in characters.slice(0, 12)"
            :key="char.id"
            class="sw-character-chip"
            @click="insertAsset('char', char.id, char.name)"
          >
            {{ char.name }}
          </button>
          <button
            v-for="scene in scenes.slice(0, 6)"
            :key="scene.id"
            class="sw-character-chip is-scene"
            @click="insertAsset('scene', scene.id, scene.name)"
          >
            {{ scene.name }}
          </button>
          <button
            v-for="voice in voices.slice(0, 6)"
            :key="voice.id"
            class="sw-character-chip is-voice"
            @click="insertAsset('voice', voice.id, voice.name)"
          >
            {{ voice.name }}
          </button>
          <button
            v-for="prop in propAssets.slice(0, 6)"
            :key="prop.id"
            class="sw-character-chip is-prop"
            @click="insertAsset('prop', prop.id, prop.name)"
          >
            {{ prop.name }}
          </button>
          <span v-if="characters.length === 0 && scenes.length === 0 && voices.length === 0 && propAssets.length === 0" class="sw-character-empty">
            素材库还是空的
          </span>
        </footer>
      </section>

      <!-- 分镜预览 -->
      <section class="sw-preview">
        <header class="sw-preview-header">
          <span class="sw-preview-title">分镜预览</span>
          <span class="sw-preview-count">{{ shots.length }} 个镜头</span>
        </header>
        <div class="sw-shot-list">
          <div v-if="shots.length === 0" class="sw-empty">
            <span v-html="getIcon('film', 32, '#D8E0C8')"></span>
            <p>还没有分镜</p>
            <p class="sw-empty-hint">左边写好剧本，点「智能拆镜」自动切成镜头</p>
          </div>
          <article
            v-for="(shot, index) in shots"
            :key="shot.id"
            class="sw-shot-item"
            @click="emit('select-shot', shot)"
          >
            <span class="sw-shot-number">{{ index + 1 }}</span>
            <div class="sw-shot-info">
              <div class="sw-shot-top">
                <button
                  class="sw-shot-scene"
                  :class="{ 'is-linked': !!shot.sceneId }"
                  title="这个镜头引用的场景"
                  @click.stop="emit('open-assets', 'scene')"
                >
{{ shot.scene || '未标场景' }}
</button>
                <span class="sw-shot-duration">{{ shot.duration || 5 }}s</span>
              </div>
              <div v-if="shotCharacters(shot).length" class="sw-shot-refs">
                <button
                  v-for="ch in shotCharacters(shot)"
                  :key="ch.id"
                  class="sw-ref-chip"
                  :class="{ 'is-missing': !ch.name }"
                  title="引用的角色资产，点开素材库"
                  @click.stop="emit('open-assets', 'char')"
                >
@{{ ch.name || '已删除' }}
</button>
              </div>
              <p class="sw-shot-prompt">{{ shot.prompt || '暂无画面描述' }}</p>
              <p v-if="shot.dialogue" class="sw-shot-dialogue">「{{ shot.dialogue }}」</p>
              <div v-if="shot.dialogue" class="sw-shot-audio">
                <span
                  class="sw-voice-tag"
                  :class="{
                    'is-locked': !!shot.characterVoice,
                    'is-error': shot.voiceStatus === 'error',
                  }"
                  :title="shot.characterVoice || '还没锁音色'"
                >{{ voiceLabel(shot) }}</span>
                <button
                  class="sw-audio-btn"
                  :disabled="shot.voiceStatus === 'generating'"
                  :title="shot.voiceUrl ? '播放这条配音' : '先合成再播放'"
                  @click.stop="emit('audition-voice', shot)"
                >
                  <span v-html="getIcon(shot.voiceStatus === 'generating' ? 'refresh' : 'play', 12)"></span>
                  {{ shot.voiceUrl ? '试听' : '配音' }}
                </button>
                <button
                  class="sw-audio-btn"
                  :class="{ 'is-active': shot.useNativeAudio }"
                  :title="shot.useNativeAudio ? '这一镜的声音由 H3 视频自带，点一下改回 TTS' : '改由 H3 生成画面时自带声音'"
                  @click.stop="emit('toggle-native-audio', shot)"
                >
{{ shot.useNativeAudio ? '原生声' : 'TTS' }}
</button>
                <button
                  v-if="shot.voiceUrl"
                  class="sw-audio-btn"
                  :disabled="shot.voiceStatus === 'generating'"
                  title="改完音色后重新合成这一镜"
                  @click.stop="emit('redub-voice', shot)"
                >
                  重配
                </button>
              </div>
            </div>
          </article>
        </div>
      </section>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import ScriptEditor from './ScriptEditor.vue'
import { getIconSvg } from '../assets/icons'

interface AssetLite {
  id: string
  name: string
  avatar?: string
  conceptImage?: string
  referenceImages?: string[]
  description?: string
  voiceId?: string
}

type CharacterLite = AssetLite

interface ShotLite {
  id: string
  index?: number
  scene?: string
  prompt?: string
  dialogue?: string
  duration?: number
  characterIds?: string[]
  sceneId?: string
  characterVoice?: string
  useNativeAudio?: boolean
  voiceUrl?: string
  voiceStatus?: 'idle' | 'generating' | 'success' | 'error'
}

const props = withDefaults(defineProps<{
  script: string
  shots: ShotLite[]
  characters?: CharacterLite[]
  scenes?: AssetLite[]
  voices?: AssetLite[]
  propAssets?: AssetLite[]
  detected?: string[]
  splitting?: boolean
  voiceNames?: Record<string, string>
}>(), {
  characters: () => [],
  scenes: () => [],
  voices: () => [],
  propAssets: () => [],
  detected: () => [],
  splitting: false,
  voiceNames: () => ({}),
})

const emit = defineEmits<{
  (e: 'update:script', value: string): void
  (e: 'auto-split'): void
  (e: 'select-shot', shot: ShotLite): void
  (e: 'new-script'): void
  (e: 'import-script', text: string): void
  (e: 'export-script'): void
  (e: 'audition-voice', shot: ShotLite): void
  (e: 'redub-voice', shot: ShotLite): void
  (e: 'open-assets', tab?: 'char' | 'scene' | 'voice'): void
  (e: 'toggle-native-audio', shot: ShotLite): void
}>()

const editorRef = ref<{ insertAsset: (kind: 'char' | 'scene' | 'voice' | 'prop', id: string, name: string) => void } | null>(null)
const fileInput = ref<HTMLInputElement | null>(null)

/** 镜头引用了哪些角色（超时/删除都显示，方便发现断链） */
function shotCharacters(shot: ShotLite) {
  return (shot.characterIds || []).map((id) => {
    const hit = (props.characters || []).find((c: any) => c.id === id || c.name === id)
    return { id, name: hit?.name || '' }
  })
}

function insertAsset(kind: 'char' | 'scene' | 'voice' | 'prop', id: string, name: string) {
  editorRef.value?.insertAsset(kind, id, name)
}

const canSplit = computed(() => props.script.trim().length >= 10)

const sceneCount = computed(() => {
  const matches = props.script.match(/【[^】]+】/g)
  return matches ? matches.length : 0
})

function getIcon(name: string, size: number = 20, color: string = 'currentColor') {
  return getIconSvg(name, size, color)
}

function voiceLabel(shot: ShotLite) {
  if (shot.voiceStatus === 'generating') return '配音中…'
  const id = shot.characterVoice || ''
  if (!id) return '未锁音色'
  return props.voiceNames[id] || id
}

function triggerImport() {
  fileInput.value?.click()
}

async function handleFile(e: Event) {
  const input = e.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file) return
  const text = await file.text()
  emit('import-script', text)
  input.value = ''
}

</script>

<style scoped>
.sw-shot-refs {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
  margin: 2px 0 4px;
}
.sw-ref-chip {
  border: none;
  background: #EAF3D5;
  color: #4F6A25;
  border-radius: 10px;
  padding: 1px 7px;
  font-size: 11px;
  cursor: pointer;
}
.sw-ref-chip.is-missing {
  background: #FBE3E0;
  color: #B23C2C;
  text-decoration: line-through;
}
.sw-shot-scene {
  border: none;
  background: transparent;
  padding: 0;
  font-size: 12px;
  color: #5F6A52;
  cursor: pointer;
}
.sw-shot-scene.is-linked {
  color: #2F5AA8;
}
.sw-character-chip.is-scene {
  background: #E6EEFC;
  color: #2F5AA8;
}
.sw-character-chip.is-voice {
  background: #FBEEE0;
  color: #A05A1E;
}
.sw-character-chip.is-prop {
  background: #F0E7FB;
  color: #6A3FA0;
}
.script-workspace {
  display: flex;
  flex-direction: column;
  width: 100%;
  height: 100%;
  min-height: 0;
  background: var(--color-bg, #F7F5F0);
}

.sw-toolbar {
  flex: 0 0 auto;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 10px 16px;
  background: var(--color-bg-card, #FFFEFC);
  border-bottom: 1px solid var(--color-border, #E6E5DD);
}

.sw-toolbar-left,
.sw-toolbar-right {
  display: flex;
  align-items: center;
  gap: 8px;
}

.sw-file {
  display: none;
}

.sw-stat {
  font-size: 12px;
  color: var(--color-text-muted, #8A9180);
  margin-right: 4px;
}

.sw-btn {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 6px 12px;
  font-size: 12px;
  color: var(--color-text-secondary, #5A635A);
  background: var(--color-bg, #F7F5F0);
  border: 1px solid var(--color-border, #E6E5DD);
  border-radius: 7px;
  cursor: pointer;
  transition: all 0.18s;
}

.sw-btn:hover:not(:disabled) {
  border-color: var(--color-primary, #8AAE3C);
  color: var(--color-primary-active, #6B8A2E);
}

.sw-btn:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}

.sw-btn--primary {
  background: var(--color-primary, #8AAE3C);
  border-color: var(--color-primary, #8AAE3C);
  color: var(--color-text-inverse, #fff);
}

.sw-btn--primary:hover:not(:disabled) {
  background: var(--color-primary-active, #6B8A2E);
  color: var(--color-text-inverse, #fff);
}

.sw-content {
  flex: 1 1 auto;
  min-height: 0;
  display: flex;
  gap: 14px;
  padding: 14px 16px 16px;
}

.sw-editor {
  flex: 1 1 60%;
  min-width: 0;
  display: flex;
  flex-direction: column;
  background: var(--color-bg-card, #FFFEFC);
  border: 1px solid var(--color-border, #E6E5DD);
  border-radius: 10px;
  overflow: hidden;
}

.sw-editor-header {
  flex: 0 0 auto;
  display: flex;
  align-items: baseline;
  gap: 10px;
  padding: 10px 14px;
  border-bottom: 1px solid var(--color-border-light, rgba(138, 174, 60, 0.08));
}

.sw-editor-title {
  font-size: 13px;
  font-weight: 600;
  color: var(--color-text, #2D332D);
}

.sw-editor-hint {
  font-size: 11px;
  color: var(--color-text-muted, #8A9180);
}

.sw-editor-body {
  position: relative;
  flex: 1 1 auto;
  min-height: 0;
  display: flex;
}

.sw-textarea {
  flex: 1 1 auto;
  width: 100%;
  padding: 14px 16px;
  border: 0;
  outline: none;
  resize: none;
  background: transparent;
  color: var(--color-text, #2D332D);
  font-size: 14px;
  line-height: 1.9;
  font-family: inherit;
}

.sw-textarea::placeholder {
  color: var(--color-text-muted, #8A9180);
  opacity: 0.75;
}

.sw-mention {
  position: absolute;
  left: 14px;
  bottom: 12px;
  min-width: 180px;
  max-width: 280px;
  padding: 4px;
  background: var(--color-bg-card, #FFFEFC);
  border: 1px solid var(--color-border, #E6E5DD);
  border-radius: 9px;
  box-shadow: 0 10px 26px rgba(45, 51, 45, 0.16);
  z-index: 20;
  max-height: 220px;
  overflow-y: auto;
}

.sw-mention-empty {
  padding: 8px 10px;
  font-size: 12px;
  color: var(--color-text-muted, #8A9180);
}

.sw-mention-item {
  display: flex;
  align-items: center;
  gap: 8px;
  width: 100%;
  padding: 6px 8px;
  border: 0;
  border-radius: 6px;
  background: transparent;
  cursor: pointer;
  text-align: left;
}

.sw-mention-item.active,
.sw-mention-item:hover {
  background: var(--color-primary-bg, #F0F5E6);
}

.sw-mention-avatar {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 22px;
  height: 22px;
  border-radius: 50%;
  background: var(--color-primary-bg, #F0F5E6);
  color: var(--color-primary-active, #6B8A2E);
  font-size: 12px;
}

.sw-mention-name {
  font-size: 13px;
  color: var(--color-text, #2D332D);
}

.sw-character-bar {
  flex: 0 0 auto;
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
  padding: 8px 14px;
  border-top: 1px solid var(--color-border-light, rgba(138, 174, 60, 0.08));
  background: var(--color-bg, #F7F5F0);
}

.sw-character-label,
.sw-character-empty {
  font-size: 11px;
  color: var(--color-text-muted, #8A9180);
}

.sw-character-chip {
  padding: 3px 10px;
  font-size: 12px;
  color: var(--color-text-secondary, #5A635A);
  background: var(--color-bg-card, #FFFEFC);
  border: 1px solid var(--color-border, #E6E5DD);
  border-radius: 999px;
  cursor: pointer;
}

.sw-character-chip:hover {
  border-color: var(--color-primary, #8AAE3C);
  color: var(--color-primary-active, #6B8A2E);
}

.sw-preview {
  flex: 1 1 40%;
  min-width: 0;
  display: flex;
  flex-direction: column;
  background: var(--color-bg-card, #FFFEFC);
  border: 1px solid var(--color-border, #E6E5DD);
  border-radius: 10px;
  overflow: hidden;
}

.sw-preview-header {
  flex: 0 0 auto;
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 10px 14px;
  border-bottom: 1px solid var(--color-border-light, rgba(138, 174, 60, 0.08));
}

.sw-preview-title {
  font-size: 13px;
  font-weight: 600;
  color: var(--color-text, #2D332D);
}

.sw-preview-count {
  font-size: 11px;
  color: var(--color-text-muted, #8A9180);
}

.sw-shot-list {
  flex: 1 1 auto;
  min-height: 0;
  overflow-y: auto;
  padding: 8px;
}

.sw-empty {
  padding: 40px 12px;
  text-align: center;
  color: var(--color-text-muted, #8A9180);
}

.sw-empty p {
  margin: 6px 0 0;
  font-size: 12px;
}

.sw-empty-hint {
  color: var(--color-text-muted, #8A9180);
  opacity: 0.8;
}

.sw-shot-item {
  display: flex;
  gap: 10px;
  padding: 9px 10px;
  border-radius: 8px;
  cursor: pointer;
  transition: background 0.16s;
}

.sw-shot-item:hover {
  background: var(--color-primary-bg, #F0F5E6);
}

.sw-shot-number {
  flex: 0 0 auto;
  width: 22px;
  height: 22px;
  border-radius: 6px;
  background: var(--color-bg, #F7F5F0);
  color: var(--color-text-muted, #8A9180);
  font-size: 11px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
}

.sw-shot-info {
  flex: 1 1 auto;
  min-width: 0;
}

.sw-shot-top {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px;
}

.sw-shot-scene {
  font-size: 12px;
  font-weight: 600;
  color: var(--color-text, #2D332D);
}

.sw-shot-duration {
  font-size: 11px;
  color: var(--color-text-muted, #8A9180);
}

.sw-shot-prompt {
  margin: 3px 0 0;
  font-size: 12px;
  line-height: 1.6;
  color: var(--color-text-secondary, #5A635A);
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

.sw-shot-dialogue {
  margin: 4px 0 0;
  font-size: 12px;
  color: var(--color-primary-active, #6B8A2E);
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

/* 声音一致性：音色标签 + 试听/重配 */
.sw-shot-audio {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-top: 6px;
  flex-wrap: wrap;
}

.sw-voice-tag {
  font-size: 11px;
  padding: 2px 7px;
  border-radius: 999px;
  background: var(--color-bg-hover, #F5F3EE);
  color: var(--color-text-muted, #8A9180);
  border: 1px solid var(--color-border, #E6E5DD);
  white-space: nowrap;
}

.sw-voice-tag.is-locked {
  background: var(--color-primary-bg, #F0F5E6);
  color: var(--color-primary-active, #6B8A2E);
  border-color: var(--color-border, #E6E5DD);
}

.sw-voice-tag.is-error {
  color: #C0563F;
  border-color: #E8C4B8;
  background: #FBF1ED;
}

.sw-audio-btn {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  font-size: 11px;
  padding: 2px 8px;
  border-radius: 999px;
  border: 1px solid var(--color-border, #E6E5DD);
  background: var(--color-bg-card, #FFFEFC);
  color: var(--color-text-secondary, #5A635A);
  cursor: pointer;
  transition: all .15s ease;
}

.sw-audio-btn:hover:not(:disabled) {
  border-color: var(--color-primary, #8AAE3C);
  color: var(--color-primary-active, #6B8A2E);
}

.sw-audio-btn:disabled {
  opacity: .55;
  cursor: not-allowed;
}
</style>

