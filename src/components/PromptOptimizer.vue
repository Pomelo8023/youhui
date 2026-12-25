<template>
  <div class="prompt-optimizer">
    <!-- 输入区 -->
    <div class="po-input-section">
      <div class="po-header">
        <span class="po-title">提示词优化器</span>
        <span class="po-subtitle">AI自动评分 + 一键优化 + 风格迁移</span>
      </div>
      <textarea
        v-model="prompt"
        class="po-textarea"
        placeholder="输入你的提示词，例如：一个女孩在森林里奔跑"
        rows="4"
      ></textarea>
      <div class="po-actions">
        <div class="po-style-select">
          <label>风格：</label>
          <select v-model="selectedStyle" class="po-select">
            <option value="">不应用风格</option>
            <option v-for="s in styles" :key="s.id" :value="s.id">{{ s.name }}</option>
          </select>
        </div>
        <div class="po-buttons">
          <button class="po-btn" :disabled="!prompt || scoring" @click="doScore">
            <span v-if="scoring" class="spinner small"></span>
            <span>评分</span>
          </button>
          <button class="po-btn primary" :disabled="!prompt || optimizing" @click="doOptimize">
            <span v-if="optimizing" class="spinner small"></span>
            <span>一键优化</span>
          </button>
        </div>
      </div>
    </div>

    <!-- 评分结果 -->
    <div v-if="scoreResult" class="po-score-section">
      <div class="score-overview">
        <div class="score-circle" :class="scoreResult.grade">
          <span class="score-num">{{ scoreResult.total }}</span>
          <span class="score-grade">{{ scoreResult.grade }}</span>
        </div>
        <div class="score-meta">
          <div class="score-label">综合评分</div>
          <div class="score-words">{{ scoreResult.word_count }} 字</div>
          <div class="score-improve" v-if="optimizeResult">
            优化后 {{ optimizeResult.score_after.total }} 分
            <span class="improve-plus">+{{ optimizeResult.score_improvement }}</span>
          </div>
        </div>
      </div>
      <div class="score-bars">
        <div v-for="(dim, key) in scoreResult.dimensions" :key="key" class="score-bar-row">
          <span class="bar-label">{{ dim.label }}</span>
          <div class="bar-track">
            <div class="bar-fill" :style="{ width: (dim.score / dim.max * 100) + '%' }" :class="getBarClass(dim.score, dim.max)"></div>
          </div>
          <span class="bar-value">{{ dim.score }}/{{ dim.max }}</span>
        </div>
      </div>
    </div>

    <!-- 优化建议 -->
    <div v-if="optimizeResult && optimizeResult.suggestions.length" class="po-suggestions">
      <div class="section-title">优化建议 ({{ optimizeResult.suggestions.length }})</div>
      <div
        v-for="(s, i) in optimizeResult.suggestions"
        :key="i"
        class="suggestion-card"
        :class="s.severity"
      >
        <div class="sug-header">
          <span class="sug-severity">{{ severityLabel(s.severity) }}</span>
          <span class="sug-title">{{ s.title }}</span>
        </div>
        <div class="sug-desc">{{ s.description }}</div>
        <div class="sug-action">{{ s.suggestion }}</div>
      </div>
    </div>

    <!-- 优化结果 -->
    <div v-if="optimizeResult" class="po-result-section">
      <div class="section-title">优化结果</div>
      <div class="result-changes" v-if="optimizeResult.changes.length">
        <span class="changes-label">本次改动：</span>
        <span v-for="(c, i) in optimizeResult.changes" :key="i" class="change-tag">{{ c }}</span>
      </div>
      <div class="result-box optimized">
        <div class="result-label">优化后提示词</div>
        <div class="result-text">{{ optimizeResult.optimized }}</div>
        <button class="copy-btn" @click="copyText(optimizeResult.optimized)">复制</button>
      </div>
      <div class="result-box negative">
        <div class="result-label">推荐负面提示词</div>
        <div class="result-text small">{{ optimizeResult.negative_prompt }}</div>
        <button class="copy-btn" @click="copyText(optimizeResult.negative_prompt)">复制</button>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { API_BASE_URL, WS_BASE_URL, apiFetch } from '../lib/api-base'

const API_BASE = API_BASE_URL

const prompt = ref('')
const selectedStyle = ref('')
const styles = ref<any[]>([])
const scoring = ref(false)
const optimizing = ref(false)
const scoreResult = ref<any>(null)
const optimizeResult = ref<any>(null)

onMounted(async () => {
  try {
    const resp = await apiFetch(`${API_BASE}/workflows/prompt/styles`)
    const data = await resp.json()
    if (data.success) styles.value = data.styles
  } catch (e) {
    console.error('加载风格列表失败', e)
  }
})

async function doScore() {
  if (!prompt.value) return
  scoring.value = true
  try {
    const resp = await apiFetch(`${API_BASE}/workflows/prompt/score`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ prompt: prompt.value }),
    })
    scoreResult.value = await resp.json()
  } catch (e) {
    console.error('评分失败', e)
  } finally {
    scoring.value = false
  }
}

async function doOptimize() {
  if (!prompt.value) return
  optimizing.value = true
  try {
    const resp = await apiFetch(`${API_BASE}/workflows/prompt/optimize`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        prompt: prompt.value,
        style: selectedStyle.value || undefined,
      }),
    })
    optimizeResult.value = await resp.json()
    // 同时更新评分
    if (optimizeResult.value.success) {
      scoreResult.value = {
        total: optimizeResult.value.score_before.total,
        grade: optimizeResult.value.score_before.grade,
        word_count: prompt.value.length,
        dimensions: {},
      }
      // 重新获取详细评分
      await doScore()
    }
  } catch (e) {
    console.error('优化失败', e)
  } finally {
    optimizing.value = false
  }
}

function copyText(text: string) {
  navigator.clipboard.writeText(text)
}

function getBarClass(score: number, max: number) {
  const ratio = score / max
  if (ratio >= 0.7) return 'good'
  if (ratio >= 0.4) return 'medium'
  return 'low'
}

function severityLabel(s: string) {
  return { high: '重要', medium: '建议', low: '可选' }[s] || s
}
</script>

<style scoped>
.prompt-optimizer {
  background: white;
  border-radius: 12px;
  border: 1px solid #E8EDE0;
  padding: 20px;
  display: flex;
  flex-direction: column;
  gap: 20px;
}

.po-header {
  display: flex;
  justify-content: space-between;
  align-items: baseline;
}
.po-title { font-size: 16px; font-weight: 700; color: #2C3323; }
.po-subtitle { font-size: 12px; color: #8A9278; }

.po-textarea {
  width: 100%;
  padding: 12px;
  border: 1px solid #D8E0C8;
  border-radius: 8px;
  font-size: 13px;
  font-family: inherit;
  resize: vertical;
  outline: none;
  box-sizing: border-box;
}
.po-textarea:focus { border-color: #8AAE3C; }

.po-actions {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-top: 10px;
}
.po-style-select { display: flex; align-items: center; gap: 8px; font-size: 13px; color: #4A6320; }
.po-select {
  padding: 6px 10px;
  border: 1px solid #D8E0C8;
  border-radius: 6px;
  font-size: 12px;
  outline: none;
}
.po-buttons { display: flex; gap: 8px; }

.po-btn {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 8px 18px;
  border: 1px solid #D8E0C8;
  background: white;
  border-radius: 8px;
  font-size: 13px;
  font-weight: 600;
  color: #4A6320;
  cursor: pointer;
  transition: all 0.2s;
}
.po-btn:hover:not(:disabled) { background: #F5F8EE; }
.po-btn:disabled { opacity: 0.5; cursor: not-allowed; }
.po-btn.primary { background: #8AAE3C; color: white; border-color: #8AAE3C; }
.po-btn.primary:hover:not(:disabled) { background: #7A9E2C; }

/* 评分 */
.po-score-section {
  background: #FAFCF7;
  border-radius: 10px;
  padding: 16px;
}
.score-overview {
  display: flex;
  align-items: center;
  gap: 20px;
  margin-bottom: 16px;
}
.score-circle {
  width: 80px; height: 80px;
  border-radius: 50%;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  border: 3px solid;
}
.score-circle.S { border-color: #8AAE3C; background: #E8F5E9; }
.score-circle.A { border-color: #4CAF50; background: #E8F5E9; }
.score-circle.B { border-color: #FF9800; background: #FFF3E0; }
.score-circle.C { border-color: #FF5722; background: #FBE9E7; }
.score-circle.D { border-color: #9E9E9E; background: #F5F5F5; }
.score-num { font-size: 24px; font-weight: 800; color: #2C3323; }
.score-grade { font-size: 14px; font-weight: 700; color: #6A7260; }
.score-meta { flex: 1; }
.score-label { font-size: 14px; font-weight: 600; color: #2C3323; }
.score-words { font-size: 12px; color: #8A9278; margin-top: 2px; }
.score-improve { font-size: 13px; color: #4A6320; margin-top: 4px; font-weight: 600; }
.improve-plus { color: #8AAE3C; margin-left: 4px; }

.score-bars { display: flex; flex-direction: column; gap: 6px; }
.score-bar-row {
  display: flex;
  align-items: center;
  gap: 10px;
  font-size: 12px;
}
.bar-label { width: 60px; color: #6A7260; text-align: right; }
.bar-track {
  flex: 1;
  height: 8px;
  background: #E8EDE0;
  border-radius: 4px;
  overflow: hidden;
}
.bar-fill { height: 100%; border-radius: 4px; transition: width 0.3s; }
.bar-fill.good { background: #8AAE3C; }
.bar-fill.medium { background: #FFB74D; }
.bar-fill.low { background: #E57373; }
.bar-value { width: 40px; color: #8A9278; font-size: 11px; }

/* 建议 */
.section-title { font-size: 14px; font-weight: 700; color: #2C3323; margin-bottom: 10px; }
.po-suggestions { display: flex; flex-direction: column; gap: 8px; }
.suggestion-card {
  padding: 12px;
  border-radius: 8px;
  border-left: 3px solid;
  background: #FAFCF7;
}
.suggestion-card.high { border-left-color: #E57373; background: #FFF5F5; }
.suggestion-card.medium { border-left-color: #FFB74D; background: #FFFAF0; }
.suggestion-card.low { border-left-color: #81C784; background: #F5FFF5; }
.sug-header { display: flex; align-items: center; gap: 8px; margin-bottom: 4px; }
.sug-severity {
  font-size: 10px;
  padding: 2px 6px;
  border-radius: 4px;
  font-weight: 600;
  background: #E8EDE0;
  color: #6A7260;
}
.sug-title { font-size: 13px; font-weight: 600; color: #2C3323; }
.sug-desc { font-size: 12px; color: #6A7260; margin-bottom: 4px; }
.sug-action { font-size: 12px; color: #4A6320; background: rgba(138,174,60,0.08); padding: 6px 8px; border-radius: 4px; }

/* 结果 */
.po-result-section { display: flex; flex-direction: column; gap: 10px; }
.result-changes { margin-bottom: 4px; }
.changes-label { font-size: 12px; color: #6A7260; }
.change-tag {
  display: inline-block;
  font-size: 11px;
  padding: 2px 8px;
  background: #E8F5E9;
  color: #2E7D32;
  border-radius: 8px;
  margin-right: 4px;
}
.result-box {
  position: relative;
  padding: 14px;
  border-radius: 8px;
  border: 1px solid #E8EDE0;
}
.result-box.optimized { background: #F5F8EE; border-color: #D0D8C0; }
.result-box.negative { background: #FFF8F0; border-color: #F0E0D0; }
.result-label { font-size: 11px; font-weight: 600; color: #8A9278; margin-bottom: 6px; text-transform: uppercase; }
.result-text { font-size: 13px; color: #2C3323; line-height: 1.6; padding-right: 50px; }
.result-text.small { font-size: 12px; color: #6A7260; }
.copy-btn {
  position: absolute;
  top: 10px; right: 10px;
  padding: 4px 10px;
  border: 1px solid #D8E0C8;
  background: white;
  border-radius: 4px;
  font-size: 11px;
  color: #4A6320;
  cursor: pointer;
}
.copy-btn:hover { background: #F5F8EE; }

.spinner {
  width: 14px; height: 14px;
  border: 2px solid #D8E0C8;
  border-top-color: #8AAE3C;
  border-radius: 50%;
  animation: spin 0.8s linear infinite;
}
.spinner.small { width: 12px; height: 12px; }
@keyframes spin { to { transform: rotate(360deg); } }

/* ========== 深色模式 ========== */
.dark-mode .prompt-optimizer {
  background: var(--color-bg-card, #252A1E);
  border-color: var(--color-border, #3D4530);
}
.dark-mode .po-title,
.dark-mode .score-num,
.dark-mode .score-label,
.dark-mode .section-title,
.dark-mode .sug-title,
.dark-mode .result-text { color: var(--color-text, #E8EDE0); }

.dark-mode .po-subtitle,
.dark-mode .score-words,
.dark-mode .bar-value,
.dark-mode .result-label { color: var(--color-text-muted, #7A8568); }

.dark-mode .score-grade,
.dark-mode .bar-label,
.dark-mode .sug-desc,
.dark-mode .changes-label,
.dark-mode .result-text.small { color: var(--color-text-secondary, #B5BFA5); }

.dark-mode .po-style-select,
.dark-mode .score-improve,
.dark-mode .sug-action { color: #B8D86C; }

.dark-mode .po-textarea,
.dark-mode .po-select {
  background: #1E2318;
  border-color: #3D4530;
  color: var(--color-text, #E8EDE0);
}

.dark-mode .po-btn {
  background: #2A3022;
  border-color: #3D4530;
  color: #B8D86C;
}
.dark-mode .po-btn:hover:not(:disabled) { background: #333A28; }
.dark-mode .po-btn.primary { background: #8AAE3C; color: #10140C; border-color: #8AAE3C; }

.dark-mode .po-score-section { background: #1E2318; }
.dark-mode .bar-track { background: #2E3425; }

.dark-mode .score-circle.S,
.dark-mode .score-circle.A { background: rgba(122, 174, 60, 0.16); }
.dark-mode .score-circle.B { background: rgba(255, 152, 0, 0.16); }
.dark-mode .score-circle.C { background: rgba(255, 87, 34, 0.16); }
.dark-mode .score-circle.D { background: #262B1F; }

.dark-mode .suggestion-card { background: #22271C; }
.dark-mode .suggestion-card.high { background: rgba(229, 115, 115, 0.12); }
.dark-mode .suggestion-card.medium { background: rgba(255, 183, 77, 0.12); }
.dark-mode .suggestion-card.low { background: rgba(129, 199, 132, 0.12); }

.dark-mode .sug-severity { background: #2E3425; color: #A9B39A; }
.dark-mode .sug-action { background: rgba(138, 174, 60, 0.14); }

.dark-mode .change-tag { background: rgba(122, 174, 60, 0.16); color: #9BD07A; }

.dark-mode .result-box { border-color: var(--color-border, #3D4530); }
.dark-mode .result-box.optimized { background: #22271C; border-color: #3D4530; }
.dark-mode .result-box.negative { background: #2E211C; border-color: #5C3D28; }

.dark-mode .copy-btn {
  background: #2A3022;
  border-color: #3D4530;
  color: #B8D86C;
}
.dark-mode .copy-btn:hover { background: #333A28; }

.dark-mode .spinner { border-color: #3D4530; border-top-color: #8AAE3C; }
</style>
