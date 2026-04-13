import { defineStore } from 'pinia'
import { ref } from 'vue'

export const useEegStore = defineStore('eeg', () => {
  // All uploaded files
  const files = ref([])

  // Currently selected file id (for chart display)
  const activeFileId = ref('')

  const MAX_FILES = 10

  // ── helpers ────────────────────────────────────────────────────────────────
  function _genId() {
    return 'file_' + Math.random().toString(36).slice(2, 10)
  }

  function _fileIndex(id) {
    return files.value.findIndex(function (f) { return f.id === id })
  }

  function _file(id) {
    return files.value[_fileIndex(id)]
  }

  // ── file management ────────────────────────────────────────────────────────
  function addFile(rawFile) {
    if (files.value.length >= MAX_FILES) return null
    var id = _genId()
    files.value.push({
      id: id,
      rawFile: rawFile,
      originalName: rawFile.name,
      customName: rawFile.name.replace(/\.[^/.]+$/, ''),
      status: 'idle',   // idle | uploading | preprocessing | preprocess_done | predicting | done
      preprocessDone: false,
      preprocessInfo: null,
      steps: [],
      miniStats: [],
      rawData: null,
      procData: null,
      eegWaveform: null,
      segProbs: [],
      causalAdj: [],
      nodeFeatures: [],
      result: null,
      error: '',
    })
    if (!activeFileId.value) activeFileId.value = id
    return id
  }

  function removeFile(id) {
    var idx = _fileIndex(id)
    if (idx === -1) return
    files.value.splice(idx, 1)
    if (activeFileId.value === id) {
      activeFileId.value = files.value.length > 0 ? files.value[files.value.length - 1].id : ''
    }
  }

  function renameFile(id, newName) {
    var f = _file(id)
    if (!f) return
    f.customName = newName.trim() || f.originalName.replace(/\.[^/.]+$/, '')
  }

  function setActiveFile(id) {
    activeFileId.value = id
  }

  function setFileStatus(id, status) {
    var f = _file(id)
    if (f) f.status = status
  }

  function setFileError(id, msg) {
    var f = _file(id)
    if (f) f.error = msg
  }

  function setServerFid(id, serverFid) {
    var f = _file(id)
    if (f) f._serverFid = serverFid
  }

  function setPreprocessDone(id, info, steps, numSegments, segmentShape) {
    var f = _file(id)
    if (!f) return
    f.preprocessDone = true
    f.preprocessInfo = info
    f.steps = steps || []
    f.status = 'preprocess_done'
    f.miniStats = [
      { lab: '通道数', val: (info.num_channels || '?') + ' 导联' },
      { lab: '采样率', val: (info.target_fs || 256) + ' Hz' },
      { lab: '窗口',   val: (info.segment_length_sec || 2) + 's (' + (segmentShape ? segmentShape[1] : 512) + 'pts)' },
      { lab: '分段数', val: '' + (numSegments || '?') },
      { lab: '重叠率', val: ((info.segment_overlap || 0.75) * 100) + '%' },
    ]
  }

  function setSignalData(id, rawData, procData) {
    var f = _file(id)
    if (f) {
      f.rawData = rawData
      f.procData = procData
    }
  }

  function setPredictResult(id, result, eegWaveform, causalAdj, nodeFeatures, segProbs) {
    var f = _file(id)
    if (f) {
      f.result = result
      f.eegWaveform = eegWaveform
      f.causalAdj = causalAdj || []
      f.nodeFeatures = nodeFeatures || []
      f.segProbs = segProbs || []
      f.status = 'done'
    }
  }

  function getFidByFileId(fileId) {
    var f = _file(fileId)
    return f ? (f._serverFid || '') : ''
  }

  function getNameByFid(fid) {
    for (var i = 0; i < files.value.length; i++) {
      if (files.value[i]._serverFid === fid) {
        return files.value[i].customName || files.value[i].originalName
      }
    }
    return fid
  }

  function reset() {
    files.value = []
    activeFileId.value = ''
  }

  // ── terminal / log lines ───────────────────────────────────────────────────
  // Maps fid (server 8-char) → array of log strings
  const logLines = ref({})
  const terminalVisible = ref(true)

  function appendLog(fid, msg) {
    if (!logLines.value[fid]) logLines.value[fid] = []
    logLines.value[fid].push(msg)
    // cap at 500 lines per fid
    if (logLines.value[fid].length > 500) {
      logLines.value[fid].splice(0, logLines.value[fid].length - 500)
    }
  }

  function clearLogs(fid) {
    if (fid) {
      logLines.value[fid] = []
    } else {
      logLines.value = {}
    }
  }

  function toggleTerminal() {
    terminalVisible.value = !terminalVisible.value
  }

  return {
    files,
    activeFileId,
    MAX_FILES,
    addFile,
    removeFile,
    renameFile,
    setActiveFile,
    setFileStatus,
    setFileError,
    setServerFid,
    setPreprocessDone,
    setSignalData,
    setPredictResult,
    getFidByFileId,
    getNameByFid,
    reset,
    logLines,
    terminalVisible,
    appendLog,
    clearLogs,
    toggleTerminal,
  }
})
