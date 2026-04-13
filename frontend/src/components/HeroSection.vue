<template>
  <section class="hero">
    <div class="hero-top">
      <div class="badge">DEEP LEARNING · BRAIN NETWORK · KNOWLEDGE DISTILLATION</div>
      <h1 class="title">安脑守护——癫痫脑电预测系统</h1>
      <p class="subtitle">
        基于 TCI-Net 深度学习架构，结合因果图学习与知识蒸馏技术，<br/>
        对脑电信号进行自动预处理与癫痫预测。
      </p>
      <div class="actions">
        <button class="btn-primary" @click="go('preprocess')"> EEG 预处理</button>
        <button class="btn-primary" @click="go('predict')"> 预测分析</button>
      </div>
    </div>
    <div class="stats-grid">
      <div
        v-for="(s, i) in stats"
        :key="i"
        class="stat-card"
        :style="{ animationDelay: i * 0.1 + 's' }"
      >
        <span class="stat-icon">{{ s.ico }}</span>
        <span class="stat-value">{{ s.val }}</span>
        <span class="stat-label">{{ s.lab }}</span>
      </div>
    </div>
    <h2 class="section-title">预测流程</h2>
    <p class="section-desc">从数据上传到结果输出，全自动化处理链路</p>
    <div class="flow-grid">
      <div v-for="(f, i) in flow" :key="i" class="flow-card">
        <div class="flow-icon">{{ f.ico }}</div>
        <div class="flow-name">{{ f.name }}</div>
        <div class="flow-desc">{{ f.desc }}</div>
        <span v-if="i < flow.length - 1" class="flow-arrow">→</span>
      </div>
    </div>
    <h2 class="section-title">系统优势</h2>
    <p class="section-desc">先进技术栈与工程实践的深度融合</p>
    <div class="adv-grid">
      <div
        v-for="(a, i) in advs"
        :key="i"
        class="adv-card"
        :style="{ animationDelay: i * 0.07 + 's' }"
      >
        <div class="adv-icon">{{ a.ico }}</div>
        <h3 class="adv-title">{{ a.tit }}</h3>
        <p class="adv-text">{{ a.txt }}</p>
      </div>
    </div>
    <h2 class="section-title">TCI-Net 模型架构</h2>
    <p class="section-desc">Teacher-Student 因果推理网络，支持单导联推理</p>
    <div class="arch-tabs">
      <button
        :class="['tab-btn', archTab === 'teacher' ? 'active' : '']"
        @click="archTab = 'teacher'"
      > Teacher Model (Multi-Lead)</button>
      <button
        :class="['tab-btn', archTab === 'student' ? 'active' : '']"
        @click="archTab = 'student'"
      > Student Model (Single-Lead)</button>
    </div>
    <div v-if="archTab === 'teacher'" class="arch-card">
      <div class="arch-input-label">
        输入: X<sub>multi</sub> ∈ ℝ<sup>B×23×T</sup> (23-channel EEG)
      </div>
      <div class="pipe-row">
        <div
          v-for="(b, i) in teacherPipe"
          :key="i"
          class="pipe-block"
          :style="{
            borderColor: b.c,
            background: b.bg
          }"
        >
          <div class="pipe-name" :style="{ color: b.c }">{{ b.name }}</div>
          <div class="pipe-sub">{{ b.sub }}</div>
        </div>
      </div>
    </div>
    <div v-if="archTab === 'student'" class="arch-card">
      <div class="arch-input-label">
        输入: X<sub>single</sub> ∈ ℝ<sup>B×1×T</sup> (Single-lead EEG)
      </div>
      <div class="pipe-row">
        <div
          v-for="(b, i) in studentPipe"
          :key="i"
          class="pipe-block"
          :style="{
            borderColor: b.c,
            background: b.bg
          }"
        >
          <div class="pipe-name" :style="{ color: b.c }">{{ b.name }}</div>
          <div class="pipe-sub">{{ b.sub }}</div>
        </div>
      </div>
      <div class="loss-row">
        <span
          v-for="l in losses"
          :key="l.n"
          class="loss-tag"
          :style="{ color: l.c, borderColor: l.c, background: l.bg }"
        >
          <b>{{ l.n }}</b> · {{ l.d }}
        </span>
      </div>
    </div>
    <div class="detail-toggle-wrap">
      <button class="btn-detail" @click="showArchDetail = !showArchDetail">
        {{ showArchDetail ? '🔼 收起架构详情' : '🔽 点击查看架构详情' }}
      </button>
    </div>

    <div v-if="showArchDetail" class="arch-detail-card">
      <h3 class="detail-title">网络层详细说明</h3>
      <p class="detail-note">
        以下以 Student Model 为例，详细描述每层的输入 / 输出维度以及功能作用。
      </p>
      <table class="detail-table">
        <thead>
          <tr>
            <th>层名称</th>
            <th>输入</th>
            <th>输出</th>
            <th>功能说明</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="(layer, i) in archLayers" :key="i">
            <td class="layer-name">{{ layer.name }}</td>
            <td class="layer-io">{{ layer.input }}</td>
            <td class="layer-io">{{ layer.output }}</td>
            <td class="layer-desc">{{ layer.desc }}</td>
          </tr>
        </tbody>
      </table>
    </div>
    <h2 class="section-title" style="margin-top: 60px;">消融实验结果</h2>
    <p class="section-desc">五种配置的性能对比分析</p>
    <div class="ablation-table-wrap">
      <table class="ablation-table">
        <thead>
          <tr>
            <th>Variant</th>
            <th>AUC</th>
            <th>Accuracy</th>
            <th>F1-Score</th>
            <th>Precision</th>
            <th>Recall</th>
            <th>Recon MSE</th>
            <th>ΔAUC</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="(r, i) in ablationTable" :key="i">
            <td class="variant-name">{{ r.name }}</td>
            <td>{{ r.auc }}</td>
            <td>{{ r.acc }}</td>
            <td>{{ r.f1 }}</td>
            <td>{{ r.prec }}</td>
            <td>{{ r.recall }}</td>
            <td>{{ r.mse }}</td>
            <td :style="{ color: r.daucColor }">{{ r.dauc }}</td>
          </tr>
        </tbody>
      </table>
    </div>
    <h3 class="subsection-title">关键发现</h3>
    <div class="findings-grid">
      <div
        v-for="(f, i) in findings"
        :key="i"
        class="finding-card"
        :style="{ animationDelay: i * 0.08 + 's' }"
      >
        <div class="finding-bar" :style="{ background: f.c }"></div>
        <h4 class="finding-title" :style="{ color: f.c }">{{ f.t }}</h4>
        <p class="finding-text">{{ f.d }}</p>
      </div>
    </div>

  </section>
</template>

<script setup>
import { ref } from 'vue'
var stats = [
  { ico: '🎯', val: '0.9232', lab: 'AUC' },
  { ico: '📈', val: '83.73%', lab: 'Accuracy' },
  { ico: '⚡', val: '83.74%', lab: 'F1-Score' },
  { ico: '🛡️', val: '<0.5s',  lab: '推理速度' }
]

var flow = [
  { name: '上传 EEG',   desc: '支持 .edf/.mat/.csv/.npy' },
  { name: '自动预处理', desc: '滤波 · 重采样 · 标准化 · 分段' },
  { name: 'TCI-Net 推理', desc: 'Student Model 预测' },
  { name: '输出结果',    desc: '概率 · 波形 · 风险评估' }
]
var advs = [
  { tit: '知识蒸馏',      txt: 'Teacher→Student 框架，单导联即可实现多导联级别精度。' },
  { tit: '因果图学习',    txt: 'Causal Graph Learner 自动发现脑区间因果连接拓扑。' },
  { tit: '图神经网络',    txt: 'GCN 在学到的脑网络上做信息传播，捕获跨通道依赖。' },
  { tit: 'Transformer 解码', txt: 'Student 用 Learnable Queries 从单导联推断缺失通道。' },
  { tit: '实时推理',      txt: 'Student 模型仅 ~0.9M 参数，支持毫秒级 EEG 处理。' },
  { tit: '多格式支持',    txt: '兼容 EDF / MAT / CSV / NPY 等主流脑电数据格式。' }
]

var archTab = ref('teacher')
var showArchDetail = ref(false)

var teacherPipe = [
  { name: 'EEG 输入\n(23 Ch)',          sub: 'B×23×T',              c: '#2563eb', bg: '#dbeafe' },
  { name: 'Independent\nChannel Encoder', sub: 'Conv1D Stack ×6',    c: '#7c3aed', bg: '#ede9fe' },
  { name: 'Node Features',               sub: 'H ∈ ℝ^{B×23×128}',   c: '#0891b2', bg: '#cffafe' },
  { name: 'Causal Graph\nLearner',        sub: 'Attention-based',     c: '#d97706', bg: '#fef3c7' },
  { name: 'GCN Layers',                   sub: '2 blocks',            c: '#16a34a', bg: '#dcfce7' },
  { name: 'Graph\nAggregation',           sub: 'Flatten→MLP→LN',      c: '#4f46e5', bg: '#e0e7ff' },
  { name: 'Classification\nHead (MLP)',    sub: '→ Logits_T',          c: '#dc2626', bg: '#fee2e2' }
]

var studentPipe = [
  { name: 'EEG 输入\n(1 Ch)',             sub: 'B×1×T',               c: '#2563eb', bg: '#dbeafe' },
  { name: 'Observed\nChannel Encoder',    sub: 'Conv1D → h_obs',      c: '#7c3aed', bg: '#ede9fe' },
  { name: 'Transformer\nDecoder',          sub: '22 Learnable Queries', c: '#d97706', bg: '#fef3c7' },
  { name: 'Concatenation',                sub: 'H̃ ∈ ℝ^{B×23×192}',   c: '#0891b2', bg: '#cffafe' },
  { name: 'Causal Graph\nLearner',         sub: 'Â_S (Adjacency)',     c: '#d97706', bg: '#fef3c7' },
  { name: 'GCN Layers',                   sub: 'Graph Conv',          c: '#16a34a', bg: '#dcfce7' },
  { name: 'Aggregation\n& Classif.',       sub: '→ Logits_S',          c: '#dc2626', bg: '#fee2e2' }
]

var losses = [
  { n: 'ℒ_feat',  d: 'Feature Align',    c: '#7c3aed', bg: '#ede9fe' },
  { n: 'ℒ_graph', d: 'Structure Align',   c: '#d97706', bg: '#fef3c7' },
  { n: 'ℒ_gf',    d: 'Graph-Level Align', c: '#16a34a', bg: '#dcfce7' },
  { n: 'ℒ_KD',    d: 'Logits Distillation', c: '#dc2626', bg: '#fee2e2' },
  { n: 'ℒ_recon', d: 'MSE+Cos',           c: '#0891b2', bg: '#cffafe' }
]

var archLayers = [
  {
    name: 'MultiScale Channel Encoder',
    input: '(B, 1, T)  — 单通道 EEG 信号',
    output: '(B, 256)  — 通道嵌入向量',
    desc: '使用三种不同卷积核尺寸（7/15/31）提取多尺度时域特征，经自适应池化后拼接并通过全连接层融合为统一维度的通道表征。'
  },
  {
    name: 'Transformer Decoder',
    input: '(B, 1, 256)  — 观测通道嵌入（作为 memory）',
    output: '(B, 22, 256)  — 22 个推断通道嵌入',
    desc: '使用 22 个可学习查询向量，通过 4 层 Transformer Decoder 从单一观测通道的表征中推断出其余 22 个缺失通道的嵌入。'
  },
  {
    name: 'Inference Projection',
    input: '(B, 22, 256)',
    output: '(B, 22, 256)',
    desc: '对推断出的通道嵌入做进一步的非线性映射与层归一化，使其与真实通道编码器的输出分布对齐。'
  },
  {
    name: 'Causal Graph Learner',
    input: '(B, 23, 256)  — 拼接后的全部节点特征',
    output: '(B, 23, 23)  — 因果邻接矩阵',
    desc: '基于注意力机制学习 23 个脑区节点之间的因果连接强度，生成有向加权邻接矩阵。'
  },
  {
    name: 'Graph Convolutional Network',
    input: '(B, 23, 256) + (B, 23, 23)',
    output: '(B, 23, 256)',
    desc: '3 层图卷积网络在因果邻接矩阵定义的图结构上进行信息传播，使每个节点融合邻域信息。'
  },
  {
    name: 'Graph Aggregator',
    input: '(B, 23×256)',
    output: '(B, 256)',
    desc: '将所有节点特征展平后通过两层全连接 + LayerNorm + Dropout 压缩为全局图级别表征。'
  },
  {
    name: 'Classification Head',
    input: '(B, 256)',
    output: '(B, 2)  — [正常, 癫痫] logits',
    desc: '两层 MLP 分类器，输出二分类 logits，经 softmax 得到癫痫发作概率。'
  }
]

var ablationRaw = [
  { name: 'Full Model',                   auc: .9232, acc: .8373, f1: .8374, prec: .8373, recall: .8373, mse: .1805, dauc: 0 },
  { name: 'w/o Contrastive Learning',      auc: .8207, acc: .7263, f1: .7254, prec: .7285, recall: .7263, mse: .1581, dauc: -.1024 },
  { name: 'w/ Heavy Reconstruction',       auc: .7970, acc: .7219, f1: .7189, prec: .7338, recall: .7219, mse: .1096, dauc: -.1261 },
  { name: 'w/o Knowledge Distillation',    auc: .7910, acc: .7071, f1: .7018, prec: .7254, recall: .7071, mse: .1387, dauc: -.1321 },
  { name: 'Direct Training (Baseline)',    auc: .7937, acc: .6834, f1: .6780, prec: .6991, recall: .6834, mse: 0,     dauc: -.1295 }
]

var ablationTable = ablationRaw.map(function (r) {
  return {
    name:  r.name,
    auc:   r.auc.toFixed(4),
    acc:   r.acc.toFixed(4),
    f1:    r.f1.toFixed(4),
    prec:  r.prec.toFixed(4),
    recall: r.recall.toFixed(4),
    mse:   r.mse ? r.mse.toFixed(4) : '—',
    dauc:  r.dauc.toFixed(4),
    daucColor: r.dauc === 0 ? '#718096' : '#dc2626'
  }
})

var findings = [
  { t: '对比学习贡献显著',   c: '#2563eb', d: '移除对比学习后 AUC 下降 10.24 个百分点 (−11.10%)' },
  { t: '重建权重需要平衡',   c: '#d97706', d: '过重的重建损失导致 AUC 下降 12.61 个百分点 (−13.66%)' },
  { t: '知识蒸馏不可或缺',   c: '#7c3aed', d: '去除 KD 后 AUC 下降 13.21 个百分点 (−14.31%)' },
  { t: '框架整体优于直接训练', c: '#dc2626', d: 'Baseline AUC 仅 0.7937，完整框架提升约 13 个百分点' }
]

function go(id) {
  var el = document.getElementById(id)
  if (el) {
    el.scrollIntoView({ behavior: 'smooth' })
  }
}
</script>

<style scoped>
.hero {
  padding: 80px clamp(16px, 5vw, 56px) 50px;
  max-width: 1200px;
  margin: 0 auto;
}
.hero-top {
  text-align: center;
  padding-bottom: 48px;
}

.badge {
  display: inline-block;
  padding: 6px 22px;
  border-radius: 50px;
  border: 1px solid var(--border);
  background: var(--c-primary-light);
  font-size: 0.75rem;
  font-weight: 600;
  color: var(--c-primary);
  letter-spacing: 2px;
  margin-bottom: 24px;
  animation: fadeUp 0.6s ease both;
}

.title {
  font-family: var(--f-display);
  font-size: clamp(2.2rem, 5vw, 3.4rem);
  font-weight: 900;
  line-height: 1.15;
  margin-bottom: 18px;
  color: var(--txt);
  animation: fadeUp 0.7s ease both;
}

.subtitle {
  font-size: clamp(1rem, 1.8vw, 1.15rem);
  color: var(--txt-secondary);
  max-width: 600px;
  margin: 0 auto 32px;
  line-height: 1.8;
  animation: fadeUp 0.8s ease both;
}

.actions {
  display: flex;
  gap: 14px;
  justify-content: center;
  flex-wrap: wrap;
  animation: fadeUp 0.9s ease both;
}

.btn-primary {
  background: var(--grad-primary);
  color: var(--txt-on-primary);
  border: none;
  padding: 13px 36px;
  border-radius: var(--radius-md);
  font-family: var(--f-body);
  font-size: 1rem;
  font-weight: 600;
  cursor: pointer;
  letter-spacing: 1px;
  transition: var(--transition);
  box-shadow: var(--shadow-primary);
}

.btn-primary:hover {
  transform: scale(1.06);
  box-shadow: 0 6px 20px rgba(37,99,235,.32);
}

.btn-outline {
  background: transparent;
  color: var(--c-primary);
  border: 2px solid var(--c-primary);
  padding: 12px 34px;
  border-radius: var(--radius-md);
  font-family: var(--f-body);
  font-size: 1rem;
  font-weight: 600;
  cursor: pointer;
  letter-spacing: 1px;
  transition: var(--transition);
}

.btn-outline:hover {
  transform: scale(1.06);
  background: var(--c-primary-light);
}

.stats-grid {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 18px;
  margin-bottom: 70px;
  max-width: 900px;
  margin-left: auto;
  margin-right: auto;
}

.stat-card {
  background: var(--bg-card);
  border: 1px solid var(--border);
  border-radius: var(--radius-lg);
  padding: 24px 16px;
  text-align: center;
  box-shadow: var(--shadow-sm);
  animation: fadeUp 0.55s ease both;
  transition: var(--transition);
}

.stat-card:hover {
  transform: translateY(-4px);
  border-color: var(--c-primary);
  box-shadow: var(--shadow-md);
}

.stat-icon {
  font-size: 1.6rem;
  display: block;
  margin-bottom: 6px;
}

.stat-value {
  display: block;
  font-family: var(--f-display);
  font-size: clamp(1.4rem, 2.8vw, 2rem);
  font-weight: 700;
  color: var(--c-primary);
}

.stat-label {
  display: block;
  color: var(--txt-dim);
  font-size: 0.88rem;
  margin-top: 4px;
}

.section-title {
  font-family: var(--f-display);
  font-size: clamp(1.4rem, 2.8vw, 2rem);
  font-weight: 700;
  text-align: center;
  margin-bottom: 8px;
  color: var(--txt);
  letter-spacing: 1px;
}

.section-desc {
  text-align: center;
  color: var(--txt-dim);
  font-size: 0.95rem;
  margin-bottom: 32px;
}

.subsection-title {
  font-family: var(--f-display);
  font-size: 1.1rem;
  color: var(--txt);
  margin: 36px 0 18px;
  text-align: center;
  font-weight: 600;
}

.flow-grid {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 16px;
  margin-bottom: 70px;
  max-width: 960px;
  margin-left: auto;
  margin-right: auto;
}

.flow-card {
  position: relative;
  background: var(--bg-card);
  border: 1px solid var(--border);
  border-radius: var(--radius-lg);
  padding: 24px 16px;
  text-align: center;
  box-shadow: var(--shadow-sm);
  transition: var(--transition);
  animation: fadeUp 0.5s ease both;
}

.flow-card:hover {
  transform: translateY(-4px);
  border-color: var(--c-primary);
  box-shadow: var(--shadow-md);
}

.flow-icon {
  font-size: 2rem;
  margin-bottom: 8px;
}

.flow-name {
  font-family: var(--f-display);
  font-size: 0.92rem;
  color: var(--c-primary);
  font-weight: 600;
  margin-bottom: 6px;
}

.flow-desc {
  font-size: 0.82rem;
  color: var(--txt-dim);
  line-height: 1.5;
}

.flow-arrow {
  position: absolute;
  right: -14px;
  top: 50%;
  transform: translateY(-50%);
  color: var(--c-primary);
  font-size: 1.3rem;
  font-weight: 700;
  z-index: 2;
}

.adv-grid {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 18px;
  margin-bottom: 70px;
  max-width: 960px;
  margin-left: auto;
  margin-right: auto;
}

.adv-card {
  background: var(--bg-card);
  border: 1px solid var(--border);
  border-radius: var(--radius-lg);
  padding: 26px 18px;
  text-align: center;
  box-shadow: var(--shadow-sm);
  animation: fadeUp 0.5s ease both;
  transition: var(--transition);
}

.adv-card:hover {
  transform: translateY(-4px) scale(1.02);
  border-color: var(--c-primary);
  box-shadow: var(--shadow-md);
}

.adv-icon {
  font-size: 2rem;
  margin-bottom: 10px;
}

.adv-title {
  font-family: var(--f-display);
  font-size: 0.95rem;
  color: var(--c-primary);
  margin-bottom: 8px;
  font-weight: 600;
}

.adv-text {
  font-size: 0.88rem;
  color: var(--txt-secondary);
  line-height: 1.65;
}

.arch-tabs {
  display: flex;
  justify-content: center;
  gap: 12px;
  margin-bottom: 22px;
  flex-wrap: wrap;
}

.tab-btn {
  padding: 10px 26px;
  border-radius: var(--radius-md);
  font-family: var(--f-body);
  font-size: 0.95rem;
  font-weight: 600;
  cursor: pointer;
  border: 2px solid var(--border);
  background: var(--bg-card);
  color: var(--txt-secondary);
  transition: var(--transition);
}

.tab-btn:hover {
  transform: scale(1.04);
  border-color: var(--c-primary);
}

.tab-btn.active {
  background: var(--c-primary-light);
  border-color: var(--c-primary);
  color: var(--c-primary);
}

.arch-card {
  background: var(--bg-card);
  border: 1px solid var(--border);
  border-radius: var(--radius-lg);
  padding: 28px 24px;
  margin-bottom: 12px;
  box-shadow: var(--shadow-sm);
}

.arch-input-label {
  text-align: center;
  color: var(--txt-secondary);
  font-size: 0.95rem;
  margin-bottom: 18px;
}

.pipe-row {
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  align-items: center;
  gap: 10px;
}

.pipe-block {
  border: 2px solid;
  border-radius: var(--radius-md);
  padding: 14px 16px;
  text-align: center;
  min-width: 110px;
  max-width: 150px;
  transition: var(--transition);
}

.pipe-block:hover {
  transform: translateY(-3px) scale(1.04);
  box-shadow: var(--shadow-sm);
}

.pipe-name {
  font-size: 0.82rem;
  font-weight: 700;
  white-space: pre-line;
  line-height: 1.3;
  margin-bottom: 4px;
}

.pipe-sub {
  font-size: 0.72rem;
  color: var(--txt-dim);
}

.loss-row {
  display: flex;
  justify-content: center;
  flex-wrap: wrap;
  gap: 10px;
  margin-top: 20px;
}

.loss-tag {
  padding: 5px 14px;
  border-radius: 20px;
  font-size: 0.78rem;
  border: 1px solid;
}

.detail-toggle-wrap {
  text-align: center;
  margin: 16px 0 8px;
}

.btn-detail {
  background: var(--bg-card);
  border: 2px solid var(--border);
  border-radius: var(--radius-md);
  padding: 10px 28px;
  font-family: var(--f-body);
  font-size: 0.95rem;
  font-weight: 600;
  color: var(--c-primary);
  cursor: pointer;
  transition: var(--transition);
}

.btn-detail:hover {
  border-color: var(--c-primary);
  background: var(--c-primary-light);
}

.arch-detail-card {
  background: var(--bg-card);
  border: 1px solid var(--border);
  border-radius: var(--radius-lg);
  padding: 28px 24px;
  margin-bottom: 20px;
  box-shadow: var(--shadow-sm);
  animation: fadeUp 0.4s ease both;
}

.detail-title {
  font-family: var(--f-display);
  font-size: 1.15rem;
  font-weight: 700;
  color: var(--txt);
  margin-bottom: 8px;
}

.detail-note {
  color: var(--txt-dim);
  font-size: 0.88rem;
  margin-bottom: 18px;
}

.detail-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 0.88rem;
}

.detail-table thead th {
  background: var(--c-primary-light);
  color: var(--c-primary);
  font-family: var(--f-display);
  font-weight: 700;
  padding: 12px 14px;
  text-align: left;
  border-bottom: 2px solid var(--c-primary);
}

.detail-table tbody td {
  padding: 12px 14px;
  border-bottom: 1px solid var(--border);
  color: var(--txt);
  vertical-align: top;
}

.detail-table tbody tr:hover {
  background: var(--bg-card-hover);
}

.layer-name {
  font-weight: 600;
  color: var(--c-primary);
  white-space: nowrap;
}

.layer-io {
  font-family: var(--f-mono);
  font-size: 0.82rem;
  color: var(--txt-secondary);
}

.layer-desc {
  font-size: 0.85rem;
  line-height: 1.6;
  color: var(--txt-secondary);
}
.ablation-table-wrap {
  overflow-x: auto;
  background: var(--bg-card);
  border: 1px solid var(--border);
  border-radius: var(--radius-lg);
  padding: 20px;
  box-shadow: var(--shadow-sm);
  margin-bottom: 24px;
}

.ablation-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 0.9rem;
}

.ablation-table thead th {
  background: var(--c-primary-light);
  color: var(--c-primary);
  font-family: var(--f-display);
  font-weight: 700;
  padding: 12px 12px;
  text-align: center;
  border-bottom: 2px solid var(--c-primary);
  white-space: nowrap;
}

.ablation-table tbody td {
  padding: 11px 12px;
  border-bottom: 1px solid var(--border);
  text-align: center;
  font-family: var(--f-mono);
  font-size: 0.88rem;
  color: var(--txt);
}

.ablation-table tbody tr:hover {
  background: var(--bg-card-hover);
}

.variant-name {
  text-align: left !important;
  font-family: var(--f-body) !important;
  font-weight: 600;
  color: var(--txt) !important;
}

.findings-grid {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 16px;
  margin-bottom: 40px;
}

.finding-card {
  background: var(--bg-card);
  border: 1px solid var(--border);
  border-radius: var(--radius-lg);
  padding: 22px 16px;
  box-shadow: var(--shadow-sm);
  animation: fadeUp 0.5s ease both;
  transition: var(--transition);
}

.finding-card:hover {
  transform: translateY(-4px);
  border-color: var(--c-primary);
  box-shadow: var(--shadow-md);
}

.finding-bar {
  width: 40px;
  height: 4px;
  border-radius: 2px;
  margin-bottom: 12px;
}

.finding-title {
  font-family: var(--f-display);
  font-size: 0.9rem;
  margin-bottom: 8px;
  font-weight: 700;
}

.finding-text {
  color: var(--txt-secondary);
  font-size: 0.84rem;
  line-height: 1.65;
}

@media (max-width: 900px) {
  .stats-grid    { grid-template-columns: repeat(2, 1fr); }
  .flow-grid     { grid-template-columns: repeat(2, 1fr); }
  .adv-grid      { grid-template-columns: repeat(2, 1fr); }
  .findings-grid { grid-template-columns: repeat(2, 1fr); }
  .flow-arrow    { display: none; }
}

@media (max-width: 560px) {
  .stats-grid    { grid-template-columns: 1fr 1fr; }
  .flow-grid     { grid-template-columns: 1fr; }
  .adv-grid      { grid-template-columns: 1fr; }
  .findings-grid { grid-template-columns: 1fr; }
}
</style>