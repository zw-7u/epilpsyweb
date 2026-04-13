<template>
  <div class="avatar-wrap">
    <button v-if="!userStore.isLoggedIn" class="login-btn" @click="showAuth = true">
      <svg viewBox="0 0 24 24" fill="currentColor"><path d="M12 12c2.21 0 4-1.79 4-4s-1.79-4-4-4-4 1.79-4 4 1.79 4 4 4zm0 2c-2.67 0-8 1.34-8 4v2h16v-2c0-2.66-5.33-4-8-4z"/></svg>
      登录
    </button>

    <button v-if="userStore.isLoggedIn" class="avatar-btn" @click="menuOpen = !menuOpen">
      <div class="avatar-circle" :style="{ background: userStore.avatarColor }">
        {{ userStore.avatarInitial }}
      </div>
    </button>
    <div v-if="userStore.isLoggedIn && menuOpen" class="avatar-menu" @click.stop>
      <div class="menu-header">
        <div class="menu-avatar" :style="{ background: userStore.avatarColor }">
          {{ userStore.avatarInitial }}
        </div>
        <div class="menu-info">
          <div class="menu-name">{{ userStore.username }}</div>
          <div class="menu-uid">UID: {{ userStore.user.uid }}</div>
        </div>
      </div>

      <div class="menu-divider"></div>

      <button class="menu-item" @click="openHistory">
        <svg viewBox="0 0 24 24" fill="currentColor"><path d="M13 3a9 9 0 00-9 9H1l3.89 3.89.07.14L9 12H6c0-3.87 3.13-7 7-7s7 3.13 7 7-3.13 7-7 7c-1.93 0-3.68-.79-4.94-2.06l-1.42 1.42A8.954 8.954 0 0013 21a9 9 0 000-18zm-1 5v5l4.28 2.54.72-1.21-3.5-2.08V8H12z"/></svg>
        上传历史
        <span class="menu-badge" v-if="historyCount > 0">{{ historyCount }}</span>
      </button>

      <button class="menu-item logout" @click="doLogout">
        <svg viewBox="0 0 24 24" fill="currentColor"><path d="M17 7l-1.41 1.41L18.17 11H8v2h10.17l-2.58 2.58L17 17l5-5zM4 5h8V3H4c-1.1 0-2 .9-2 2v14c0 1.1.9 2 2 2h8v-2H4V5z"/></svg>
        退出登录
      </button>
    </div>
    <div v-if="userStore.isLoggedIn && menuOpen" class="menu-backdrop" @click="menuOpen = false"></div>
    <div v-if="userStore.isLoggedIn && historyOpen" class="history-overlay" @click.self="historyOpen = false">
      <div class="history-drawer">
        <div class="drawer-header">
          <h3 class="drawer-title">上传历史记录</h3>
          <button class="drawer-close" @click="historyOpen = false">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M18 6L6 18M6 6l12 12"/></svg>
          </button>
        </div>
        <div v-if="historyLoading" class="drawer-loading">加载中...</div>
        <div v-else-if="historyList.length === 0" class="drawer-empty">
          <svg viewBox="0 0 24 24" fill="#cbd5e1" style="width:48px;height:48px;margin-bottom:12px"><path d="M14 2H6c-1.1 0-1.99.9-1.99 2L4 20c0 1.1.89 2 1.99 2H18c1.1 0 2-.9 2-2V8l-6-6zm2 16H8v-2h8v2zm0-4H8v-2h8v2zm-3-5V3.5L18.5 9H13z"/></svg>
          <div>暂无上传记录</div>
        </div>
        <div v-else class="drawer-list">
          <div
            v-for="(rec, i) in historyList"
            :key="rec.file_id"
            class="history-card"
          >
            <div class="hc-main">
              <div class="hc-top">
                <span class="hc-filename">{{ rec.filename }}</span>
                <span class="hc-format">.{{ rec.file_format }}</span>
              </div>
              <div class="hc-meta">
                <span>{{ rec.upload_time_str }}</span>
                <span>{{ rec.file_size_str }}</span>
                <span v-if="rec.num_channels > 0">{{ rec.num_channels }} 导联</span>
                <span v-if="rec.duration_sec > 0">{{ rec.duration_sec.toFixed(1) }}s</span>
              </div>
              <div class="hc-tags">
                <span v-if="rec.preprocess_done" class="hc-tag tag-done">已预处理</span>
                <span v-else class="hc-tag tag-wait">未预处理</span>
                <span v-if="rec.predict_done" class="hc-tag" :class="rec.is_seizure ? 'tag-danger' : 'tag-safe'">
                  {{ rec.is_seizure ? '癫痫风险' : '正常' }}
                  {{ rec.seizure_prob >= 0 ? ' ' + (rec.seizure_prob * 100).toFixed(1) + '%' : '' }}
                </span>
                <span v-else-if="rec.preprocess_done" class="hc-tag tag-wait">未预测</span>
              </div>
            </div>
            <button class="hc-del" @click="deleteRecord(rec.file_id, i)" title="删除记录">
              <svg viewBox="0 0 24 24" fill="currentColor"><path d="M6 19c0 1.1.9 2 2 2h8c1.1 0 2-.9 2-2V7H6v12zM19 4h-3.5l-1-1h-5l-1 1H5v2h14V4z"/></svg>
            </button>
          </div>
        </div>
        <div v-if="historyTotal > historyPageSize" class="drawer-pagination">
          <button :disabled="historyPage <= 1" @click="loadHistory(historyPage - 1)">上一页</button>
          <span>{{ historyPage }} / {{ Math.ceil(historyTotal / historyPageSize) }}</span>
          <button :disabled="historyPage * historyPageSize >= historyTotal" @click="loadHistory(historyPage + 1)">下一页</button>
        </div>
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
          <button class="btn-auth-submit" :disabled="authLoading" @click="doLogin">
            {{ authLoading ? '登录中...' : '登 录' }}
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
          <button class="btn-auth-submit" :disabled="authLoading" @click="doRegister">
            {{ authLoading ? '注册中...' : '注 册' }}
          </button>
        </div>
      </div>
    </div>

  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import axios from 'axios'
import { useUserStore } from '../stores/userStore'

var userStore = useUserStore()

var menuOpen = ref(false)
var historyOpen = ref(false)
var historyLoading = ref(false)
var historyList = ref([])
var historyTotal = ref(0)
var historyPage = ref(1)
var historyPageSize = 20
var historyCount = ref(0)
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
    if (d.success) {
      showAuth.value = false
      loginForm.value = { username: '', password: '' }
      fetchHistoryCount()
    } else {
      authError.value = d.error || '登录失败'
    }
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
    if (d.success) {
      showAuth.value = false
      regForm.value = { username: '', email: '', password: '', confirmPw: '' }
      fetchHistoryCount()
    } else {
      authError.value = d.error || '注册失败'
    }
  }).catch(function (e) {
    authError.value = e.response ? e.response.data.error : '网络错误'
  }).finally(function () { authLoading.value = false })
}
function fetchHistoryCount() {
  if (!userStore.isLoggedIn) return
  axios.get('/api/history', {
    headers: userStore.authHeader,
    params: { page: 1, page_size: 1 }
  }).then(function (res) {
    if (res.data.success) {
      historyCount.value = res.data.total
    }
  }).catch(function () {})
}

function loadHistory(page) {
  historyLoading.value = true
  historyPage.value = page || 1
  axios.get('/api/history', {
    headers: userStore.authHeader,
    params: { page: historyPage.value, page_size: historyPageSize }
  }).then(function (res) {
    if (res.data.success) {
      historyList.value = res.data.records
      historyTotal.value = res.data.total
    }
  }).catch(function () {}).finally(function () {
    historyLoading.value = false
  })
}
function openHistory() {
  menuOpen.value = false
  historyOpen.value = true
  loadHistory(1)
}

function deleteRecord(fileId, index) {
  axios.delete('/api/history/' + fileId, {
    headers: userStore.authHeader
  }).then(function (res) {
    if (res.data.success) {
      historyList.value.splice(index, 1)
      historyTotal.value = Math.max(0, historyTotal.value - 1)
      historyCount.value = Math.max(0, historyCount.value - 1)
    }
  }).catch(function () {})
}

function doLogout() {
  menuOpen.value = false
  userStore.logout()
}

onMounted(function () {
  fetchHistoryCount()
})
</script>

<style scoped>
.avatar-wrap {
  position: fixed; top: 16px; right: 20px; z-index: 999;
}

.avatar-btn {
  background: none; border: none; cursor: pointer; padding: 0;
}

.avatar-circle {
  width: 40px; height: 40px; border-radius: 50%;
  display: flex; align-items: center; justify-content: center;
  color: #fff; font-weight: 700; font-size: 1rem;
  font-family: 'Outfit', 'Noto Sans SC', sans-serif;
  box-shadow: 0 2px 10px rgba(0,0,0,.12);
  transition: transform .2s, box-shadow .2s;
}

.avatar-btn:hover .avatar-circle {
  transform: scale(1.08);
  box-shadow: 0 4px 16px rgba(0,0,0,.18);
}

.avatar-menu {
  position: absolute; top: 50px; right: 0;
  width: 240px;
  background: rgba(255,255,255,.92);
  backdrop-filter: blur(20px); -webkit-backdrop-filter: blur(20px);
  border: 1px solid rgba(99,102,241,.1);
  border-radius: 14px;
  box-shadow: 0 10px 40px rgba(0,0,0,.12);
  padding: 12px 8px;
  animation: fadeUp .2s ease;
  z-index: 1001;
}

.menu-backdrop {
  position: fixed; inset: 0; z-index: 1000;
}

.menu-header {
  display: flex; align-items: center; gap: 10px;
  padding: 8px 10px 12px;
}

.menu-avatar {
  width: 36px; height: 36px; border-radius: 50%;
  display: flex; align-items: center; justify-content: center;
  color: #fff; font-weight: 700; font-size: .92rem; flex-shrink: 0;
}

.menu-info { min-width: 0; }
.menu-name { font-weight: 600; font-size: .88rem; color: #1e293b; }
.menu-uid { font-size: .7rem; color: #94a3b8; font-family: 'JetBrains Mono', monospace; }

.menu-divider { height: 1px; background: #f1f5f9; margin: 4px 10px 8px; }

.menu-item {
  display: flex; align-items: center; gap: 10px;
  width: 100%; padding: 10px 12px; border-radius: 8px;
  background: none; border: none; cursor: pointer;
  font-family: 'Noto Sans SC', sans-serif;
  font-size: .88rem; color: #475569; transition: background .15s;
  text-align: left;
}
.menu-item:hover { background: #f1f5f9; }
.menu-item svg { width: 18px; height: 18px; flex-shrink: 0; color: #94a3b8; }

.menu-item.logout { color: #dc2626; }
.menu-item.logout svg { color: #dc2626; }
.menu-item.logout:hover { background: #fee2e2; }

.menu-badge {
  margin-left: auto; padding: 1px 7px; border-radius: 10px;
  background: #6366f1; color: #fff; font-size: .68rem; font-weight: 600;
}

.history-overlay {
  position: fixed; inset: 0; z-index: 10000;
  background: rgba(15,23,42,.3);
  backdrop-filter: blur(4px); -webkit-backdrop-filter: blur(4px);
  display: flex; justify-content: flex-end;
}

.history-drawer {
  width: 420px; max-width: 90vw; height: 100%;
  background: #fff; box-shadow: -8px 0 40px rgba(0,0,0,.1);
  display: flex; flex-direction: column;
  animation: slideIn .3s ease;
}

@keyframes slideIn { from { transform: translateX(100%); } to { transform: translateX(0); } }

.drawer-header {
  display: flex; align-items: center; justify-content: space-between;
  padding: 20px 20px 16px; border-bottom: 1px solid #f1f5f9;
}

.drawer-title {
  font-family: 'Outfit', 'Noto Sans SC', sans-serif;
  font-size: 1.1rem; font-weight: 700; color: #1e293b;
}

.drawer-close {
  width: 32px; height: 32px; border-radius: 8px;
  background: none; border: none; cursor: pointer;
  display: flex; align-items: center; justify-content: center;
  color: #94a3b8; transition: all .2s;
}
.drawer-close:hover { background: #f1f5f9; color: #475569; }
.drawer-close svg { width: 18px; height: 18px; }

.drawer-loading, .drawer-empty {
  flex: 1; display: flex; flex-direction: column;
  align-items: center; justify-content: center;
  color: #94a3b8; font-size: .9rem;
}

.drawer-list {
  flex: 1; overflow-y: auto; padding: 12px 16px;
  display: flex; flex-direction: column; gap: 10px;
}

.history-card {
  display: flex; align-items: flex-start; gap: 10px;
  padding: 14px; border-radius: 12px; border: 1px solid #f1f5f9;
  background: #fafcff; transition: border-color .2s;
}
.history-card:hover { border-color: #e2e8f0; }

.hc-main { flex: 1; min-width: 0; }

.hc-top { display: flex; align-items: center; gap: 6px; margin-bottom: 4px; }
.hc-filename {
  font-weight: 600; font-size: .88rem; color: #1e293b;
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}
.hc-format { font-size: .72rem; color: #6366f1; font-weight: 600; }

.hc-meta {
  display: flex; flex-wrap: wrap; gap: 8px;
  font-size: .72rem; color: #94a3b8; margin-bottom: 6px;
}

.hc-tags { display: flex; flex-wrap: wrap; gap: 5px; }
.hc-tag {
  padding: 2px 8px; border-radius: 6px;
  font-size: .68rem; font-weight: 600;
}
.tag-done { background: #dbeafe; color: #2563eb; }
.tag-wait { background: #f1f5f9; color: #94a3b8; }
.tag-safe { background: #dcfce7; color: #16a34a; }
.tag-danger { background: #fee2e2; color: #dc2626; }

.hc-del {
  background: none; border: none; cursor: pointer;
  color: #cbd5e1; transition: color .2s; padding: 4px; flex-shrink: 0;
}
.hc-del:hover { color: #ef4444; }
.hc-del svg { width: 18px; height: 18px; }

.drawer-pagination {
  display: flex; align-items: center; justify-content: center; gap: 16px;
  padding: 12px; border-top: 1px solid #f1f5f9;
  font-size: .82rem; color: #475569;
}
.drawer-pagination button {
  padding: 6px 14px; border-radius: 8px; border: 1px solid #e2e8f0;
  background: #fff; cursor: pointer; font-size: .8rem; color: #475569;
  transition: all .2s;
}
.drawer-pagination button:hover:not(:disabled) { background: #f1f5f9; border-color: #cbd5e1; }
.drawer-pagination button:disabled { opacity: .4; cursor: not-allowed; }

@keyframes fadeUp { from { opacity: 0; transform: translateY(12px); } to { opacity: 1; transform: translateY(0); } }

.login-btn {
  display: inline-flex; align-items: center; gap: 7px;
  padding: 9px 20px; border-radius: 22px;
  background: rgba(255,255,255,.45);
  backdrop-filter: blur(16px); -webkit-backdrop-filter: blur(16px);
  border: 1px solid rgba(255,255,255,.55);
  font-family: 'Noto Sans SC', 'Outfit', sans-serif;
  font-size: .88rem; font-weight: 600; color: #475569;
  cursor: pointer; transition: all .3s cubic-bezier(.4,0,.2,1);
  box-shadow: 0 2px 10px rgba(0,0,0,.06), inset 0 1px 0 rgba(255,255,255,.7);
}
.login-btn svg { width: 18px; height: 18px; color: #6366f1; }
.login-btn:hover {
  background: rgba(255,255,255,.65); color: #6366f1;
  border-color: rgba(99,102,241,.2);
  box-shadow: 0 4px 16px rgba(99,102,241,.1), inset 0 1px 0 rgba(255,255,255,.8);
  transform: translateY(-1px);
}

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
  pointer-events: none; z-index: 0;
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

.btn-auth-submit {
  padding: 12px 0; border-radius: 14px;
  background: linear-gradient(135deg, #6366f1 0%, #818cf8 50%, #6366f1 100%);
  background-size: 200% 200%;
  animation: gradShift 4s ease infinite;
  color: #fff; border: none;
  font-family: 'Noto Sans SC',sans-serif;
  font-size: 1rem; font-weight: 600; cursor: pointer;
  transition: all .3s; margin-top: 4px;
  box-shadow: 0 2px 12px rgba(99,102,241,.2);
  position: relative; overflow: hidden;
}
.btn-auth-submit:hover:not(:disabled) {
  transform: translateY(-2px);
  box-shadow: 0 6px 24px rgba(99,102,241,.3);
}
.btn-auth-submit:disabled { opacity: .5; cursor: not-allowed; }

@keyframes gradShift { 0%{background-position:0 50%} 50%{background-position:100% 50%} 100%{background-position:0 50%} }

@media (max-width: 480px) {
  .auth-glass-modal { margin: 16px; padding: 28px 20px 24px; border-radius: 22px; }
}
</style>