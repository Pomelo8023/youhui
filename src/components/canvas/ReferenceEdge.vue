<template>
  <BaseEdge
    :id="id"
    :path="geometry.path"
    :style="{ stroke: 'rgba(79, 155, 184, 0.72)', strokeWidth: 1.6, strokeDasharray: '5 4' }"
  />
  <EdgeLabelRenderer>
    <div
      class="ref-edge-label"
      :style="{ transform: `translate(-50%, -50%) translate(${geometry.labelX}px, ${geometry.labelY}px)` }"
    >
      <button
        class="ref-edge-cut"
        type="button"
        title="断开参考连线并解除绑定"
        @click.stop="disconnect"
        @mousedown.stop
      >
        ×
      </button>
    </div>
  </EdgeLabelRenderer>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { BaseEdge, EdgeLabelRenderer, Position, getSmoothStepPath } from '@xyflow/vue'
import { useCanvasStore } from '../../stores/canvas'
import { useShortDramaStore } from '../../stores/shortDrama'
import { toast } from '../../lib/toast'
import type { AssetType } from '../../canvas/types'

const props = defineProps<{
  id: string
  sourceX: number
  sourceY: number
  targetX: number
  targetY: number
  sourcePosition: Position
  targetPosition: Position
  data?: any
}>()

const canvas = useCanvasStore()
const drama = useShortDramaStore()

const geometry = computed(() => {
  const [path, labelX, labelY] = getSmoothStepPath({
    sourceX: props.sourceX,
    sourceY: props.sourceY,
    sourcePosition: props.sourcePosition,
    targetX: props.targetX,
    targetY: props.targetY,
    targetPosition: props.targetPosition,
    borderRadius: 16,
  })
  return { path, labelX, labelY }
})

function disconnect() {
  const edge = canvas.doc?.edges.find((item) => item.id === props.id)
  if (!edge) return
  const assetType = (edge.data?.assetType || props.data?.assetType) as AssetType | undefined
  const assetId = String(edge.data?.assetId || props.data?.assetId || '')
  const targetNode = canvas.doc?.nodes.find((node) => node.id === edge.target)
  const shotId = String(targetNode?.data?.shotId || '')
  if (!assetType || !assetId || !shotId) return

  const shotIndex = drama.shots.findIndex((shot) => shot.id === shotId)
  if (shotIndex >= 0) {
    const shot = drama.shots[shotIndex]
    if (assetType === 'character') {
      drama.updateShot(shotIndex, {
        characterIds: (shot.characterIds || []).filter((id) => id !== assetId),
      } as any)
    } else if (assetType === 'scene') {
      drama.updateShot(shotIndex, { sceneId: '', scene: '未指定' } as any)
    } else {
      drama.updateShot(shotIndex, {
        propIds: (shot.propIds || []).filter((id) => id !== assetId),
      } as any)
    }
    drama.save()
  }
  canvas.removeReferenceEdge(assetType, assetId, shotId)
  toast.show('已断开参考连线并解除绑定')
}
</script>

<style scoped>
.ref-edge-label {
  position: absolute;
  pointer-events: all;
  z-index: 3;
}

.ref-edge-cut {
  width: 18px;
  height: 18px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  padding: 0;
  border-radius: 50%;
  border: 1px solid rgba(79, 155, 184, 0.55);
  background: var(--color-bg-card, #fffefc);
  color: #367d98;
  font-size: 13px;
  line-height: 1;
  cursor: pointer;
  box-shadow: 0 1px 4px rgba(45, 51, 45, 0.12);
  transition: all 0.15s ease;
}

.ref-edge-cut:hover {
  background: #4f9bb8;
  border-color: #4f9bb8;
  color: #fff;
}
</style>
