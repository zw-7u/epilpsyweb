<template>
  <section id="files" class="fm-section">
    <!-- ── Section header ─────────────────────────────────────────── -->
    <h2 class="section-title">文件上传与管理</h2>
    <p class="section-desc">上传 EEG 文件，最多输入10个文件</p>
    <!-- Collapsible: 文件上传与管理 -->
    <div class="accordion-panel">
      <div class="accordion-header" @click="togglePanel">
        <span class="acc-title">文件上传与管理</span>
        <span class="acc-toggle">{{ open ? '▼' : '▶' }}</span>
      </div>
      <div class="accordion-body" v-show="open">
        <!-- File card grid -->
        <div class="file-cards" v-if="store.files.length > 0">
          <div
            v-for="f in store.files"
            :key="f.id"
            class="file-card"
            :class="{
              'fc-active': store.activeFileId === f.id,
              'fc-done': f.status === 'preprocess_done' || f.status === 'done',
              'fc-busy': f.status === 'preprocessing' || f.status === 'predicting',
            }"
            @click="store.setActiveFile(f.id)"
          >
            <div class="fc-active-bar" v-if="store.activeFileId === f.id"></div>

            <div class="fc-icon">{{ fileIcon(f.originalName) }}</div>

            <div class="fc-info">
              <div class="fc-name-wrap">
                <input
                  v-if="renamingId === f.id"
                  class="fc-name-input"
                  v-model="renameValue"
                  @blur="commitRename"
                  @keyup.enter="commitRename"
                  @keyup.esc="renamingId = ''"
                  @click.stop
                  ref="renameInput"
                />
                <span
                  v-else
                  class="fc-name"
                  @click="store.setActiveFile(f.id)"
                  @dblclick.stop="startRename(f.id, f.customName)"
                  :title="'双击修改名称: ' + f.customName"
                >{{ f.customName }}</span>
                <button class="fc-rename-btn" @click.stop="startRename(f.id, f.customName)" title="修改名称">✏</button>
              </div>
              <div class="fc-original">{{ f.originalName }}</div>
            </div>

            <div class="fc-status" :class="'fc-status-' + f.status">
              {{ statusText(f.status) }}
            </div>

            <div class="fc-actions">
              <button class="btn-fc btn-preprocess" @click.stop="runPreprocess(f.id)"
                :disabled="f.status === 'preprocessing' || f.status === 'predicting'" title="执行预处理">
                预处理
              </button>
              <button class="btn-fc btn-predict" @click.stop="runPredict(f.id)"
                :disabled="!f.preprocessDone || f.status === 'preprocessing' || f.status === 'predicting'" title="运行预测">
                预测
              </button>
              <button class="btn-fc btn-remove" @click.stop="removeFile(f.id)" title="移除文件">✕</button>
            </div>
          </div>
        </div>

        <!-- Upload drop zone -->
        <div
          class="drop-zone"
          :class="{ over: drag, 'drop-zone-disabled': store.files.length >= store.MAX_FILES }"
          @dragover.prevent="drag = true"
          @dragleave="drag = false"
          @drop.prevent="onDrop"
          @click="openFilePicker"
          v-if="store.files.length < store.MAX_FILES"
        >
          <input ref="fi" type="file" multiple accept=".edf,.mat,.csv,.npy,.txt,.fif" style="display:none" @change="onFiles" />
          <div class="drop-icon">📁</div>
          <div class="drop-text" v-if="store.files.length === 0">点击或拖拽上传 EEG 文件</div>
          <div class="drop-text" v-else>添加更多文件 (最多 {{ store.MAX_FILES }} 个)</div>
          <div class="drop-hint">支持格式: .edf · .mat · .csv · .npy · .fif</div>
          <div class="format-tags">
            <span v-for="fmt in fmts" :key="fmt" class="format-tag">{{ fmt }}</span>
          </div>
        </div>

        <div class="upload-notice">
          上传的文件将在 <strong>3 天后</strong>自动删除，请及时下载分析结果。
        </div>

      </div>
    </div>

    <div v-if="errMsg" class="err-msg">❌ {{ errMsg }}</div>
  </section>
</template>

<script setup>
import { ref, nextTick } from 'vue'
import axios from 'axios'
import { useEegStore } from '../stores/eegStore'

var store = useEegStore()

var fmts = ['.edf', '.mat', '.csv', '.npy', '.fif']
var drag = ref(false)
var errMsg = ref('')
var renamingId = ref('')
var renameValue = ref('')
var renameInput = ref(null)
var open = ref(true)

function togglePanel() { open.value = !open.value }

function openFilePicker() {
  var fi = document.querySelector('input[type="file"]')
  if (fi) fi.click()
}

function onFiles(e) {
  var rawFiles = Array.prototype.slice.call(e.target.files || [])
  addFiles(rawFiles)
  e.target.value = ''
}

function onDrop(e) {
  drag.value = false
  var rawFiles = Array.prototype.slice.call(e.dataTransfer.files || [])
  addFiles(rawFiles)
}

function addFiles(rawFiles) {
  errMsg.value = ''
  for (var i = 0; i < rawFiles.length; i++) {
    var rf = rawFiles[i]
    var ext = rf.name.split('.').pop().toLowerCase()
    if (!['edf', 'mat', 'csv', 'npy', 'txt', 'fif'].includes(ext)) {
      errMsg.value = '不支持的格式: ' + rf.name
      continue
    }
    if (store.files.length >= store.MAX_FILES) break
    store.addFile(rf)
  }
}

function removeFile(id) { store.removeFile(id) }

function startRename(id, currentName) {
  renamingId.value = id
  renameValue.value = currentName
  nextTick(function () {
    if (renameInput.value) {
      var el = Array.isArray(renameInput.value) ? renameInput.value[0] : renameInput.value
      if (el) el.focus()
    }
  })
}

function commitRename() {
  if (renamingId.value) store.renameFile(renamingId.value, renameValue.value)
  renamingId.value = ''
}

function fileIcon(name) {
  var ext = name.split('.').pop().toLowerCase()
  var icons = { edf: '📊', mat: '📄', csv: '📄', npy: '📄', fif: '📄', txt: '📄' }
  return icons[ext] || '📋'
}

function statusText(status) {
  var map = {
    idle: '待处理', uploading: '上传中', preprocessing: '预处理中',
    preprocess_done: '已预处理', predicting: '预测中', done: '已完成',
  }
  return map[status] || status
}

function runPreprocess(id) {
  var f = store.files.find(function (x) { return x.id === id })
  if (!f) return
  store.setFileStatus(id, 'preprocessing')
  store.setFileError(id, '')
  errMsg.value = ''

  var fd = new FormData()
  fd.append('file', f.rawFile)
  axios.post('/api/upload_eeg', fd).then(function (upRes) {
    var fid = upRes.data.file_id
    store.setServerFid(id, fid)
    return axios.post('/api/preprocess', { file_id: fid })
  }).then(function (prepRes) {
    var d = prepRes.data
    if (d.error) { store.setFileError(id, d.error); store.setFileStatus(id, 'idle'); return }
    store.setPreprocessDone(id, d.info, d.steps, d.num_segments, d.segment_shape)
    return axios.post('/api/compare_signals', { file_id: f._serverFid }).catch(function () {})
  }).catch(function (e) {
    var msg = e.response && e.response.data && e.response.data.error ? e.response.data.error : (e.message || '预处理失败')
    store.setFileError(id, msg)
    store.setFileStatus(id, 'idle')
  })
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
</script>

<style scoped>
.fm-section { padding: 70px clamp(16px,5vw,56px) 20px; max-width: 1200px; margin: 0 auto; }

.section-title { font-family: var(--f-display); font-size: clamp(1.4rem, 2.8vw, 2rem); font-weight: 700; text-align: center; margin-bottom: 8px; color: var(--txt); }
.section-desc { text-align: center; color: var(--txt-dim); font-size: .95rem; margin-bottom: 24px; }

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

.accordion-header:hover { background: var(--bg-section-alt); }

.acc-title { font-family: var(--f-display); font-size: 1rem; font-weight: 700; color: var(--c-primary); }
.acc-toggle { font-size: .8rem; color: var(--txt-dim); }
.accordion-body { padding: 16px 18px; }

.file-list-header { display: flex; align-items: center; justify-content: space-between; margin-bottom: 16px; }
.file-count { font-size: .88rem; color: var(--txt-dim); }
.file-count strong { color: var(--c-primary); }

.file-cards { display: flex; flex-direction: column; gap: 10px; margin-bottom: 16px; }

.file-card {
  display: flex; align-items: center; gap: 10px;
  background: var(--bg-page); border: 1.5px solid var(--border);
  border-radius: var(--radius-md); padding: 8px 12px;
  cursor: pointer; transition: var(--transition);
  position: relative; overflow: hidden;
}

.file-card:hover { border-color: var(--c-primary); background: var(--c-primary-light); }
.file-card.fc-active { border-color: var(--c-primary); background: var(--c-primary-light); box-shadow: 0 0 0 2px rgba(37,99,235,.15); }
.file-card.fc-busy { opacity: .75; }

.fc-active-bar {
  position: absolute; left: 0; top: 0; bottom: 0; width: 3px;
  background: var(--grad-primary); border-radius: 0 2px 2px 0;
}

.fc-icon { font-size: 1.2rem; flex-shrink: 0; width: 28px; text-align: center; }
.fc-info { flex: 1; min-width: 0; }
.fc-name-wrap { display: flex; align-items: center; gap: 6px; }
.fc-name { font-weight: 600; font-size: .82rem; color: var(--txt); cursor: pointer; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: 160px; }
.fc-name-input { font-weight: 600; font-size: .9rem; border: 1px solid var(--c-primary); border-radius: 4px; padding: 2px 6px; background: #fff; color: var(--txt); width: 180px; outline: none; }
.fc-rename-btn { background: none; border: none; cursor: pointer; color: var(--txt-dim); font-size: .8rem; padding: 2px 4px; border-radius: 4px; transition: var(--transition); }
.fc-rename-btn:hover { color: var(--c-primary); background: var(--c-primary-light); }
.fc-original { font-size: .68rem; color: var(--txt-dim); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: 220px; }

.fc-status { font-size: .65rem; padding: 2px 8px; border-radius: 20px; font-weight: 600; flex-shrink: 0; border: 1px solid; }
.fc-status-idle { color: var(--txt-dim); border-color: var(--border); background: var(--bg-page); }
.fc-status-uploading, .fc-status-preprocessing, .fc-status-predicting { color: var(--c-primary); border-color: var(--c-primary-light); background: var(--c-primary-light); }
.fc-status-preprocess_done { color: var(--c-success); border-color: #bbf7d0; background: var(--c-success-bg); }
.fc-status-done { color: var(--c-success); border-color: #86efac; background: var(--c-success-bg); }

.fc-actions { display: flex; gap: 6px; flex-shrink: 0; }
.btn-fc { font-family: var(--f-body); font-size: .7rem; font-weight: 600; padding: 3px 9px; border-radius: var(--radius-sm); border: none; cursor: pointer; transition: var(--transition); }
.btn-preprocess { background: var(--c-success); color: #fff; }
.btn-preprocess:hover:not(:disabled) { background: #059669; transform: scale(1.04); }
.btn-predict { background: var(--c-purple); color: #fff; }
.btn-predict:hover:not(:disabled) { background: #7c3aed; transform: scale(1.04); }
.btn-remove { background: var(--bg-page); color: var(--txt-dim); border: 1px solid var(--border); }
.btn-remove:hover { background: var(--c-danger-bg); color: var(--c-danger); border-color: #fca5a5; }
.btn-fc:disabled { opacity: .4; cursor: not-allowed; transform: none; }

.drop-zone { border: 2px dashed var(--border); border-radius: var(--radius-md); padding: 36px 20px; text-align: center; cursor: pointer; transition: var(--transition); }
.drop-zone.over, .drop-zone:hover:not(.drop-zone-disabled) { border-color: var(--c-primary); background: var(--c-primary-light); }
.drop-zone-disabled { opacity: .4; cursor: not-allowed; }
.drop-icon { font-size: 2.6rem; margin-bottom: 10px; }
.drop-text { font-size: 1rem; font-weight: 600; color: var(--txt); margin-bottom: 8px; }
.drop-hint { color: var(--txt-dim); font-size: .88rem; margin-bottom: 14px; }
.format-tags { display: flex; justify-content: center; gap: 8px; flex-wrap: wrap; }
.format-tag { padding: 4px 12px; border-radius: 20px; font-size: .78rem; background: var(--c-primary-light); border: 1px solid var(--border); color: var(--c-primary); font-weight: 500; }
.upload-notice { text-align: center; margin-top: 14px; padding: 8px 16px; background: var(--c-warning-bg); border-radius: var(--radius-sm); color: var(--c-warning); font-size: .88rem; }
.err-msg { text-align: center; margin-top: 14px; color: var(--c-danger); font-size: .92rem; font-weight: 500; }

@media (max-width: 900px) { .fc-name { max-width: 120px; } }
@media (max-width: 560px) { .fc-actions { flex-wrap: wrap; } }
</style>
