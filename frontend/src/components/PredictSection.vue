<template>
  <section id="predict" class="pred-section">

    <!-- ── Section header ─────────────────────────────────────────── -->
    <h2 class="section-title">癫痫预测分析</h2>
    <p class="section-desc">基于预处理后的 EEG 信号进行癫痫发作预测</p>
    <div class="section-action-row">
      <button
        class="btn-predict-hero"
        v-if="hasPreprocessed"
        @click="runAllPredict"
        :disabled="busyPredictAll"
      >
        {{ busyPredictAll ? '批量预测中...' : '一键模型预测' }}
      </button>
      <button
        class="btn-predict-hero btn-predict-hero-disabled"
        v-else
        disabled
      >
        一键模型预测
      </button>
    </div>

    <!-- File switcher: 5 per row, all files -->
    <div class="accordion-panel">
      <div class="accordion-header" @click="toggleMainPanel">
        <span class="acc-title">预测结果</span>
        <span class="acc-toggle">{{ mainPanelOpen ? '▼' : '▶' }}</span>
      </div>
      <div class="accordion-body" v-show="mainPanelOpen">

        <!-- File switcher -->
        <div class="file-switcher" v-if="store.files.length > 0">
          <button
            v-for="f in store.files"
            :key="f.id"
            :class="['sw-tab', store.activeFileId === f.id ? 'active' : '']"
            @click="store.setActiveFile(f.id)"
          >
            <span class="sw-name">{{ f.customName }}</span>
            <span class="sw-badge" :class="f.result && f.result.is_seizure ? 'badge-danger' : (f.result ? 'badge-success' : 'badge-pending')">
              {{ f.result ? (f.result.is_seizure ? '发作' : '正常') : (f.preprocessDone ? '待预测' : '未处理') }}
            </span>
          </button>
        </div>

        <!-- Current file status line -->
        <div class="section-sub-header" v-if="store.activeFile">
          当前: <strong>{{ store.activeFile.customName }}</strong>
          &nbsp;|&nbsp;
          <span style="color: var(--c-success)" v-if="store.activeFile.preprocessDone">已预处理</span>
          <span style="color: var(--c-warning)" v-else>待预处理</span>
          <span v-if="store.activeFile.result" :style="{ color: store.activeFile.result.is_seizure ? 'var(--c-danger)' : 'var(--c-success)', fontWeight: 700 }">
            &nbsp;|&nbsp;{{ store.activeFile.result.is_seizure ? '发作' : '正常' }}
          </span>
        </div>

        <!-- Results for active file -->
        <template v-if="activePred">
          <div class="summary-row">
            <div class="summary-card" :class="activePred.is_seizure ? 'card-danger' : 'card-success'">
              <div class="summary-icon">{{ activePred.is_seizure ? '⚠' : '✓' }}</div>
              <div class="summary-status">{{ activePred.is_seizure ? '检测到癫痫发作' : '未检测到异常' }}</div>
              <div class="summary-sub">
                分类结果: <strong>{{ activePred.is_seizure ? '癫痫发作 (Seizure)' : '正常 (Normal)' }}</strong>
              </div>
            </div>

            <div class="summary-card">
              <div class="summary-label">分段分类统计</div>
              <div class="seg-stats">
                <div class="seg-stat-item">
                  <span class="seg-stat-dot" style="background:#dc2626;"></span>
                  <span>发作分段: <strong>{{ seizureSegCount }}</strong></span>
                </div>
                <div class="seg-stat-item">
                  <span class="seg-stat-dot" style="background:#16a34a;"></span>
                  <span>正常分段: <strong>{{ normalSegCount }}</strong></span>
                </div>
                <div class="seg-stat-item">
                  <span class="seg-stat-dot" style="background:#94a3b8;"></span>
                  <span>总分段数: <strong>{{ segProbs.length }}</strong></span>
                </div>
              </div>
              <div class="seg-bar-wrap">
                <div class="seg-bar-danger" :style="{ width: seizureSegPct + '%' }"></div>
              </div>
              <div class="summary-sub" style="margin-top:6px;">
                发作占比: {{ seizureSegPct.toFixed(1) }}%
              </div>
            </div>
          </div>

          <!-- 3D Brain Viewer -->
          <div class="card chart-card">
            <h3 class="card-title">3D 大脑模型 — 因果图与导联特征可视化</h3>
            <p class="chart-explain">
              半透明球体表示头颅，23 个节点对应国际 10-20 系统电极位置。
              <strong style="color:#f59e0b;">金色节点</strong> 为实际观测的单导联 (ch1)，其余节点为模型推断出的虚拟导联。
              <strong>操作:</strong>拖拽旋转 · 滚轮缩放 · 悬浮查看详情。
            </p>
            <BrainViewer3D
              :causal-adj="causalAdj"
              :node-features="nodeFeatures"
              :seizure-prob="activePred.is_seizure ? 1 : 0"
              :observed-ch="0"
            />
          </div>

          <!-- EEG Waveform -->
          <div class="card chart-card">
            <h3 class="card-title">EEG 信号波形</h3>
            <p class="chart-explain">下方展示的是经预处理后的 EEG 信号波形。</p>
            <div ref="eegRef" class="chart-box-large"></div>
          </div>

          <!-- Segment classification -->
          <div class="card chart-card">
            <h3 class="card-title">分段分类结果</h3>
            <p class="chart-explain">
              每个分段 (2秒窗口) 的二分类结果。
              <span style="color:#dc2626;font-weight:600;">红色 = Seizure (发作)</span> ·
              <span style="color:#16a34a;font-weight:600;">绿色 = Normal (正常)</span>
            </p>
            <div ref="segRef" class="chart-box-large"></div>
          </div>

          <!-- Download -->
          <div class="download-section">
            <h3 class="card-title" style="text-align:center;">&#128229; 下载预测结果</h3>
            <p class="section-desc" style="margin-bottom:16px;">
              将分类结果、分段标签、因果图、信号数据整合导出为 JSON 文件
            </p>
            <div class="btn-center">
              <button class="btn-download" @click="downloadResult">&#128229; 下载完整结果 (.json)</button>
            </div>
          </div>
        </template>

        <!-- Empty state -->
        <div class="card" v-if="!activePred && store.files.length > 0">
          <div class="empty-state">
            <div class="empty-icon">&#128269;</div>
            <div class="empty-title">暂无预测结果</div>
            <div class="empty-hint">
              <template v-if="store.activeFile && store.activeFile.preprocessDone">
                点击上方<strong>一键模型预测</strong>按钮运行分析
              </template>
              <template v-else-if="store.activeFile">
                当前文件尚未完成预处理，请先执行<strong>预处理</strong>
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
import BrainViewer3D from './BrainViewer3D.vue'

var store = useEegStore()

var eegRef = ref(null)
var segRef = ref(null)
var allCharts = []
var mainPanelOpen = ref(true)
var busyPredictAll = ref(false)

function toggleMainPanel() { mainPanelOpen.value = !mainPanelOpen.value }

var hasPreprocessed = computed(function () {
  return store.files.some(function (f) {
    return f.preprocessDone && f.status !== 'done' && f.status !== 'predicting'
  })
})

function runAllPredict() {
  busyPredictAll.value = true
  var pending = store.files.filter(function (f) {
    return f.preprocessDone && f.status !== 'done' && f.status !== 'predicting'
  })

  function runNext(idx) {
    if (idx >= pending.length) { busyPredictAll.value = false; return }
    var f = pending[idx]
    runPredict(f.id)

    var poll = setInterval(function () {
      var cur = store.files.find(function (x) { return x.id === f.id })
      if (!cur) { clearInterval(poll); runNext(idx + 1); return }
      if (cur.status === 'done') { clearInterval(poll); runNext(idx + 1); return }
      if (cur.status === 'idle' && cur.error) { clearInterval(poll); runNext(idx + 1); return }
    }, 600)
  }

  runNext(0)
}

function runPredict(id) {
  var f = store.files.find(function (x) { return x.id === id })
  if (!f || !f.preprocessDone) return
  store.setFileStatus(id, 'predicting')
  store.setFileError(id, '')
  var fid = f._serverFid
  if (!fid) { store.setFileError(id, '未找到服务器文件ID'); store.setFileStatus(id, 'preprocess_done'); return }
  axios.post('/api/predict', { file_id: fid }).then(function (r) {
    var d = r.data
    if (!d.success) { store.setFileError(id, d.error || '预测失败'); store.setFileStatus(id, 'preprocess_done'); return }
    var pred = d.prediction
    store.setPredictResult(id, pred, d.eeg_waveform || null,
      (d.causal_graph || {}).adj || [],
      (d.causal_graph || {}).node_features || [],
      pred.segments || [])
  }).catch(function (e) {
    var msg = e.response && e.response.data && e.response.data.error ? e.response.data.error : (e.message || '预测请求失败')
    store.setFileError(id, msg)
    store.setFileStatus(id, 'preprocess_done')
  })
}

var tooltipStyle = {
  backgroundColor: '#ffffff',
  borderColor: '#e2e8f0',
  textStyle: { color: '#1a2332', fontSize: 12 }
}
var axisStyle = {
  axisLine: { lineStyle: { color: '#e2e8f0' } },
  axisLabel: { color: '#4a5568', fontSize: 11 },
  splitLine: { lineStyle: { color: '#f1f5f9' } }
}

// ── computed ────────────────────────────────────────────────────────────────
var activePred = computed(function () {
  var af = store.files.find(function (f) { return f.id === store.activeFileId })
  return af && af.result ? af.result : null
})

var segProbs = computed(function () {
  var af = store.files.find(function (f) { return f.id === store.activeFileId })
  return af && af.segProbs ? af.segProbs : []
})

var causalAdj = computed(function () {
  var af = store.files.find(function (f) { return f.id === store.activeFileId })
  return af && af.causalAdj ? af.causalAdj : []
})

var nodeFeatures = computed(function () {
  var af = store.files.find(function (f) { return f.id === store.activeFileId })
  return af && af.nodeFeatures ? af.nodeFeatures : []
})

var eegWaveform = computed(function () {
  var af = store.files.find(function (f) { return f.id === store.activeFileId })
  return af && af.eegWaveform ? af.eegWaveform : null
})

var seizureSegCount = computed(function () {
  return segProbs.value.filter(function (s) { return s.label === 'seizure' }).length
})

var normalSegCount = computed(function () {
  return segProbs.value.length - seizureSegCount.value
})

var seizureSegPct = computed(function () {
  if (segProbs.value.length === 0) return 0
  return (seizureSegCount.value / segProbs.value.length) * 100
})

// ── chart helpers ────────────────────────────────────────────────────────────
function safeInit(el) {
  if (!el) return null
  if (!el.clientWidth || !el.clientHeight) return null
  var exist = echarts.getInstanceByDom(el)
  if (exist) { exist.clear(); return exist }
  return echarts.init(el)
}

function disposeCharts() {
  for (var i = 0; i < allCharts.length; i++) allCharts[i].dispose()
  allCharts = []
}

function renderAll() {
  disposeCharts()
  renderEEG()
  renderSeg()
}

function renderEEG() {
  var ch = safeInit(eegRef.value)
  if (!ch) return
  allCharts.push(ch)
  var src = eegWaveform.value
  if (src && src.time) {
    var series = []
    var colors = ['#2563eb', '#7c3aed', '#16a34a', '#d97706', '#0ea5e9', '#ec4899', '#f97316', '#14b8a6']
    var idx = 0

    var keys = Object.keys(src).filter(function (k) { return k !== 'time' })
    keys.sort(function (a, b) {
      var na = parseInt(a.replace('ch', ''))
      var nb = parseInt(b.replace('ch', ''))
      return na - nb
    })

    for (var k = 0; k < keys.length; k++) {
      series.push({
        type: 'line', name: keys[k], data: src[keys[k]],
        smooth: true, showSymbol: false,
        lineStyle: { width: 1.2, color: colors[idx % colors.length] },
        itemStyle: { color: colors[idx % colors.length] }
      })
      idx++
    }

    ch.setOption({
      backgroundColor: 'transparent',
      tooltip: Object.assign({}, tooltipStyle, { trigger: 'axis' }),
      legend: {
        data: series.map(function (s) { return s.name }),
        textStyle: { color: '#4a5568', fontSize: 11 },
        bottom: 0, type: 'plain', pageTextStyle: { color: '#4a5568' }
      },
      grid: { left: 54, right: 18, top: 16, bottom: series.length > 8 ? 60 : 36 },
      xAxis: Object.assign({
        type: 'category', data: src.time,
        name: 'Time(s)', nameTextStyle: { color: '#4a5568', fontSize: 11 }
      }, axisStyle),
      yAxis: Object.assign({ type: 'value', name: '标准化值' }, axisStyle),
      series: series
    })
  } else {
    ch.setOption({ title: { text: '暂无 EEG 波形数据', left: 'center', top: 'center', textStyle: { color: '#dc2626', fontSize: 15 } } })
  }
}

function renderSeg() {
  var ch = safeInit(segRef.value)
  if (!ch) return
  allCharts.push(ch)

  var segs = segProbs.value
  if (segs.length === 0) {
    ch.setOption({ title: { text: '暂无分段数据', left: 'center', top: 'center', textStyle: { color: '#dc2626', fontSize: 15 } } })
    return
  }

  var names = []
  var barData = []
  for (var i = 0; i < segs.length; i++) {
    var s = segs[i]
    names.push('Seg' + (i + 1))
    var isSz = s.label === 'seizure'
    barData.push({
      value: isSz ? 1 : 0,
      itemStyle: { color: isSz ? '#dc2626' : '#16a34a', borderRadius: [4, 4, 0, 0] }
    })
  }

  ch.setOption({
    backgroundColor: 'transparent',
    tooltip: Object.assign({}, tooltipStyle, {
      trigger: 'axis',
      formatter: function (p) {
        var v = p[0].value
        return p[0].name + '<br/>分类: ' + (v === 1 ? 'Seizure (发作)' : 'Normal (正常)')
      }
    }),
    grid: { left: 54, right: 18, top: 30, bottom: 34 },
    xAxis: Object.assign({ type: 'category', data: names }, axisStyle),
    yAxis: Object.assign({
      type: 'value', min: 0, max: 1,
      axisLabel: {
        color: '#4a5568', fontSize: 11,
        formatter: function (v) {
          if (v === 0) return 'Normal'
          if (v === 1) return 'Seizure'
          return ''
        }
      },
      splitNumber: 1
    }, axisStyle),
    series: [{ type: 'bar', data: barData, barWidth: '60%' }]
  })
}

function downloadResult() {
  var af = store.files.find(function (f) { return f.id === store.activeFileId })
  if (!af || !af.result) return

  var fullResult = {
    prediction: af.result,
    eeg_waveform: af.eegWaveform || null,
    causal_graph: {
      adj: af.causalAdj || [],
      node_features: af.nodeFeatures || [],
      n_channels: (af.causalAdj || []).length,
      observed_channel: 0
    },
    file_id: af._serverFid || af.id,
    file_name: af.customName,
    original_name: af.originalName,
    timestamp: new Date().toISOString()
  }

  var json = JSON.stringify(fullResult, null, 2)
  var blob = new Blob([json], { type: 'application/json' })
  var url = URL.createObjectURL(blob)
  var a = document.createElement('a')
  a.href = url
  a.download = 'eeg_prediction_' + (af.customName || af.id) + '.json'
  document.body.appendChild(a)
  a.click()
  document.body.removeChild(a)
  URL.revokeObjectURL(url)
}

function onResize() {
  for (var i = 0; i < allCharts.length; i++) allCharts[i].resize()
}

window.addEventListener('resize', onResize)

onUnmounted(function () {
  window.removeEventListener('resize', onResize)
  disposeCharts()
})

watch(function () { return store.activeFileId }, function () {
  nextTick(function () {
    if (activePred.value) renderAll()
  })
})

watch(function () { return activePred.value }, function (pred) {
  nextTick(function () {
    if (pred) renderAll()
  })
})
</script>

<style scoped>
.pred-section { padding: 70px clamp(16px,5vw,56px) 50px; max-width: 1200px; margin: 0 auto; }

.section-title { font-family: var(--f-display); font-size: clamp(1.4rem,2.8vw,2rem); font-weight: 700; text-align: center; margin-bottom: 8px; color: var(--txt); }
.section-desc { text-align: center; color: var(--txt-dim); font-size: .95rem; margin-bottom: 16px; }
.section-sub-header { text-align: center; color: var(--txt-dim); font-size: .9rem; margin: 8px 0 16px; }
.section-action-row { display: flex; justify-content: center; margin-bottom: 20px; }

.accordion-panel { background: var(--bg-card); border: 1px solid var(--border); border-radius: var(--radius-lg); overflow: hidden; box-shadow: var(--shadow-sm); }
.accordion-header { display: flex; align-items: center; justify-content: space-between; padding: 14px 20px; cursor: pointer; background: var(--bg-card); border-bottom: 1px solid var(--border); transition: background .15s; }
.accordion-header:hover { background: var(--bg-section-alt); }
.acc-title { font-family: var(--f-display); font-size: 1rem; font-weight: 700; color: var(--c-primary); }
.acc-toggle { font-size: .8rem; color: var(--txt-dim); }
.accordion-body { padding: 16px 18px; }

.btn-predict-hero {
  background: linear-gradient(135deg, #7c3aed 0%, #6d28d9 100%);
  color: #fff;
  border: none;
  padding: 12px 36px;
  border-radius: var(--radius-md);
  font-family: var(--f-body);
  font-size: 1rem;
  font-weight: 700;
  cursor: pointer;
  transition: var(--transition);
  box-shadow: 0 4px 14px rgba(124,58,237,.25);
}

.btn-predict-hero:hover:not(:disabled) {
  transform: scale(1.05);
  box-shadow: 0 6px 20px rgba(124,58,237,.32);
}

.btn-predict-hero:disabled,
.btn-predict-hero-disabled {
  opacity: .4;
  cursor: not-allowed;
  background: #94a3b8;
  box-shadow: none;
}

/* File switcher: 5 per row */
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

.sw-tab:hover { border-color: var(--c-purple); color: var(--c-purple); }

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

.badge-success { background: var(--c-success-bg); color: var(--c-success); }
.badge-danger  { background: var(--c-danger-bg);  color: var(--c-danger);  }
.badge-pending { background: var(--bg-section-alt); color: var(--txt-dim); border: 1px solid var(--border); }

.card-title { font-family: var(--f-display); font-size: 1rem; color: var(--c-primary); margin-bottom: 14px; font-weight: 700; }
.card { background: var(--bg-card); border: 1px solid var(--border); border-radius: var(--radius-lg); padding: 24px 22px; box-shadow: var(--shadow-sm); }
.chart-card { margin-top: 20px; }
.chart-box-large { width: 100%; height: 360px; }
.chart-explain { color: var(--txt-dim); font-size: .88rem; line-height: 1.6; margin-bottom: 14px; padding: 10px 14px; background: var(--bg-section-alt); border-radius: var(--radius-sm); border-left: 3px solid var(--c-primary); }
.btn-center { display: flex; justify-content: center; }

.btn-download {
  background: linear-gradient(135deg, #16a34a 0%, #059669 100%);
  color: var(--txt-on-primary);
  border: none;
  padding: 12px 32px;
  border-radius: var(--radius-md);
  font-family: var(--f-body);
  font-size: 1rem;
  font-weight: 600;
  cursor: pointer;
  transition: var(--transition);
  box-shadow: 0 4px 14px rgba(22,163,74,.22);
}

.btn-download:hover { transform: scale(1.06); box-shadow: 0 6px 20px rgba(22,163,74,.32); }

.summary-row { display: grid; grid-template-columns: repeat(2, 1fr); gap: 18px; margin: 24px 0; }
.summary-card { background: var(--bg-card); border: 1px solid var(--border); border-radius: var(--radius-lg); padding: 22px 18px; text-align: center; box-shadow: var(--shadow-sm); transition: var(--transition); }
.summary-card:hover { transform: translateY(-3px); box-shadow: var(--shadow-md); }
.summary-card.card-danger { border-color: #fca5a5; background: var(--c-danger-bg); }
.summary-card.card-success { border-color: #86efac; background: var(--c-success-bg); }
.summary-icon { font-size: 2.2rem; margin-bottom: 8px; }
.summary-status { font-family: var(--f-display); font-size: 1.1rem; font-weight: 700; }
.card-danger .summary-status { color: var(--c-danger); }
.card-success .summary-status { color: var(--c-success); }
.summary-label { color: var(--txt-dim); font-size: .82rem; margin-bottom: 10px; }
.summary-sub { color: var(--txt-secondary); font-size: .85rem; margin-top: 8px; }

.seg-stats { display: flex; flex-direction: column; gap: 6px; text-align: left; padding: 0 8px; }
.seg-stat-item { display: flex; align-items: center; gap: 8px; font-size: .88rem; color: var(--txt); }
.seg-stat-dot { width: 10px; height: 10px; border-radius: 50%; flex-shrink: 0; }
.seg-bar-wrap { height: 8px; border-radius: 4px; background: #dcfce7; overflow: hidden; margin-top: 10px; }
.seg-bar-danger { height: 100%; border-radius: 4px; background: #dc2626; transition: width .8s ease; }

.download-section { margin-top: 28px; padding: 24px; background: var(--bg-card); border: 1px solid var(--border); border-radius: var(--radius-lg); box-shadow: var(--shadow-sm); }

.empty-state { display: flex; flex-direction: column; align-items: center; justify-content: center; padding: 48px 24px; gap: 12px; }
.empty-icon { font-size: 3rem; opacity: .4; }
.empty-title { font-family: var(--f-display); font-size: 1.2rem; font-weight: 700; color: var(--txt-dim); }
.empty-hint { font-size: .9rem; color: var(--txt-dim); text-align: center; }

@media (max-width: 768px) {
  .summary-row { grid-template-columns: 1fr; }
  .chart-box-large { height: 280px; }
  .sw-tab { min-width: 100px; }
  .file-switcher { gap: 6px; }
}
</style>
