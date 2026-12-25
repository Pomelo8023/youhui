/**
 * 素材库状态管理
 */
import { defineStore } from 'pinia';
import { ref, computed, watch } from 'vue';
import type { Character, Scene, Prop, Asset, AudioAsset, VoiceAsset } from '../types';

const STORAGE_KEY = 'youhui_asset_library';

function generateId(prefix: string): string {
  return prefix + '_' + Date.now() + '_' + Math.random().toString(36).substr(2, 9);
}

function loadData() {
  try {
    const saved = localStorage.getItem(STORAGE_KEY);
    if (saved) {
      const parsed = JSON.parse(saved);
      // 老数据没有 voices 字段，补一个空数组，避免下面 computed 取到 undefined
      return { voices: [], ...parsed };
    }
  } catch (e) {
    console.error('[AssetLibrary] 加载失败:', e);
  }
  return { characters: [], scenes: [], props: [], assets: [], audioAssets: [], voices: [] };
}

export const useAssetLibraryStore = defineStore('assetLibrary', () => {
  const data = ref(loadData());
  const activeTab = ref<'characters' | 'scenes' | 'props' | 'images' | 'videos' | 'audios'>('characters');
  const searchQuery = ref('');
  const selectedCategory = ref('all');

  const characters = computed(() => data.value.characters as Character[]);
  const scenes = computed(() => data.value.scenes as Scene[]);
  const props = computed(() => data.value.props as Prop[]);
  const assets = computed(() => data.value.assets as Asset[]);
  const audioAssets = computed(() => data.value.audioAssets as AudioAsset[]);
  const voices = computed(() => (data.value.voices || []) as VoiceAsset[]);

  const filteredVoices = computed(() => {
    let list = voices.value;
    if (searchQuery.value) {
      const q = searchQuery.value.toLowerCase();
      list = list.filter(v => v.name.toLowerCase().includes(q) || (v.description || '').toLowerCase().includes(q));
    }
    return list;
  });

  const filteredCharacters = computed(() => {
    let list = characters.value;
    if (searchQuery.value) {
      const q = searchQuery.value.toLowerCase();
      list = list.filter(c => c.name.toLowerCase().includes(q) || c.description.toLowerCase().includes(q));
    }
    return list;
  });

  const filteredScenes = computed(() => {
    let list = scenes.value;
    if (searchQuery.value) {
      const q = searchQuery.value.toLowerCase();
      list = list.filter(s => s.name.toLowerCase().includes(q) || s.description.toLowerCase().includes(q));
    }
    return list;
  });

  function importAll(payload: { characters?: any[], scenes?: any[], props?: any[], voices?: any[] }) {
    if (payload.characters) data.value.characters = payload.characters
    if (payload.scenes) data.value.scenes = payload.scenes
    if (payload.props) data.value.props = payload.props
    if (payload.voices) data.value.voices = payload.voices
  }

  function save() {
    try { localStorage.setItem(STORAGE_KEY, JSON.stringify(data.value)); }
    catch (e) { console.error('[AssetLibrary] 保存失败:', e); }
  }
  watch(data, save, { deep: true });

  // 角色操作
  function addCharacter(character?: Partial<Character>): Character {
    const newChar: Character = {
      id: generateId('char'),
      name: character?.name || '新角色',
      nickname: character?.nickname || '',
      gender: character?.gender || 'other',
      age: character?.age || 25,
      description: character?.description || '',
      appearance: character?.appearance || '',
      personality: character?.personality || '',
      background: character?.background || '',
      appearance_changes: character?.appearance_changes || '',
      clothing_changes: character?.clothing_changes || '',
      avatar: character?.avatar || '',
      referenceImages: character?.referenceImages || [],
      threeViewImage: character?.threeViewImage || '',
      voiceSample: character?.voiceSample || '',
      voiceType: character?.voiceType || '',
      voiceId: character?.voiceId || '',
      voiceName: character?.voiceName || '',
      tags: character?.tags || [],
      usageCount: 0,
      notes: character?.notes || '',
      createdAt: Date.now(),
      updatedAt: Date.now(),
    };
    data.value.characters.push(newChar);
    return newChar;
  }

  function updateCharacter(id: string, patch: Partial<Character>) {
    const idx = data.value.characters.findIndex((c: Character) => c.id === id);
    if (idx >= 0) {
      data.value.characters[idx] = { ...data.value.characters[idx], ...patch, updatedAt: Date.now() };
    }
  }

  function removeCharacter(id: string) {
    const idx = data.value.characters.findIndex((c: Character) => c.id === id);
    if (idx >= 0) data.value.characters.splice(idx, 1);
  }

  function getCharacter(id: string): Character | undefined {
    return data.value.characters.find((c: Character) => c.id === id);
  }

  // 场景操作
  function addScene(scene?: Partial<Scene>): Scene {
    const newScene: Scene = {
      id: generateId('scene'),
      name: scene?.name || '新场景',
      description: scene?.description || '',
      environment: scene?.environment || '',
      lighting: scene?.lighting || '',
      atmosphere: scene?.atmosphere || '',
      timeOfDay: scene?.timeOfDay || '白天',
      weather: scene?.weather || '晴',
      locationType: scene?.locationType || '',
      referenceImages: scene?.referenceImages || [],
      conceptImage: scene?.conceptImage || '',
      tags: scene?.tags || [],
      usageCount: 0,
      notes: scene?.notes || '',
      createdAt: Date.now(),
      updatedAt: Date.now(),
    };
    data.value.scenes.push(newScene);
    return newScene;
  }

  function updateScene(id: string, patch: Partial<Scene>) {
    const idx = data.value.scenes.findIndex((s: Scene) => s.id === id);
    if (idx >= 0) {
      data.value.scenes[idx] = { ...data.value.scenes[idx], ...patch, updatedAt: Date.now() };
    }
  }

  function removeScene(id: string) {
    const idx = data.value.scenes.findIndex((s: Scene) => s.id === id);
    if (idx >= 0) data.value.scenes.splice(idx, 1);
  }

  function getScene(id: string): Scene | undefined {
    return data.value.scenes.find((s: Scene) => s.id === id);
  }

  function getProp(id: string): Prop | undefined {
    return data.value.props.find((p: Prop) => p.id === id);
  }

  // 道具操作
  function addProp(prop?: Partial<Prop>): Prop {
    const newProp: Prop = {
      id: generateId('prop'),
      name: prop?.name || '新道具',
      description: prop?.description || '',
      category: prop?.category || '通用',
      propType: prop?.propType || prop?.category || '通用',
      appearance: prop?.appearance || '',
      referenceImages: prop?.referenceImages || [],
      tags: prop?.tags || [],
      usageCount: 0,
      notes: prop?.notes || '',
      createdAt: Date.now(),
      updatedAt: Date.now(),
    };
    data.value.props.push(newProp);
    return newProp;
  }

  function updateProp(id: string, patch: Partial<Prop>) {
    const idx = data.value.props.findIndex((p: Prop) => p.id === id);
    if (idx >= 0) {
      data.value.props[idx] = { ...data.value.props[idx], ...patch, updatedAt: Date.now() };
    }
  }

  function removeProp(id: string) {
    const idx = data.value.props.findIndex((p: Prop) => p.id === id);
    if (idx >= 0) data.value.props.splice(idx, 1);
  }

  // 素材操作
  function addAsset(asset: Partial<Asset>): Asset {
    const newAsset: Asset = {
      id: generateId('asset'),
      name: asset.name || '新素材',
      type: asset.type || 'image',
      category: asset.category || '未分类',
      url: asset.url || '',
      thumbnail: asset.thumbnail || '',
      description: asset.description || '',
      tags: asset.tags || [],
      fileSize: asset.fileSize,
      duration: asset.duration,
      resolution: asset.resolution,
      metadata: asset.metadata,
      createdAt: Date.now(),
      updatedAt: Date.now(),
    };
    data.value.assets.push(newAsset);
    return newAsset;
  }

  function removeAsset(id: string) {
    const idx = data.value.assets.findIndex((a: Asset) => a.id === id);
    if (idx >= 0) data.value.assets.splice(idx, 1);
  }

  // 音频素材操作
  function addAudioAsset(audio: Partial<AudioAsset>): AudioAsset {
    const newAudio: AudioAsset = {
      id: generateId('audio'),
      name: audio.name || '新音频',
      type: 'audio',
      category: audio.category || 'bgm',
      url: audio.url || '',
      thumbnail: audio.thumbnail || '',
      description: audio.description || '',
      tags: audio.tags || [],
      duration: audio.duration || 0,
      createdAt: Date.now(),
      updatedAt: Date.now(),
    };
    data.value.audioAssets.push(newAudio);
    return newAudio;
  }

  function removeAudioAsset(id: string) {
    const idx = data.value.audioAssets.findIndex((a: AudioAsset) => a.id === id);
    if (idx >= 0) data.value.audioAssets.splice(idx, 1);
  }

  // 音色操作
  function addVoice(voice?: Partial<VoiceAsset>): VoiceAsset {
    const newVoice: VoiceAsset = {
      id: generateId('voice'),
      name: voice?.name || '新音色',
      voiceId: voice?.voiceId || 'neutral_narrator',
      gender: voice?.gender || 'neutral',
      description: voice?.description || '',
      refAudioPath: voice?.refAudioPath || '',
      sampleUrl: voice?.sampleUrl || '',
      tags: voice?.tags || [],
      usageCount: 0,
      createdAt: Date.now(),
      updatedAt: Date.now(),
    };
    if (!data.value.voices) data.value.voices = [];
    data.value.voices.push(newVoice);
    return newVoice;
  }

  function updateVoice(id: string, patch: Partial<VoiceAsset>) {
    const idx = (data.value.voices || []).findIndex((v: VoiceAsset) => v.id === id);
    if (idx >= 0) {
      data.value.voices[idx] = { ...data.value.voices[idx], ...patch, updatedAt: Date.now() };
    }
  }

  function removeVoice(id: string) {
    const idx = (data.value.voices || []).findIndex((v: VoiceAsset) => v.id === id);
    if (idx >= 0) data.value.voices.splice(idx, 1);
  }

  function getVoice(id: string): VoiceAsset | undefined {
    return (data.value.voices || []).find((v: VoiceAsset) => v.id === id);
  }

  // 清空
  function clearAll() {
    data.value = { characters: [], scenes: [], props: [], assets: [], audioAssets: [], voices: [] };
  }

  // 导出/导入
  function exportData(): string {
    return JSON.stringify(data.value, null, 2);
  }

  function importData(json: string): boolean {
    try {
      const parsed = JSON.parse(json);
      data.value = { ...data.value, ...parsed };
      return true;
    } catch (e) {
      console.error('[AssetLibrary] 导入失败:', e);
      return false;
    }
  }

  // 从缓存加载
  function loadFromCache() {
    data.value = loadData();
  }

  // 清除缓存
  function clearCache() {
    localStorage.removeItem(STORAGE_KEY);
    clearAll();
  }

  return {
    data, activeTab, searchQuery, selectedCategory,
    characters, scenes, props, assets, audioAssets, voices,
    filteredCharacters, filteredScenes, filteredVoices,
    save,
    importAll,
    addCharacter, updateCharacter, removeCharacter, getCharacter,
    addScene, updateScene, removeScene, getScene,
    addProp, updateProp, removeProp, getProp,
    addAsset, removeAsset,
    addAudioAsset, removeAudioAsset,
    addVoice, updateVoice, removeVoice, getVoice,
    clearAll, exportData, importData,
    loadFromCache, clearCache,
  };
});
