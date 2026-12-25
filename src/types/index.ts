/**
 * 柚绘 - 核心类型定义
 */

// ============================================================
// 通用类型
// ============================================================

export interface ID {
  id: string;
}

export interface Timestamp {
  createdAt: number;
  updatedAt: number;
}

export interface BaseModel extends ID, Timestamp {}

// 模型信息
export interface ModelInfo {
  id: string;
  name: string;
  type: 'local' | 'cloud';
  description?: string;
  capabilities?: string[];
}

// ============================================================
// 生成相关类型
// ============================================================

export type GenerationStatus =
  | 'idle'        // 空闲
  | 'waiting'     // 等待中
  | 'generating'  // 生成中
  | 'success'     // 成功
  | 'error'       // 失败
  | 'cancelled';  // 已取消

export type GenerationMode =
  | 'T2VA'    // 文生视频
  | 'I2VA'    // 首帧生视频
  | 'FL2VA'   // 首尾帧生视频
  | 'L2VA'    // 尾帧生视频
  | 'Ref2VA'; // 参考图生视频

export type EngineType = 'local' | 'cloud' | 'hybrid';

export interface GenerationParams {
  prompt: string;
  negativePrompt?: string;
  resolution: string;
  duration: number;
  steps: number;
  seed: number;
  mode: GenerationMode;
  engine: EngineType;
  firstFrame?: string;
  lastFrame?: string;
  refImages?: string[];
  [key: string]: any;
}

export interface GenerationResult {
  id: string;
  status: GenerationStatus;
  progress: number;
  videoUrl?: string;
  imageUrl?: string;
  error?: string;
  startedAt?: number;
  completedAt?: number;
  metadata?: Record<string, any>;
}

// ============================================================
// 短剧相关类型
// ============================================================

export type ShotType = 'normal' | 'opening' | 'ending' | 'transition';

export interface Shot extends BaseModel {
  index: number;
  /** 归属集（1 起），旧数据没有这个字段时按第 1 集算 */
  episode?: number;
  title: string;
  type: ShotType;
  // 画面
  prompt: string;
  negativePrompt?: string;
  // 参数
  resolution: string;
  duration: number;
  steps: number;
  seed: number;
  mode: GenerationMode;
  // 镜头语言
  shotSize: string;      // 景别
  cameraAngle: string;    // 视角
  cameraMovement: string; // 运镜
  // 内容
  dialogue: string;       // 台词/旁白
  action: string;         // 人物动作
  scene: string;          // 归属场景
  sceneId?: string;       // 归属场景资产 id（@场景 引用来的）
  // 角色
  characterIds: string[]; // 出场角色
  /** 出场道具（道具库 id，生成时带入外观描述与参考图） */
  propIds?: string[];
  // 音频
  ambientSound: string;   // 环境音
  sfx: string;            // 特效音
  foley: string;          // 拟音
  transitionSound: string; // 过渡音
  bgm: string;            // BGM配乐
  refAudios: string[];    // 参考声音
  characterVoice: string; // 主角声线（= 角色卡锁定的 voiceId）
  /** true = 声音交给 H3 音画一体（参考音频引导），不跑 TTS */
  useNativeAudio?: boolean;
  voiceUrl?: string;     // 本镜台词已配好的音频（/data/tts/xxx.mp3）
  voiceStatus?: 'idle' | 'generating' | 'success' | 'error'; // 配音状态
  supportingVoice: string; // 配角声线
  narratorVoice: string;  // 旁白声线
  // 生成状态
  status: GenerationStatus;
  progress: number;
  result?: GenerationResult;
  taskId?: string;       // 生成任务ID
  outputUrl?: string;    // 输出视频URL
  outputPath?: string;   // 输出视频本地路径
  resultUrl?: string;    // 生成结果URL
  video_path?: string;   // 视频路径（兼容后端字段）
  consistencyPrompt?: string; // H3七层优化后的一致性提示词
  // 视图层辅助字段（模板中使用）
  name?: string;
  thumbnail?: string;
  firstFrame?: string;
  lastFrame?: string;
  /** 静帧：先静帧后开拍的产物（本机 /data/stills/... 可直接显示） */
  stillUrl?: string;
  /** 静帧的公网地址（云端模型拿它当首帧） */
  stillRemoteUrl?: string;
  /** 用户确认过这帧才允许开拍 */
  stillConfirmed?: boolean;
  refImages?: string[];
  boundCharacters?: string[];
  error?: string;
  output_path?: string;
  _reviewLoading?: boolean;
  _reviewResult?: { passed: boolean; score: number; issues: string[]; summary: string };
  _versions?: any[];
  _sheetLoading?: boolean;
  _sheetUrl?: string;
  // 其他
  notes?: string;
  tags?: string[];
}

export interface ShortDramaProject extends BaseModel {
  title: string;
  description: string;
  /** 原始剧本，剧本优先流程的唯一事实来源 */
  script?: string;
  shots: Shot[];
  characterIds: string[];
  sceneIds: string[];
  stylePrompt: string;
  globalParams: Partial<GenerationParams>;
  coverImage?: string;
  status: 'draft' | 'generating' | 'completed';
  /** 分集：剧集元信息与"故事记忆"（每集梗概，用于下一集的前情注入） */
  episodes?: EpisodeMeta[];
  /** 当前正在编辑/生成的集（1 起） */
  currentEpisode?: number;
}

/** 一集的元信息：梗概就是"故事记忆"，下一集生成时当前情提要喂给模型 */
export interface EpisodeMeta {
  index: number;
  title: string;
  /** 本集发生了什么（100~300 字最佳），跨集连贯靠它 */
  summary: string;
  updatedAt: number;
}

// ============================================================
// 角色相关类型
// ============================================================

export type CharacterGender = 'male' | 'female' | 'other';

export interface Character extends BaseModel {
  name: string;
  nickname?: string;
  gender: CharacterGender;
  age: number;
  description: string;
  appearance: string;      // 外貌描述
  personality: string;     // 性格描述
  background: string;      // 背景故事
  appearance_changes?: string; // 外貌变化（全生命周期）
  clothing_changes?: string;   // 服装变化（全生命周期）
  // 参考图
  avatar?: string;         // 头像
  referenceImages: string[]; // 参考图
  referenceImage?: string; // 单张参考图（兼容）
  imageUrl?: string;       // 图片URL（兼容）
  imagePath?: string;      // 图片路径（兼容）
  threeViewImage?: string; // 三视图
  // 语音（声音一致性：一个角色锁定一个音色，全剧都念这个）
  voiceSample?: string;    // 声音样本
  voiceType?: string;      // 声音类型/声音描述
  voiceId?: string;        // 锁定音色 id（tts VOICE_MAP / 预设音色）
  voiceName?: string;      // 音色显示名
  // 标签
  tags: string[];
  // 统计
  usageCount: number;
  // 其他
  notes?: string;
}

// ============================================================
// 场景相关类型
// ============================================================

export interface Scene extends BaseModel {
  name: string;
  description: string;
  environment: string;      // 环境描述
  lighting: string;         // 光照描述
  atmosphere: string;       // 氛围描述
  timeOfDay: string;        // 时间段
  weather: string;          // 天气
  locationType?: string;    // 地点类型
  // 参考图
  referenceImages: string[];
  referenceImage?: string; // 单张参考图（兼容）
  imageUrl?: string;       // 图片URL（兼容）
  imagePath?: string;      // 图片路径（兼容）
  conceptImage?: string;    // 概念图
  // 标签
  tags: string[];
  // 统计
  usageCount: number;
  // 其他
  notes?: string;
}

// ============================================================
// 道具相关类型
// ============================================================

export interface Prop extends BaseModel {
  name: string;
  description: string;
  category: string;
  propType?: string;
  appearance: string;
  image?: string;           // 图片（兼容前端上传）
  // 参考图
  referenceImages: string[];
  // 标签
  tags: string[];
  // 统计
  usageCount: number;
  // 其他
  notes?: string;
}

// ============================================================
// 音色资产（声音一致性的锚点）
// ============================================================

/**
 * 一个音色资产 = 一个可以在全剧反复使用的「声音」。
 * - voiceId：预设音色 id（见 /tts/voices），决定用什么底嗓说话
 * - refAudioPath：克隆参考音频（本地 TTS 用，未接引擎前先留空）
 * 角色卡通过 voiceId 指向音色资产，台词也可以通过 @音色 临时覆盖。
 */
export interface VoiceAsset extends BaseModel {
  name: string;
  voiceId: string;
  gender: 'male' | 'female' | 'neutral';
  description: string;
  refAudioPath?: string;
  sampleUrl?: string;
  tags: string[];
  usageCount: number;
}

// ============================================================
// 素材库相关类型
// ============================================================

export type AssetType = 'image' | 'video' | 'audio' | 'document';

export interface Asset extends BaseModel {
  name: string;
  type: AssetType;
  category: string;
  url: string;
  thumbnail?: string;
  description: string;
  tags: string[];
  fileSize?: number;
  duration?: number;
  resolution?: string;
  metadata?: Record<string, any>;
}

export interface AudioAsset extends Asset {
  type: 'audio';
  duration: number;
  category: 'bgm' | 'sfx' | 'foley' | 'ambient' | 'voice' | 'transition';
}

// ============================================================
// 模型相关类型
// ============================================================

export type ModelType = 'local' | 'cloud';

export interface ModelCapability {
  name: string;
  type: ModelType;
  description: string;
  params: Record<string, ModelParam>;
  output: {
    type: 'video' | 'image' | 'audio';
    format: string;
    hasAudio?: boolean;
  };
  requirements?: {
    vramGb?: number;
    models?: string[];
  };
}

export interface ModelParam {
  type: 'string' | 'int' | 'float' | 'boolean' | 'select' | 'image' | 'image_list';
  required: boolean;
  label: string;
  default?: any;
  options?: string[];
  min?: number;
  max?: number;
  maxLength?: number;
  maxCount?: number;
}

// ============================================================
// AI助手相关类型
// ============================================================

export type AIAssistantMode = 'chat' | 'image' | 'video';

export type MessageRole = 'user' | 'assistant' | 'system';

export interface ChatMessage {
  id: string;
  role: MessageRole;
  content: string;
  mode: AIAssistantMode;
  timestamp: number;
  imageUrl?: string;
  videoUrl?: string;
  loading?: boolean;
  error?: string;
}

export interface LLMConfig {
  baseUrl: string;
  apiKey: string;
  model: string;
  maxTokens?: number;
  temperature?: number;
}

// ============================================================
// 设置相关类型
// ============================================================

export interface GlobalSettings {
  // 模型
  defaultModel: string;
  defaultEngine: EngineType;
  // 生成参数
  defaultResolution: string;
  defaultDuration: number;
  defaultSteps: number;
  defaultSeed: number;
  // 短剧
  shortDramaStylePrompt: string;
  // 漫剧
  // AI助手
  llmConfig: LLMConfig;
  /** 剧本分析用哪个模型：auto=云端优先本地兜底 */
  analysisProvider?: 'auto' | 'cloud' | 'local';
  /** 本地分析模型（Ollama / LM Studio 的 OpenAI 兼容地址） */
  localLlmBaseUrl?: string;
  localLlmModel?: string;
  imageModel: string;
  videoModel: string;
  // UI
  theme: 'light' | 'dark';
  /** 用户是否显式切换过主题；旧版本默认浅色未显式切换时迁移为暗色 */
  themeSetByUser?: boolean;
  primaryColor: string;
  dangerColor: string;
  language: 'zh-CN' | 'en-US';
  // 性能
  autoSave: boolean;
  autoSaveInterval: number;
  enableCache: boolean;
  maxCacheSize: number;
  // 工作流
  selectedWorkflow: string;
  // 其他
  showTips: boolean;
  enableAnalytics: boolean;
}

// ============================================================
// 项目相关类型
// ============================================================

export type ProjectType = 'shortDrama' | 'comic';

export interface ProjectMeta extends BaseModel {
  type: ProjectType;
  title: string;
  description: string;
  coverImage?: string;
  status: 'draft' | 'generating' | 'completed';
  itemCount: number;
  lastOpenedAt: number;
}

// ============================================================
// 任务队列相关类型
// ============================================================

export interface QueueTask {
  id: string;
  type: 'video' | 'image' | 'batch';
  status: GenerationStatus;
  progress: number;
  priority: number;
  params: GenerationParams;
  result?: GenerationResult;
  createdAt: number;
  startedAt?: number;
  completedAt?: number;
  error?: string;
}

// ============================================================
// 快捷键相关类型
// ============================================================

export interface Shortcut {
  key: string;
  ctrl?: boolean;
  shift?: boolean;
  alt?: boolean;
  action: string;
  description: string;
}

// ============================================================
// 工具函数类型
// ============================================================

export type Nullable<T> = T | null;
export type Optional<T> = T | undefined;
export type DeepPartial<T> = {
  [P in keyof T]?: T[P] extends object ? DeepPartial<T[P]> : T[P];
};
