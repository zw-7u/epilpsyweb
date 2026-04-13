<template>
  <footer class="site-footer">
    <div class="footer-inner">
      <div class="footer-brand">
        <span class="footer-logo">&#128200;</span>
        <span class="footer-name">安脑守护 - 癫痫脑电预测系统</span>
      </div>
      <div class="footer-tech">
        基于 TCI-Net 时序因果推理网络 &middot; Vue 3 + Flask + PyTorch
      </div>
      <div class="footer-copy">&copy; 2026 安脑守护团队</div>
    </div>
  </footer>
</template>

<style scoped>
.site-footer {
  background: var(--bg-card, #fff);
  border-top: 1px solid var(--border, #e2e8f0);
  padding: 32px clamp(16px, 5vw, 56px);
  margin-top: 40px;
}
.footer-inner {
  max-width: 1200px;
  margin: 0 auto;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 10px;
  text-align: center;
}
.footer-brand {
  display: flex;
  align-items: center;
  gap: 10px;
  font-family: var(--f-display);
  font-size: 1rem;
  font-weight: 700;
  color: var(--txt);
}
.footer-logo { font-size: 1.4rem; }
.footer-tech { font-size: .82rem; color: var(--txt-dim); }
.footer-copy { font-size: .78rem; color: var(--txt-dim); }
</style>
