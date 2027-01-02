<template>
  <div class="settings">
    <!-- 顶部标题栏 -->
    <div class="settings-header">
      <h2 class="page-title">
        <span v-html="getIcon('settings', 22, '#8AAE3C')"></span>
        设置
      </h2>
      <div class="header-actions">
        <button class="btn btn-primary" @click="saveSettings">
          <span v-html="getIcon('save', 14)"></span>
          保存设置
        </button>
      </div>
    </div>

    <!-- 主体：左右两栏布局 -->
    <div class="settings-body">
      <!-- 左侧：设置分类导航 -->
      <aside class="settings-nav">
        <div
          v-for="section in sections"
          :key="section.id"
          class="nav-item"
          :class="{ active: activeSection === section.id }"
          @click="activeSection = section.id"
        >
          <span class="nav-icon" v-html="getIcon(section.icon, 16, activeSection === section.id ? '#8AAE3C' : '#8A9278')"></span>
          <span class="nav-label">{{ section.label }}</span>
          <span class="nav-arrow" v-if="activeSection === section.id" v-html="getIcon('chevron-right', 12, '#8AAE3C')"></span>
        </div>
      </aside>

      <!-- 右侧：设置内容区 -->
      <main class="settings-content">
        <!-- 模型设置 -->
        <div v-if="activeSection === 'model'" class="settings-panel">
          <h3 class="panel-title">模型设置</h3>
          <p class="panel-desc">配置默认的视频生成模型和参数</p>
          <div class="form-grid">
            <div class="form-item">
              <label class="form-label">默认模型</label>
              <select v-model="settings.defaultModel" class="form-select">
                <option v-for="model in models" :key="model.id" :value="model.id">
                  {{ model.name }}
                </option>
              </select>
            </div>
            <div class="form-item">
              <label class="form-label">默认引擎</label>
              <select v-model="settings.defaultEngine" class="form-select">
                <option value="local">本地</option>
                <option value="cloud">云端</option>
                <option value="hybrid">混合</option>
              </select>
            </div>
            <div class="form-item">
              <label class="form-label">默认分辨率</label>
              <select v-model="settings.defaultResolution" class="form-select">
                <option value="768原生">768原生</option>
                <option value="720p">720p</option>
                <option value="1080P高质">1080P高质</option>
                <option value="1080p">1080p</option>
              </select>
            </div>
            <div class="form-item">
              <label class="form-label">默认时长(秒)</label>
              <input v-model.number="settings.defaultDuration" type="number" class="form-input" min="4" max="12" />
            </div>
            <div class="form-item">
              <label class="form-label">默认采样步数</label>
              <input v-model.number="settings.defaultSteps" type="number" class="form-input" min="4" max="30" />
            </div>
            <div class="form-item">
              <label class="form-label">默认种子</label>
              <input v-model.number="settings.defaultSeed" type="number" class="form-input" />
            </div>
            <div class="form-item">
              <label class="form-label">主题模式</label>
              <select v-model="settings.theme" class="form-select" @change="markThemeExplicit">
                <option value="dark">深色模式（默认）</option>
                <option value="light">浅色模式</option>
              </select>
              <p class="form-hint">默认使用深色；手机端始终为深色，浅色仅对当前电脑端生效。</p>
            </div>
          </div>
        </div>

        <!-- AI助手设置 -->
        <div v-if="activeSection === 'ai'" class="settings-panel">
          <h3 class="panel-title">AI助手设置</h3>
          <p class="panel-desc">配置AI对话助手的API接口和参数</p>
          <div class="form-grid">
            <div class="form-item full">
              <label class="form-label">接口地址</label>
              <input v-model="settings.llmConfig.baseUrl" type="text" class="form-input" placeholder="https://apihub.agnes-ai.cn/v1" />
            </div>
            <div class="form-item full">
              <label class="form-label">API Key</label>
              <input v-model="settings.llmConfig.apiKey" type="password" class="form-input" placeholder="sk-..." />
            </div>
            <div class="form-item">
              <label class="form-label">模型名称</label>
              <input v-model="settings.llmConfig.model" type="text" class="form-input" placeholder="agnes-2.5-flash" />
            </div>
            <div class="form-item">
              <label class="form-label">温度</label>
              <input v-model.number="settings.llmConfig.temperature" type="number" class="form-input" min="0" max="2" step="0.1" />
            </div>
          </div>
          <h4 class="sub-title">剧本分析用哪个模型</h4>
          <p class="panel-desc">
            分析永远是草稿，确认后才进素材库。选「自动」时先用上面的云端，连不上自动换本地。
          </p>
          <div class="form-grid">
            <div class="form-item">
              <label class="form-label">分析通道</label>
              <select v-model="settings.analysisProvider" class="form-input">
                <option value="auto">自动（云端优先，失败用本地）</option>
                <option value="cloud">只用云端</option>
                <option value="local">只用本地</option>
              </select>
            </div>
            <div class="form-item">
              <label class="form-label">本地接口（Ollama / LM Studio）</label>
              <input v-model="settings.localLlmBaseUrl" type="text" class="form-input" placeholder="http://127.0.0.1:11434/v1" />
            </div>
            <div class="form-item">
              <label class="form-label">本地模型名</label>
              <input v-model="settings.localLlmModel" type="text" class="form-input" placeholder="qwen2.5:7b" />
            </div>
          </div>

          <div class="form-actions">
            <button class="btn btn-secondary" @click="testConnection">
              <span v-html="getIcon('check', 14)"></span>
              测试连接
            </button>
          </div>

          <!-- API密钥池（多密钥容灾） -->
          <div class="key-pool-section">
            <div class="key-pool-header">
              <h4 class="key-pool-title">
                <span v-html="getIcon('shield', 16, '#8AAE3C')"></span>
                API密钥池（多密钥自动切换）
              </h4>
              <span class="key-pool-hint">添加多个密钥，限流/失效时自动切换，无需重启</span>
            </div>

            <!-- 添加密钥 -->
            <div class="key-pool-add">
              <input v-model="newKey" type="password" class="form-input key-pool-input" placeholder="输入新的API密钥 (sk-...)" @keyup.enter="addKeyToPool" />
              <input v-model="newKeyLabel" type="text" class="form-input key-pool-label-input" placeholder="备注（可选）" />
              <button class="btn btn-primary key-pool-add-btn" @click="addKeyToPool" :disabled="!newKey.trim()">
                <span v-html="getIcon('plus', 14)"></span>
                添加
              </button>
            </div>

            <!-- 密钥列表 -->
            <div v-if="keyPoolKeys.length > 0" class="key-pool-list">
              <div v-for="(key, idx) in keyPoolKeys" :key="idx" class="key-pool-item">
                <div class="key-pool-item-info">
                  <span class="key-pool-item-label">{{ key.label }}</span>
                  <code class="key-pool-item-key">{{ key.key }}</code>
                  <span :class="'key-pool-status status-' + key.status">
                    {{ key.status === 'active' ? '可用' : key.status === 'rate_limited' ? '限流中' : '已禁用' }}
                  </span>
                  <span class="key-pool-stats">成功{{ key.success_count }} / 共{{ key.total_calls }}次</span>
                </div>
                <div class="key-pool-item-actions">
                  <button v-if="key.status !== 'active'" class="btn btn-text" @click="resetKey(key.key)" title="重置状态">
                    <span v-html="getIcon('refresh', 12)"></span>
                  </button>
                  <button class="btn btn-text btn-danger" @click="removeKeyFromPool(key.key)" title="删除">
                    <span v-html="getIcon('trash', 12)"></span>
                  </button>
                </div>
              </div>
            </div>
            <div v-else class="key-pool-empty">
              暂无密钥，添加后自动启用容灾切换
            </div>

            <!-- 密钥池操作 -->
            <div class="key-pool-actions">
              <button class="btn btn-secondary" @click="loadKeyPool">
                <span v-html="getIcon('refresh', 14)"></span>
                刷新状态
              </button>
              <button class="btn btn-secondary" @click="testKeyPool" :disabled="keyPoolKeys.length === 0">
                <span v-html="getIcon('check', 14)"></span>
                测试密钥池
              </button>
            </div>
          </div>
        </div>

        <!-- 短剧设置 -->
        <div v-if="activeSection === 'short'" class="settings-panel">
          <h3 class="panel-title">短剧设置</h3>
          <p class="panel-desc">配置短剧生成的全局参数</p>
          <div class="form-grid">
            <div class="form-item full">
              <label class="form-label">短剧风格一致性提示词</label>
              <textarea v-model="settings.shortDramaStylePrompt" class="form-textarea" rows="4" placeholder="全局风格提示词，会自动添加到每个镜头..."></textarea>
            </div>
          </div>
        </div>

        <!-- 工作流模板管理 -->
        <!-- 上传管理 -->
        <div v-if="activeSection === 'upload'" class="settings-panel">
          <h3 class="panel-title">上传管理</h3>
          <p class="panel-desc">上传工作流模板、ComfyUI插件、模型文件，自动安装到对应目录</p>
          <UploadManager />
        </div>

        <div v-if="activeSection === 'workflow'" class="settings-panel">
          <h3 class="panel-title">工作流模板管理</h3>
          <p class="panel-desc">管理和测试视频生成工作流模板，先测试通过后才能使用</p>
          <WorkflowUpdatePanel @updated="onWorkflowUpdated" />
          <WorkflowManager :key="workflowListKey" @use="onUseWorkflow" />
        </div>

        <!-- 缓存管理 -->
        <div v-if="activeSection === 'diagnostics'" class="settings-panel">
          <EnvironmentDiagnostics />
        </div>

        <div v-if="activeSection === 'cache'" class="settings-panel">
          <h3 class="panel-title">缓存管理</h3>
          <p class="panel-desc">管理本地缓存数据，释放存储空间</p>
          <div class="cache-info">
            <div class="cache-item">
              <span class="cache-label">
                <span v-html="getIcon('drama', 14, '#8AAE3C')"></span>
                短剧缓存
              </span>
              <span class="cache-size">{{ shortCacheSize }}</span>
            </div>
            <div class="cache-item">
              <span class="cache-label">
                <span v-html="getIcon('image', 14, '#8AAE3C')"></span>
                素材库缓存
              </span>
              <span class="cache-size">{{ assetCacheSize }}</span>
            </div>
          </div>
          <div class="form-actions">
            <button class="btn btn-secondary danger" @click="clearCache">
              <span v-html="getIcon('trash', 14)"></span>
              清除所有缓存
            </button>
          </div>
        </div>

        <!-- 手机访问（局域网） -->
        <div v-if="activeSection === 'mobile'" class="settings-panel">
          <h3 class="panel-title">手机访问</h3>
          <p class="panel-desc">手机连同一个 WiFi，扫码或直接输地址，用浏览器打开即可，不用装 App。</p>
          <div class="mobile-connect">
            <div class="mobile-qr">
              <img v-if="qrSrc && lanAccess" :src="qrSrc" alt="手机访问二维码" />
              <span v-else class="mobile-qr-empty">{{ connectLoading ? '检测中…' : (lanAccess ? '暂无二维码' : '未开启') }}</span>
            </div>
            <div class="mobile-info">
              <div class="form-item full">
                <label class="form-label">允许手机 / 局域网设备访问</label>
                <label class="lan-switch">
                  <input type="checkbox" :checked="lanAccess" :disabled="lanBusy || !isDesktopShell" @change="onLanToggle" />
                  <span>{{ lanBusy ? '切换中…' : (lanAccess ? '已开启（监听 0.0.0.0）' : '已关闭（仅本机 127.0.0.1）') }}</span>
                </label>
                <p class="panel-desc">
                  默认关闭，只有这台电脑能访问后端。开启后会重启后端，正在跑的任务可能中断；同一 WiFi 下的设备才能扫码连接，<b>没扫过码的设备一律被拒绝</b>。
                  <template v-if="!isDesktopShell">（当前是网页模式，需在 config.json 里把 host 改成 0.0.0.0 后重启后端）</template>
                </p>
              </div>
              <div class="form-item full">
                <label class="form-label">手机访问地址</label>
                <input class="form-input" :value="lanAccess ? (connectInfo.url || '正在检测局域网地址…') : '未开启（仅本机可用）'" readonly />
              </div>
              <ul v-if="lanAccess && connectInfo.urls.length > 1" class="mobile-urls">
                <li v-for="u in connectInfo.urls" :key="u">{{ u }}</li>
              </ul>
              <p class="panel-desc">
                手机扫一次码就完成配对，之后直接打开域名即可；换码后所有手机都要重新扫。
              </p>
              <p class="panel-desc">
                打不开依次查：手机是否同一 WiFi、Windows 防火墙是否放行 {{ connectInfo.port }} 端口、
                路由器是否开了访客网络隔离。
              </p>
              <div class="form-actions">
                <button class="btn btn-secondary" @click="loadConnectInfo">
                  <span v-html="getIcon('refresh', 14)"></span>
                  刷新地址
                </button>
                <button class="btn btn-secondary" :disabled="regenerating || !lanAccess" @click="regeneratePairing">
                  <span v-html="getIcon('link', 14)"></span>
                  {{ regenerating ? '生成中…' : '重新生成配对码' }}
                </button>
              </div>
            </div>
          </div>
        </div>

        <!-- 本地 MCP -->
        <div v-if="activeSection === 'mcp'" class="settings-panel">
          <h3 class="panel-title">本地 MCP 入口</h3>
          <p class="panel-desc">
            让本机 AI Agent（Claude Desktop / Cursor 等）通过 MCP 直接调用柚绘：查询项目、拆镜、提交生成、查看成片。仅允许本机访问，并使用配对令牌鉴权。
          </p>
          <div class="mcp-card">
            <div class="mcp-row">
              <span class="mcp-label">接口地址</span>
              <code class="mcp-code">{{ mcpInfo?.url || '加载中…' }}</code>
            </div>
            <div class="mcp-row">
              <span class="mcp-label">访问令牌</span>
              <code class="mcp-code">{{ maskToken(mcpInfo?.token) }}</code>
            </div>
            <div class="mcp-row">
              <span class="mcp-label">可用工具</span>
              <div class="mcp-tools">
                <span v-for="name in (mcpInfo?.tools || [])" :key="name" class="mcp-tool">{{ name }}</span>
              </div>
            </div>
            <div class="form-actions">
              <button class="btn btn-secondary" @click="loadMcpInfo" :disabled="mcpLoading">
                {{ mcpLoading ? '加载中…' : '刷新' }}
              </button>
              <button class="btn btn-primary" @click="copyMcpConfig" :disabled="!mcpInfo">
                {{ mcpCopyTip || '复制客户端配置' }}
              </button>
            </div>
            <p class="panel-desc mcp-note">
              把复制的 JSON 放到 MCP 客户端的服务器配置里；令牌等同本机访问权限，不要发给别人。
            </p>
          </div>
        </div>

        <!-- 关于 -->
        <div v-if="activeSection === 'about'" class="settings-panel">
          <h3 class="panel-title">关于</h3>
          <p class="panel-desc">柚绘 - 本地AI视频生成工具</p>
          <div class="about-info">
            <div class="about-item">
              <span class="about-label">版本</span>
              <span class="about-value">v{{ APP_VERSION }}</span>
            </div>
            <div class="about-item">
              <span class="about-label">技术栈</span>
              <span class="about-value">Tauri 2 + Vue 3 + FastAPI</span>
            </div>
            <div class="about-item">
              <span class="about-label">支持模型</span>
              <span class="about-value">MiniMax H3 / LXH 2.5 / 可灵 / 即梦</span>
            </div>
            <div class="about-item">
              <span class="about-label">工作流数量</span>
              <span class="about-value">{{ workflowCount }} 个</span>
            </div>
          </div>
        </div>
      </main>
    </div>
  </div>
</template>

<script setup lang="ts">
import { toast } from '../lib/toast'
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { API_BASE_URL, WS_BASE_URL, apiFetch } from '../lib/api-base'
import { useSettingsStore } from '../stores/settings'
import WorkflowManager from '../components/WorkflowManager.vue'
import WorkflowUpdatePanel from '../components/WorkflowUpdatePanel.vue'
import { useShortDramaStore } from '../stores/shortDrama'
import { useAssetLibraryStore } from '../stores/assetLibrary'
import { getIconSvg } from '../assets/icons'
import UploadManager from '../components/UploadManager.vue'
import EnvironmentDiagnostics from '../components/EnvironmentDiagnostics.vue'
import { getMcpInfo } from '../lib/api-services'
import { APP_VERSION } from '../lib/version'

const API_BASE = API_BASE_URL
const route = useRoute()

const settingsStore = useSettingsStore()
const shortDramaStore = useShortDramaStore()
const assetLibraryStore = useAssetLibraryStore()

const settings = computed(() => settingsStore.settings)
const models = computed(() => settingsStore.models)
const workflowCount = ref(11)
const workflowListKey = ref(0)

// API密钥池状态
const keyPoolKeys = ref<any[]>([])
const newKey = ref('')
const newKeyLabel = ref('')

// 当前选中的设置分类（支持 /settings?section=diagnostics 直达）
const activeSection = ref('model')
const sectionParam = typeof route.query.section === 'string' ? route.query.section : ''

// 本地 MCP 配置
const mcpInfo = ref<any>(null)
const mcpLoading = ref(false)
const mcpCopyTip = ref('')

function maskToken(token?: string) {
  if (!token) return '未生成'
  if (token.length <= 10) return '••••••'
  return `${token.slice(0, 4)}••••••${token.slice(-4)}`
}

async function loadMcpInfo() {
  mcpLoading.value = true
  try {
    mcpInfo.value = await getMcpInfo()
  } catch (e) {
    toast.notify('读取 MCP 配置失败：' + (e instanceof Error ? e.message : String(e)))
  } finally {
    mcpLoading.value = false
  }
}

async function copyMcpConfig() {
  if (!mcpInfo.value) return
  const text = JSON.stringify(mcpInfo.value.config || {}, null, 2)
  try {
    await navigator.clipboard.writeText(text)
  } catch {
    const ta = document.createElement('textarea')
    ta.value = text
    ta.style.position = 'fixed'
    ta.style.opacity = '0'
    document.body.appendChild(ta)
    ta.select()
    document.execCommand('copy')
    document.body.removeChild(ta)
  }
  mcpCopyTip.value = '已复制'
  window.setTimeout(() => { mcpCopyTip.value = '' }, 1800)
}

// 手机访问：局域网地址 + 二维码（release 版没有控制台，只能在这里给用户看）
const connectInfo = ref({ url: '', urls: [] as string[], port: 8001, lan_enabled: false })
const connectLoading = ref(false)
const qrSrc = ref('')
const regenerating = ref(false)

// 局域网访问开关：默认关（后端只监听 127.0.0.1），由桌面壳持久化并重启后端生效
const isDesktopShell = '__TAURI_INTERNALS__' in window
const lanAccess = ref(false)
const lanBusy = ref(false)

function onLanToggle(event: Event) {
  const checked = (event.target as HTMLInputElement).checked
  void toggleLanAccess(checked)
}

async function toggleLanAccess(enabled: boolean) {
  if (!isDesktopShell) return
  lanBusy.value = true
  try {
    const { invoke } = await import('@tauri-apps/api/core')
    await invoke('set_lan_access', { enabled })
    lanAccess.value = enabled
    // set_lan_access 会重启后端，等它重新健康再刷新地址/二维码
    for (let i = 0; i < 40; i++) {
      await new Promise((r) => setTimeout(r, 500))
      try {
        const r = await apiFetch('/health', { timeout: 2000, silent: true })
        if (r.ok) break
      } catch {
        // 后端还在起，继续等
      }
    }
    await loadConnectInfo()
    toast.success(
      enabled ? '已开启局域网访问' : '已关闭局域网访问',
      enabled ? '手机连同一 WiFi 后扫码即可' : '后端现在只监听 127.0.0.1'
    )
  } catch (e) {
    toast.notify('切换失败：' + (e instanceof Error ? e.message : String(e)))
    await loadConnectInfo()
  } finally {
    lanBusy.value = false
  }
}

async function regeneratePairing() {
  if (!window.confirm('换新配对码后，已经连上的手机都要重新扫码，继续？')) return
  regenerating.value = true
  try {
    const r = await apiFetch('/auth/regenerate', { method: 'POST' })
    if (!r.ok) return
    toast.success('配对码已更新', '用下面的二维码重新扫一次')
    await loadConnectInfo()
  } finally {
    regenerating.value = false
  }
}

async function loadConnectInfo() {
  connectLoading.value = true
  try {
    const r = await apiFetch('/connect-info')
    if (r.ok) {
      const d = await r.json()
      connectInfo.value = {
        url: d.url || '',
        urls: Array.isArray(d.urls) ? d.urls : [],
        port: d.port || 8001,
        lan_enabled: !!d.lan_enabled,
      }
      lanAccess.value = connectInfo.value.lan_enabled
      if (connectInfo.value.url && connectInfo.value.lan_enabled) {
        qrSrc.value = `${API_BASE}/connect-qr?t=${Date.now()}&url=${encodeURIComponent(connectInfo.value.url)}`
      }
    }
  } catch {
    // 后端没起或取不到，界面显示"暂无二维码"
  } finally {
    connectLoading.value = false
  }
}

watch(activeSection, (v) => {
  if (v === 'mobile') void loadConnectInfo()
})

// 设置分类列表
const sections = [
  { id: 'model', label: '模型设置', icon: 'cpu' },
  { id: 'diagnostics', label: '环境诊断', icon: 'zap' },
  { id: 'mcp', label: '本地 MCP', icon: 'robot' },
  { id: 'mobile', label: '手机访问', icon: 'smartphone' },
  { id: 'ai', label: 'AI助手', icon: 'robot' },
  { id: 'short', label: '短剧设置', icon: 'drama' },
  { id: 'upload', label: '上传管理', icon: 'upload' },
  { id: 'workflow', label: '工作流管理', icon: 'workflow' },
  { id: 'cache', label: '缓存管理', icon: 'database' },
  { id: 'about', label: '关于', icon: 'info' },
]

const shortCacheSize = computed(() => {
  try {
    const data = localStorage.getItem('youhui_short_drama')
    return data ? (data.length / 1024).toFixed(1) + ' KB' : '0 KB'
  } catch {
    return '0 KB'
  }
})

const assetCacheSize = computed(() => {
  try {
    const data = localStorage.getItem('youhui_assets')
    return data ? (data.length / 1024).toFixed(1) + ' KB' : '0 KB'
  } catch {
    return '0 KB'
  }
})

function getIcon(name: string, size: number = 20, color: string = 'currentColor') {
  return getIconSvg(name, size, color)
}

function markThemeExplicit() {
  settingsStore.update({ theme: settings.value.theme, themeSetByUser: true })
}

function saveSettings() {
  settingsStore.save()
  toast.notify('设置已保存')
}

async function testConnection() {
  toast.notify('正在测试分析通道…')
  const started = Date.now()
  try {
    const res = await fetch(`${API_BASE_URL}/script-intel/analyze`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        text: '测试连接：林晚推开门，雨声压过了她的呼吸。',
        provider: (settings as any).analysisProvider || 'auto',
      }),
      cache: 'no-store',
    })
    const ms = Date.now() - started
    if (!res.ok) {
      toast.notify(`分析通道返回异常：HTTP ${res.status}`)
      return
    }
    const data: any = await res.json()
    const used = data?.provider_used || '未知通道'
    if (data?.degraded) {
      // 后端会说明为什么退化（没 key / 本地模型识别不出），原样透给用户
      toast.notify(`已降级到「${used}」：${String(data?.message || '').slice(0, 90)}`)
      return
    }
    toast.notify(`分析通道正常（${used}），耗时 ${ms}ms`)
  } catch (e) {
    toast.notify('连不上后端，请确认服务在运行：' + (e instanceof Error ? e.message : String(e)))
  }
}

function onWorkflowUpdated() {
  workflowListKey.value += 1
}

function onUseWorkflow(workflow: any) {
  // console.log('选择工作流:', workflow)
  settingsStore.settings.selectedWorkflow = workflow.id
  settingsStore.save()
  toast.notify('已选择工作流: ' + workflow.name + '，生成视频时将使用此工作流。')
}

function clearCache() {
  if (confirm('确定要清除所有缓存吗？这将删除所有未保存的项目数据。')) {
    shortDramaStore.clearCache()
    assetLibraryStore.clearCache()
    toast.notify('缓存已清除')
  }
}

// 加载密钥池状态
async function loadKeyPool() {
  try {
    const res = await apiFetch(API_BASE + '/key-pool/status')
    const data = await res.json()
    if (data.success) {
      keyPoolKeys.value = data.data.keys || []
    }
  } catch (e) {
    console.error('加载密钥池失败', e)
  }
}

// 添加密钥到密钥池
async function addKeyToPool() {
  if (!newKey.value.trim()) return
  try {
    const res = await apiFetch(API_BASE + '/key-pool/add', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ key: newKey.value.trim(), label: newKeyLabel.value.trim() })
    })
    const data = await res.json()
    if (data.success) {
      keyPoolKeys.value = data.data || []
      newKey.value = ''
      newKeyLabel.value = ''
    } else {
      toast.notify(data.detail || '添加失败')
    }
  } catch (e) {
    toast.notify('添加失败: ' + e)
  }
}

// 从密钥池删除密钥
async function removeKeyFromPool(key: string) {
  if (!confirm('确定删除该密钥？')) return
  try {
    const res = await apiFetch(API_BASE + '/key-pool/remove', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ key })
    })
    const data = await res.json()
    if (data.success) {
      keyPoolKeys.value = data.data || []
    }
  } catch (e) {
    console.error('删除失败', e)
  }
}

// 重置密钥状态
async function resetKey(key: string) {
  try {
    await apiFetch(API_BASE + '/key-pool/reset', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ key })
    })
    await loadKeyPool()
  } catch (e) {
    console.error('重置失败', e)
  }
}

// 测试密钥池连通性
async function testKeyPool() {
  try {
    const res = await apiFetch(API_BASE + '/key-pool/test', { method: 'POST' })
    const data = await res.json()
    if (data.success) {
      toast.notify('密钥池测试成功: ' + (data.data?.reply || ''))
    } else {
      toast.notify('测试失败: ' + (data.detail || '未知错误'))
    }
    await loadKeyPool()
  } catch (e) {
    toast.notify('测试失败: ' + e)
  }
}

onMounted(() => {
  if (sectionParam && sections.some((s) => s.id === sectionParam)) {
    activeSection.value = sectionParam
  }
  settingsStore.loadModels()
  loadKeyPool()
  void loadMcpInfo()
})
</script>

<style scoped>
.sub-title {
  margin: 20px 0 4px;
  font-size: 14px;
  font-weight: 600;
  color: #2C3323;
}
.settings {
  width: 100%;
  height: 100%;
  display: flex;
  flex-direction: column;
  background: #F1F3EE;
  overflow: hidden;
}

/* 顶部标题栏 */
.settings-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 16px 24px;
  background: var(--color-bg-card, #fff);
  border-bottom: 1px solid #EDF0E5;
  flex-shrink: 0;
}

.page-title {
  display: flex;
  align-items: center;
  gap: 10px;
  font-size: 18px;
  font-weight: 600;
  color: #2C3323;
  margin: 0;
}

.header-actions {
  display: flex;
  gap: 8px;
}

/* 主体：左右两栏 */
.settings-body {
  flex: 1;
  display: flex;
  overflow: hidden;
}

/* 左侧导航 */
.settings-nav {
  width: 220px;
  flex-shrink: 0;
  background: var(--color-bg-card, #fff);
  border-right: 1px solid #EDF0E5;
  padding: 12px 8px;
  overflow-y: auto;
}

.nav-item {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 12px;
  border-radius: 8px;
  cursor: pointer;
  transition: all 0.2s;
  margin-bottom: 2px;
}

.nav-item:hover {
  background: #F5F8EE;
}

.nav-item.active {
  background: #F5F8EE;
  font-weight: 600;
}

.nav-icon {
  display: flex;
  align-items: center;
  flex-shrink: 0;
}

.nav-label {
  flex: 1;
  font-size: 13px;
  color: #5A6348;
}

.nav-item.active .nav-label {
  color: #6B8A2E;
}

.nav-arrow {
  flex-shrink: 0;
  opacity: 0.6;
}

/* 右侧内容区 */
.settings-content {
  flex: 1;
  overflow-y: auto;
  padding: 24px;
}

.settings-panel {
  background: var(--color-bg-card, #fff);
  border-radius: 12px;
  padding: 24px;
  border: 1px solid #EDF0E5;
  max-width: 800px;
}

.panel-title {
  font-size: 16px;
  font-weight: 600;
  color: #2C3323;
  margin: 0 0 6px 0;
}

.panel-desc {
  font-size: 13px;
  color: #8A9278;
  margin: 0 0 20px 0;
  padding-bottom: 16px;
  border-bottom: 1px solid #EDF0E5;
}

/* 表单 */
.form-grid {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 16px;
}

.form-item {
  display: flex;
  flex-direction: column;
}

.form-item.full {
  grid-column: 1 / -1;
}

.form-label {
  display: block;
  font-size: 12px;
  font-weight: 500;
  color: #5A6348;
  margin-bottom: 6px;
}

.form-hint {
  margin: 8px 0 0;
  font-size: 12px;
  line-height: 1.5;
  color: var(--color-text-secondary, #6B7558);
}

.form-input, .form-select {
  padding: 9px 12px;
  border: 1px solid #D8E0C8;
  border-radius: 8px;
  font-size: 13px;
  outline: none;
  transition: all 0.2s;
  background: var(--color-bg-card, #fff);
}

.form-input:focus, .form-select:focus {
  border-color: #8AAE3C;
  box-shadow: 0 0 0 3px rgba(138, 174, 60, 0.15);
}

.form-textarea {
  width: 100%;
  padding: 10px 12px;
  border: 1px solid #D8E0C8;
  border-radius: 8px;
  font-size: 13px;
  font-family: inherit;
  resize: vertical;
  outline: none;
  transition: all 0.2s;
  background: var(--color-bg-card, #fff);
  box-sizing: border-box;
}

.form-textarea:focus {
  border-color: #8AAE3C;
  box-shadow: 0 0 0 3px rgba(138, 174, 60, 0.15);
}

.form-actions {
  display: flex;
  gap: 8px;
  margin-top: 20px;
  padding-top: 16px;
  border-top: 1px solid #EDF0E5;
}

/* 按钮 */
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

.btn-secondary.danger {
  color: #C25E1A;
  background: #FDF3ED;
  border-color: #F5D5C0;
}

.btn-secondary.danger:hover {
  background: #FAE8DC;
}

/* 缓存信息 */
.cache-info {
  background: #F5F8EE;
  border-radius: 8px;
  padding: 12px 16px;
  margin-bottom: 8px;
}

.cache-item {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 8px 0;
  font-size: 13px;
  color: #5A6348;
  border-bottom: 1px solid #E5EAD8;
}

.cache-item:last-child {
  border-bottom: none;
}

.cache-label {
  display: flex;
  align-items: center;
  gap: 8px;
}

.cache-size {
  font-weight: 600;
  color: #6B8A2E;
}

/* 关于信息 */
.about-info {
  background: #F5F8EE;
  border-radius: 8px;
  padding: 12px 16px;
}

.about-item {
  display: flex;
  justify-content: space-between;
  padding: 10px 0;
  font-size: 13px;
  border-bottom: 1px solid #E5EAD8;
}

.about-item:last-child {
  border-bottom: none;
}

.about-label {
  color: #8A9278;
}

.about-value {
  color: #2C3323;
  font-weight: 500;
}

/* API密钥池样式 */
.key-pool-section {
  margin-top: 24px;
  padding: 16px;
  background: #f8f9f5;
  border-radius: 8px;
  border: 1px solid #e8ebe0;
}
.key-pool-header {
  margin-bottom: 12px;
}
.key-pool-title {
  margin: 0 0 4px 0;
  font-size: 14px;
  font-weight: 600;
  color: #333;
  display: flex;
  align-items: center;
  gap: 6px;
}
.key-pool-hint {
  font-size: 12px;
  color: #888;
}
.key-pool-add {
  display: flex;
  gap: 8px;
  margin-bottom: 12px;
}
.key-pool-input {
  flex: 2;
}
.key-pool-label-input {
  flex: 1;
}
.key-pool-add-btn {
  white-space: nowrap;
}
.key-pool-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
  margin-bottom: 12px;
}
.key-pool-item {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 10px 12px;
  background: #fff;
  border-radius: 6px;
  border: 1px solid #e8ebe0;
}
.key-pool-item-info {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}
.key-pool-item-label {
  font-weight: 500;
  font-size: 13px;
  color: #333;
}
.key-pool-item-key {
  font-size: 12px;
  color: #666;
  background: #f0f0f0;
  padding: 2px 6px;
  border-radius: 4px;
  font-family: monospace;
}
.key-pool-status {
  font-size: 11px;
  padding: 2px 8px;
  border-radius: 10px;
  font-weight: 500;
}
.key-pool-status.status-active {
  background: #e8f5e9;
  color: #2e7d32;
}
.key-pool-status.status-rate_limited {
  background: #fff3e0;
  color: #e65100;
}
.key-pool-status.status-disabled {
  background: #ffebee;
  color: #c62828;
}
.key-pool-stats {
  font-size: 11px;
  color: #999;
}
.key-pool-item-actions {
  display: flex;
  gap: 4px;
}
.key-pool-empty {
  text-align: center;
  padding: 16px;
  color: #999;
  font-size: 13px;
}
.key-pool-actions {
  display: flex;
  gap: 8px;
}
.btn-text {
  background: none;
  border: none;
  padding: 4px 8px;
  cursor: pointer;
  color: #666;
  border-radius: 4px;
}
.btn-text:hover {
  background: #f0f0f0;
}
.btn-danger {
  color: #c62828;
}
.btn-danger:hover {
  background: #ffebee;
}

/* ========== 手机访问 ========== */
.mobile-connect {
  display: flex;
  gap: 24px;
  align-items: flex-start;
  flex-wrap: wrap;
}
.mobile-qr {
  width: 180px;
  height: 180px;
  flex: 0 0 auto;
  border: 1px solid #e6e9df;
  border-radius: 12px;
  background: #fff;
  display: flex;
  align-items: center;
  justify-content: center;
  overflow: hidden;
}
.mobile-qr img {
  width: 100%;
  height: 100%;
  object-fit: contain;
}
.mobile-qr-empty {
  font-size: 13px;
  color: #999;
}
.mobile-info {
  flex: 1 1 280px;
  min-width: 240px;
}
.mobile-warn {
  color: #c77700;
}
.lan-switch {
  display: flex;
  align-items: center;
  gap: 8px;
  cursor: pointer;
  font-size: 14px;
  user-select: none;
}
.lan-switch input[type='checkbox'] {
  width: 16px;
  height: 16px;
  accent-color: #8AAE3C;
  cursor: pointer;
}
.lan-switch input[type='checkbox']:disabled {
  cursor: not-allowed;
}
.mobile-urls {
  margin: 8px 0 0;
  padding-left: 18px;
  font-size: 13px;
  color: #666;
}
.mcp-card {
  border: 1px solid var(--color-border, #E6E9DE);
  border-radius: 12px;
  padding: 16px;
  background: var(--color-bg-card, #fff);
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.mcp-row { display: flex; align-items: flex-start; gap: 12px; }
.mcp-label { width: 76px; flex-shrink: 0; font-size: 13px; color: var(--color-text-secondary, #6B7558); padding-top: 3px; }
.mcp-code {
  flex: 1; min-width: 0; padding: 5px 9px; border-radius: 6px; font-size: 12px;
  background: rgba(128,128,128,.1); word-break: break-all; font-family: ui-monospace, Menlo, Consolas, monospace;
}
.mcp-tools { flex: 1; display: flex; flex-wrap: wrap; gap: 6px; }
.mcp-tool {
  font-size: 11px; padding: 3px 8px; border-radius: 999px;
  background: rgba(138,174,60,.14); color: #4D6B13;
}
.mcp-note { margin: 0; padding-bottom: 0; border-bottom: none !important; }
.mcp-card .form-actions { margin-top: 0; padding-top: 0; border-top: none; }
html.dark-mode:not(.mobile-mode) .mcp-card { background: #22271F; border-color: #2E3628; }
html.dark-mode:not(.mobile-mode) .mcp-tool { background: rgba(157,185,85,.16); color: #C6E082; }
html.dark-mode:not(.mobile-mode) .mcp-code { background: #1A1F17; color: #DFE6D4; }
</style>
