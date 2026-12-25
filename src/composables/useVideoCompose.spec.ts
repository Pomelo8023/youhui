import { describe, expect, it, vi } from 'vitest'
import {
  collectComposeShots,
  composeShotVideos,
  describeComposeResult,
  isComposableShot,
  toComposeShot,
} from './useVideoCompose'

vi.mock('../api/http', () => ({
  resolveApiUrl: (url: string) => `http://api.test${url}`,
  apiFetch: vi.fn(),
}))

const shot = (over: Record<string, unknown> = {}) => ({
  status: 'success',
  outputPath: '',
  outputUrl: '',
  resultUrl: '',
  video_path: '',
  dialogue: '',
  duration: 5,
  ...over,
})

describe('toComposeShot', () => {
  it('优先本地绝对路径', () => {
    expect(
      toComposeShot(shot({ outputPath: 'D:/out/1.mp4', outputUrl: '/data/1.mp4' })),
    ).toEqual({ video_path: 'D:/out/1.mp4', dialogue: '', duration: 5 })
  })

  it('没有本地路径时退回接口地址并补全域名', () => {
    expect(toComposeShot(shot({ resultUrl: '/data/2.mp4' })).video_path).toBe(
      'http://api.test/data/2.mp4',
    )
  })

  it('缺时长按 5 秒兜底', () => {
    expect(toComposeShot(shot({ duration: 0, outputPath: 'a.mp4' })).duration).toBe(5)
  })
})

describe('collectComposeShots', () => {
  it('只保留成功且有视频地址的镜头', () => {
    const list = [
      shot({ outputPath: 'a.mp4' }),
      shot({ status: 'failed', outputPath: 'b.mp4' }),
      shot({ outputUrl: '' }),
    ]
    expect(isComposableShot(list[0])).toBe(true)
    expect(collectComposeShots(list).map((s) => s.video_path)).toEqual(['a.mp4'])
  })
})

describe('composeShotVideos', () => {
  it('成功时解析输出、时长、大小和警告', async () => {
    const fetcher = vi.fn().mockResolvedValue({
      json: async () => ({
        success: true,
        data: {
          success: true,
          output_path: 'D:/out/final.mp4',
          url: '/data/final.mp4',
          size_mb: 12.5,
          duration: 21.2,
          warnings: ['第 2 镜无音轨'],
        },
      }),
    })

    const outcome = await composeShotVideos([shot({ outputPath: 'a.mp4' })], {
      fetcher: fetcher as any,
    })

    expect(fetcher).toHaveBeenCalledWith(
      '/video-compose/compose-from-shots',
      expect.objectContaining({ method: 'POST' }),
    )
    const body = JSON.parse((fetcher.mock.calls[0][1] as any).body)
    expect(body.add_subtitles).toBe(true)
    expect(body.shots).toHaveLength(1)
    expect(outcome).toMatchObject({
      success: true,
      outputPath: 'D:/out/final.mp4',
      url: '/data/final.mp4',
      sizeMb: 12.5,
      duration: 21.2,
      warnings: ['第 2 镜无音轨'],
    })
  })

  it('后端返回失败时不抛异常，带出错误文案', async () => {
    const fetcher = vi.fn().mockResolvedValue({
      json: async () => ({ success: false, detail: 'ffmpeg 未安装' }),
    })
    const outcome = await composeShotVideos([shot({ outputPath: 'a.mp4' })], {
      fetcher: fetcher as any,
    })
    expect(outcome.success).toBe(false)
    expect(outcome.error).toBe('ffmpeg 未安装')
  })

  it('网络异常时不抛异常', async () => {
    const fetcher = vi.fn().mockRejectedValue(new Error('ECONNREFUSED'))
    const outcome = await composeShotVideos([shot({ outputPath: 'a.mp4' })], {
      fetcher: fetcher as any,
    })
    expect(outcome.success).toBe(false)
    expect(outcome.error).toBe('ECONNREFUSED')
  })

  it('没有可合成镜头时直接返回，不发请求', async () => {
    const fetcher = vi.fn()
    const outcome = await composeShotVideos([shot({ status: 'failed' })], {
      fetcher: fetcher as any,
    })
    expect(fetcher).not.toHaveBeenCalled()
    expect(outcome.success).toBe(false)
    expect(outcome.error).toContain('没有可合成')
  })
})

describe('describeComposeResult', () => {
  it('成功时包含输出、时长、大小和警告', () => {
    const msg = describeComposeResult({
      success: true,
      outputPath: 'D:/final.mp4',
      url: '',
      sizeMb: 3.2,
      duration: 10,
      warnings: ['无音轨'],
      error: '',
    })
    expect(msg).toContain('D:/final.mp4')
    expect(msg).toContain('10.0秒')
    expect(msg).toContain('3.2MB')
    expect(msg).toContain('无音轨')
  })

  it('失败时把标题改成失败并带原因', () => {
    const msg = describeComposeResult(
      { success: false, outputPath: '', url: '', sizeMb: 0, duration: 0, warnings: [], error: '超时' },
      '合成完成！',
    )
    expect(msg).toBe('合成失败: 超时')
  })
})
