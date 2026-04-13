<template>
  <canvas ref="canvas" class="particle-bg"></canvas>
</template>

<script setup>
import { ref, onMounted, onUnmounted } from 'vue'

var canvas = ref(null)
var ctx = null
var particles = []
var animId = null

function init() {
  var c = canvas.value
  if (!c) return
  ctx = c.getContext('2d')
  resize()
  for (var i = 0; i < 60; i++) {
    particles.push({
      x: Math.random() * c.width,
      y: Math.random() * c.height,
      r: Math.random() * 2 + 0.5,
      dx: (Math.random() - 0.5) * 0.3,
      dy: (Math.random() - 0.5) * 0.3,
      alpha: Math.random() * 0.5 + 0.1,
    })
  }
  loop()
}

function resize() {
  var c = canvas.value
  if (!c) return
  c.width = window.innerWidth
  c.height = window.innerHeight
}

function loop() {
  var c = canvas.value
  if (!c || !ctx) return
  ctx.clearRect(0, 0, c.width, c.height)
  for (var i = 0; i < particles.length; i++) {
    var p = particles[i]
    p.x += p.dx
    p.y += p.dy
    if (p.x < 0) p.x = c.width
    if (p.x > c.width) p.x = 0
    if (p.y < 0) p.y = c.height
    if (p.y > c.height) p.y = 0
    ctx.beginPath()
    ctx.arc(p.x, p.y, p.r, 0, Math.PI * 2)
    ctx.fillStyle = 'rgba(37, 99, 235, ' + p.alpha + ')'
    ctx.fill()
  }
  animId = requestAnimationFrame(loop)
}

window.addEventListener('resize', resize)
onMounted(init)
onUnmounted(function () {
  cancelAnimationFrame(animId)
  window.removeEventListener('resize', resize)
})
</script>

<style scoped>
.particle-bg {
  position: fixed;
  top: 0;
  left: 0;
  width: 100%;
  height: 100%;
  pointer-events: none;
  z-index: 0;
}
</style>
