<template>
  <div class="canvas-page">
    <header class="canvas-toolbar">
      <div class="toolbar-left">
        <button class="tb-btn back-btn" title="返回创作页" @click="goCreate">
          <span v-html="getIconSvg('chevron-left', 16)" />
          <span>创作</span>
        </button>
        <div class="canvas-title">
          <span class="canvas-kicker">无限画布</span>
          <strong>{{ drama.project.title || '未命名短剧' }}</strong>
        </div>
        <label class="episode-select" title="切换剧集">
          <span class="episode-label">剧集</span>
          <select :value="episode" @change="onEpisodeChange(($event.target as HTMLSelectElement).value)">
            <option v-for="ep in episodes" :key="ep.index" :value="ep.index">
              {{ ep.title || `第 ${ep.index} 集` }}（{{ countShotsOfEpisode(ep.index) }} 镜）
            </option>
          </select>
        </label>
      </div>

      <div class="toolbar-center">
        <span class="save-state" :class="saveStateClass">
          <i class="save-dot" />
          {{ saveStateText }}
        </span>
        <span class="toolbar-divider" />
        <span class="canvas-hint">拖拽节点排位置 · 滚轮缩放 · 双击节点回编辑</span>
      </div>

      <div class="toolbar-actions">
        <button class="tb-btn" title="导入 JSON Canvas 文件（.canvas / .json）" @click="triggerImportCanvas">
          <span v-html="getIconSvg('upload', 15)" />
          <span>导入画布</span>
        </button>
        <button class="tb-btn" title="导出为 JSON Canvas 文件" :disabled="!canvas.doc" @click="exportCanvasFile">
          <span v-html="getIconSvg('download', 15)" />
          <span>导出画布</span>
        </button>
        <button class="tb-btn" :disabled="canvas.saving" title="保存画布 Ctrl+S" @click="saveNow">
          <span v-html="getIconSvg('save', 15)" />
          <span>{{ canvas.saving ? '保存中' : '保存画布' }}</span>
        </button>
        <button class="tb-btn primary" title="在当前集新增一个镜头" @click="handleAddShot">
          <span v-html="getIconSvg('plus', 15)" />
          <span>添加镜头</span>
        </button>
      </div>
    </header>
    <input
      ref="importInputRef"
      class="import-file-input"
      type="file"
      accept=".canvas,.json,application/json"
      @change="onImportFileChange"
    />

    <div class="canvas-body">
      <aside class="asset-panel">
        <div class="asset-panel-head">
          <span class="panel-kicker">素材库</span>
          <strong>参考素材</strong>
          <p>拖进画布或点 +，再从右侧圆点连线到镜头完成绑定</p>
        </div>

        <div class="asset-tabs">
          <button
            v-for="tab in assetPanelTabs"
            :key="tab.type"
            class="asset-tab"
            :class="[{ active: assetTab === tab.type }, `tab-${tab.type}`]"
            @click="assetTab = tab.type"
          >
            <span>{{ tab.label }}</span>
            <small>{{ tab.total }}</small>
          </button>
        </div>

        <label class="asset-search">
          <span v-html="getIconSvg('search', 14)" />
          <input v-model.trim="assetQuery" type="search" :placeholder="`搜索${assetTabLabel}…`" />
        </label>

        <div class="asset-list">
          <div v-if="filteredAssetItems.length === 0" class="asset-empty">
            <span v-html="getIconSvg(assetTab === 'scene' ? 'image' : (assetTab === 'prop' ? 'package' : 'user'), 24)" />
            <p>{{ assetQuery ? '没有匹配的素材' : `素材库里还没有${assetTabLabel}` }}</p>
          </div>
          <div
            v-for="item in filteredAssetItems"
            :key="item.id"
            class="asset-item"
            :class="`asset-item-${item.type}`"
            draggable="true"
            :title="`拖入画布，或双击添加到画布`"
            @dragstart="onAssetDragStart($event, item)"
            @dblclick="addAssetToCanvas(item)"
          >
            <div class="asset-item-thumb">
              <img v-if="item.image && !assetImageErrors[item.errKey]" :src="item.image" alt="" draggable="false" @error="markAssetImageError(item.errKey)" />
              <span v-else v-html="getIconSvg(item.icon, 18)" />
            </div>
            <div class="asset-item-meta">
              <strong>{{ item.name }}</strong>
              <span>{{ item.desc || '暂无描述' }}</span>
            </div>
            <button class="asset-add" title="添加到画布" @click.stop="addAssetToCanvas(item)">
              <span v-html="getIconSvg('plus', 14)" />
            </button>
          </div>
        </div>
      </aside>

      <section
        ref="stageRef"
        class="canvas-stage"
        @dragover="onStageDragOver"
        @drop="onAssetDrop"
      >
        <div class="stage-heading">
          <div class="stage-title-row">
            <strong>{{ currentEpisodeMeta?.title || `第 ${episode} 集` }}</strong>
            <span class="stage-count">{{ episodeShots.length }} 个镜头</span>
            <span v-if="episodeShots.length > 0" class="stage-duration">{{ episodeDuration }}s</span>
          </div>
          <p v-if="currentEpisodeMeta?.summary" class="stage-summary">{{ currentEpisodeMeta.summary }}</p>
        </div>

        <div class="stage-tools">
          <button class="icon-tool" :disabled="!canvas.canUndo" title="撤销 Ctrl+Z" @click="handleUndo">
            <span v-html="getIconSvg('undo', 16)" />
          </button>
          <button class="icon-tool" :disabled="!canvas.canRedo" title="重做 Ctrl+Shift+Z" @click="handleRedo">
            <span v-html="getIconSvg('redo', 16)" />
          </button>
          <button class="icon-tool" title="自动排布" @click="handleAutoLayout">
            <span v-html="getIconSvg('grid', 16)" />
          </button>
          <button class="icon-tool" title="适应画布" @click="handleFitView">
            <span v-html="getIconSvg('layout', 16)" />
          </button>
        </div>

        <VueFlow
          v-if="canvas.doc && !canvas.loading"
          v-model:nodes="nodesModel"
          v-model:edges="edgesModel"
          class="canvas-flow"
          :min-zoom="0.2"
          :max-zoom="2"
          :nodes-draggable="true"
          :nodes-connectable="true"
          :is-valid-connection="isValidConnection"
          :delete-key-code="null"
          :pan-on-scroll="false"
          :zoom-on-double-click="false"
          :snap-to-grid="true"
          :snap-grid="[8, 8]"
          :only-render-visible-elements="episodeShots.length > 80"
          @init="onFlowInit"
          @connect="onConnect"
          @node-click="onNodeClick"
          @node-double-click="onNodeDoubleClick"
          @pane-click="onPaneClick"
          @node-drag-start="onNodeDragStart"
          @node-drag-stop="onNodeDragStop"
          @move-end="onMoveEnd"
        >
          <Background :gap="24" :size="1.6" color="rgba(138, 174, 60, 0.28)" bg-color="transparent" />
          <Controls position="bottom-left" :show-interactive="false" />
          <MiniMap
            position="bottom-right"
            :pannable="true"
            :zoomable="true"
            node-color="#8AAE3C"
            mask-color="rgba(120, 130, 105, 0.25)"
            :width="148"
            :height="96"
          />
          <template #node-shot="nodeProps">
            <ShotNode v-bind="nodeProps" />
          </template>
          <template #node-asset="nodeProps">
            <AssetNode v-bind="nodeProps" />
          </template>
          <template #edge-reference="edgeProps">
            <ReferenceEdge v-bind="edgeProps" />
          </template>
        </VueFlow>

        <div v-if="canvas.loading" class="stage-state">
          <span class="loading-spinner" />
          <strong>正在载入画布…</strong>
          <p>读取当前集分镜并恢复你上次的布局</p>
        </div>

        <div v-else-if="episodeShots.length === 0" class="stage-empty">
          <span class="empty-icon" v-html="getIconSvg('layers', 32)" />
          <strong>这一集还没有分镜</strong>
          <p>先添加一个镜头，它会自动出现在画布上。</p>
          <button class="tb-btn primary" @click="handleAddShot">
            <span v-html="getIconSvg('plus', 15)" />
            <span>添加第一个镜头</span>
          </button>
        </div>
      </section>

      <aside class="canvas-inspector">
        <template v-if="selectedShot">
          <div class="inspector-head">
            <div>
              <span class="inspector-kicker">当前镜头</span>
              <h3>镜 {{ selectedEpisodeIndex + 1 }} · {{ selectedShot.title || '未命名镜头' }}</h3>
            </div>
            <button class="inspector-close" title="取消选中" @click="canvas.selectNode(null)">
              <span v-html="getIconSvg('close', 15)" />
            </button>
          </div>

          <div class="inspector-status-row">
            <span class="status-pill" :class="`status-${selectedShot.status}`">
              {{ statusText(selectedShot.status) }}
            </span>
            <span class="meta-pill">{{ selectedShot.mode || 'T2VA' }}</span>
            <span class="meta-pill">{{ selectedShot.resolution || '默认分辨率' }}</span>
          </div>

          <div v-if="selectedVideoUrl" class="result-card">
            <video :src="selectedVideoUrl" controls preload="metadata" playsinline />
            <div class="result-bar">
              <span>最新成片已就绪</span>
              <button class="result-link" @click="openSelectedVideo">新窗口打开</button>
            </div>
          </div>

          <div class="inspector-form">
            <label class="field">
              <span>镜头标题</span>
              <input
                type="text"
                :value="selectedShot.title"
                maxlength="80"
                placeholder="例如：雨夜便利店门口"
                @change="patchSelected({ title: ($event.target as HTMLInputElement).value })"
              />
            </label>

            <label class="field">
              <span>画面提示词</span>
              <textarea
                :value="selectedShot.prompt"
                rows="6"
                placeholder="写清人物、动作、场景、光线；保存后节点同步更新"
                @change="patchSelected({ prompt: ($event.target as HTMLTextAreaElement).value })"
              />
            </label>

            <label class="field">
              <span>台词 / 旁白</span>
              <textarea
                :value="selectedShot.dialogue"
                rows="3"
                placeholder="这一镜的台词或旁白"
                @change="patchSelected({ dialogue: ($event.target as HTMLTextAreaElement).value })"
              />
            </label>

            <div class="field-grid">
              <label class="field">
                <span>时长（秒）</span>
                <input
                  type="number"
                  min="2"
                  max="15"
                  step="1"
                  :value="selectedShot.duration || 5"
                  @change="patchSelected({ duration: clampNumber(($event.target as HTMLInputElement).value, 2, 15, 5) })"
                />
              </label>
              <label class="field">
                <span>景别</span>
                <input
                  type="text"
                  :value="selectedShot.shotSize || '未指定'"
                  @change="patchSelected({ shotSize: ($event.target as HTMLInputElement).value })"
                />
              </label>
            </div>

            <div class="field-grid">
              <label class="field">
                <span>运镜</span>
                <input
                  type="text"
                  :value="selectedShot.cameraMovement || '无'"
                  @change="patchSelected({ cameraMovement: ($event.target as HTMLInputElement).value })"
                />
              </label>
              <label class="field">
                <span>视角</span>
                <input
                  type="text"
                  :value="selectedShot.cameraAngle || '未指定'"
                  @change="patchSelected({ cameraAngle: ($event.target as HTMLInputElement).value })"
                />
              </label>
            </div>

            <div class="generate-card">
              <div class="generate-head">
                <div>
                  <span class="generate-kicker">生成控制</span>
                  <strong>{{ generationBusy ? '这一镜正在生成' : '先确认静帧，再开拍' }}</strong>
                </div>
                <span class="model-chip" :title="`当前模型：${selectedModelLabel}`">{{ selectedModelLabel }}</span>
              </div>

              <div class="still-row">
                <div class="still-thumb" :class="{ empty: !selectedStillUrl }">
                  <img v-if="selectedStillUrl" :src="selectedStillUrl" alt="静帧预览" />
                  <span v-else v-html="getIconSvg('image', 22)" />
                </div>
                <div class="still-info">
                  <template v-if="selectedStillConfirmed">
                    <strong>静帧已确认</strong>
                    <span>开拍时会作为视频首帧</span>
                  </template>
                  <template v-else-if="selectedStillUrl">
                    <strong>静帧待确认</strong>
                    <span>看得满意再确认，避免白花钱</span>
                  </template>
                  <template v-else>
                    <strong>还没有静帧</strong>
                    <span>先用当前提示词出一张画面</span>
                  </template>
                </div>
              </div>

              <div class="generate-actions">
                <button
                  class="tb-btn"
                  :disabled="stillLoading || !selectedShot.prompt || !selectedShot.prompt.trim()"
                  @click="makeStill"
                >
                  <span v-html="getIconSvg('image', 14)" />
                  <span>{{ stillLoading ? '出图中…' : (selectedStillUrl ? '重新出静帧' : '出静帧') }}</span>
                </button>
                <button
                  v-if="selectedStillUrl && !selectedStillConfirmed"
                  class="tb-btn confirm-still-btn"
                  :disabled="stillLoading"
                  @click="confirmStill"
                >
                  <span v-html="getIconSvg('check', 14)" />
                  <span>确认这帧</span>
                </button>
              </div>

              <button
                class="tb-btn primary wide generate-main-btn"
                :disabled="!canStartGenerate || generationBusy"
                :title="generateHint"
                @click="generateSelected"
              >
                <span v-html="getIconSvg('play', 15)" />
                <span>{{ generationBusy ? '生成中…' : (selectedShot.status === 'success' ? '重新生成视频' : '生成视频') }}</span>
              </button>

              <div v-if="selectedShot.status === 'generating' || selectedShot.status === 'waiting'" class="generate-progress">
                <span :style="{ width: `${Math.min(100, Math.max(0, selectedShot.progress || 0))}%` }" />
              </div>
              <p class="generate-hint">{{ generateHint }}</p>
            </div>

            <div class="binding-card">
              <div class="card-title">
                <span>参考绑定</span>
                <small>点素材名定位 · 点 × 解除</small>
              </div>
              <div class="binding-row">
                <span>角色</span>
                <div class="binding-values">
                  <span v-for="character in selectedCharacters" :key="character.id" class="binding-chip removable">
                    <button class="chip-label" title="定位角色素材节点" @click="focusAssetOnCanvas('character', character.id)">
                      {{ character.name || '未命名角色' }}
                    </button>
                    <button class="chip-remove" title="解除角色绑定" @click="unbindSelected('character', character.id)">×</button>
                  </span>
                  <em v-if="selectedCharacters.length === 0">未绑定角色</em>
                </div>
              </div>
              <div class="binding-row">
                <span>场景</span>
                <div class="binding-values">
                  <span v-if="selectedScene" class="binding-chip removable">
                    <button class="chip-label" title="定位场景素材节点" @click="focusAssetOnCanvas('scene', selectedScene.id)">
                      {{ selectedScene.name || '未命名场景' }}
                    </button>
                    <button class="chip-remove" title="解除场景绑定" @click="unbindSelected('scene', selectedScene.id)">×</button>
                  </span>
                  <strong v-else-if="selectedLegacySceneName">{{ selectedLegacySceneName }}</strong>
                  <em v-else>未指定场景</em>
                </div>
              </div>
              <div class="binding-row">
                <span>道具</span>
                <div class="binding-values">
                  <span v-for="prop in selectedProps" :key="prop.id" class="binding-chip removable">
                    <button class="chip-label" title="定位道具素材节点" @click="focusAssetOnCanvas('prop', prop.id)">
                      {{ prop.name || '未命名道具' }}
                    </button>
                    <button class="chip-remove" title="解除道具绑定" @click="unbindSelected('prop', prop.id)">×</button>
                  </span>
                  <em v-if="selectedProps.length === 0">未绑定道具</em>
                </div>
              </div>
              <p class="binding-tip">也可以从画布素材节点右侧圆点拖线到镜头，拖线绑定与这里双向同步。</p>
            </div>
          </div>

          <div class="inspector-actions">
            <button class="tb-btn primary wide" @click="openSelectedInEditor">
              <span v-html="getIconSvg('edit', 15)" />
              <span>在创作页继续编辑</span>
            </button>
            <p class="inspector-note">这里的修改会直接写回项目分镜；画布只额外保存节点位置、连线和视口。</p>
          </div>
        </template>

        <template v-else-if="selectedAssetNode">
          <div class="inspector-head">
            <div>
              <span class="inspector-kicker">参考素材 · {{ selectedAssetTypeLabel }}</span>
              <h3>{{ selectedAssetInfo?.name || '素材不存在' }}</h3>
            </div>
            <button class="inspector-close" title="取消选中" @click="canvas.selectNode(null)">
              <span v-html="getIconSvg('close', 15)" />
            </button>
          </div>

          <div v-if="selectedAssetInfo" class="asset-detail-card">
            <div class="asset-detail-thumb" :class="`type-${selectedAssetNode.data?.assetType}`">
              <img
                v-if="selectedAssetImage && !assetImageErrors[selectedAssetNode.id]"
                :src="selectedAssetImage"
                alt=""
                @error="markAssetImageError(selectedAssetNode.id)"
              />
              <span v-else v-html="getIconSvg(selectedAssetIcon, 28)" />
            </div>
            <div class="asset-detail-meta">
              <span class="meta-pill">{{ selectedAssetTypeLabel }}</span>
              <strong>{{ selectedAssetInfo.name || '未命名素材' }}</strong>
              <p>{{ selectedAssetInfo.description || selectedAssetInfo.appearance || selectedAssetInfo.environment || '暂无描述' }}</p>
              <div v-if="selectedAssetTags.length > 0" class="asset-tags">
                <span v-for="tag in selectedAssetTags" :key="tag">{{ tag }}</span>
              </div>
            </div>
          </div>

          <div v-else class="tips-card">
            <div class="card-title"><span>素材已不存在</span></div>
            <p>它可能已在素材库中被删除。断开连线即可清理，或先在素材库重新创建。</p>
          </div>

          <div class="binding-card">
            <div class="card-title">
              <span>已绑定镜头</span>
              <small>{{ selectedAssetShots.length }} 镜</small>
            </div>
            <div v-if="selectedAssetShots.length === 0" class="list-empty">
              还没有镜头绑定它。从该节点右侧圆点拖线到镜头即可绑定。
            </div>
            <button
              v-for="shot in selectedAssetShots"
              :key="shot.id"
              class="shot-list-item"
              @click="focusShot(shot.id)"
            >
              <span class="shot-list-index">{{ episodeShots.findIndex((item) => item.id === shot.id) + 1 }}</span>
              <span class="shot-list-text">
                <strong>{{ shot.title || '未命名镜头' }}</strong>
                <em>{{ shot.prompt || shot.dialogue || '暂无画面描述' }}</em>
              </span>
              <span class="shot-list-status" :class="`status-${shot.status}`">{{ statusText(shot.status) }}</span>
            </button>
          </div>

          <p class="inspector-note">参考绑定会参与静帧和视频生成时的角色/场景/道具参考；从镜头属性里点 × 可解除绑定。</p>
        </template>

        <template v-else>
          <div class="inspector-head">
            <div>
              <span class="inspector-kicker">本集概览</span>
              <h3>{{ currentEpisodeMeta?.title || `第 ${episode} 集` }}</h3>
            </div>
          </div>

          <div class="overview-stats">
            <div class="stat-card">
              <strong>{{ episodeShots.length }}</strong>
              <span>镜头总数</span>
            </div>
            <div class="stat-card">
              <strong>{{ completedCount }}</strong>
              <span>已完成</span>
            </div>
            <div class="stat-card">
              <strong>{{ episodeDuration }}s</strong>
              <span>总时长</span>
            </div>
          </div>

          <button class="tb-btn primary wide" @click="handleAddShot">
            <span v-html="getIconSvg('plus', 15)" />
            <span>添加镜头到本集</span>
          </button>

          <div class="shot-list-card">
            <div class="card-title">
              <span>镜头快速定位</span>
              <small>{{ episodeShots.length }} 项</small>
            </div>
            <div v-if="episodeShots.length === 0" class="list-empty">本集暂无镜头</div>
            <button
              v-for="(shot, idx) in episodeShots"
              :key="shot.id"
              class="shot-list-item"
              @click="focusShot(shot.id)"
            >
              <span class="shot-list-index">{{ idx + 1 }}</span>
              <span class="shot-list-text">
                <strong>{{ shot.title || `镜头 ${idx + 1}` }}</strong>
                <em>{{ shot.prompt || shot.dialogue || '暂无画面描述' }}</em>
              </span>
              <span class="shot-list-status" :class="`status-${shot.status}`">{{ statusText(shot.status) }}</span>
            </button>
          </div>

          <div class="tips-card">
            <div class="card-title"><span>画布说明</span></div>
            <p>节点只引用项目里的分镜，不复制分镜内容。在创作页增删镜头后，画布会自动补齐或清理节点，并把顺序连线重新接好。</p>
            <p>支持导出 JSON Canvas（.canvas）给 Obsidian Canvas 等工具；导入只合并分镜节点位置和素材节点，顺序与参考连线仍按分镜数据重新生成。</p>
            <p>拖动调整位置后会自动保存；切换剧集会自动加载该集独立画布。</p>
          </div>
        </template>
      </aside>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { VueFlow, Background, Controls, MiniMap, type Connection, type VueFlowInstance } from '@xyflow/vue'
import '@xyflow/vue/style.css'
import ShotNode from '../components/canvas/ShotNode.vue'
import AssetNode from '../components/canvas/AssetNode.vue'
import ReferenceEdge from '../components/canvas/ReferenceEdge.vue'
import { useShortDramaStore } from '../stores/shortDrama'
import { useCanvasStore } from '../stores/canvas'
import { useAssetLibraryStore } from '../stores/assetLibrary'
import { useSettingsStore } from '../stores/settings'
import { getIconSvg } from '../assets/icons'
import { toast } from '../lib/toast'
import { API_BASE_URL, apiFetch } from '../lib/api-base'
import { resolveMediaUrl } from '../api/http'
import { getGenerationPreflight } from '../lib/api-services'
import { getGenerationService } from '../services/generationService'
import { useShotGeneration, type GenerationShot } from '../composables/useShotGeneration'
import { ASSET_NODE_HEIGHT, ASSET_NODE_WIDTH, type AssetType, type CanvasFlowEdge, type CanvasFlowNode } from '../canvas/types'
import { assetNodeId } from '../canvas/ops'
import { exportJsonCanvas, importJsonCanvas } from '../canvas/jsoncanvas'
import type { GenerationStatus, Shot } from '../types'

const router = useRouter()
const drama = useShortDramaStore()
const canvas = useCanvasStore()
const assetLibrary = useAssetLibraryStore()
const settingsStore = useSettingsStore()
const generationService = getGenerationService()
const KLING_KEY_SESSION = 'youhui_kling_api_key_session'

const flowInstance = ref<VueFlowInstance | null>(null)
const stageRef = ref<HTMLElement | null>(null)
const importInputRef = ref<HTMLInputElement | null>(null)
const viewReady = ref(false)
let viewApplied = false
const ASSET_DRAG_MIME = 'application/youhui-canvas-asset'

const episode = computed(() => drama.currentEpisode || 1)
const episodes = computed(() => {
  const list = drama.project.episodes || []
  return list.length > 0 ? list : [{ index: 1, title: '第 1 集', summary: '', updatedAt: 0 }]
})
const episodeShots = computed(() => drama.episodeShots)
const currentEpisodeMeta = computed(() => drama.getEpisodeMeta(episode.value))
const episodeDuration = computed(() => episodeShots.value.reduce((sum, shot) => sum + Number(shot.duration || 0), 0))
const completedCount = computed(() => episodeShots.value.filter((shot) => shot.status === 'success').length)

const nodesModel = computed<CanvasFlowNode[]>({
  get: () => canvas.flowNodes,
  set: (value) => {
    canvas.flowNodes = value
  },
})
const edgesModel = computed<CanvasFlowEdge[]>({
  get: () => canvas.flowEdges,
  set: (value) => {
    canvas.flowEdges = value
  },
})

const selectedShot = computed<Shot | null>(() => {
  const node = canvas.selectedNode
  const shotId = node?.data?.shotId ? String(node.data.shotId) : ''
  if (!shotId) return null
  return drama.shots.find((shot) => shot.id === shotId) || null
})
const selectedEpisodeIndex = computed(() => {
  if (!selectedShot.value) return -1
  return episodeShots.value.findIndex((shot) => shot.id === selectedShot.value?.id)
})
const selectedCharacters = computed<any[]>(() => {
  const ids = selectedShot.value?.characterIds || []
  return ids
    .map((id) => assetLibrary.getCharacter(id))
    .filter(Boolean)
})
const selectedScene = computed<any>(() => {
  const sceneId = selectedShot.value?.sceneId
  if (!sceneId) return null
  return assetLibrary.getScene(sceneId) || null
})
const selectedProps = computed<any[]>(() => {
  const ids = selectedShot.value?.propIds || []
  return ids
    .map((id) => assetLibrary.getProp(id))
    .filter(Boolean)
})
const selectedLegacySceneName = computed(() => {
  const shot = selectedShot.value
  if (!shot) return ''
  return shot.scene && shot.scene !== '未指定' ? shot.scene : ''
})

/* ========== P2-2 素材参考节点：角色 / 场景 / 道具 ========== */

interface AssetPanelItem {
  id: string
  type: AssetType
  name: string
  image: string
  desc: string
  icon: string
  errKey: string
}

const assetTab = ref<AssetType>('character')
const assetQuery = ref('')
const assetImageErrors = ref<Record<string, boolean>>({})

const assetPanelTabs = computed(() => [
  { type: 'character' as AssetType, label: '角色', total: assetLibrary.characters.length },
  { type: 'scene' as AssetType, label: '场景', total: assetLibrary.scenes.length },
  { type: 'prop' as AssetType, label: '道具', total: assetLibrary.props.length },
])
const assetTabLabel = computed(() => {
  if (assetTab.value === 'scene') return '场景'
  if (assetTab.value === 'prop') return '道具'
  return '角色'
})

function assetTypeLabel(assetType: AssetType): string {
  if (assetType === 'scene') return '场景'
  if (assetType === 'prop') return '道具'
  return '角色'
}

function assetTypeIcon(assetType: AssetType): string {
  if (assetType === 'scene') return 'image'
  if (assetType === 'prop') return 'package'
  return 'user'
}

function resolveAssetInfo(assetType: AssetType, assetId: string): any {
  if (!assetId) return null
  if (assetType === 'scene') return assetLibrary.getScene(assetId) || null
  if (assetType === 'prop') return assetLibrary.getProp(assetId) || null
  return assetLibrary.getCharacter(assetId) || null
}

function resolveAssetImage(assetType: AssetType, item: any): string {
  if (!item) return ''
  let raw: string
  if (assetType === 'character') {
    raw = item.avatar || item.referenceImages?.[0] || item.threeViewImage || item.imageUrl || item.imagePath || ''
  } else if (assetType === 'scene') {
    raw = item.conceptImage || item.referenceImages?.[0] || item.imageUrl || item.imagePath || ''
  } else {
    raw = item.image || item.referenceImages?.[0] || item.imageUrl || ''
  }
  return raw ? resolveMediaUrl(String(raw)) : ''
}

function resolveAssetDesc(assetType: AssetType, item: any): string {
  if (!item) return ''
  const text = assetType === 'scene'
    ? item.description || item.environment || ''
    : (assetType === 'prop'
      ? item.description || item.category || ''
      : item.description || item.appearance || '')
  const value = String(text || '').trim()
  if (value) return value
  const tags = Array.isArray(item.tags) ? item.tags.join(' / ') : ''
  return tags
}

const assetPanelItems = computed<AssetPanelItem[]>(() => {
  const type = assetTab.value
  const list: any[] = type === 'scene'
    ? assetLibrary.scenes
    : (type === 'prop' ? assetLibrary.props : assetLibrary.characters)
  return list.map((item: any) => ({
    id: String(item.id),
    type,
    name: String(item.name || '未命名素材'),
    image: resolveAssetImage(type, item),
    desc: resolveAssetDesc(type, item),
    icon: assetTypeIcon(type),
    errKey: `${type}:${item.id}`,
  }))
})

const filteredAssetItems = computed(() => {
  const q = assetQuery.value.toLowerCase()
  if (!q) return assetPanelItems.value
  return assetPanelItems.value.filter((item) => (
    item.name.toLowerCase().includes(q)
    || item.desc.toLowerCase().includes(q)
  ))
})

function markAssetImageError(key: string) {
  assetImageErrors.value = { ...assetImageErrors.value, [key]: true }
}

const selectedAssetNode = computed(() => (
  canvas.selectedNode && canvas.selectedNode.type === 'asset' ? canvas.selectedNode : null
))
const selectedAssetId = computed(() => String(selectedAssetNode.value?.data?.assetId || ''))
const selectedAssetType = computed<AssetType>(() => (
  (selectedAssetNode.value?.data?.assetType as AssetType) || 'character'
))
const selectedAssetTypeLabel = computed(() => assetTypeLabel(selectedAssetType.value))
const selectedAssetIcon = computed(() => assetTypeIcon(selectedAssetType.value))
const selectedAssetInfo = computed<any>(() => resolveAssetInfo(selectedAssetType.value, selectedAssetId.value))
const selectedAssetImage = computed(() => resolveAssetImage(selectedAssetType.value, selectedAssetInfo.value))
const selectedAssetTags = computed<string[]>(() => {
  const tags = selectedAssetInfo.value?.tags
  return Array.isArray(tags) ? tags.map((tag: any) => String(tag)).filter(Boolean) : []
})
const selectedAssetShots = computed<Shot[]>(() => {
  const id = selectedAssetId.value
  if (!id) return []
  const type = selectedAssetType.value
  return episodeShots.value.filter((shot) => {
    if (type === 'character') return (shot.characterIds || []).includes(id)
    if (type === 'scene') return shot.sceneId === id
    return (shot.propIds || []).includes(id)
  })
})

/* ========== 画布内生成：复用 ShortDrama 的单镜生成链路 ========== */

const selectedVideoUrl = computed(() => {
  const shot = selectedShot.value as any
  if (!shot) return ''
  const raw = shot.outputUrl || shot.resultUrl || shot.outputPath || shot.video_path || ''
  return raw ? resolveMediaUrl(String(raw)) : ''
})

const selectedStillUrl = computed(() => {
  const shot = selectedShot.value as any
  if (!shot) return ''
  const raw = shot.stillUrl || shot.firstFrame || ''
  return raw ? resolveMediaUrl(String(raw)) : ''
})

const selectedStillConfirmed = computed(() => Boolean((selectedShot.value as any)?.stillConfirmed))

const hasUsableStartFrame = computed(() => {
  const shot = selectedShot.value as any
  if (!shot) return false
  if (shot.stillConfirmed && (shot.stillUrl || shot.firstFrame)) return true
  return Boolean(shot.firstFrame && String(shot.firstFrame).trim())
})

const currentModelId = computed(
  () => settingsStore.settings.defaultModel || localStorage.getItem('youhui_model') || 'minimax-h3-local',
)

const selectedModelLabel = computed(() => {
  const model = settingsStore.models.find((item: any) => item.id === currentModelId.value)
  return model?.name || currentModelId.value
})

const stillLoading = ref(false)

const generationShots = computed<GenerationShot[]>(() => drama.shots as unknown as GenerationShot[])
const generationActiveShot = computed<GenerationShot | undefined>(() =>
  selectedShot.value ? (selectedShot.value as unknown as GenerationShot) : undefined,
)
const generationActiveIndex = computed(() => {
  const shot = selectedShot.value
  if (!shot) return -1
  return drama.shots.findIndex((item) => item.id === shot.id)
})

const {
  isGenerating: generationSubmitting,
  generateShot: runGenerateShot,
} = useShotGeneration<GenerationShot>({
  shots: generationShots,
  activeShot: generationActiveShot,
  activeShotIndex: generationActiveIndex,
  getCharacter: (id: string) => assetLibrary.getCharacter(id),
  getScene: (id: string) => assetLibrary.getScene(id),
  getProp: (id: string) => assetLibrary.getProp(id),
  settings: () => settingsStore.settings as any,
  selectedModelId: () => currentModelId.value,
  klingApiKey: () => {
    try {
      return sessionStorage.getItem(KLING_KEY_SESSION) || ''
    } catch {
      return ''
    }
  },
  frameRelayEnabled: () => false,
  requireStill: () => true,
  getStoryMemory: () => drama.storyMemoryBefore(drama.currentEpisode),
  updateShot: (index: number, patch: Record<string, unknown>) => {
    if (index < 0) return
    drama.updateShot(index, patch as any)
    drama.save()
  },
  notify: (message: string) => toast.show(message),
})

const generationBusy = computed(() => {
  const status = selectedShot.value?.status
  return generationSubmitting.value || status === 'generating' || status === 'waiting'
})

const canStartGenerate = computed(() => {
  const shot = selectedShot.value
  if (!shot || !shot.prompt || !shot.prompt.trim()) return false
  if (generationBusy.value) return false
  return hasUsableStartFrame.value
})

const generateHint = computed(() => {
  const shot = selectedShot.value
  if (!shot) return ''
  if (generationBusy.value) return '任务已提交，进度会实时同步到画布节点和右侧属性。'
  if (!shot.prompt || !shot.prompt.trim()) return '先在画面提示词里写清内容，再出静帧。'
  if (!hasUsableStartFrame.value) return '先「出静帧」并点「确认这帧」，再开拍，避免白花视频生成费用。'
  return `将使用 ${selectedModelLabel.value} 生成 ${shot.duration || 5}s 视频。`
})

function isLocalModel(modelId: string): boolean {
  const hit = settingsStore.models.find((model: any) => model.id === modelId)
  if (hit) return hit.type === 'local'
  return Boolean(modelId) && !modelId.toLowerCase().includes('cloud')
}

function stillReferenceImages(shot: Shot): string[] {
  const ids = shot.characterIds || []
  const refs: string[] = []
  for (const id of ids) {
    const character: any = assetLibrary.getCharacter(id)
    if (!character) continue
    for (const image of character.referenceImages || []) {
      if (image && !refs.includes(image)) refs.push(image)
      if (refs.length >= 3) return refs
    }
  }
  return refs
}

async function makeStill() {
  const shot = selectedShot.value
  if (!shot) return
  if (stillLoading.value) return
  const prompt = (shot.consistencyPrompt || shot.prompt || '').trim()
  if (prompt.length < 4) {
    toast.warning('先写画面提示词', '至少写清楚画面主体和动作，再出静帧')
    return
  }
  const shotIndex = generationActiveIndex.value
  if (shotIndex < 0) return
  stillLoading.value = true
  try {
    const res = await apiFetch(API_BASE_URL + '/still', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        prompt,
        ratio: (shot.resolution || '9:16').includes('9:16') ? '9:16' : '16:9',
        size: '2K',
        name: shot.title || `shot${selectedEpisodeIndex.value + 1}`,
        images: stillReferenceImages(shot),
      }),
      timeout: 180000,
    })
    const data = await res.json().catch(() => null)
    if (!res.ok || !data?.success) {
      toast.error('静帧生成失败', data?.detail || '稍后再试')
      return
    }
    const localUrl = resolveMediaUrl(data.url)
    drama.updateShot(shotIndex, {
      stillUrl: localUrl,
      stillRemoteUrl: data.remote_url || '',
      stillConfirmed: false,
      firstFrame: localUrl,
    } as any)
    drama.save()
    toast.success('静帧已生成', '满意的话点「确认这帧」，再开拍')
  } catch (error: any) {
    toast.error('静帧生成失败', error?.message || '请检查后端或模型配置')
  } finally {
    stillLoading.value = false
  }
}

function confirmStill() {
  const shot = selectedShot.value
  const index = generationActiveIndex.value
  if (!shot || index < 0 || !selectedStillUrl.value) return
  drama.updateShot(index, {
    stillConfirmed: true,
    firstFrame: selectedStillUrl.value,
  } as any)
  drama.save()
  toast.success('这帧已确认', '现在可以生成视频了')
}

async function generateSelected() {
  const shot = selectedShot.value
  if (!shot) return
  if (!shot.prompt || !shot.prompt.trim()) {
    toast.warning('先写画面提示词', '没有提示词无法生成')
    return
  }
  if (!canStartGenerate.value) {
    toast.warning('还差一步', generateHint.value)
    return
  }
  const modelId = currentModelId.value
  if (isLocalModel(modelId)) {
    try {
      const preflight = await getGenerationPreflight({
        modelId,
        resolution: shot.resolution || settingsStore.settings.defaultResolution || '480p',
        duration: Number(shot.duration) || 5,
      })
      if (preflight && preflight.ready === false && (preflight.blockers?.length || 0) > 0) {
        const blockerText = preflight.blockers
          .map((blocker: any) => (typeof blocker === 'string' ? blocker : blocker.message || blocker.reason || '预检未通过'))
          .join('\n')
        if (!window.confirm(`本地模型预检提示：\n${blockerText}\n\n仍要继续生成吗？`)) return
      }
    } catch {
      // 预检接口失败不阻断正常生成
    }
  }
  await runGenerateShot()
}

async function openSelectedVideo() {
  const url = selectedVideoUrl.value
  if (!url) return
  try {
    window.open(url, '_blank', 'noopener,noreferrer')
  } catch {
    toast.show('无法打开视频链接，请在创作页预览')
  }
}

/** 画布停留期间同步 generationService 的任务状态到对应镜头 */
let dramaSaveTimer: ReturnType<typeof setTimeout> | null = null

function scheduleDramaSave(delay = 1200) {
  if (dramaSaveTimer) clearTimeout(dramaSaveTimer)
  dramaSaveTimer = setTimeout(() => {
    dramaSaveTimer = null
    drama.save()
  }, delay)
}

function saveDramaNow() {
  if (dramaSaveTimer) {
    clearTimeout(dramaSaveTimer)
    dramaSaveTimer = null
  }
  drama.save()
}

watch(
  () => generationService.tasksRef.value,
  (tasks) => {
    tasks.forEach((task, taskId) => {
      const shotIndex = drama.shots.findIndex((shot) => shot.taskId === taskId)
      if (shotIndex < 0) return
      const current = drama.shots[shotIndex]

      if (task.status === 'waiting' || task.status === 'generating') {
        if (current.status !== task.status || current.progress !== task.progress) {
          drama.updateShot(shotIndex, { status: task.status, progress: task.progress } as any)
          scheduleDramaSave()
        }
        return
      }

      if (task.status === 'success' && task.result) {
        const url = task.result.url || ''
        const localPath = task.result.local_path || ''
        if (current.status !== 'success' || (url && current.outputUrl !== url)) {
          drama.updateShot(shotIndex, {
            status: 'success',
            progress: 100,
            outputUrl: url,
            outputPath: localPath,
            resultUrl: url,
            error: undefined,
          } as any)
          saveDramaNow()
          toast.success(`镜 ${shotIndex + 1} 生成完成`, '成片已同步到画布节点')
        }
        return
      }

      if (task.status === 'error') {
        const errText = task.error || task.message || '生成失败'
        if (current.status !== 'error' || current.error !== errText) {
          drama.updateShot(shotIndex, { status: 'error', error: errText } as any)
          saveDramaNow()
          toast.error(`镜 ${shotIndex + 1} 生成失败`, errText)
        }
        return
      }

      if (task.status === 'cancelled' && current.status !== 'cancelled') {
        drama.updateShot(shotIndex, { status: 'cancelled' } as any)
        saveDramaNow()
      }
    })
  },
  { deep: true },
)

const saveStateText = computed(() => {
  if (canvas.saving) return '保存中…'
  if (canvas.dirty) return '有改动，稍后自动保存'
  if (canvas.savedLocally) return '后端未连接，已保存到本地缓存'
  if (canvas.offline) return '后端未连接，使用本地缓存'
  if (canvas.lastSavedAt) return '已保存'
  return '新画布'
})
const saveStateClass = computed(() => ({
  saving: canvas.saving,
  dirty: canvas.dirty,
  offline: canvas.offline || canvas.savedLocally,
}))

function countShotsOfEpisode(ep: number): number {
  return drama.shots.filter((shot) => (shot.episode || 1) === ep).length
}

function statusText(status: GenerationStatus | string | undefined): string {
  const map: Record<string, string> = {
    idle: '待生成',
    waiting: '排队中',
    generating: '生成中',
    success: '已完成',
    error: '失败',
    cancelled: '已取消',
  }
  return map[status || 'idle'] || '待生成'
}

function clampNumber(raw: string, min: number, max: number, fallback: number): number {
  const value = Number(raw)
  if (!Number.isFinite(value)) return fallback
  return Math.min(max, Math.max(min, Math.round(value)))
}

function goCreate() {
  router.push('/create')
}

async function loadCurrentCanvas() {
  viewApplied = false
  viewReady.value = false
  await canvas.load(
    drama.project.id,
    episode.value,
    episodeShots.value,
    drama.project.title || '项目画布',
  )
  await nextTick()
  applyInitialView()
}

function applyInitialView() {
  if (viewApplied) return
  const instance = flowInstance.value
  const doc = canvas.doc
  if (!instance || !doc) return
  viewApplied = true
  if (doc.nodes.length === 0) {
    viewReady.value = true
    return
  }
  const viewport = doc.viewport
  const hasCustomViewport = viewport && (viewport.x !== 0 || viewport.y !== 0 || viewport.zoom !== 1)
  if (canvas.initialView === 'viewport' && hasCustomViewport) {
    instance.setViewport(viewport)
  } else {
    instance.fitView({ padding: 0.16, duration: 0 })
  }
  setTimeout(() => {
    viewReady.value = true
  }, 120)
}

function onFlowInit(instance: VueFlowInstance) {
  flowInstance.value = instance
  applyInitialView()
}

function onNodeClick(payload: { node: { id: string } }) {
  canvas.selectNode(payload.node.id)
}

function onPaneClick() {
  canvas.selectNode(null)
}

function onNodeDoubleClick(payload: { node: { id: string } }) {
  canvas.selectNode(payload.node.id)
  openSelectedInEditor()
}

/* ========== P2-2 素材节点拖拽 / 连线绑定 ========== */

function assetSpawnPosition(offset = 0): { x: number; y: number } {
  const instance = flowInstance.value
  const rect = stageRef.value?.getBoundingClientRect()
  if (!instance || !rect) return { x: 0, y: -240 + offset }
  const point = instance.screenToFlowPosition({
    x: rect.left + rect.width / 2,
    y: rect.top + rect.height / 2,
  })
  const snap = (value: number) => Math.round(value / 8) * 8
  return {
    x: snap(point.x - ASSET_NODE_WIDTH / 2 + offset),
    y: snap(point.y - ASSET_NODE_HEIGHT / 2 + offset),
  }
}

function onAssetDragStart(event: DragEvent, item: AssetPanelItem) {
  if (!event.dataTransfer) return
  event.dataTransfer.setData(ASSET_DRAG_MIME, JSON.stringify({ type: item.type, id: item.id }))
  event.dataTransfer.effectAllowed = 'copy'
}

function onStageDragOver(event: DragEvent) {
  const types = event.dataTransfer?.types?.includes(ASSET_DRAG_MIME)
  if (!types) return
  event.preventDefault()
  if (event.dataTransfer) event.dataTransfer.dropEffect = 'copy'
}

function onAssetDrop(event: DragEvent) {
  const raw = event.dataTransfer?.getData(ASSET_DRAG_MIME)
  if (!raw) return
  event.preventDefault()
  let payload: { type?: string; id?: string } | null
  try {
    payload = JSON.parse(raw)
  } catch {
    return
  }
  const assetType = payload?.type as AssetType | undefined
  const assetId = String(payload?.id || '')
  if (!assetType || !assetId || !['character', 'scene', 'prop'].includes(assetType)) return
  const instance = flowInstance.value
  if (!instance) return
  const point = instance.screenToFlowPosition({ x: event.clientX, y: event.clientY })
  const snap = (value: number) => Math.round(value / 8) * 8
  addAssetAt(assetType, assetId, {
    x: snap(point.x - ASSET_NODE_WIDTH / 2),
    y: snap(point.y - ASSET_NODE_HEIGHT / 2),
  })
}

function addAssetAt(assetType: AssetType, assetId: string, position: { x: number; y: number }) {
  const existed = Boolean(canvas.doc?.nodes.some((node) => node.id === assetNodeId(assetType, assetId)))
  const nodeId = canvas.addAssetNode(assetType, assetId, position)
  if (!nodeId) return
  if (existed) {
    toast.success('该素材已在画布上', '已为你定位到对应节点')
    focusAssetOnCanvas(assetType, assetId)
    return
  }
  canvas.reconcileShotsSilent(episodeShots.value)
  toast.success(`已添加${assetTypeLabel(assetType)}素材`, '拖右侧圆点到镜头即可绑定参考')
}

function addAssetToCanvas(item: AssetPanelItem) {
  const assetCount = canvas.doc?.nodes.filter((node) => node.type === 'asset').length || 0
  const offset = (assetCount % 5) * 24
  addAssetAt(item.type, item.id, assetSpawnPosition(offset))
}

function isValidConnection(connection: any): boolean {
  const source = String(connection?.source || '')
  const target = String(connection?.target || '')
  const sourceIsAsset = source.startsWith('asset:')
  const targetIsAsset = target.startsWith('asset:')
  if (sourceIsAsset && target.startsWith('shot:')) return true
  if (targetIsAsset && source.startsWith('shot:')) return true
  return false
}

function onConnect(connection: Connection) {
  if (!connection || !isValidConnection(connection)) return
  const sourceIsAsset = String(connection.source).startsWith('asset:')
  const assetNodeIdValue = sourceIsAsset ? connection.source : connection.target
  const shotNodeIdValue = sourceIsAsset ? connection.target : connection.source
  const assetNode = canvas.doc?.nodes.find((node) => node.id === assetNodeIdValue && node.type === 'asset')
  const shotNode = canvas.doc?.nodes.find((node) => node.id === shotNodeIdValue && node.type === 'shot')
  if (!assetNode || !shotNode) return
  const assetType = assetNode.data?.assetType as AssetType
  const assetId = String(assetNode.data?.assetId || '')
  const shotId = String(shotNode.data?.shotId || '')
  const shotIndex = drama.shots.findIndex((item) => item.id === shotId)
  if (shotIndex < 0 || !assetId) return

  const shot = drama.shots[shotIndex]
  const assetInfo = resolveAssetInfo(assetType, assetId)
  if (assetType === 'character') {
    const ids = shot.characterIds || []
    if (!ids.includes(assetId)) {
      drama.updateShot(shotIndex, { characterIds: [...ids, assetId] } as any)
    }
  } else if (assetType === 'scene') {
    if (shot.sceneId !== assetId) {
      drama.updateShot(shotIndex, {
        sceneId: assetId,
        scene: assetInfo?.name || shot.scene || '未指定',
      } as any)
    }
  } else {
    const ids = shot.propIds || []
    if (!ids.includes(assetId)) {
      drama.updateShot(shotIndex, { propIds: [...ids, assetId] } as any)
    }
  }
  drama.save()

  const result = canvas.setReferenceEdge(assetType, assetId, shotId)
  if (result === 'missing') {
    toast.warning('无法创建参考连线', '请确认素材节点和镜头都还在画布上')
    return
  }
  const shotLabel = `镜 ${episodeShots.value.findIndex((item) => item.id === shotId) + 1}`
  toast.success(`已绑定${assetTypeLabel(assetType)}参考`, `${assetInfo?.name || assetTypeLabel(assetType)} → ${shotLabel}`)
}

function unbindSelected(assetType: AssetType, assetId: string) {
  const shot = selectedShot.value
  if (!shot) return
  const shotIndex = drama.shots.findIndex((item) => item.id === shot.id)
  if (shotIndex < 0) return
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
  canvas.removeReferenceEdge(assetType, assetId, shot.id)
  toast.show(`已解除${assetTypeLabel(assetType)}绑定`)
}

function focusAssetOnCanvas(assetType: AssetType, assetId: string) {
  if (!canvas.doc) return
  let node = canvas.doc.nodes.find((item) => (
    item.type === 'asset' && item.data?.assetType === assetType && item.data?.assetId === assetId
  ))
  if (!node) {
    const assetCount = canvas.doc.nodes.filter((item) => item.type === 'asset').length || 0
    const id = canvas.addAssetNode(assetType, assetId, assetSpawnPosition((assetCount % 5) * 24))
    if (!id) return
    canvas.reconcileShotsSilent(episodeShots.value)
    node = canvas.doc.nodes.find((item) => item.id === id)
  }
  if (!node) return
  canvas.selectNode(node.id)
  const target = node
  const center = () => {
    flowInstance.value?.setCenter(
      target.position.x + target.width / 2,
      target.position.y + target.height / 2,
      { zoom: 1, duration: 300 },
    )
  }
  center()
  setTimeout(center, 80)
}

function onNodeDragStart() {
  canvas.beginDrag()
}

function onNodeDragStop() {
  canvas.endDrag()
}

function onMoveEnd(payload: { viewport: { x: number; y: number; zoom: number } }) {
  if (!viewReady.value) return
  canvas.setViewport(payload.viewport)
}

async function onEpisodeChange(raw: string) {
  const nextEpisode = Number(raw)
  if (!Number.isFinite(nextEpisode) || nextEpisode === episode.value) return
  await canvas.flush()
  drama.setCurrentEpisode(nextEpisode)
  drama.save()
  await loadCurrentCanvas()
}

async function saveNow() {
  const result = await canvas.save(true)
  if (result === 'remote') {
    toast.success('画布已保存')
  } else if (result === 'local') {
    toast.warning('后端暂不可用，画布已保存到本地缓存')
  } else if (result === 'conflict') {
    toast.error('画布保存冲突', canvas.error || '画布已在其他地方更新，请刷新后再试')
  }
}

function triggerImportCanvas() {
  importInputRef.value?.click()
}

function safeFileBase(name: string): string {
  return (name || '').replace(/[\\/:*?"<>|]/g, '_').trim() || '柚绘画布'
}

function exportCanvasFile() {
  const doc = canvas.doc
  if (!doc) {
    toast.warning('画布还没有加载完成')
    return
  }
  const payload = exportJsonCanvas(doc, {
    shots: episodeShots.value,
    assetLabel: (assetType, assetId) => {
      const info = resolveAssetInfo(assetType, assetId)
      return info?.name ? String(info.name) : ''
    },
  })
  const blob = new Blob([JSON.stringify(payload, null, 2)], {
    type: 'application/json;charset=utf-8',
  })
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = `${safeFileBase(drama.project.title)}_第${episode.value}集.canvas`
  document.body.appendChild(link)
  link.click()
  link.remove()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
  toast.success('已导出 JSON Canvas', `包含 ${payload.nodes.length} 个节点、${payload.edges.length} 条连线`)
}

async function onImportFileChange(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file || !canvas.doc) return
  if (file.size > 1_500_000) {
    toast.error('文件过大', 'JSON Canvas 文件不能超过 1.5MB')
    return
  }
  let text: string
  try {
    text = await file.text()
  } catch {
    toast.error('读取文件失败', '请确认文件仍在本机且可读取')
    return
  }
  try {
    const result = importJsonCanvas(text, canvas.doc, episodeShots.value)
    const changed = canvas.importLayout(result.document)
    if (changed) {
      toast.success('已导入 JSON Canvas', `识别 ${result.stats.shotNodes} 个分镜、${result.stats.assetNodes} 个素材`)
      await nextTick()
      setTimeout(() => {
        flowInstance.value?.fitView({ padding: 0.16, duration: 300 })
      }, 60)
    } else {
      toast.warning('画布布局没有变化', `识别 ${result.stats.shotNodes} 个分镜、${result.stats.assetNodes} 个素材`)
    }
    if (result.warnings.length > 0) {
      toast.warning('部分节点已跳过', result.warnings.slice(0, 2).join('；'))
    }
  } catch (error: any) {
    toast.error('导入失败', error?.message || '请检查文件格式')
  }
}

async function handleAddShot() {
  drama.addShot()
  drama.save()
  await nextTick()
  canvas.reconcileShots(episodeShots.value)
  const last = episodeShots.value[episodeShots.value.length - 1]
  if (last) canvas.selectShotById(last.id)
  toast.success(`已添加第 ${episodeShots.value.length} 个镜头`)
  await nextTick()
  setTimeout(() => {
    flowInstance.value?.fitView({ padding: 0.16, duration: 300 })
  }, 60)
}

async function handleAutoLayout() {
  canvas.autoLayout(episodeShots.value)
  await nextTick()
  setTimeout(() => {
    flowInstance.value?.fitView({ padding: 0.16, duration: 300 })
  }, 60)
}

function handleFitView() {
  flowInstance.value?.fitView({ padding: 0.16, duration: 300 })
}

function handleUndo() {
  if (canvas.undo()) canvas.reconcileShotsSilent(episodeShots.value)
}

function handleRedo() {
  if (canvas.redo()) canvas.reconcileShotsSilent(episodeShots.value)
}

function focusShot(shotId: string) {
  canvas.selectShotById(shotId)
  const node = canvas.doc?.nodes.find((item) => item.type === 'shot' && item.data?.shotId === shotId)
  if (!node) return
  flowInstance.value?.setCenter(node.position.x + node.width / 2, node.position.y + node.height / 2, {
    zoom: 1,
    duration: 300,
  })
}

function patchSelected(patch: Partial<Shot>) {
  const shot = selectedShot.value
  if (!shot) return
  const globalIndex = drama.shots.findIndex((item) => item.id === shot.id)
  if (globalIndex < 0) return
  drama.updateShot(globalIndex, patch)
  drama.save()
}

function openSelectedInEditor() {
  const shot = selectedShot.value
  if (!shot) return
  const globalIndex = drama.shots.findIndex((item) => item.id === shot.id)
  if (globalIndex >= 0) {
    drama.selectShot(globalIndex)
    drama.save()
  }
  void canvas.flush()
  router.push({ path: '/create', query: { shot: shot.id } })
}

function handleKeydown(event: KeyboardEvent) {
  const target = event.target as HTMLElement | null
  const isTyping = Boolean(target && ['INPUT', 'TEXTAREA', 'SELECT'].includes(target.tagName))
  const mod = event.ctrlKey || event.metaKey
  if (mod && event.key.toLowerCase() === 's') {
    event.preventDefault()
    void saveNow()
    return
  }
  if (isTyping) return
  if (mod && event.key.toLowerCase() === 'z') {
    event.preventDefault()
    if (event.shiftKey) handleRedo()
    else handleUndo()
  } else if (mod && event.key.toLowerCase() === 'y') {
    event.preventDefault()
    handleRedo()
  }
}

function handleBeforeUnload() {
  canvas.saveLocalSnapshot()
}

onMounted(async () => {
  window.addEventListener('keydown', handleKeydown)
  window.addEventListener('beforeunload', handleBeforeUnload)
  try {
    await generationService.recoverRunningTasks()
  } catch (error) {
    console.warn('[Canvas] 恢复生成任务失败:', error)
  }
  await loadCurrentCanvas()
  if (canvas.offline) {
    toast.warning('画布使用本地缓存', '后端未连接，布局会先保存在本机，恢复连接后自动保存')
  }
})

onBeforeUnmount(() => {
  window.removeEventListener('keydown', handleKeydown)
  window.removeEventListener('beforeunload', handleBeforeUnload)
  if (dramaSaveTimer) {
    clearTimeout(dramaSaveTimer)
    dramaSaveTimer = null
    drama.save()
  }
  canvas.saveLocalSnapshot()
  void canvas.flush()
})
</script>

<style scoped>
.canvas-page {
  height: 100%;
  min-height: 0;
  display: flex;
  flex-direction: column;
  background: var(--color-bg, #f7f5f0);
  color: var(--color-text, #2d332d);
}

.canvas-toolbar {
  height: 58px;
  flex-shrink: 0;
  display: flex;
  align-items: center;
  gap: 16px;
  padding: 0 16px;
  background: var(--color-bg-card, #fffefc);
  border-bottom: 1px solid var(--color-border, rgba(138, 174, 60, 0.15));
  box-shadow: var(--shadow-sm, 0 1px 3px rgba(45, 51, 45, 0.04));
  z-index: 10;
}

.import-file-input {
  display: none;
}

.toolbar-left {
  display: flex;
  align-items: center;
  gap: 12px;
  min-width: 0;
}

.toolbar-center {
  flex: 1;
  min-width: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 10px;
}

.toolbar-actions {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-shrink: 0;
}

.tb-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  height: 34px;
  padding: 0 12px;
  border-radius: 8px;
  border: 1px solid var(--color-border, rgba(138, 174, 60, 0.18));
  background: var(--color-bg-card, #fffefc);
  color: var(--color-text-secondary, #5a635a);
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  white-space: nowrap;
  transition: all 0.16s ease;
}

.tb-btn:hover:not(:disabled) {
  border-color: var(--color-primary, #8aae3c);
  color: var(--color-primary-dark, #6b8a2e);
  background: var(--color-primary-bg, #f0f5e6);
}

.tb-btn:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}

.tb-btn.primary {
  background: var(--color-primary, #8aae3c);
  border-color: var(--color-primary, #8aae3c);
  color: #fff;
}

.tb-btn.primary:hover:not(:disabled) {
  background: var(--color-primary-hover, #9bc04c);
  border-color: var(--color-primary-hover, #9bc04c);
  color: #fff;
}

.tb-btn.wide {
  width: 100%;
  height: 38px;
}

.back-btn {
  padding: 0 10px;
}

.canvas-title {
  display: flex;
  flex-direction: column;
  line-height: 1.25;
  min-width: 0;
  max-width: 220px;
}

.canvas-kicker {
  font-size: 10px;
  font-weight: 700;
  letter-spacing: 0.08em;
  color: var(--color-primary-dark, #6b8a2e);
  text-transform: uppercase;
}

.canvas-title strong {
  font-size: 13px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.episode-select {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  height: 34px;
  padding: 0 8px 0 10px;
  border-radius: 8px;
  border: 1px solid var(--color-border, rgba(138, 174, 60, 0.16));
  background: var(--color-bg-hover, #f5f3ee);
}

.episode-label {
  font-size: 11px;
  color: var(--color-text-muted, #6b7668);
}

.episode-select select {
  border: none;
  outline: none;
  background: transparent;
  color: var(--color-text, #2d332d);
  font-size: 12px;
  font-weight: 600;
  max-width: 170px;
  cursor: pointer;
}

.save-state {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 11px;
  color: var(--color-text-muted, #6b7668);
  white-space: nowrap;
}

.save-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: #7fae4a;
}

.save-state.dirty .save-dot { background: #e8a838; }
.save-state.saving .save-dot { background: #3c7eae; }
.save-state.offline .save-dot { background: #e8925a; }

.toolbar-divider {
  width: 1px;
  height: 16px;
  background: var(--color-border, rgba(138, 174, 60, 0.2));
}

.canvas-hint {
  font-size: 11px;
  color: var(--color-text-muted, #6b7668);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.canvas-body {
  flex: 1;
  min-height: 0;
  display: flex;
}

/* ========== 左侧参考素材面板 ========== */

.asset-panel {
  width: 228px;
  flex-shrink: 0;
  display: flex;
  flex-direction: column;
  min-height: 0;
  padding: 14px 12px 10px;
  background: var(--color-bg-card, #fffefc);
  border-right: 1px solid var(--color-border, rgba(138, 174, 60, 0.15));
}

.asset-panel-head {
  flex-shrink: 0;
  margin-bottom: 10px;
}

.panel-kicker {
  display: block;
  font-size: 10px;
  font-weight: 700;
  letter-spacing: 0.08em;
  color: var(--color-primary-dark, #6b8a2e);
}

.asset-panel-head strong {
  display: block;
  margin: 2px 0 4px;
  font-size: 15px;
  font-weight: 700;
  color: var(--color-text, #2d332d);
}

.asset-panel-head p {
  margin: 0;
  font-size: 10px;
  line-height: 1.5;
  color: var(--color-text-muted, #6b7668);
}

.asset-tabs {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 5px;
  flex-shrink: 0;
  margin-bottom: 8px;
}

.asset-tab {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 4px;
  height: 28px;
  padding: 0 4px;
  border-radius: 7px;
  border: 1px solid var(--color-border, rgba(138, 174, 60, 0.16));
  background: var(--color-bg, #f7f5f0);
  color: var(--color-text-secondary, #5a635a);
  font-size: 11px;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.15s ease;
}

.asset-tab small {
  font-size: 9px;
  font-weight: 500;
  opacity: 0.7;
}

.asset-tab:hover {
  border-color: var(--color-primary, #8aae3c);
}

.asset-tab.active {
  background: var(--color-primary-bg, #f0f5e6);
  border-color: var(--color-primary, #8aae3c);
  color: var(--color-primary-dark, #6b8a2e);
}

.asset-tab.tab-scene.active {
  background: rgba(79, 155, 184, 0.1);
  border-color: #4f9bb8;
  color: #367d98;
}

.asset-tab.tab-prop.active {
  background: rgba(210, 138, 79, 0.11);
  border-color: #d28a4f;
  color: #a4622f;
}

.asset-search {
  display: flex;
  align-items: center;
  gap: 6px;
  height: 30px;
  flex-shrink: 0;
  padding: 0 8px;
  margin-bottom: 8px;
  border-radius: 8px;
  border: 1px solid var(--color-border, rgba(138, 174, 60, 0.16));
  background: var(--color-bg, #f7f5f0);
  color: var(--color-text-muted, #6b7668);
}

.asset-search input {
  flex: 1;
  min-width: 0;
  border: none;
  outline: none;
  background: transparent;
  color: var(--color-text, #2d332d);
  font-size: 11px;
}

.asset-list {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding-right: 2px;
}

.asset-empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 6px;
  padding: 26px 8px;
  color: var(--color-text-muted, #6b7668);
  text-align: center;
}

.asset-empty p {
  margin: 0;
  font-size: 11px;
}

.asset-item {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 7px;
  border-radius: 9px;
  border: 1px solid transparent;
  background: var(--color-bg, #f7f5f0);
  cursor: grab;
  transition: border-color 0.15s ease, background 0.15s ease;
}

.asset-item:hover {
  border-color: var(--color-primary, #8aae3c);
  background: var(--color-primary-bg, #f0f5e6);
}

.asset-item:active {
  cursor: grabbing;
}

.asset-item-thumb {
  width: 36px;
  height: 36px;
  flex-shrink: 0;
  border-radius: 8px;
  overflow: hidden;
  display: flex;
  align-items: center;
  justify-content: center;
  background: linear-gradient(135deg, #eef4e2, #e8e4d8);
  color: rgba(107, 138, 46, 0.6);
}

.asset-item-scene .asset-item-thumb {
  background: linear-gradient(135deg, #e4f1f5, #e3e7e4);
  color: rgba(54, 125, 152, 0.65);
}

.asset-item-prop .asset-item-thumb {
  background: linear-gradient(135deg, #f7ecdf, #ede6da);
  color: rgba(164, 98, 47, 0.65);
}

.asset-item-thumb img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
}

.asset-item-meta {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.asset-item-meta strong {
  font-size: 11px;
  font-weight: 600;
  color: var(--color-text, #2d332d);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.asset-item-meta span {
  font-size: 9px;
  line-height: 1.35;
  color: var(--color-text-muted, #6b7668);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.asset-add {
  width: 24px;
  height: 24px;
  flex-shrink: 0;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border-radius: 6px;
  border: 1px solid var(--color-border, rgba(138, 174, 60, 0.18));
  background: var(--color-bg-card, #fffefc);
  color: var(--color-text-secondary, #5a635a);
  cursor: pointer;
  transition: all 0.15s ease;
}

.asset-add:hover {
  border-color: var(--color-primary, #8aae3c);
  background: var(--color-primary, #8aae3c);
  color: #fff;
}


.canvas-stage {
  position: relative;
  flex: 1;
  min-width: 0;
  min-height: 0;
  overflow: hidden;
  background-color: var(--color-bg, #f7f5f0);
  background-image: radial-gradient(circle at 1px 1px, rgba(138, 174, 60, 0.11) 1px, transparent 0);
  background-size: 24px 24px;
}

.canvas-flow {
  width: 100%;
  height: 100%;
}

.stage-heading {
  position: absolute;
  left: 16px;
  top: 14px;
  z-index: 6;
  max-width: min(440px, calc(100% - 220px));
  padding: 10px 14px;
  border-radius: 10px;
  border: 1px solid var(--color-border, rgba(138, 174, 60, 0.14));
  background: color-mix(in srgb, var(--color-bg-card, #fffefc) 90%, transparent);
  box-shadow: var(--shadow-sm, 0 1px 3px rgba(45, 51, 45, 0.04));
  backdrop-filter: blur(8px);
  pointer-events: none;
}

.stage-title-row {
  display: flex;
  align-items: center;
  gap: 8px;
}

.stage-title-row strong {
  font-size: 13px;
  color: var(--color-text, #2d332d);
}

.stage-count,
.stage-duration {
  font-size: 11px;
  color: var(--color-text-muted, #6b7668);
}

.stage-count::before {
  content: '·';
  margin-right: 6px;
  opacity: 0.6;
}

.stage-duration {
  padding: 1px 6px;
  border-radius: 5px;
  background: var(--color-primary-bg, #f0f5e6);
  color: var(--color-primary-dark, #6b8a2e);
  font-weight: 600;
}

.stage-summary {
  margin: 5px 0 0;
  font-size: 11px;
  line-height: 1.5;
  color: var(--color-text-secondary, #5a635a);
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

.stage-tools {
  position: absolute;
  right: 16px;
  top: 14px;
  z-index: 6;
  display: flex;
  gap: 6px;
  padding: 4px;
  border-radius: 10px;
  border: 1px solid var(--color-border, rgba(138, 174, 60, 0.14));
  background: color-mix(in srgb, var(--color-bg-card, #fffefc) 92%, transparent);
  box-shadow: var(--shadow-sm, 0 1px 3px rgba(45, 51, 45, 0.04));
  backdrop-filter: blur(8px);
}

.icon-tool {
  width: 30px;
  height: 30px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border: none;
  border-radius: 7px;
  background: transparent;
  color: var(--color-text-secondary, #5a635a);
  cursor: pointer;
  transition: all 0.15s ease;
}

.icon-tool:hover:not(:disabled) {
  background: var(--color-primary-bg, #f0f5e6);
  color: var(--color-primary-dark, #6b8a2e);
}

.icon-tool:disabled {
  opacity: 0.35;
  cursor: not-allowed;
}

.stage-state,
.stage-empty {
  position: absolute;
  inset: 0;
  z-index: 8;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 10px;
  text-align: center;
  color: var(--color-text-secondary, #5a635a);
  background: var(--color-bg, #f7f5f0);
}

.stage-state strong,
.stage-empty strong {
  font-size: 14px;
  color: var(--color-text, #2d332d);
}

.stage-state p,
.stage-empty p {
  margin: 0;
  font-size: 12px;
  color: var(--color-text-muted, #6b7668);
}

.loading-spinner {
  width: 22px;
  height: 22px;
  border-radius: 50%;
  border: 2px solid rgba(138, 174, 60, 0.2);
  border-top-color: var(--color-primary, #8aae3c);
  animation: canvas-spin 0.8s linear infinite;
}

@keyframes canvas-spin {
  to { transform: rotate(360deg); }
}

.empty-icon {
  width: 56px;
  height: 56px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border-radius: 16px;
  background: var(--color-primary-bg, #f0f5e6);
  color: var(--color-primary, #8aae3c);
}

.canvas-inspector {
  width: 320px;
  flex-shrink: 0;
  overflow-y: auto;
  padding: 16px;
  background: var(--color-bg-card, #fffefc);
  border-left: 1px solid var(--color-border, rgba(138, 174, 60, 0.15));
}

.inspector-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 12px;
}

.inspector-kicker {
  display: block;
  margin-bottom: 4px;
  font-size: 10px;
  font-weight: 700;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  color: var(--color-primary-dark, #6b8a2e);
}

.inspector-head h3 {
  margin: 0;
  font-size: 14px;
  line-height: 1.4;
  color: var(--color-text, #2d332d);
  word-break: break-word;
}

.inspector-close {
  width: 28px;
  height: 28px;
  flex-shrink: 0;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border: 1px solid var(--color-border, rgba(138, 174, 60, 0.15));
  border-radius: 7px;
  background: transparent;
  color: var(--color-text-muted, #6b7668);
  cursor: pointer;
}

.inspector-close:hover {
  background: var(--color-bg-hover, #f5f3ee);
  color: var(--color-text, #2d332d);
}

.inspector-status-row {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-bottom: 14px;
}

.status-pill,
.meta-pill {
  display: inline-flex;
  align-items: center;
  height: 22px;
  padding: 0 8px;
  border-radius: 999px;
  font-size: 10px;
  font-weight: 600;
}

.meta-pill {
  background: var(--color-bg-hover, #f5f3ee);
  color: var(--color-text-muted, #6b7668);
}

.status-pill {
  background: var(--color-bg-hover, #f5f3ee);
  color: var(--color-text-muted, #6b7668);
}

.status-pill.status-success { background: var(--color-success-bg, #e8f5e0); color: var(--color-success, #5a9e3c); }
.status-pill.status-generating,
.status-pill.status-waiting { background: var(--color-warning-bg, #fef8e0); color: var(--color-warning, #c29a1a); }
.status-pill.status-error { background: var(--color-danger-bg, #fdf5ee); color: var(--color-danger, #e8925a); }

.inspector-form {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.field {
  display: flex;
  flex-direction: column;
  gap: 5px;
  min-width: 0;
}

.field > span {
  font-size: 11px;
  font-weight: 600;
  color: var(--color-text-secondary, #5a635a);
}

.field input,
.field textarea {
  width: 100%;
  box-sizing: border-box;
  padding: 8px 10px;
  border-radius: 8px;
  border: 1px solid var(--color-border, rgba(138, 174, 60, 0.2));
  background: var(--color-bg, #f7f5f0);
  color: var(--color-text, #2d332d);
  font-family: inherit;
  font-size: 12px;
  line-height: 1.55;
  outline: none;
  transition: border-color 0.15s ease, box-shadow 0.15s ease;
  resize: vertical;
}

.field input:focus,
.field textarea:focus {
  border-color: var(--color-primary, #8aae3c);
  box-shadow: 0 0 0 3px rgba(138, 174, 60, 0.12);
}

.field-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 10px;
}

.result-card {
  margin-bottom: 12px;
  border-radius: 10px;
  overflow: hidden;
  border: 1px solid var(--color-border, rgba(138, 174, 60, 0.15));
  background: #171a16;
}

.result-card video {
  display: block;
  width: 100%;
  max-height: 170px;
  background: #0e100d;
  object-fit: contain;
}

.result-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 7px 9px;
  background: var(--color-bg-card, #fffefc);
  font-size: 10px;
  color: var(--color-text-muted, #6b7668);
}

.result-link {
  border: none;
  background: transparent;
  color: var(--color-primary-dark, #6b8a2e);
  font-size: 10px;
  font-weight: 700;
  cursor: pointer;
  padding: 0;
}

.result-link:hover {
  text-decoration: underline;
}

.generate-card {
  padding: 11px;
  border-radius: 10px;
  border: 1px solid var(--color-border, rgba(138, 174, 60, 0.16));
  background: linear-gradient(180deg, var(--color-primary-bg, #f0f5e6) 0%, var(--color-bg, #f7f5f0) 100%);
  display: flex;
  flex-direction: column;
  gap: 9px;
}

.generate-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 8px;
}

.generate-head > div {
  display: flex;
  flex-direction: column;
  gap: 3px;
  min-width: 0;
}

.generate-kicker {
  font-size: 9px;
  font-weight: 700;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  color: var(--color-primary-dark, #6b8a2e);
}

.generate-head strong {
  font-size: 13px;
  color: var(--color-text, #2d332d);
}

.model-chip {
  flex-shrink: 0;
  max-width: 130px;
  padding: 3px 7px;
  border-radius: 6px;
  background: var(--color-bg-card, #fffefc);
  border: 1px solid var(--color-border, rgba(138, 174, 60, 0.15));
  color: var(--color-text-secondary, #5a635a);
  font-size: 10px;
  font-weight: 600;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.still-row {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 8px;
  border-radius: 9px;
  background: var(--color-bg-card, #fffefc);
  border: 1px solid var(--color-border-light, rgba(138, 174, 60, 0.08));
}

.still-thumb {
  width: 74px;
  height: 52px;
  flex-shrink: 0;
  border-radius: 7px;
  overflow: hidden;
  background: linear-gradient(135deg, #eef4e2, #e7e1d3);
  display: flex;
  align-items: center;
  justify-content: center;
  color: rgba(107, 138, 46, 0.55);
}

.still-thumb img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
}

.still-info {
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 3px;
}

.still-info strong {
  font-size: 12px;
  color: var(--color-text, #2d332d);
}

.still-info span {
  font-size: 10px;
  line-height: 1.5;
  color: var(--color-text-muted, #6b7668);
}

.generate-actions {
  display: flex;
  gap: 7px;
}

.generate-actions .tb-btn {
  flex: 1;
  padding: 0 8px;
  height: 32px;
  font-size: 11px;
}

.confirm-still-btn {
  border-color: rgba(138, 174, 60, 0.45);
  color: var(--color-primary-dark, #6b8a2e);
  background: var(--color-primary-bg, #f0f5e6);
}

.generate-main-btn {
  height: 36px;
  font-size: 12px;
}

.generate-progress {
  height: 3px;
  border-radius: 999px;
  background: rgba(138, 174, 60, 0.15);
  overflow: hidden;
}

.generate-progress span {
  display: block;
  height: 100%;
  border-radius: inherit;
  background: linear-gradient(90deg, #8aae3c, #e8a838);
  transition: width 0.3s ease;
}

.generate-hint {
  margin: 0;
  font-size: 10px;
  line-height: 1.55;
  color: var(--color-text-muted, #6b7668);
}

.binding-card {
  padding: 10px 12px;
  border-radius: 9px;
  border: 1px solid var(--color-border, rgba(138, 174, 60, 0.14));
  background: var(--color-bg-hover, #f5f3ee);
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.binding-row {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  font-size: 11px;
}

.binding-row > span {
  width: 32px;
  flex-shrink: 0;
  color: var(--color-text-muted, #6b7668);
  line-height: 20px;
}

.binding-values {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
  min-width: 0;
}

.binding-values em {
  font-style: normal;
  color: var(--color-text-muted, #6b7668);
  line-height: 20px;
}

.binding-values strong {
  font-weight: 600;
  color: var(--color-text, #2d332d);
  line-height: 20px;
}

.binding-chip {
  display: inline-flex;
  align-items: center;
  padding: 1px 7px;
  border-radius: 999px;
  background: var(--color-bg-card, #fffefc);
  border: 1px solid var(--color-border, rgba(138, 174, 60, 0.16));
  color: var(--color-text-secondary, #5a635a);
  font-size: 10px;
  line-height: 18px;
}

.binding-chip.removable {
  padding: 0 2px 0 7px;
  gap: 2px;
}

.chip-label {
  border: none;
  background: transparent;
  padding: 0;
  color: inherit;
  font-size: 10px;
  line-height: 18px;
  cursor: pointer;
}

.chip-label:hover {
  color: var(--color-primary-dark, #6b8a2e);
  text-decoration: underline;
}

.chip-remove {
  width: 16px;
  height: 16px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  padding: 0;
  border: none;
  border-radius: 50%;
  background: transparent;
  color: var(--color-text-muted, #6b7668);
  font-size: 12px;
  line-height: 1;
  cursor: pointer;
  transition: all 0.15s ease;
}

.chip-remove:hover {
  background: rgba(190, 80, 70, 0.12);
  color: #b9574c;
}

.binding-tip {
  margin: 2px 0 0;
  font-size: 10px;
  line-height: 1.5;
  color: var(--color-text-muted, #6b7668);
}

.asset-detail-card {
  display: flex;
  gap: 10px;
  padding: 11px;
  border-radius: 10px;
  border: 1px solid var(--color-border, rgba(138, 174, 60, 0.14));
  background: var(--color-bg, #f7f5f0);
}

.asset-detail-thumb {
  width: 72px;
  height: 72px;
  flex-shrink: 0;
  border-radius: 9px;
  overflow: hidden;
  display: flex;
  align-items: center;
  justify-content: center;
  background: linear-gradient(135deg, #eef4e2, #e8e4d8);
  color: rgba(107, 138, 46, 0.6);
}

.asset-detail-thumb.type-scene {
  background: linear-gradient(135deg, #e4f1f5, #e3e7e4);
  color: rgba(54, 125, 152, 0.65);
}

.asset-detail-thumb.type-prop {
  background: linear-gradient(135deg, #f7ecdf, #ede6da);
  color: rgba(164, 98, 47, 0.65);
}

.asset-detail-thumb img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
}

.asset-detail-meta {
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.asset-detail-meta .meta-pill {
  align-self: flex-start;
}

.asset-detail-meta strong {
  font-size: 13px;
  font-weight: 700;
  color: var(--color-text, #2d332d);
}

.asset-detail-meta p {
  margin: 0;
  font-size: 10px;
  line-height: 1.55;
  color: var(--color-text-secondary, #5a635a);
  display: -webkit-box;
  -webkit-line-clamp: 3;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

.asset-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
}

.asset-tags span {
  padding: 1px 6px;
  border-radius: 4px;
  background: var(--color-bg-card, #fffefc);
  border: 1px solid var(--color-border-light, rgba(138, 174, 60, 0.1));
  font-size: 9px;
  color: var(--color-text-muted, #6b7668);
}

.inspector-actions {
  margin-top: 16px;
  padding-top: 14px;
  border-top: 1px solid var(--color-border-light, rgba(138, 174, 60, 0.08));
}

.inspector-note {
  margin: 8px 0 0;
  font-size: 10px;
  line-height: 1.55;
  color: var(--color-text-muted, #6b7668);
}

.overview-stats {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 8px;
  margin-bottom: 12px;
}

.stat-card {
  padding: 10px 6px;
  border-radius: 9px;
  border: 1px solid var(--color-border, rgba(138, 174, 60, 0.14));
  background: var(--color-bg-hover, #f5f3ee);
  text-align: center;
}

.stat-card strong {
  display: block;
  font-size: 17px;
  line-height: 1.3;
  color: var(--color-text, #2d332d);
  font-variant-numeric: tabular-nums;
}

.stat-card span {
  font-size: 10px;
  color: var(--color-text-muted, #6b7668);
}

.shot-list-card,
.tips-card {
  margin-top: 14px;
  padding: 12px;
  border-radius: 10px;
  border: 1px solid var(--color-border, rgba(138, 174, 60, 0.14));
  background: var(--color-bg, #f7f5f0);
}

.card-title {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 8px;
  font-size: 11px;
  font-weight: 700;
  color: var(--color-text-secondary, #5a635a);
}

.card-title small {
  font-weight: 500;
  color: var(--color-text-muted, #6b7668);
}

.list-empty {
  padding: 12px 0;
  text-align: center;
  font-size: 11px;
  color: var(--color-text-muted, #6b7668);
}

.shot-list-item {
  width: 100%;
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 7px 6px;
  border: none;
  border-radius: 7px;
  background: transparent;
  color: var(--color-text, #2d332d);
  text-align: left;
  cursor: pointer;
  transition: background 0.15s ease;
}

.shot-list-item:hover {
  background: var(--color-bg-hover, #f5f3ee);
}

.shot-list-index {
  width: 20px;
  height: 20px;
  flex-shrink: 0;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border-radius: 6px;
  background: var(--color-primary-bg, #f0f5e6);
  color: var(--color-primary-dark, #6b8a2e);
  font-size: 10px;
  font-weight: 700;
}

.shot-list-text {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.shot-list-text strong {
  font-size: 11px;
  font-weight: 600;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.shot-list-text em {
  font-style: normal;
  font-size: 10px;
  color: var(--color-text-muted, #6b7668);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.shot-list-status {
  flex-shrink: 0;
  font-size: 10px;
  color: var(--color-text-muted, #6b7668);
}

.shot-list-status.status-success { color: var(--color-success, #5a9e3c); }
.shot-list-status.status-error { color: var(--color-danger, #d9534f); }
.shot-list-status.status-generating,
.shot-list-status.status-waiting { color: var(--color-warning, #c29a1a); }

.tips-card p {
  margin: 0 0 7px;
  font-size: 11px;
  line-height: 1.65;
  color: var(--color-text-secondary, #5a635a);
}

.tips-card p:last-child {
  margin-bottom: 0;
}

.canvas-stage :deep(.vue-flow__edge-path) {
  stroke: rgba(138, 174, 60, 0.55);
  stroke-width: 1.8;
}

.canvas-stage :deep(.vue-flow__edge.animated path) {
  stroke-dasharray: 6;
}

.canvas-stage :deep(.vue-flow__edge.edge-reference .vue-flow__edge-path) {
  stroke: rgba(79, 155, 184, 0.72);
  stroke-width: 1.6;
  stroke-dasharray: 5 4;
}

.canvas-stage :deep(.vue-flow__controls) {
  border-radius: 9px;
  overflow: hidden;
  border: 1px solid var(--color-border, rgba(138, 174, 60, 0.16));
  box-shadow: var(--shadow-sm, 0 1px 3px rgba(45, 51, 45, 0.05));
  margin: 0 0 14px 14px;
}

.canvas-stage :deep(.vue-flow__controls-button) {
  width: 28px;
  height: 28px;
  background: var(--color-bg-card, #fffefc);
  border-bottom-color: var(--color-border-light, rgba(138, 174, 60, 0.1));
  color: var(--color-text-secondary, #5a635a);
}

.canvas-stage :deep(.vue-flow__controls-button:hover) {
  background: var(--color-primary-bg, #f0f5e6);
}

.canvas-stage :deep(.vue-flow__minimap) {
  border-radius: 9px;
  overflow: hidden;
  border: 1px solid var(--color-border, rgba(138, 174, 60, 0.16));
  background: var(--color-bg-card, #fffefc) !important;
  margin: 0 14px 14px 0;
}

.canvas-stage :deep(.vue-flow__node) {
  cursor: grab;
}

.canvas-stage :deep(.vue-flow__node.dragging) {
  cursor: grabbing;
}

.canvas-stage :deep(.vue-flow__node.selected) {
  z-index: 2;
}

.dark-mode .canvas-stage {
  background-image: radial-gradient(circle at 1px 1px, rgba(138, 174, 60, 0.13) 1px, transparent 0);
}

.dark-mode .save-state .save-dot {
  box-shadow: 0 0 0 2px rgba(138, 174, 60, 0.15);
}

@media (max-width: 1280px) {
  .canvas-hint {
    display: none;
  }

  .canvas-inspector {
    width: 292px;
  }

  .asset-panel {
    width: 200px;
    padding: 12px 9px 8px;
  }
}

@media (max-width: 980px) {
  .toolbar-center {
    display: none;
  }

  .canvas-title {
    max-width: 150px;
  }

  .asset-panel {
    display: none;
  }
}
</style>
