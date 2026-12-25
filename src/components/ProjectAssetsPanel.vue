<!--
  柚绘 - 创作页右栏「项目素材」

  只做展示：角色 / 场景 / 音色三块，数据来自父页面的 bound*（素材库 + 项目 id）。
  点 + 去素材库补资产。这里不写任何业务逻辑，方便后面继续拆 ShortDrama。
-->
<template>
  <aside class="sidebar right">
    <div class="sidebar-header">
      <h3>项目素材</h3>
    </div>

    <div class="panel">
      <div class="panel-title">
        <span>角色 ({{ characters.length }})</span>
        <button class="icon-btn" title="从素材库选择" @click="emit('open-assets')">
          <span v-html="getIcon('plus', 14)"></span>
        </button>
      </div>
      <div class="character-list">
        <div v-for="char in characters" :key="char.id" class="character-item">
          <div class="char-avatar">
            <img
              v-if="char.avatar || char.referenceImages?.[0]"
              :src="resolveMediaUrl(char.avatar || char.referenceImages?.[0] || '')"
              class="char-avatar-img"
              alt=""
            />
            <span v-else v-html="getIcon('user', 16, '#8AAE3C')"></span>
          </div>
          <span class="char-name">{{ char.name }}</span>
          <span v-if="char.voiceName" class="char-voice">{{ char.voiceName }}</span>
        </div>
        <div v-if="characters.length === 0" class="empty-text">未绑定角色，点 + 从素材库选择</div>
      </div>
    </div>

    <div class="panel">
      <div class="panel-title">
        <span>场景 ({{ scenes.length }})</span>
        <button class="icon-btn" title="从素材库选择" @click="emit('open-assets')">
          <span v-html="getIcon('plus', 14)"></span>
        </button>
      </div>
      <div class="scene-list">
        <div v-for="scene in scenes" :key="scene.id" class="scene-item">
          <div class="scene-icon">
            <span v-html="getIcon('scene', 16, '#8AAE3C')"></span>
          </div>
          <span class="scene-name">{{ scene.name }}</span>
        </div>
        <div v-if="scenes.length === 0" class="empty-text">未绑定场景，点 + 从素材库选择</div>
      </div>
    </div>

    <div class="panel">
      <div class="panel-title">
        <span>音色 ({{ voices.length }})</span>
        <button class="icon-btn" title="去素材库配音色" @click="emit('open-assets')">
          <span v-html="getIcon('plus', 14)"></span>
        </button>
      </div>
      <div class="character-list">
        <div v-for="v in voices" :key="v.id" class="character-item">
          <div class="char-avatar">
            <span v-html="getIcon('mic', 16, '#8AAE3C')"></span>
          </div>
          <span class="char-name">{{ v.name }}</span>
        </div>
        <div v-if="voices.length === 0" class="empty-text">角色还没锁音色，去素材库建音色再绑到角色</div>
      </div>
    </div>
  </aside>
</template>

<script setup lang="ts">
import { getIconSvg } from '../assets/icons'
import { resolveMediaUrl } from '../api/http'

interface CharacterLite {
  id: string
  name: string
  avatar?: string
  referenceImages?: string[]
  voiceName?: string
}

interface SceneLite {
  id: string
  name: string
}

interface VoiceLite {
  id: string
  name: string
}

withDefaults(
  defineProps<{
    characters?: CharacterLite[]
    scenes?: SceneLite[]
    voices?: VoiceLite[]
  }>(),
  { characters: () => [], scenes: () => [], voices: () => [] },
)

const emit = defineEmits<{ (e: 'open-assets'): void }>()

function getIcon(name: string, size = 16, color = 'currentColor') {
  return getIconSvg(name, size, color)
}
</script>

<style scoped>
.sidebar {
  width: 280px;
  background: var(--color-bg-card, #fff);
  display: flex;
  flex-direction: column;
  flex-shrink: 0;
}
.sidebar.right {
  width: 280px !important;
  min-width: 240px !important;
  max-width: 360px !important;
  flex: 0 0 280px !important;
  flex-direction: column !important;
  height: 100% !important;
  overflow: hidden !important;
}
.sidebar-header {
  padding: 14px 16px;
  border-bottom: 1px solid #edf0e5;
  display: flex;
  align-items: center;
  justify-content: space-between;
}
.panel {
  padding: 12px;
  border-bottom: 1px solid #edf0e5;
}
.panel-title {
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-size: 12px;
  font-weight: 600;
  color: #5a6348;
  margin-bottom: 8px;
}
.character-item,
.scene-item {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 5px 6px;
  border-radius: 6px;
}
.character-item:hover,
.scene-item:hover {
  background: #f7f9f2;
}
.char-avatar {
  width: 36px;
  height: 36px;
  border-radius: 50%;
  background: #e8f0d8;
  display: flex;
  align-items: center;
  justify-content: center;
  overflow: hidden;
  flex-shrink: 0;
}
.char-avatar-img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}
.char-name,
.scene-name {
  font-size: 13px;
  font-weight: 600;
  color: #2c3323;
}
.char-voice {
  margin-left: auto;
  font-size: 11px;
  color: #8a947c;
  max-width: 96px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.scene-icon {
  width: 28px;
  height: 28px;
  border-radius: 6px;
  background: #f5f8ee;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}
.empty-text {
  font-size: 11px;
  color: #9ca3af;
  padding: 8px;
  text-align: center;
}/* 暗色模式：页面是按 .dark-mode 全局类切的，组件要把自己那份补上 */
:global(.dark-mode .sidebar){
  background: #262822;
}

:global(.dark-mode .sidebar-header),
:global(.dark-mode .panel){
  border-color: #363832;
}

:global(.dark-mode .panel-title){
  color: #e0e2dc;
}

:global(.dark-mode .char-name),
:global(.dark-mode .scene-name){
  color: #e0e2dc;
}

:global(.dark-mode .char-voice){
  color: #9a9c94;
}

:global(.dark-mode .char-avatar){
  background: #2f3328;
}

:global(.dark-mode .scene-icon){
  background: #2a2c26;
}

:global(.dark-mode .character-item:hover),
:global(.dark-mode .scene-item:hover){
  background: #2f3328;
}

:global(.dark-mode .empty-text){
  color: #9AA391;
}
</style>
