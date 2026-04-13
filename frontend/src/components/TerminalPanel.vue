<template>
  <div class="term-wrap">
    <!-- Header: title + file tabs -->
    <div class="term-header">
      <span class="term-title">
        <span class="term-icon">▶</span>
        处理日志
        <span class="term-live" v-if="connected">LIVE</span>
        <span class="term-offline" v-else>离线</span>
      </span>

      <!-- Tab-based file switcher -->
      <div class="term-tabs" v-if="store.files.length > 0">
        <button
          class="term-tab"
          :class="{ active: selectedFid === '__all__' }"
          @click="selectFid('__all__')"
        >全部</button>
        <button
          v-for="f in store.files"
          :key="f.id"
          class="term-tab"
          :class="{ active: selectedFid === (f._serverFid || '') }"
          @click="selectFid(f._serverFid || '')"
        >{{ f.customName || f.originalName }}</button>
      </div>
    </div>

    <!-- Log body -->
    <div class="term-body" v-show="store.terminalVisible" ref="bodyEl">
      <div v-if="displayLines.length === 0" class="term-empty">
        {{ selectedFid === '__all__'
          ? '暂无日志 - 请上传文件并执行分析'
          : '该文件暂无日志' }}
      </div>
      <div
        class="term-line"
        v-for="(line, i) in displayLines"
        :key="i"
        :class="lineClass(line)"
      >
        <span class="tl-ts">{{ line.ts }}</span>
        <span class="tl-tag" :style="{ color: line.color }">{{ line.tag }}</span>
        <span class="tl-msg">{{ line.msg }}</span>
      </div>
      <div class="term-cursor" v-if="connected"></div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, onUnmounted, nextTick, watch } from 'vue'
import { useEegStore } from '../stores/eegStore'

var store = useEegStore()

var bodyEl = ref(null)
var es = null
var reconnectTimer = null
var connected = ref(false)
var selectedFid = ref('__all__')

var FID_COLORS = [
  '#60a5fa', '#a78bfa', '#34d399', '#fb923c', '#f472b6',
  '#a3e635', '#22d3ee', '#fb7185', '#86efac', '#e879f9',
]

function fidColor(fid) {
  var hash = 0
  for (var i = 0; i < fid.length; i++) hash = fid.charCodeAt(i) + ((hash << 5) - hash)
  return FID_COLORS[Math.abs(hash) % FID_COLORS.length]
}

function pad(n) { return n < 10 ? '0' + n : '' + n }

function friendlyTag(fid) {
  var name = store.getNameByFid(fid)
  if (name.length > 14) name = name.slice(0, 13) + '…'
  return name
}

var allLines = computed(function () {
  var lines = []
  var fids = Object.keys(store.logLines).sort()
  for (var fi = 0; fi < fids.length; fi++) {
    var fid = fids[fi]
    var msgs = store.logLines[fid] || []
    var color = fidColor(fid)
    var tag = friendlyTag(fid)
    var now = new Date()
    var ts = pad(now.getHours()) + ':' + pad(now.getMinutes()) + ':' + pad(now.getSeconds())

    for (var mi = 0; mi < msgs.length; mi++) {
      lines.push({ ts: ts, tag: tag, msg: msgs[mi], color: color, fid: fid })
    }
  }
  return lines
})

var displayLines = computed(function () {
  if (selectedFid.value === '__all__') return allLines.value
  return allLines.value.filter(function (l) { return l.fid === selectedFid.value })
})

function selectFid(fid) {
  selectedFid.value = fid
  nextTick(scrollBottom)
}

function lineClass(line) {
  var m = line.msg
  if (!m) return 'tl-info'
  if (m.indexOf('错误') !== -1 || m.indexOf('Error') !== -1 || m.indexOf('失败') !== -1 || m.indexOf('警告') !== -1) return 'tl-error'
  if (m.indexOf('完成') !== -1 || m.indexOf('done') !== -1) return 'tl-ok'
  if (m.indexOf('步骤') !== -1 || m.indexOf('模型') !== -1 || m.indexOf('[1/5]') !== -1 || m.indexOf('[2/5]') !== -1 || m.indexOf('[3/5]') !== -1 || m.indexOf('[4/5]') !== -1 || m.indexOf('[5/5]') !== -1) return 'tl-step'
  return 'tl-info'
}

function scrollBottom() {
  nextTick(function () {
    if (bodyEl.value) bodyEl.value.scrollTop = bodyEl.value.scrollHeight
  })
}

watch(allLines, scrollBottom, { deep: true })

function connect() {
  if (es) {
    try { es.close() } catch (e) {}
    es = null
  }

  es = new EventSource('/api/stream')

  es.onopen = function () {
    connected.value = true
    clearTimeout(reconnectTimer)
  }

  es.onmessage = function (e) {
    var data = e.data
    if (!data || data.indexOf('connected') !== -1) return
    if (data === '__heartbeat__') return

    var pipeIdx = data.indexOf('|')
    if (pipeIdx === -1) return

    var fid = data.substring(0, pipeIdx)
    var msg = data.substring(pipeIdx + 1)

    if (!msg || msg === '__heartbeat__') return

    store.appendLog(fid, msg)
  }

  es.onerror = function () {
    connected.value = false
    es.close()
    es = null
    reconnectTimer = setTimeout(connect, 3000)
  }
}

onMounted(function () {
  connect()
})

onUnmounted(function () {
  clearTimeout(reconnectTimer)
  if (es) { es.close(); es = null }
})
</script>

<style scoped>
.term-wrap {
  background: #0d1117;
  border: 1px solid #30363d;
  border-radius: 10px;
  overflow: hidden;
  font-family: var(--f-mono, 'JetBrains Mono', 'Courier New', monospace);
  margin-top: 18px;
  box-shadow: 0 4px 16px rgba(0,0,0,.3);
}

.term-header {
  display: flex;
  align-items: center;
  padding: 8px 14px;
  background: #161b22;
  border-bottom: 1px solid #30363d;
  gap: 12px;
  flex-wrap: wrap;
}

.term-title {
  font-size: .82rem;
  color: #8b949e;
  display: flex;
  align-items: center;
  gap: 8px;
  flex-shrink: 0;
}

.term-icon { color: #4af626; font-size: .7rem; }

.term-live {
  background: #1f6feb;
  color: #fff;
  font-size: .6rem;
  padding: 1px 6px;
  border-radius: 10px;
  font-weight: 700;
  letter-spacing: .05em;
}

.term-offline {
  background: #6e7681;
  color: #fff;
  font-size: .6rem;
  padding: 1px 6px;
  border-radius: 10px;
}

.term-tabs {
  display: flex;
  gap: 4px;
  flex-wrap: nowrap;
  overflow-x: auto;
  max-width: calc(100% - 160px);
  scrollbar-width: none;
}

.term-tabs::-webkit-scrollbar { display: none; }

.term-tab {
  padding: 3px 10px;
  border-radius: 5px;
  border: 1px solid #30363d;
  background: #21262d;
  color: #8b949e;
  font-size: .72rem;
  font-family: var(--f-mono, monospace);
  cursor: pointer;
  white-space: nowrap;
  flex-shrink: 0;
  transition: all .15s;
}

.term-tab:hover { background: #30363d; color: #c9d1d9; }

.term-tab.active {
  background: #1f6feb;
  border-color: #1f6feb;
  color: #fff;
}

.term-body {
  height: 260px;
  overflow-y: auto;
  padding: 8px 0 8px;
  scrollbar-width: thin;
  scrollbar-color: #30363d #0d1117;
}

.term-body::-webkit-scrollbar { width: 6px; }
.term-body::-webkit-scrollbar-track { background: #0d1117; }
.term-body::-webkit-scrollbar-thumb { background: #30363d; border-radius: 3px; }

.term-empty {
  color: #484f58;
  font-size: .8rem;
  padding: 20px 14px;
  text-align: center;
  font-family: var(--f-mono, monospace);
}

.term-line {
  display: flex;
  align-items: baseline;
  padding: 1px 14px;
  line-height: 1.6;
  font-size: .78rem;
  transition: background .05s;
}

.term-line:hover { background: #161b22; }

.tl-ts {
  color: #484f58;
  margin-right: 8px;
  font-size: .7rem;
  flex-shrink: 0;
  min-width: 68px;
}

.tl-tag {
  margin-right: 8px;
  font-size: .7rem;
  flex-shrink: 0;
  min-width: 120px;
  font-weight: 600;
}

.tl-msg {
  color: #c9d1d9;
  word-break: break-all;
  white-space: pre-wrap;
}

.tl-ok .tl-msg { color: #4af626; }
.tl-error .tl-msg { color: #f85149; }
.tl-step .tl-msg { color: #79c0ff; }

.term-cursor {
  display: inline-block;
  width: 8px;
  height: 14px;
  background: #4af626;
  margin-left: 14px;
  animation: blink 1.1s step-end infinite;
  vertical-align: text-bottom;
}

@keyframes blink {
  0%, 100% { opacity: 1; }
  50% { opacity: 0; }
}
</style>
