<template>
  <section id="preprocess" class="prep-section">

    <!-- ── Section header ─────────────────────────────────────────── -->
    <h2 class="section-title">EEG 数据预处理</h2>
    <p class="section-desc">上传 EEG 文件后执行预处理，为模型预测提供标准化输入</p>
    <div class="section-action-row">
      <button
        class="btn-preprocess-hero"
        v-if="store.files.length > 0 && hasPending"
        @click="runAllPreprocess"
        :disabled="busyAll"
      >
        {{ busyAll ? '批量处理中...' : '一键预处理' }}
      </button>
      <button
        class="btn-hero-disabled"
        v-else-if="store.files.length === 0"
        disabled
      >
        一键预处理
      </button>
    </div>

    <!-- 主折叠面板 - 与 PredictSection 统一结构 -->
    <div class="accordion-panel">
      <div class="accordion-header" @click="toggleMainPanel">
        <span class="acc-title">预处理结果</span>
        <span class="acc-toggle">{{ mainPanelOpen ? '▼' : '▶' }}</span>
      </div>
      <div class="accordion-body" v-show="mainPanelOpen">

        <!-- File switcher: 5 per row -->
        <div class="file-switcher" v-if="store.files.length > 0">
          <button
            v-for="f in store.files"
            :key="f.id"
            :class="['sw-tab', store.activeFileId === f.id ? 'active' : '']"
            @click="store.setActiveFile(f.id)"
          >
            <span class="sw-name">{{ f.customName }}</span>
            <span class="sw-badge" :class="getBadgeClass(f)">
              {{ getBadgeText(f) }}
            </span>
          </button>
        </div>

        <!-- 当前文件状态行 - 与 PredictSection 一致 -->
        <div class="section-sub-header" v-if="store.activeFile">
          当前: <strong>{{ store.activeFile.customName }}</strong>
          &nbsp;|&nbsp;
          <span style="color: var(--c-success)" v-if="store.activeFile.preprocessDone">已预处理</span>
          <span style="color: var(--c-warning)" v-else>待预处理</span>
          <span v-if="store.activeFile.preprocessDone && store.activeFile.rawData" style="color: var(--c-success);">
            &nbsp;|&nbsp;数据已加载
          </span>
        </div>

        <!-- 错误信息 -->
        <div v-if="errMsg" class="err-msg">❌ {{ errMsg }}</div>

        <!-- 预处理详情内容 - 直接展示，无额外折叠面板 -->
        <template v-if="activeFile && activeFile.preprocessDone">
          <!-- 视图切换 tabs -->
          <div class="view-tabs">
            <button :class="['tab-btn', curView === 'post' ? 'active' : '']" @click="switchTo('post')">
              预处理后信号
            </button>
            <button :class="['tab-btn', curView === 'compare' ? 'active' : '']" @click="switchTo('compare')">
              预处理前后对比
            </button>
          </div>

          <!-- 预处理后信号视图 -->
          <div v-show="curView === 'post'" class="card chart-card">
            <h3 class="card-title">预处理后 EEG 信号 (256Hz, Z-score 标准化)</h3>
            <p class="chart-explain">
              下方波形展示经过带通滤波(0.5-50Hz)、陷波滤波(50Hz)、重采样至256Hz、
              Z-score标准化后的 EEG 信号，用于输入模型进行癫痫检测。
            </p>
            <div ref="postEl" class="chart-box"></div>
          </div>

          <!-- 对比视图 -->
          <div v-show="curView === 'compare'" class="compare-grid">
            <div class="card chart-card">
              <h3 class="card-title">原始信号 (仅重采样)</h3>
              <div ref="rawEl" class="chart-box"></div>
            </div>
            <div class="card chart-card">
              <h3 class="card-title">预处理后 (滤波 + 标准化)</h3>
              <div ref="filtEl" class="chart-box"></div>
            </div>
          </div>

          <!-- 处理步骤 chips - 规范等宽 Grid 布局 -->
          <div class="step-chips-grid" v-if="(activeFile.steps || []).length > 0">
            <div class="step-chip" v-for="(s, idx) in activeFile.steps" :key="idx">
              <span class="chip-check">✓</span>
              <span class="chip-name">{{ s.name }}</span>
              <span class="chip-time">({{ s.time }})</span>
            </div>
          </div>

          <!-- 统计信息卡片 - 等宽布局 -->
          <div class="mini-stats-grid" v-if="(activeFile.miniStats || []).length > 0">
            <div class="mini-stat-card" v-for="(m, idx) in activeFile.miniStats" :key="idx">
              <div class="mini-stat-label">{{ m.lab }}</div>
              <div class="mini-stat-value">{{ m.val }}</div>
            </div>
          </div>
        </template>

        <!-- 空状态提示 -->
        <div class="card" v-if="store.files.length > 0 && (!activeFile || !activeFile.preprocessDone)">
          <div class="empty-state">
            <div class="empty-icon">⚙️</div>
            <div class="empty-title">暂无预处理结果</div>
            <div class="empty-hint">
              <template v-if="store.activeFile">
                点击上方<strong>一键预处理</strong>按钮处理当前文件
              </template>
              <template v-else>
                请先在上传区<strong>上传 EEG 文件</strong>
              </template>
            </div>
          </div>
        </div>

      </div>
    </div>
  </section>
</template>

<script setup>
import { ref, computed, nextTick, onUnmounted, watch } from 'vue'
import * as echarts from 'echarts'
import axios from 'axios'
import { useEegStore } from '../stores/eegStore'

const store = useEegStore()

// 响应式状态
const errMsg = ref('')
const curView = ref('post')
const busyAll = ref(false)
const mainPanelOpen = ref(true)      // 主面板折叠状态

// DOM 引用
const postEl = ref(null)
const rawEl = ref(null)
const filtEl = ref(null)

// ECharts 实例
let chartPost = null
let chartRaw = null
let chartFilt = null

// 图表样式配置
const tooltipStyle = {
  backgroundColor: '#ffffff',
  borderColor: '#e2e8f0',
  textStyle: { color: '#1a2332', fontSize: 12 }
}
const axisStyle = {
  axisLine: { lineStyle: { color: '#e2e8f0' } },
  axisLabel: { color: '#4a5568', fontSize: 11 },
  splitLine: { lineStyle: { color: '#f1f5f9' } }
}

// ── computed ────────────────────────────────────────────────────────────────
const activeFile = computed(() => {
  return store.files.find(f => f.id === store.activeFileId) || null
})

const hasPending = computed(() => {
  return store.files.some(f => f.status === 'idle' || f.status === '')
})

// 辅助方法：获取文件徽章样式
function getBadgeClass(file) {
  if (file.preprocessDone) return 'badge-success'
  if (file.status === 'preprocessing') return 'badge-pending'
  return 'badge-pending'
}

function getBadgeText(file) {
  if (file.preprocessDone) return '已预处理'
  if (file.status === 'preprocessing') return '处理中'
  return '待处理'
}

// ── 面板折叠切换 ──────────────────────────────────────────────────────────
function toggleMainPanel() {
  mainPanelOpen.value = !mainPanelOpen.value
}

function switchTo(view) {
  curView.value = view
  nextTick(() => {
    if (view === 'post') {
      drawPost()
      chartPost?.resize()
    } else {
      drawRaw()
      drawFilt()
      chartRaw?.resize()
      chartFilt?.resize()
    }
  })
}

// ── 批量预处理 ────────────────────────────────────────────────────────────
async function runAllPreprocess() {
  busyAll.value = true
  const pending = store.files.filter(f => f.status === 'idle' || f.status === '')

  for (let i = 0; i < pending.length; i++) {
    const f = pending[i]
    await runPreprocess(f.id)
    // 等待一小段时间避免请求过于密集
    await new Promise(resolve => setTimeout(resolve, 300))
  }
  busyAll.value = false
}

// 单个文件预处理（完整流程）
async function runPreprocess(id) {
  const f = store.files.find(x => x.id === id)
  if (!f) return

  store.setFileStatus(id, 'preprocessing')
  store.setFileError(id, '')
  errMsg.value = ''

  try {
    // 1. 上传文件
    const fd = new FormData()
    fd.append('file', f.rawFile)
    const uploadRes = await axios.post('/api/upload_eeg', fd)
    const serverFid = uploadRes.data.file_id
    store.setServerFid(id, serverFid)

    // 2. 执行预处理
    const prepRes = await axios.post('/api/preprocess', { file_id: serverFid })
    const prepData = prepRes.data
    if (prepData.error) {
      throw new Error(prepData.error)
    }

    // 存储预处理基本信息
    store.setPreprocessDone(
      id,
      prepData.info,
      prepData.steps,
      prepData.num_segments,
      prepData.segment_shape
    )

    // 3. 获取预处理前后的波形数据（用于图表显示）
    try {
      const compareRes = await axios.post('/api/compare_signals', { file_id: serverFid })
      const compareData = compareRes.data
      
      if (compareData) {
        // 通过 store 方法更新，确保 Vue 响应式系统能追踪变化
        store.setSignalData(id, compareData.raw || null, compareData.processed || null)
        
        // 同时存储统计信息（如果后端返回）
        if (compareData.stats) {
          const targetFile = store.files.find(x => x.id === id)
          if (targetFile) targetFile.miniStats = compareData.stats
        }
      }
    } catch (compareErr) {
      console.warn('获取对比波形数据失败:', compareErr)
      // 不影响主流程，只是波形无法显示
    }

    // 确保状态更新
    store.setFileStatus(id, 'preprocess_done')

    // 如果当前激活的文件是刚处理的，刷新图表
    if (store.activeFileId === id) {
      await nextTick()
      drawAll()
    }

  } catch (error) {
    const msg = error.response?.data?.error || error.message || '预处理失败'
    store.setFileError(id, msg)
    store.setFileStatus(id, 'idle')
    if (store.activeFileId === id) {
      errMsg.value = msg
    }
  }
}

// ── 图表渲染函数 ──────────────────────────────────────────────────────────
function safeInit(el) {
  if (!el) return null
  if (!el.clientWidth || !el.clientHeight) return null
  const exist = echarts.getInstanceByDom(el)
  if (exist) {
    exist.clear()
    return exist
  }
  return echarts.init(el)
}

function buildSeries(src, colorArr, smooth = true) {
  if (!src || !src.time || !Array.isArray(src.time)) return null
  
  const series = []
  let idx = 0
  const keys = Object.keys(src).filter(k => k !== 'time')
  // 按通道号排序
  keys.sort((a, b) => {
    const na = parseInt(a.replace('ch', '')) || 0
    const nb = parseInt(b.replace('ch', '')) || 0
    return na - nb
  })

  for (const key of keys) {
    if (Array.isArray(src[key]) && src[key].length > 0) {
      series.push({
        type: 'line',
        name: key,
        data: src[key],
        smooth: smooth,
        showSymbol: false,
        lineStyle: { width: 1.2, color: colorArr[idx % colorArr.length] },
        itemStyle: { color: colorArr[idx % colorArr.length] }
      })
      idx++
    }
  }
  return series.length > 0 ? series : null
}

function drawPost() {
  if (!postEl.value) return
  chartPost = safeInit(postEl.value)
  if (!chartPost) return

  const af = activeFile.value
  if (!af?.procData) {
    chartPost.setOption({
      title: { text: '暂无预处理数据', left: 'center', top: 'center', textStyle: { color: '#94a3b8', fontSize: 14 } }
    })
    return
  }

  const series = buildSeries(af.procData, ['#2563eb', '#7c3aed', '#16a34a', '#d97706', '#0ea5e9', '#ec4899'], true)
  if (!series) {
    chartPost.setOption({
      title: { text: '波形数据格式错误', left: 'center', top: 'center', textStyle: { color: '#dc2626', fontSize: 14 } }
    })
    return
  }

  chartPost.setOption({
    backgroundColor: 'transparent',
    tooltip: Object.assign({}, tooltipStyle, { trigger: 'axis' }),
    legend: {
      data: series.map(s => s.name),
      textStyle: { color: '#4a5568', fontSize: 11 },
      type: 'scroll',
      pageTextStyle: { color: '#4a5568' },
      bottom: 0
    },
    grid: { left: 54, right: 18, top: 40, bottom: series.length > 8 ? 60 : 36 },
    xAxis: Object.assign({
      type: 'category',
      data: af.procData.time,
      name: 'Time (s)',
      nameTextStyle: { color: '#4a5568', fontSize: 11 }
    }, axisStyle),
    yAxis: Object.assign({ type: 'value', name: '标准化值' }, axisStyle),
    series: series
  })
}

function drawRaw() {
  if (!rawEl.value) return
  chartRaw = safeInit(rawEl.value)
  if (!chartRaw) return

  const af = activeFile.value
  if (!af?.rawData) {
    chartRaw.setOption({
      title: { text: '暂无原始数据', left: 'center', top: 'center', textStyle: { color: '#94a3b8', fontSize: 14 } }
    })
    return
  }

  const series = buildSeries(af.rawData, ['#dc2626', '#ef4444', '#f97316', '#f59e0b'], false)
  if (!series) {
    chartRaw.setOption({
      title: { text: '波形数据格式错误', left: 'center', top: 'center', textStyle: { color: '#dc2626', fontSize: 14 } }
    })
    return
  }

  chartRaw.setOption({
    backgroundColor: 'transparent',
    tooltip: Object.assign({}, tooltipStyle, { trigger: 'axis' }),
    legend: {
      data: series.map(s => s.name),
      textStyle: { color: '#4a5568', fontSize: 11 },
      type: 'scroll',
      pageTextStyle: { color: '#4a5568' },
      bottom: 0
    },
    grid: { left: 54, right: 18, top: 40, bottom: series.length > 8 ? 60 : 36 },
    xAxis: Object.assign({
      type: 'category',
      data: af.rawData.time,
      name: 'Time (s)',
      nameTextStyle: { color: '#4a5568', fontSize: 11 }
    }, axisStyle),
    yAxis: Object.assign({ type: 'value', name: 'μV' }, axisStyle),
    series: series
  })
}

function drawFilt() {
  if (!filtEl.value) return
  chartFilt = safeInit(filtEl.value)
  if (!chartFilt) return

  const af = activeFile.value
  if (!af?.procData) {
    chartFilt.setOption({
      title: { text: '暂无预处理数据', left: 'center', top: 'center', textStyle: { color: '#94a3b8', fontSize: 14 } }
    })
    return
  }

  const series = buildSeries(af.procData, ['#16a34a', '#2563eb', '#7c3aed', '#d97706', '#0ea5e9'], true)
  if (!series) {
    chartFilt.setOption({
      title: { text: '波形数据格式错误', left: 'center', top: 'center', textStyle: { color: '#dc2626', fontSize: 14 } }
    })
    return
  }

  chartFilt.setOption({
    backgroundColor: 'transparent',
    tooltip: Object.assign({}, tooltipStyle, { trigger: 'axis' }),
    legend: {
      data: series.map(s => s.name),
      textStyle: { color: '#4a5568', fontSize: 11 },
      type: 'scroll',
      pageTextStyle: { color: '#4a5568' },
      bottom: 0
    },
    grid: { left: 54, right: 18, top: 40, bottom: series.length > 8 ? 60 : 36 },
    xAxis: Object.assign({
      type: 'category',
      data: af.procData.time,
      name: 'Time (s)',
      nameTextStyle: { color: '#4a5568', fontSize: 11 }
    }, axisStyle),
    yAxis: Object.assign({ type: 'value', name: '标准化值' }, axisStyle),
    series: series
  })
}

function drawAll() {
  drawPost()
  drawRaw()
  drawFilt()
}

function disposeCharts() {
  if (chartPost) { chartPost.dispose(); chartPost = null }
  if (chartRaw) { chartRaw.dispose(); chartRaw = null }
  if (chartFilt) { chartFilt.dispose(); chartFilt = null }
}

function onResize() {
  chartPost?.resize()
  chartRaw?.resize()
  chartFilt?.resize()
}

// ── 监听数据变化，自动刷新图表 ───────────────────────────────────────────
watch(
  () => store.activeFileId,
  async () => {
    await nextTick()
    drawAll()
  }
)

// 监听 activeFile 的 rawData/procData 变化
watch(
  () => activeFile.value?.rawData,
  async () => {
    if (activeFile.value?.rawData && curView.value === 'compare') {
      await nextTick()
      drawRaw()
    }
  }
)

watch(
  () => activeFile.value?.procData,
  async () => {
    if (activeFile.value?.procData) {
      await nextTick()
      if (curView.value === 'post') drawPost()
      if (curView.value === 'compare') drawFilt()
    }
  }
)

// 监听预处理状态变化，当新文件完成预处理时刷新图表
watch(
  () => activeFile.value?.preprocessDone,
  async (done) => {
    if (done) {
      await nextTick()
      drawAll()
    }
  }
)

// 窗口缩放适配
window.addEventListener('resize', onResize)

onUnmounted(() => {
  window.removeEventListener('resize', onResize)
  disposeCharts()
})
</script>

<style scoped>
/* 所有样式保持不变（与之前一致） */
.prep-section {
  padding: 70px clamp(16px, 5vw, 56px) 50px;
  max-width: 1200px;
  margin: 0 auto;
}

.section-title {
  font-family: var(--f-display);
  font-size: clamp(1.4rem, 2.8vw, 2rem);
  font-weight: 700;
  text-align: center;
  margin-bottom: 8px;
  color: var(--txt);
}

.section-desc {
  text-align: center;
  color: var(--txt-dim);
  font-size: .95rem;
  margin-bottom: 16px;
}

.section-action-row {
  display: flex;
  justify-content: center;
  margin-bottom: 28px;
}

.section-sub-header {
  text-align: center;
  color: var(--txt-dim);
  font-size: .9rem;
  margin: 8px 0 16px;
}

/* 主折叠面板 */
.accordion-panel {
  background: var(--bg-card);
  border: 1px solid var(--border);
  border-radius: var(--radius-lg);
  overflow: hidden;
  box-shadow: var(--shadow-sm);
}

.accordion-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 14px 20px;
  cursor: pointer;
  background: var(--bg-card);
  border-bottom: 1px solid var(--border);
  transition: background .15s;
}

.accordion-header:hover {
  background: var(--bg-section-alt);
}

.acc-title {
  font-family: var(--f-display);
  font-size: 1rem;
  font-weight: 700;
  color: var(--c-primary);
}

.acc-toggle {
  font-size: .8rem;
  color: var(--txt-dim);
}

.accordion-body {
  padding: 16px 18px;
}

/* File switcher */
.file-switcher {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  justify-content: center;
  margin-bottom: 16px;
}

.sw-tab {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 7px 16px;
  border-radius: var(--radius-md);
  font-size: .82rem;
  font-weight: 600;
  cursor: pointer;
  border: 2px solid var(--border);
  background: var(--bg-card);
  color: var(--txt-secondary);
  transition: var(--transition);
  min-width: 120px;
  justify-content: center;
}

.sw-tab:hover {
  border-color: var(--c-purple);
  color: var(--c-purple);
}

.sw-tab.active {
  border-color: var(--c-purple);
  background: var(--c-purple-bg);
  color: var(--c-purple);
}

.sw-name {
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  max-width: 80px;
}

.sw-badge {
  font-size: .6rem;
  padding: 1px 5px;
  border-radius: 8px;
  font-weight: 700;
  flex-shrink: 0;
}

.badge-success {
  background: var(--c-success-bg);
  color: var(--c-success);
}

.badge-danger {
  background: var(--c-danger-bg);
  color: var(--c-danger);
}

.badge-pending {
  background: var(--bg-section-alt);
  color: var(--txt-dim);
  border: 1px solid var(--border);
}

/* 按钮样式 */
.btn-preprocess-hero {
  background: linear-gradient(135deg, #16a34a 0%, #059669 100%);
  color: #fff;
  border: none;
  padding: 12px 36px;
  border-radius: var(--radius-md);
  font-family: var(--f-body);
  font-size: 1rem;
  font-weight: 700;
  cursor: pointer;
  transition: var(--transition);
  box-shadow: 0 4px 14px rgba(22, 163, 74, .25);
}

.btn-preprocess-hero:hover:not(:disabled) {
  transform: scale(1.05);
  box-shadow: 0 6px 20px rgba(22, 163, 74, .32);
}

.btn-preprocess-hero:disabled {
  opacity: .4;
  cursor: not-allowed;
}

.btn-hero-disabled {
  background: #94a3b8;
  color: #fff;
  border: none;
  padding: 12px 36px;
  border-radius: var(--radius-md);
  font-family: var(--f-body);
  font-size: 1rem;
  font-weight: 700;
  cursor: not-allowed;
  opacity: .6;
  box-shadow: none;
}

/* 卡片样式 */
.card-title {
  font-family: var(--f-display);
  font-size: 1rem;
  color: var(--c-primary);
  margin-bottom: 14px;
  font-weight: 700;
}

.card {
  background: var(--bg-card);
  border: 1px solid var(--border);
  border-radius: var(--radius-lg);
  padding: 24px 22px;
  box-shadow: var(--shadow-sm);
}

.chart-card {
  margin-top: 18px;
}

.chart-box {
  width: 100%;
  height: 300px;
}

.chart-explain {
  color: var(--txt-dim);
  font-size: .88rem;
  line-height: 1.6;
  margin-bottom: 14px;
  padding: 10px 14px;
  background: var(--bg-section-alt);
  border-radius: var(--radius-sm);
  border-left: 3px solid var(--c-primary);
}

.err-msg {
  text-align: center;
  margin-bottom: 14px;
  color: var(--c-danger);
  font-size: .92rem;
  font-weight: 500;
}

/* 步骤 chips - 自动换行 Grid */
.step-chips-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(200px, 1fr));
  gap: 10px;
  margin: 20px 0 16px;
}

.step-chip {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 14px;
  border-radius: var(--radius-sm);
  background: var(--c-success-bg);
  border: 1px solid #bbf7d0;
  font-size: .85rem;
  color: var(--c-success);
  font-weight: 500;
}

.chip-check {
  font-weight: 700;
  font-size: 1rem;
}

.chip-name {
  flex: 1;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.chip-time {
  color: var(--txt-dim);
  font-size: .75rem;
  flex-shrink: 0;
}

/* 视图切换 tabs */
.view-tabs {
  display: flex;
  justify-content: center;
  gap: 12px;
  margin: 0 0 20px;
  flex-wrap: wrap;
}

.tab-btn {
  padding: 10px 24px;
  border-radius: var(--radius-md);
  font-family: var(--f-body);
  font-size: .95rem;
  font-weight: 600;
  cursor: pointer;
  border: 2px solid var(--border);
  background: var(--bg-card);
  color: var(--txt-secondary);
  transition: var(--transition);
}

.tab-btn:hover {
  transform: scale(1.04);
  border-color: var(--c-primary);
}

.tab-btn.active {
  background: var(--c-primary-light);
  border-color: var(--c-primary);
  color: var(--c-primary);
}

/* 对比视图网格 */
.compare-grid {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 18px;
}

/* 统计信息卡片 - 等宽居中 Grid */
.mini-stats-grid {
  display: grid;
  grid-template-columns: repeat(5, 1fr);
  gap: 14px;
  margin-top: 16px;
}

.mini-stat-card {
  background: var(--bg-card);
  border: 1px solid var(--border);
  border-radius: var(--radius-md);
  padding: 16px;
  text-align: center;
  box-shadow: var(--shadow-sm);
  transition: var(--transition);
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
}

.mini-stat-card:hover {
  border-color: var(--c-primary);
  box-shadow: var(--shadow-md);
  transform: translateY(-3px);
}

.mini-stat-label {
  font-size: .8rem;
  color: var(--txt-dim);
  margin-bottom: 4px;
}

.mini-stat-value {
  font-family: var(--f-mono);
  font-size: .95rem;
  color: var(--c-primary);
  font-weight: 600;
}

/* 空状态 */
.empty-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  padding: 48px 24px;
  gap: 12px;
}

.empty-icon {
  font-size: 3rem;
  opacity: .4;
}

.empty-title {
  font-family: var(--f-display);
  font-size: 1.2rem;
  font-weight: 700;
  color: var(--txt-dim);
}

.empty-hint {
  font-size: .9rem;
  color: var(--txt-dim);
  text-align: center;
}

/* 响应式 */
@media (max-width: 900px) {
  .compare-grid {
    grid-template-columns: 1fr;
  }
  .mini-stats-grid {
    grid-template-columns: repeat(3, 1fr);
  }
}

@media (max-width: 560px) {
  .mini-stats-grid {
    grid-template-columns: repeat(2, 1fr);
  }
  .step-chips-grid {
    grid-template-columns: 1fr;
  }
  .sw-tab {
    min-width: 100px;
  }
}
</style>