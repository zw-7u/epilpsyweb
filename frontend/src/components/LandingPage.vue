<template>
  <div class="landing" @mousemove="onMouse">
    <div class="dot-grid"></div>
    <div class="mouse-glow" :style="{ left: mx + 'px', top: my + 'px' }"></div>
    <div class="landing-content">

      <div class="landing-badge">
        <span class="badge-dot"></span>
        TCI-Net · EEG Analysis Platform
      </div>

      <h1 class="landing-title">安脑守护——癫痫脑电预测系统</h1>
      <p class="landing-sub">基于深度学习与知识蒸馏的癫痫脑电预测平台</p>
      <div class="landing-actions">
        <button class="btn-liquid-primary" @click="$emit('enter')">
          <span class="btn-liquid-bg"></span>
          <span class="btn-liquid-highlight"></span>
          <span class="btn-liquid-text">
            Get started
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M5 12h14m-4-4l4 4-4 4"/></svg>
          </span>
        </button>
        <button class="btn-liquid-glass" @click="showAuth = true">
          <span class="btn-liquid-bg"></span>
          <span class="btn-liquid-highlight"></span>
          <span class="btn-liquid-text">
            <svg viewBox="0 0 24 24" fill="currentColor" width="18" height="18"><path d="M12 12c2.21 0 4-1.79 4-4s-1.79-4-4-4-4 1.79-4 4 1.79 4 4 4zm0 2c-2.67 0-8 1.34-8 4v2h16v-2c0-2.66-5.33-4-8-4z"/></svg>
            Sign in
          </span>
        </button>
      </div>
    </div>
    <div v-if="showAuth" class="auth-overlay" @click.self="showAuth = false">
      <div class="auth-glass-modal">
        <div class="modal-specular"></div>
        <button class="auth-close" @click="showAuth = false">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M18 6L6 18M6 6l12 12"/></svg>
        </button>
        <div class="auth-tabs-glass">
          <div class="tabs-track">
            <div class="tabs-slider" :style="{ transform: authMode === 'register' ? 'translateX(100%)' : 'translateX(0)' }"></div>
          </div>
          <button :class="['tab-glass', authMode === 'login' ? 'active' : '']" @click="authMode = 'login'">登录</button>
          <button :class="['tab-glass', authMode === 'register' ? 'active' : '']" @click="authMode = 'register'">注册</button>
        </div>
        <div v-if="authMode === 'login'" class="auth-form">
          <div class="glass-field">
            <label class="glass-label">用户名</label>
            <input v-model="loginForm.username" type="text" class="glass-input" placeholder="请输入用户名" @keyup.enter="doLogin" />
          </div>
          <div class="glass-field">
            <label class="glass-label">密码</label>
            <input v-model="loginForm.password" type="password" class="glass-input" placeholder="请输入密码" @keyup.enter="doLogin" />
          </div>
          <div v-if="authError" class="auth-error">{{ authError }}</div>
          <button class="btn-liquid-submit" :disabled="authLoading" @click="doLogin">
            <span class="btn-liquid-bg"></span>
            <span class="btn-liquid-highlight"></span>
            <span class="btn-liquid-text">{{ authLoading ? '登录中...' : '登 录' }}</span>
          </button>
        </div>
        <div v-if="authMode === 'register'" class="auth-form">
          <div class="glass-field">
            <label class="glass-label">用户名</label>
            <input v-model="regForm.username" type="text" class="glass-input" placeholder="2-32 个字符" />
          </div>
          <div class="glass-field">
            <label class="glass-label">邮箱 (可选)</label>
            <input v-model="regForm.email" type="email" class="glass-input" placeholder="example@mail.com" />
          </div>
          <div class="glass-field">
            <label class="glass-label">密码</label>
            <input v-model="regForm.password" type="password" class="glass-input" placeholder="至少 4 个字符" />
          </div>
          <div class="glass-field">
            <label class="glass-label">确认密码</label>
            <input v-model="regForm.confirmPw" type="password" class="glass-input" placeholder="再次输入密码" @keyup.enter="doRegister" />
          </div>
          <div v-if="authError" class="auth-error">{{ authError }}</div>
          <button class="btn-liquid-submit" :disabled="authLoading" @click="doRegister">
            <span class="btn-liquid-bg"></span>
            <span class="btn-liquid-highlight"></span>
            <span class="btn-liquid-text">{{ authLoading ? '注册中...' : '注 册' }}</span>
          </button>
        </div>

      </div>
    </div>
  </div>
</template>

<script setup>
import { ref } from 'vue'
import { useUserStore } from '../stores/userStore'

var emit = defineEmits(['enter'])
var userStore = useUserStore()

var mx = ref(-300)
var my = ref(-300)

function onMouse(e) {
  mx.value = e.clientX
  my.value = e.clientY
}

var showAuth = ref(false)
var authMode = ref('login')
var authError = ref('')
var authLoading = ref(false)
var loginForm = ref({ username: '', password: '' })
var regForm = ref({ username: '', email: '', password: '', confirmPw: '' })

function doLogin() {
  authError.value = ''
  if (!loginForm.value.username || !loginForm.value.password) {
    authError.value = '请填写用户名和密码'; return
  }
  authLoading.value = true
  userStore.login(loginForm.value.username, loginForm.value.password).then(function (d) {
    if (d.success) { showAuth.value = false; emit('enter') }
    else { authError.value = d.error || '登录失败' }
  }).catch(function (e) {
    authError.value = e.response ? e.response.data.error : '网络错误'
  }).finally(function () { authLoading.value = false })
}

function doRegister() {
  authError.value = ''
  var f = regForm.value
  if (!f.username || !f.password) { authError.value = '请填写用户名和密码'; return }
  if (f.password !== f.confirmPw) { authError.value = '两次密码不一致'; return }
  if (f.password.length < 4) { authError.value = '密码长度至少 4 个字符'; return }
  authLoading.value = true
  userStore.register(f.username, f.password, f.email).then(function (d) {
    if (d.success) { showAuth.value = false; emit('enter') }
    else { authError.value = d.error || '注册失败' }
  }).catch(function (e) {
    authError.value = e.response ? e.response.data.error : '网络错误'
  }).finally(function () { authLoading.value = false })
}
</script>

<style scoped>
.landing {
  position: fixed; inset: 0; z-index: 9999;
  display: flex; align-items: center; justify-content: center;
  background: linear-gradient(160deg, #f0f4ff 0%, #e8eeff 30%, #f5f0ff 60%, #eef8ff 100%);
  overflow: hidden;
}
.dot-grid {
  position: absolute; inset: 0; z-index: 0;
  background-image: radial-gradient(circle, rgba(99,102,241,.18) 1px, transparent 1px);
  background-size: 24px 24px;
}

.mouse-glow {
  position: absolute; z-index: 1; pointer-events: none;
  width: 600px; height: 600px; border-radius: 50%;
  background: radial-gradient(circle, rgba(99,102,241,.07) 0%, rgba(139,92,246,.04) 30%, transparent 70%);
  transform: translate(-50%, -50%);
  transition: left .18s ease-out, top .18s ease-out;
}

.landing-content {
  position: relative; z-index: 5;
  text-align: center; max-width: 640px; padding: 0 24px;
}

.landing-badge {
  display: inline-flex; align-items: center; gap: 8px;
  padding: 6px 20px; border-radius: 50px;
  background: rgba(255,255,255,.45);
  backdrop-filter: blur(12px); -webkit-backdrop-filter: blur(12px);
  border: 1px solid rgba(255,255,255,.5);
  font-size: .72rem; font-weight: 600; color: #6366f1;
  letter-spacing: 2px; text-transform: uppercase;
  margin-bottom: 28px; animation: fadeUp .5s ease both;
  box-shadow: 0 2px 8px rgba(99,102,241,.06), inset 0 1px 0 rgba(255,255,255,.7);
}

.badge-dot {
  width: 6px; height: 6px; border-radius: 50%; background: #6366f1;
  animation: pulseDot 2s ease infinite;
}
@keyframes pulseDot { 0%,100%{box-shadow:0 0 0 0 rgba(99,102,241,.4)} 50%{box-shadow:0 0 0 8px rgba(99,102,241,0)} }

.landing-title {
  font-family: 'Outfit','Noto Sans SC',sans-serif;
  font-size: clamp(2.6rem,6.5vw,4.5rem);
  font-weight: 800; line-height: 1.08; color: #1e293b;
  margin-bottom: 20px; animation: fadeUp .6s ease both;
}

.landing-sub {
  font-size: clamp(.95rem,1.6vw,1.12rem); color: #475569;
  max-width: 500px; margin: 0 auto 40px; line-height: 1.8;
  animation: fadeUp .7s ease both;
}

.landing-actions {
  display: flex; gap: 16px; justify-content: center; flex-wrap: wrap;
  animation: fadeUp .8s ease both;
}

.btn-liquid-primary {
  position: relative; display: inline-flex; align-items: center;
  padding: 0; border: none; cursor: pointer; border-radius: 26px;
  overflow: hidden; outline: none;
  transition: transform .3s cubic-bezier(.4,0,.2,1), box-shadow .3s;
}

.btn-liquid-primary .btn-liquid-bg {
  position: absolute; inset: 0;
  background: linear-gradient(135deg, #6366f1 0%, #818cf8 50%, #6366f1 100%);
  background-size: 200% 200%;
  animation: gradShift 4s ease infinite;
  border-radius: 26px;
}

.btn-liquid-primary .btn-liquid-highlight {
  position: absolute; top: 0; left: 0; right: 0; height: 55%;
  background: linear-gradient(180deg, rgba(255,255,255,.3) 0%, rgba(255,255,255,0) 100%);
  border-radius: 26px 26px 50% 50%;
  pointer-events: none;
}

.btn-liquid-primary .btn-liquid-text {
  position: relative; z-index: 2;
  display: inline-flex; align-items: center; gap: 10px;
  padding: 15px 44px; color: #fff;
  font-family: 'Outfit','Noto Sans SC',sans-serif;
  font-size: 1.05rem; font-weight: 600;
}

.btn-liquid-primary .btn-liquid-text svg { width: 18px; height: 18px; }

.btn-liquid-primary:hover {
  transform: translateY(-3px) scale(1.02);
  box-shadow: 0 8px 32px rgba(99,102,241,.3), 0 0 0 1px rgba(99,102,241,.15);
}

.btn-liquid-glass {
  position: relative; display: inline-flex; align-items: center;
  padding: 0; border: none; cursor: pointer; border-radius: 26px;
  overflow: hidden; outline: none;
  transition: transform .3s cubic-bezier(.4,0,.2,1), box-shadow .3s;
}

.btn-liquid-glass .btn-liquid-bg {
  position: absolute; inset: 0;
  background: rgba(255,255,255,.4);
  backdrop-filter: blur(20px); -webkit-backdrop-filter: blur(20px);
  border-radius: 26px;
  border: 1px solid rgba(255,255,255,.55);
  box-shadow: inset 0 1px 0 rgba(255,255,255,.6), inset 0 -1px 0 rgba(0,0,0,.03);
}

.btn-liquid-glass .btn-liquid-highlight {
  position: absolute; top: 0; left: 0; right: 0; height: 50%;
  background: linear-gradient(180deg, rgba(255,255,255,.45) 0%, rgba(255,255,255,0) 100%);
  border-radius: 26px 26px 50% 50%;
  pointer-events: none;
}

.btn-liquid-glass .btn-liquid-text {
  position: relative; z-index: 2;
  display: inline-flex; align-items: center; gap: 10px;
  padding: 15px 40px; color: #475569;
  font-family: 'Outfit','Noto Sans SC',sans-serif;
  font-size: 1.05rem; font-weight: 600;
}

.btn-liquid-glass .btn-liquid-text svg { width: 18px; height: 18px; }

.btn-liquid-glass:hover {
  transform: translateY(-3px) scale(1.02);
  box-shadow: 0 8px 28px rgba(99,102,241,.1), 0 0 0 1px rgba(99,102,241,.12);
}

.btn-liquid-glass:hover .btn-liquid-text { color: #6366f1; }

@keyframes gradShift { 0%{background-position:0 50%} 50%{background-position:100% 50%} 100%{background-position:0 50%} }

.auth-overlay {
  position: fixed; inset: 0; z-index: 10000;
  background: rgba(15,23,42,.2);
  backdrop-filter: blur(8px); -webkit-backdrop-filter: blur(8px);
  display: flex; align-items: center; justify-content: center;
  animation: fadeIn .25s ease;
}
@keyframes fadeIn { from{opacity:0} to{opacity:1} }

.auth-glass-modal {
  position: relative;
  width: 100%; max-width: 420px;
  background: rgba(255, 255, 255, .45);
  backdrop-filter: blur(40px) saturate(1.4);
  -webkit-backdrop-filter: blur(40px) saturate(1.4);
  border: 1px solid rgba(255, 255, 255, .55);
  border-radius: 28px;
  padding: 36px 32px 32px;
  box-shadow:
    0 20px 60px rgba(99,102,241,.08),
    0 8px 24px rgba(0,0,0,.06),
    inset 0 1px 0 rgba(255,255,255,.7),
    inset 0 -1px 0 rgba(0,0,0,.02);
  animation: modalIn .35s cubic-bezier(.4,0,.2,1) both;
  overflow: hidden;
}

.modal-specular {
  position: absolute; top: 0; left: 0; right: 0; height: 120px;
  background: linear-gradient(180deg,
    rgba(255,255,255,.5) 0%,
    rgba(255,255,255,.15) 40%,
    transparent 100%
  );
  border-radius: 28px 28px 50% 50%;
  pointer-events: none;
  z-index: 0;
}

@keyframes modalIn {
  from { opacity: 0; transform: translateY(24px) scale(0.96); }
  to   { opacity: 1; transform: translateY(0) scale(1); }
}

.auth-close {
  position: absolute; top: 14px; right: 14px; z-index: 3;
  width: 34px; height: 34px; border-radius: 10px;
  background: rgba(255,255,255,.3);
  backdrop-filter: blur(8px); -webkit-backdrop-filter: blur(8px);
  border: 1px solid rgba(255,255,255,.4);
  cursor: pointer; display: flex; align-items: center; justify-content: center;
  color: #64748b; transition: all .2s;
}
.auth-close:hover { background: rgba(255,255,255,.6); color: #334155; }
.auth-close svg { width: 16px; height: 16px; }
.auth-tabs-glass {
  position: relative; z-index: 2;
  display: flex; margin-bottom: 24px;
  background: rgba(255,255,255,.3);
  backdrop-filter: blur(8px); -webkit-backdrop-filter: blur(8px);
  border: 1px solid rgba(255,255,255,.4);
  border-radius: 14px; padding: 3px;
  box-shadow: inset 0 1px 0 rgba(255,255,255,.5);
}

.tabs-track {
  position: absolute; top: 3px; left: 3px;
  width: calc(50% - 3px); height: calc(100% - 6px);
  pointer-events: none;
}

.tabs-slider {
  width: 100%; height: 100%; border-radius: 12px;
  background: rgba(255,255,255,.65);
  backdrop-filter: blur(6px); -webkit-backdrop-filter: blur(6px);
  border: 1px solid rgba(255,255,255,.6);
  box-shadow: 0 2px 8px rgba(0,0,0,.04), inset 0 1px 0 rgba(255,255,255,.8);
  transition: transform .3s cubic-bezier(.4,0,.2,1);
}

.tab-glass {
  flex: 1; padding: 10px 0; border-radius: 12px;
  font-family: 'Noto Sans SC',sans-serif;
  font-size: .92rem; font-weight: 600;
  cursor: pointer; border: none; background: transparent;
  color: #94a3b8; transition: color .25s;
  position: relative; z-index: 2;
}
.tab-glass.active { color: #6366f1; }
.auth-form {
  position: relative; z-index: 2;
  display: flex; flex-direction: column; gap: 16px;
}

.glass-field { display: flex; flex-direction: column; gap: 5px; }

.glass-label { font-size: .8rem; font-weight: 600; color: #475569; }

.glass-input {
  padding: 12px 16px; border-radius: 14px;
  background: rgba(255,255,255,.4);
  backdrop-filter: blur(6px); -webkit-backdrop-filter: blur(6px);
  border: 1px solid rgba(255,255,255,.5);
  font-family: 'Noto Sans SC',sans-serif;
  font-size: .92rem; color: #1e293b;
  transition: all .25s; outline: none;
  box-shadow: inset 0 1px 0 rgba(255,255,255,.5), 0 1px 3px rgba(0,0,0,.03);
}
.glass-input:focus {
  border-color: rgba(99,102,241,.4);
  background: rgba(255,255,255,.6);
  box-shadow: 0 0 0 3px rgba(99,102,241,.1), inset 0 1px 0 rgba(255,255,255,.6);
}
.glass-input::placeholder { color: #b0bec5; }

.auth-error {
  text-align: center; font-size: .84rem; color: #dc2626;
  padding: 8px 14px; border-radius: 12px;
  background: rgba(254,226,226,.5);
  backdrop-filter: blur(4px); -webkit-backdrop-filter: blur(4px);
  border: 1px solid rgba(254,226,226,.6);
}
.btn-liquid-submit {
  position: relative; display: flex; align-items: center; justify-content: center;
  padding: 0; border: none; cursor: pointer; border-radius: 14px;
  overflow: hidden; outline: none; margin-top: 4px;
  transition: transform .3s, box-shadow .3s;
}

.btn-liquid-submit .btn-liquid-bg {
  position: absolute; inset: 0;
  background: linear-gradient(135deg, #6366f1 0%, #818cf8 50%, #6366f1 100%);
  background-size: 200% 200%;
  animation: gradShift 4s ease infinite;
  border-radius: 14px;
}

.btn-liquid-submit .btn-liquid-highlight {
  position: absolute; top: 0; left: 0; right: 0; height: 55%;
  background: linear-gradient(180deg, rgba(255,255,255,.25) 0%, rgba(255,255,255,0) 100%);
  border-radius: 14px 14px 50% 50%;
  pointer-events: none;
}

.btn-liquid-submit .btn-liquid-text {
  position: relative; z-index: 2;
  padding: 13px 0; width: 100%;
  color: #fff; font-family: 'Noto Sans SC',sans-serif;
  font-size: 1rem; font-weight: 600; text-align: center;
}

.btn-liquid-submit:hover:not(:disabled) {
  transform: translateY(-2px);
  box-shadow: 0 6px 24px rgba(99,102,241,.3);
}
.btn-liquid-submit:disabled { opacity: .5; cursor: not-allowed; }

@keyframes fadeUp { from{opacity:0;transform:translateY(20px)} to{opacity:1;transform:translateY(0)} }

@media (max-width: 480px) {
  .auth-glass-modal { margin: 16px; padding: 28px 20px 24px; border-radius: 22px; }
}
</style>