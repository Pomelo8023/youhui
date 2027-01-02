<template>
  <div class="asset-node" :class="[`type-${assetType}`, { 'is-selected': selected, 'is-missing': !asset }]">
    <Handle id="out" type="source" :position="Position.Right" class="canvas-handle asset-handle" />

    <div class="asset-accent" />

    <header class="asset-head">
      <span class="asset-type">{{ typeLabel }}</span>
      <span class="asset-state">{{ asset ? '参考素材' : '素材不存在' }}</span>
    </header>

    <div v-if="asset" class="asset-main">
      <div class="asset-thumb">
        <img v-if="image && !imageFailed" :src="image" alt="" draggable="false" @error="imageFailed = true" />
        <span v-else v-html="getIconSvg(iconName, 26)" />
      </div>
      <div class="asset-text">
        <h4>{{ asset.name || '未命名素材' }}</h4>
        <p>{{ excerpt }}</p>
      </div>
    </div>

    <div v-else class="asset-missing">
      <span v-html="getIconSvg('alert', 24)" />
      <strong>素材已不存在</strong>
      <p>它可能已在素材库里被删除，断开连线即可清理。</p>
    </div>

    <footer v-if="asset" class="asset-foot">
      <span class="asset-dot" />
      <span>拖右侧圆点到镜头，绑定为参考</span>
    </footer>
  </div>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { Handle, Position } from '@xyflow/vue'
import { useAssetLibraryStore } from '../../stores/assetLibrary'
import { getIconSvg } from '../../assets/icons'
import { resolveMediaUrl } from '../../api/http'
import type { AssetType } from '../../canvas/types'

const props = defineProps<{
  id: string
  data?: any
  selected?: boolean
}>()

const assetLibrary = useAssetLibraryStore()
const imageFailed = ref(false)

const assetType = computed<AssetType>(() => props.data?.assetType || 'character')
const assetId = computed(() => String(props.data?.assetId || ''))

const asset = computed<any>(() => {
  if (!assetId.value) return null
  if (assetType.value === 'scene') return assetLibrary.getScene(assetId.value)
  if (assetType.value === 'prop') return assetLibrary.getProp(assetId.value)
  return assetLibrary.getCharacter(assetId.value)
})

const typeLabel = computed(() => {
  if (assetType.value === 'scene') return '场景'
  if (assetType.value === 'prop') return '道具'
  return '角色'
})

const iconName = computed(() => {
  if (assetType.value === 'scene') return 'image'
  if (assetType.value === 'prop') return 'package'
  return 'user'
})

const image = computed(() => {
  const item = asset.value
  if (!item) return ''
  let raw: string
  if (assetType.value === 'character') {
    raw = item.avatar || item.referenceImages?.[0] || item.threeViewImage || item.imageUrl || item.imagePath || ''
  } else if (assetType.value === 'scene') {
    raw = item.conceptImage || item.referenceImages?.[0] || item.imageUrl || item.imagePath || ''
  } else {
    raw = item.image || item.referenceImages?.[0] || item.imageUrl || ''
  }
  return raw ? resolveMediaUrl(String(raw)) : ''
})

const excerpt = computed(() => {
  const item = asset.value
  if (!item) return ''
  const text = String(item.description || item.appearance || item.environment || item.category || '').trim()
  if (!text) return '暂无描述，点击右侧属性可查看详情'
  return text.length > 48 ? `${text.slice(0, 48)}…` : text
})

watch(image, () => {
  imageFailed.value = false
})
</script>

<style scoped>
.asset-node {
  position: relative;
  width: 100%;
  height: 100%;
  display: flex;
  flex-direction: column;
  overflow: hidden;
  border-radius: 13px;
  border: 1px solid var(--color-border, rgba(138, 174, 60, 0.2));
  background: var(--color-bg-card, #fffefc);
  color: var(--color-text, #2d332d);
  box-shadow: 0 4px 16px rgba(45, 51, 45, 0.06);
  transition: border-color 0.18s ease, box-shadow 0.18s ease;
  cursor: grab;
  user-select: none;
}

.asset-node:hover {
  border-color: rgba(138, 174, 60, 0.55);
  box-shadow: 0 9px 24px rgba(45, 51, 45, 0.11);
}

.asset-node.is-selected {
  border-color: var(--color-primary, #8aae3c);
  box-shadow: 0 0 0 3px rgba(138, 174, 60, 0.16), 0 10px 26px rgba(45, 51, 45, 0.13);
}

.asset-accent {
  height: 3px;
  flex-shrink: 0;
  background: linear-gradient(90deg, #8aae3c, #a8c46a);
}

.asset-node.type-scene .asset-accent {
  background: linear-gradient(90deg, #4f9bb8, #7cc0d8);
}

.asset-node.type-prop .asset-accent {
  background: linear-gradient(90deg, #d28a4f, #e8b06a);
}

.asset-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 8px 11px 6px;
  flex-shrink: 0;
}

.asset-type {
  display: inline-flex;
  align-items: center;
  height: 20px;
  padding: 0 7px;
  border-radius: 999px;
  background: var(--color-primary-bg, #f0f5e6);
  color: var(--color-primary-dark, #6b8a2e);
  font-size: 10px;
  font-weight: 700;
}

.asset-node.type-scene .asset-type {
  background: rgba(79, 155, 184, 0.12);
  color: #367d98;
}

.asset-node.type-prop .asset-type {
  background: rgba(210, 138, 79, 0.13);
  color: #a4622f;
}

.asset-state {
  font-size: 10px;
  color: var(--color-text-muted, #6b7668);
}

.asset-main {
  display: flex;
  align-items: flex-start;
  gap: 9px;
  padding: 2px 11px 6px;
  flex: 1;
  min-height: 0;
}

.asset-thumb {
  width: 52px;
  height: 52px;
  flex-shrink: 0;
  border-radius: 9px;
  overflow: hidden;
  background: linear-gradient(135deg, #eef4e2, #e8e4d8);
  display: flex;
  align-items: center;
  justify-content: center;
  color: rgba(107, 138, 46, 0.55);
}

.asset-thumb img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
}

.asset-text {
  min-width: 0;
  flex: 1;
}

.asset-text h4 {
  margin: 1px 0 4px;
  font-size: 12px;
  font-weight: 700;
  line-height: 1.35;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  color: var(--color-text, #2d332d);
}

.asset-text p {
  margin: 0;
  font-size: 10px;
  line-height: 1.5;
  color: var(--color-text-secondary, #5a635a);
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

.asset-foot {
  display: flex;
  align-items: center;
  gap: 5px;
  padding: 5px 11px 8px;
  flex-shrink: 0;
  font-size: 9px;
  color: var(--color-text-muted, #6b7668);
  border-top: 1px solid var(--color-border-light, rgba(138, 174, 60, 0.08));
}

.asset-dot {
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: var(--color-primary, #8aae3c);
  flex-shrink: 0;
}

.asset-missing {
  flex: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 5px;
  padding: 12px;
  text-align: center;
  color: var(--color-text-muted, #6b7668);
}

.asset-missing strong {
  font-size: 12px;
  color: var(--color-text, #2d332d);
}

.asset-missing p {
  margin: 0;
  font-size: 10px;
  line-height: 1.5;
}

.asset-handle {
  width: 10px !important;
  height: 10px !important;
  right: -5px !important;
  background: var(--color-primary, #8aae3c) !important;
  border: 2px solid var(--color-bg-card, #fffefc) !important;
  box-shadow: 0 0 0 1px rgba(138, 174, 60, 0.35);
  opacity: 0.95;
}

.asset-node.type-scene .asset-handle {
  background: #4f9bb8 !important;
  box-shadow: 0 0 0 1px rgba(79, 155, 184, 0.35);
}

.asset-node.type-prop .asset-handle {
  background: #d28a4f !important;
  box-shadow: 0 0 0 1px rgba(210, 138, 79, 0.35);
}

.asset-node:hover .asset-handle,
.asset-node.is-selected .asset-handle {
  opacity: 1;
}

.dark-mode .asset-thumb {
  background: linear-gradient(135deg, #2b3024, #262820);
}
</style>
