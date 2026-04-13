import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import axios from 'axios'

export var useUserStore = defineStore('user', function () {
  var token = ref(localStorage.getItem('eeg_token') || '')
  var user = ref(JSON.parse(localStorage.getItem('eeg_user') || 'null'))

  var isLoggedIn = computed(function () {
    return !!token.value && !!user.value
  })

  var username = computed(function () {
    return user.value ? user.value.username : ''
  })

  var avatarColor = computed(function () {
    return user.value ? user.value.avatar_color : '#6366f1'
  })

  var avatarInitial = computed(function () {
    var name = username.value
    if (!name) return '?'
    return name.charAt(0).toUpperCase()
  })
  var authHeader = computed(function () {
    if (!token.value) return {}
    return { Authorization: 'Bearer ' + token.value }
  })
  function saveToStorage() {
    localStorage.setItem('eeg_token', token.value)
    localStorage.setItem('eeg_user', JSON.stringify(user.value))
  }

  function clearStorage() {
    localStorage.removeItem('eeg_token')
    localStorage.removeItem('eeg_user')
  }

  function register(username, password, email) {
    return axios.post('/api/auth/register', {
      username: username,
      password: password,
      email: email || ''
    }).then(function (res) {
      var d = res.data
      if (d.success) {
        token.value = d.token
        user.value = d.user
        saveToStorage()
      }
      return d
    })
  }

  function login(usernameInput, password) {
    return axios.post('/api/auth/login', {
      username: usernameInput,
      password: password
    }).then(function (res) {
      var d = res.data
      if (d.success) {
        token.value = d.token
        user.value = d.user
        saveToStorage()
      }
      return d
    })
  }

  function logout() {
    token.value = ''
    user.value = null
    clearStorage()
  }

  function fetchMe() {
    if (!token.value) return Promise.resolve(null)
    return axios.get('/api/auth/me', {
      headers: { Authorization: 'Bearer ' + token.value }
    }).then(function (res) {
      if (res.data.success) {
        user.value = res.data.user
        saveToStorage()
        return res.data.user
      } else {
        logout()
        return null
      }
    }).catch(function () {
      logout()
      return null
    })
  }

  return {
    token, user, isLoggedIn, username, avatarColor, avatarInitial, authHeader,
    register, login, logout, fetchMe
  }
})
