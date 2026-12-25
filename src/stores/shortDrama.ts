/**
 * 短剧状态管理
 */
import { defineStore } from 'pinia';
import { ref, computed, watch } from 'vue';
import type { Shot, ShortDramaProject, GenerationStatus } from '../types';

const STORAGE_KEY = 'youhui_short_drama';

function generateId(): string {
  return 'shot_' + Date.now() + '_' + Math.random().toString(36).substr(2, 9);
}

function createDefaultShot(index: number): Shot {
  return {
    id: generateId(),
    index,
    title: `镜头 ${index + 1}`,
    type: 'normal',
    prompt: '',
    negativePrompt: '',
    resolution: '768原生',
    duration: 5,
    steps: 12,
    seed: -1,
    mode: 'T2VA',
    shotSize: '未指定',
    cameraAngle: '未指定',
    cameraMovement: '无',
    dialogue: '',
    action: '',
    scene: '未指定',
    characterIds: [],
    propIds: [],
    ambientSound: '',
    sfx: '',
    foley: '',
    transitionSound: '',
    bgm: '',
    refAudios: [],
    characterVoice: '',
    supportingVoice: '',
    narratorVoice: '',
    status: 'idle',
    progress: 0,
    createdAt: Date.now(),
    updatedAt: Date.now(),
    notes: '',
    tags: [],
  };
}

function loadProject(): ShortDramaProject {
  try {
    const saved = localStorage.getItem(STORAGE_KEY);
    if (saved) {
      const parsed = JSON.parse(saved);
      return { script: '', ...parsed };
    }
  } catch (e) {
    console.error('[ShortDrama] 加载项目失败:', e);
  }
  return {
    id: 'project_' + Date.now(),
    title: '未命名短剧',
    description: '',
    script: '',
    shots: [createDefaultShot(0)],
    characterIds: [],
    sceneIds: [],
    stylePrompt: '',
    globalParams: {},
    status: 'draft',
    createdAt: Date.now(),
    updatedAt: Date.now(),
  };
}

export const useShortDramaStore = defineStore('shortDrama', () => {
  const project = ref<ShortDramaProject>(loadProject());
  const activeShotIndex = ref(0);
  const selectedShotIds = ref<string[]>([]);
  const isBatchMode = ref(false);

  // ==================== 分集 ====================
  if (!Array.isArray(project.value.episodes) || project.value.episodes.length === 0) {
    project.value.episodes = [{ index: 1, title: '第 1 集', summary: '', updatedAt: Date.now() }];
  }
  // 老项目没有 episode 字段，统一补成第 1 集，避免列表里分集统计对不上
  project.value.shots.forEach((s) => {
    if (!s.episode) s.episode = 1;
  });
  const currentEpisode = ref<number>(project.value.currentEpisode || 1);

  const episodeCount = computed(() => project.value.episodes?.length || 1);

  /** 当前集的镜头（老数据没有 episode 字段，按第 1 集算） */
  const episodeShots = computed(() =>
    project.value.shots.filter((s) => (s.episode || 1) === currentEpisode.value),
  );

  function setCurrentEpisode(n: number) {
    const total = episodeCount.value;
    currentEpisode.value = Math.min(Math.max(1, n), total);
    project.value.currentEpisode = currentEpisode.value;
    // 切集后把选中镜头落到本集第一镜
    const first = project.value.shots.findIndex((s) => (s.episode || 1) === currentEpisode.value);
    activeShotIndex.value = first >= 0 ? first : 0;
  }

  /** 新增一集：只加元信息，镜头按需再加 */
  function addEpisode(title?: string) {
    const next = episodeCount.value + 1;
    project.value.episodes!.push({
      index: next,
      title: title || `第 ${next} 集`,
      summary: '',
      updatedAt: Date.now(),
    });
    project.value.updatedAt = Date.now();
    setCurrentEpisode(next);
  }

  function removeEpisode(n: number) {
    const list = project.value.episodes || [];
    if (list.length <= 1) return;
    if (project.value.shots.some((s) => (s.episode || 1) === n)) return; // 还有镜头就别删
    project.value.episodes = list.filter((e) => e.index !== n).map((e, i) => ({ ...e, index: i + 1 }));
    project.value.shots.forEach((s) => {
      const ep = s.episode || 1;
      if (ep > n) s.episode = ep - 1;
    });
    project.value.updatedAt = Date.now();
    setCurrentEpisode(Math.min(n, project.value.episodes.length));
  }

  function getEpisodeMeta(n: number) {
    return (project.value.episodes || []).find((e) => e.index === n);
  }

  function setEpisodeSummary(n: number, summary: string) {
    const meta = getEpisodeMeta(n);
    if (!meta) return;
    meta.summary = summary;
    meta.updatedAt = Date.now();
    project.value.updatedAt = Date.now();
  }

  function setEpisodeTitle(n: number, title: string) {
    const meta = getEpisodeMeta(n);
    if (!meta) return;
    meta.title = title;
    project.value.updatedAt = Date.now();
  }

  /** 前情提要：第 N 集之前所有集的梗概拼起来（给模型看的故事记忆） */
  function storyMemoryBefore(n: number): string {
    return (project.value.episodes || [])
      .filter((e) => e.index < n && e.summary?.trim())
      .map((e) => `${e.title}：${e.summary.trim()}`)
      .join('\n');
  }

  /** 本集自己的梗概（没有就空） */
  const currentEpisodeSummary = computed(() => getEpisodeMeta(currentEpisode.value)?.summary || '');

  // 计算属性
  const shots = computed(() => project.value.shots);
  const activeShot = computed(() => project.value.shots[activeShotIndex.value]);
  const totalDuration = computed(() => project.value.shots.reduce((sum, s) => sum + s.duration, 0));
  const completedCount = computed(() => project.value.shots.filter(s => s.status === 'success').length);
  const generatingCount = computed(() => project.value.shots.filter(s => s.status === 'generating').length);
  const overallProgress = computed(() => {
    if (project.value.shots.length === 0) return 0;
    const total = project.value.shots.reduce((sum, s) => sum + s.progress, 0);
    return Math.round(total / project.value.shots.length);
  });

  // 保存到localStorage
  function save() {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(project.value));
    } catch (e) {
      console.error('[ShortDrama] 保存项目失败:', e);
    }
  }

  // 自动保存
  watch(project, save, { deep: true });

  // 镜头操作
  function addShot() {
    const newShot = createDefaultShot(project.value.shots.length);
    newShot.episode = currentEpisode.value;
    // 插到本集最后一镜后面，保证集内顺序不被串集打乱
    let lastSameEp = -1;
    project.value.shots.forEach((s, i) => {
      if ((s.episode || 1) === currentEpisode.value) lastSameEp = i;
    });
    const insertAt = lastSameEp >= 0 ? lastSameEp + 1 : project.value.shots.length;
    project.value.shots.splice(insertAt, 0, newShot);
    project.value.shots.forEach((s, i) => (s.index = i));
    activeShotIndex.value = insertAt;
    project.value.updatedAt = Date.now();
  }

  function insertShot(index: number) {
    const newShot = createDefaultShot(index);
    newShot.episode = project.value.shots[index]?.episode || currentEpisode.value;
    project.value.shots.splice(index, 0, newShot);
    // 重新排序
    project.value.shots.forEach((s, i) => s.index = i);
    activeShotIndex.value = index;
    project.value.updatedAt = Date.now();
  }

  function removeShot(index: number) {
    if (project.value.shots.length <= 1) return;
    project.value.shots.splice(index, 1);
    project.value.shots.forEach((s, i) => s.index = i);
    if (activeShotIndex.value >= project.value.shots.length) {
      activeShotIndex.value = project.value.shots.length - 1;
    }
    project.value.updatedAt = Date.now();
  }

  function setShots(newShots: Shot[]) {
    project.value.shots = newShots
  }

  function clearAllShots() {
    project.value.shots = [createDefaultShot(0)];
    activeShotIndex.value = 0;
    project.value.updatedAt = Date.now();
  }

  function duplicateShot(index: number) {
    const original = project.value.shots[index];
    const copy: Shot = {
      ...JSON.parse(JSON.stringify(original)),
      id: generateId(),
      index: index + 1,
      title: original.title + ' (副本)',
      status: 'idle',
      progress: 0,
      result: undefined,
      createdAt: Date.now(),
      updatedAt: Date.now(),
    };
    project.value.shots.splice(index + 1, 0, copy);
    project.value.shots.forEach((s, i) => s.index = i);
    activeShotIndex.value = index + 1;
    project.value.updatedAt = Date.now();
  }

  function moveShot(from: number, to: number) {
    if (from < 0 || from >= project.value.shots.length) return;
    if (to < 0 || to >= project.value.shots.length) return;
    const [shot] = project.value.shots.splice(from, 1);
    project.value.shots.splice(to, 0, shot);
    project.value.shots.forEach((s, i) => s.index = i);
    project.value.updatedAt = Date.now();
  }

  function selectShot(index: number) {
    activeShotIndex.value = index;
  }

  function updateShot(index: number, patch: Partial<Shot>) {
    if (index < 0 || index >= project.value.shots.length) return;
    project.value.shots[index] = { ...project.value.shots[index], ...patch, updatedAt: Date.now() };
    project.value.updatedAt = Date.now();
  }

  function updateActiveShot(patch: Partial<Shot>) {
    updateShot(activeShotIndex.value, patch);
  }

  // 批量选择
  function toggleShotSelection(id: string) {
    const idx = selectedShotIds.value.indexOf(id);
    if (idx >= 0) {
      selectedShotIds.value.splice(idx, 1);
    } else {
      selectedShotIds.value.push(id);
    }
  }

  function selectAllShots() {
    selectedShotIds.value = project.value.shots.map(s => s.id);
  }

  function deselectAllShots() {
    selectedShotIds.value = [];
  }

  function invertSelection() {
    const allIds = project.value.shots.map(s => s.id);
    selectedShotIds.value = allIds.filter(id => !selectedShotIds.value.includes(id));
  }

  // 生成状态
  function setShotStatus(index: number, status: GenerationStatus, progress?: number) {
    updateShot(index, { status, progress: progress ?? (status === 'generating' ? 0 : progress ?? 0) });
  }

  function resetAllStatus() {
    project.value.shots.forEach((s, i) => {
      s.status = 'idle';
      s.progress = 0;
      s.result = undefined;
    });
    project.value.updatedAt = Date.now();
  }

  // 项目操作
  function updateProject(patch: Partial<ShortDramaProject>) {
    project.value = { ...project.value, ...patch, updatedAt: Date.now() };
  }

  function newProject() {
    project.value = {
      id: 'project_' + Date.now(),
      title: '未命名短剧',
      description: '',
      shots: [createDefaultShot(0)],
      characterIds: [],
      sceneIds: [],
      stylePrompt: '',
      globalParams: {},
      status: 'draft',
      createdAt: Date.now(),
      updatedAt: Date.now(),
    };
    activeShotIndex.value = 0;
    selectedShotIds.value = [];
  }

  function exportProject(): string {
    return JSON.stringify(project.value, null, 2);
  }

  function importProject(json: string): boolean {
    try {
      const parsed = JSON.parse(json);
      project.value = parsed;
      activeShotIndex.value = 0;
      selectedShotIds.value = [];
      return true;
    } catch (e) {
      console.error('[ShortDrama] 导入项目失败:', e);
      return false;
    }
  }

  // 从缓存加载
  function loadFromCache() {
    project.value = loadProject();
  }

  // 清除缓存
  function clearCache() {
    localStorage.removeItem(STORAGE_KEY);
    newProject();
  }

  return {
    // 状态
    project,
    activeShotIndex,
    selectedShotIds,
    isBatchMode,
    // 计算属性
    shots,
    activeShot,
    totalDuration,
    completedCount,
    generatingCount,
    overallProgress,
    // 分集 + 故事记忆
    currentEpisode,
    currentEpisodeSummary,
    episodeCount,
    episodeShots,
    setCurrentEpisode,
    addEpisode,
    removeEpisode,
    getEpisodeMeta,
    setEpisodeSummary,
    setEpisodeTitle,
    storyMemoryBefore,
    // 方法
    save,
    addShot,
    insertShot,
    removeShot,
    setShots,
    clearAllShots,
    duplicateShot,
    moveShot,
    selectShot,
    updateShot,
    updateActiveShot,
    toggleShotSelection,
    selectAllShots,
    deselectAllShots,
    invertSelection,
    setShotStatus,
    resetAllStatus,
    updateProject,
    newProject,
    exportProject,
    importProject,
    loadFromCache,
    clearCache,
  };
});
