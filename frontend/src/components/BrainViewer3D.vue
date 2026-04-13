<template>
  <div class="brain-viewer-wrap">
    <div class="brain-canvas-wrap">
      <div ref="canvasContainer" class="brain-canvas"></div>
      <div
        v-if="tooltip.show"
        class="brain-tooltip"
        :style="{ left: tooltip.x + 'px', top: tooltip.y + 'px' }"
      >
        <div class="tt-name">{{ tooltip.name }}</div>
        <div class="tt-region">{{ tooltip.region }}</div>
        <div class="tt-strength">特征强度: {{ tooltip.strength }}</div>
        <div class="tt-connections">因果连接数: {{ tooltip.connections }}</div>
      </div>

      <div class="brain-legend">
        <div class="legend-item">
          <span class="legend-dot" style="background:#f59e0b;"></span>
          观测导联 (ch1)
        </div>
        <div class="legend-item">
          <span class="legend-dot" style="background:#3b82f6;"></span>
          推断导联 (低活跃)
        </div>
        <div class="legend-item">
          <span class="legend-dot" style="background:#ef4444;"></span>
          推断导联 (高活跃)
        </div>
        <div class="legend-item">
          <span class="legend-line"></span>
          因果连接 (强度→粗细)
        </div>
      </div>
    </div>
    <div class="brain-side-panel">
      <div class="panel-card">
        <div class="panel-title">导联特征强度 (Top 10)</div>
        <div class="feature-list">
          <div
            v-for="(item, i) in topFeatures"
            :key="i"
            class="feature-row"
            @mouseenter="highlightNode(item.idx)"
            @mouseleave="unhighlightNode()"
          >
            <span class="feat-rank">{{ i + 1 }}</span>
            <span class="feat-name" :style="{ color: item.idx === observedCh ? '#f59e0b' : '#3b82f6' }">
              {{ item.name }}
            </span>
            <div class="feat-bar-track">
              <div
                class="feat-bar-fill"
                :style="{ width: item.pct + '%', background: getFeatureColor(item.norm) }"
              ></div>
            </div>
            <span class="feat-val">{{ item.norm.toFixed(3) }}</span>
          </div>
        </div>
      </div>

      <div class="panel-card">
        <div class="panel-title">因果连接统计</div>
        <div class="stat-row">
          <span class="stat-label">总连接数 (阈值 > 0.04)</span>
          <span class="stat-val">{{ connectionCount }}</span>
        </div>
        <div class="stat-row">
          <span class="stat-label">最强连接</span>
          <span class="stat-val">{{ strongestLink }}</span>
        </div>
        <div class="stat-row">
          <span class="stat-label">观测导联 出度</span>
          <span class="stat-val">{{ observedOutDegree }}</span>
        </div>
        <div class="stat-row">
          <span class="stat-label">观测导联 入度</span>
          <span class="stat-val">{{ observedInDegree }}</span>
        </div>
      </div>

      <div class="panel-card">
        <div class="panel-title">连接阈值</div>
        <input
          type="range"
          min="0"
          max="15"
          :value="thresholdSlider"
          @input="onThresholdChange"
          class="threshold-slider"
        />
        <div class="threshold-val">阈值: {{ connectionThreshold.toFixed(3) }}</div>
      </div>

    </div>

    <div v-if="heatmapLabels.length > 0" class="heatmap-section">
      <div class="panel-title" style="margin-bottom:10px;">
        因果矩阵热力图
        <span class="heatmap-hint">行 = 被影响导联 (i)　列 = 影响源 (j)　颜色 = adj[i][j] 强度</span>
      </div>
      <div class="hm-grid" :style="heatmapGridStyle">
        <div class="hm-corner"></div>
        <div
          v-for="(name, j) in heatmapLabels"
          :key="'col-' + j"
          class="hm-col-label"
          :style="{ color: j === observedCh ? '#f59e0b' : '#64748b' }"
        >{{ name }}</div>

        <template v-for="(row, i) in heatmapData" :key="'row-' + i">
          <div
            class="hm-row-label"
            :style="{ color: i === observedCh ? '#f59e0b' : '#64748b' }"
          >{{ heatmapLabels[i] }}</div>
          <div
            v-for="(val, j) in row"
            :key="'cell-' + i + '-' + j"
            class="hm-cell"
            :style="{ background: heatmapCellColor(val, i, j) }"
            @mouseenter="heatmapTooltip = { show: true, i: i, j: j, val: val }"
            @mouseleave="heatmapTooltip.show = false"
          >
            <div
              v-if="heatmapTooltip.show && heatmapTooltip.i === i && heatmapTooltip.j === j"
              class="hm-tip"
            >
              {{ heatmapLabels[j] }} → {{ heatmapLabels[i] }}<br/>
              权重: {{ val.toFixed(4) }}
            </div>
          </div>
        </template>
      </div>

      <div class="hm-colorbar-wrap">
        <span class="hm-cb-label">0</span>
        <div class="hm-colorbar"></div>
        <span class="hm-cb-label">{{ heatmapMax.toFixed(3) }}</span>
      </div>
    </div>

  </div>
</template>

<script setup>
import { ref, computed, onMounted, onUnmounted, watch, nextTick } from 'vue'
import * as THREE from 'three'

var props = defineProps({
  causalAdj: { type: Array, default: function () { return [] } },
  nodeFeatures: { type: Array, default: function () { return [] } },
  seizureProb: { type: Number, default: 0 },
  observedCh: { type: Number, default: 0 }
})

var ELECTRODES = [
  { name: 'Fp1', region: '前额左',   x: -0.31, y: 0.95, z: 0.05 },
  { name: 'Fp2', region: '前额右',   x:  0.31, y: 0.95, z: 0.05 },
  { name: 'F7',  region: '额颞左',   x: -0.81, y: 0.59, z: 0.00 },
  { name: 'F3',  region: '额左',     x: -0.55, y: 0.67, z: 0.50 },
  { name: 'Fz',  region: '额中',     x:  0.00, y: 0.72, z: 0.69 },
  { name: 'F4',  region: '额右',     x:  0.55, y: 0.67, z: 0.50 },
  { name: 'F8',  region: '额颞右',   x:  0.81, y: 0.59, z: 0.00 },
  { name: 'T3',  region: '颞左',     x: -1.00, y: 0.00, z: 0.00 },
  { name: 'C3',  region: '中央左',   x: -0.55, y: 0.00, z: 0.83 },
  { name: 'Cz',  region: '中央中',   x:  0.00, y: 0.00, z: 1.00 },
  { name: 'C4',  region: '中央右',   x:  0.55, y: 0.00, z: 0.83 },
  { name: 'T4',  region: '颞右',     x:  1.00, y: 0.00, z: 0.00 },
  { name: 'T5',  region: '后颞左',   x: -0.81, y: -0.59, z: 0.00 },
  { name: 'P3',  region: '顶左',     x: -0.55, y: -0.67, z: 0.50 },
  { name: 'Pz',  region: '顶中',     x:  0.00, y: -0.72, z: 0.69 },
  { name: 'P4',  region: '顶右',     x:  0.55, y: -0.67, z: 0.50 },
  { name: 'T6',  region: '后颞右',   x:  0.81, y: -0.59, z: 0.00 },
  { name: 'O1',  region: '枕左',     x: -0.31, y: -0.95, z: 0.05 },
  { name: 'O2',  region: '枕右',     x:  0.31, y: -0.95, z: 0.05 },
  { name: 'A1',  region: '耳左(参考)', x: -1.00, y: 0.10, z: -0.30 },
  { name: 'A2',  region: '耳右(参考)', x:  1.00, y: 0.10, z: -0.30 },
  { name: 'Fz2', region: '额中辅助', x:  0.00, y: 0.50, z: 0.87 },
  { name: 'Oz',  region: '枕中',     x:  0.00, y: -1.00, z: 0.00 }
]

var BRAIN_RADIUS = 2.2
var NODE_RADIUS = 0.1
var CONN_THRESHOLD_DEFAULT = 0.04

var canvasContainer = ref(null)
var tooltip = ref({ show: false, x: 0, y: 0, name: '', region: '', strength: '', connections: 0 })
var connectionThreshold = ref(CONN_THRESHOLD_DEFAULT)
var thresholdSlider = ref(6)

var heatmapTooltip = ref({ show: false, i: 0, j: 0, val: 0 })

var heatmapLabels = computed(function () {
  var adj = props.causalAdj
  if (!adj || adj.length === 0) return []
  var labels = []
  for (var i = 0; i < adj.length && i < ELECTRODES.length; i++) {
    labels.push(ELECTRODES[i].name)
  }
  for (var k = labels.length; k < adj.length; k++) {
    labels.push('ch' + (k + 1))
  }
  return labels
})

var heatmapData = computed(function () {
  var adj = props.causalAdj
  if (!adj || adj.length === 0) return []
  return adj
})

var heatmapMax = computed(function () {
  var adj = props.causalAdj
  if (!adj || adj.length === 0) return 0.1
  var mx = 0
  for (var i = 0; i < adj.length; i++) {
    for (var j = 0; j < adj[i].length; j++) {
      if (i !== j && adj[i][j] > mx) mx = adj[i][j]
    }
  }
  return mx || 0.1
})

var heatmapGridStyle = computed(function () {
  var n = heatmapLabels.value.length
  if (n === 0) return {}
  return {
    display: 'grid',
    gridTemplateColumns: '30px repeat(' + n + ', 1fr)',
    gridTemplateRows: 'auto repeat(' + n + ', 1fr)'
  }
})

function heatmapCellColor(val, i, j) {
  if (i === j) return '#f1f5f9'
  var mx = heatmapMax.value
  var t = Math.min(val / mx, 1)
  if (t < 0.25) {
    var p = t / 0.25
    var r = Math.round(255 - p * 28)
    var g = Math.round(255 - p * 10)
    var b = 255
    return 'rgb(' + r + ',' + g + ',' + b + ')'
  } else if (t < 0.5) {
    var p2 = (t - 0.25) / 0.25
    var r2 = Math.round(227 - p2 * 168)
    var g2 = Math.round(245 - p2 * 115)
    var b2 = 255
    return 'rgb(' + r2 + ',' + g2 + ',' + b2 + ')'
  } else if (t < 0.75) {
    var p3 = (t - 0.5) / 0.25
    var r3 = Math.round(59 + p3 * 190)
    var g3 = Math.round(130 - p3 * 4)
    var b3 = Math.round(255 - p3 * 199)
    return 'rgb(' + r3 + ',' + g3 + ',' + b3 + ')'
  } else {
    var p4 = (t - 0.75) / 0.25
    var r4 = Math.round(249 - p4 * 29)
    var g4 = Math.round(126 - p4 * 88)
    var b4 = Math.round(56 - p4 * 20)
    return 'rgb(' + r4 + ',' + g4 + ',' + b4 + ')'
  }
}

var scene = null
var camera = null
var renderer = null
var animationId = null
var nodeMeshes = []
var connectionLines = []
var raycaster = null
var mouse = null
var isDragging = false
var isHoveringNode = false
var prevMouse = { x: 0, y: 0 }
var brainGroup = null

function computeNorms() {
  var features = props.nodeFeatures
  if (!features || features.length === 0) return []
  var norms = []
  for (var i = 0; i < features.length; i++) {
    var feat = features[i]
    var sum = 0
    if (Array.isArray(feat)) {
      for (var j = 0; j < feat.length; j++) {
        sum += feat[j] * feat[j]
      }
    }
    norms.push(Math.sqrt(sum))
  }
  return norms
}

var topFeatures = computed(function () {
  var norms = computeNorms()
  if (norms.length === 0) return []
  var maxNorm = Math.max.apply(null, norms) || 1
  var items = []
  for (var i = 0; i < norms.length && i < ELECTRODES.length; i++) {
    items.push({
      idx: i,
      name: ELECTRODES[i].name,
      norm: norms[i],
      pct: (norms[i] / maxNorm) * 100
    })
  }
  items.sort(function (a, b) { return b.norm - a.norm })
  return items.slice(0, 10)
})

var probColor = computed(function () {
  var p = props.seizureProb
  if (p < 0.3) return '#16a34a'
  if (p < 0.5) return '#d97706'
  return '#dc2626'
})

var connectionCount = computed(function () {
  var adj = props.causalAdj
  if (!adj || adj.length === 0) return 0
  var count = 0
  for (var i = 0; i < adj.length; i++) {
    for (var j = 0; j < adj[i].length; j++) {
      if (i !== j && adj[i][j] > connectionThreshold.value) count++
    }
  }
  return count
})

var strongestLink = computed(function () {
  var adj = props.causalAdj
  if (!adj || adj.length === 0) return '--'
  var maxVal = 0
  var maxI = 0
  var maxJ = 0
  for (var i = 0; i < adj.length; i++) {
    for (var j = 0; j < adj[i].length; j++) {
      if (i !== j && adj[i][j] > maxVal) {
        maxVal = adj[i][j]
        maxI = i
        maxJ = j
      }
    }
  }
  if (maxVal === 0) return '--'
  var fromName = maxJ < ELECTRODES.length ? ELECTRODES[maxJ].name : 'ch' + (maxJ + 1)
  var toName = maxI < ELECTRODES.length ? ELECTRODES[maxI].name : 'ch' + (maxI + 1)
  return fromName + ' → ' + toName + ' (' + maxVal.toFixed(4) + ')'
})

var observedOutDegree = computed(function () {
  var adj = props.causalAdj
  var ch = props.observedCh
  if (!adj || adj.length === 0) return 0
  var count = 0
  for (var i = 0; i < adj.length; i++) {
    if (i !== ch && adj[i] && adj[i][ch] > connectionThreshold.value) count++
  }
  return count
})

var observedInDegree = computed(function () {
  var adj = props.causalAdj
  var ch = props.observedCh
  if (!adj || adj.length === 0 || !adj[ch]) return 0
  var count = 0
  for (var j = 0; j < adj[ch].length; j++) {
    if (j !== ch && adj[ch][j] > connectionThreshold.value) count++
  }
  return count
})

function getFeatureColor(norm) {
  var norms = computeNorms()
  var maxN = Math.max.apply(null, norms) || 1
  var t = Math.min(norm / maxN, 1)
  if (t < 0.5) {
    var r = Math.round(t * 2 * 255)
    var g = 200
    var b = 50
    return 'rgb(' + r + ',' + g + ',' + b + ')'
  } else {
    var r2 = 255
    var g2 = Math.round((1 - (t - 0.5) * 2) * 200)
    var b2 = 50
    return 'rgb(' + r2 + ',' + g2 + ',' + b2 + ')'
  }
}

function normToThreeColor(norm, maxNorm) {
  var t = Math.min(norm / (maxNorm || 1), 1)
  var color = new THREE.Color()
  if (t < 0.5) {
    color.setRGB(t * 2, 0.7, 0.2)
  } else {
    color.setRGB(1, (1 - (t - 0.5) * 2) * 0.7, 0.1)
  }
  return color
}

function weightToColor(w, maxW) {
  var t = Math.min(w / (maxW || 1), 1)
  var color = new THREE.Color()
  color.setRGB(0.2 + t * 0.8, 0.4 * (1 - t), 1 - t * 0.8)
  return color
}

function onThresholdChange(e) {
  thresholdSlider.value = parseInt(e.target.value)
  connectionThreshold.value = thresholdSlider.value / 150
  updateConnections()
}

function initThree() {
  var container = canvasContainer.value
  if (!container) return
  var w = container.clientWidth
  var h = container.clientHeight

  scene = new THREE.Scene()
  scene.background = new THREE.Color(0xf8fafc)

  camera = new THREE.PerspectiveCamera(50, w / h, 0.1, 100)
  camera.position.set(0, 0, 7)

  renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true })
  renderer.setSize(w, h)
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2))
  container.appendChild(renderer.domElement)

  var ambientLight = new THREE.AmbientLight(0xffffff, 0.6)
  scene.add(ambientLight)
  var directionalLight = new THREE.DirectionalLight(0xffffff, 0.8)
  directionalLight.position.set(5, 5, 5)
  scene.add(directionalLight)
  var pointLight = new THREE.PointLight(0x93c5fd, 0.4, 20)
  pointLight.position.set(-3, 3, 3)
  scene.add(pointLight)

  brainGroup = new THREE.Group()
  scene.add(brainGroup)

  var brainGeo = new THREE.SphereGeometry(BRAIN_RADIUS, 48, 48)
  var brainMat = new THREE.MeshPhongMaterial({
    color: 0xdbeafe,
    transparent: true,
    opacity: 0.15,
    side: THREE.DoubleSide,
    depthWrite: false
  })
  var brainMesh = new THREE.Mesh(brainGeo, brainMat)
  brainGroup.add(brainMesh)

  var wireGeo = new THREE.SphereGeometry(BRAIN_RADIUS * 1.002, 24, 24)
  var wireMat = new THREE.MeshBasicMaterial({
    color: 0x93c5fd,
    wireframe: true,
    transparent: true,
    opacity: 0.08
  })
  brainGroup.add(new THREE.Mesh(wireGeo, wireMat))

  raycaster = new THREE.Raycaster()
  mouse = new THREE.Vector2()

  createNodes()

  updateConnections()

  renderer.domElement.addEventListener('mousemove', onMouseMove)
  renderer.domElement.addEventListener('mousedown', onMouseDown)
  renderer.domElement.addEventListener('mouseup', onMouseUp)
  renderer.domElement.addEventListener('wheel', onWheel)
  window.addEventListener('resize', onResize)

  animate()
}

function createNodes() {
  nodeMeshes = []
  var norms = computeNorms()
  var maxNorm = norms.length > 0 ? Math.max.apply(null, norms) : 1

  for (var i = 0; i < ELECTRODES.length; i++) {
    var e = ELECTRODES[i]
    var isObserved = (i === props.observedCh)

    var geo = new THREE.SphereGeometry(isObserved ? NODE_RADIUS * 1.6 : NODE_RADIUS, 16, 16)
    var color
    if (isObserved) {
      color = new THREE.Color(0xf59e0b) 
    } else if (norms.length > i) {
      color = normToThreeColor(norms[i], maxNorm)
    } else {
      color = new THREE.Color(0x60a5fa)
    }

    var mat = new THREE.MeshPhongMaterial({
      color: color,
      emissive: isObserved ? new THREE.Color(0xf59e0b) : color.clone().multiplyScalar(0.3),
      emissiveIntensity: isObserved ? 0.5 : 0.15,
      shininess: 80
    })

    var mesh = new THREE.Mesh(geo, mat)
    mesh.position.set(
      e.x * BRAIN_RADIUS,
      e.z * BRAIN_RADIUS, 
      e.y * BRAIN_RADIUS * -1
    )
    mesh.userData = { index: i, name: e.name, region: e.region }

    brainGroup.add(mesh)
    nodeMeshes.push(mesh)
  }
}

function updateConnections() {
  for (var k = 0; k < connectionLines.length; k++) {
    brainGroup.remove(connectionLines[k])
    if (connectionLines[k].geometry) connectionLines[k].geometry.dispose()
    if (connectionLines[k].material) connectionLines[k].material.dispose()
  }
  connectionLines = []

  var adj = props.causalAdj
  if (!adj || adj.length === 0 || nodeMeshes.length === 0) return

  var maxW = 0
  for (var i = 0; i < adj.length; i++) {
    for (var j = 0; j < adj[i].length; j++) {
      if (i !== j && adj[i][j] > maxW) maxW = adj[i][j]
    }
  }

  var threshold = connectionThreshold.value

  for (var i2 = 0; i2 < adj.length && i2 < nodeMeshes.length; i2++) {
    for (var j2 = 0; j2 < adj[i2].length && j2 < nodeMeshes.length; j2++) {
      if (i2 === j2) continue
      var w = adj[i2][j2]
      if (w <= threshold) continue

      var from = nodeMeshes[j2].position
      var to = nodeMeshes[i2].position

      var mid = new THREE.Vector3()
      mid.addVectors(from, to).multiplyScalar(0.5)
      var outward = mid.clone().normalize().multiplyScalar(BRAIN_RADIUS * 0.25)
      mid.add(outward)

      var curve = new THREE.QuadraticBezierCurve3(from.clone(), mid, to.clone())
      var points = curve.getPoints(20)
      var geometry = new THREE.BufferGeometry().setFromPoints(points)

      var lineColor = weightToColor(w, maxW)
      var lineWidth = 1 
      var material = new THREE.LineBasicMaterial({
        color: lineColor,
        transparent: true,
        opacity: Math.min(0.3 + (w / maxW) * 0.7, 1)
      })

      var line = new THREE.Line(geometry, material)
      brainGroup.add(line)
      connectionLines.push(line)
    }
  }
}

function onMouseMove(event) {
  var container = canvasContainer.value
  if (!container || !renderer) return

  var rect = container.getBoundingClientRect()
  var mx = event.clientX - rect.left
  var my = event.clientY - rect.top

  if (isDragging) {
    var dx = (mx - prevMouse.x) * 0.01
    var dy = (my - prevMouse.y) * 0.01
    if (brainGroup) {
      brainGroup.rotation.y += dx
      brainGroup.rotation.x += dy
    }
    prevMouse.x = mx
    prevMouse.y = my
    return
  }

  mouse.x = (mx / container.clientWidth) * 2 - 1
  mouse.y = -(my / container.clientHeight) * 2 + 1

  raycaster.setFromCamera(mouse, camera)
  var intersects = raycaster.intersectObjects(nodeMeshes)

  if (intersects.length > 0) {
    isHoveringNode = true
    var obj = intersects[0].object
    var data = obj.userData
    var norms = computeNorms()
    var nVal = (data.index < norms.length) ? norms[data.index] : 0

    var adj = props.causalAdj
    var connCount = 0
    if (adj && adj.length > data.index) {
      for (var j = 0; j < adj[data.index].length; j++) {
        if (j !== data.index && adj[data.index][j] > connectionThreshold.value) connCount++
      }
      for (var i = 0; i < adj.length; i++) {
        if (i !== data.index && adj[i][data.index] > connectionThreshold.value) connCount++
      }
    }

    tooltip.value = {
      show: true,
      x: mx + 16,
      y: my - 8,
      name: data.name,
      region: data.region,
      strength: nVal.toFixed(4),
      connections: connCount
    }
  } else {
    isHoveringNode = false
    tooltip.value.show = false
  }
}

function onMouseDown(event) {
  isDragging = true
  var rect = canvasContainer.value.getBoundingClientRect()
  prevMouse.x = event.clientX - rect.left
  prevMouse.y = event.clientY - rect.top
}

function onMouseUp() { isDragging = false }

function onWheel(event) {
  event.preventDefault()
  if (camera) {
    camera.position.z += event.deltaY * 0.005
    camera.position.z = Math.max(3, Math.min(15, camera.position.z))
  }
}

function onResize() {
  var container = canvasContainer.value
  if (!container || !camera || !renderer) return
  var w = container.clientWidth
  var h = container.clientHeight
  camera.aspect = w / h
  camera.updateProjectionMatrix()
  renderer.setSize(w, h)
}

function highlightNode(idx) {
  if (idx < nodeMeshes.length) {
    nodeMeshes[idx].material.emissiveIntensity = 0.8
    nodeMeshes[idx].scale.set(1.5, 1.5, 1.5)
  }
}

function unhighlightNode() {
  for (var i = 0; i < nodeMeshes.length; i++) {
    var isObs = (i === props.observedCh)
    nodeMeshes[i].material.emissiveIntensity = isObs ? 0.5 : 0.15
    nodeMeshes[i].scale.set(1, 1, 1)
  }
}

function animate() {
  animationId = requestAnimationFrame(animate)
  if (brainGroup && !isDragging && !isHoveringNode) {
    brainGroup.rotation.y += 0.002 
  }
  if (renderer && scene && camera) {
    renderer.render(scene, camera)
  }
}

watch(function () { return [props.causalAdj, props.nodeFeatures] }, function () {
  if (scene && brainGroup) {
    for (var i = 0; i < nodeMeshes.length; i++) {
      brainGroup.remove(nodeMeshes[i])
    }
    createNodes()
    updateConnections()
  }
}, { deep: true })

onMounted(function () {
  nextTick(function () {
    initThree()
  })
})

onUnmounted(function () {
  if (animationId) cancelAnimationFrame(animationId)
  if (renderer) {
    renderer.domElement.removeEventListener('mousemove', onMouseMove)
    renderer.domElement.removeEventListener('mousedown', onMouseDown)
    renderer.domElement.removeEventListener('mouseup', onMouseUp)
    renderer.domElement.removeEventListener('wheel', onWheel)
    renderer.dispose()
  }
  window.removeEventListener('resize', onResize)
})
</script>

<style scoped>
.brain-viewer-wrap {
  display: grid;
  grid-template-columns: 1fr 320px;
  gap: 20px;
  margin-top: 24px;
}

.brain-canvas-wrap {
  position: relative;
  background: var(--bg-card, #fff);
  border: 1px solid var(--border, #e2e8f0);
  border-radius: var(--radius-lg, 14px);
  overflow: hidden;
  box-shadow: var(--shadow-sm, 0 1px 3px rgba(0,0,0,.06));
}

.brain-canvas {
  width: 100%;
  height: 520px;
  cursor: grab;
}

.brain-canvas:active {
  cursor: grabbing;
}

.brain-tooltip {
  position: absolute;
  z-index: 10;
  background: rgba(255,255,255,.92);
  backdrop-filter: blur(10px);
  -webkit-backdrop-filter: blur(10px);
  border: 1px solid var(--border, #e2e8f0);
  border-radius: 10px;
  padding: 12px 16px;
  font-size: .82rem;
  box-shadow: 0 4px 20px rgba(0,0,0,.1);
  pointer-events: none;
  min-width: 160px;
}

.tt-name {
  font-weight: 700;
  font-size: .95rem;
  color: var(--c-primary, #2563eb);
  margin-bottom: 2px;
}

.tt-region { color: var(--txt-secondary, #475569); font-size: .78rem; margin-bottom: 6px; }
.tt-strength { font-family: var(--f-mono, monospace); font-size: .8rem; color: var(--txt, #1e293b); }
.tt-connections { font-size: .78rem; color: var(--txt-dim, #94a3b8); margin-top: 2px; }

.brain-legend {
  position: absolute;
  bottom: 14px;
  left: 14px;
  background: rgba(255,255,255,.85);
  backdrop-filter: blur(8px);
  -webkit-backdrop-filter: blur(8px);
  border: 1px solid var(--border, #e2e8f0);
  border-radius: 10px;
  padding: 10px 14px;
  font-size: .74rem;
  color: var(--txt-secondary, #475569);
  display: flex;
  flex-direction: column;
  gap: 5px;
}

.legend-item { display: flex; align-items: center; gap: 6px; }
.legend-dot { width: 8px; height: 8px; border-radius: 50%; flex-shrink: 0; }
.legend-line {
  width: 20px; height: 2px; border-radius: 1px; flex-shrink: 0;
  background: linear-gradient(90deg, #3b82f6, #ef4444);
}

.brain-side-panel {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.panel-card {
  background: var(--bg-card, #fff);
  border: 1px solid var(--border, #e2e8f0);
  border-radius: var(--radius-lg, 14px);
  padding: 18px 16px;
  box-shadow: var(--shadow-sm, 0 1px 3px rgba(0,0,0,.06));
}

.panel-title {
  font-family: var(--f-display, sans-serif);
  font-size: .88rem;
  font-weight: 700;
  color: var(--c-primary, #2563eb);
  margin-bottom: 12px;
}

/* 概率 */
.prob-big {
  font-family: var(--f-display, sans-serif);
  font-size: 2.2rem;
  font-weight: 800;
  text-align: center;
  margin-bottom: 8px;
}

.prob-bar-track {
  height: 6px;
  border-radius: 3px;
  background: #f1f5f9;
  overflow: hidden;
}

.prob-bar-fill {
  height: 100%;
  border-radius: 3px;
  transition: width 1s ease;
}

.feature-list { display: flex; flex-direction: column; gap: 6px; }
.feature-row {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 4px 6px;
  border-radius: 6px;
  transition: background .2s;
  cursor: pointer;
}
.feature-row:hover { background: #f1f5f9; }
.feat-rank { font-family: var(--f-mono, monospace); font-size: .7rem; color: var(--txt-dim, #94a3b8); width: 18px; text-align: right; }
.feat-name { font-weight: 600; font-size: .82rem; width: 36px; }
.feat-bar-track { flex: 1; height: 6px; border-radius: 3px; background: #f1f5f9; overflow: hidden; }
.feat-bar-fill { height: 100%; border-radius: 3px; transition: width .5s; }
.feat-val { font-family: var(--f-mono, monospace); font-size: .72rem; color: var(--txt-dim, #94a3b8); width: 50px; text-align: right; }

.stat-row { display: flex; justify-content: space-between; padding: 5px 0; border-bottom: 1px solid #f1f5f9; font-size: .82rem; }
.stat-label { color: var(--txt-secondary, #475569); }
.stat-val { font-family: var(--f-mono, monospace); font-weight: 600; color: var(--txt, #1e293b); }

.threshold-slider {
  width: 100%;
  height: 4px;
  -webkit-appearance: none;
  appearance: none;
  background: linear-gradient(90deg, #93c5fd, #ef4444);
  border-radius: 2px;
  outline: none;
  cursor: pointer;
}
.threshold-slider::-webkit-slider-thumb {
  -webkit-appearance: none;
  width: 16px; height: 16px; border-radius: 50%;
  background: white; border: 2px solid var(--c-primary, #2563eb);
  box-shadow: 0 2px 6px rgba(0,0,0,.15);
  cursor: pointer;
}
.threshold-val { text-align: center; margin-top: 6px; font-family: var(--f-mono, monospace); font-size: .78rem; color: var(--txt-dim, #94a3b8); }

.heatmap-section {
  grid-column: 1 / -1;
  background: var(--bg-card, #fff);
  border: 1px solid var(--border, #e2e8f0);
  border-radius: var(--radius-lg, 14px);
  padding: 20px;
  box-shadow: var(--shadow-sm, 0 1px 3px rgba(0,0,0,.06));
  display: flex;
  flex-direction: column;
  align-items: center;
}

.heatmap-hint {
  font-size: .72rem;
  font-weight: 400;
  color: var(--txt-dim, #94a3b8);
  margin-left: 10px;
}

.hm-grid {
  gap: 1px;
  width: 100%;
  max-width: 520px;
}

.hm-corner { }

.hm-col-label {
  font-family: var(--f-mono, monospace);
  font-size: .5rem;
  font-weight: 600;
  text-align: center;
  padding: 0;
  writing-mode: vertical-lr;
  transform: rotate(180deg);
  line-height: 1;
  min-height: 28px;
  display: flex;
  align-items: center;
  justify-content: center;
  user-select: none;
  overflow: hidden;
}

.hm-row-label {
  font-family: var(--f-mono, monospace);
  font-size: .5rem;
  font-weight: 600;
  display: flex;
  align-items: center;
  justify-content: flex-end;
  padding-right: 3px;
  user-select: none;
  overflow: hidden;
}

.hm-cell {
  position: relative;
  aspect-ratio: 1;
  border-radius: 1px;
  cursor: crosshair;
  transition: transform .12s, box-shadow .12s;
}

.hm-cell:hover {
  transform: scale(1.6);
  z-index: 5;
  box-shadow: 0 0 0 1.5px var(--c-primary, #2563eb), 0 2px 6px rgba(0,0,0,.18);
  border-radius: 2px;
}

.hm-tip {
  position: absolute;
  bottom: calc(100% + 6px);
  left: 50%;
  transform: translateX(-50%);
  background: rgba(30, 41, 59, .92);
  color: #f1f5f9;
  padding: 4px 8px;
  border-radius: 5px;
  font-size: .65rem;
  font-family: var(--f-mono, monospace);
  white-space: nowrap;
  pointer-events: none;
  z-index: 10;
  line-height: 1.4;
  box-shadow: 0 3px 10px rgba(0,0,0,.2);
}

.hm-tip::after {
  content: '';
  position: absolute;
  top: 100%;
  left: 50%;
  transform: translateX(-50%);
  border: 3px solid transparent;
  border-top-color: rgba(30, 41, 59, .92);
}

.hm-colorbar-wrap {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-top: 10px;
  justify-content: center;
}

.hm-colorbar {
  width: 160px;
  height: 8px;
  border-radius: 4px;
  background: linear-gradient(90deg,
    #ffffff 0%,
    #e3f5ff 25%,
    #3b82f6 50%,
    #f97e22 75%,
    #dc2626 100%
  );
  border: 1px solid var(--border, #e2e8f0);
}

.hm-cb-label {
  font-family: var(--f-mono, monospace);
  font-size: .65rem;
  color: var(--txt-dim, #94a3b8);
}

@media (max-width: 900px) {
  .brain-viewer-wrap { grid-template-columns: 1fr; }
  .brain-canvas { height: 400px; }
  .hm-grid { max-width: 100%; }
  .hm-col-label { font-size: .42rem; min-height: 22px; }
  .hm-row-label { font-size: .42rem; }
}
</style>