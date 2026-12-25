import { createApp } from 'vue'
import { createPinia } from 'pinia'
import App from './App.vue'
import router from './router'
import './styles/global.css'
// 深色模式兼容层（必须在 global.css 之后加载，用于压过组件 scoped 里的浅色硬编码）
import './styles/dark-compat.css'
import { initTheme } from './lib/theme'
import { initPairing, isUnpaired, renderPairingNotice } from './lib/pairing'

// 首屏前先落主题，避免浅色闪一下再切暗色
initTheme()

const app = createApp(App)
app.use(createPinia())
app.use(router)

// 手机扫码带 ?t= 时先换 cookie；没配对的局域网设备直接给提示页，不挂半残界面
void initPairing()
  .then(isUnpaired)
  .then((unpaired) => {
    const mount = document.getElementById('app')
    if (unpaired && mount) {
      renderPairingNotice(mount)
      return
    }
    app.mount('#app')
  })
