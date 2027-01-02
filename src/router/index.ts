import { createRouter, createWebHashHistory, type RouteRecordRaw } from 'vue-router'

// 路由懒加载 - 首屏只加载当前页面，切换时才加载对应组件
const routes: RouteRecordRaw[] = [
  { path: '/', redirect: '/create' },
  // ===== 手机端独立界面 =====
  { path: '/m', redirect: '/m/create' },
  {
    path: '/m/create',
    name: 'm-create',
    component: () => import('../mobile/MobileCreate.vue'),
    meta: { title: '创作', mobile: true }
  },
  {
    path: '/m/projects',
    name: 'm-projects',
    component: () => import('../mobile/MobileProjects.vue'),
    meta: { title: '项目', mobile: true }
  },
  {
    path: '/m/assets',
    name: 'm-assets',
    component: () => import('../mobile/MobileAssets.vue'),
    meta: { title: '素材库', mobile: true }
  },
  {
    path: '/m/tasks',
    name: 'm-tasks',
    component: () => import('../mobile/MobileTasks.vue'),
    meta: { title: '任务', mobile: true }
  },
  {
    path: '/m/more',
    name: 'm-more',
    component: () => import('../mobile/MobileMore.vue'),
    meta: { title: '更多', mobile: true }
  },
  {
    path: '/create',
    name: 'create',
    component: () => import('../views/ShortDrama.vue'),
    meta: { title: '创作', keepAlive: true }
  },
  {
    path: '/canvas',
    name: 'canvas',
    component: () => import('../views/CanvasView.vue'),
    meta: { title: '无限画布', keepAlive: false }
  },
  // 旧入口保留
  { path: '/short', redirect: '/create' },
  { path: '/comic', redirect: '/create' },
  {
    path: '/assets',
    name: 'assets',
    component: () => import('../views/AssetLibrary.vue'),
    meta: { title: '素材库', keepAlive: false }
  },
  {
    path: '/settings',
    name: 'settings',
    component: () => import('../views/Settings.vue'),
    meta: { title: '设置', keepAlive: false }
  },
  {
    path: '/models',
    name: 'models',
    component: () => import('../views/ModelManager.vue'),
    meta: { title: '模型管理', keepAlive: false }
  },
  {
    path: '/tools',
    name: 'tools',
    component: () => import('../views/ToolsView.vue'),
    meta: { title: '工具箱', keepAlive: false }
  },
  {
    path: '/projects',
    name: 'projects',
    component: () => import('../views/ProjectView.vue'),
    meta: { title: '项目流水线', keepAlive: false }
  },
]

const router = createRouter({
  history: createWebHashHistory(),
  routes,
  // 滚动行为 - 切换页面时回到顶部
  scrollBehavior() {
    return { top: 0 }
  },
})

function isMobileDevice(): boolean {
  try {
    const ua = navigator.userAgent || ''
    const mobileUa = /Android|iPhone|iPad|iPod|Mobile|MicroMessenger/i.test(ua)
    const touch = (navigator.maxTouchPoints || 0) > 1
    const narrow = window.innerWidth <= 820
    return mobileUa || (touch && narrow)
  } catch {
    return false
  }
}

// 全局前置守卫 - 设置页面标题 / 手机自动分流
router.beforeEach((to, _from, next) => {
  const title = to.meta?.title as string | undefined
  if (title) {
    document.title = `${title} - 柚绘`
  } else {
    document.title = '柚绘 - AI视频生成工作台'
  }
  // 手机访问一律进入独立手机端界面，不再提供切换电脑版（电脑端/Tauri 不受影响）
  const isMobileRoute = Boolean(to.meta?.mobile)
  if (!isMobileRoute && isMobileDevice() && to.path !== '/m' && !to.path.startsWith('/m/')) {
    const query = to.query && Object.keys(to.query).length ? to.query : undefined
    next({ path: '/m/create', query })
    return
  }
  next()
})

export default router
