import os
import numpy as np
import torch
import torch.nn as nn

from services.tci_net import (
    SingleNodeInferenceStudent,
    TemporalCausalGraphTeacher,
    GraphInferenceNetwork,
    CausalGraphLearner,
    GraphConvNet,
)


class MultiScaleChannelEncoder(nn.Module):
    def __init__(self, time_steps=512, embed_dim=256):
        super().__init__()
        self.scale1 = nn.Sequential(
            nn.Conv1d(1, 64, kernel_size=7, padding=3),
            nn.BatchNorm1d(64),
            nn.ReLU(),
            nn.MaxPool1d(2),
        )
        self.scale2 = nn.Sequential(
            nn.Conv1d(1, 64, kernel_size=15, padding=7),
            nn.BatchNorm1d(64),
            nn.ReLU(),
            nn.MaxPool1d(2),
        )
        self.scale3 = nn.Sequential(
            nn.Conv1d(1, 64, kernel_size=31, padding=15),
            nn.BatchNorm1d(64),
            nn.ReLU(),
            nn.MaxPool1d(2),
        )
        self.fusion = nn.Sequential(
            nn.Linear(192, embed_dim),
            nn.LayerNorm(embed_dim),
            nn.ReLU(),
            nn.Dropout(0.2),
        )
        self.adaptive_pool = nn.AdaptiveAvgPool1d(1)

    def forward(self, x):
        x = x.unsqueeze(1)
        feat1 = self.adaptive_pool(self.scale1(x)).squeeze(-1)
        feat2 = self.adaptive_pool(self.scale2(x)).squeeze(-1)
        feat3 = self.adaptive_pool(self.scale3(x)).squeeze(-1)
        feat = torch.cat([feat1, feat2, feat3], dim=1)
        return self.fusion(feat)


class EnhancedVerifiableStudentCompat(nn.Module):
    def __init__(self, n_channels=23, time_steps=512, embed_dim=256, graph_dim=512, n_classes=2):
        super().__init__()
        self.n_channels = n_channels
        self.embed_dim = embed_dim
        self.observed_encoder = MultiScaleChannelEncoder(time_steps=time_steps, embed_dim=embed_dim)

        self.n_inferred = n_channels - 1
        
        # 改进：queries 由输入信号动态生成，而不是纯可学习参数
        # 这确保 queries 包含输入信号的信息
        self.query_generator = nn.Sequential(
            nn.Linear(embed_dim, embed_dim),
            nn.LayerNorm(embed_dim),
            nn.GELU(),
        )
        self.position_embed = nn.Parameter(torch.randn(self.n_inferred, embed_dim) * 0.1)

        decoder_layer = nn.TransformerDecoderLayer(
            d_model=embed_dim,
            nhead=8,
            dim_feedforward=embed_dim * 4,
            dropout=0.1,
            batch_first=True,
            activation='gelu',
        )
        self.inference_decoder = nn.TransformerDecoder(decoder_layer, num_layers=3)

        self.inference_projection = nn.Sequential(
            nn.Linear(embed_dim, embed_dim),
            nn.LayerNorm(embed_dim),
            nn.GELU(),
            nn.Dropout(0.1),
            nn.Linear(embed_dim, embed_dim),
            nn.LayerNorm(embed_dim),
        )
        
        # 残差连接，增强输入信号的影响
        self.residual_scale = nn.Parameter(torch.tensor(0.1))

        self.causal_graph_learner = CausalGraphLearner(embed_dim=embed_dim, n_channels=n_channels)
        self.graph_conv = GraphConvNet(embed_dim=embed_dim, hidden_dim=embed_dim, n_layers=3)

        self.graph_aggregator = nn.Sequential(
            nn.Linear(embed_dim * n_channels, graph_dim),
            nn.LayerNorm(graph_dim),
            nn.GELU(),
            nn.Dropout(0.2),
            nn.Linear(graph_dim, graph_dim // 2),
            nn.LayerNorm(graph_dim // 2),
            nn.GELU(),
            nn.Dropout(0.1),
        )

        self.classifier = nn.Sequential(
            nn.Linear(graph_dim // 2, 256),
            nn.LayerNorm(256),
            nn.GELU(),
            nn.Dropout(0.1),
            nn.Linear(256, n_classes),
        )

        self.real_channel_encoder = MultiScaleChannelEncoder(time_steps=time_steps, embed_dim=embed_dim)

    def forward(self, x_observed):
        if x_observed.dim() == 3 and x_observed.shape[1] == 1:
            x_observed = x_observed.squeeze(1)

        batch_size = x_observed.shape[0]
        h_observed = self.observed_encoder(x_observed)
        
        # 关键改进：queries 由输入信号动态生成，而不是纯可学习参数
        # 这确保 queries 包含输入信号的信息
        queries = self.query_generator(h_observed)
        queries = queries.unsqueeze(1)  # (batch, 1, embed_dim)
        queries = queries + self.position_embed.unsqueeze(0)  # 添加位置编码
        queries = queries.expand(-1, self.n_inferred, -1)  # (batch, n_inferred, embed_dim)
        
        # 改进：memory 使用原始编码，不压缩为单一向量
        memory = h_observed.unsqueeze(1)  # (batch, 1, embed_dim)

        h_inferred = self.inference_decoder(queries, memory)
        
        # 残差连接：让原始输入信号直接影响推断结果
        # 计算与观测信号的相似度作为初始推断
        init_inferred = torch.tanh(h_observed.unsqueeze(1))  # (batch, 1, embed_dim)
        init_inferred = init_inferred.expand(-1, self.n_inferred, -1)
        h_inferred = h_inferred + self.residual_scale * init_inferred
        
        h_inferred = self.inference_projection(h_inferred)

        node_features = torch.cat([h_observed.unsqueeze(1), h_inferred], dim=1)
        causal_adj = self.causal_graph_learner(node_features)
        graph_node_features = self.graph_conv(node_features, causal_adj)

        graph_feature = self.graph_aggregator(graph_node_features.view(batch_size, -1))
        logits = self.classifier(graph_feature)
        return logits, causal_adj, node_features, graph_feature


class ModelService:
    def __init__(self, model_dir='models'):
        self.model = None
        self.model_dir = model_dir
        self.device = None
        self.model_kind = None

    @staticmethod
    def _extract_state_dict(checkpoint):
        if isinstance(checkpoint, dict):
            state_dict = checkpoint.get('model_state_dict', checkpoint.get('state_dict', checkpoint))
        else:
            state_dict = None

        if isinstance(state_dict, dict) and state_dict and all(k.startswith('module.') for k in state_dict.keys()):
            state_dict = {k.replace('module.', ''): v for k, v in state_dict.items()}
        return state_dict

    @staticmethod
    def _infer_architecture(state_dict):
        keys = set(state_dict.keys())
        
        # 检查是否为 CompatibleTeacherModel (teacher_plan_a.pth)
        # 特征: channel_encoders.X.temporal_conv.0.weight shape 为 [32, 1, 7]
        has_temporal_conv = any('temporal_conv.0.weight' in k for k in keys)
        has_compatible_encoder = False
        if has_temporal_conv:
            for k in keys:
                if k.startswith('channel_encoders.') and 'temporal_conv.0.weight' in k:
                    if state_dict[k].shape == torch.Size([32, 1, 7]):
                        has_compatible_encoder = True
                        break
        
        # Teacher 模型检测
        if any(k.startswith('channel_encoders.') for k in keys):
            n_classes = 2
            for k in ('classifier.4.weight', 'classifier.4.bias', 'classifier.3.weight', 'classifier.3.bias'):
                if k in keys and state_dict[k].dim() >= 1:
                    n_classes = int(state_dict[k].shape[0])
                    break
            max_idx = -1
            for k in keys:
                if k.startswith('channel_encoders.'):
                    parts = k.split('.')
                    if len(parts) > 1 and parts[1].isdigit():
                        max_idx = max(max_idx, int(parts[1]))
            n_channels = int(max_idx + 1) if max_idx >= 0 else 23
            
            # 区分 Teacher 模型类型
            if has_compatible_encoder:
                # CompatibleTeacherModel (兼容 teacher_plan_a.pth)
                embed_dim = int(state_dict['causal_graph_learner.query.weight'].shape[0])
                graph_dim = int(state_dict['graph_aggregator.0.weight'].shape[0]) if 'graph_aggregator.0.weight' in keys else 256
                return {
                    'kind': 'compatible_teacher',
                    'n_channels': n_channels,
                    'time_steps': 512,
                    'embed_dim': embed_dim,
                    'graph_dim': graph_dim,
                    'n_classes': n_classes,
                }
            else:
                # TemporalCausalGraphTeacher (多分支编码器)
                embed_dim = int(state_dict['causal_graph_learner.query.weight'].shape[0]) if 'causal_graph_learner.query.weight' in keys else 128
                graph_dim = int(state_dict['graph_aggregator.0.weight'].shape[0]) if 'graph_aggregator.0.weight' in keys else 256
                return {
                    'kind': 'teacher',
                    'n_channels': n_channels,
                    'time_steps': 512,
                    'embed_dim': embed_dim,
                    'graph_dim': graph_dim,
                    'n_classes': n_classes,
                }

        # EnhancedVerifiableStudent (student_model.pth)
        if 'observed_encoder.scale1.0.weight' in keys and 'channel_queries' in keys and 'position_embed' in keys:
            embed_dim = state_dict['causal_graph_learner.query.weight'].shape[0]
            graph_dim = state_dict['graph_aggregator.0.weight'].shape[0]
            n_channels = state_dict['graph_aggregator.0.weight'].shape[1] // embed_dim
            n_classes = state_dict['classifier.4.weight'].shape[0] if 'classifier.4.weight' in keys else (
                state_dict['classifier.3.weight'].shape[0] if 'classifier.3.weight' in keys else 2)
            return {'kind': 'enhanced_verifiable', 'n_channels': int(n_channels), 'embed_dim': int(embed_dim), 'graph_dim': int(graph_dim), 'n_classes': int(n_classes)}

        # EnhancedVerifiableStudent variant (no observed_encoder, has inference_projection)
        if 'inference_projection.0.weight' in keys and 'graph_inference' not in keys:
            embed_dim = state_dict['causal_graph_learner.query.weight'].shape[0]
            graph_dim = state_dict['graph_aggregator.0.weight'].shape[0]
            n_channels = state_dict['graph_aggregator.0.weight'].shape[1] // embed_dim
            n_classes = state_dict.get('classifier.4.weight', state_dict.get('classifier.3.weight', torch.tensor([2]))).shape[0]
            return {'kind': 'enhanced_verifiable', 'n_channels': int(n_channels), 'embed_dim': int(embed_dim), 'graph_dim': int(graph_dim), 'n_classes': int(n_classes)}

        # SingleNodeInferenceStudent
        if 'graph_inference.node_position_embed.weight' in keys or 'inference_projection.0.weight' in keys:
            embed_dim = state_dict['causal_graph_learner.query.weight'].shape[0]
            graph_dim = state_dict['graph_aggregator.0.weight'].shape[0]
            n_classes = state_dict.get('classifier.4.weight', state_dict.get('classifier.3.weight', torch.tensor([2]))).shape[0]
            return {'kind': 'single_node', 'n_channels': 23, 'time_steps': 512, 'embed_dim': int(embed_dim), 'graph_dim': int(graph_dim), 'n_classes': int(n_classes)}

    def load(self):
        self.device = 'cuda' if torch.cuda.is_available() else 'cpu'
        abs_path = os.path.abspath(os.path.join(self.model_dir, 'student_model.pth'))
        print(f"[ModelService] 尝试加载模型: {abs_path}")

        if not os.path.exists(abs_path):
            raise FileNotFoundError(f"模型文件不存在: {abs_path}")

        try:
            checkpoint = torch.load(abs_path, map_location=self.device, weights_only=False)
            print(f"[ModelService] checkpoint 类型: {type(checkpoint)}")

            if isinstance(checkpoint, torch.nn.Module):
                self.model = checkpoint
                self.model_kind = 'module_object'
            else:
                state_dict = self._extract_state_dict(checkpoint)
                if not isinstance(state_dict, dict) or len(state_dict) == 0:
                    raise RuntimeError('checkpoint 中未找到有效 state_dict')

                arch = self._infer_architecture(state_dict)
                self.model_kind = arch['kind']
                print(f"[ModelService] 自动识别模型类型: {self.model_kind}")
                print(f"[ModelService] 识别参数: {arch}")

                if arch['kind'] == 'enhanced_verifiable':
                    self.model = EnhancedVerifiableStudentCompat(
                        n_channels=arch['n_channels'],
                        time_steps=512,
                        embed_dim=arch['embed_dim'],
                        graph_dim=arch['graph_dim'],
                        n_classes=arch['n_classes'],
                    )
                elif arch['kind'] == 'compatible_teacher':
                    self.model = CompatibleTeacherModel(
                        n_channels=arch['n_channels'],
                        time_steps=512,
                        embed_dim=arch['embed_dim'],
                        graph_dim=arch['graph_dim'],
                        n_classes=arch['n_classes'],
                    )
                elif arch['kind'] == 'teacher':
                    self.model = TemporalCausalGraphTeacher(
                        n_channels=arch['n_channels'],
                        time_steps=arch['time_steps'],
                        embed_dim=arch['embed_dim'],
                        graph_dim=arch['graph_dim'],
                        n_classes=arch['n_classes'],
                    )
                else:
                    self.model = SingleNodeInferenceStudent(
                        n_channels=arch['n_channels'],
                        time_steps=arch['time_steps'],
                        embed_dim=arch['embed_dim'],
                        graph_dim=arch['graph_dim'],
                        n_classes=arch['n_classes'],
                    )

                # 从 checkpoint 重建 graph_aggregator 和 classifier（自动适配维度）
                if hasattr(self.model, '_rebuild_classifier_from_checkpoint'):
                    self.model._rebuild_classifier_from_checkpoint(state_dict)
                elif hasattr(self.model, '_rebuild_from_checkpoint'):
                    self.model._rebuild_from_checkpoint(state_dict)

                missing, unexpected = self.model.load_state_dict(state_dict, strict=False)
                if missing:
                    print(f"[ModelService] 缺失键数量: {len(missing)} (示例: {missing[:5]})")
                if unexpected:
                    print(f"[ModelService] 多余键数量: {len(unexpected)} (示例: {unexpected[:5]})")

                # 如果大量缺失，会导致输出接近常数（~50%）
                total = len(state_dict.keys())
                if total > 0 and len(missing) / total > 0.30:
                    raise RuntimeError(
                        f"模型权重与当前代码架构不匹配：missing={len(missing)}/{total} "
                        f"({len(missing) / total:.0%}). 请确认上传/放置的 .pth 与该项目模型类型一致。"
                    )

            self.model.to(self.device)
            self.model.eval()
            total_params = sum(p.numel() for p in self.model.parameters())
            print('[ModelService] 模型加载成功')
            print(f"[ModelService]    类型: {self.model_kind}")
            print(f"[ModelService]    设备: {self.device}")
            print(f"[ModelService]    参数量: {total_params:,}")

        except Exception as e:
            self.model = None
            self.model_kind = None
            import traceback
            print('[ModelService] 详细错误:')
            traceback.print_exc()
            raise RuntimeError(f"模型加载失败: {e}") from e

    def is_loaded(self):
        return self.model is not None

    def predict(self, segments, _emit_log=None):
        if _emit_log is None:
            _emit_log = lambda m: None

        if self.model is None:
            raise RuntimeError('模型未加载，请先调用 load() 并确保加载成功。')

        segs = np.array(segments, dtype=np.float32)

        if segs.ndim == 1:
            segs = segs.reshape(1, 1, -1)
        elif segs.ndim == 2:
            if self.model_kind in ('teacher', 'compatible_teacher'):
                segs = segs[np.newaxis, :, :]
            else:
                segs = segs[:, np.newaxis, :]
        elif segs.ndim == 3:
            if segs.shape[1] < segs.shape[2]:
                pass
            else:
                segs = np.transpose(segs, (0, 2, 1))
        else:
            raise ValueError(f'输入维度不支持: {segs.shape}')

        if self.model_kind not in ('teacher', 'compatible_teacher') and segs.shape[1] != 1:
            raise ValueError(f'当前模型类型={self.model_kind}，期望输入 (N,1,T)，但得到 {segs.shape}')

        tensor = torch.FloatTensor(segs).to(self.device)

        _emit_log(f'[数据准备] 输入 shape: {tensor.shape}, dtype: {tensor.dtype}, 设备: {self.device}')

        _emit_log('[推理管线]')
        _emit_log(' ├─ [1/5] MultiScaleChannelEncoder — 三支路卷积提取时序特征')
        _emit_log(' │    └─ 分支1: Conv1d(kernel=7) + BN + ReLU + MaxPool')
        _emit_log(' │    └─ 分支2: Conv1d(kernel=15) + BN + ReLU + MaxPool')
        _emit_log(' │    └─ 分支3: Conv1d(kernel=31) + BN + ReLU + MaxPool')
        _emit_log(' │    └─ concat(192-dim) → Linear → LayerNorm → ReLU → Dropout(0.2)')

        if self.model_kind not in ('teacher', 'compatible_teacher'):
            _emit_log('')
            _emit_log(' ├─ [2/5] GraphInferenceNetwork — 从单导联推断其余 22 个虚拟导联')
            _emit_log(' │    └─ QueryGenerator: Linear(256→256) + LayerNorm + GELU')
            _emit_log(' │    └─ PositionEmbedding: 可学习位置编码 (22, 256)')
            _emit_log(' │    └─ TransformerDecoderLayer: d_model=256, nhead=8, dim_ff=1024')
            _emit_log(' │    └─ 残差连接: init_inferred = tanh(h_observed) + residual_scale × init')
            _emit_log(' │    └─ InferenceProjection: Linear → LayerNorm → GELU → Dropout')

        _emit_log('')
        _emit_log(' ├─ [3/5] CausalGraphLearner — 注意力机制学习 23×23 因果邻接矩阵')
        _emit_log(' │    └─ Q = query(node_features), K = key(node_features), V = value(node_features)')
        _emit_log(' │    └─ scores = softmax(QK^T / √d)')
        _emit_log(' │    └─ mask对角线 → 行归一化')
        _emit_log(' │    └─ temperature=1.0, Softmax → 因果邻接矩阵 adj[i][j] = 影响强度')

        _emit_log('')
        _emit_log(' ├─ [4/5] GraphConvNet — 图卷积网络 (2层 GCN)')
        _emit_log(' │    └─ GCN Layer 1: ReLU(Linear(adj @ node_features))')
        _emit_log(' │    └─ GCN Layer 2: ReLU(Linear(adj @ hidden))')

        _emit_log('')
        _emit_log(' └─ [5/5] GraphAggregator + MLP 分类器')
        _emit_log('      └─ Flatten(23×256) → Linear(5888→512) → LayerNorm → GELU → Dropout(0.2)')
        _emit_log('      └─ Linear(512→256) → LayerNorm → GELU → Dropout(0.1)')
        _emit_log('      └─ Linear(256→2) → Softmax → 发作概率')

        _emit_log('')
        _emit_log('[前向传播] 正在计算...')

        with torch.no_grad():
            outputs = self.model(tensor)
            if not isinstance(outputs, (tuple, list)) or len(outputs) < 3:
                raise RuntimeError('Model output format error')

            logits, causal_adj, node_features = outputs[0], outputs[1], outputs[2]

            _emit_log(f'[前向传播完成]')
            _emit_log(f'   ├─ Logits shape: {logits.shape}  (batch, n_classes)')
            _emit_log(f'   ├─ Causal adj shape: {causal_adj.shape}  (batch, n_channels, n_channels)')
            _emit_log(f'   └─ Node features shape: {node_features.shape}  (batch, n_channels, embed_dim)')

            probs_tensor = torch.softmax(logits, dim=1)[:, 1]
            probs = probs_tensor.cpu().numpy().tolist()

            _emit_log(f'[概率输出]')
            _emit_log(f'   ├─ 各分段概率范围: [{min(probs):.4f}, {max(probs):.4f}]')
            _emit_log(f'   ├─ 平均发作概率: {np.mean(probs):.4f}')
            _emit_log(f'   └─ 概率标准差: {np.std(probs):.4f}')

            adj = causal_adj[-1].detach().cpu().numpy().tolist()
            nodes = node_features[-1].detach().cpu().numpy().tolist()

        _emit_log('[推理完成] ✓')

        return {'probs': probs, 'causal_adj': adj, 'node_features': nodes}
