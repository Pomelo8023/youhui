<template>
<div class="short-drama">
<!-- 批量操作-->
    <BatchOperationBar
      v-if="batchMode && selectedShotIds.length > 0"
      :visible="true"
      :selected-count="selectedShotIds.length"
      @clear-selection="clearSelection"
      @batch-generate="batchGenerate"
      @batch-duplicate="batchDuplicate"
      @batch-export="batchExport"
      @batch-delete="batchDelete"
      class="batch-bar"
/>

    <!-- 左栏：分镜列表-->
    <aside class="sidebar left">
<div class="sidebar-header">
<h3>分镜列表</h3>
        <div class="header-actions">
<button class="icon-btn" @click="clearAllShots" title="清空所有镜头">
            <span v-html="getIcon('trash', 14)"></span>
</button>
          <button class="icon-btn" @click="addShot" title="添加镜头">
<span v-html="getIcon('plus', 16)"></span>
</button>
</div>
</div>

      <!-- 视图切换 -->
      <div class="view-switcher">
<button
          class="view-btn"
          :class="{ active: shotViewMode === 'list' }"
          @click="shotViewMode = 'list'"
          title="列表视图"
>
<span v-html="getIcon('list', 14)"></span>
</button>
        <button
          class="view-btn"
          :class="{ active: shotViewMode === 'grid' }"
          @click="shotViewMode = 'grid'"
          title="网格视图"
>
<span v-html="getIcon('grid', 14)"></span>
</button>
        <button
          class="view-btn"
          :class="{ active: shotViewMode === 'timeline' }"
          @click="shotViewMode = 'timeline'"
          title="时间轴视图"
>
>
          <span v-html="getIcon('film', 14)"></span>
</button>
</div>

      <!-- 筛选标签-->
      <div class="filter-tabs">
<button
          v-for="tab in filterTabs"
          :key="tab.id"
          class="filter-tab"
          :class="{ active: currentFilter === tab.id }"
          @click="currentFilter = tab.id"
>
{{ tab.label }}
          <span class="filter-count">{{ getFilterCount(tab.id) }}</span>
</button>
</div>

      <!-- 列表视图 -->
      <div v-if="shotViewMode === 'list'" class="shot-list">
<div
          v-for="(shot, index) in filteredShots"
          :key="shot.id"
          class="shot-item"
          :class="{ active: activeShotIndex === shot.originalIndex }"
          @click="selectShot(shot.originalIndex)"
>
<div class="shot-index">{{ shot.originalIndex + 1 }}</div>
          <!-- WYSIWYG 缩略图 -->
          <div v-if="shot.thumbnail || shot.outputUrl" class="shot-thumb">
            <img v-if="shot.thumbnail" :src="mediaUrl(shot.thumbnail)" alt="" />
            <video v-else-if="shot.outputUrl" :src="mediaUrl(shot.outputUrl)" preload="metadata" muted />
            <span v-else class="thumb-placeholder">
              <span v-html="getIcon('image', 20, '#ccc')"></span>
            </span>
          </div>
          <div class="shot-info">
            <p class="shot-title">{{ shot.title }}</p>
            <p class="shot-desc truncate"><span v-if="(shot as any).episode > 1" class="shot-ep">第{{ (shot as any).episode }}集</span>{{ shot.prompt || '暂无描述' }}</p>
</div>
          <div class="shot-status">
<span class="status-badge" :class="shot.status">
              {{ getStatusText(shot.status) }}
            </span>
            <button
              v-if="shot.outputUrl || shot.outputPath"
              class="icon-btn preview-btn"
              @click.stop="previewVideo(shot)"
              title="预览"
>
<span v-html="getIcon('play', 12)"></span>
</button>
</div>
          <div class="shot-actions">
<button class="icon-btn" @click.stop="moveShotUp(shot.originalIndex)" title="上移" :disabled="shot.originalIndex === 0">
<span v-html="getIcon('chevron-up', 12)"></span>
</button>
            <button class="icon-btn" @click.stop="moveShotDown(shot.originalIndex)" title="下移" :disabled="shot.originalIndex === shots.length - 1">
<span v-html="getIcon('chevron-down', 12)"></span>
</button>
            <button class="icon-btn" @click.stop="duplicateShot(shot.originalIndex)" title="复制">
<span v-html="getIcon('copy', 12)"></span>
</button>
            <button class="icon-btn danger" @click.stop="removeShot(shot.originalIndex)" title="删除">
<span v-html="getIcon('trash', 12)"></span>
</button>
</div>
</div>
        <div v-if="filteredShots.length === 0" class="empty-shots empty-state-enhanced">
<div class="empty-icon-wrapper">
<span v-html="getIcon('film', 48, '#C8D0B8')"></span>
</div>
          <p class="empty-title">暂无镜头</p>
          <p class="empty-desc">点击右上角「+」按钮创建新项目</p>
          <button class="empty-action-btn" @click="addShot">
<span v-html="getIcon('plus', 14)"></span>
            <span>创建镜头</span>
</button>
</div>

        <!-- 添加镜头按钮（和漫剧的添加格子卡片保持一致） -->
        <div class="add-shot-btn" @click="addShot">
<span v-html="getIcon('plus', 16, '#8AAE3C')"></span>
          <span>添加镜头</span>
</div>
</div>

      <!-- 网格视图 -->
      <div v-else-if="shotViewMode === 'grid'" class="shot-grid-container">
<ShotGridView
          :shots="shotsForGrid"
          :active-shot-id="activeShot.id"
          :selected-shot-ids="selectedShotIds"
          :batch-mode="batchMode"
          @select-shot="handleGridSelect"
          @retry-shot="retryShot"
/>
</div>

      <!-- 时间轴视图-->
      <div v-else-if="shotViewMode === 'timeline'" class="shot-timeline-container">
<ShotTimelineView
          :shots="shotsForTimeline"
          :active-shot-id="activeShot.id"
          @select-shot="handleTimelineSelect"
/>
</div>

      <div class="sidebar-footer">
<div class="stats">
<span>{{ shots.length }} </span>
          <span>总时{{ totalDuration }}s</span>
</div>
        <div class="progress-bar">
<div class="progress-fill" :style="{ width: overallProgress + '%' }"></div>
</div>
        <span class="progress-text">{{ overallProgress }}%</span>
</div>
</aside>

    <!-- 区块一：分镜编辑器 -->
    <main class="main-content">
<div class="editor-header">
<div class="editor-title-group">
<!-- 工作区切-->
          <div class="workspace-switcher">
            <button
              class="ws-btn"
              :class="{ active: workspaceMode === 'script' }"
              @click="workspaceMode = 'script'"
            >
              <span v-html="getIcon('file', 14)"></span>
              <span>剧本</span>
            </button>

<button
              class="ws-btn"
              :class="{ active: workspaceMode === 'edit' }"
              @click="workspaceMode = 'edit'"
>
<span v-html="getIcon('edit', 14)"></span>
              <span>编辑</span>
</button>

            <button
              class="ws-btn"
              :class="{ active: workspaceMode === 'preview' }"
              @click="workspaceMode = 'preview'"
            >
              <span v-html="getIcon('play', 14)"></span>
              <span>预览</span>
</button>

            <button
              class="ws-btn ws-btn-canvas"
              @click="openCanvas"
              title="打开当前项目的无限画布"
            >
              <span v-html="getIcon('layers', 14)"></span>
              <span>画布</span>
            </button>
</div>
          <h2>{{ activeShot.title || "短剧创作" }}</h2>
</div>
        <div class="editor-actions">
          <!-- 模型选择 -->
          <ModelSelector
            v-model="selectedModelId"
            @change="handleModelChange"
            class="model-selector-wrapper"
/>
          <!-- 批量选择 -->
          <button class="btn btn-secondary" @click="toggleBatchMode" :class="{ active: batchMode }" title="批量选择模式">
<span v-html="getIcon('check-square', 14)"></span>
            <span>批量{{ batchMode ? '已开启' : '' }}</span>
</button>
          <button class="btn btn-primary" @click="oneClickProduction" title="一键成片：加 TTS 配音并合成全部镜头">
            <span v-html="getIcon('play', 14)"></span>
            <span>一键成片</span>
</button>
          <button class="btn btn-secondary" @click="composeVideo" :disabled="completedShots.length < 2" title="把所有已完成的镜头合成为一条整片">
            <span v-html="getIcon('film', 14)"></span>
            <span>合成视频</span>
</button>
          <button class="btn btn-secondary" @click="toggleChainMode" :class="{ active: chainMode }" title="链式生成：第 1 镜正常生成，第 2 镜起以上一镜尾帧作为首帧">
<span v-html="getIcon('link', 14)"></span>
            <span>链式{{ chainMode ? '已开' : '' }}</span>
</button>
          <button class="btn btn-secondary" @click="openSeedPanel" :class="{ active: globalSeedEnabled }" title="全局种子：开启后所有镜头继承同一个 seed，防止角色跨镜头漂移">
<span v-html="getIcon('settings', 14)"></span>
            <span>种子{{ globalSeedEnabled ? globalSeed : '' }}</span>
</button>
          <button class="btn btn-secondary" @click="openPromptTemplates" title="提示词模板：查看并微调各环节给 AI 的系统提示词">
            <span v-html="getIcon('edit', 14)"></span>
            <span>提示词模板</span>
</button>
          <button class="btn btn-secondary" @click="showHistory = true" title="查看最近生成历史">
            <span v-html="getIcon('history', 14)"></span>
            <span>历史</span>
</button>
          <button class="btn btn-secondary" @click="undo" :disabled="!canUndo" title="撤销上一步操作">
            <span v-html="getIcon('undo', 14)"></span>
            <span>撤销</span>
</button>
          <button class="btn btn-secondary" @click="redo" :disabled="!canRedo" title="重做已撤销的操作">
            <span v-html="getIcon('redo', 14)"></span>
            <span>重做</span>
</button>
          <button class="btn btn-secondary" @click="runPreCheck" title="生成前检查所有参数">
            <span v-html="getIcon('check-circle', 14)"></span>
            <span>预检</span>
</button>
          <button class="btn btn-secondary" @click="exportData" title="导出所有数据为 JSON 备份">
<span v-html="getIcon('download', 14)"></span>
            <span>导出</span>
</button>
          <button class="btn btn-secondary" @click="openStoryboardPanel" title="AI智能生成分镜">
<span v-html="getIcon('sparkles', 14)"></span>
            <span>智能分镜</span>
</button>
          <button class="btn btn-secondary" @click="showProjectPanel = true" title="项目管理">
<span v-html="getIcon('folder', 14)"></span>
            <span>项目</span>
</button>
          <button class="btn btn-secondary" @click="showTemplatePanel = true" title="模板">
            <span v-html="getIcon('layout', 14)"></span>
            <span>模板</span>
</button>
          <button class="btn btn-secondary" @click="showSubtitlePanel = true" title="字幕自动生成">
<span v-html="getIcon('text', 14)"></span>
            <span>字幕</span>
</button>

          <button class="btn btn-secondary" @click="importData" title="从 JSON 文件恢复数据">
<span v-html="getIcon('upload', 14)"></span>
            <span>导入</span>
</button>
          <button class="btn btn-secondary" @click="generateShot">
<span v-html="getIcon('play', 14)"></span>
            <span>生成当前</span>
</button>
          <button class="btn btn-primary" @click="generateAll()">
<span v-html="getIcon('zap', 14)"></span>
            <span>全部生成</span>
</button>
          <button class="btn btn-secondary" :class="{ loading: activeShot._reviewLoading }" @click="runVisualReview" :disabled="!activeShot.outputUrl || activeShot._reviewLoading" title="agnes-3.0-flash 多模态自动检查这一镜是否符合提示词、有无畸变">
            <span v-html="getIcon('check-circle', 14)"></span>
            <span>{{ activeShot._reviewLoading ? '质检中' : '质检' }}</span>
</button>
          <button class="btn btn-secondary" @click="saveShotVersion" :disabled="!activeShot.outputUrl" title="把当前结果存为一张版本图，方便对比">
<span v-html="getIcon('copy', 14)"></span>
            <span>存为版本</span>
</button>
          <button class="btn btn-secondary" @click="loadShotVersions" title="查看此镜头所有历史版本">
            <span v-html="getIcon('history', 14)"></span>
            <span>版本列表 ({{ activeShot._versions?.length || 0 }})</span>
</button>
          <button class="btn btn-primary one-click-btn" :class="{ loading: isOneClickRunning }" @click="oneClickProduction" :disabled="isOneClickRunning" title="一键提取角色、生成参考图、绑定分镜、批量生成并合成成片">
            <span v-html="getIcon('zap', 14)"></span>
            <span>{{ isOneClickRunning ? oneClickStatus : '一键成片' }}</span>
</button>
</div>
</div>

      <div class="editor-body" v-if="workspaceMode === 'edit'" :class="{ 'no-active-shot': !activeShot }">
<!-- 没有选中镜头时的空状-->
        <div v-if="!activeShot" class="editor-empty-state">
<div class="empty-icon-wrapper">
<span v-html="getIcon('film', 48, '#C8D0B8')"></span>
</div>
          <p class="empty-title">请选择一个镜头</p>
          <p class="empty-desc">从左侧分镜列表中选择一个镜头进行编辑</p>
          <button class="empty-action-btn" @click="addShot">
<span v-html="getIcon('plus', 14)"></span>
            <span>新建镜头</span>
</button>
</div>

        <!-- 生成进度实时显示 -->
        <div v-if="activeShot.status === 'generating'" class="generation-progress-bar">
<div class="progress-info">
<span class="progress-status">
              <span v-html="getIcon('zap', 14, '#8AAE3C')"></span>
              正在生成...
            </span>
            <span class="progress-percent">{{ activeShot.progress || 0 }}%</span>
</div>
          <div class="progress-track">
<div class="progress-fill-animated" :style="{ width: (activeShot.progress || 0) + '%' }"></div>
</div>
          <div class="progress-details">
<span>预估剩余时间：计算中...</span>
            <span v-if="generatingMessage">{{ generatingMessage }}</span>
</div>
</div>


        <!-- 画面描述 -->
        <div class="form-section">
<div class="prompt-header">
<label class="form-label">画面描述</label>
            <button class="ai-optimize-btn" @click="openPromptOptimizer" title="AI优化">
<span class="ai-optimize-icon" v-html="getIconSvg('robot', 10)"></span>
              <span>优化提示</span>
</button>
</div>
          <textarea
            v-model="activeShot.prompt"
            class="form-textarea"
            rows="4"
            placeholder="描述画面内，用 @角色@场景@道具引用资产..."
></textarea>
          <div v-if="activeShot.prompt && /@[\w\u4e00-\u9fff.-]+/.test(activeShot.prompt)" class="mention-preview" v-html="highlightMentions(activeShot.prompt)"></div>
          <div class="shot-prop-bind">
            <div class="shot-prop-head">
              <span class="shot-prop-label">出场道具</span>
              <button type="button" class="shot-prop-add" @click="openNewPropInput">{{ showNewPropInput ? '收起' : '+ 新建道具' }}</button>
            </div>
            <div v-if="showNewPropInput" class="shot-prop-new">
              <input
                ref="newPropInputRef"
                v-model="newPropName"
                class="shot-prop-input"
                maxlength="30"
                placeholder="输入道具名称，例如：旧怀表"
                @keydown.enter.prevent="confirmAddActiveShotProp"
                @keydown.esc.prevent="cancelNewPropInput"
              />
              <button type="button" class="shot-prop-confirm" :disabled="!newPropName.trim()" @click="confirmAddActiveShotProp">添加并绑定</button>
              <button type="button" class="shot-prop-cancel" @click="cancelNewPropInput">取消</button>
            </div>
            <div v-if="assetLibraryStore.props?.length" class="shot-prop-chips">
              <button
                v-for="p in assetLibraryStore.props"
                :key="p.id"
                type="button"
                class="shot-prop-chip"
                :class="{ active: (activeShot.propIds || []).includes(p.id) }"
                :title="p.appearance || p.description || '生成时带入道具外观与参考图'"
                @click="toggleActiveShotProp(p.id)"
              >
                {{ p.name }}
              </button>
            </div>
            <div v-else class="shot-prop-empty">素材库还没有道具，点「新建道具」快给这一镜加上</div>
          </div>
          <div v-if="activeShot._reviewResult" class="review-result" :class="activeShot._reviewResult.passed ? 'pass' : 'fail'">
<div class="review-head">质 {{ activeShot._reviewResult.passed ? '通过' : '不过' }} · 评分 {{ activeShot._reviewResult.score }}/100</div>
            <div v-if="activeShot._reviewResult.issues.length" class="review-issues">
<div v-for="(iss, i) in activeShot._reviewResult.issues" :key="i">· {{ iss }}</div>
</div>
            <div v-if="activeShot._reviewResult.summary" class="review-summary">{{ activeShot._reviewResult.summary }}</div>
</div>

          <!-- 生成视频 -->
          <div v-if="activeShot.status === 'generating' || activeShot.status === 'waiting'" class="gen-progress-box">
<div class="gen-spinner"></div>
            <div class="gen-progress-text">{{ generatingMessage || '生成..' }}</div>
</div>
          <div v-if="(activeShot as Shot).outputUrl" class="video-preview-box">
<video :src="mediaUrl((activeShot as Shot).outputUrl)" controls class="video-preview-player"></video>
            <!-- 手机上直接存进「下载」目录，不用回电脑拿 -->
            <a
              class="video-download-btn"
              :href="mediaUrl((activeShot as Shot).outputUrl)"
              :download="`镜头${activeShot.index + 1}.mp4`"
              target="_blank"
              rel="noopener"
            >
              <span v-html="getIcon('download', 14)"></span>
              下载到手机
            </a>
</div>
          <div v-else-if="activeShot.status === 'error'" class="gen-error-box">
生成失败：{{ (activeShot as Shot).error || '未知错误' }}
</div>
</div>

        <!-- 参数设置 -->
        <div class="form-grid">
<div class="form-item">
<label class="form-label">生成模式</label>
            <select v-model="activeShot.mode" class="form-select">
<option value="T2VA">文生视频</option>
              <option value="I2VA">首帧生</option>
              <option value="FL2VA">首尾帧生视频</option>
              <option value="L2VA">尾帧生</option>
              <option value="Ref2VA">参图生</option>
</select>
</div>
</div>

        <!-- 先静帧、后开拍：图便宜视频贵（与模式无关，始终可见） -->
        <div class="reference-upload-section">
          <div class="still-block">
            <div class="still-head">
              <span class="still-title">先静帧，再开拍</span>
              <span v-if="(activeShot as Shot).stillConfirmed" class="still-badge">已确认</span>
              <span v-else class="still-badge pending">未确认</span>
            </div>
            <div class="still-body">
              <div class="still-preview">
                <img v-if="stillPreviewUrl" :src="stillPreviewUrl" alt="静帧" />
                <span v-else class="still-empty">还没出静帧</span>
              </div>
              <div class="still-actions">
                <button class="btn btn-secondary" :disabled="stillLoading" @click="makeStill">
                  {{ stillLoading ? '出图中…' : (stillPreviewUrl ? '重新出静帧' : '出静帧') }}
                </button>
                <button class="btn btn-secondary" @click="uploadStillFromFile" title="用自己准备好的图（比如豆包生成的好图）当这一镜的画面">
                  上传图片当静帧
                </button>
                <input type="file" accept="image/*" id="stillUploadInput" class="hidden-file-input" @change="handleImageUpload($event, 'firstFrame')" />
                <button
                  v-if="stillPreviewUrl && !(activeShot as Shot).stillConfirmed"
                  class="btn btn-primary"
                  @click="confirmStill"
                >
                  确认这帧
                </button>
                <p class="still-tip">先定住画面，满意再开拍；不满意重抽，比视频便宜太多。</p>
              </div>
            </div>
          </div>
        </div>

        <!-- 首帧/尾帧/参图化上-->
        <div v-if="activeShot.mode !== 'T2VA'" class="reference-upload-section">
          <!-- 首帧上传 -->
          <div v-if="activeShot.mode === 'I2VA' || activeShot.mode === 'FL2VA'" class="upload-item">
<label class="upload-label">
              <span v-html="getIcon('image', 14, '#8AAE3C')"></span>
              首帧图片
            </label>
            <div class="upload-area" @click="triggerUpload('firstFrame')">
<img v-if="(activeShot as Shot).firstFrame" :src="mediaUrl((activeShot as Shot).firstFrame)" class="upload-preview" />
              <div v-else class="upload-placeholder">
<span v-html="getIcon('upload', 24, '#B8C0A8')"></span>
                <p>点击上传首帧图片</p>
</div>
</div>
            <input type="file" accept="image/*" class="hidden-file-input" :id="'firstFrameInput'" @change="handleImageUpload($event, 'firstFrame')" />
</div>

          <!-- 尾帧上传 -->
          <div v-if="activeShot.mode === 'FL2VA' || activeShot.mode === 'L2VA'" class="upload-item">
<label class="upload-label">
              <span v-html="getIcon('image', 14, '#8AAE3C')"></span>
              尾帧图片
            </label>
            <div class="upload-area" @click="triggerUpload('lastFrame')">
<img v-if="(activeShot as Shot).lastFrame" :src="mediaUrl((activeShot as Shot).lastFrame)" class="upload-preview" />
              <div v-else class="upload-placeholder">
<span v-html="getIcon('upload', 24, '#B8C0A8')"></span>
                <p>点击上传尾帧图片</p>
</div>
</div>
            <input type="file" accept="image/*" class="hidden-file-input" :id="'lastFrameInput'" @change="handleImageUpload($event, 'lastFrame')" />
</div>

          <!-- 参图上传 -->
          <div v-if="activeShot.mode === 'Ref2VA'" class="upload-item full-width">
<label class="upload-label">
              <span v-html="getIcon('image', 14, '#8AAE3C')"></span>
              参考图片（多张）
            </label>
            <div class="ref-images-grid">
<div v-for="(img, idx) in ((activeShot as Shot).refImages || [])" :key="idx" class="ref-image-item">
<img :src="mediaUrl(img)" class="ref-image-preview" />
                <button class="ref-image-remove" @click="removeRefImage(idx)">
<span v-html="getIcon('close', 12)"></span>
</button>
</div>
              <div v-if="((activeShot as Shot).refImages || []).length < 5" class="upload-area small" @click="triggerUpload('refImages')">
<span v-html="getIcon('plus', 20, '#B8C0A8')"></span>
</div>
</div>
            <input type="file" accept="image/*" class="hidden-file-input" :id="'refImagesInput'" @change="handleImageUpload($event, 'refImages')" />
</div>
</div>

        <!-- 参数设置 -->
        <div class="form-grid">
<div class="form-item">
<label class="form-label">质量档位</label>
            <div class="quality-buttons">
<button
                v-for="q in qualityOptions"
                :key="q.id"
                class="quality-btn"
                :class="{ active: selectedQuality === q.id, disabled: !isQualityAvailable(q.id) }"
                @click="selectQuality(q.id)"
          :title="isQualityAvailable(q.id) ? q.description : '修改方案'"
>
<span class="quality-icon" v-html="getIconSvg(q.icon, 16)"></span>
                <span class="quality-label">{{ q.label }}</span>
                <span class="quality-steps" v-if="isQualityAvailable(q.id)">{{ getQualitySteps(q.id) }}</span>
                <span class="quality-na" v-else>暂无</span>
</button>
</div>
<!-- 依赖检查结果 -->
<div v-if="dependencyResult" class="dep-check-result">
  <div v-if="dependencyResult.can_run" class="dep-status ok">
    可以运行
  </div>
  <div v-else class="dep-status warn">
    缺少依赖
  </div>
  <div v-if="dependencyResult.models?.missing?.length" class="dep-missing">
    <div v-for="m in dependencyResult.models.missing" :key="m.filename" class="dep-item">
      <span class="dep-name">{{ m.filename }}</span>
      <span class="dep-dir">→ {{ m.directory }}</span>
      <a v-if="m.download_url" :href="m.download_url" target="_blank" class="dep-download">下载</a>
    </div>
  </div>
</div>
</div>
          <div class="form-item">
<label class="form-label">工作流</label>
            <select v-model="selectedWorkflow" class="form-select" @change="onWorkflowChange">
<option value="">默（按档位</option>
              <optgroup label="MiniMax H3">
<option value="minimax-h3-turbo">H3 快速（8 步）</option>
                <option value="minimax-h3-balanced">H3 标准2步）</option>
                <option value="minimax-h3-high">H3 高画质（20 步）</option>
</optgroup>
              <optgroup label="LTX">
<option value="ltx-t2v">LTX 文生视频</option>
                <option value="ltx-i2v">LTX 图生视频</option>
</optgroup>
              <optgroup label="WAN 2.2">
<option value="wan22-t2v">WAN2.2 文生视频</option>
                <option value="wan22-i2v">WAN2.2 图生视频</option>
</optgroup>
              <optgroup label="图片生成">
<option value="qwen-image">Qwen-Image 文生</option>
                <option value="flux2">Flux 2 图片编辑</option>
                <option value="z-image">Z-Image 文生</option>
                <option value="sd35">SD 3.5 文生</option>
</optgroup>
              <optgroup label="视频编辑">
                <option value="scail2">Scail2 人物替换</option>
                <option value="krea2">Krea2 图生视频</option>
</optgroup>
</select>
</div>
          <div class="form-item">
<label class="form-label">分辨率</label>
            <select v-model="activeShot.resolution" class="form-select">
<option value="768原生">768原生</option>
              <option value="720p">720p</option>
              <option value="1080P高质">1080P高质</option>
              <option value="1080p">1080p</option>
</select>
</div>
          <div class="form-item">
<label class="form-label">时长(秒)</label>
            <input v-model.number="activeShot.duration" type="number" class="form-input" min="4" max="12" />
</div>
          <div class="form-item">
<label class="form-label">采样步数</label>
            <input v-model.number="activeShot.steps" type="number" class="form-input" min="4" max="30" />
</div>
          <div class="form-item">
<label class="form-label">种子</label>
            <input v-model.number="activeShot.seed" type="number" class="form-input" />
</div>
          <div class="form-item">
<label class="form-label">引擎</label>
            <select v-model="activeShot.mode" class="form-select">
<option value="local">本地</option>
              <option value="cloud">云</option>
              <option value="hybrid">混合</option>
</select>
</div>
</div>

        <!-- 镜头参数 -->
        <div class="form-grid">
<div class="form-item">
<label class="form-label">景别</label>
            <select v-model="activeShot.shotSize" class="form-select">
              <option>大特</option>
              <option>特写</option>
              <option>近景</option>
              <option>中景</option>
              <option>中近景</option>
              <option>全景</option>
              <option>远景</option>
            </select>
</div>
          <div class="form-item">
<label class="form-label">视角</label>
            <select v-model="activeShot.cameraAngle" class="form-select">
              <option>平视</option>
              <option>俯视</option>
              <option>仰视</option>
              <option>背面</option>
              <option>过肩</option>
              <option>正面</option>
              <option>侧面</option>
            </select>
</div>
          <div class="form-item">
<label class="form-label">运镜</label>
            <select v-model="activeShot.cameraMovement" class="form-select">
<option></option>
              <option>推镜</option>
              <option>拉镜</option>
              <option>摇镜</option>
              <option>左摇</option>
              <option>右移</option>
              <option>上移</option>
              <option>下跟</option>
              <option>跟随</option>
              <option>手持稳定</option>
</select>
</div>
</div>

        <!-- 台词和动作 -->
        <div class="form-grid">
<div class="form-item">
<label class="form-label">台词/旁白</label>
            <textarea v-model="activeShot.dialogue" class="form-textarea" rows="2" placeholder="台词或旁白..."></textarea>
</div>
          <div class="form-item">
<label class="form-label">人物动作</label>
            <textarea v-model="activeShot.action" class="form-textarea" rows="2" placeholder="人物动作描述..."></textarea>
</div>
</div>

        <!-- 音效设置 -->
        <div class="form-section">
<h4 class="section-title">音效设置</h4>
          <div class="form-grid">
<div class="form-item">
<label class="form-label">环境音</label>
              <input v-model="activeShot.ambientSound" type="text" class="form-input" placeholder="雨声、风声..." />
</div>
            <div class="form-item">
<label class="form-label">特效</label>
              <input v-model="activeShot.sfx" type="text" class="form-input" placeholder="爆炸、枪声、玻璃碎裂..." />
</div>
            <div class="form-item">
<label class="form-label">BGM配乐</label>
              <input v-model="activeShot.bgm" type="text" class="form-input" placeholder="背景音乐..." />
</div>
            <div class="form-item">
<label class="form-label">过渡</label>
              <input v-model="activeShot.transitionSound" type="text" class="form-input" placeholder="过渡音效..." />
</div>
</div>
</div>
</div>

      <!-- 剧本工作区 -->
      <div v-else-if="workspaceMode === 'script'" class="workspace-container workspace-container--stack">
        <!-- 分集 + 故事记忆：第 N 集生成时自动带上前几集梗概 -->
        <div class="episode-bar">
          <div class="episode-chips">
            <button
              v-for="ep in projectEpisodes"
              :key="ep.index"
              class="episode-chip"
              :class="{ active: ep.index === currentEpisode }"
              :title="ep.summary || '还没有本集梗概'"
              @click="switchEpisode(ep.index)"
            >
              {{ ep.title || `第 ${ep.index} 集` }}
              <span class="episode-chip-count">{{ countShotsOfEpisode(ep.index) }}</span>
            </button>
            <button class="episode-add" title="新增一集" @click="addNewEpisode">＋</button>
          </div>
          <div class="episode-memory">
            <input
              class="episode-title-input"
              :value="currentEpisodeMeta?.title || ''"
              placeholder="本集标题"
              @change="renameEpisode(($event.target as HTMLInputElement).value)"
            />
            <button class="btn btn-text episode-memory-btn" @click="showEpisodeMemory = !showEpisodeMemory">
              <span v-html="getIcon('file', 14)"></span>
              故事记忆{{ memoryBefore ? '（已有前情）' : '' }}
            </button>
          </div>
        </div>

        <div v-if="showEpisodeMemory" class="episode-memory-panel">
          <div class="memory-col">
            <label class="memory-label">本集梗概（写清发生了什么，下一集会拿它当前情提要）</label>
            <textarea
              class="memory-textarea"
              :value="currentEpisodeSummary"
              rows="4"
              placeholder="例：林晚在便利店遇到旧同学，得知父亲欠债，被迫答应替人送一件来路不明的包裹。"
              @change="saveEpisodeSummary(($event.target as HTMLTextAreaElement).value)"
            ></textarea>
            <div class="memory-actions">
              <button class="btn btn-secondary" :disabled="isSummarizing" @click="autoSummarizeEpisode">
                <span v-html="getIcon('sparkles', 14)"></span>
                {{ isSummarizing ? '总结中…' : '按本集镜头自动总结' }}
              </button>
            </div>
          </div>
          <div class="memory-col">
            <label class="memory-label">前情提要（只读，生成时会自动带进提示词）</label>
            <pre class="memory-preview">{{ memoryBefore || '这是第 1 集，没有前情。' }}</pre>
          </div>
        </div>

<!-- 角色智能提取工具-->
        <div class="character-intel-bar">
<div class="intel-bar-left">
<span v-html="getIcon('users', 16, '#8AAE3C')"></span>
            <span class="intel-bar-title">角色一致性</span>
            <span class="intel-bar-hint">一键提取角色卡、生成参考图、绑定分镜</span>
            <span class="intel-bar-style">
              <label class="intel-bar-style-label" title="选画风：角色卡、参考图、分镜提示词都会按这个风格生成">风格</label>
              <select
                v-model="currentStyle"
                class="intel-bar-style-select"
                title="选画风：角色卡、参考图、分镜提示词都会按这个风格生成"
                @change="changeStyle"
              >
                <option v-for="s in availableStyles" :key="s.style_id" :value="s.style_id">{{ s.style_name }}</option>
              </select>
            </span>
</div>
          <div class="intel-bar-actions">
<button class="btn btn-primary" @click="openSplitDialog" title="粘贴一段小说，一键拆成多个镜头">
<span v-html="getIcon('file', 14)"></span>
              <span>粘贴小说拆分</span>
</button>
            <button class="btn btn-secondary" @click="extractCharacters" :disabled="isExtractingCharacters">
<span v-html="getIcon('sparkles', 14)"></span>
              {{ isExtractingCharacters ? '分析中…' : '分析剧本' }}
</button>
            <button v-if="extractedCharacters.length > 0" class="btn btn-primary" @click="generateAllReferences" :disabled="isGeneratingReferences">
<span v-html="getIcon('image', 14)"></span>
              {{ isGeneratingReferences ? '生成..' : '一键生成参考图' }}
</button>
            <button v-if="extractedCharacters.length > 0" class="btn btn-secondary" @click="bindCharactersToShots">
<span v-html="getIcon('link', 14)"></span>
              采纳并绑定
</button>
            <button class="btn btn-secondary" @click="dubAllShots" :disabled="isDubbing" title="按角色锁定的音色，给所有有台词的镜头配音">
              <span v-html="getIcon('mic', 14)"></span>
              {{ isDubbing ? dubProgress : '一键配音' }}
            </button>
            <button
              class="btn btn-secondary"
              :disabled="isLockingConsistency"
              :title="lastLockResult
                ? `上次锁定 ${lastLockResult.locked}/${lastLockResult.total} 个镜头${lastLockResult.warned ? `，${lastLockResult.warned} 个缺参考图` : ''}`
                : '把角色/场景参考图与固定描述锁进每个镜头'"
              @click="lockConsistency"
            >
              <span v-html="getIcon('layers', 14)"></span>
              {{ isLockingConsistency ? '锁定…' : '锁一致性' }}
            </button>
            <button class="btn btn-primary one-click-btn" :class="{ loading: isOneClickRunning }" @click="oneClickProduction" :disabled="isOneClickRunning">
<span v-html="getIcon('zap', 14)"></span>
              {{ isOneClickRunning ? oneClickStatus : '一键成片' }}
</button>
            <button class="btn btn-secondary compose-btn" @click="composeFinalVideo" :disabled="isComposing">
<span v-html="getIcon('film', 14)"></span>
              {{ isComposing ? '合成..' : '合成成片' }}
</button>
            <button v-if="composedVideoUrl" class="btn btn-secondary" @click="previewComposed">
              <span v-html="getIcon('play', 14)"></span>
              看成片
            </button>
</div>
</div>

        <!-- 提取的色卡列表 -->
        <div v-if="extractedCharacters.length > 0" class="character-cards-panel">
<div class="cards-panel-header">
<h4>
              待确认资产 ({{ extractedCharacters.length }} 角色 / {{ extractedScenes.length }} 场景)
              <span
                v-if="analysisMeta"
                class="analysis-badge"
                :class="{ degraded: analysisMeta.degraded }"
              >{{ analysisMeta.degraded ? '降级·仅角色名' : '来自 ' + analysisMeta.provider }}</span>
            </h4>
            <div class="cards-panel-actions">
<button class="btn btn-text" @click="matchAllVoices" title="根据声音描述匹配音色">
<span v-html="getIcon('mic', 12)"></span>
                匹配音色
</button>
              <button class="btn btn-text" @click="checkFaceConsistency" title="生成后校验角色脸一致性">
                <span v-html="getIcon('check', 12)"></span>
                丢致校
</button>
              <button class="btn btn-text" @click="checkScriptConsistency" :disabled="isCheckingScript" title="高级检查角色代词指代/名称漂移">
<span v-html="getIcon('search', 12)"></span>
                {{ isCheckingScript ? '检查中...' : '剧本检查' }}
</button>
              <button class="btn btn-text" @click="optimizeAllPrompts" :disabled="isOptimizingPrompts" title="用 H3 七层规范优化所有分镜提示词">
<span v-html="getIcon('sparkles', 12)"></span>
                {{ isOptimizingPrompts ? '优化..' : '七层提示' }}
</button>
              <button class="btn btn-text" @click="toggleFrameRelay" :class="{ active: frameRelayEnabled }" title="开启后第 N 镜自动使用第 N-1 镜尾帧作为首帧">
                <span v-html="getIcon('link', 12)"></span>
                帧中继{{ frameRelayEnabled ? '开' : '' }}
</button>
              <button class="btn btn-text" @click="generateCharacterSheet" :disabled="isGeneratingSheet" title="生成角色5视图参考表（全生命周期）">
<span v-html="getIcon('camera', 12)"></span>
                {{ isGeneratingSheet ? '生成..' : '角色转面表' }}
</button>
              <button class="btn btn-text" @click="generateSceneSheet" :disabled="isGeneratingSheet" title="生成场景5视图参考表">
<span v-html="getIcon('camera', 12)"></span>
                {{ isGeneratingSheet ? '生成..' : '场景转面表' }}
</button>
              <button class="btn btn-text" @click="autoNumberReferences" title="把场景/道具编号为 Picture 1/2/3">
<span v-html="getIcon('list', 12)"></span>
                参图编号
</button>
              <button class="btn btn-text" @click="showCostEstimate" title="预估一键成片的 API 费用">
<span v-html="getIcon('coins', 12)"></span>
                成本预估
</button>
              <button class="btn btn-text" @click="importScriptText" title="粘贴剧本文本拆分为镜头">
<span v-html="getIcon('upload', 12)"></span>
                导入剧本
</button>
              <button class="btn btn-text" @click="exportJianyingDraft" title="将已生成视频导出为剪映可编辑工程">
<span v-html="getIcon('export', 12)"></span>
                剪映导出
</button>
              <button class="btn btn-text" @click="validateStructure" title="验证分镜结构完整">
                <span v-html="getIcon('check', 12)"></span>
                结构验证
</button>
              <button class="btn btn-text" @click="checkAdmission" title="生成前检查参数/依赖">
<span v-html="getIcon('shield', 12)"></span>
                准入检查
</button>
              <button class="btn btn-text" @click="applyPromptRules" title="按规则优化提示词">
                <span v-html="getIcon('sparkles', 12)"></span>
                提示词
</button>
              <button class="btn btn-text" @click="showProjectSummary" title="查看剧集规划和账本">
                <span v-html="getIcon('list', 12)"></span>
                项目摘要
</button>
              <button class="btn btn-text" @click="exportPresentationBundle" title="打包成片+分镜+角色">
                <span v-html="getIcon('package', 12)"></span>
                演示包
</button>
              <button class="btn btn-text" @click="searchMemory" title="搜索三级记忆系统">
<span v-html="getIcon('search', 12)"></span>
                记忆搜索
</button>
              <span class="cards-panel-summary">{{ extractionSummary }}</span>
</div>
</div>
          <div class="character-cards-grid">
<div v-for="(char, idx) in extractedCharacters" :key="idx" class="character-card">
<div class="char-card-header">
<span class="char-name">{{ char.name }}</span>
                <span :class="'char-role role-' + char.role_type">{{ getRoleLabel(char.role_type) }}</span>
</div>
              <div class="char-card-body">
<div class="char-field" v-if="char.appearance">
<label>外貌</label>
                  <textarea v-model="char.appearance" class="char-textarea" rows="2"></textarea>
</div>
                <div class="char-field" v-if="char.clothing">
<label>服</label>
                  <input v-model="char.clothing" class="char-input" />
</div>
                <div class="char-field" v-if="char.voice_description">
<label>声音描述</label>
                  <input v-model="char.voice_description" class="char-input" />
</div>
                <div class="char-field" v-if="char.voice_name">
<label>匹配音色</label>
                  <div class="char-voice-tag">
<span v-html="getIcon('audio', 12, '#8AAE3C')"></span>
                    {{ char.voice_name }}
</div>
</div>
                <div class="char-ref-images" v-if="char.referenceImages && char.referenceImages.length > 0">
<label>参图 ({{ char.referenceImages.length }})</label>
                  <div class="ref-image-thumbs">
<img v-for="(img, i) in char.referenceImages" :key="i" :src="refImageSrc(img)" class="ref-thumb" @error="hideBrokenImage" />
</div>
</div>
</div>
</div>
</div>
</div>

        <!-- 丢致校验结-->
        <div v-if="consistencyResults.length > 0" class="consistency-check-panel">
<div class="check-panel-header">
<h4>脸部一致校验结果</h4>
            <span :class="'check-summary ' + (consistencyFailed > 0 ? 'has-fail' : 'all-pass')">
              {{ consistencyPassed }}/{{ consistencyTotal }} 通过
            </span>
</div>
          <div class="check-results">
<div v-for="(r, i) in consistencyResults" :key="i" :class="'check-result ' + (r.passed ? 'pass' : 'fail')">
<span class="check-shot">{{ r.shot_id }}</span>
              <span class="check-char">{{ r.character_name }}</span>
              <span class="check-similarity">{{ (r.similarity * 100).toFixed(0) }}%</span>
              <span class="check-status">{{ r.passed ? '通过' : '不一' }}</span>
              <span v-if="r.suggestion" class="check-suggestion">{{ r.suggestion }}</span>
</div>
</div>
</div>

        <ScriptWorkspace
          :script="scriptText"
          :shots="scriptShots"
          :characters="assetLibraryStore.characters"
          :scenes="assetLibraryStore.scenes"
          :voices="assetLibraryStore.voices"
          :prop-assets="assetLibraryStore.props"
          :detected="detectedCharacters"
          :splitting="isSplittingScript"
          :voice-names="voiceNames"
          @update:script="scriptText = $event"
          @select-shot="handleScriptSelect"
          @auto-split="autoSplitScript"
          @new-script="handleScriptNew"
          @import-script="handleScriptImport"
          @export-script="handleScriptExport"
          @open-assets="goToAssets"
          @toggle-native-audio="toggleNativeAudio"
          @audition-voice="auditionShot"
          @redub-voice="redubShot"
/>
</div>

      <!-- 预工作-->
      <div v-else-if="workspaceMode === 'preview'" class="workspace-container">
<PreviewWorkspace

          :shots="shotsForPreview"

          :active-shot-id="activeShot.id"

          @select-shot="handlePreviewSelect"
/>
</div>
</main>



    <!-- 右栏：项目素材（角色/场景/音色，读素材库） -->
    <ProjectAssetsPanel
      :characters="boundCharacters"
      :scenes="boundScenes"
      :voices="boundVoices"
      @open-assets="goToAssets"
    />
</div>



  <!-- 预查结果弹-->

  <div v-if="showPreCheck" class="modal-overlay" @click.self="showPreCheck = false">
<div class="modal precheck-modal">
<div class="modal-header">
<h3>
<span v-html="getIcon('check-circle', 18, '#8AAE3C')"></span>

          预查结
</h3>

        <button class="icon-btn" @click="showPreCheck = false">
<span v-html="getIcon('close', 16)"></span>
</button>
</div>

      <div class="modal-body">
<div class="precheck-summary">
<div class="summary-item">
<span class="summary-label">检查镜头</span>

            <span class="summary-value">{{ preCheckResults.length }} </span>
</div>

          <div class="summary-item">
<span class="summary-label">通过</span>

            <span class="summary-value success">{{ preCheckResults.filter(r => r.level === 'success').length }}</span>
</div>

          <div class="summary-item">
<span class="summary-label">警告</span>

            <span class="summary-value warning">{{ preCheckResults.filter(r => r.level === 'warning').length }}</span>
</div>

          <div class="summary-item">
<span class="summary-label">错</span>

            <span class="summary-value error">{{ preCheckResults.filter(r => r.level === 'error').length }}</span>
</div>
</div>

        <div class="precheck-list">
<div

            v-for="(result, index) in preCheckResults"

            :key="index"

            class="precheck-item"

            :class="result.level"
>
<div class="precheck-icon">
<span v-if="result.level === 'success'" v-html="getIcon('check', 16, '#6B8A2E')"></span>

              <span v-else-if="result.level === 'warning'" v-html="getIcon('alert', 16, '#C25E1A')"></span>

              <span v-else v-html="getIcon('x-circle', 16, '#C62828')"></span>
</div>

            <div class="precheck-content">
<p class="precheck-title">{{ result.title }}</p>

              <p class="precheck-desc">{{ result.message }}</p>
</div>
</div>
</div>
</div>

      <div class="modal-footer">
<button class="btn btn-secondary" @click="showPreCheck = false">关闭</button>

        <button

          class="btn btn-primary"

          :disabled="preCheckResults.some(r => r.level === 'error')"

          @click="showPreCheck = false; generateAll()"
>
无，开始生
</button>
</div>
</div>
</div>



  <!-- 最近生成历史弹窗 -->

  <div v-if="seedPanelOpen" class="modal-overlay" @click.self="seedPanelOpen=false">
    <div class="modal-box" style="max-width:460px">
      <div class="modal-header">
        <h3>全局种子</h3>
        <button class="modal-close" @click="seedPanelOpen=false">×</button>
      </div>
      <div style="padding:12px 4px;display:flex;flex-direction:column;gap:12px">
        <p style="font-size:12px;color:#888;margin:0">开启后所有未单独指定种子的镜头共用同一个 seed，方便跨镜头保持角色/画面风格一致；关闭则每次随机。</p>
        <label style="display:flex;align-items:center;gap:8px;font-size:13px">
          <input type="checkbox" v-model="globalSeedEnabled" />
          <span>启用全局种子</span>
        </label>
        <div style="display:flex;gap:8px;align-items:center">
          <input v-model.number="globalSeed" type="number" min="0" :disabled="!globalSeedEnabled" class="project-input" style="flex:1" placeholder="输入整数种子" />
          <button class="btn btn-secondary" @click="randomizeSeed" type="button">随机</button>
        </div>
        <div style="display:flex;justify-content:flex-end;gap:8px">
          <button class="btn btn-secondary" @click="seedPanelOpen=false" type="button">取消</button>
          <button class="btn btn-primary" @click="saveSeed" type="button">保存</button>
        </div>
      </div>
    </div>
  </div>

  <div v-if="showPromptTemplates" class="modal-overlay" @click.self="showPromptTemplates=false">
<div class="modal-box" style="max-width:800px;max-height:80vh;overflow:auto">
<div class="modal-header">
<h3>提示词模板（定义 AI 行为）</h3>

      <button class="modal-close" @click="showPromptTemplates=false">×</button>
</div>

    <div v-if="Object.keys(promptTemplates).length === 0" style="font-size:13px;color:#888">暂无模板（后端未返回模板列表）</div>
    <div v-for="(t, name) in promptTemplates" :key="name" style="margin-bottom:16px">
<label style="font-size:13px;color:#888">{{ name }}</label>

      <textarea v-model="promptTemplates[name]" rows="4" style="width:100%;padding:8px;border-radius:4px;border:1px solid #334155;background:#1e293b;color:#e2e8f0;font-family:monospace;font-size:12px"></textarea>

      <button class="btn btn-secondary" @click="saveTemplate(name)" style="margin-top:4px">保存</button>
</div>
</div>
</div>

<div v-if="showSplitDialog" class="modal-overlay" @click.self="showSplitDialog=false">
<div class="modal-box" style="max-width:700px">
<div class="modal-header">
<h3>粘贴小说/剧本，自动拆分镜头</h3>

      <button class="modal-close" @click="showSplitDialog=false">×</button>
</div>

    <textarea v-model="splitText" rows="12" placeholder="把小说段落粘贴在这里..." style="width:100%;padding:10px;border-radius:6px;border:1px solid #334155;background:#1e293b;color:#e2e8f0;"></textarea>

    <div style="margin-top:12px;text-align:right">
<button class="btn btn-primary" :disabled="!splitText.trim() || isSplitting" @click="doSplit">
{{ isSplitting ? '拆分中...' : '开始拆分' }}
</button>
</div>
</div>
</div>

<div v-if="showVersionList" class="modal-overlay" @click.self="showVersionList=false">
<div class="modal-box" style="max-width:800px">
<div class="modal-header">
<h3>镜头版本历史</h3>

      <button class="modal-close" @click="showVersionList=false">×</button>
</div>

    <div class="version-list">
<div v-for="v in activeShot._versions || []" :key="v.version" class="version-item" :class="{ adopted: v.adopted }">
<div class="version-num">v{{ v.version }} {{ v.adopted ? '· 采用' : '' }}</div>

        <img :src="mediaUrl(v.url)" @click="openUrl(v.url)" />

        <div class="version-meta">{{ v.created_at }} · seed={{ v.seed }}</div>

        <div class="version-actions">
<button @click="adoptVersion(v.version)">采用此版</button>

          <button @click="deleteVersion(v.version)">删除</button>
</div>
</div>

      <div v-if="!(activeShot._versions?.length)" class="empty-tip">暂无历史版本</div>
</div>
</div>
</div>

<div v-if="showHistory" class="modal-overlay" @click.self="showHistory = false">
<div class="modal history-modal">
<div class="modal-header">
<h3>
<span v-html="getIcon('history', 18, '#8AAE3C')"></span>
          生成记录
</h3>

        <div class="header-right history-head-actions">
          <button class="icon-btn" @click="showHistory = false">
<span v-html="getIcon('close', 16)"></span>
</button>
</div>
</div>

      <div class="history-toolbar">
        <div class="history-tabs">
          <button class="history-tab" :class="{ active: historyTab === 'items' }" @click="historyTab = 'items'">
            全部记录
            <span class="history-tab-count">{{ generationHistory.length }}</span>
          </button>
          <button class="history-tab" :class="{ active: historyTab === 'trash' }" @click="historyTab = 'trash'">
            回收站
            <span class="history-tab-count">{{ historyTrashCount }}</span>
          </button>
        </div>
        <div class="history-tools">
          <input v-model="historySearch" class="history-search" placeholder="搜索标题 / 提示词 / 模型" />
          <select v-model="historyFilter" class="history-filter">
            <option value="all">全部类型</option>
            <option value="short">短剧</option>
            <option value="comic">漫剧</option>
            <option value="video">视频</option>
          </select>
          <button
            class="history-fav-filter"
            :class="{ active: historyFavoriteOnly }"
            :disabled="historyTab === 'trash'"
            @click="historyFavoriteOnly = !historyFavoriteOnly"
            title="只看收藏"
          >
            ★ 收藏
          </button>
          <button v-if="historyTab === 'items'" class="history-clear-btn" @click="clearHistory">
            清空
          </button>
          <button v-else class="history-clear-btn" @click="clearAllHistoryTrash" :disabled="!historyTrashCount">
            清空回收站
          </button>
        </div>
      </div>

      <div class="modal-body">
        <!-- 正常记录 -->
        <template v-if="historyTab === 'items'">
          <div v-if="filteredHistory.length === 0" class="empty-history">
            <span v-html="getIcon('video', 48, '#D8E0C8')"></span>
            <p>{{ generationHistory.length ? '没有符合条件的记录' : '暂无生成记录，生成一镜后会出现在这里' }}</p>
          </div>

          <div v-else class="history-grid">
            <div v-for="item in filteredHistory" :key="item.id" class="history-card">
              <div class="history-thumbnail">
                <video
                  v-if="item.outputUrl && item.status !== 'error'"
                  :src="mediaSrc(item)"
                  controls
                  preload="metadata"
                  class="history-video"
                ></video>
                <div v-else class="history-failed">
                  <span v-html="getIcon(item.status === 'error' ? 'x-circle' : 'video', 28, '#8A9278')"></span>
                  <p>{{ item.status === 'error' ? '本次生成失败' : '暂无成片' }}</p>
                </div>
                <button
                  class="history-fav-btn"
                  :class="{ active: item.favorite }"
                  @click="toggleHistoryFavorite(item.id)"
                  :title="item.favorite ? '取消收藏' : '收藏'"
                >
★
</button>
              </div>

              <div class="history-info">
                <div class="history-title-line">
                  <p class="history-title">{{ item.title || '未命名' }}</p>
                  <span class="history-status" :class="item.status || 'success'">{{ historyStatusLabel(item.status) }}</span>
                </div>
                <p class="history-meta">
                  <span class="history-type" :class="item.type">{{ historyTypeLabel(item.type) }}</span>
                  <span>{{ formatTime(item.timestamp) }}</span>
                  <span v-if="item.resolution">{{ item.resolution }}</span>
                  <span v-if="item.durationSec">{{ item.durationSec }}s</span>
                </p>
                <p v-if="item.modelId || (item.seed !== undefined && item.seed >= 0)" class="history-params">
                  <span v-if="item.modelId">{{ item.modelId }}</span>
                  <span v-if="item.seed !== undefined && item.seed >= 0">种子 {{ item.seed }}</span>
                </p>
                <p class="history-prompt">{{ item.prompt || '（无提示词）' }}</p>
                <p v-if="item.status === 'error' && item.error" class="history-error">{{ item.error }}</p>
                <div class="history-actions">
                  <template v-if="item.shotSnapshot">
                    <button class="history-btn" @click="reuseHistoryItem(item)">复用参数</button>
                    <button class="history-btn primary" @click="rerunHistoryItem(item, true)">换种子重跑</button>
                  </template>
                  <span v-else class="history-note">成片记录</span>
                  <button class="history-btn danger" @click="removeHistoryItem(item)">删除</button>
                </div>
              </div>
            </div>
          </div>
        </template>

        <!-- 回收站 -->
        <template v-else>
          <div v-if="filteredHistoryTrash.length === 0" class="empty-history">
            <span v-html="getIcon('trash', 48, '#D8E0C8')"></span>
            <p>回收站是空的，删除的记录会先放到这里</p>
          </div>
          <div v-else class="history-grid">
            <div v-for="item in filteredHistoryTrash" :key="item.id" class="history-card trash">
              <div class="history-thumbnail">
                <video
                  v-if="item.outputUrl && item.status !== 'error'"
                  :src="mediaSrc(item)"
                  controls
                  preload="metadata"
                  class="history-video"
                ></video>
                <div v-else class="history-failed">
                  <span v-html="getIcon(item.status === 'error' ? 'x-circle' : 'video', 28, '#8A9278')"></span>
                  <p>{{ item.status === 'error' ? '失败记录' : '暂无成片' }}</p>
                </div>
              </div>
              <div class="history-info">
                <div class="history-title-line">
                  <p class="history-title">{{ item.title || '未命名' }}</p>
                  <span class="history-status" :class="item.status || 'success'">{{ historyStatusLabel(item.status) }}</span>
                </div>
                <p class="history-meta">
                  <span class="history-type" :class="item.type">{{ historyTypeLabel(item.type) }}</span>
                  <span>{{ formatTime(item.timestamp) }}</span>
                </p>
                <p class="history-prompt">{{ item.prompt || '（无提示词）' }}</p>
                <div class="history-actions">
                  <button class="history-btn primary" @click="restoreHistoryItem(item.id)">恢复</button>
                  <button class="history-btn danger" @click="purgeHistoryItem(item.id)">永久删除</button>
                </div>
              </div>
            </div>
          </div>
        </template>
      </div>
</div>
</div>



  <div v-if="showPreflight" class="modal-overlay" @click.self="cancelPreflight">
    <div class="modal preflight-modal">
      <div class="modal-header">
        <h3>
          <span v-html="getIcon('zap', 18, '#D59B2D')"></span>
          开始生成前检查
        </h3>
        <button class="icon-btn" @click="cancelPreflight">
          <span v-html="getIcon('close', 16)"></span>
        </button>
      </div>
      <div class="modal-body">
        <div class="preflight-lead">
          本地模型预检没有完全通过，直接提交可能会失败或卡很久。
        </div>
        <div v-if="preflightData?.blockers?.length" class="preflight-group">
          <div class="preflight-group-title bad">需要处理</div>
          <div v-for="(item, i) in preflightData.blockers" :key="'b' + i" class="preflight-row bad">
            <span class="preflight-dot"></span>
            <span>{{ item }}</span>
          </div>
        </div>
        <div v-if="preflightData?.warnings?.length" class="preflight-group">
          <div class="preflight-group-title warn">提醒</div>
          <div v-for="(item, i) in preflightData.warnings" :key="'w' + i" class="preflight-row warn">
            <span class="preflight-dot"></span>
            <span>{{ item }}</span>
          </div>
        </div>
        <div class="preflight-actions">
          <button class="btn btn-secondary" @click="cancelPreflight">取消</button>
          <button class="btn btn-secondary" @click="goDiagnosticsFromPreflight">去环境诊断</button>
          <button class="btn btn-primary" @click="tryPreflightAnyway">仍然尝试</button>
        </div>
      </div>
    </div>
  </div>

  <!-- 错详情弹窗 -->

  <div v-if="showError" class="modal-overlay" @click.self="showError = false">
<div class="modal error-modal">
<div class="modal-header">
<h3>
<span v-html="getIcon('x-circle', 18, '#C62828')"></span>

          生成失败详情
</h3>

        <button class="icon-btn" @click="showError = false">
<span v-html="getIcon('close', 16)"></span>
</button>
</div>

      <div class="modal-body">
<div class="error-summary">
<p class="error-title">{{ errorInfo.title }}</p>

          <p class="error-message">{{ errorInfo.message }}</p>
</div>

        <div v-if="errorInfo.details" class="error-details">
<p class="details-label">详细信息</p>

          <pre class="details-content">{{ errorInfo.details }}</pre>
</div>
        <div class="error-suggestions">
<p class="suggestions-label">建解决方</p>
          <ul class="suggestions-list">
<li v-for="(suggestion, index) in errorInfo.suggestions" :key="index">{{ suggestion }}</li>
</ul>
</div>
</div>
      <div class="modal-footer">
<button class="btn btn-secondary" @click="showError = false">关闭</button>
        <button class="btn btn-primary" @click="retryCurrentShot">
<span v-html="getIcon('refresh', 14)"></span>
          <span>一键成片</span>
</button>
</div>
</div>
</div>

  <!-- 视频预览模块 -->
  <div v-if="showPreview" class="preview-modal" @click.self="closePreview">
<div class="preview-content">
<div class="preview-header">
<h3>{{ previewTitle }}</h3>
        <button class="icon-btn" @click="closePreview" title="关闭">
<span v-html="getIcon('x', 16)"></span>
</button>
</div>
      <div class="preview-body">
<video
          v-if="previewUrl"
          :src="previewUrl"
          controls
          autoplay
          class="preview-video"
></video>
        <div v-else class="preview-placeholder">
<span v-html="getIcon('video', 48, '#ccc')"></span>
          <p>视频加载中..</p>
</div>
</div>
</div>
</div>

  <!-- 智能分镜面板 -->
  <div v-if="showStoryboardPanel" class="modal-overlay" @click.self="showStoryboardPanel = false">
<div class="modal-panel storyboard-panel">
<div class="modal-header">
<h3>智能分镜</h3>
        <button class="modal-close" @click="showStoryboardPanel = false">
<span v-html="getIcon('close', 16)"></span>
</button>
</div>
      <div class="modal-body">
<textarea
          v-model="storyboardScript"
          class="storyboard-textarea"
          placeholder="输入剧本或创意描述，AI 将自动生成分镜..."
          rows="5"
></textarea>
        <div class="storyboard-io">
          <button class="btn btn-secondary" @click="exportStoryboardJson" :disabled="!episodeShots.length">
            导出当前集 JSON
          </button>
          <button class="btn btn-secondary" @click="triggerStoryboardImport">
            导入分镜 JSON
          </button>
          <input
            ref="storyboardFileInput"
            type="file"
            accept=".json,application/json"
            class="hidden-file-input"
            @change="onStoryboardFileChange"
          />
          <button v-if="importedStoryboard" class="btn btn-secondary" @click="importedStoryboard = null">
            取消导入
          </button>
        </div>
        <p v-if="importedStoryboard" class="storyboard-import-tip">
          已从文件载入 {{ importedStoryboard.length }} 个镜头，确认后点下方「应用到镜头列」覆盖当前集。
        </p>
        <button class="btn btn-primary btn-full" @click="handleGenerateStoryboard" :disabled="isGeneratingStoryboard">
<span v-html="getIcon('sparkles', 14)"></span>
          {{ isGeneratingStoryboard ? '生成..' : '生成分镜' }}
</button>
        <div v-if="previewStoryboardShots.length > 0" class="storyboard-preview">
<h4>{{ importedStoryboard ? '导入预览' : '预检' }}（{{ previewStoryboardShots.length }} 个镜头）</h4>
          <div class="storyboard-list">
<div v-for="(shot, idx) in previewStoryboardShots" :key="shot.index ?? idx" class="storyboard-item">
<span class="shot-index">{{ idx + 1 }}</span>
              <div class="shot-info">
<p class="shot-prompt">{{ shot.prompt }}</p>
                <div class="shot-meta">
<span>{{ shot.shot_type || shot.shotSize || '镜头' }}</span>
                  <span v-if="shot.camera_movement || shot.cameraMovement">{{ shot.camera_movement || shot.cameraMovement }}</span>
                  <span v-if="shot.duration">{{ shot.duration }}s</span>
</div>
</div>
</div>
</div>
          <button class="btn btn-success btn-full" @click="applyStoryboardToShots">
<span v-html="getIcon('check', 14)"></span>
            应用到镜头列
</button>
</div>
</div>
</div>
</div>

  <!-- 项目管理面板 -->
  <div v-if="showProjectPanel" class="modal-overlay" @click.self="showProjectPanel = false">
<div class="modal-panel project-panel">
<div class="modal-header">
<h3>项目管理</h3>
        <button class="modal-close" @click="showProjectPanel = false">
<span v-html="getIcon('close', 16)"></span>
</button>
</div>
      <div class="modal-body">
<div class="project-create">
<input v-model="newProjectName" class="project-input" placeholder="输入新项目名称" @keyup.enter="handleCreateProject" />
          <button class="btn btn-primary" @click="handleCreateProject">
<span v-html="getIcon('plus', 14)"></span>
            新建
</button>
</div>
        <button class="btn btn-secondary btn-full" @click="handleSaveProject">
<span v-html="getIcon('save', 14)"></span>
          保存当前项目
</button>
        <div class="project-list">
<h4>我的项目（{{ creativeStore.projects.length }} 个）</h4>
          <div v-for="project in creativeStore.projects" :key="project.id" class="project-item" :class="{ active: creativeStore.currentProjectId === project.id }" @click="handleSelectProject(project.id)">
<span v-html="getIcon('folder', 16, '#8AAE3C')"></span>
            <div class="project-info">
<span class="project-name">{{ project.name }}</span>
              <span class="project-meta">{{ project.shot_count }} 个镜头 · {{ new Date(project.updated_at * 1000).toLocaleDateString() }}</span>
</div>
</div>
          <div v-if="creativeStore.projects.length === 0" class="empty-text">
暂无项目，点击上方新
</div>
</div>
</div>
</div>
</div>

  <!-- 模板库面-->
  <div v-if="showTemplatePanel" class="modal-overlay" @click.self="showTemplatePanel = false">
<div class="modal-panel template-panel">
<div class="modal-header">
<h3>模板</h3>
        <button class="modal-close" @click="showTemplatePanel = false">
<span v-html="getIcon('close', 16)"></span>
</button>
</div>
      <div class="modal-body">
<div class="template-grid">
<div v-for="template in templates" :key="template.id" class="template-card" @click="handleApplyTemplate(template.id)">
<div class="template-icon">
<span v-html="getIcon('layout', 24, '#8AAE3C')"></span>
</div>
            <h4 class="template-name">{{ template.name }}</h4>
            <p class="template-desc">{{ template.description }}</p>
            <div class="template-meta">
<span>{{ template.shot_count }} 个镜头</span>
              <span>{{ template.category }}</span>
</div>
</div>
</div>
        <div v-if="templates.length === 0" class="empty-text">
暂无模板
</div>
</div>
</div>
</div>

  <!-- 字幕生成面板 -->
  <div v-if="showSubtitlePanel" class="modal-overlay" @click.self="showSubtitlePanel = false">
<div class="modal-panel subtitle-panel">
<div class="modal-header">
<h3>字幕自动生成</h3>
        <button class="modal-close" @click="showSubtitlePanel = false">
<span v-html="getIcon('close', 16)"></span>
</button>
</div>
      <div class="modal-body">
<textarea
          v-model="subtitleText"
          class="subtitle-textarea"
          placeholder="输入台词或旁白文字，将自动生成SRT字幕文件..."
          rows="6"
></textarea>
        <button class="btn btn-primary btn-full" @click="handleGenerateSubtitles">
<span v-html="getIcon('text', 14)"></span>
          生成字幕
</button>
</div>
</div>
</div>

  <!-- H3控制工作台组件已移除，功能已融入页面设置 -->

        <!-- 提示词优化弹-->
        <div class="modal-overlay" v-if="showPromptOptimizer" @click.self="showPromptOptimizer = false">
<div class="modal" style="max-width: 700px; max-height: 85vh; overflow-y: auto;">
<div class="modal-header">
<h3>AI 提示词优化</h3>
              <button class="modal-close" @click="showPromptOptimizer = false">×</button>
</div>
            <div class="modal-body">
<div class="form-group">
<label>原提示</label>
                <textarea v-model="optimizerInput" rows="3" class="form-textarea" placeholder="输入要优化的提示词..."></textarea>
</div>
              <div class="form-group">
<label>优化风格</label>
                <select v-model="optimizerStyle" class="form-select">
<option value="cinematic">电影</option>
                  <option value="anime">动漫</option>
                  <option value="realistic">写实</option>
                  <option value="commercial">广告</option>
                  <option value="documentary">纪录片</option>
</select>
</div>
              <div class="form-group">
<label>优化结果</label>
                <textarea v-model="optimizerOutput" rows="4" class="form-textarea" placeholder="点击下方按钮生成优化结果..." readonly></textarea>
</div>
              <div style="display: flex; gap: 8px; margin-top: 12px;">
<button class="btn-primary" @click="runPromptOptimize" :disabled="isOptimizing">
{{ isOptimizing ? '优化..' : 'AI优化' }}
</button>
                <button class="btn-secondary" @click="applyOptimizedPrompt" :disabled="!optimizerOutput">应用到镜</button>
                <button class="btn-secondary" @click="showPromptOptimizer = false">关闭</button>
</div>
</div>
</div>
</div>
</template>

<script setup lang="ts">
import { defineAsyncComponent, computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import { API_BASE_URL, WS_BASE_URL, apiFetch } from '../lib/api-base'
import { resolveMediaUrl } from '../api/http'
import { useRoute, useRouter } from 'vue-router'
import { useShortDramaStore } from '../stores/shortDrama'
import { useAssetLibraryStore } from '../stores/assetLibrary'
import { useSettingsStore } from '../stores/settings'
import { useCreativeStore } from '../stores/creative'
import { getIconSvg } from '../assets/icons'
import { getGenerationPreflight } from '../lib/api-services'
import { getGenerationService } from '../services/generationService'
import type { GenerationStatus } from '../types'
import ModelSelector from '../components/ModelSelector.vue'
import ShotGridView from '../components/ShotGridView.vue'
import ShotTimelineView from '../components/ShotTimelineView.vue'
import BatchOperationBar from '../components/BatchOperationBar.vue'
// 编辑器（Tiptap）按需加载，别把整个创作页的包撑大
const ScriptWorkspace = defineAsyncComponent(() => import('../components/ScriptWorkspace.vue'))
import ProjectAssetsPanel from '../components/ProjectAssetsPanel.vue'
import PreviewWorkspace from '../components/PreviewWorkspace.vue'
import type { Shot } from '../types'
import { toast } from '../lib/toast'
import { scriptIntel } from '../api/scriptIntel'
import { localSplit, normalizeParsedScenes, detectNames, cleanCharacterName } from '../lib/scriptSplit'
import type { ParsedShot } from '../lib/scriptSplit'
import { toLines, toPlainText, pickLineForShot, charIdsInLine, voiceIdInLine, sceneIdInLine, propIdsInLine } from '../lib/scriptRefs'
import { tts } from '../api/tts'
import {
  buildVoiceJobs,
  applyVoiceResults,
  toIntelCharacter,
  toIntelScene,
  voiceIdForCharacter,
} from '../lib/consistency'
import { useShotHistory } from '../composables/useShotHistory'
import { useShotVoices } from '../composables/useShotVoices'
import { useShotConsistency } from '../composables/useShotConsistency'
import { useShotGeneration } from '../composables/useShotGeneration'
import { useGenerationHistory, formatRelativeTime, type GenerationShotSnapshot } from '../composables/useGenerationHistory'
import { composeShotVideos, collectComposeShots, describeComposeResult } from '../composables/useVideoCompose'
import { useShotUploads } from '../composables/useShotUploads'
import { useShotFilters } from '../composables/useShotFilters'
import { usePromptOptimizer } from '../composables/usePromptOptimizer'

const API_BASE = API_BASE_URL


const router = useRouter()
const route = useRoute()
const shortDramaStore = useShortDramaStore()
const assetLibraryStore = useAssetLibraryStore()
const settingsStore = useSettingsStore()
const creativeStore = useCreativeStore()

/**
 * 右栏「项目素材」的唯一数据源是素材库。
 * 项目里只存 id（characterIds / sceneIds），改素材库会立刻反映到这里；
 * 老项目没存 id 时按名字回退匹配，保证不会白屏。
 */
function pickByIds(ids: string[] | undefined, list: any[]) {
  const fromIds = (ids || []).map((id) => list.find((x: any) => x.id === id)).filter(Boolean)
  if (fromIds.length) return fromIds
  return []
}

const boundCharacters = computed<any[]>(() => {
  const project: any = creativeStore.currentProject
  const hit = pickByIds(project?.characterIds, assetLibraryStore.characters)
  if (hit.length) return hit
  // 回退：名字匹配（老项目、或素材库刚导入还没绑 id）
  return extractedCharacters.value
    .map((c: any) => assetLibraryStore.characters.find((x: any) => x.name === c.name))
    .filter(Boolean) as any[]
})

const boundScenes = computed<any[]>(() => {
  const project: any = creativeStore.currentProject
  const hit = pickByIds(project?.sceneIds, assetLibraryStore.scenes)
  if (hit.length) return hit
  return extractedScenes.value
    .map((s: any) => assetLibraryStore.scenes.find((x: any) => x.name === s.name))
    .filter(Boolean) as any[]
})

/** 本项目正在用的音色（从已绑定角色的默认音色聚合，去重） */
const boundVoices = computed<any[]>(() => {
  const seen = new Set<string>()
  const list: any[] = []
  for (const c of boundCharacters.value) {
    const vid = c.voiceId
    if (!vid || seen.has(vid)) continue
    seen.add(vid)
    const asset = assetLibraryStore.voices.find((v: any) => v.voiceId === vid)
    list.push(asset || { id: 'preset:' + vid, name: c.voiceName || vid, voiceId: vid })
  }
  return list
})

/** 把分析出来的角色/场景按名字绑到项目 id 上，作为「一批」写一次 */
function syncProjectAssetIds() {
  const project: any = creativeStore.currentProject
  if (!project) return
  const charIds = boundCharacters.value.map((c: any) => c.id)
  const sceneIds = boundScenes.value.map((s: any) => s.id)
  if (charIds.length) project.characterIds = charIds
  if (sceneIds.length) project.sceneIds = sceneIds
}
const generationService = getGenerationService()


// 角色智能提取状
const extractedCharacters = ref<any[]>([])
const extractedScenes = ref<any[]>([])
const extractedProps = ref<any[]>([])
const extractionSummary = ref('')
/** 这次分析用的哪个通道、有没有降级，直接给用户看 */
const analysisMeta = ref<{ provider: string; degraded: boolean; message: string } | null>(null)
const isExtractingCharacters = ref(false)
const isGeneratingReferences = ref(false)
// 声音匹配和一致校
const consistencyResults = ref<any[]>([])
const isCheckingConsistency = ref(false)
const consistencyTotal = computed(() => consistencyResults.value.length)
const consistencyPassed = computed(() => consistencyResults.value.filter((r: any) => r.passed).length)
const consistencyFailed = computed(() => consistencyResults.value.filter((r: any) => !r.passed).length)
// 一键成片
const isOneClickRunning = ref(false)
const oneClickStatus = ref('处理..')
const composedVideoPath = ref('')
const composedVideoUrl = ref('')

/** 看成片：合成结果走 /data 静态地址，dev/打包都能播 */
function previewComposed() {
  if (!composedVideoUrl.value) {
    toast.show('成片地址还没有，先合成一次')
    return
  }
  previewUrl.value = resolveMediaUrl(composedVideoUrl.value)
  previewTitle.value = '成片'
  showPreview.value = true
}
// 剧本检查 / 提示词优化 / 转面表生成状态
const isCheckingScript = ref(false)
const scriptConsistencyResult = ref<any>(null)
const isOptimizingPrompts = ref(false)
const isGeneratingSheet = ref(false)

// 隐藏加载失败的图
function hideBrokenImage(e: Event) {
  const el = e.target as HTMLElement
  if (el) el.style.display = 'none'
}

/** 后端角色卡用 snake_case（reference_images），前端草稿统一补一份 camelCase 别名，避免 undefined.length 崩掉流程 */
function normalizeCharDraft(c: any) {
  if (!c || typeof c !== 'object') return c
  const refs = c.referenceImages ?? c.reference_images ?? []
  c.referenceImages = Array.isArray(refs) ? refs : []
  if (!Array.isArray(c.reference_images)) c.reference_images = c.referenceImages
  return c
}

function normalizeCharDrafts(list: any) {
  return Array.isArray(list) ? list.map((c) => normalizeCharDraft(c)) : []
}

function refImageSrc(img: string) {
  return resolveMediaUrl(img)
}

/** 模板里所有后端媒体（图片/视频/音频）统一走这里，兼容相对地址、data/blob 与本地路径 */
function mediaUrl(u: unknown): string {
  return resolveMediaUrl(String(u || ''))
}

// 角色智能提取
async function extractCharacters() {
  // 剧本优先：有整段剧本就分析剧本，没有才退回分镜拼接
  const analysisText = (scriptText.value || '').trim() || shots.value.map((s: Shot) => {
    const parts = []
    if (s.prompt) parts.push(s.prompt)
    if (s.dialogue) parts.push(s.dialogue)
    if (s.action) parts.push(s.action)
    return parts.join(' ')
  }).join('\n')

  if (!analysisText.trim()) {
    toast.show('请先写剧本，或添加分镜');
    return
  }

  isExtractingCharacters.value = true
  try {
    const cfg = settingsStore.settings
    const data = await scriptIntel.analyze({
      text: analysisText,
      provider: cfg.analysisProvider || 'auto',
      // 云端走设置里的 OpenAI 兼容配置；本地单独一组地址/模型
      base_url: cfg.analysisProvider === 'local' ? (cfg.localLlmBaseUrl || '') : (cfg.llmConfig?.baseUrl || ''),
      api_key: cfg.analysisProvider === 'local' ? '' : (cfg.llmConfig?.apiKey || ''),
      model: cfg.analysisProvider === 'local' ? (cfg.localLlmModel || '') : (cfg.llmConfig?.model || ''),
    })
    if (data.success) {
      const result = data.data ?? {}
      extractedCharacters.value = normalizeCharDrafts(result.characters)
      extractedScenes.value = result.scenes || []
      extractedProps.value = result.props || []
      extractionSummary.value = result.summary || ''
      analysisMeta.value = {
        provider: String(data.provider_used || 'unknown'),
        degraded: Boolean(data.degraded),
        message: String(data.message || ''),
      }
      syncProjectAssetIds()
      if (analysisMeta.value.degraded) {
        toast.error('分析降级：只认出了角色名', analysisMeta.value.message)
      } else {
        toast.success(`分析完成：${extractedCharacters.value.length} 角色 / ${extractedScenes.value.length} 场景`)
      }
    } else {
      toast.error('分析失败', String(data.detail || '未知错误'))
    }
  } catch (e: any) {
    toast.error('分析失败', e?.message || String(e))
  } finally {
    isExtractingCharacters.value = false
  }
}

// 为所有色生成参考图
async function generateAllReferences() {
  if (extractedCharacters.value.length === 0) {
    toast.show('请先提取角色')
    return
  }
  isGeneratingReferences.value = true
  try {
    const data = await scriptIntel.generateReferences(extractedCharacters.value)
    if (data.success) {
      // 把参考图回写到角色
      for (const char of extractedCharacters.value) {
        const refs = data.data[char.name]
        if (refs) {
          char.referenceImages = refs.filter((r: any) => r.success).map((r: any) => r.image_url || r.image_path)
        }
      }
      toast.show('参考图生成完成')
    } else {
      toast.show('生成失败: ' + (data.detail || '未知错误'));
    }
  } catch (e) {
    toast.show('生成失败: ' + e);
  } finally {
    isGeneratingReferences.value = false
  }
}

// 绑定角色到分镜（和现有素材库系统打）
async function bindCharactersToShots() {
  if (extractedCharacters.value.length === 0) {
    toast.show('请先提取角色')
    return
  }
  try {
    // 1. 把提取的角色保存到素材库
    for (const char of extractedCharacters.value) {
      const existing = assetLibraryStore.characters.find((c: any) => c.name === char.name)
      if (!existing) {
        assetLibraryStore.addCharacter({
          name: char.name,
          gender: char.gender || 'other',
          age: parseInt(char.age) || 25,
          appearance: char.appearance || '',
          personality: char.personality || '',
          description: char.clothing || '',
          referenceImages: char.referenceImages || [],
          voiceType: char.voice_description || '',
          tags: ['auto-extracted'],
        })
      } else if ((char.referenceImages?.length || 0) > 0) {
        // 更新已有角色的参考图
        assetLibraryStore.updateCharacter(existing.id, {
          referenceImages: char.referenceImages,
          appearance: char.appearance || existing.appearance,
          voiceType: char.voice_description || existing.voiceType,
        })
      }
    }

    // 2. 把提取的场景保存到素材库
    for (const scene of extractedScenes.value) {
      const existing = assetLibraryStore.scenes.find((s: any) => s.name === scene.name)
      if (!existing) {
        assetLibraryStore.addScene({
          name: scene.name,
          description: scene.location || '',
          referenceImages: scene.reference_image ? [scene.reference_image] : [],
          tags: ['auto-extracted'],
        })
      }
    }

    syncProjectAssetIds()

    // 3. 调用后绑定API
    const shotDicts = shots.value.map((s: any, i: number) => ({
      id: s.id || "shot_" + (i+1),
      description: s.prompt || '',
      dialogue: s.dialogue || '',
    }))
    const data = await scriptIntel.bindShots({
        shots: shotDicts,
        characters: extractedCharacters.value,
        scenes: extractedScenes.value,
        props: extractedProps.value,
      })
    if (data.success) {
      // 4. 把绑定信息写入分镜的 characterIds 和 scene
      const boundShots = data.data.shots || []
      let boundCount = 0
      for (const bs of boundShots) {
        const shot = shots.value.find((s: Shot) => (s.id || '') === bs.shot_id)
        if (shot) {
          // 角色-> 素材库色ID
          const charIds = bs.characters.map((name: string) => {
            const char = assetLibraryStore.characters.find((c: any) => c.name === name)
            return char?.id || name
          })
          shot.characterIds = charIds
          // 场景-> 素材库场景ID
          if (bs.scene) {
            const sceneAsset = assetLibraryStore.scenes.find((s: any) => s.name === bs.scene)
            shot.scene = sceneAsset?.id || bs.scene
          }
          shot.consistencyPrompt = bs.generation_prompt
          boundCount++
        }
      }
      toast.show("已按 " + boundCount + " 个角色锁定一致性；角色参考图本次先忽略")
    } else {
      toast.show('绑定失败: ' + (data.detail || '未知错误'));
    }
  } catch (e) {
    toast.show('绑定失败: ' + e);
  }
}


// 匹配所有角色音色
async function matchAllVoices() {
  if (extractedCharacters.value.length === 0) {
    toast.show('请先提取角色')
    return
  }
  try {
    const data = await scriptIntel.matchVoices(extractedCharacters.value)
    if (data.success) {
      extractedCharacters.value = normalizeCharDrafts(data.data)
      // 音色必须落到角色卡上，否则下次配音又是随机声线（声音不一致的根因）
      let bound = 0
      for (const char of extractedCharacters.value) {
        if (!char.voice_id) continue
        const card = assetLibraryStore.characters.find((c: any) => c.name === char.name)
        if (card) {
          assetLibraryStore.updateCharacter(card.id, {
            voiceId: char.voice_id,
            voiceName: char.voice_name || voiceNames.value[char.voice_id] || char.voice_id,
          })
          bound++
        }
      }
      // 回填到已经绑定该角色的镜头
      for (const shot of shots.value) {
        const char = assetLibraryStore.characters.find((c: any) => (shot.characterIds || []).includes(c.id))
        if (char?.voiceId) shot.characterVoice = char.voiceId
      }
      shortDramaStore.save()
      toast.show(`音色匹配完成，${bound} 个角色已锁定音色`)
    }
  } catch (e) {
    toast.show('音色匹配失败: ' + e);
  }
}

// 脸一致校
async function checkFaceConsistency() {
  if (extractedCharacters.value.length === 0) {
    toast.show('请先提取角色')
    return
  }
  isCheckingConsistency.value = true
  consistencyResults.value = []
  try {
    const shotsWithImages = shots.value
      .filter((s: Shot) => s.status === 'success' && (s.outputUrl || s.outputPath))
      .map((s: Shot) => ({
        id: s.id,
        boundCharacters: s.characterIds || s.boundCharacters || [],
        generated_image_path: s.outputUrl || s.outputPath || s.thumbnail || '',
      }))
    if (shotsWithImages.length === 0) {
      toast.show('没有已生成的分镜，先生成');
      isCheckingConsistency.value = false
      return
    }
    const data = await scriptIntel.checkConsistency({
        shots: shotsWithImages,
        characters: extractedCharacters.value,
        threshold: 0.6,
      })
    if (data.success) {
      consistencyResults.value = data.data.results || []
      if (data.data.failed > 0) {
        toast.show(`一致性检查：${data.data.passed}/${data.data.total} 通过，${data.data.failed} 个不一致`)
      } else {
        toast.show(`全部 ${data.data.total} 个镜头通过一致性检查`)
      }
    }
  } catch (e) {
    toast.show('校验失败: ' + e);
  } finally {
    isCheckingConsistency.value = false
  }
}

// 一键成片片：提取角色→生成参考图→匹配音色→绑定分镜→自动生
async function oneClickProduction() {
  if (shots.value.length === 0) {
    toast.show('请先添加分镜')
    return
  }
  const hasEmptyPrompt = shots.value.some((s: Shot) => !s.prompt || !s.prompt.trim())
  if (hasEmptyPrompt) {
    toast.show('存在未填写画面描述的分镜，请先填写');
    return
  }
  // 费用预估
  try {
    const ed = await scriptIntel.estimateCost({
        shot_count: shots.value.length,
        seconds_per_shot: 5,
        character_count: extractedCharacters.value.length || 3,
        reference_images_per_shot: 2,
      })
    if (ed.success && ed.data) {
      const d = ed.data
      if (!confirm('一键合成全部\n\n预估成本: ' + JSON.stringify(d, null, 2) + '\n\n确认开始')) return
    } else {
      if (!confirm('一键成片将自动完成全部流程\n\n确认开始吗？')) return
    }
  } catch {
    if (!confirm('一键成片将自动完成全部流程\n\n确认开始吗？')) return
  }
  isOneClickRunning.value = true
  // 一键成片自动启用帧中继（保证跨镜连贯）
  if (!frameRelayEnabled.value) {
    frameRelayEnabled.value = true
  }
  oneClickStatus.value = '1/5 提取角色..'
  try {
    const shotDicts = shots.value.map((s: any, i: number) => ({
      id: s.id || 'shot_' + (i+1),
      prompt: s.prompt || '',
      dialogue: s.dialogue || '',
      action: s.action || '',
    }))
    const data = await scriptIntel.oneClick({ shots: shotDicts, generate_references: true, match_voices: true, auto_bind: true })
    if (!data.success) {
      toast.show(data.detail || '一键生成失败')
      isOneClickRunning.value = false
      return
    }
    oneClickStatus.value = '2/4 保存角色到素材库...'
    const result = data.data
    extractedCharacters.value = normalizeCharDrafts(result.characters)
    extractedScenes.value = result.scenes || []
    extractedProps.value = result.props || []
    extractionSummary.value = result.summary || ''
    for (const char of extractedCharacters.value) {
      const existing = assetLibraryStore.characters.find((c: any) => c.name === char.name)
      if (!existing) {
        const created = assetLibraryStore.addCharacter({
          name: char.name, gender: char.gender || 'other', age: parseInt(char.age) || 25,
          appearance: char.appearance || '', personality: char.personality || '',
          description: char.clothing || '', referenceImages: char.referenceImages || [],
          voiceType: char.voice_name || char.voice_description || '', tags: ['one-click'],
        })
        if (created && (char.voice_id || char.voice_name)) {
          assetLibraryStore.updateCharacter(created.id, {
            voiceId: char.voice_id || '',
            voiceName: char.voice_name || voiceNames.value[char.voice_id] || char.voice_id || '',
          } as any)
        }
      } else {
        const patch: any = {}
        if ((char.referenceImages?.length || 0) > 0) patch.referenceImages = char.referenceImages
        if (char.voice_id) patch.voiceId = char.voice_id
        if (char.voice_name || existing.voiceType !== (char.voice_description || '')) {
          if (char.voice_name || char.voice_description) patch.voiceType = char.voice_name || char.voice_description
        }
        if (Object.keys(patch).length > 0) assetLibraryStore.updateCharacter(existing.id, patch)
      }
    }
    for (const scene of extractedScenes.value) {
      const existing = assetLibraryStore.scenes.find((s: any) => s.name === scene.name)
      if (!existing) {
        assetLibraryStore.addScene({
          name: scene.name, description: scene.location || '',
          referenceImages: scene.reference_image ? [scene.reference_image] : [], tags: ['one-click'],
        })
      }
    }
    oneClickStatus.value = '3/4 绑定分镜...'
    const boundShots = result.bound_shots || []
    for (const bs of boundShots) {
      const shot = shots.value.find((s: Shot, idx: number) => (s.id || 'shot_' + (idx + 1)) === bs.shot_id)
      if (shot) {
        const charIds = (bs.characters || []).map((name: string) => {
          const char = assetLibraryStore.characters.find((c: any) => c.name === name)
          return char?.id || name
        })
        shot.characterIds = charIds
        if (bs.scene) {
          const sceneAsset = assetLibraryStore.scenes.find((s: any) => s.name === bs.scene)
          shot.scene = sceneAsset?.id || bs.scene
        }
        shot.consistencyPrompt = bs.generation_prompt
      }
    }
    oneClickStatus.value = '4/5 批量生成..'
    await generateAll(true)

    oneClickStatus.value = '5/5 合成成片...'
    const completedShots = shots.value.filter((s: Shot) => s.status === 'success' && (s.outputUrl || s.outputPath))
    if (completedShots.length > 0) {
      const outcome = await composeShotVideos(completedShots)
      if (outcome.success) {
        composedVideoPath.value = outcome.outputPath
        composedVideoUrl.value = outcome.url
        toast.show(describeComposeResult(outcome, '一键成片完成！'))
      } else {
        toast.show('视频生成完成，但合成成片失败: ' + outcome.error)
      }
    } else {
      toast.show('错误：没有可用的模型，错误不能自动恢复')
    }
    // 无论成败都要收起进度，否则失败后按钮一直显示“合成中”
    oneClickStatus.value = ''
    isOneClickRunning.value = false
  } catch (e) {
    isOneClickRunning.value = false
    toast.show('一键成片失败：' + e);
  }
}

// 合成成片：把已生成的分镜视频拼接+字幕
async function composeFinalVideo() {
  const completedShots = shots.value.filter((s: Shot) => s.status === 'success' && (s.outputUrl || s.outputPath))
  if (completedShots.length === 0) {
    toast.show('没有已生成的分镜视频，请先生成分镜');
    return
  }
  if (!confirm('将合成 ' + completedShots.length + ' 个镜头，确认继续吗？')) {
    return
  }
  isComposing.value = true
  try {
    const outcome = await composeShotVideos(completedShots)
    if (outcome.success) {
      composedVideoPath.value = outcome.outputPath
      composedVideoUrl.value = outcome.url
      toast.show(describeComposeResult(outcome, '合成完成！'))
    } else {
      toast.show('合成失败: ' + outcome.error)
    }
  } finally {
    isComposing.value = false
  }
}

// 剧本一致性检查
async function checkScriptConsistency() {
  if (shots.value.length === 0) {
    toast.show('请先添加分镜')
    return
  }
  isCheckingScript.value = true
  try {
    const shotData = shots.value.map((s: Shot) => ({
      prompt: s.prompt || '',
      dialogue: s.dialogue || '',
    }))
    const data = await scriptIntel.checkScriptConsistency(shotData)
    if (data.success) {
      scriptConsistencyResult.value = data.data
      const result = data.data
      if (result.has_issues) {
        const issues = result.issues.slice(0, 5).map((i: any, idx: number) =>
            (idx + 1) + ". [" + i.severity + "] " + i.description + "\n   : " + i.suggestion
        ).join('\n')
        toast.show(`剧本一致性检查完成\n发现 ${result.issues.length} 个问题\n\n${issues}\n\n${result.issues.length > 5 ? '……还有更多' : ''}`)
      } else {
        toast.show('剧本检查通过，未发现明显问题')
      }
    }
  } catch (e) {
    toast.show('检查失败：' + e);
  } finally {
    isCheckingScript.value = false
  }
}

// 七层提示词优化（批量优化所有分镜）
async function optimizeAllPrompts() {
  if (shots.value.length === 0) {
    toast.show('请先添加分镜')
    return
  }
  if (!confirm('H3 会重写所有镜头提示词（状态/服装/场景/道具/光影/角色/表情/台词），确认开始吗？')) {
    return
  }
  isOptimizingPrompts.value = true
  let optimized = 0
  try {
    for (let i = 0; i < shots.value.length; i++) {
      const shot = shots.value[i]
      if (!shot.prompt) continue
      // 收集出场角色
      const shotChars = (shot.characterIds || []).map((id: string) => {
        const char = assetLibraryStore.characters.find((c: any) => c.id === id)
        return char ? {
          name: char.name,
          appearance: char.appearance || char.description || '',
          clothing: char.description || '',
          reference_images: char.referenceImages || [],
        } : null
      }).filter(Boolean)

      const data = await scriptIntel.buildPrompt({
          shot_number: i + 1,
          characters: shotChars,
          raw_prompt: shot.prompt,
          dialogue: shot.dialogue || '',
          scene_name: shot.scene || '',
          output_format: 'simple',
        })
      if (data.success && data.data.prompt) {
        shot.consistencyPrompt = data.data.prompt
        optimized++
      }
    }
        toast.show("提示词优化完成，优化了 " + optimized + " 个镜头")
  } catch (e) {
    toast.show('优化失败: ' + e);
  } finally {
    isOptimizingPrompts.value = false
  }
}

// 帧中继开
function toggleFrameRelay() {
  frameRelayEnabled.value = !frameRelayEnabled.value
  if (frameRelayEnabled.value) {
    toast.show('链式生成说明\n第 N 个镜头会借用第 N-1 个镜头的尾帧作为首帧\n每镜时长建议 1 秒以上')
  }
}

// 生成角色5视图参考表
async function generateCharacterSheet() {
  if (extractedCharacters.value.length === 0) {
    toast.show('请先智能提取角色')
    return
  }
  isGeneratingSheet.value = true
  try {
    for (const char of extractedCharacters.value) {
      const data = await scriptIntel.generateCharacterSheet({
          character_name: char.name,
          appearance: char.appearance || '',
          clothing: char.clothing || char.description || '',
        })
      if (data.success) {
        const views = data.data.views || []
        const successCount = views.filter((v: any) => v.image_path).length
        console.log(`角色「${char.name}」三视图完成: ${successCount}/${views.length} 张`)
      }
    }
    toast.show('角色转面表生成完成\n结果保存在 backend/data/turnaround_sheets/')
  } catch (e) {
    toast.show('生成失败: ' + e);
  } finally {
    isGeneratingSheet.value = false
  }
}

// 生成场景5视图参考表
async function generateSceneSheet() {
  const sceneName = prompt('请输入场景名称（如：教室、走廊）')
  if (!sceneName) return
  const sceneDesc = prompt('请输入场景描述（选填）') || ''
  isGeneratingSheet.value = true
  try {
    const data = await scriptIntel.generateSceneSheet({
        scene_name: sceneName,
        description: sceneDesc,
      })
    if (data.success) {
      toast.show(`场景「${sceneName}」环绕参考表生成完成，5 视图已保存到 backend/data/turnaround_sheets/`)
    } else {
      toast.show('生成失败: ' + (data.detail || '未知错误'));
    }
  } catch (e) {
    toast.show('生成失败: ' + e);
  } finally {
    isGeneratingSheet.value = false
  }
}

// 参考图编号
async function autoNumberReferences() {
  if (extractedCharacters.value.length === 0) {
    toast.show('请先智能提取角色')
    return
  }
  try {
    const charData = extractedCharacters.value.map((c: any) => ({
      name: c.name,
      referenceImages: c.referenceImages || [],
      referenceImage: c.referenceImage || c.imageUrl || '',
    }))
    const data = await scriptIntel.numberReferences({
        characters: charData,
        base_prompt: activeShot.value.prompt || '',
      })
    if (data.success) {
      const d = data.data
      let msg = `参图编号完成（共${d.slots.length}张）：\n\n${d.declaration}`
      if (d.warnings && d.warnings.length > 0) {
        msg += '\n\n警告：\n' + d.warnings.join('\n')
      }
      if (d.prompt_with_refs) {
        msg += '\n\n带引用的提示词览：\n' + d.prompt_with_refs.substring(0, 200) + '...'
      }
      toast.show(msg)
    }
  } catch (e) {
    toast.show('编号失败: ' + e);
  }
}

// 结构验证
async function validateStructure() {
  try {
    const shotData = shots.value.map((s: Shot) => ({
      prompt: s.prompt || '',
      dialogue: s.dialogue || '',
      characterIds: s.characterIds || [],
      scene: s.scene || '',
      duration: s.duration || 5,
    }))
    const data = await scriptIntel.validateScript(shotData)
    if (data.success) {
      const d = data.data
      let msg = `结构验证完成\n\n统：\n  总分 ${d.stats.total_shots}\n  空提示词: ${d.stats.empty_prompts}\n  无 ${d.stats.shots_without_characters}\n  无 ${d.stats.shots_without_dialogue}\n\n`
      if (d.issues.length > 0) {
        msg += `发现 ${d.issue_count} 个问题：\n`
        d.issues.slice(0, 8).forEach((issue: any, i: number) => {
          msg += (i + 1) + ". [" + issue.level + "] " + issue.message + "\n   " + issue.suggestion + "\n"
        })
        if (d.issues.length > 8) msg += "... " + (d.issues.length - 8) + " \n"
      } else {
        msg += '结构完整，未发现'
      }
      toast.show(msg)
    }
  } catch (e) {
    toast.show('验证失败: ' + e);
  }
}

// 准入检查
async function checkAdmission() {
  try {
    const refCount = activeShot.value.characterIds.length || 0
    const data = await scriptIntel.checkAdmission({
        prompt: activeShot.value.prompt || '',
        reference_count: refCount,
        duration: activeShot.value.duration || 5,
        resolution: '720P',
      })
    if (data.success) {
      const d = data.data
      let msg = `准入检查${d.allowed ? '通过' : '未通过'}\n\n`
      msg += `通过: ${d.passed_count}/${d.total_count}\n\n`
      d.checks.forEach((c: any) => {
        const icon = c.passed ? '[OK]' : '[FAIL]'
          msg += icon + " " + c.name + ": " + c.message + "\n"
        if (!c.passed && c.suggestion) msg += `     建: ${c.suggestion}\n`
      })
      if (d.warnings.length > 0) {
        msg += `\n警告：\n${d.warnings.join('\n')}`
      }
      toast.show(msg)
    }
  } catch (e) {
    toast.show('检查失败：' + e);
  }
}

// 提示词
async function applyPromptRules() {
  if (!activeShot.value.prompt) {
    toast.show('请先选择有提示词的镜头')
    return
  }
  try {
    const charName = extractedCharacters.value[0].name || ''
    const data = await scriptIntel.applyPromptRules({
        prompt: activeShot.value.prompt,
        character_name: charName,
        duration: activeShot.value.duration || 5,
      })
    if (data.success) {
      const d = data.data
      let msg = `提示词则分析\n\n应用规则: ${d.rules_applied.join(', ')}\n\n`
      if (d.issues_found.length > 0) {
        msg += `发现：\n${d.issues_found.map((i: string) => '- ' + i).join('\n')}\n\n`
      }
      if (d.suggestions.length > 0) {
        msg += "优化建：\n" + d.suggestions.map((s: string) => '- ' + s).join('\n')
      }
      toast.show(msg)
    }
  } catch (e) {
    toast.show('规则分析失败: ' + e);
  }
}

// 项目摘要
async function showProjectSummary() {
  try {
    const data = await scriptIntel.projectSummary()
    if (data.success) {
      const d = data.data
      let msg = `项目摘要\n\n`
      msg += `剧集数量: ${d.episode_count}\n`
      msg += `已完 ${d.completed_count}\n`
      msg += `目标总时长 ${d.total_target_duration} 秒\n`
      msg += `实际总时长 ${d.total_actual_duration} 秒\n`
      msg += `总 $${d.total_budget}\n`
      msg += `实际花费：$${d.total_actual_cost.toFixed(4)}\n`
      msg += `账本条目：${d.total_ledger_entries}\n\n`
      if (d.episodes.length > 0) {
        msg += `剧集列表：\n`
        d.episodes.forEach((ep: any) => {
          const progress = ep.target_duration > 0 ? Math.min(100, Math.round(ep.actual_duration / ep.target_duration * 100)) : 0
          msg += `  ${ep.episode_number}集「${ep.title}」 ${progress}% (${ep.actual_duration}/${ep.target_duration}s)\n`
        })
      } else {
        msg += "当前场景中缺少道具\n"
      }
      toast.show(msg)
    }
  } catch (e) {
    toast.show('获取项目摘要失败：' + e);
  }
}

// 演示包
async function exportPresentationBundle() {
  try {
    const shotData = shots.value.map((s: Shot) => ({
      title: s.title || "镜头" + s.id,
      prompt: s.prompt || '',
      dialogue: s.dialogue || '',
      duration: s.duration || 5,
    }))
    const charData = extractedCharacters.value.map((c: any) => ({
      name: c.name,
      appearance: c.appearance || c.description || '',
      referenceImages: c.referenceImages || [],
    }))
    const data = await scriptIntel.createPresentationBundle({
        name: '柚绘演示',
        shots: shotData,
        characters: charData,
      })
    if (data.success) {
      const d = data.data
      let msg = `演示包创建成功！\n\n`
      msg += `名称: ${d.name}\n`
      msg += `文件 ${d.file_count}\n`
      msg += `大小: ${d.total_size_mb}MB\n`
      msg += `路径：${d.path}\n\n`
      msg += `包含内：\n`
      for (const [key, included] of Object.entries(d.includes)) {
        msg += `  ${included ? '[x]' : '[ ]'} ${key}\n`
      }
      toast.show(msg)
    }
  } catch (e) {
    toast.show('导出失败: ' + e);
  }
}

// 记忆搜索
async function searchMemory() {
  const keyword = prompt('ؼ(ɫ//ؼ):')
  if (!keyword) return
  try {
    const data = await scriptIntel.searchMemory(keyword)
    if (data.success) {
      const results = data.data as any[]
      if (!results || results.length === 0) {
        toast.show(`找到与「${keyword}」相关的记忆`)
        return
      }
      let msg = `找到 ${results.length} 条忆：\n\n`
      results.slice(0, 10).forEach((item: any, i: number) => {
        const valueStr = typeof item.value === 'string' ? item.value : JSON.stringify(item.value)
        msg += (i + 1) + ". [" + item.level + "] " + item.key + "\n"
        msg += `   ${valueStr.substring(0, 80)}${valueStr.length > 80 ? '...' : ''}\n`
        msg += `   标: ${item.tags.join(', ')} | 重 ${item.importance}\n\n`
      })
      toast.show(msg)
    }
  } catch (e) {
    toast.show('搜索失败: ' + e);
  }
}

// 切换风格
async function changeStyle() {
  try {
    await scriptIntel.setStyle(currentStyle.value)
  } catch (e) {
    console.warn('切换风格失败:', e)
  }
}

/** 后端拿不到画风时用这套兜底，至少下拉框不是空的 */
const FALLBACK_STYLES = [
  { style_id: 'anime_90s', style_name: '90年代复古日漫' },
  { style_id: 'cinematic', style_name: '电影感写实' },
  { style_id: 'ink', style_name: '国风水墨' },
  { style_id: 'anime', style_name: '赛璐璐动画' },
]

/** 加载画风列表（原来 availableStyles 永远是空数组，下拉框点开什么都没有） */
async function loadStyleOptions() {
  try {
    const res: any = await scriptIntel.styles()
    const list = res?.data?.styles
    if (Array.isArray(list) && list.length > 0) {
      availableStyles.value = list
      const current = res?.data?.current
      if (typeof current === 'string' && current) currentStyle.value = current
      return
    }
  } catch (e) {
    console.warn('加载画风列表失败，使用内置列表:', e)
  }
  availableStyles.value = FALLBACK_STYLES
}

// 成本预估
async function showCostEstimate() {
  try {
    const data = await scriptIntel.estimateCost({
        shot_count: shots.value.length,
        seconds_per_shot: 5,
        character_count: extractedCharacters.value.length,
        reference_images_per_shot: 2,
      })
    if (data.success) {
      const d = data.data
      let msg = `成本预估（${d.currency}）\n\n`
      msg += `视频生成: $${d.video_cost}\n`
      msg += `参图生成: $${d.image_cost}\n`
      msg += `文本处理: $${d.text_cost}\n`
      msg += `合: $${d.total_cost}\n\n`
      if (d.is_free) {
        msg += d.note + '\n\n实际费用: $0（限时免费中'
      }
      toast.show(msg)
    }
  } catch (e) {
    toast.show('预估失败: ' + e);
  }
}

// 导入剧本
async function importScriptText() {
  const text = prompt('请粘贴剧本，或按场景标记（INT. 教室 - 场景1：教室）：')
  if (!text) return
  try {
    const data = await scriptIntel.importScript(text)
    if (data.success && data.data.success) {
      const d = data.data
      toast.show(`剧本导入成功\n检测到 ${d.scene_count} 个场景、${d.character_count} 个角色\n\n角色：${d.characters.join('、')}`)
    } else {
      toast.show('导入失败: ' + (data.data.error || '未知错误'));
    }
  } catch (e) {
    toast.show('导入失败: ' + e);
  }
}

// 导出剪映草稿
async function exportJianyingDraft() {
  const completedShots = shots.value.filter((s: Shot) => s.status === 'success' && (s.outputUrl || s.outputPath))
  if (completedShots.length === 0) {
    toast.show('没有已完成生成的镜头，先生成');
    return
  }
  const clips = completedShots.map((s: any, i: number) => ({
    video_path: s.outputPath || s.outputUrl,
    duration: s.duration || 5,
    title: s.title || "镜头" + i + 1,
    prompt: s.prompt || '',
  }))
  try {
    const data = await scriptIntel.exportJianying(clips, '柚绘剪映导出')
    if (data.success) {
      toast.show(`剪映草稿导出成功\n路径：${data.draft_path}\n片段数 ${data.clip_count}\n总时长 ${data.total_duration} 秒\n\n将整个文件夹导入剪映即可编辑`)
    } else {
      toast.show('导出失败: ' + (data.error || '未知错误'));
    }
  } catch (e) {
    toast.show('导出失败: ' + e);
  }
}

function getRoleLabel(role: string): string {
  const map: Record<string, string> = {
    protagonist: '主',
    supporting: '配',
    antagonist: '反派',
    narrator: '旁白',
  }
  return map[role] || role
}

// 质量档位选择
const selectedQuality = ref('standard')
const dependencyResult = ref<any>(null)
const selectedWorkflow = ref('')

function onWorkflowChange() {
  if (!selectedWorkflow.value) return
  // 根据工作流自动调整档
  if (selectedWorkflow.value.includes('turbo') || selectedWorkflow.value.includes('fast')) {
    selectedQuality.value = 'fast'
  } else if (selectedWorkflow.value.includes('high') || selectedWorkflow.value.includes('高画')) {
    selectedQuality.value = 'high_quality'
  } else {
    selectedQuality.value = 'standard'
  }
}
const structuredWorkflows = ref<any>(null)


// 智能分镜
const showStoryboardPanel = ref(false)
const storyboardScript = ref('')
const isGeneratingStoryboard = computed(() => creativeStore.isGeneratingStoryboard)
const storyboardShots = computed(() => creativeStore.storyboardShots)
const importedStoryboard = ref<any[] | null>(null)
const previewStoryboardShots = computed<any[]>(() => importedStoryboard.value || storyboardShots.value)
const storyboardFileInput = ref<HTMLInputElement | null>(null)
const episodeShots = computed(() =>
  shots.value.filter((s: any) => (s.episode || 1) === shortDramaStore.currentEpisode),
)

async function handleGenerateStoryboard() {
  if (!storyboardScript.value.trim()) {
    toast.show('请输入剧情创意描述')
    return
  }
  try {
    importedStoryboard.value = null
    await creativeStore.generateStoryboard(storyboardScript.value, {
      shotCount: 10,
      durationPerShot: 5,
      // 走大模型拆：画面描述里有人物、动作、景别，规则版只能按句号切，出片会空
      useLLM: true
    })
    if (creativeStore.storyboardLLMPrompt) {
      toast.show('已生成提示词，但当前没有接 LLM，先把剧本写具体些再拆分')
    } else if (storyboardShots.value.length === 0) {
      toast.show('没拆出镜头，剧本可能太短，补几句再试')
    }
  } catch (e) {
    toast.show('智能分镜失败：' + (e instanceof Error ? e.message : String(e)))
  }
}

/** 打开分镜面板时，把剧本工作区里已经写好的剧本带进来，省得再粘一遍 */
function openStoryboardPanel() {
  if (!storyboardScript.value.trim()) {
    const drafted = (shortDramaStore.project.script || '').trim()
    if (drafted) storyboardScript.value = drafted
  }
  importedStoryboard.value = null
  showStoryboardPanel.value = true
}

/* ===== 分镜工程导出 / 导入（storyboard.json） ===== */

function storyboardExportShot(sb: any, idx: number) {
  return {
    index: idx + 1,
    title: sb.title || sb.name || `镜头 ${idx + 1}`,
    prompt: sb.prompt || '',
    negativePrompt: sb.negativePrompt || '',
    duration: Number(sb.duration) || 5,
    resolution: sb.resolution || '480p',
    steps: Number(sb.steps) || 1,
    seed: typeof sb.seed === 'number' ? sb.seed : -1,
    mode: sb.mode || 'T2VA',
    shotSize: sb.shotSize || sb.shot_type || '',
    cameraAngle: sb.cameraAngle || '',
    cameraMovement: sb.cameraMovement || sb.camera_movement || '',
    dialogue: sb.dialogue || '',
    action: sb.action || '',
    scene: sb.scene || '',
    sceneId: sb.sceneId || '',
    characterIds: Array.isArray(sb.characterIds) ? sb.characterIds : [],
    propIds: Array.isArray(sb.propIds) ? sb.propIds : [],
    transition: sb.transition || '',
    firstFrame: sb.firstFrame || '',
    lastFrame: sb.lastFrame || '',
    refImages: Array.isArray(sb.refImages) ? sb.refImages : [],
  }
}

function exportStoryboardJson() {
  const list = episodeShots.value
  if (!list.length) {
    toast.show('当前集还没有镜头可导出')
    return
  }
  const payload = {
    format: 'youhui-storyboard',
    version: 1,
    exportedAt: new Date().toISOString(),
    project: {
      id: shortDramaStore.project?.id || '',
      title: shortDramaStore.project?.title || '',
      episode: shortDramaStore.currentEpisode,
    },
    shots: list.map((sb: any, idx: number) => storyboardExportShot(sb, idx)),
  }
  const blob = new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json;charset=utf-8' })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  const stamp = new Date().toISOString().slice(0, 10)
  a.href = url
  a.download = `柚绘分镜_${shortDramaStore.project?.title || '项目'}_第${shortDramaStore.currentEpisode}集_${stamp}.json`
  document.body.appendChild(a)
  a.click()
  document.body.removeChild(a)
  URL.revokeObjectURL(url)
  toast.show(`已导出 ${list.length} 个镜头的分镜 JSON`)
}

function triggerStoryboardImport() {
  storyboardFileInput.value?.click()
}

function normalizeImportedShot(raw: any, idx: number) {
  if (!raw || typeof raw !== 'object') return null
  const prompt = String(raw.prompt || raw.description || '').trim()
  if (!prompt) return null
  return {
    ...raw,
    index: idx,
    title: String(raw.title || raw.name || `镜头 ${idx + 1}`),
    prompt,
    duration: Number(raw.duration) || 5,
    shot_type: raw.shot_type || raw.shotSize || '',
    camera_movement: raw.camera_movement || raw.cameraMovement || '',
    camera_angle: raw.camera_angle || raw.cameraAngle || '',
  }
}

function onStoryboardFileChange(ev: Event) {
  const input = ev.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file) return
  if (file.size > 2 * 1024 * 1024) {
    toast.show('分镜 JSON 太大了（超过 2MB），请精简后再导入')
    return
  }
  const reader = new FileReader()
  reader.onload = () => {
    try {
      const parsed = JSON.parse(String(reader.result || ''))
      const rawList = Array.isArray(parsed) ? parsed : parsed?.shots
      if (!Array.isArray(rawList) || rawList.length === 0) {
        toast.show('这个 JSON 里没有 shots 分镜列表')
        return
      }
      if (rawList.length > 200) {
        toast.show('一次最多导入 200 个镜头')
        return
      }
      const normalized = rawList.map(normalizeImportedShot).filter(Boolean).slice(0, 200) as any[]
      if (!normalized.length) {
        toast.show('分镜里没有可用的 prompt 字段')
        return
      }
      importedStoryboard.value = normalized
      toast.show(`已导入 ${normalized.length} 个镜头，确认后应用`)
    } catch (e) {
      toast.show('分镜 JSON 格式不对：' + (e instanceof Error ? e.message : String(e)))
    }
  }
  reader.onerror = () => toast.show('读取文件失败，请重试')
  reader.readAsText(file, 'utf-8')
}

function applyStoryboardToShots() {
  const source = previewStoryboardShots.value as any[]
  if (!source.length) return

  const currentEpisode = shortDramaStore.currentEpisode
  // 只覆盖当前集，保留其他集的镜头
  const otherEpisodes = shortDramaStore.project.shots.filter(
    (s: any) => (s.episode || 1) !== currentEpisode,
  )
  const baseIndex = otherEpisodes.length
  const now = Date.now()
  const mapped = source.map((sb, idx) => ({
    id: `shot_${now}_${idx}`,
    index: baseIndex + idx,
    episode: currentEpisode,
    title: sb.title || `镜头 ${idx + 1}`,
    type: sb.type || 'normal',
    prompt: sb.prompt || '',
    negativePrompt: sb.negativePrompt || '',
    dialogue: sb.dialogue || '',
    action: sb.action || '',
    shotSize: sb.shotSize || sb.shot_type || '',
    cameraMovement: sb.cameraMovement || sb.camera_movement || '',
    cameraAngle: sb.cameraAngle || sb.camera_angle || '',
    duration: Number(sb.duration) || 5,
    mode: sb.mode || 'T2VA',
    resolution: sb.resolution || '768原生',
    steps: Number(sb.steps) || 12,
    seed: typeof sb.seed === 'number' ? sb.seed : -1,
    status: 'idle',
    progress: 0,
    characters: sb.characters || [],
    characterIds: Array.isArray(sb.characterIds) ? sb.characterIds : [],
    propIds: Array.isArray(sb.propIds) ? sb.propIds : [],
    scene: sb.scene || '',
    sceneId: sb.sceneId || '',
    referenceImages: [],
    refImages: Array.isArray(sb.refImages) ? sb.refImages : [],
    firstFrame: sb.firstFrame || '',
    lastFrame: sb.lastFrame || '',
    stillUrl: '',
    stillConfirmed: false,
    transition: sb.transition || '',
    ambientSound: '', sfx: '', foley: '', transitionSound: '', bgm: '',
    refAudios: [], characterVoice: '', supportingVoice: '', narratorVoice: '',
    createdAt: now, updatedAt: now,
  })) as any

  shortDramaStore.project.shots = [...otherEpisodes, ...mapped]
  // 重新按全局 index 对齐（后端/列表都按 index 找镜头）
  shortDramaStore.project.shots.forEach((shot: any, i: number) => { shot.index = i })
  shortDramaStore.activeShotIndex = baseIndex
  shortDramaStore.save()
  importedStoryboard.value = null
  showStoryboardPanel.value = false
  toast.show(`已应用 ${mapped.length} 个镜头到第 ${currentEpisode} 集`)
}

// 项目管理
const showProjectPanel = ref(false)
const newProjectName = ref('')

async function handleCreateProject() {
  if (!newProjectName.value.trim()) {
    toast.show('请输入项目名称');
    return
  }
  await creativeStore.createProject(newProjectName.value, 'drama')
  newProjectName.value = ''
  await creativeStore.saveCurrentProject({
    shots: shortDramaStore.shots,
    characters: assetLibraryStore.characters,
    scenes: assetLibraryStore.scenes
  })
}

async function handleSaveProject() {
  if (!creativeStore.currentProjectId) {
    toast.show('请先创建或选择一个项目');
    return
  }
  const ok = await creativeStore.saveCurrentProject({
    shots: shortDramaStore.shots,
    characters: assetLibraryStore.characters,
    scenes: assetLibraryStore.scenes
  })
  if (ok === false) {
    toast.show('项目保存失败，请检查后端是否启动')
    return
  }
  toast.show('项目已保存');
}

/** 载入项目内保存的镜头/角色/场景，让「我的项目」可以真正重新打开 */
function hydrateProject(project: any) {
  const incomingShots = Array.isArray(project?.shots) ? project.shots : []
  if (incomingShots.length > 0) {
    const now = Date.now()
    const restored = incomingShots.map((s: any, idx: number) => ({
      ...s,
      id: s.id || `shot_${now}_${idx}`,
      index: idx,
      status: s.status || (s.outputUrl || s.outputPath ? 'success' : 'idle'),
      progress: s.status === 'success' ? 100 : (s.progress || 0),
    })) as any
    shortDramaStore.setShots(restored)
    shortDramaStore.activeShotIndex = 0
    // 手机端保存过的剧本/分集信息也回填给电脑端
    const mobileState = project?.settings?.__mobileState
    if (mobileState && typeof mobileState === 'object') {
      shortDramaStore.updateProject({
        script: mobileState.script ?? shortDramaStore.project.script,
        episodes: mobileState.episodes ?? shortDramaStore.project.episodes,
        stylePrompt: mobileState.stylePrompt ?? shortDramaStore.project.stylePrompt,
      })
      if (mobileState.currentEpisode) shortDramaStore.setCurrentEpisode(Number(mobileState.currentEpisode))
    }
  } else {
    // 空项目不能沿用上一个项目的镜头；给一个默认空镜头，避免页面里 activeShot.title 等取值崩掉
    shortDramaStore.clearAllShots()
  }
  for (const raw of (project?.characters || [])) {
    if (!raw || (!raw.name && !raw.id)) continue
    const c: any = normalizeCharDraft({ ...raw })
    const refs = Array.isArray(c.referenceImages) ? c.referenceImages : []
    const incoming = {
      ...c,
      id: c.id || `char_${Date.now()}_${Math.random().toString(36).slice(2, 6)}`,
      name: c.name || '未命名角色',
      gender: c.gender || 'other',
      age: c.age || 25,
      description: c.description || '',
      appearance: c.appearance || '',
      personality: c.personality || '',
      referenceImages: refs,
      voiceType: c.voiceType || '',
      voiceId: c.voiceId || '',
      voiceName: c.voiceName || '',
      avatar: c.avatar || '',
      tags: Array.isArray(c.tags) ? c.tags : [],
      createdAt: c.createdAt || Date.now(),
      updatedAt: c.updatedAt || Date.now(),
    } as any
    const idx = assetLibraryStore.characters.findIndex((x: any) => (c.id && x.id === c.id) || (c.name && x.name === c.name))
    if (idx >= 0) {
      // 同名/同 id 角色用项目里的最新数据覆盖，避免沿用素材库里的旧版本
      assetLibraryStore.characters[idx] = { ...assetLibraryStore.characters[idx], ...incoming }
    } else {
      assetLibraryStore.characters.push(incoming)
    }
  }
  for (const raw of (project?.scenes || [])) {
    if (!raw || (!raw.name && !raw.id)) continue
    const sc: any = raw
    const refs = Array.isArray(sc.referenceImages)
      ? sc.referenceImages
      : (Array.isArray(sc.reference_images) ? sc.reference_images : [])
    const incoming = {
      ...sc,
      id: sc.id || `scene_${Date.now()}_${Math.random().toString(36).slice(2, 6)}`,
      name: sc.name || '未命名场景',
      description: sc.description || '',
      environment: sc.environment || '',
      lighting: sc.lighting || '',
      atmosphere: sc.atmosphere || '',
      timeOfDay: sc.timeOfDay || sc.time_of_day || '白天',
      weather: sc.weather || '晴',
      referenceImages: refs,
      conceptImage: sc.conceptImage || sc.reference_image || '',
      tags: Array.isArray(sc.tags) ? sc.tags : [],
      createdAt: sc.createdAt || Date.now(),
      updatedAt: sc.updatedAt || Date.now(),
    } as any
    const idx = assetLibraryStore.scenes.findIndex((x: any) => (sc.id && x.id === sc.id) || (sc.name && x.name === sc.name))
    if (idx >= 0) {
      assetLibraryStore.scenes[idx] = { ...assetLibraryStore.scenes[idx], ...incoming }
    } else {
      assetLibraryStore.scenes.push(incoming)
    }
  }
  shortDramaStore.save()
}

async function handleSelectProject(projectId: string) {
  if (!projectId) {
    creativeStore.selectProject('')
    return
  }
  try {
    const project = await creativeStore.getProjectDetail(projectId)
    if (!project) {
      toast.show('读取项目失败，请确认后端已启动')
      return
    }
    // 读取成功后再切换当前项目，失败时保留原项目上下文
    creativeStore.selectProject(projectId)
    hydrateProject(project)
    toast.show(`已载入项目：${project.name || ''}`)
    showProjectPanel.value = false
  } catch (e: any) {
    toast.show('载入项目失败：' + (e?.message || String(e)))
  }
}

// 模板
const showTemplatePanel = ref(false)
const templates = computed(() => creativeStore.templates)

async function handleApplyTemplate(templateId: string) {
  const template = await creativeStore.getTemplateDetail(templateId)
  if (template && template.shots && template.shots.length > 0) {
    shortDramaStore.project.shots = template.shots.map((s: any, idx: number) => ({
      id: `shot_${Date.now()}_${idx}`,
      index: idx + 1,
      ...s,
      status: 'pending'
    })) as any
    shortDramaStore.activeShotIndex = 0
    shortDramaStore.save()
    showTemplatePanel.value = false
    toast.show("已应用模板：" + template.name)
  }
}

// 速度控制

// 字幕生成
const showSubtitlePanel = ref(false)
const subtitleText = ref('')

async function handleGenerateSubtitles() {
  if (!subtitleText.value.trim()) {
    toast.show('请输入台词文本');
    return
  }
  const totalDuration = shortDramaStore.shots.reduce((sum: number, s: any) => sum + (s.duration || 5), 0)
  const result = await creativeStore.generateSubtitles(subtitleText.value, undefined, totalDuration)
  if (result.srtPath) {
    toast.show(`字幕生成完成：${result.srtPath}（${result.count} 条）`)
  }
}

// 初
onMounted(() => {
  creativeStore.init()
})

const qualityOptions = [
  { id: 'fast', label: '快速', icon: 'fast', description: '4步采样，速度最快，适合预览测试' },
  { id: 'standard', label: '标准', icon: 'standard', description: '8步采样，SageAttention加速，日常推荐' },
  { id: 'high_quality', label: '高画质', icon: 'high-quality', description: '12步采样，最高质量，适合最终成片' },
]

// 视频预览
const showPreview = ref(false)
const previewUrl = ref('')
const previewTitle = ref('')

const shots = computed(() => shortDramaStore.shots)
const activeShot = computed(() => shortDramaStore.activeShot)

// 提示词优化器（状态、接口调用、本地兜底、写回镜头，见 composables/usePromptOptimizer）
const {
  showPromptOptimizer,
  optimizerInput,
  optimizerOutput,
  optimizerStyle,
  isOptimizing,
  openPromptOptimizer,
  runPromptOptimize,
  applyOptimizedPrompt,
} = usePromptOptimizer({
  activeShot,
  notify: (message) => toast.show(message),
})
const activeShotIndex = computed(() => shortDramaStore.activeShotIndex)
const totalDuration = computed(() => shortDramaStore.totalDuration)
const overallProgress = computed(() => shortDramaStore.overallProgress)
const characters = computed(() => assetLibraryStore.characters)
const scenes = computed(() => assetLibraryStore.scenes)

/* ========== 分集与故事记忆 ========== */
const projectEpisodes = computed(() => shortDramaStore.project.episodes || [])
const currentEpisode = computed(() => shortDramaStore.currentEpisode)
const currentEpisodeSummary = computed(() => shortDramaStore.currentEpisodeSummary)
const currentEpisodeMeta = computed(() => shortDramaStore.getEpisodeMeta(shortDramaStore.currentEpisode))
const memoryBefore = computed(() => shortDramaStore.storyMemoryBefore(shortDramaStore.currentEpisode))
const showEpisodeMemory = ref(false)
const isSummarizing = ref(false)

function countShotsOfEpisode(ep: number) {
  return shortDramaStore.shots.filter((s: any) => (s.episode || 1) === ep).length
}

function switchEpisode(ep: number) {
  shortDramaStore.setCurrentEpisode(ep)
}

function addNewEpisode() {
  shortDramaStore.addEpisode()
  showEpisodeMemory.value = true
}

function renameEpisode(title: string) {
  shortDramaStore.setEpisodeTitle(shortDramaStore.currentEpisode, title)
}

function saveEpisodeSummary(text: string) {
  shortDramaStore.setEpisodeSummary(shortDramaStore.currentEpisode, text)
  toast.show('本集梗概已存，下一集会拿它当前情提要')
}

/** 按本集镜头的台词/动作/描述，让模型总结一段梗概 */
async function autoSummarizeEpisode() {
  const ep = shortDramaStore.currentEpisode
  const lines = shortDramaStore.shots
    .filter((s: any) => (s.episode || 1) === ep)
    .map((s: any, i: number) => {
      const bits = [s.prompt, s.action, s.dialogue].filter(Boolean).join('；')
      return `${i + 1}. ${bits}`
    })
    .filter((x) => x.length > 3)
  if (lines.length === 0) {
    toast.show('本集还没有镜头内容，先写画面或台词')
    return
  }
  isSummarizing.value = true
  try {
    const res = await apiFetch(API_BASE_URL + '/agnes/text/chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        prompt:
          `把下面这一集短剧的分镜压成 120 字以内的梗概，用"谁做了什么、结果如何"的顺序，` +
          `保留关键人物、关键道具、关键转折，不要写镜头语言：\n${lines.join('\n')}`,
        system_prompt: '你是短剧编剧，只输出梗概正文，不要标题、不要解释。',
        temperature: 0.4,
        max_tokens: 500,
      }),
    })
    const data = await res.json().catch(() => null)
    const text = (
      data?.data?.reply ||
      data?.data?.content ||
      data?.content ||
      data?.reply ||
      ''
    ).trim()
    if (!res.ok || !text) {
      toast.show(data?.detail || '总结失败，稍后再试')
      return
    }
    shortDramaStore.setEpisodeSummary(ep, text)
    toast.show('梗概已写进故事记忆')
  } catch (e) {
    toast.show('总结失败: ' + (e instanceof Error ? e.message : String(e)))
  } finally {
    isSummarizing.value = false
  }
}


// 筛选标签与筛选后的镜头列表（带原始索引），逻辑见 composables/useShotFilters
const { currentFilter, filterTabs, filteredShots, getFilterCount } = useShotFilters(shots)

// 镜头上移/下移
function moveShotUp(index: number) {
  if (index > 0) {
    shortDramaStore.moveShot(index, index - 1)
  }
}

function moveShotDown(index: number) {
  if (index < shots.value.length - 1) {
    shortDramaStore.moveShot(index, index + 1)
  }
}

// 清空所有镜头
function clearAllShots() {
  if (confirm('确定要清空所有镜头吗？操作不可撤销')) {
    shortDramaStore.clearAllShots()
  }
}

// 导出数据为JSON备份
function exportData() {
  try {
    const data = {
      version: '1.0.0',
      exportTime: new Date().toISOString(),
      shortDrama: {
        shots: shortDramaStore.shots,
        activeShotIndex: shortDramaStore.activeShotIndex,
      },
      settings: settingsStore.settings,
    }
    const jsonStr = JSON.stringify(data, null, 2)
    const blob = new Blob([jsonStr], { type: 'application/json' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `柚绘短剧备份_${new Date().toISOString().slice(0, 10)}.json`
    document.body.appendChild(a)
    a.click()
    document.body.removeChild(a)
    URL.revokeObjectURL(url)
    toast.show('数据导出成功');
  } catch (error) {
    console.error('导出失败:', error)
    toast.show('失败: ' + (error as Error).message);
  }
}

// 从JSON文件导入数据
function importData() {
  const input = document.createElement('input')
  input.type = 'file'
  input.accept = '.json'
  input.onchange = (e) => {
    const file = (e.target as HTMLInputElement).files?.[0]
    if (!file) return

    const reader = new FileReader()
    reader.onload = (event) => {
      try {
        const data = JSON.parse((event.target as FileReader | null)?.result as string)
        if (!data.shortDrama || !data.shortDrama.shots) {
          toast.show('无效的备份文件格式');
          return
        }

        if (!confirm("导入会替换当前 " + data.shortDrama.shots.length + " 个镜头，继续吗？")) {
          return
        }

        // 清空当前镜头
        while (shots.value.length > 0) {
          shortDramaStore.removeShot(0)
        }

        // 导入镜头（直接操作store内部数组
        data.shortDrama.shots.forEach((shot: any) => {
          shortDramaStore.shots.push(shot)
        })
        if (data.shortDrama.activeShotIndex !== undefined) {
          shortDramaStore.activeShotIndex = data.shortDrama.activeShotIndex
        }

        // 导入设置
        if (data.settings) {
          Object.assign(settingsStore.settings, data.settings)
          settingsStore.save()
        }

        shortDramaStore.save()
        toast.show("成功！已生成 " + data.shortDrama.shots.length + " 个镜头")
      } catch (error) {
        console.error('导入失败:', error)
        toast.show('导入失败：文件格式错误或文件已损坏')
      }
    }
    reader.readAsText(file)
  }
  input.click()
}

// 预查系
const showPreCheck = ref(false)
const preCheckResults = ref<Array<{ level: string; title: string; message: string }>>([])

function runPreCheck() {
  const results: Array<{ level: string; title: string; message: string }> = []

  if (shots.value.length === 0) {
    results.push({
      level: 'error',
      title: '无镜',
      message: '当前没有任何镜头，先添加镜',
    })
    preCheckResults.value = results
    showPreCheck.value = true
    return
  }

  shots.value.forEach((shot, index) => {
    const shotNum = index + 1

    // 检查画面描述
    if (!shot.prompt || shot.prompt.trim() === '') {
      results.push({
        level: 'error',
        title: "第" + shotNum + "镜头：为",
        message: '请选择镜头',
      })
    } else {
      results.push({
        level: 'success',
        title: `镜头${shotNum}：画面描述已填写`,
        message: "当前提示词长度" + shot.prompt.length + "",
      })
    }

    // 检查生成模式对应的必填素材
    const mode = shot.mode || 'T2VA'
    const firstFrame = (shot as any).firstFrame
    const lastFrame = (shot as any).lastFrame
    if (mode === 'I2VA' && !firstFrame) {
      results.push({
        level: 'error',
        title: `镜头${shotNum}：I2VA模式缺少首帧`,
        message: '图生视频模式需要上传首帧图片作为视频起始画面',
      })
    }
    if (mode === 'FL2VA' && (!firstFrame || !lastFrame)) {
      results.push({
        level: 'error',
        title: "第" + shotNum + ":FL2VA模式，需要尾帧镜头",
        message: '首尾帧生视频模式需要同时上传首帧和尾帧图片',
      })
    }
    if (mode === 'L2VA' && !lastFrame) {
      results.push({
        level: 'error',
        title: `镜头${shotNum}：L2VA模式缺少尾帧`,
        message: '尾帧视频模式需要上传尾帧图片作为视频',
      })
    }

    // 检查景别与运镜，仅警告不强制
    if (!shot.shotSize || shot.shotSize === '中景') {
      results.push({
        level: 'warning',
        title: `镜头${shotNum}：未指定景别`,
        message: '剧本/角色/分镜',
      })
    }

    // 检查时
    const duration = shot.duration || 5
    if (duration < 3) {
      results.push({
        level: 'warning',
        title: "第" + shotNum + ":ʱ",
        message: `当前时长${duration}秒，建至少5秒以获得更好效果`,
      })
    }
    if (duration > 12) {
      results.push({
        level: 'warning',
        title: "第" + shotNum + ":ʱ",
        message: "当前时长" + duration + "秒，H3模型最长支持10秒",
      })
    }
  })

  // 检查全局设置
  if (!settingsStore.settings.defaultResolution) {
    results.push({
      level: 'warning',
      title: '全局设置：未设置默分辨',
      message: '建议在设置页配置默认分辨率',
    })
  }

  preCheckResults.value = results
  showPreCheck.value = true
}

// 撤销/重做系统（实现在 composables/useShotHistory.ts）
const {
  canUndo,
  canRedo,
  undo,
  redo,
} = useShotHistory<Shot>({
  read: () => shortDramaStore.shots,
  write: (shots) => {
    shortDramaStore.shots.splice(0, shortDramaStore.shots.length, ...shots)
    shortDramaStore.save()
  },
})

// 最近生成历史
const showHistory = ref(false)

// ===== P0：全局种子防漂移 =====
const globalSeed = ref(-1)
const globalSeedEnabled = ref(false)
const seedPanelOpen = ref(false)

async function loadSeed() {
  try {
    const r = await apiFetch(API_BASE + "/seed")
    const d = await r.json()
    if (d.success) {
      globalSeed.value = d.global_seed ?? -1
      globalSeedEnabled.value = !!d.enabled
    }
  } catch (e) { console.warn('load seed failed', e) }
}

async function saveSeed() {
  try {
    const n = Number(globalSeed.value)
    const seedPayload = globalSeedEnabled.value
      ? { seed: Number.isFinite(n) && n >= 0 ? Math.floor(n) : Math.floor(Math.random() * 2147483647) }
      : { seed: null }
    const r = await apiFetch(API_BASE + '/seed', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(seedPayload),
    })
    const d = await r.json().catch(() => null)
    if (!r.ok || !d?.success) {
      toast.show('保存种子失败：' + (d?.detail || d?.error || '未知错误'))
      return
    }
    globalSeed.value = d.global_seed ?? -1
    globalSeedEnabled.value = !!d.enabled
    seedPanelOpen.value = false
    toast.show(globalSeedEnabled.value ? `全局种子已开启：${globalSeed.value}` : '全局种子已关闭，每次随机')
  } catch (e: any) { toast.show('保存种子失败：' + (e?.message || e)) }
}

async function randomizeSeed() {
  try {
    const r = await apiFetch(API_BASE + '/seed/random', { method: 'POST' })
    const d = await r.json().catch(() => null)
    if (!r.ok || !d?.success) {
      toast.show('生成随机种子失败：' + (d?.detail || '未知错误'))
      return
    }
    globalSeed.value = d.global_seed ?? -1
    globalSeedEnabled.value = true
    toast.show('已生成随机种子：' + globalSeed.value)
  } catch (e: any) { toast.show('生成随机种子失败：' + (e?.message || e)) }
}

const showSplitDialog = ref(false)
const splitText = ref('')
const isSplitting = ref(false)

function openSplitDialog() { showSplitDialog.value = true }

async function doSplit() {
  isSplitting.value = true
  try {
    const r = await apiFetch(API_BASE + '/script-splitter', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text: splitText.value, max_shots: 12 })
    })
    const d = await r.json()
    if (!d.success) { toast.show('失败: ' + (d.error || '未知错误')); return }
    for (const s of d.shots) {
      shots.value.push({
        id: 'shot_' + Date.now() + '_' + Math.random().toString(36).slice(2,6),
        index: shots.value.length + 1,
        title: s.title || '镜头 ' + (shots.value.length + 1),
        type: 'normal',
        prompt: s.prompt || '',
        dialogue: s.dialogue || '',
        action: s.action || '',
        scene: s.scene || '',
        characterIds: s.characters || [],
        resolution: '768原生',
        duration: 5,
        steps: 12,
        seed: -1,
        mode: 'T2VA',
        status: 'idle',
        progress: 0,
        shotSize: '', cameraAngle: '', cameraMovement: '',
      } as any)
    }
    showSplitDialog.value = false
    splitText.value = ''
    toast.show('已拆分 ' + d.shots.length + ' 个镜头，请到编辑工作区查看');
  } catch (e: any) { toast.show('失败: ' + e.message) }
  finally { isSplitting.value = false }
}

const showPromptTemplates = ref(false)
const promptTemplates = ref<Record<string,string>>({})

async function loadPromptTemplates() {
  try {
    const r = await apiFetch(API_BASE + '/prompt-templates')
    const d = await r.json().catch(() => null)
    if (r.ok && d?.success && d.templates && typeof d.templates === 'object') {
      promptTemplates.value = { ...d.templates }
    } else {
      toast.show('加载提示词模板失败：' + (d?.detail || d?.error || '未知错误'))
    }
  } catch (e: any) { toast.show('加载提示词模板失败：' + (e?.message || e)) }
}

async function openPromptTemplates() {
  showPromptTemplates.value = true
  await loadPromptTemplates()
}

async function saveTemplate(name: string) {
  try {
    const r = await apiFetch(API_BASE + '/prompt-templates/override', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name, content: promptTemplates.value[name] })
    })
    const d = await r.json().catch(() => null)
    if (!r.ok || !d?.success) {
      toast.show('保存失败：' + (d?.detail || d?.error || '未知模板'))
      return
    }
    toast.show('已保存 ' + name);
  } catch (e: any) { toast.show('失败: ' + e.message) }
}

function exportProject() {
  const data = {
    shots: shots.value,
    characters: assetLibraryStore.characters,
    scenes: assetLibraryStore.scenes,
    props: assetLibraryStore.props,
    exportedAt: new Date().toISOString(),
  }
  const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = '柚绘工程-' + Date.now() + '.json'
  a.click()
  URL.revokeObjectURL(url)
}

const showVersionList = ref(false)

async function saveShotVersion() {
  if (!activeShot.value.outputUrl) return
  try {
    const { API_BASE_URL } = await import('../lib/api-base')
    const shotKey = 'shot_' + (activeShot.value.id || activeShot.value.index || 0)
    await apiFetch(API_BASE_URL + "/shot-versions", {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        shot_key: shotKey,
        url: activeShot.value.outputUrl,
        prompt: activeShot.value.prompt || '',
        seed: activeShot.value.seed  -1
      })
    })
    await loadShotVersions()
  } catch (e: any) { toast.show('失败: ' + e.message) }
}

async function loadShotVersions() {
  if (!activeShot.value) return
  const shotKey = 'shot_' + (activeShot.value.id || activeShot.value.index || 0)
  try {
    const { API_BASE_URL } = await import('../lib/api-base')
    const r = await apiFetch(API_BASE_URL + "/shot-versions/" + shotKey)
    const d = await r.json()
    activeShot.value._versions = d.versions || []
    showVersionList.value = true
  } catch (e: any) { toast.show('失败: ' + e.message) }
}

async function adoptVersion(v: number) {
  const shotKey = 'shot_' + (activeShot.value.id || activeShot.value.index || 0)
  const { API_BASE_URL } = await import('../lib/api-base')
  await apiFetch(API_BASE_URL + "/shot-versions/" + shotKey + "/adopt/" + v, { method: "POST" })
  await loadShotVersions()
}

async function deleteVersion(v: number) {
  const shotKey = 'shot_' + (activeShot.value.id || activeShot.value.index || 0)
  const { API_BASE_URL } = await import('../lib/api-base')
  await apiFetch(API_BASE_URL + "/shot-versions/" + shotKey + "/" + v, { method: "DELETE" })
  await loadShotVersions()
}

async function runVisualReview() {
  if (!activeShot.value.outputUrl) return
  activeShot.value._reviewLoading = true
  try {
    const { API_BASE_URL } = await import('../lib/api-base')
    const r = await apiFetch(API_BASE_URL + "/visual-review", {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ image_url: activeShot.value.outputUrl, prompt: activeShot.value.prompt || '' })
    })
    activeShot.value._reviewResult = await r.json()
  } catch (e: any) { toast.show('提示词优化失败：' + e.message) }
  finally { activeShot.value._reviewLoading = false }
}

function openUrl(u:string){ window.open(resolveMediaUrl(u)) }
function openSeedPanel() {
  seedPanelOpen.value = !seedPanelOpen.value
  if (seedPanelOpen.value) void loadSeed()
}

function highlightMentions(text: string): string {
  const esc = (s: string) => s.replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;')
  return esc(text).replace(/@([\w\u4e00-\u9fff.-]+)/g, '<span class="mention-tag">@$1</span>')
}

loadSeed()
// 生成历史（实现在 composables/useGenerationHistory.ts）
const {
  items: generationHistory,
  trash: historyTrash,
  trashCount: historyTrashCount,
  filter: historyFilter,
  favoriteOnly: historyFavoriteOnly,
  searchQuery: historySearch,
  filtered: filteredHistory,
  filteredTrash: filteredHistoryTrash,
  add: addHistoryItem,
  toggleFavorite: toggleHistoryFavorite,
  remove: moveHistoryToTrash,
  restore: restoreHistoryRaw,
  purge: purgeHistoryRaw,
  clearTrash: clearHistoryTrashRaw,
  clear: clearHistory,
  save: saveHistory,
  load: loadHistory,
} = useGenerationHistory()
const historyTab = ref<'items' | 'trash'>('items')
/** 避免同一任务多次轮询时重复写入失败记录 */
const recordedErrorTaskIds = new Set<string>()

const formatTime = formatRelativeTime

// 链式生成模式
const chainMode = ref(true)
const shotViewMode = ref('list')
const workspaceMode = ref<'script' | 'edit' | 'preview'>('script')

// 从无限画布双击节点返回时，直接定位到对应镜头并切回编辑模式
onMounted(() => {
  const shotId = typeof route.query.shot === 'string' ? route.query.shot : ''
  if (!shotId) return
  const index = shortDramaStore.shots.findIndex((s: any) => s.id === shotId)
  if (index >= 0) {
    shortDramaStore.selectShot(index)
    workspaceMode.value = 'edit'
  }
})

function openCanvas() {
  shortDramaStore.save()
  void router.push({ path: '/canvas' })
}

// 批量选择
const batchMode = ref(false)
const selectedShotIds = ref<string[]>([])

// 右键菜单
const contextMenu = ref({
  show: false,
  x: 0,
  y: 0,
  shotIndex: -1
})

// 点击其他地方关闭右键菜单
if (typeof window !== 'undefined') {
  window.addEventListener('click', () => {
    if (contextMenu.value.show) {
      contextMenu.value.show = false
    }
  })
}

// 默认跟随「设置 → 默认模型」（出厂即 MiniMax H3 本地）；只有设置里没有值时才退回旧的本地缓存
const selectedModelId = ref(
  settingsStore.settings.defaultModel || localStorage.getItem('youhui_model') || 'minimax-h3-local'
)
// 第三方 API Key（仅前端，不写进环境变量；只保留当前会话，避免写入 localStorage 长期留存）
const KLING_KEY_SESSION = 'youhui_kling_api_key_session'
let legacyKlingKey = ''
try {
  legacyKlingKey = localStorage.getItem('kling_api_key') || ''
  if (legacyKlingKey) localStorage.removeItem('kling_api_key')
} catch { /* ignore */ }
const klingApiKey = ref((() => {
  try { return sessionStorage.getItem(KLING_KEY_SESSION) || legacyKlingKey || '' } catch { return legacyKlingKey }
})())
try {
  if (klingApiKey.value) sessionStorage.setItem(KLING_KEY_SESSION, klingApiKey.value)
} catch { /* ignore */ }
watch(klingApiKey, (v) => {
  try {
    if (v) sessionStorage.setItem(KLING_KEY_SESSION, v)
    else sessionStorage.removeItem(KLING_KEY_SESSION)
  } catch { /* ignore */ }
})
// 同步到全局 settings，顶部胶囊显示当前模型
watch(selectedModelId, (v) => {
  try { localStorage.setItem('youhui_model', v) } catch {}
  try { settingsStore.settings.defaultModel = v } catch {}
})
const selectedModel = ref<any>(null)

// 动参
// 批量操作
function toggleBatchMode() {
  batchMode.value = !batchMode.value
  if (!batchMode.value) {
    selectedShotIds.value = []
  }
}

function toggleShotSelection(shotId: string) {
  const index = selectedShotIds.value.indexOf(shotId)
  if (index > -1) {
    selectedShotIds.value.splice(index, 1)
  } else {
    selectedShotIds.value.push(shotId)
  }
}

function clearSelection() {
  selectedShotIds.value = []
}

async function batchGenerate() {
  if (selectedShotIds.value.length === 0) {
    toast.show('请先选择要生成的镜头')
    return
  }
  // 串行生成，避免并发写错误镜头
  for (const shotId of selectedShotIds.value) {
    const shotIndex = shots.value.findIndex((s: Shot) => s.id === shotId)
    if (shotIndex > -1) {
      selectShot(shotIndex)
      await generateShot()
    }
  }
  batchMode.value = false
  selectedShotIds.value = []
}

function batchDuplicate() {
  const indices = selectedShotIds.value
    .map(id => shots.value.findIndex((s: Shot) => s.id === id))
    .filter(i => i > -1)
    .sort((a, b) => b - a) // 从后往前插，避免下标漂移
  if (indices.length === 0) return
  indices.forEach(index => shortDramaStore.duplicateShot(index))
  selectedShotIds.value = []
  batchMode.value = false
  toast.success(`已复制 ${indices.length} 个镜头`)
}

function batchExport() {
  const picked = shots.value.filter((s: Shot) => selectedShotIds.value.includes(s.id))
  if (picked.length === 0) {
    toast.show('请先选择要导出的镜头')
    return
  }
  const payload = picked.map((s: any) => ({
    title: s.title,
    prompt: s.prompt,
    dialogue: s.dialogue,
    duration: s.duration,
    shotSize: s.shotSize,
    cameraAngle: s.cameraAngle,
    outputUrl: s.outputUrl,
    outputPath: s.outputPath,
  }))
  const blob = new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json' })
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = `分镜-${picked.length}镜-${new Date().toISOString().slice(0, 10)}.json`
  document.body.appendChild(link)
  link.click()
  document.body.removeChild(link)
  URL.revokeObjectURL(url)
  toast.success(`已导出 ${picked.length} 个镜头`)
}

function batchDelete() {
  if (selectedShotIds.value.length === 0) return
  if (confirm(`确认删除选中的 ${selectedShotIds.value.length} 个镜头？`)) {
    // 从后往前删，避免索引变化
    const indicesToDelete = selectedShotIds.value
      .map(id => shots.value.findIndex((s: Shot) => s.id === id))
      .filter(i => i > -1)
      .sort((a, b) => b - a)
    indicesToDelete.forEach(index => shortDramaStore.removeShot(index))
    selectedShotIds.value = []
    batchMode.value = false
  }
}

// 网格视图和时间轴视图的 shot 数据同步
const shotsForGrid = computed(() => {
  return shots.value.map((shot: any, index: number) => ({
    ...shot,
    index,
    outputUrl: shot.outputUrl || shot.outputPath
  }))
})

const shotsForTimeline = computed(() => {
  return shots.value.map((shot: any, index: number) => ({
    ...shot,
    index,
    outputUrl: shot.outputUrl || shot.outputPath
  }))
})

function handleGridSelect(shot: any) {
  if (batchMode.value) {
    toggleShotSelection(shot.id)
  } else {
    selectShot(shot.index)
  }
}

function handleTimelineSelect(shot: any) {
  selectShot(shot.index)
}

async function retryShot(shot: any) {
  const index = shots.value.findIndex((s: Shot) => s.id === shot.id)
  if (index < 0) return
  selectShot(index)
  await generateShot()
}

// ===== 剧本优先：剧本 → 智能拆镜 → 镜头列表 =====
const isSplittingScript = ref(false)

/** 剧本正文，直接读写项目，跟着项目一起持久化 */
const scriptText = computed({
  get: () => shortDramaStore.project.script || '',
  set: (v: string) => {
    shortDramaStore.project.script = v
    shortDramaStore.save()
  },
})

/** 剧本模式右侧用的镜头预览 */
const scriptShots = computed(() =>
  shots.value.map((shot: any, index: number) => ({ ...shot, index }))
)

/** 从剧本里认出的人名：@名字 + 「名字：台词」两种写法 */
const detectedCharacters = computed(() => detectNames(scriptText.value))

/** 把拆镜结果落到镜头列表：能对上素材库角色的自动绑 characterIds */
function applyParsedShots(parsed: ParsedShot[]) {
  const byName = new Map<string, any>()
  for (const c of assetLibraryStore.characters as any[]) {
    if (c?.name) byName.set(String(c.name).trim(), c)
  }
  const now = Date.now()
  shortDramaStore.project.shots = parsed.map((s, idx) => {
    const name = cleanCharacterName(s.character || '')
    const matched = name ? byName.get(name) : undefined
    return {
      id: `shot_${now}_${idx}`,
      index: idx + 1,
      title: name ? `${name}的镜头` : `镜头 ${idx + 1}`,
      prompt: s.description || s.dialogue || '',
      dialogue: s.dialogue || '',
      action: s.description || '',
      scene: s.scene || '',
      shotSize: s.camera || '中景',
      cameraAngle: '',
      cameraMovement: '',
      duration: Math.max(2, Math.min(15, Math.round(s.duration || 5))),
      mode: 'T2VA',
      resolution: '768原生',
      steps: 12,
      seed: -1,
      status: 'idle',
      progress: 0,
      characterIds: matched ? [matched.id] : [],
      characterVoice: matched ? voiceIdForCharacter(matched as any) : '',
      refAudios: [],
      ambientSound: '',
      sfx: '',
      foley: '',
      transitionSound: '',
      bgm: '',
    }
  }) as any
  // 场景一致性：把剧本里出现过的场景补进素材库，锁一致性时才能按名字找到场景卡
  const sceneNames = Array.from(new Set(parsed.map((s) => (s.scene || '').trim()).filter(Boolean)))
  for (const name of sceneNames) {
    const exists = assetLibraryStore.scenes.find((s: any) => s.name === name)
    if (!exists) {
      assetLibraryStore.addScene({
        name,
        description: '',
        referenceImages: [],
        tags: ['auto-extracted'],
      })
    }
  }
  shortDramaStore.activeShotIndex = 0
  shortDramaStore.save()
}

/**
 * 拆完镜把剧本里的 @引用 搬进镜头：
 * @角色 → characterIds，@场景 → scene 名，@音色 → characterVoice。
 * 没写引用就保持原样（交给名字/台词兜底）。
 */
/** 音画一体开关：开了就跳过 TTS，让 H3 视频自带声音 */
function toggleNativeAudio(shot: any) {
  shot.useNativeAudio = !shot.useNativeAudio
  if (shot.useNativeAudio) {
    shot.voiceStatus = 'idle'
    toast.show('这一镜改用 H3 原生声，配音会跳过它')
  } else {
    toast.show('已改回 TTS 配音')
  }
  shortDramaStore.save()
}

function applyScriptRefs() {
  const lines = toLines(scriptText.value)
  if (!lines.length) return
  let filled = 0
  for (const shot of shots.value) {
    const idx = pickLineForShot(shot as any, lines)
    if (idx < 0) continue
    const line = lines[idx].text
    const charIds = charIdsInLine(line)
    if (charIds.length) {
      shot.characterIds = charIds
      filled++
    }
    const sceneId = sceneIdInLine(line)
    if (sceneId) {
      const sc = assetLibraryStore.scenes.find((s: any) => s.id === sceneId)
      if (sc) {
        shot.scene = sc.name
        shot.sceneId = sc.id
      }
    }
    const refVoice = voiceIdInLine(line)
    if (refVoice) {
      const v = assetLibraryStore.voices.find((x: any) => x.id === refVoice)
      shot.characterVoice = v?.voiceId || refVoice
    }
    const propIds = propIdsInLine(line)
    if (propIds.length) {
      const alive = new Set((assetLibraryStore.props || []).map((p: any) => p.id))
      shot.propIds = propIds.filter((id) => alive.has(id))
      if (shot.propIds.length) filled++
    }
  }
  if (filled) toast.show(`已按 @引用 绑定 ${filled} 个镜头的素材`)
}

async function autoSplitScript() {
  const text = scriptText.value.trim()
  const plain = toPlainText(text)
  if (plain.length < 10) {
    toast.show('剧本太短，先写点内容再拆镜')
    return
  }
  if (isSplittingScript.value) return
  isSplittingScript.value = true
  try {
    const res = await apiFetch('/advanced/script/parse', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        // 引用标记对拆镜是噪音，先还原成 @林晚 再送
        script_text: plain,
        format: 'auto',
        auto_split: true,
        min_shot_duration: 3,
        max_shot_duration: 15,
      }),
    })
    const body = await res.json().catch(() => null)
    const scenes = body?.data?.scenes
    let parsed: ParsedShot[] = []
    if (Array.isArray(scenes)) parsed = normalizeParsedScenes(scenes)
    if (parsed.length === 0) parsed = localSplit(plain)
    if (parsed.length === 0) {
      toast.show('没拆出镜头，检查一下剧本格式')
      return
    }
    applyParsedShots(parsed)
    applyScriptRefs()
    toast.show(`已拆成 ${parsed.length} 个镜头`)
  } catch (e) {
    const parsed = localSplit(plain)
    if (parsed.length) {
      applyParsedShots(parsed)
      applyScriptRefs()
      toast.show(`后端没连上，按行本地拆成 ${parsed.length} 个镜头`)
    } else {
      toast.show('拆镜失败，检查后端是否启动')
    }
  } finally {
    isSplittingScript.value = false
  }
}

function handleScriptNew() {
  if (scriptText.value.trim() && !window.confirm('新建会清空当前剧本，确定？')) return
  scriptText.value = ''
  toast.show('已新建空白剧本')
}

function handleScriptImport(text: string) {
  scriptText.value = text
  toast.show(`已导入 ${text.length} 字`)
}

function handleScriptExport() {
  const blob = new Blob([scriptText.value], { type: 'text/plain;charset=utf-8' })
  const a = document.createElement('a')
  a.href = URL.createObjectURL(blob)
  a.download = `${shortDramaStore.project.title || '剧本'}.txt`
  a.click()
  URL.revokeObjectURL(a.href)
}

// ===== 声音一致性：角色锁定音色 → 台词批量配音 =====
const {
  isDubbing,
  dubProgress,
  voiceNames,
  loadVoiceNames,
  playAudio,
  dubOneShot,
  dubAllShots,
  findShotById,
  auditionShot,
  redubShot,
} = useShotVoices({
  shots,
  projectId: () => shortDramaStore.project.id,
  characters: () => assetLibraryStore.characters as any[],
  save: () => shortDramaStore.save(),
  notify: (message: string) => toast.show(message),
})


// ===== 角色 / 场景一致性：锁进每个镜头 =====
const { isLockingConsistency, lastLockResult, lockConsistency } = useShotConsistency({
  shots,
  characters: () => assetLibraryStore.characters as any[],
  scenes: () => assetLibraryStore.scenes as any[],
  save: () => shortDramaStore.save(),
  notify: (message: string) => toast.show(message),
})

// ===== 参考图 / 首帧 / 尾帧上传：压缩与回写都在 useShotUploads 里 =====
const { handleImageUpload, removeRefImage } = useShotUploads({
  activeShot: activeShot as any,
  activeShotIndex,
  updateShot: (index: number, patch: Record<string, unknown>) =>
    shortDramaStore.updateShot(index, patch as any),
  save: () => shortDramaStore.save(),
  notify: (message: string) => toast.show(message),
  error: (title: string, detail?: string) => toast.error(title, detail),
})

const shotsForPreview = computed(() => {
  return shots.value.map((shot: any, index: number) => ({
    ...shot,
    index,
    outputUrl: shot.outputUrl || shot.outputPath
  }))
})

function handleScriptSelect(shot: any) {
  selectShot(shot.index)
  workspaceMode.value = 'edit'
}

function handlePreviewSelect(shot: any) {
  selectShot(shot.index)
}

function toggleChainMode() {
  chainMode.value = !chainMode.value
  if (chainMode.value) {
    toast.show('已切到链式生成：后续镜头用上一镜尾帧做首帧，推荐 I2VA 模式');
  }
}

// 链式生成：自动把第 2 镜及以后的模式改为 I2VA
function prepareChainGeneration() {
  if (!chainMode.value) return

  for (let i = 1; i < shots.value.length; i++) {
    const shot = shots.value[i]
    if (shot.mode !== 'I2VA') {
      ;(shot as any).mode = 'I2VA'
    }
  }
}

// 视频合成
const completedShots = computed(() => shots.value.filter(s => s.status === 'success' && (s.outputUrl || s.outputPath)))
const isComposing = ref(false)
const frameRelayEnabled = ref(false)
const currentStyle = ref('anime_90s')
const availableStyles = ref<any[]>([])

async function composeVideo() {
  if (completedShots.value.length < 2) {
    toast.show('至少需要两个完成的镜头才能合成');
    return
  }

  if (!confirm("确认要合成 " + completedShots.value.length + " 个镜头\n\n合成后会生成一个完整视频")) {
    return
  }

  isComposing.value = true
  try {
    // 与“合成成片”用同一套镜头→路径映射（兼容 outputUrl / resultUrl / 本地绝对路径）
    const videoPaths = collectComposeShots(completedShots.value)
      .map(shot => shot.video_path)
      .filter(Boolean)

    const response = await apiFetch(API_BASE_URL + "/video-compose/compose", {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        video_paths: videoPaths,
        output_path: '',
        transition: 'none',
        add_subtitles: false,
      }),
    })

    const result = await response.json()
    if (!response.ok) {
      toast.show(`视频合成失败：${result.detail || result.message || '未知错误'}`)
      return
    }
    if (result.success) {
      toast.show(`视频合成成功！\n\n输出路径：${result.data.output_path || ''}`)
      // 添加到生成历
      addHistoryItem({
        type: 'short',
        title: `合成视频（${completedShots.value.length}个镜头）`,
        prompt: `${completedShots.value.length} 个镜头合成`,
        outputUrl: result.data.url || result.data.output_url || result.data.output_path || '',
        outputPath: result.data.output_path || '',
        status: 'success',
        projectId: shortDramaStore.project?.id || creativeStore.currentProjectId || '',
        episode: shortDramaStore.currentEpisode,
      })
    } else {
      toast.show(`视频合成失败：${result.message || '未知错误'}`)
    }
  } catch (error) {
    console.error('视频合成失败:', error)
    toast.show('视频合成失败: ' + (error as Error).message);
  } finally {
    isComposing.value = false
  }
}

// 错误详情 + 一键成片
const showError = ref(false)
const errorInfo = ref({
  title: '',
  message: '',
  details: '',
  suggestions: [] as string[],
})

function showErrorDetail(error: any) {
  const errorMsg = typeof error === 'string' ? error : (error.message || error.toString() || '未知错误')

  // 根据错类型给出建
  const suggestions: string[] = []
  let title = '生成失败'

  if (errorMsg.includes('CUDA out of memory') || errorMsg.includes('显存')) {
    title = '显存不足'
    suggestions.push('降低分辨率（如从1080P降到720P')
    suggestions.push('减少采样步数（0步降步）')
    suggestions.push('关闭其他占用显存的程')
    suggestions.push('使用分块解码模式')
  } else if (errorMsg.includes('模型') && errorMsg.includes('不存')) {
    title = '模型文件缺失'
    suggestions.push('检查模型文件是否放在正确目录')
    suggestions.push('在设置页查看模型检测结果')
    suggestions.push('重新下载缺失的模型文')
  } else if (errorMsg.includes('连接') || errorMsg.includes('timeout') || errorMsg.includes('超时')) {
    title = '连接超时'
    suggestions.push('检查 ComfyUI 服务是否正常运行')
    suggestions.push('检查网络连接')
    suggestions.push('增加超时时间')
  } else if (errorMsg.includes('API Key') || errorMsg.includes('密钥')) {
    title = 'API密钥错'
    suggestions.push('检查 API Key 是否正确')
    suggestions.push('检查接口地址是否正确')
    suggestions.push('检查 API 额度是否充足')
  } else {
    suggestions.push('检查画面描述是否包含违规内容')
    suggestions.push('尝试降低分辨率或采样步数')
    suggestions.push('重新生成丢')
    suggestions.push('查看 ComfyUI 控制台获取更详细的错误信息')
  }

  errorInfo.value = {
    title,
    message: errorMsg,
    details: error.stack || JSON.stringify(error, null, 2) || '',
    suggestions,
  }
  showError.value = true
}

function retryCurrentShot() {
  showError.value = false
  if (activeShot.value) {
    generateShot()
  }
}

// 首帧/尾帧/参图化上
function triggerUpload(type: string) {
  const input = document.getElementById(type + "Input") as HTMLInputElement
  if (input) {
    input.click()
  }
}

// 静帧面板里的「上传图片当静帧」：这个 input 一直存在，不受生成模式影响
function uploadStillFromFile() {
  const input = document.getElementById('stillUploadInput') as HTMLInputElement | null
  if (input) input.click()
}

// 快捷键
function handleKeydown(e: KeyboardEvent) {
  // Ctrl+N: 新建镜头
  if (e.ctrlKey && e.key === 'n') {
    e.preventDefault()
    addShot()
  }
  // Ctrl+S: 保存
  if (e.ctrlKey && e.key === 's') {
    e.preventDefault()
    saveToStorage()
  }
  // Delete: 删除选中镜头
  if (e.key === 'Delete' && activeShotIndex.value > -1) {
    e.preventDefault()
    if (confirm('确定删除当前镜头吗？')) {
      removeShot(activeShotIndex.value)
    }
  }
  // Ctrl+Z: 撤销
  if (e.ctrlKey && e.key === 'z') {
    e.preventDefault()
    // console.log('撤销')
  }
  // Ctrl+Y: 重做
  if (e.ctrlKey && e.key === 'y') {
    e.preventDefault()
    // console.log('重做')
  }
}

// 保存到本地存储（Pinia store 会自动持久化，这里做兼容）
function saveToStorage() {
  // Pinia store 已经配置了持久化，这里不需要额外操作
  // 如果需要手动触发保存，可调用 store 的 persist 方法
  try {
    // 保存生成历史
    saveHistory()
  } catch (e) {
    // console.log('保存失败:', e)
  }
}

// 自动保存
let autoSaveTimer: ReturnType<typeof setInterval> | null = null
function startAutoSave() {
  if (autoSaveTimer) clearInterval(autoSaveTimer)
  autoSaveTimer = setInterval(() => {
    saveToStorage()
  }, 30000)
}

function stopAutoSave() {
  if (autoSaveTimer) {
    clearInterval(autoSaveTimer)
    autoSaveTimer = null
  }
}

// 页面加载时恢复进行中的任
async function handleRemoteProject(ev: Event) {
  const detail = (ev as CustomEvent)?.detail
  if (!detail?.projectId) return
  let follow = true
  try { follow = localStorage.getItem('youhui_follow_mobile') !== '0' } catch { /* ignore */ }
  if (!follow) return
  if (detail.action === 'deleted') {
    if (creativeStore.currentProjectId === detail.projectId) {
      await creativeStore.loadProjects().catch(() => {})
    }
    return
  }
  if (!['saved', 'version_restored', 'created'].includes(String(detail.action || ''))) return
  if (creativeStore.currentProjectId !== detail.projectId) {
    void handleSelectProject(detail.projectId).catch(() => {})
  } else if (detail.project) {
    hydrateProject(detail.project)
  }
}

onMounted(async () => {
  window.addEventListener('youhui:project-changed', handleRemoteProject)
  // 加载生成历史
  loadHistory()
  // 音色中文名（配音卡片上显示）
  void loadVoiceNames()
  // 画风下拉（角色一致性工具条）
  void loadStyleOptions()
  // 防抖
  window.addEventListener('keydown', handleKeydown)
  // 防抖自动保存
  startAutoSave()

  try {
    const recovered = await generationService.recoverRunningTasks()
    if (recovered > 0) {
      // console.log("[ShortDrama] 已恢复" + recovered + " 个")
    }
  } catch (error) {
    console.error('[ShortDrama] 恢任务失败:', error)
  }

  // 加载结构化工作流（用于档位择
  await loadStructuredWorkflows()
})

// 监听generationService任务状变化，同到镜头（替代重的setInterval
watch(
  () => generationService.tasksRef.value,
  (tasks) => {
    tasks.forEach((task, taskId) => {
      // 找到对应的镜
      const shotIndex = shots.value.findIndex(s => s.taskId === taskId)
      if (shotIndex === -1) return

      // 任务进入运行期时允许下一次失败重新记录
      if (task.status === 'waiting' || task.status === 'generating') {
        recordedErrorTaskIds.delete(taskId)
      }

      // 更新镜头状和进度
      const currentShot = shots.value[shotIndex]
      if (currentShot.status !== task.status || currentShot.progress !== task.progress) {
        shortDramaStore.updateShot(shotIndex, {
          status: task.status,
          progress: task.progress,
        })
      }

      // 任务完成（只在第一次变成 success 时处理，否则每轮轮询都会重复写历史/提尾帧）
      if (task.status === 'success' && task.result && currentShot.status !== 'success') {
        // 先拍快照，再把镜头状态写成 success
        const snapshot = buildShotSnapshot(currentShot, task)
        const elapsedMs = task.createdAt ? Math.max(0, Date.now() - task.createdAt) : undefined
        shortDramaStore.updateShot(shotIndex, {
          outputUrl: task.result?.url || '',
          outputPath: task.result?.local_path || '',
          resultUrl: task.result.url,
        })
        // 自动添加到生成历史（含完整参数快照，支持复用/换种子重跑）
        addHistoryItem({
          type: 'short',
          title: currentShot.title || `镜头 ${shotIndex + 1}`,
          prompt: currentShot.prompt || '',
          outputUrl: task.result?.url || '',
          outputPath: task.result?.local_path || '',
          status: 'success',
          modelId: task.modelId,
          seed: (task.params as any)?.seed ?? snapshot.seed,
          resolution: (task.params as any)?.resolution || currentShot.resolution,
          durationSec: Number((task.params as any)?.duration || currentShot.duration) || undefined,
          elapsedMs,
          shotId: currentShot.id,
          projectId: shortDramaStore.project?.id || creativeStore.currentProjectId || '',
          episode: currentShot.episode || shortDramaStore.currentEpisode,
          shotSnapshot: snapshot,
          params: { ...(task.params as any) },
        })
        // 帧中继：自动提取尾帧供下一镜使用
        if (frameRelayEnabled.value && task.result.local_path) {
          const videoPath = task.result.local_path
          const shotId = currentShot.id || ('shot_' + shotIndex)
          scriptIntel.captureEndFrame(shotId, videoPath).then(data => {
            if (data.success) {
              console.log('[帧中继] 尾帧提取成功:', (data.data as any)?.frame_path)
            }
          }).catch(e => console.warn('[帧中继] 尾帧提取失败:', e))
        }
        isGenerating.value = false
        generatingMessage.value = ''
      }

      // 任务失败
      if (task.status === 'error') {
        const errText = task.error || task.message || '生成失败'
        if (currentShot.status !== 'error' || currentShot.error !== errText) {
          shortDramaStore.updateShot(shotIndex, {
            status: 'error',
            error: errText,
          })
        }
        // 每次失败只记录一次，并保存当时的参数快照，方便调整后重跑
        if (!recordedErrorTaskIds.has(taskId)) {
          recordedErrorTaskIds.add(taskId)
          const snapshot = buildShotSnapshot(currentShot, task)
          addHistoryItem({
            type: 'short',
            title: currentShot.title || `镜头 ${shotIndex + 1}`,
            prompt: currentShot.prompt || '',
            outputUrl: '',
            outputPath: '',
            status: 'error',
            error: errText,
            modelId: task.modelId,
            seed: (task.params as any)?.seed ?? snapshot.seed,
            resolution: (task.params as any)?.resolution || currentShot.resolution,
            durationSec: Number((task.params as any)?.duration || currentShot.duration) || undefined,
            elapsedMs: task.createdAt ? Math.max(0, Date.now() - task.createdAt) : undefined,
            shotId: currentShot.id,
            projectId: shortDramaStore.project?.id || creativeStore.currentProjectId || '',
            episode: currentShot.episode || shortDramaStore.currentEpisode,
            shotSnapshot: snapshot,
            params: { ...(task.params as any) },
          })
        }
        isGenerating.value = false
        generatingMessage.value = ''
        showErrorDetail(errText)
      }

      // 任务取消
      if (task.status === 'cancelled') {
        isGenerating.value = false
        generatingMessage.value = ''
      }
    })
  },
  { deep: true }
)

/**
 * 加载结构化工作流
 */
async function loadStructuredWorkflows() {
  try {
    const response = await apiFetch(API_BASE_URL + "/workflows/structured")
    const data = await response.json()
    if (data.success) {
      structuredWorkflows.value = data.data
      // console.log('[ShortDrama] 结构化工作流加载成功:', data.data.total_workflows, '个工作流')
    }
  } catch (error) {
    console.error('[ShortDrama] 加载结构化工作流失败:', error)
  }
}

/**
 * 获取当前模式对应的工作流档位信息
 */
function getCurrentModeQualities() {
  if (!structuredWorkflows.value || !activeShot.value) return null

  const modeKey = (activeShot.value.mode || 't2v').toLowerCase()
  const model = structuredWorkflows.value.models?.['minimax-h3']

  if (!model) return null
  // 分镜里可能是 t2v / reference 等本地工作流没有登记的模式，缺档位就回退默认步数，别让整页崩掉
  const mode = model.modes?.[modeKey]
  if (!mode) return null
  return mode.qualities || null
}

/**
 * 判断档位是否可用
 */
function isQualityAvailable(qualityId: string): boolean {
  const qualities = getCurrentModeQualities()
  if (!qualities) return true // 后端不可用时所有档位可直接用默认步数
  return qualities[qualityId]?.available !== false
}

/**
 * 获取档位
 */
function getQualitySteps(qualityId: string): number {
  const qualities = getCurrentModeQualities()
  if (!qualities) {
    const defaultSteps: Record<string, number> = { fast: 8, standard: 12, high_quality: 20 }
    return defaultSteps[qualityId] || 12
  }
  return qualities[qualityId]?.steps || 12
}

/**
 * 选择档位
 */
function selectQuality(qualityId: string) {
  if (!isQualityAvailable(qualityId)) {
    return // 不可用的档位不响
  }
  selectedQuality.value = qualityId
  // 自动检查依赖
  checkDependencies()
}

/** 模板依赖检查用的 mode：跟 model_tiers.json 的目录一致 */
function templateModeFor(modelId: string) {
  if (!modelId) return 't2v'
  if (modelId.startsWith('minimax-h3')) return 't2va'
  if (/^(qwen-image|flux|sd)/.test(modelId)) return 't2i'
  return 't2v'
}

// 自动检查缺什么模型/插件
async function checkDependencies() {
  try {
    const resp = await apiFetch(`${API_BASE_URL}/api/template-check/check`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        model: selectedModelId.value,
        mode: templateModeFor(selectedModelId.value),
        tier: selectedQuality.value,
      }),
    })
    dependencyResult.value = await resp.json()
  } catch (e) {
    console.error('检查依赖失败', e)
  }
}

function getIcon(name: string, size: number = 20, color: string = 'currentColor') {
  return getIconSvg(name, size, color)
}

function getStatusText(status: GenerationStatus): string {
  const map: Record<GenerationStatus, string> = {
    idle: '就绪',
    waiting: '等待',
    generating: '生成',
    success: '完成',
    error: '失败',
    cancelled: '已取',
  }
  return map[status] || status
}

function addShot() {
  shortDramaStore.addShot()
}

function removeShot(index: number) {
  if (confirm('确定要删除这个镜头吗？')) {
    shortDramaStore.removeShot(index)
  }
}

function duplicateShot(index: number) {
  shortDramaStore.duplicateShot(index)
}

function selectShot(index: number) {
  shortDramaStore.selectShot(index)
}

/** 桌面端：给当前镜头绑定 / 取消道具 */
function toggleActiveShotProp(id: string) {
  const current = (activeShot.value as any)?.propIds || []
  const next = current.includes(id) ? current.filter((x: string) => x !== id) : [...current, id]
  shortDramaStore.updateActiveShot({ propIds: next } as any)
  shortDramaStore.save()
}

/** 桌面端：内联新建道具，避免依赖 Tauri WebView 不支持的原生 prompt */
const showNewPropInput = ref(false)
const newPropName = ref('')
const newPropInputRef = ref<HTMLInputElement | null>(null)

async function openNewPropInput() {
  showNewPropInput.value = !showNewPropInput.value
  if (showNewPropInput.value) {
    newPropName.value = ''
    await nextTick()
    newPropInputRef.value?.focus()
  }
}

function cancelNewPropInput() {
  showNewPropInput.value = false
  newPropName.value = ''
}

function confirmAddActiveShotProp() {
  const name = newPropName.value.trim()
  if (!name) return
  const existing = (assetLibraryStore.props || []).find((p: any) => String(p.name || '').trim() === name)
  const target = existing || assetLibraryStore.addProp({ name })
  const current = (activeShot.value as any)?.propIds || []
  if (!current.includes(target.id)) {
    shortDramaStore.updateActiveShot({ propIds: [...current, target.id] } as any)
    shortDramaStore.save()
  }
  cancelNewPropInput()
  toast.show(existing ? `已绑定已有道具「${target.name}」` : `已新建并绑定道具「${target.name}」`)
}

/**
 * 模型切换处理
 */
function handleModelChange(model: any) {
  selectedModel.value = model
}

/**
 * 单镜 / 整集生成：具体流程在 useShotGeneration 里，这里只接页面状态
 */
const {
  isGenerating,
  generatingMessage,
  generateShot: runGenerateShot,
  generateAll: runGenerateAll,
} = useShotGeneration({
  shots,
  activeShot,
  activeShotIndex,
  getCharacter: (id: string) => assetLibraryStore.getCharacter(id),
  getScene: (id: string) => assetLibraryStore.getScene(id),
  getProp: (id: string) => assetLibraryStore.getProp(id),
  settings: () => settingsStore.settings,
  selectedModelId: () => selectedModelId.value,
  klingApiKey: () => klingApiKey.value,
  frameRelayEnabled: () => frameRelayEnabled.value,
  requireStill: () => true,
  getStoryMemory: () => shortDramaStore.storyMemoryBefore(shortDramaStore.currentEpisode),
  updateShot: (index: number, patch: Record<string, unknown>) => shortDramaStore.updateShot(index, patch as any),
})

/* ========== 本地生成前预检 ========== */

const showPreflight = ref(false)
const preflightData = ref<any>(null)
let preflightContinue: (() => Promise<any> | any) | null = null

function isLocalModel(modelId: string) {
  const hit = settingsStore.models.find((m: any) => m.id === modelId)
  if (hit) return hit.type === 'local'
  return Boolean(modelId) && !modelId.toLowerCase().includes('cloud')
}

async function runWithPreflight(
  modelId: string,
  resolution: string,
  duration: number | undefined,
  action: () => Promise<any> | any,
) {
  if (!isLocalModel(modelId)) return action()
  try {
    const res = await getGenerationPreflight({
      modelId,
      resolution: resolution || '480p',
      duration: Number(duration) || 5,
    })
    if (res && res.ready === false && (res.blockers?.length || 0) > 0) {
      preflightData.value = res
      preflightContinue = action
      showPreflight.value = true
      return
    }
  } catch {
    // 预检接口失败不阻断正常生成
  }
  return action()
}

function cancelPreflight() {
  showPreflight.value = false
  preflightContinue = null
}

function goDiagnosticsFromPreflight() {
  showPreflight.value = false
  preflightContinue = null
  router.push({ path: '/settings', query: { section: 'diagnostics' } })
}

async function tryPreflightAnyway() {
  const action = preflightContinue
  showPreflight.value = false
  preflightContinue = null
  if (action) await action()
}

/** 单镜生成（包一层本地预检） */
async function generateShot() {
  const shot = activeShot.value as Shot | null
  return runWithPreflight(
    selectedModelId.value,
    shot?.resolution || '480p',
    shot?.duration,
    () => runGenerateShot(),
  )
}

/** 整集生成：先按链式模式准备好后续镜头，再交给生成器 */
async function generateAll(skipConfirm = false) {
  prepareChainGeneration()
  // 链式生成靠「上一镜尾帧做首帧」，帧中继没开的话链就断了
  if (chainMode.value && !frameRelayEnabled.value) {
    frameRelayEnabled.value = true
  }
  const shot = activeShot.value as Shot | null
  return runWithPreflight(
    selectedModelId.value,
    shot?.resolution || '480p',
    shot?.duration,
    () => runGenerateAll(skipConfirm),
  )
}

/* ========== 生成记录：快照、复用、重跑、回收站 ========== */

function historyStatusLabel(status?: string) {
  if (status === 'error') return '失败'
  if (status === 'cancelled') return '已取消'
  return '成功'
}

function historyTypeLabel(type: string) {
  if (type === 'short') return '短剧'
  if (type === 'comic') return '漫剧'
  if (type === 'video') return '视频'
  return '镜头'
}

function buildShotSnapshot(shot: Shot | null, task?: any): GenerationShotSnapshot {
  if (!shot) return {}
  const params = task?.params || {}
  return {
    shotId: shot.id,
    prompt: shot.prompt || '',
    negativePrompt: shot.negativePrompt || '',
    resolution: shot.resolution || '',
    duration: shot.duration,
    steps: shot.steps,
    seed: typeof params.seed === 'number' ? params.seed : shot.seed,
    mode: shot.mode,
    modelId: task?.modelId || (shot as any).modelId || selectedModelId.value || '',
    characterIds: [...(shot.characterIds || [])],
    propIds: [...(shot.propIds || [])],
    scene: shot.scene || '',
    sceneId: shot.sceneId || '',
    consistencyPrompt: shot.consistencyPrompt || '',
    firstFrame: shot.firstFrame || '',
    lastFrame: shot.lastFrame || '',
    refImages: [...(shot.refImages || [])],
  }
}

function applyHistorySnapshot(item: any): number | null {
  const snap = item?.shotSnapshot as GenerationShotSnapshot | undefined
  if (!snap) {
    toast.show('这条记录没有参数快照，无法复用')
    return null
  }
  const targetId = item.shotId || snap.shotId
  const idx = shots.value.findIndex((s: any) => s.id === targetId)
  if (idx < 0) {
    toast.show('原镜头已不存在（可能切换了项目），无法复用参数')
    return null
  }
  const modelId = snap.modelId || item.modelId
  if (modelId && settingsStore.models.some((m: any) => m.id === modelId)) {
    selectedModelId.value = modelId
  }
  shortDramaStore.updateShot(idx, {
    prompt: snap.prompt || item.prompt || '',
    negativePrompt: snap.negativePrompt || '',
    resolution: snap.resolution || '480p',
    duration: snap.duration || 5,
    steps: snap.steps || 1,
    seed: typeof snap.seed === 'number' ? snap.seed : -1,
    mode: snap.mode || 'T2VA',
    characterIds: snap.characterIds || [],
    propIds: snap.propIds || [],
    scene: snap.scene || '',
    sceneId: snap.sceneId || '',
    consistencyPrompt: snap.consistencyPrompt || '',
    firstFrame: snap.firstFrame || '',
    lastFrame: snap.lastFrame || '',
    refImages: snap.refImages || [],
    status: 'idle',
    progress: 0,
    error: '',
  } as any)
  selectShot(idx)
  return idx
}

function reuseHistoryItem(item: any) {
  const idx = applyHistorySnapshot(item)
  if (idx === null) return
  showHistory.value = false
  toast.show('已把参数填回镜头，可调整后生成')
}

async function rerunHistoryItem(item: any, changeSeed = true) {
  const idx = applyHistorySnapshot(item)
  if (idx === null) return
  if (changeSeed) {
    const newSeed = Math.floor(Math.random() * 2147483000) + 1
    shortDramaStore.updateShot(idx, { seed: newSeed } as any)
  }
  showHistory.value = false
  await nextTick()
  await generateShot()
}

function removeHistoryItem(item: any) {
  if (moveHistoryToTrash(item.id)) {
    toast.show('已移入回收站，可在「回收站」恢复')
  }
}

function restoreHistoryItem(id: string) {
  if (restoreHistoryRaw(id)) toast.show('已恢复到生成记录')
}

function purgeHistoryItem(id: string) {
  if (!window.confirm('永久删除后无法恢复，确定删除吗？')) return
  purgeHistoryRaw(id)
}

function clearAllHistoryTrash() {
  if (!historyTrashCount.value) return
  if (!window.confirm('确定清空回收站吗？清空后无法恢复。')) return
  clearHistoryTrashRaw()
}

/* ========== 先静帧、后开拍 ========== */

const stillLoading = ref(false)

const stillPreviewUrl = computed(() => {
  const shot = activeShot.value as Shot | null
  if (!shot) return ''
  return resolveMediaUrl(shot.stillUrl || shot.firstFrame || '')
})

/** 这一镜的角色锚点图（最多 3 张），给静帧当参考 */
function stillReferenceImages(shot: Shot): string[] {
  const ids = shot.characterIds || []
  const refs: string[] = []
  for (const id of ids) {
    const c: any = assetLibraryStore.getCharacter(id)
    if (!c) continue
    for (const img of c.referenceImages || []) {
      if (img && !refs.includes(img)) refs.push(img)
      if (refs.length >= 3) return refs
    }
  }
  return refs
}

// 角色没有五视图/参考图时，静帧和视频里的人物一定会变脸，先提醒一次
const warnedNoSheetShots = new Set<number>()
function warnMissingCharacterSheet(shot: Shot) {
  const ids = shot.characterIds || []
  if (!ids.length || stillReferenceImages(shot).length > 0) return
  const key = shot.index ?? -1
  if (warnedNoSheetShots.has(key)) return
  warnedNoSheetShots.add(key)
  toast.notify('这一镜的角色还没有五视图，出图会换脸：先到「角色」里生成五视图再出静帧更稳')
}

async function makeStill() {
  const shot = activeShot.value as Shot | null
  if (!shot) return
  const prompt = (shot.consistencyPrompt || shot.prompt || '').trim()
  if (prompt.length < 4) {
    toast.show('先写这一镜的画面描述，再出静帧')
    return
  }
  stillLoading.value = true
  warnMissingCharacterSheet(shot)
  try {
    const res = await apiFetch(API_BASE_URL + '/still', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        prompt,
        ratio: (shot.resolution || '9:16').includes('9:16') ? '9:16' : '16:9',
        size: '2K',
        name: shot.title || `shot${(activeShotIndex.value ?? 0) + 1}`,
        images: stillReferenceImages(shot),
      }),
    })
    const data = await res.json().catch(() => null)
    if (!res.ok || !data?.success) {
      toast.show(data?.detail || '静帧生成失败，稍后再试')
      return
    }
    const localUrl = resolveMediaUrl(data.url)
    shortDramaStore.updateShot(activeShotIndex.value, {
      stillUrl: localUrl,
      stillRemoteUrl: data.remote_url || '',
      stillConfirmed: false,
      firstFrame: localUrl,
    } as any)
    toast.show('静帧出来了：满意就点「确认这帧」')
  } catch (e) {
    toast.show('静帧生成失败: ' + (e instanceof Error ? e.message : String(e)))
  } finally {
    stillLoading.value = false
  }
}

function confirmStill() {
  const shot = activeShot.value as Shot | null
  if (!shot || !stillPreviewUrl.value) return
  shortDramaStore.updateShot(activeShotIndex.value, {
    stillConfirmed: true,
    firstFrame: stillPreviewUrl.value,
  } as any)
  toast.show('这帧已确认，可以开拍了')
}

function goToAssets() {
  router.push('/assets')
}

/**
 * 预览
 */
function mediaSrc(item: any): string {
  const url = item?.outputUrl || item?.resultUrl
  if (url) return resolveMediaUrl(url)
  return resolveMediaUrl(item?.outputPath || item?.video_path || '')
}

function previewVideo(shot: any) {
  const url = shot.outputUrl || shot.resultUrl
  if (!url) {
    toast.show('这镜还没有生成视频')
    return
  }
  // 后端给的是 /generate/file?... 相对地址，开发态（Vite 端口）必须补成绝对地址
  previewUrl.value = resolveMediaUrl(url)
  previewTitle.value = shot.title || ("第 " + (shot.index + 1))
  showPreview.value = true
}

/**
 * 关闭预
 */
function closePreview() {
  showPreview.value = false
  previewUrl.value = ''
  previewTitle.value = ''
}

// 页面卸载时清
onUnmounted(() => {
  window.removeEventListener('keydown', handleKeydown)
  window.removeEventListener('youhui:project-changed', handleRemoteProject)
  stopAutoSave()
})
</script>

<style scoped src="../styles/short-drama.css"></style>
