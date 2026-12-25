/**
 * 根据媒体地址判断类型。
 * 兼容普通扩展名、带查询串的地址，以及 /generate/file?filename=xxx.mp4&subfolder=... 这类服务端地址。
 * 返回空字符串表示地址里没有足够信息，由调用方结合任务/镜头字段判断。
 */
export function mediaKindFromUrl(url: string): 'video' | 'image' | '' {
  const raw = String(url || '').trim()
  if (!raw) return ''
  let decoded = raw
  try {
    decoded = decodeURIComponent(raw)
  } catch {
    /* 保留原始地址 */
  }
  if (/\.(png|jpe?g|webp|gif|bmp|avif|svg)(?:[?#&]|$)/i.test(decoded)) return 'image'
  if (/\.(mp4|mov|webm|mkv|m4v|avi)(?:[?#&]|$)/i.test(decoded)) return 'video'
  if (/[?&](?:type|format|output)=image(?:&|$)/i.test(decoded) || /[?&]type=image\//i.test(decoded)) return 'image'
  if (/[?&](?:type|format|output)=video(?:&|$)/i.test(decoded)) return 'video'
  return ''
}