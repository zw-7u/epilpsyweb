import torch
import torch.nn as nn
import torch.nn.functional as F
import numpy as np

class ChannelEncoder(nn.Module):
    """
    对单个导联的时序信号进行编码
    输入: (batch, time_steps)
    输出: (batch, embed_dim)
    """
    def __init__(self, time_steps=1024, embed_dim=128):
        super().__init__()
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
        x = x.unsqueeze(1)  # (batch, 1, time_steps)
        
        branch_outputs = [branch(x) for branch in self.branch_convs]
        x = torch.cat(branch_outputs, dim=1)
        x = self.temporal_conv(x)  # (batch, 128, 1)
        x = x.squeeze(-1)  # (batch, 128)
        
        x = self.projection(x)  # (batch, embed_dim)
        
        return x

class CausalGraphLearner(nn.Module):
    def __init__(self, embed_dim=128, n_channels=23):
        super().__init__()
        self.n_channels = n_channels
        self.embed_dim = embed_dim
        
        self.query = nn.Linear(embed_dim, embed_dim)
        self.key = nn.Linear(embed_dim, embed_dim)
        self.value = nn.Linear(embed_dim, embed_dim)
        
        self.temperature = nn.Parameter(torch.ones(1) * 0.5)
        
    def forward(self, node_features):
        batch_size = node_features.shape[0]
        
        Q = self.query(node_features)  # (batch, n_channels, embed_dim)
        K = self.key(node_features)
        V = self.value(node_features)
        
        scores = torch.matmul(Q, K.transpose(-2, -1)) / np.sqrt(self.embed_dim)

        causal_adj = F.softmax(scores / self.temperature, dim=-1)
        
        mask = torch.eye(self.n_channels, device=node_features.device).unsqueeze(0)
        causal_adj = causal_adj * (1 - mask)
        
        row_sum = causal_adj.sum(dim=-1, keepdim=True) + 1e-8
        causal_adj = causal_adj / row_sum
        
        return causal_adj


class GraphConvLayer(nn.Module):
    def __init__(self, in_dim, out_dim):
        super().__init__()
        self.linear = nn.Linear(in_dim, out_dim)
        self.activation = nn.ReLU()
        
    def forward(self, node_features, adj_matrix):
        aggregated = torch.matmul(adj_matrix, node_features)  # (batch, n_nodes, in_dim)
        output = self.linear(aggregated)  # (batch, n_nodes, out_dim)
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
        x = node_features
        for layer in self.layers:
            x = layer(x, adj_matrix)
        return x

class TemporalCausalGraphTeacher(nn.Module):
    def __init__(self, n_channels=23, time_steps=1024, embed_dim=128, 
                 graph_dim=256, n_classes=2):
        super().__init__()
        self.n_channels = n_channels
        self.embed_dim = embed_dim
        
        self.channel_encoders = nn.ModuleList([
            ChannelEncoder(time_steps, embed_dim) for _ in range(n_channels)
        ])
        
        self.causal_graph_learner = CausalGraphLearner(embed_dim, n_channels)
        
        self.graph_conv = GraphConvNet(embed_dim, embed_dim, n_layers=2)
        
        self.graph_aggregator = nn.Sequential(
            nn.Linear(embed_dim * n_channels, graph_dim),
            nn.LayerNorm(graph_dim),
            nn.ReLU(),
            nn.Dropout(0.3)
        )

        self.classifier = nn.Sequential(
            nn.Linear(graph_dim, 128),
            nn.LayerNorm(128),
            nn.ReLU(),
            nn.Dropout(0.2),
            nn.Linear(128, n_classes)
        )

    def _rebuild_from_checkpoint(self, state_dict):
        """从 checkpoint 重建 classifier"""
        keys = set(state_dict.keys())
        if not any('classifier' in k for k in keys):
            return
        if 'classifier.0.weight' in state_dict and 'classifier.4.weight' in state_dict:
            c0_w = state_dict['classifier.0.weight']
            c4_w = state_dict['classifier.4.weight']
            print(f"  [_rebuild] Teacher classifier: Linear({c0_w.shape[1]}→{c0_w.shape[0]}) → LN → ReLU → Drop → Linear({c0_w.shape[0]}→{c4_w.shape[0]})")
            self.classifier = nn.Sequential(
                nn.Linear(c0_w.shape[1], c0_w.shape[0]),
                nn.LayerNorm(c0_w.shape[0]),
                nn.ReLU(),
                nn.Dropout(0.2),
                nn.Linear(c0_w.shape[0], c4_w.shape[0])
            )
        elif 'classifier.0.weight' in state_dict and 'classifier.3.weight' in state_dict:
            c0_w = state_dict['classifier.0.weight']
            c3_w = state_dict['classifier.3.weight']
            print(f"  [_rebuild] Teacher classifier (GELU): Linear({c0_w.shape[1]}→{c0_w.shape[0]}) → LN → GELU → Drop → Linear({c0_w.shape[0]}→{c3_w.shape[0]})")
            self.classifier = nn.Sequential(
                nn.Linear(c0_w.shape[1], c0_w.shape[0]),
                nn.LayerNorm(c0_w.shape[0]),
                nn.GELU(),
                nn.Dropout(0.1),
                nn.Linear(c0_w.shape[0], c3_w.shape[0])
            )

    def forward(self, X_multi):
        batch_size = X_multi.shape[0]
        
        node_features = []
        for i in range(self.n_channels):
            feat = self.channel_encoders[i](X_multi[:, i, :])
            node_features.append(feat)
        node_features = torch.stack(node_features, dim=1)  # (batch, n_channels, embed_dim)
        
        causal_adj = self.causal_graph_learner(node_features)
        # causal_adj: (batch, n_channels, n_channels)
        
        graph_node_features = self.graph_conv(node_features, causal_adj)
        # graph_node_features: (batch, n_channels, embed_dim)
        
        graph_feature = graph_node_features.view(batch_size, -1)  # (batch, n_channels*embed_dim)
        graph_feature = self.graph_aggregator(graph_feature)  # (batch, graph_dim)

        logits = self.classifier(graph_feature)
        
        return logits, causal_adj, node_features, graph_feature


class GraphInferenceNetwork(nn.Module):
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
        batch_size = observed_node_feature.shape[0]
        device = observed_node_feature.device
        
        memory = observed_node_feature.unsqueeze(1)  # (batch, 1, embed_dim)
        
        queries = self.node_queries.unsqueeze(0).expand(batch_size, -1, -1)
        # queries: (batch, n_channels, embed_dim)
        
        positions = torch.arange(self.n_channels, device=device)
        position_embed = self.node_position_embed(positions).unsqueeze(0)
        queries = queries + position_embed
        
        inferred_nodes = self.transformer_decoder(queries, memory)
        # inferred_nodes: (batch, n_channels, embed_dim)
        
        return inferred_nodes


class SingleNodeInferenceStudent(nn.Module):
    def __init__(self, n_channels=23, time_steps=1024, embed_dim=128,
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
            nn.Dropout(0.6)  # 增加到0.6
        )
        
        self.classifier = nn.Sequential(
            nn.Linear(graph_dim, 256),
            nn.LayerNorm(256),
            nn.ReLU(),
            nn.Dropout(0.5),
            nn.Linear(256, n_classes)
        )

    def _rebuild_from_checkpoint(self, state_dict):
        """从 checkpoint 重建 graph_aggregator 和 classifier，确保与训练完全一致"""
        keys = set(state_dict.keys())
        if not any('classifier' in k for k in keys):
            return

        classifier_keys = sorted([k for k in keys if k.startswith('classifier.') and k.split('.')[1].isdigit()])
        print(f"  [_rebuild] classifier 权重: {classifier_keys}")

        if 'classifier.0.weight' in state_dict and 'classifier.4.weight' in state_dict:
            c0_w = state_dict['classifier.0.weight']
            c4_w = state_dict['classifier.4.weight']
            in_dim, hid_dim, n_cls = c0_w.shape[1], c0_w.shape[0], c4_w.shape[0]
            print(f"  [_rebuild] 重建 classifier: Linear({in_dim}→{hid_dim}) → LayerNorm → ReLU → Dropout → Linear({hid_dim}→{n_cls})")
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
            print(f"  [_rebuild] 重建 classifier (GELU版): Linear({c0_w.shape[1]}→{c0_w.shape[0]}) → LayerNorm → GELU → Dropout → Linear({c0_w.shape[0]}→{c3_w.shape[0]})")
            self.classifier = nn.Sequential(
                nn.Linear(c0_w.shape[1], c0_w.shape[0]),
                nn.LayerNorm(c0_w.shape[0]),
                nn.GELU(),
                nn.Dropout(0.1),
                nn.Linear(c0_w.shape[0], c3_w.shape[0])
            )

        # 重建 graph_aggregator（checkpoint 有 6 层，代码默认只有 3 层）
        agg_keys = sorted([k for k in keys if k.startswith('graph_aggregator.')])
        if len(agg_keys) > 4:
            print(f"  [_rebuild] 检测到 {len(agg_keys)} 个 aggregator 权重，扩展 graph_aggregator")
            g0_w = state_dict['graph_aggregator.0.weight']
            g4_w = state_dict['graph_aggregator.4.weight']
            g5_w = state_dict['graph_aggregator.5.weight']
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
            print(f"  [_rebuild] graph_aggregator 重建为: Linear({g0_w.shape[1]}→{g0_w.shape[0]}) → LN → ReLU → Drop → Linear({g4_w.shape[1]}→{g4_w.shape[0]}) → LN → GELU → Drop")

    _rebuild_classifier_from_ckpt = _rebuild_from_checkpoint

    def forward(self, X_single):
        batch_size = X_single.shape[0]

        if X_single.dim() == 3:
            X_single = X_single[:, 0, :]  # 取第一个导联

        observed_node_feature = self.node_encoder(X_single)
        # observed_node_feature: (batch, embed_dim)

        inferred_nodes = self.graph_inference(observed_node_feature)
        # inferred_nodes: (batch, n_channels, embed_dim)

        causal_adj = self.causal_graph_learner(inferred_nodes)
        # causal_adj: (batch, n_channels, n_channels)

        graph_node_features = self.graph_conv(inferred_nodes, causal_adj)

        graph_feature = graph_node_features.view(batch_size, -1)
        graph_feature = self.graph_aggregator(graph_feature)

        logits = self.classifier(graph_feature)

        return logits, causal_adj, inferred_nodes, graph_feature


class CausalConsistencyLoss(nn.Module):
    def __init__(self, lambda_sparse=0.01, lambda_dag=0.0):
        super().__init__()
        self.lambda_sparse = lambda_sparse
        self.lambda_dag = lambda_dag
        
    def forward(self, student_adj, teacher_adj):
        graph_loss = F.mse_loss(student_adj, teacher_adj)
        
        sparse_loss = torch.mean(torch.abs(student_adj))
        
        if self.lambda_dag > 0:
            n = student_adj.shape[1]

            A2 = torch.matmul(student_adj, student_adj)
            dag_loss = torch.mean(torch.diagonal(A2, dim1=-2, dim2=-1))
        else:
            dag_loss = torch.tensor(0.0, device=student_adj.device)
        
        total_loss = graph_loss + self.lambda_sparse * sparse_loss + self.lambda_dag * dag_loss
        
        return total_loss, {
            'graph': graph_loss.item(),
            'sparse': sparse_loss.item(),
            'dag': dag_loss.item() if isinstance(dag_loss, torch.Tensor) else 0.0
        }


class TCINetLoss(nn.Module):
    def __init__(self, alpha_kd=0.4, alpha_causal=0.3, alpha_node=0.2, 
                 alpha_graph=0.1, temperature=3.0):
        super().__init__()
        self.alpha_kd = alpha_kd
        self.alpha_causal = alpha_causal
        self.alpha_node = alpha_node
        self.alpha_graph = alpha_graph
        self.temperature = temperature
        
        self.ce_loss = nn.CrossEntropyLoss()
        self.causal_loss = CausalConsistencyLoss(lambda_sparse=0.01)
        self.mse_loss = nn.MSELoss()
        
    def kl_divergence(self, student_logits, teacher_logits):
        student_soft = F.log_softmax(student_logits / self.temperature, dim=1)
        teacher_soft = F.softmax(teacher_logits / self.temperature, dim=1)
        return F.kl_div(student_soft, teacher_soft, reduction='batchmean') * (self.temperature ** 2)
    
    def forward(self, student_output, teacher_output, labels):
        student_logits, student_adj, student_nodes, student_graph = student_output
        teacher_logits, teacher_adj, teacher_nodes, teacher_graph = teacher_output
        # 1. 分类损失
        loss_ce = self.ce_loss(student_logits, labels)
        # 2. 知识蒸馏损失
        loss_kd = self.kl_divergence(student_logits, teacher_logits.detach())
        # 3. 因果图一致性损失
        loss_causal, causal_details = self.causal_loss(student_adj, teacher_adj.detach())
        # 4. 节点特征对齐损失
        loss_node = self.mse_loss(student_nodes, teacher_nodes.detach())
        # 5. 图级特征对齐损失
        loss_graph = self.mse_loss(student_graph, teacher_graph.detach())
        # 总损失
        total_loss = (loss_ce + 
                     self.alpha_kd * loss_kd +
                     self.alpha_causal * loss_causal +
                     self.alpha_node * loss_node +
                     self.alpha_graph * loss_graph)
        
        loss_dict = {
            'total': total_loss.item(),
            'ce': loss_ce.item(),
            'kd': loss_kd.item(),
            'causal': loss_causal.item(),
            'causal_graph': causal_details['graph'],
            'causal_sparse': causal_details['sparse'],
            'node': loss_node.item(),
            'graph': loss_graph.item()
        }
        
        return total_loss, loss_dict

if __name__ == '__main__':
    print("TCI-Net: Temporal Causal Inference Network 测试")
    
    batch_size = 4
    n_channels = 23
    time_steps = 1024
    
    X_multi = torch.randn(batch_size, n_channels, time_steps)
    X_single = torch.randn(batch_size, 1, time_steps)
    labels = torch.randint(0, 2, (batch_size,))
    
    print(f"\n多导联输入: {X_multi.shape}")
    print(f"单导联输入: {X_single.shape}")
    print(f"标签: {labels}")

    print("\n创建Teacher网络（多导联 → 因果图）...")
    teacher = TemporalCausalGraphTeacher(n_channels=n_channels, time_steps=time_steps)
    print(f"Teacher参数量: {sum(p.numel() for p in teacher.parameters()):,}")
    
    print("\n创建Student网络（单导联 → 推断因果图）...")
    student = SingleNodeInferenceStudent(n_channels=n_channels, time_steps=time_steps)
    print(f"Student参数量: {sum(p.numel() for p in student.parameters()):,}")

    print("\n测试前向传播...")
    teacher_logits, teacher_adj, teacher_nodes, teacher_graph = teacher(X_multi)
    student_logits, student_adj, student_nodes, student_graph = student(X_single)
    
    print(f"\nTeacher输出:")
    print(f"  Logits: {teacher_logits.shape}")
    print(f"  因果邻接矩阵: {teacher_adj.shape}")
    print(f"  节点特征: {teacher_nodes.shape}")
    print(f"  图特征: {teacher_graph.shape}")
    
    print(f"\nStudent输出:")
    print(f"  Logits: {student_logits.shape}")
    print(f"  推断的因果邻接矩阵: {student_adj.shape}")
    print(f"  推断的节点特征: {student_nodes.shape}")
    print(f"  图特征: {student_graph.shape}")

    print("\n测试损失函数...")
    criterion = TCINetLoss()
    
    teacher_output = (teacher_logits, teacher_adj, teacher_nodes, teacher_graph)
    student_output = (student_logits, student_adj, student_nodes, student_graph)
    
    total_loss, loss_dict = criterion(student_output, teacher_output, labels)
    
    print(f"\n损失详情:")
    for name, value in loss_dict.items():
        print(f"  {name}: {value:.4f}")

    print(f"\n因果图分析:")
    print(f"  Teacher因果图稀疏度: {(teacher_adj < 0.01).float().mean():.2%}")
    print(f"  Student因果图稀疏度: {(student_adj < 0.01).float().mean():.2%}")
    print(f"  Teacher因果图示例（batch 0, 前5×5）:")
    print(teacher_adj[0, :5, :5].detach().numpy())
    print(f"  Student因果图示例（batch 0, 前5×5）:")
    print(student_adj[0, :5, :5].detach().numpy())
    
    print("\n" + "=" * 80)
    print("✅ TCI-Net框架测试通过！")
    print("=" * 80)
