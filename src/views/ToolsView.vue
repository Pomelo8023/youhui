<template>
  <div class="tools-view">
    <div class="tools-header">
      <h2 class="tools-title">工具箱</h2>
      <p class="tools-desc">提示词优化、工作流库、模型管理、上传工作流、生产工具</p>
    </div>
    <ToolsPanel />
  </div>
</template>

<script setup lang="ts">
import ToolsPanel from '../components/ToolsPanel.vue'
</script>

<style scoped>
.tools-view {
  padding: 20px;
  height: 100%;
  overflow-y: auto;
}
.tools-header {
  margin-bottom: 20px;
}
.tools-title {
  font-size: 22px;
  font-weight: 700;
  color: #2d3a1e;
  margin: 0 0 4px 0;
}
.tools-desc {
  font-size: 13px;
  color: #8a9a7b;
  margin: 0;
}
</style>
