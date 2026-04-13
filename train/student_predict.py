"""
使用训练好的 student.pth 模型对输入 EEG 数据进行癫痫发作预测。
"""

import os
import sys
import time

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F
from scipy import signal as sp_signal

# ============================================================================
# 1. 预处理工具函数
# ============================================================================

TARGET_FS = 256
SEGMENT_LENGTH = 2
SEGMENT_OVERLAP = 0.75
LOWCUT = 0.5
HIGHCUT = 50
NOTCH_FREQ = 50


def bandpass_filter(data, lowcut, highcut, fs, order=5):
    nyq = 0.5 * fs
    low = lowcut / nyq
    high = highcut / nyq
    b, a = sp_signal.butter(order, [low, high], btype='band')
    return sp_signal.filtfilt(b, a, data)


def notch_filter(data, notch_freq, fs, Q=30):
    b, a = sp_signal.iirnotch(notch_freq, Q, fs)
    return sp_signal.filtfilt(b, a, data)


def resample_signal(data, original_fs, target_fs):
    if original_fs == target_fs:
        return data
    num_samples = int(len(data) * target_fs / original_fs)
    return sp_signal.resample(data, num_samples)


def standardize(data):
    return (data - np.mean(data)) / (np.std(data) + 1e-8)


def segment_signal_single_channel(data, segment_length, overlap, fs):
    """单导联信号分段"""
    segment_samples = int(segment_length * fs)
    step_samples = int(segment_samples * (1 - overlap))
    n_samples = len(data)
    segments = []
    for start in range(0, n_samples - segment_samples + 1, step_samples):
        segments.append(data[start:start + segment_samples])
    return segments


def segment_signal_multichannel(data, segment_length, overlap, fs):
    """多导联信号分段"""
    segment_samples = int(segment_length * fs)
    step_samples = int(segment_samples * (1 - overlap))
    n_channels, n_samples = data.shape
    segments = []
    for start in range(0, n_samples - segment_samples + 1, step_samples):
        segment = data[:, start:start + segment_samples]
        segments.append(segment)
    return segments


def load_eeg_file(filepath):
    """加载 EEG 文件（支持 EDF, NPY, NPZ, CSV, TXT, MAT）"""
    ext = filepath.rsplit('.', 1)[-1].lower()

    if ext == 'edf':
        import mne
        raw = mne.io.read_raw_edf(filepath, preload=True, verbose=False)
        data = raw.get_data()
        fs = raw.info['sfreq']
        return data, fs

    elif ext == 'npy':
        data = np.load(filepath, allow_pickle=True)
        if data.ndim == 1:
            data = data.reshape(1, -1)
        elif data.shape[0] > data.shape[1]:
            data = data.T
        return data, TARGET_FS

    elif ext == 'npz':
        npz = np.load(filepath, allow_pickle=True)
        for key in ['X', 'data', 'eeg', 'signals']:
            if key in npz:
                data = npz[key]
                if data.ndim == 3:
                    data = data[0]
                if data.ndim == 1:
                    data = data.reshape(1, -1)
                elif data.shape[0] > data.shape[1]:
                    data = data.T
                return data, TARGET_FS
        first_key = list(npz.keys())[0]
        data = npz[first_key]
        if data.ndim == 1:
            data = data.reshape(1, -1)
        return data, TARGET_FS

    elif ext == 'csv':
        data = np.loadtxt(filepath, delimiter=',')
        if data.ndim == 1:
            data = data.reshape(1, -1)
        elif data.shape[0] > data.shape[1]:
            data = data.T
        return data, TARGET_FS

    elif ext == 'txt':
        data = np.loadtxt(filepath)
        if data.ndim == 1:
            data = data.reshape(1, -1)
        elif data.shape[0] > data.shape[1]:
            data = data.T
        return data, TARGET_FS

    elif ext == 'mat':
        from scipy.io import loadmat
        mat = loadmat(filepath)
        for key in sorted(mat.keys()):
            if not key.startswith('_') and isinstance(mat[key], np.ndarray):
                data = mat[key].astype(float)
                if data.ndim == 1:
                    data = data.reshape(1, -1)
                elif data.shape[0] > data.shape[1]:
                    data = data.T
                return data, TARGET_FS
        raise ValueError('.mat 文件中未找到数值数组')

    else:
        raise ValueError(f'不支持的文件格式: .{ext}')


def preprocess_file(filepath, max_duration_sec=None, target_channel_idx=0):
    print_sep("数据加载")
    raw_data, orig_fs = load_eeg_file(filepath)
    n_channels, n_samples = raw_data.shape
    total_duration = n_samples / orig_fs

    print(f"  [步骤 1/6] 加载文件: {filepath}")
    print(f"  [步骤 1/6] 检测到 {n_channels} 个导联, 采样率 {orig_fs}Hz, 时长 {total_duration:.2f}s")

    if max_duration_sec and total_duration > max_duration_sec:
        max_samples = int(max_duration_sec * orig_fs)
        raw_data = raw_data[:, :max_samples]
        print(f"  [步骤 1/6] 文件过长({total_duration:.0f}s)，截取前 {max_duration_sec}s")
        n_samples = max_samples
        total_duration = max_duration_sec

    # 选择目标导联
    if target_channel_idx >= n_channels:
        print(f"  [警告] 请求的导联索引 {target_channel_idx} 超出范围(共{n_channels}个)，使用导联0")
        target_channel_idx = 0

    raw_channel = raw_data[target_channel_idx]
    print(f"  [步骤 1/6] 选取导联 {target_channel_idx} (共 {n_channels} 个导联)")
    print("  [步骤 1/6] 数据加载完成 ✓")

    # ---- 带通滤波 ----
    print_sep("预处理流程")
    print("  [步骤 2/6] 带通滤波 (Bandpass Filter)")
    print(f"  [步骤 2/6]   参数: 低频={LOWCUT}Hz, 高频={HIGHCUT}Hz, 滤波器阶数=5")
    print(f"  [步骤 2/6]   原理: 使用 Butterworth 带通滤波器去除低频漂移和高频噪声")
    t0 = time.time()
    filtered = bandpass_filter(raw_channel, LOWCUT, HIGHCUT, orig_fs)
    print(f"  [步骤 2/6]   执行 filtfilt (零相位滤波)... 耗时 {time.time()-t0:.3f}s")
    print(f"  [步骤 2/6]   带通滤波完成 ✓")

    # ---- 陷波滤波 ----
    print("  [步骤 3/6] 陷波滤波 (Notch Filter)")
    print(f"  [步骤 3/6]   参数: 频率={NOTCH_FREQ}Hz, Q因子=30")
    print(f"  [步骤 3/6]   原理: 去除工频干扰 (50Hz 市电噪声)")
    t0 = time.time()
    filtered = notch_filter(filtered, NOTCH_FREQ, orig_fs)
    print(f"  [步骤 3/6]   执行 filtfilt... 耗时 {time.time()-t0:.3f}s")
    print(f"  [步骤 3/6]   陷波滤波完成 ✓")

    # ---- 重采样 ----
    print("  [步骤 4/6] 重采样 (Resampling)")
    print(f"  [步骤 4/6]   原始采样率: {orig_fs}Hz → 目标采样率: {TARGET_FS}Hz")
    print(f"  [步骤 4/6]   目标采样点数: {int(n_samples * TARGET_FS / orig_fs)} 点 (原 {n_samples} 点)")
    t0 = time.time()
    resampled = resample_signal(filtered, orig_fs, TARGET_FS)
    print(f"  [步骤 4/6]   执行 scipy.signal.resample... 耗时 {time.time()-t0:.3f}s")
    print(f"  [步骤 4/6]   重采样完成 ✓")

    # ---- Z-score 标准化 ----
    print("  [步骤 5/6] Z-score 标准化 (Standardization)")
    mean_val = np.mean(resampled)
    std_val = np.std(resampled)
    print(f"  [步骤 5/6]   原始均值: {mean_val:.4f}, 标准差: {std_val:.4f}")
    standardized = standardize(resampled)
    print(f"  [步骤 5/6]   标准化后均值: {np.mean(standardized):.4f}, 标准差: {np.std(standardized):.4f}")
    print(f"  [步骤 5/6]   公式: z = (x - μ) / (σ + 1e-8)")
    print(f"  [步骤 5/6]   Z-score 标准化完成 ✓")

    # ---- 信号分段 ----
    print("  [步骤 6/6] 信号分段 (Segmentation)")
    seg_samples = int(SEGMENT_LENGTH * TARGET_FS)
    step_samples = int(seg_samples * (1 - SEGMENT_OVERLAP))
    print(f"  [步骤 6/6]   窗口长度: {SEGMENT_LENGTH}s ({seg_samples} 点)")
    print(f"  [步骤 6/6]   步长: {step_samples} 点 (重叠率 {int(SEGMENT_OVERLAP*100)}%)")

    segments = segment_signal_single_channel(
        standardized,
        segment_length=SEGMENT_LENGTH,
        overlap=SEGMENT_OVERLAP,
        fs=TARGET_FS
    )

    if len(segments) == 0:
        print(f"  [警告] 数据不足一个窗口，进行 zero-pad")
        padded = np.zeros(seg_samples)
        padded[:min(len(standardized), seg_samples)] = standardized[:seg_samples]
        segments = [padded]

    print(f"  [步骤 6/6]   共生成 {len(segments)} 个片段")
    print(f"  [步骤 6/6]   每个片段 shape: ({seg_samples},) = ({SEGMENT_LENGTH}s @ {TARGET_FS}Hz)")
    print("  [步骤 6/6]   信号分段完成 ✓")

    info = {
        'n_channels': n_channels,
        'target_channel_idx': target_channel_idx,
        'original_fs': orig_fs,
        'target_fs': TARGET_FS,
        'total_duration_sec': round(total_duration, 2),
        'n_segments': len(segments),
        'segment_length': SEGMENT_LENGTH,
        'segment_samples': seg_samples,
        'segment_overlap': SEGMENT_OVERLAP,
    }

    return segments, info


# ============================================================================
# 2. 模型定义（与训练代码完全一致）
# ============================================================================

class ChannelEncoder(nn.Module):
    """
    单导联时序特征编码器
    输入: (batch, time_steps)
    输出: (batch, embed_dim)
    """
    def __init__(self, time_steps=512, embed_dim=128):
        super().__init__()
        self.time_steps = time_steps
        self.embed_dim = embed_dim

        self.branch_convs = nn.ModuleList([
            nn.Sequential(
                nn.Conv1d(1, 16, kernel_size=3, padding=1),
                nn.BatchNorm1d(16),
                nn.ReLU()
            ),
            nn.Sequential(
                nn.Conv1d(1, 16, kernel_size=5, padding=2),
                nn.BatchNorm1d(16),
                nn.ReLU()
            ),
            nn.Sequential(
                nn.Conv1d(1, 16, kernel_size=7, padding=3),
                nn.BatchNorm1d(16),
                nn.ReLU()
            )
        ])

        self.temporal_conv = nn.Sequential(
            nn.Conv1d(48, 64, kernel_size=5, padding=2),
            nn.BatchNorm1d(64),
            nn.ReLU(),
            nn.MaxPool1d(2),

            nn.Conv1d(64, 128, kernel_size=3, padding=1),
            nn.BatchNorm1d(128),
            nn.ReLU(),
            nn.MaxPool1d(2),

            nn.Conv1d(128, 128, kernel_size=3, padding=1),
            nn.BatchNorm1d(128),
            nn.ReLU(),
            nn.AdaptiveAvgPool1d(1)
        )

        self.projection = nn.Linear(128, embed_dim)

    def forward(self, x):
        print(f"  [前向传播] ChannelEncoder 输入 shape: {x.shape}")
        x = x.unsqueeze(1)  # (batch, 1, time_steps)
        print(f"  [前向传播] → unsqueeze → (batch, 1, {self.time_steps})")

        branch_outputs = [branch(x) for branch in self.branch_convs]
        x = torch.cat(branch_outputs, dim=1)  # (batch, 48, time_steps/4)
        print(f"  [前向传播] 三分支卷积 concat → (batch, 48, {self.time_steps//4})")

        x = self.temporal_conv(x)  # (batch, 128, 1)
        print(f"  [前向传播] 时序卷积 → (batch, 128, 1)")

        x = x.squeeze(-1)  # (batch, 128)
        print(f"  [前向传播] squeeze → (batch, 128)")

        x = self.projection(x)  # (batch, embed_dim)
        print(f"  [前向传播] 线性投影 → (batch, {self.embed_dim})")

        return x


class CausalGraphLearner(nn.Module):
    """
    因果图学习器
    使用注意力机制从节点特征中学习 23×23 因果邻接矩阵
    """
    def __init__(self, embed_dim=128, n_channels=23):
        super().__init__()
        self.n_channels = n_channels
        self.embed_dim = embed_dim

        self.query = nn.Linear(embed_dim, embed_dim)
        self.key = nn.Linear(embed_dim, embed_dim)
        self.value = nn.Linear(embed_dim, embed_dim)
        self.temperature = nn.Parameter(torch.ones(1) * 0.5)

    def forward(self, node_features):
        print(f"  [因果学习器] 输入 node_features shape: {node_features.shape}")
        batch_size = node_features.shape[0]

        Q = self.query(node_features)
        K = self.key(node_features)
        V = self.value(node_features)
        print(f"  [因果学习器] Q/K/V 线性变换 → Q,K,V 各 (batch, {self.n_channels}, {self.embed_dim})")

        scores = torch.matmul(Q, K.transpose(-2, -1)) / np.sqrt(self.embed_dim)
        print(f"  [因果学习器] 计算注意力分数 QK^T / √d → scores (batch, {self.n_channels}, {self.n_channels})")

        causal_adj = F.softmax(scores / self.temperature, dim=-1)
        print(f"  [因果学习器] Softmax(scores / temperature={self.temperature.item():.4f}) → 概率分布")

        mask = torch.eye(self.n_channels, device=node_features.device).unsqueeze(0)
        causal_adj = causal_adj * (1 - mask)
        print(f"  [因果学习器] 掩码对角线 (去除自环)")

        row_sum = causal_adj.sum(dim=-1, keepdim=True) + 1e-8
        causal_adj = causal_adj / row_sum
        print(f"  [因果学习器] 行归一化 → 因果邻接矩阵 (batch, {self.n_channels}, {self.n_channels})")

        return causal_adj


class GraphConvLayer(nn.Module):
    def __init__(self, in_dim, out_dim):
        super().__init__()
        self.linear = nn.Linear(in_dim, out_dim)
        self.activation = nn.ReLU()

    def forward(self, node_features, adj_matrix):
        aggregated = torch.matmul(adj_matrix, node_features)
        output = self.linear(aggregated)
        output = self.activation(output)
        return output


class GraphConvNet(nn.Module):
    def __init__(self, embed_dim=128, hidden_dim=128, n_layers=2):
        super().__init__()
        self.layers = nn.ModuleList()
        for i in range(n_layers):
            in_dim = embed_dim if i == 0 else hidden_dim
            self.layers.append(GraphConvLayer(in_dim, hidden_dim))

    def forward(self, node_features, adj_matrix):
        print(f"  [图卷积网络] 输入: node_features={node_features.shape}, adj={adj_matrix.shape}")
        x = node_features
        for i, layer in enumerate(self.layers):
            x = layer(x, adj_matrix)
            print(f"  [图卷积网络] GCN Layer {i+1}: (batch, {self.layers[0].linear.out_features}, ...) → ReLU → (batch, {x.shape[1]}, {x.shape[2]})")
        return x


class GraphInferenceNetwork(nn.Module):
    """
    图推理网络 (学生网络核心)
    从单个观测导联的特征，通过 Transformer 解码器推断其余 22 个虚拟导联
    """
    def __init__(self, embed_dim=128, n_channels=23, n_layers=3):
        super().__init__()
        self.n_channels = n_channels
        self.embed_dim = embed_dim

        self.node_position_embed = nn.Embedding(n_channels, embed_dim)
        decoder_layer = nn.TransformerDecoderLayer(
            d_model=embed_dim,
            nhead=4,
            dim_feedforward=embed_dim * 2,
            dropout=0.3,
            batch_first=True
        )
        self.transformer_decoder = nn.TransformerDecoder(decoder_layer, num_layers=n_layers)
        self.node_queries = nn.Parameter(torch.randn(n_channels, embed_dim))

    def forward(self, observed_node_feature):
        print(f"  [图推理网络] 输入观测导联特征: {observed_node_feature.shape} (batch, embed_dim)")
        batch_size = observed_node_feature.shape[0]
        device = observed_node_feature.device

        memory = observed_node_feature.unsqueeze(1)  # (batch, 1, embed_dim)
        print(f"  [图推理网络] Memory (观测信号作为 KV) → {memory.shape}")

        queries = self.node_queries.unsqueeze(0).expand(batch_size, -1, -1)
        print(f"  [图推理网络] 可学习查询向量 → {queries.shape} (batch, {self.n_channels}, {self.embed_dim})")

        positions = torch.arange(self.n_channels, device=device)
        position_embed = self.node_position_embed(positions).unsqueeze(0)
        queries = queries + position_embed
        print(f"  [图推理网络] 添加位置编码 → {queries.shape}")

        inferred_nodes = self.transformer_decoder(queries, memory)
        print(f"  [图推理网络] TransformerDecoder (3层, 4头) → 推断 {self.n_channels} 个虚拟导联特征: {inferred_nodes.shape}")

        return inferred_nodes


class SingleNodeInferenceStudent(nn.Module):
    """
    单导联推理学生网络 (student.pth)
    输入: 单导联 EEG 时序信号 (batch, 1, 512) 或 (batch, 512)
    输出: 分类 logits + 因果邻接矩阵 + 节点特征 + 图级特征
    """
    def __init__(self, n_channels=23, time_steps=512, embed_dim=128,
                 graph_dim=256, n_classes=2):
        super().__init__()
        self.n_channels = n_channels
        self.embed_dim = embed_dim

        self.node_encoder = ChannelEncoder(time_steps, embed_dim)

        self.graph_inference = GraphInferenceNetwork(embed_dim, n_channels, n_layers=3)

        self.causal_graph_learner = CausalGraphLearner(embed_dim, n_channels)

        self.graph_conv = GraphConvNet(embed_dim, embed_dim, n_layers=2)

        self.graph_aggregator = nn.Sequential(
            nn.Linear(embed_dim * n_channels, graph_dim),
            nn.LayerNorm(graph_dim),
            nn.ReLU(),
            nn.Dropout(0.6)
        )

        self.classifier = nn.Sequential(
            nn.Linear(graph_dim, 256),
            nn.LayerNorm(256),
            nn.ReLU(),
            nn.Dropout(0.5),
            nn.Linear(256, n_classes)
        )

    def _rebuild_classifier_from_checkpoint(self, state_dict):
        """从 checkpoint 重建 graph_aggregator 和 classifier，确保维度完全匹配"""
        keys = set(state_dict.keys())
        agg_keys = sorted([k for k in keys if k.startswith('graph_aggregator.')])
        cls_keys = sorted([k for k in keys if k.startswith('classifier.')])

        # 重建 graph_aggregator（checkpoint 有 6 层，代码默认 3 层）
        if len(agg_keys) > 4:
            g0_w = state_dict['graph_aggregator.0.weight']
            g4_w = state_dict['graph_aggregator.4.weight']
            g5_w = state_dict['graph_aggregator.5.weight']
            print(f"  [重建] graph_aggregator 有 {len(agg_keys)} 个权重（原 3 层 → 需扩展）")
            print(f"  [重建]   原: Linear({g0_w.shape[1]}→{g0_w.shape[0]}) → LayerNorm → ReLU → Dropout")
            print(f"  [重建]   新: Linear({g0_w.shape[1]}→{g0_w.shape[0]}) → LayerNorm → ReLU → Dropout → Linear({g4_w.shape[1]}→{g4_w.shape[0]}) → LayerNorm → GELU → Dropout")
            layers = [
                nn.Linear(int(g0_w.shape[1]), int(g0_w.shape[0])),
                nn.LayerNorm(int(g0_w.shape[0])),
                nn.ReLU(),
                nn.Dropout(0.6),
                nn.Linear(int(g4_w.shape[1]), int(g4_w.shape[0])),
                nn.LayerNorm(int(g4_w.shape[0])),
                nn.GELU(),
                nn.Dropout(0.1),
            ]
            self.graph_aggregator = nn.Sequential(*layers)

        # 重建 classifier
        if not cls_keys:
            return

        print(f"  [重建] classifier 有 {len(cls_keys)} 个权重")

        if 'classifier.0.weight' in state_dict and 'classifier.4.weight' in state_dict:
            c0_w = state_dict['classifier.0.weight']
            c4_w = state_dict['classifier.4.weight']
            in_dim, hid_dim, n_cls = c0_w.shape[1], c0_w.shape[0], c4_w.shape[0]
            print(f"  [重建] classifier: Linear({in_dim}→{hid_dim}) → LayerNorm → ReLU → Dropout → Linear({hid_dim}→{n_cls})")
            self.classifier = nn.Sequential(
                nn.Linear(in_dim, hid_dim),
                nn.LayerNorm(hid_dim),
                nn.ReLU(),
                nn.Dropout(0.5),
                nn.Linear(hid_dim, n_cls)
            )
        elif 'classifier.0.weight' in state_dict and 'classifier.3.weight' in state_dict:
            c0_w = state_dict['classifier.0.weight']
            c3_w = state_dict['classifier.3.weight']
            print(f"  [重建] classifier (GELU版): Linear({c0_w.shape[1]}→{c0_w.shape[0]}) → LayerNorm → GELU → Dropout → Linear({c0_w.shape[0]}→{c3_w.shape[0]})")
            self.classifier = nn.Sequential(
                nn.Linear(c0_w.shape[1], c0_w.shape[0]),
                nn.LayerNorm(c0_w.shape[0]),
                nn.GELU(),
                nn.Dropout(0.1),
                nn.Linear(c0_w.shape[0], c3_w.shape[0])
            )

    def forward(self, X_single):
        batch_size = X_single.shape[0]

        if X_single.dim() == 3:
            X_single = X_single[:, 0, :]  # 取第一个导联

        print(f"\n{'='*70}")
        print(f"[前向传播] 开始, batch_size={batch_size}, time_steps={X_single.shape[1]}")
        print(f"{'='*70}")

        # Step 1: 单导联编码
        print_sep("前向传播 Step 1: 单导联时序编码 (ChannelEncoder)")
        observed_node_feature = self.node_encoder(X_single)

        # Step 2: 图推理网络（从单导联推断其余22个虚拟导联）
        print_sep("前向传播 Step 2: 图推理网络 (GraphInferenceNetwork)")
        print("  [说明] 从单导联观测特征，通过 Transformer 解码器推断其余 22 个虚拟导联")
        inferred_nodes = self.graph_inference(observed_node_feature)

        # Step 3: 因果图学习器（学习 23×23 因果邻接矩阵）
        print_sep("前向传播 Step 3: 因果图学习器 (CausalGraphLearner)")
        print("  [说明] 使用注意力机制，从推断的 23 个导联节点特征学习因果关系")
        causal_adj = self.causal_graph_learner(inferred_nodes)

        # Step 4: 图卷积网络
        print_sep("前向传播 Step 4: 图卷积网络 (GraphConvNet)")
        print("  [说明] 基于因果邻接矩阵进行消息传递，聚合相邻节点信息")
        graph_node_features = self.graph_conv(inferred_nodes, causal_adj)

        # Step 5: 图特征聚合 + 分类
        print_sep("前向传播 Step 5: 图聚合器 (GraphAggregator) + 分类器 (Classifier)")
        graph_feature = graph_node_features.view(batch_size, -1)
        print(f"  [图聚合器] Flatten({self.n_channels}×{self.embed_dim}) → ({graph_feature.shape[1]},)")
        graph_feature = self.graph_aggregator(graph_feature)
        print(f"  [图聚合器] Linear → LayerNorm → ReLU → Dropout(0.6) → ({graph_feature.shape[1]},)")

        logits = self.classifier(graph_feature)
        print(f"  [分类器] Linear → LayerNorm → ReLU → Dropout(0.5) → Linear(→{logits.shape[-1]}) → Logits")
        print(f"  [分类器] 最终 Logits shape: {logits.shape} (batch, n_classes=2)")

        print_sep("前向传播 完成")
        return logits, causal_adj, inferred_nodes, graph_feature


# ============================================================================
# 3. 预测推理主函数
# ============================================================================

def load_model(model_path):
    """加载 student.pth 模型"""
    print_sep("模型加载")
    device = 'cuda' if torch.cuda.is_available() else 'cpu'
    print(f"  [模型加载] 检测到计算设备: {device}")

    if not os.path.exists(model_path):
        raise FileNotFoundError(f"模型文件不存在: {model_path}")

    print(f"  [模型加载] 读取 checkpoint: {model_path}")
    checkpoint = torch.load(model_path, map_location=device, weights_only=False)

    # 提取 state_dict
    if isinstance(checkpoint, dict):
        state_dict = checkpoint.get('model_state_dict',
                                    checkpoint.get('state_dict', checkpoint))
    else:
        state_dict = None

    if isinstance(state_dict, dict) and state_dict and all(k.startswith('module.') for k in state_dict.keys()):
        state_dict = {k.replace('module.', ''): v for k, v in state_dict.items()}
        print(f"  [模型加载] 检测到 DataParallel/DDP 包装，移除 'module.' 前缀")

    if state_dict is None:
        raise RuntimeError("无法从 checkpoint 中提取 state_dict")

    # 自动推断参数
    keys = set(state_dict.keys())
    n_channels = 23
    embed_dim = 128
    graph_dim = 256

    max_idx = -1
    for k in keys:
        if k.startswith('node_encoder.branch_convs.'):
            parts = k.split('.')
            if len(parts) > 3 and parts[3].isdigit():
                max_idx = max(max_idx, int(parts[3]))
    if max_idx >= 0:
        n_channels = max_idx + 1

    if 'causal_graph_learner.query.weight' in keys:
        embed_dim = int(state_dict['causal_graph_learner.query.weight'].shape[0])

    if 'graph_aggregator.0.weight' in keys:
        graph_dim = int(state_dict['graph_aggregator.0.weight'].shape[0])

    print(f"  [模型加载] 自动识别参数:")
    print(f"             n_channels = {n_channels}")
    print(f"             embed_dim   = {embed_dim}")
    print(f"             graph_dim   = {graph_dim}")
    print(f"             time_steps  = 512")

    # 构建模型
    model = SingleNodeInferenceStudent(
        n_channels=n_channels,
        time_steps=512,
        embed_dim=embed_dim,
        graph_dim=graph_dim,
        n_classes=2
    )

    # 从 checkpoint 重建 classifier（如果维度不匹配）
    model._rebuild_classifier_from_checkpoint(state_dict)

    missing, unexpected = model.load_state_dict(state_dict, strict=False)
    if missing:
        print(f"  [模型加载] 缺失权重数量: {len(missing)}")
        for m in missing[:5]:
            print(f"             - {m}")
    if unexpected:
        print(f"  [模型加载] 多余权重数量: {len(unexpected)}")

    model.to(device)
    model.eval()
    total_params = sum(p.numel() for p in model.parameters())

    print(f"  [模型加载] 模型构建成功 ✓")
    print(f"  [模型加载] 参数量: {total_params:,}")
    print(f"  [模型加载] 推理设备: {device}")

    return model, device


def predict_single_sample(model, segment, device):
    """对单个片段进行预测"""
    # segment: (512,) numpy array
    x = torch.FloatTensor(segment).unsqueeze(0).unsqueeze(0)  # (1, 1, 512)
    x = x.to(device)

    with torch.no_grad():
        logits, causal_adj, inferred_nodes, graph_feature = model(x)

    probs = torch.softmax(logits, dim=1)[0].cpu().numpy()
    return probs, causal_adj[0].cpu().numpy(), inferred_nodes[0].cpu().numpy()


def predict_file(model, filepath, device, target_channel_idx=0):
    """对单个 EEG 文件进行完整预测流程"""
    print(f"\n{'#'*70}")
    print(f"# 处理文件: {filepath}")
    print(f"{'#'*70}")

    t_start = time.time()

    # ---- 预处理 ----
    print_sep("开始预处理")
    segments, info = preprocess_file(filepath, target_channel_idx=target_channel_idx)
    print(f"  预处理完成, 共 {info['n_segments']} 个片段")
    print(f"  耗时: {time.time() - t_start:.2f}s")

    # ---- 预测 ----
    print_sep("开始前向传播预测")
    all_probs = []
    causal_adj_avg = None
    node_features_avg = None

    for i, seg in enumerate(segments):
        probs, causal_adj, node_features = predict_single_sample(model, seg, device)
        all_probs.append(probs[1])  # 取发作类别(类别1)的概率

        if causal_adj_avg is None:
            causal_adj_avg = causal_adj
            node_features_avg = node_features
        else:
            causal_adj_avg += causal_adj
            node_features_avg += node_features

        # 每个片段的预测结果
        seizure_prob = probs[1]
        pred_label = "癫痫发作" if seizure_prob > 0.5 else "正常"
        print(f"  片段 [{i+1}/{len(segments)}]: 发作概率={seizure_prob:.4f} ({pred_label})")

    causal_adj_avg /= len(segments)
    node_features_avg /= len(segments)

    # ---- 汇总结果 ----
    print_sep("预测结果汇总")
    all_probs = np.array(all_probs)
    avg_prob = np.mean(all_probs)
    std_prob = np.std(all_probs)
    max_prob = np.max(all_probs)
    min_prob = np.min(all_probs)

    print(f"  总片段数: {len(segments)}")
    print(f"  平均发作概率: {avg_prob:.4f}")
    print(f"  概率范围: [{min_prob:.4f}, {max_prob:.4f}]")
    print(f"  概率标准差: {std_prob:.4f}")

    final_label = "癫痫发作" if avg_prob > 0.5 else "正常"
    confidence = abs(avg_prob - 0.5) * 2  # 0~1 的置信度

    print(f"\n  {'='*50}")
    print(f"  最终诊断: {final_label}")
    print(f"  发作概率: {avg_prob:.4f} ({avg_prob*100:.1f}%)")
    print(f"  置信度: {confidence:.2%}")
    print(f"  {'='*50}")

    # 因果矩阵统计
    print(f"\n  因果邻接矩阵分析 (23×23):")
    print(f"    矩阵均值: {np.mean(causal_adj_avg):.4f}")
    print(f"    矩阵标准差: {np.std(causal_adj_avg):.4f}")
    print(f"    最大连接强度: {np.max(causal_adj_avg):.4f}")
    print(f"    最小连接强度: {np.min(causal_adj_avg):.4f}")

    # 找出因果强度最强的前5对通道
    adj_copy = causal_adj_avg.copy()
    np.fill_diagonal(adj_copy, -1)  # 排除对角线
    flat_idx = np.argmax(adj_copy)
    i, j = flat_idx // 23, flat_idx % 23
    print(f"    最强因果边: 导联 {i} → 导联 {j}, 强度={causal_adj_avg[i,j]:.4f}")

    total_time = time.time() - t_start
    print(f"\n  总耗时: {total_time:.2f}s (平均每片段 {total_time/len(segments):.3f}s)")

    return {
        'filepath': filepath,
        'label': final_label,
        'avg_prob': float(avg_prob),
        'confidence': float(confidence),
        'all_probs': all_probs.tolist(),
        'std_prob': float(std_prob),
        'min_prob': float(min_prob),
        'max_prob': float(max_prob),
        'causal_adj': causal_adj_avg.tolist(),
        'node_features': node_features_avg.tolist(),
        'n_segments': len(segments),
        'total_time_sec': round(total_time, 3),
    }


# ============================================================================
# 4. 工具函数
# ============================================================================

def print_sep(title=""):
    """打印分隔标题"""
    if title:
        print(f"\n{'─'*70}")
        print(f"  {title}")
        print(f"{'─'*70}")
    else:
        print(f"{'─'*70}")


def print_banner():
    print(r"""
╔══════════════════════════════════════════════════════════════════╗
║                  Student Model 癫痫发作预测系统                      ║
║                                                                      ║
║  模型: SingleNodeInferenceStudent (单导联因果推理学生网络)            ║
║  输入: 单导联 EEG 时序信号                                             ║
║  输出: 癫痫发作概率 + 因果邻接矩阵                                      ║
╚══════════════════════════════════════════════════════════════════╝
    """)


# ============================================================================
# 5. 主程序入口
# ============================================================================

def main():
    print_banner()

    # ---- 配置路径 ----
    MODEL_PATH = input("请输入模型文件路径 (student.pth): ").strip()
    if not MODEL_PATH:
        MODEL_PATH = "models/student_model.pth"

    INPUT_PATH = input("请输入 EEG 数据文件路径或文件夹路径: ").strip()

    # 加载模型
    model, device = load_model(MODEL_PATH)

    # 判断输入是文件还是文件夹
    if os.path.isdir(INPUT_PATH):
        files = []
        for f in os.listdir(INPUT_PATH):
            ext = f.rsplit('.', 1)[-1].lower()
            if ext in ('edf', 'npy', 'npz', 'csv', 'txt', 'mat'):
                files.append(os.path.join(INPUT_PATH, f))
        files.sort()

        if not files:
            print("文件夹中没有找到支持的 EEG 文件 (.edf/.npy/.npz/.csv/.txt/.mat)")
            return

        print(f"\n在文件夹中找到 {len(files)} 个 EEG 文件:")
        for f in files:
            print(f"  - {os.path.basename(f)}")

        results = []
        for filepath in files:
            result = predict_file(model, filepath, device)
            results.append(result)
            print("\n")

        # 批量汇总
        print_sep("批量文件预测汇总")
        print(f"{'文件名':<30} {'预测结果':<10} {'发作概率':<10} {'置信度':<8}")
        print("-" * 65)
        for r in results:
            fname = os.path.basename(r['filepath'])
            print(f"{fname:<30} {r['label']:<10} {r['avg_prob']:<10.4f} {r['confidence']:<8.2%}")

    elif os.path.isfile(INPUT_PATH):
        result = predict_file(model, INPUT_PATH, device)
    else:
        print(f"路径不存在: {INPUT_PATH}")
        return

    print("\n预测完成!")


if __name__ == '__main__':
    main()
