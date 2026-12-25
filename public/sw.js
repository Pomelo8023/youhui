// 柚绘 - Service Worker离线缓存
// 缓存静态资源，支持离线访问，提升加载速度

const CACHE_NAME = 'youhui-cache-v2'
const CACHE_VERSION = '1.0.1'

// 需要缓存的静态资源
const STATIC_ASSETS = [
  '/',
  '/index.html',
  '/logo.svg',
  '/favicon.ico'
]

// 缓存策略配置
const CACHE_STRATEGIES = {
  // 静态资源：缓存优先，网络更新
  static: 'cache-first',
  // API请求：网络优先，缓存兜底
  api: 'network-first',
  // 图片：缓存优先
  image: 'cache-first',
  // 视频：不缓存（太大）
  video: 'network-only'
}

// 安装事件
self.addEventListener('install', (event) => {
  console.log('[Service Worker] 安装中...')
  
  event.waitUntil(
    caches.open(CACHE_NAME)
      .then((cache) => {
        console.log('[Service Worker] 缓存静态资源')
        return cache.addAll(STATIC_ASSETS)
      })
      .then(() => {
        console.log('[Service Worker] 安装完成')
        return self.skipWaiting()
      })
  )
})

// 激活事件
self.addEventListener('activate', (event) => {
  console.log('[Service Worker] 激活中...')
  
  event.waitUntil(
    caches.keys()
      .then((cacheNames) => {
        return Promise.all(
          cacheNames
            .filter((name) => name !== CACHE_NAME)
            .map((name) => {
              console.log(`[Service Worker] 删除旧缓存: ${name}`)
              return caches.delete(name)
            })
        )
      })
      .then(() => {
        console.log('[Service Worker] 激活完成')
        return self.clients.claim()
      })
  )
})

// 请求拦截
self.addEventListener('fetch', (event) => {
  const request = event.request
  const url = new URL(request.url)
  
  // 只处理GET请求
  if (request.method !== 'GET') {
    return
  }
  
  // 跳过WebSocket
  if (request.url.includes('ws://') || request.url.includes('wss://')) {
    return
  }
  
  // 判断请求类型
  const requestType = getRequestType(request, url)
  
  // 根据类型选择缓存策略
  switch (requestType) {
    case 'static':
      event.respondWith(cacheFirst(request))
      break
    case 'image':
      event.respondWith(cacheFirst(request))
      break
    case 'api':
      event.respondWith(networkFirst(request))
      break
    case 'video':
      // 视频不缓存
      break
    default:
      event.respondWith(staleWhileRevalidate(request))
  }
})

// 判断请求类型
function getRequestType(request, url) {
  // 静态资源
  if (url.pathname.match(/\.(js|css|svg|png|jpg|jpeg|gif|webp|ico|woff|woff2|ttf)$/i)) {
    return 'static'
  }
  
  // 图片
  if (url.pathname.match(/\.(png|jpg|jpeg|gif|webp|svg)$/i)) {
    return 'image'
  }
  
  // 视频
  if (url.pathname.match(/\.(mp4|webm|ogg|mov)$/i)) {
    return 'video'
  }
  
  // API请求
  if (url.pathname.startsWith('/api/') || 
      url.pathname.startsWith('/generate') ||
      url.pathname.startsWith('/models') ||
      url.pathname.startsWith('/workflows')) {
    return 'api'
  }
  
  return 'other'
}

// 缓存优先策略
async function cacheFirst(request) {
  const cache = await caches.open(CACHE_NAME)
  const cachedResponse = await cache.match(request)
  
  if (cachedResponse) {
    // 命中缓存，后台更新
    updateCache(request, cache)
    return cachedResponse
  }
  
  // 未命中，从网络获取
  try {
    const networkResponse = await fetch(request)
    if (networkResponse.ok) {
      cache.put(request, networkResponse.clone())
    }
    return networkResponse
  } catch (error) {
    // 网络失败，返回离线页面
    return caches.match('/index.html')
  }
}

// 网络优先策略
async function networkFirst(request) {
  const cache = await caches.open(CACHE_NAME)
  
  try {
    const networkResponse = await fetch(request)
    if (networkResponse.ok) {
      cache.put(request, networkResponse.clone())
    }
    return networkResponse
  } catch (error) {
    // 网络失败，从缓存获取
    const cachedResponse = await cache.match(request)
    if (cachedResponse) {
      return cachedResponse
    }
    // 都失败，返回错误
    return new Response(JSON.stringify({
      error: '网络错误，且无缓存',
      offline: true
    }), {
      status: 503,
      headers: { 'Content-Type': 'application/json' }
    })
  }
}

// 缓存同时更新策略（Stale While Revalidate）
async function staleWhileRevalidate(request) {
  const cache = await caches.open(CACHE_NAME)
  const cachedResponse = await cache.match(request)
  
  // 后台更新缓存
  const networkPromise = fetch(request)
    .then((networkResponse) => {
      if (networkResponse.ok) {
        cache.put(request, networkResponse.clone())
      }
      return networkResponse
    })
    .catch(() => cachedResponse)
  
  // 返回缓存（如果有），否则等待网络
  return cachedResponse || networkPromise
}

// 后台更新缓存
async function updateCache(request, cache) {
  try {
    const networkResponse = await fetch(request)
    if (networkResponse.ok) {
      cache.put(request, networkResponse.clone())
    }
  } catch (error) {
    // 更新失败不影响返回
  }
}

// 消息处理
self.addEventListener('message', (event) => {
  const { type, data } = event.data
  
  switch (type) {
    case 'SKIP_WAITING':
      self.skipWaiting()
      break
    case 'CLEAR_CACHE':
      caches.keys().then((cacheNames) => {
        cacheNames.forEach((name) => caches.delete(name))
      })
      break
    case 'GET_CACHE_INFO':
      caches.open(CACHE_NAME).then((cache) => {
        cache.keys().then((keys) => {
          event.source.postMessage({
            type: 'CACHE_INFO',
            data: {
              cacheName: CACHE_NAME,
              version: CACHE_VERSION,
              itemCount: keys.length
            }
          })
        })
      })
      break
  }
})

console.log('[Service Worker] 已加载')
