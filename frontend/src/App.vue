<template>
  <LandingPage
    v-if="!entered"
    @enter="enterMain"
  />

  <template v-if="entered">
    <UserAvatar />
    <ParticleBg />
    <div class="scroll-root">
      <HeroSection />
      <FileManager />
      <PreprocessSection />
      <PredictSection />
      <SiteFooter />
    </div>
  </template>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { useUserStore } from './stores/userStore'

import LandingPage from './components/LandingPage.vue'
import UserAvatar from './components/UserAvatar.vue'
import HeroSection from './components/HeroSection.vue'
import FileManager from './components/FileManager.vue'
import PreprocessSection from './components/PreprocessSection.vue'
import PredictSection from './components/PredictSection.vue'
import ParticleBg from './components/ParticleBg.vue'

var userStore = useUserStore()
var entered = ref(false)

function enterMain() {
  entered.value = true
}

onMounted(function () {
  if (userStore.token) {
    userStore.fetchMe().then(function (user) {
      if (user) {
        entered.value = true
      }
    })
  }
})
</script>

<style scoped>
.scroll-root {
  position: relative;
  z-index: 1;
}
</style>