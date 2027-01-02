/**
 * 设置状态管理
 */
import { defineStore } from 'pinia';
import { ref, watch } from 'vue';
import type { GlobalSettings, LLMConfig, ModelInfo } from '../types';
import { API_BASE_URL, apiFetch } from '../lib/api-base';

const STORAGE_KEY = 'youhui_settings';
const SESSION_API_KEY = 'youhui_llm_api_key_session';

function readSessionApiKey(): string {
  try {
    return sessionStorage.getItem(SESSION_API_KEY) || '';
  } catch {
    return '';
  }
}

function writeSessionApiKey(value: string): void {
  try {
    if (value) sessionStorage.setItem(SESSION_API_KEY, value);
    else sessionStorage.removeItem(SESSION_API_KEY);
  } catch {
    /* 隐私模式忽略 */
  }
}

/** 持久化/导出设置时剔除 API Key，避免被数据备份带出 */
function withoutApiKey(settingsValue: GlobalSettings): GlobalSettings {
  const clone = JSON.parse(JSON.stringify(settingsValue)) as GlobalSettings;
  if (clone.llmConfig) {
    clone.llmConfig = { ...clone.llmConfig, apiKey: '' };
  }
  return clone;
}

const defaultSettings: GlobalSettings = {
  defaultModel: 'minimax-h3-local',
  defaultEngine: 'local',
  defaultResolution: '720p',
  defaultDuration: 5,
  defaultSteps: 12,
  defaultSeed: -1,
  shortDramaStylePrompt: '',
  llmConfig: {
    baseUrl: 'https://apihub.agnes-ai.cn/v1',
    apiKey: '',
    model: 'agnes-3.0-flash',
    maxTokens: 8192,
    temperature: 0.7,
  },
  analysisProvider: 'auto',
  localLlmBaseUrl: 'http://127.0.0.1:11434/v1',
  localLlmModel: 'qwen2.5:7b',
  imageModel: 'agnes-image-2.5-flash',
  videoModel: 'agnes-video-2.5-flash',
  theme: 'dark',
  themeSetByUser: false,
  primaryColor: '#8AAE3C',
  dangerColor: '#C25E1A',
  language: 'zh-CN',
  autoSave: true,
  autoSaveInterval: 300,
  enableCache: true,
  maxCacheSize: 1024,
  selectedWorkflow: 'minimax_h3_t2va_standard',
  showTips: true,
  enableAnalytics: false,
};

// 模型列表
const defaultModels: ModelInfo[] = [
  { id: 'minimax-h3-local', name: 'MiniMax H3 (本地)', type: 'local', description: '本地ComfyUI工作流调用' },
  { id: 'minimax-h3-cloud', name: 'MiniMax H3 (云端)', type: 'cloud', description: '云端API调用' },
  { id: 'agnes-video-cloud', name: 'Agnes Video 2.5 (云端)', type: 'cloud', description: 'Agnes云端视频生成，文生视频/首尾帧/参考图' },
];

function loadSettings(): GlobalSettings {
  try {
    const saved = localStorage.getItem(STORAGE_KEY);
    if (saved) {
      const parsed = JSON.parse(saved);
      const merged = { ...defaultSettings, ...parsed };
      const legacyApiKey = String(parsed?.llmConfig?.apiKey || '');
      const sessionApiKey = readSessionApiKey();
      if (legacyApiKey) writeSessionApiKey(legacyApiKey);
      merged.llmConfig = {
        ...defaultSettings.llmConfig,
        ...(merged.llmConfig || {}),
        apiKey: sessionApiKey || legacyApiKey || '',
      };
      // 旧版把 Key 明文写在 localStorage：读取后立即清除持久副本
      if (legacyApiKey) {
        try {
          localStorage.setItem(STORAGE_KEY, JSON.stringify(withoutApiKey(merged)));
        } catch {
          /* ignore */
        }
      }
      // 旧版本默认浅色：未显式切换过主题的旧设置一次性迁移到暗色
      if (merged.theme === 'light' && parsed?.themeSetByUser !== true) {
        merged.theme = 'dark';
      }
      // 旧版本默认用国际站 .com（国内网络解析超时）；官方国内节点为 .cn，原 API Key 通用
      const savedBaseUrl: string = merged.llmConfig?.baseUrl || '';
      if (/^https?:\/\/apihub\.agnes-ai\.com(\/|$)/i.test(savedBaseUrl)) {
        merged.llmConfig = {
          ...merged.llmConfig,
          baseUrl: savedBaseUrl.replace('apihub.agnes-ai.com', 'apihub.agnes-ai.cn'),
        };
      }
      return merged;
    }
  } catch (e) {
    console.error('[Settings] 加载设置失败:', e);
  }
  return { ...defaultSettings };
}

export const useSettingsStore = defineStore('settings', () => {
  const settings = ref<GlobalSettings>(loadSettings());
  const models = ref<ModelInfo[]>(defaultModels);

  // 保存到localStorage（API Key 只留在 sessionStorage，不落持久存储）
  function save() {
    try {
      writeSessionApiKey(settings.value.llmConfig?.apiKey || '');
      localStorage.setItem(STORAGE_KEY, JSON.stringify(withoutApiKey(settings.value)));
    } catch (e) {
      console.error('[Settings] 保存设置失败:', e);
    }
  }

  // 自动保存
  watch(settings, save, { deep: true });

  // 更新设置
  function update(patch: Partial<GlobalSettings>) {
    settings.value = { ...settings.value, ...patch };
  }

  // 更新LLM配置
  function updateLLMConfig(patch: Partial<LLMConfig>) {
    settings.value.llmConfig = { ...settings.value.llmConfig, ...patch };
  }

  // 加载模型列表：优先后端注册表，失败再退回内置三项
  async function loadModels() {
    try {
      const res = await apiFetch(`${API_BASE_URL}/models`, { silent: true });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();
      const list = (data?.models || []) as any[];
      if (Array.isArray(list) && list.length) {
        models.value = list.map((m) => ({
          id: m.id,
          name: m.name || m.id,
          type: m.type === 'cloud' ? 'cloud' : 'local',
          description: m.description || '',
        })) as ModelInfo[];
      }
    } catch (e) {
      console.warn('[Settings] 加载模型列表失败，使用内置列表:', e);
      models.value = defaultModels;
    }

    // 老版本 localStorage 里存的模型 id 可能已经不存在，自动纠正
    if (!models.value.some((m) => m.id === settings.value.defaultModel)) {
      settings.value.defaultModel = models.value[0]?.id || defaultSettings.defaultModel;
    }
  }

  // 重置设置
  function reset() {
    settings.value = { ...defaultSettings };
  }

  // 导出设置
  function exportSettings(): string {
    return JSON.stringify(withoutApiKey(settings.value), null, 2);
  }

  // 导入设置
  function importSettings(json: string): boolean {
    try {
      const parsed = JSON.parse(json);
      const currentApiKey = settings.value.llmConfig?.apiKey || '';
      const next = { ...defaultSettings, ...parsed };
      next.llmConfig = {
        ...defaultSettings.llmConfig,
        ...(next.llmConfig || {}),
        apiKey: currentApiKey,
      };
      settings.value = next;
      return true;
    } catch (e) {
      console.error('[Settings] 导入设置失败:', e);
      return false;
    }
  }

  // 清除缓存
  function clearCache() {
    const keys = Object.keys(localStorage);
    keys.forEach(key => {
      if (key.startsWith('youhui_cache_')) {
        localStorage.removeItem(key);
      }
    });
  }

  return {
    settings,
    models,
    update,
    updateLLMConfig,
    loadModels,
    reset,
    save,
    exportSettings,
    importSettings,
    clearCache,
  };
});
