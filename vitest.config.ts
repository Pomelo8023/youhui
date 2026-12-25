import { defineConfig } from 'vitest/config'
import vue from '@vitejs/plugin-vue'

/**
 * 前端单元测试配置
 * 只测纯逻辑与网络/提示这类基础层，不跑组件级 E2E（那是 Playwright 的事）。
 */
export default defineConfig({
  plugins: [vue()],
  test: {
    environment: 'happy-dom',
    include: ['src/**/*.spec.ts'],
    reporters: 'default',
  },
})
