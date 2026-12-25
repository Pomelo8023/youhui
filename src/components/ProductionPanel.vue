<template>
  <div class="production-panel">
    <!-- 标签页 -->
    <div class="pp-tabs">
      <button
        v-for="tab in tabs"
        :key="tab.id"
        class="pp-tab"
        :class="{ active: activeTab === tab.id }"
        @click="activeTab = tab.id"
      >
        {{ tab.name }}
      </button>
    </div>

    <!-- 场景分类 -->
    <div v-if="activeTab === 'scene'" class="pp-content">
      <h3>智能场景分类</h3>
      <p class="pp-desc">自动分析镜头提示词，推荐最优TE-Speed加速配置</p>
      <textarea v-model="scenePrompt" class="pp-textarea" rows="3" placeholder="输入镜头提示词..."></textarea>
      <button class="pp-btn primary" @click="classifyScene" :disabled="!scenePrompt">分析场景</button>
      <div v-if="sceneResult" class="pp-result">
        <div class="result-grid">
          <div class="result-item"><span>场景类型</span><strong>{{ sceneLabels[sceneResult.scene_class] }}</strong></div>
          <div class="result-item"><span>运动强度</span><strong>{{ sceneResult.motion_intensity }}</strong></div>
          <div class="result-item"><span>镜头运动</span><strong>{{ sceneResult.camera_motion }}</strong></div>
          <div class="result-item"><span>口型关键</span><strong>{{ sceneResult.lip_sync_critical ? '是' : '否' }}</strong></div>
        </div>
        <div class="profile-card" v-if="sceneResult.profile_detail">
          <div class="profile-name">推荐配置：{{ sceneResult.profile_detail.name }}</div>
          <div class="profile-desc">{{ sceneResult.profile_detail.description }}</div>
          <div class="profile-speed">预计加速：{{ sceneResult.profile_detail.estimated_speedup }}</div>
        </div>
        <div class="result-reason">分析依据：{{ sceneResult.reason }}</div>
      </div>
    </div>

    <!-- 剧本拆解 -->
    <div v-if="activeTab === 'script'" class="pp-content">
      <h3>剧本自动拆解</h3>
      <p class="pp-desc">支持[SHOT_START]标记格式，自动输出四路调度</p>
      <textarea v-model="scriptText" class="pp-textarea" rows="6" placeholder="粘贴剧本..."></textarea>
      <button class="pp-btn primary" @click="parseScript" :disabled="!scriptText">拆解剧本</button>
      <div v-if="scriptShots.length" class="pp-result">
        <div class="shot-list">
          <div v-for="shot in scriptShots" :key="shot.shot_index" class="shot-card">
            <div class="shot-header">镜头 {{ shot.shot_index + 1 }}</div>
            <div class="shot-prompt">{{ shot.h3_prompt }}</div>
            <div class="shot-meta" v-if="shot.slots && Object.keys(shot.slots).length">
              槽位：<span v-for="(v, k) in shot.slots" :key="k" class="slot-tag">{{ k }}={{ v }}</span>
            </div>
          </div>
        </div>
      </div>
    </div>

    <!-- 长视频规划 -->
    <div v-if="activeTab === 'longvideo'" class="pp-content">
      <h3>长视频时间块规划</h3>
      <p class="pp-desc">自动分割长视频为可生成的时间块，保持连续性</p>
      <div class="pp-row">
        <label>总时长(秒)：</label>
        <input v-model.number="longDuration" type="number" class="pp-input" min="5" />
        <button class="pp-btn primary" @click="planLongVideo">规划</button>
      </div>
      <div v-if="longPlan" class="pp-result">
        <div class="result-grid">
          <div class="result-item"><span>总帧数</span><strong>{{ longPlan.total_frames }}</strong></div>
          <div class="result-item"><span>总时长</span><strong>{{ longPlan.total_duration.toFixed(1) }}s</strong></div>
          <div class="result-item"><span>时间块数</span><strong>{{ longPlan.chunk_count }}</strong></div>
          <div class="result-item"><span>音频块数</span><strong>{{ longPlan.audio_chunks }}</strong></div>
        </div>
        <div class="chunk-list">
          <div v-for="c in longPlan.chunks" :key="c.chunk_index" class="chunk-item">
            <span class="chunk-idx">块{{ c.chunk_index + 1 }}</span>
            <span>{{ c.start_time.toFixed(1) }}s - {{ c.end_time.toFixed(1) }}s</span>
            <span>{{ c.frame_count }}帧</span>
            <span v-if="c.is_first" class="tag first">首块</span>
            <span v-if="c.is_last" class="tag last">末块</span>
          </div>
        </div>
      </div>
    </div>

    <!-- 批量任务 -->
    <div v-if="activeTab === 'batch'" class="pp-content">
      <h3>批量任务管理</h3>
      <div class="pp-row">
        <input v-model="batchProject" class="pp-input" placeholder="项目名" />
        <button class="pp-btn" @click="loadBatchTasks">刷新</button>
      </div>
      <div v-if="batchStats" class="result-grid">
        <div class="result-item" v-for="(v, k) in batchStats" :key="k">
          <span>{{ k }}</span><strong>{{ v }}</strong>
        </div>
      </div>
      <div v-if="batchTasks.length" class="task-list">
        <div v-for="t in batchTasks" :key="t.task_id" class="task-item" :class="t.status">
          <span class="task-status">{{ t.status }}</span>
          <span class="task-shot">镜头{{ t.shot_index }}</span>
          <span class="task-prompt">{{ t.prompt.slice(0, 40) }}...</span>
        </div>
      </div>
    </div>

    <!-- 角色库 -->
    <div v-if="activeTab === 'character'" class="pp-content">
      <h3>角色库管理</h3>
      <div class="pp-row">
        <input v-model="newCharName" class="pp-input" placeholder="角色名" />
        <button class="pp-btn primary" @click="createCharacter" :disabled="!newCharName">创建</button>
      </div>
      <div v-if="characters.length" class="char-list">
        <div v-for="c in characters" :key="c.char_id" class="char-card">
          <div class="char-name">{{ c.name }}</div>
          <div class="char-desc">{{ c.description || '暂无描述' }}</div>
          <div class="char-meta">参考图{{ c.reference_images?.length || 0 }} · 使用{{ c.used_count }}次</div>
        </div>
      </div>
    </div>

    <!-- 资产池 -->
    <div v-if="activeTab === 'asset'" class="pp-content">
      <h3>全局资产池</h3>
      <div class="pp-row">
        <select v-model="assetFilter" class="pp-input">
          <option value="">全部类型</option>
          <option value="character">角色</option>
          <option value="scene">场景</option>
          <option value="prop">道具</option>
          <option value="reference">参考图</option>
        </select>
        <button class="pp-btn" @click="loadAssets">刷新</button>
      </div>
      <div v-if="assetStats" class="result-grid">
        <div class="result-item" v-for="(v, k) in assetStats" :key="k" v-show="String(k) !== 'total'">
          <span>{{ k }}</span><strong>{{ v }}</strong>
        </div>
      </div>
      <div v-if="assets.length" class="asset-list">
        <div v-for="a in assets" :key="a.asset_id" class="asset-item">
          <span class="asset-type">{{ a.asset_type }}</span>
          <span class="asset-name">{{ a.name }}</span>
          <span v-if="a.slot_id" class="asset-slot">{{ a.slot_id }}</span>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { API_BASE_URL, WS_BASE_URL, apiFetch } from '../lib/api-base'

const API_BASE = API_BASE_URL

const tabs = [
  { id: 'scene', name: '场景分类' },
  { id: 'script', name: '剧本拆解' },
  { id: 'longvideo', name: '长视频' },
  { id: 'batch', name: '批量任务' },
  { id: 'character', name: '角色库' },
  { id: 'asset', name: '资产池' },
]

const activeTab = ref('scene')
const sceneLabels: Record<string, string> = {
  dialogue: '对话', action: '动作', static: '静态',
  transition: '转场', panorama: '全景', emotional: '情感',
}

// 场景分类
const scenePrompt = ref('')
const sceneResult = ref<any>(null)
async function classifyScene() {
  const resp = await apiFetch(`${API_BASE}/workflows/scene/classify`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ prompt: scenePrompt.value }),
  })
  sceneResult.value = await resp.json()
}

// 剧本拆解
const scriptText = ref('')
const scriptShots = ref<any[]>([])
async function parseScript() {
  const resp = await apiFetch(`${API_BASE}/workflows/script/parse`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ script: scriptText.value }),
  })
  const data = await resp.json()
  scriptShots.value = data.shots || []
}

// 长视频
const longDuration = ref(30)
const longPlan = ref<any>(null)
async function planLongVideo() {
  const resp = await apiFetch(`${API_BASE}/workflows/long-video/plan`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ duration: longDuration.value }),
  })
  longPlan.value = await resp.json()
}

// 批量任务
const batchProject = ref('')
const batchTasks = ref<any[]>([])
const batchStats = ref<any>(null)
async function loadBatchTasks() {
  if (!batchProject.value) return
  const [tResp, sResp] = await Promise.all([
    apiFetch(`${API_BASE}/workflows/batch/tasks?project_name=${encodeURIComponent(batchProject.value)}`),
    apiFetch(`${API_BASE}/workflows/batch/stats?project_name=${encodeURIComponent(batchProject.value)}`),
  ])
  batchTasks.value = (await tResp.json()).tasks || []
  batchStats.value = (await sResp.json()).stats
}

// 角色库
const newCharName = ref('')
const characters = ref<any[]>([])
async function createCharacter() {
  await apiFetch(`${API_BASE}/workflows/characters`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ name: newCharName.value }),
  })
  newCharName.value = ''
  loadCharacters()
}
async function loadCharacters() {
  const resp = await apiFetch(`${API_BASE}/workflows/characters`)
  characters.value = (await resp.json()).characters || []
}

// 资产池
const assetFilter = ref('')
const assets = ref<any[]>([])
const assetStats = ref<any>(null)
async function loadAssets() {
  const url = assetFilter.value
    ? `${API_BASE}/workflows/assets?asset_type=${assetFilter.value}`
    : `${API_BASE}/workflows/assets`
  const resp = await apiFetch(url)
  const data = await resp.json()
  assets.value = data.assets || []
  assetStats.value = data.stats
}

onMounted(() => {
  loadCharacters()
  loadAssets()
})
</script>

<style scoped>
.production-panel {
  background: white;
  border-radius: 12px;
  border: 1px solid #E8EDE0;
  overflow: hidden;
}
.pp-tabs {
  display: flex;
  background: #F5F8EE;
  border-bottom: 1px solid #E8EDE0;
  overflow-x: auto;
}
.pp-tab {
  padding: 12px 18px;
  border: none;
  background: transparent;
  font-size: 13px;
  font-weight: 600;
  color: #6A7260;
  cursor: pointer;
  white-space: nowrap;
  border-bottom: 2px solid transparent;
}
.pp-tab.active { color: #4A6320; border-bottom-color: #8AAE3C; background: white; }
.pp-content { padding: 20px; }
.pp-content h3 { margin: 0 0 4px; font-size: 15px; color: #2C3323; }
.pp-desc { margin: 0 0 14px; font-size: 12px; color: #8A9278; }
.pp-textarea {
  width: 100%; padding: 10px; border: 1px solid #D8E0C8; border-radius: 8px;
  font-size: 13px; font-family: inherit; box-sizing: border-box; margin-bottom: 10px; resize: vertical;
}
.pp-row { display: flex; gap: 8px; align-items: center; margin-bottom: 12px; }
.pp-input {
  flex: 1; padding: 8px 10px; border: 1px solid #D8E0C8; border-radius: 6px; font-size: 13px;
}
.pp-btn {
  padding: 8px 16px; border: 1px solid #D8E0C8; background: white; border-radius: 8px;
  font-size: 13px; font-weight: 600; color: #4A6320; cursor: pointer;
}
.pp-btn:hover { background: #F5F8EE; }
.pp-btn.primary { background: #8AAE3C; color: white; border-color: #8AAE3C; }
.pp-btn.primary:hover { background: #7A9E2C; }
.pp-result { margin-top: 16px; }
.result-grid {
  display: grid; grid-template-columns: repeat(auto-fit, minmax(120px, 1fr));
  gap: 8px; margin-bottom: 12px;
}
.result-item {
  background: #FAFCF7; padding: 10px; border-radius: 8px;
  display: flex; flex-direction: column; gap: 2px;
}
.result-item span { font-size: 11px; color: #8A9278; }
.result-item strong { font-size: 14px; color: #2C3323; }
.profile-card {
  background: #E8F5E9; padding: 12px; border-radius: 8px; margin-bottom: 10px;
}
.profile-name { font-weight: 700; color: #2E7D32; font-size: 13px; }
.profile-desc { font-size: 12px; color: #4A6320; margin: 4px 0; }
.profile-speed { font-size: 12px; color: #1B5E20; font-weight: 600; }
.result-reason { font-size: 12px; color: #6A7260; padding: 8px; background: #F5F7F2; border-radius: 6px; }
.shot-list { display: flex; flex-direction: column; gap: 10px; }
.shot-card {
  border: 1px solid #E8EDE0; border-radius: 8px; padding: 12px; background: #FAFCF7;
}
.shot-header { font-weight: 700; color: #4A6320; font-size: 13px; margin-bottom: 6px; }
.shot-prompt { font-size: 12px; color: #2C3323; line-height: 1.5; margin-bottom: 6px; }
.shot-meta { font-size: 11px; color: #8A9278; }
.slot-tag { background: #E8F5E9; color: #2E7D32; padding: 1px 6px; border-radius: 4px; margin-right: 4px; }
.chunk-list { display: flex; flex-direction: column; gap: 4px; }
.chunk-item {
  display: flex; gap: 12px; align-items: center; padding: 8px 10px;
  background: #FAFCF7; border-radius: 6px; font-size: 12px;
}
.chunk-idx { font-weight: 700; color: #4A6320; }
.tag { padding: 1px 6px; border-radius: 4px; font-size: 10px; font-weight: 600; }
.tag.first { background: #E3F2FD; color: #1565C0; }
.tag.last { background: #FFF3E0; color: #E65100; }
.task-list, .char-list, .asset-list { display: flex; flex-direction: column; gap: 6px; }
.task-item {
  display: flex; gap: 10px; align-items: center; padding: 8px 10px;
  background: #FAFCF7; border-radius: 6px; font-size: 12px;
}
.task-status { font-weight: 700; padding: 2px 8px; border-radius: 4px; background: #E8EDE0; }
.task-item.done .task-status { background: #E8F5E9; color: #2E7D32; }
.task-item.failed .task-status { background: #FFEBEE; color: #C62828; }
.task-item.running .task-status { background: #FFF3E0; color: #E65100; }
.char-card {
  border: 1px solid #E8EDE0; border-radius: 8px; padding: 12px; background: #FAFCF7;
}
.char-name { font-weight: 700; color: #2C3323; font-size: 14px; }
.char-desc { font-size: 12px; color: #6A7260; margin: 4px 0; }
.char-meta { font-size: 11px; color: #8A9278; }
.asset-item {
  display: flex; gap: 10px; align-items: center; padding: 8px 10px;
  background: #FAFCF7; border-radius: 6px; font-size: 12px;
}
.asset-type { background: #E8F5E9; color: #2E7D32; padding: 2px 8px; border-radius: 4px; font-weight: 600; }
.asset-name { flex: 1; color: #2C3323; }
.asset-slot { background: #E3F2FD; color: #1565C0; padding: 2px 6px; border-radius: 4px; font-size: 11px; }

/* ========== 深色模式 ========== */
.dark-mode .production-panel {
  background: var(--color-bg-card, #252A1E);
  border-color: var(--color-border, #3D4530);
}
.dark-mode .pp-tabs { background: #22271C; border-bottom-color: var(--color-border, #3D4530); }
.dark-mode .pp-tab { color: #A9B39A; }
.dark-mode .pp-tab.active { background: var(--color-bg-card, #252A1E); color: #B8D86C; }

.dark-mode .pp-content h3,
.dark-mode .result-item strong,
.dark-mode .shot-prompt,
.dark-mode .char-name,
.dark-mode .asset-name { color: var(--color-text, #E8EDE0); }

.dark-mode .pp-desc,
.dark-mode .result-item span,
.dark-mode .shot-meta,
.dark-mode .char-meta { color: var(--color-text-muted, #7A8568); }

.dark-mode .result-reason,
.dark-mode .char-desc { color: var(--color-text-secondary, #B5BFA5); }

.dark-mode .pp-textarea,
.dark-mode .pp-input {
  background: #1E2318;
  border-color: #3D4530;
  color: var(--color-text, #E8EDE0);
}

.dark-mode .pp-btn {
  background: #2A3022;
  border-color: #3D4530;
  color: #B8D86C;
}
.dark-mode .pp-btn:hover { background: #333A28; }
.dark-mode .pp-btn.primary { background: #8AAE3C; color: #10140C; border-color: #8AAE3C; }

.dark-mode .result-item,
.dark-mode .chunk-item,
.dark-mode .task-item,
.dark-mode .asset-item,
.dark-mode .shot-card,
.dark-mode .char-card { background: #22271C; border-color: #333A28; }

.dark-mode .result-reason { background: #1E2318; }

.dark-mode .profile-card { background: rgba(122, 174, 60, 0.14); }
.dark-mode .profile-name { color: #9BD07A; }
.dark-mode .profile-desc { color: #B8D86C; }
.dark-mode .profile-speed { color: #A9D488; }

.dark-mode .shot-header,
.dark-mode .chunk-idx { color: #B8D86C; }

.dark-mode .slot-tag,
.dark-mode .asset-type,
.dark-mode .task-item.done .task-status { background: rgba(122, 174, 60, 0.16); color: #9BD07A; }
.dark-mode .task-status { background: #2E3425; color: #A9B39A; }
.dark-mode .task-item.failed .task-status { background: rgba(198, 40, 40, 0.2); color: #F5836A; }
.dark-mode .task-item.running .task-status,
.dark-mode .tag.last { background: rgba(255, 152, 0, 0.18); color: #F0AB7E; }
.dark-mode .tag.first,
.dark-mode .asset-slot { background: rgba(60, 126, 174, 0.18); color: #7FB6DB; }
</style>
