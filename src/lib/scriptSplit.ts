/**
 * 柚绘 - 剧本拆镜的纯函数
 *
 * 页面只负责调接口和落数据，解析规则都放这里，方便单测。
 * 主路径是后端 /advanced/script/parse，结果要经过 normalizeParsedScenes 清洗；
 * 后端不可用时用 localSplit 兜底。
 */

export interface ParsedShot {
  scene?: string
  character?: string
  characters?: string[]
  dialogue?: string
  description?: string
  duration?: number
  camera?: string
  shotType?: string
  cameraMovement?: string
  cameraAngle?: string
  type?: string
}

/** 场景标题里常见的伪角色词，不当人名 */
const NOT_A_NAME = /^(场景|内景|外景|旁白|字幕|时间|地点|时长|画面)$/

/** 角色名去尾巴标点：`林晚）` → `林晚` */
export function cleanCharacterName(raw: string): string {
  return raw
    .replace(/^[\s@]+/, '')
    .replace(/[）)】\]、，。,.：:;；！!？?\s]+$/, '')
    .trim()
}

/** 只看标题、没有内容的镜头（如「【咖啡馆·日】」） */
export function isSceneTitleLine(text: string): boolean {
  const s = text.trim()
  return /^【.*】$/.test(s) || /^\[.*\]$/.test(s)
}

/** 去掉整行的场景括号：「【咖啡馆·日】」→「咖啡馆·日」 */
export function stripSceneBrackets(text: string): string {
  return text
    .trim()
    .replace(/^【(.*)】$/, '$1')
    .replace(/^\[(.*)\]$/, '$1')
    .trim()
}

/**
 * 清洗后端拆镜结果：
 * - 丢掉只有【场景】标题的假镜头
 * - 角色名去尾巴标点
 * - 场景名挂到该场景的每个镜头上
 */
export function normalizeParsedScenes(scenes: unknown[]): ParsedShot[] {
  const out: ParsedShot[] = []
  for (const raw of scenes) {
    const sc = (raw || {}) as { title?: string; shots?: unknown[] }
    const sceneTitle = stripSceneBrackets(String(sc.title || ''))
    for (const item of sc.shots || []) {
      const shot = (item || {}) as ParsedShot & {
        prompt?: string
        shot_type?: string
        camera_movement?: string
        camera_angle?: string
        scene?: string
        characters?: unknown[]
      }
      const desc = String(shot.description || shot.prompt || '').trim()
      // AI 分镜返回的是 characters 数组 + prompt；本地/高级拆镜返回 character + description，这里统一兼容
      const rawChars = Array.isArray(shot.characters) ? shot.characters : []
      const charList = rawChars
        .map((x) => cleanCharacterName(String(x || '')))
        .filter((n) => n && !NOT_A_NAME.test(n))
      const singleName = cleanCharacterName(String(shot.character || (charList[0] || '')))
      const name = singleName && !NOT_A_NAME.test(singleName) ? singleName : ''
      if (name && !charList.includes(name)) charList.unshift(name)
      if (!shot.dialogue && !name && isSceneTitleLine(desc)) continue
      const fallbackScene = stripSceneBrackets(String(shot.scene || ''))
      const sceneName = sceneTitle && sceneTitle !== '默认场景' ? sceneTitle : fallbackScene
      out.push({
        scene: sceneName && sceneName !== '默认场景' ? sceneName : '',
        character: name || undefined,
        characters: charList.length ? charList : undefined,
        dialogue: shot.dialogue || '',
        description: desc,
        duration: shot.duration,
        camera: shot.camera || (shot.shot_type ? String(shot.shot_type) : undefined),
        shotType: shot.shot_type ? String(shot.shot_type) : undefined,
        cameraMovement: shot.camera_movement ? String(shot.camera_movement) : undefined,
        cameraAngle: shot.camera_angle ? String(shot.camera_angle) : undefined,
        type: shot.type,
      })
    }
  }
  return out
}

/** 本地兜底：一行一个镜头，台词行识别「角色：台词」，【场景】行只当场景名 */
export function localSplit(text: string): ParsedShot[] {
  const out: ParsedShot[] = []
  let scene = ''
  for (const raw of String(text).split(/\n+/)) {
    const line = raw.trim()
    if (!line) continue
    if (isSceneTitleLine(line)) {
      scene = stripSceneBrackets(line)
      continue
    }
    const m = /^([^\s，。！？：:@]{1,8})[：:]\s*(.+)$/.exec(line)
    if (m) {
      const name = cleanCharacterName(m[1])
      if (name && !NOT_A_NAME.test(name)) {
        out.push({
          scene,
          character: name,
          dialogue: m[2],
          description: `${name}说：${m[2]}`,
          duration: Math.max(3, Math.min(15, Math.ceil(m[2].length / 5))),
          camera: '中景',
          type: 'dialogue',
        })
        continue
      }
    }
    out.push({
      scene,
      description: line,
      duration: Math.max(3, Math.min(15, Math.ceil(line.length / 10))),
      camera: line.length > 30 ? '全景' : '中景',
      type: 'action',
    })
  }
  return out
}

/** 从剧本里认出的人名：@名字 + 「名字：台词」 */
export function detectNames(text: string): string[] {
  const names = new Set<string>()
  for (const m of String(text).matchAll(/@([^\s@，。！？、：:]{1,12})/g)) names.add(m[1])
  for (const m of String(text).matchAll(/^\s*([^\s，。！？：:@]{1,8})[：:]/gm)) {
    const n = cleanCharacterName(m[1])
    if (n && !NOT_A_NAME.test(n)) names.add(n)
  }
  return Array.from(names).slice(0, 30)
}
