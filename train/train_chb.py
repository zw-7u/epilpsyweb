"""
TCI-Net 训练脚本 - CHB-MIT 数据集
"""

import os
import sys
import time
import glob
import random
import numpy as np
import torch
import torch.nn as nn
from torch.utils.data import Dataset, DataLoader
from datetime import datetime

# 导入网络架构
from services.tci_net import (
    TemporalCausalGraphTeacher,
    SingleNodeInferenceStudent,
    TCINetLoss,
)


def load_edf_file(filepath):
    """加载单个 EDF 文件"""
    try:
        import mne
        raw = mne.io.read_raw_edf(filepath, preload=False, verbose=False)
        data = raw.get_data()  # shape: (n_channels, n_times)
        sfreq = raw.info['sfreq']
        return data, sfreq
    except:
        return None, None


def preprocess_eeg_data(data, sfreq, target_sfreq=256, duration_sec=2):
    """
    预处理 EEG 数据
    - 带通滤波 (0.5-50Hz)
    - 重采样
    - 分段
    """
    try:
        from scipy import signal
        
        # 目标采样率
        target_len = int(data.shape[1] / sfreq * target_sfreq)
        
        segments = []
        
        # 分段处理
        segment_len = int(duration_sec * target_sfreq)  # 512 samples
        step = segment_len // 4  # 75% overlap
        
        for start in range(0, data.shape[1] - segment_len, step):
            segment = data[:, start:start + segment_len]
            
            # 重新采样
            if sfreq != target_sfreq:
                resampled = signal.resample(segment, segment_len, axis=1)
            else:
                resampled = segment
            
            # 带通滤波 (0.5-50Hz)
            nyq = target_sfreq / 2
            low = 0.5 / nyq
            high = min(50 / nyq, 0.99)
            if low < high:
                b, a = signal.butter(4, [low, high], btype='band')
                try:
                    resampled = signal.filtfilt(b, a, resampled, axis=1)
                except:
                    pass
            
            # Z-score 标准化
            mean = resampled.mean(axis=1, keepdims=True)
            std = resampled.std(axis=1, keepdims=True) + 1e-8
            resampled = (resampled - mean) / std
            
            segments.append(resampled.astype(np.float32))
        
        return segments
    except Exception as e:
        return []


class CHBmitDataset(Dataset):
    """CHB-MIT 数据集加载器"""
    
    def __init__(self, data_dir, time_steps=512, use_all_channels=True, 
                 max_files_per_folder=5, max_samples=2000, folders_to_use=None,
                 augment=True):
        self.data = []
        self.labels = []
        self.time_steps = time_steps
        self.use_all_channels = use_all_channels
        self.augment = augment
        
        print(f"[DataLoader] Loading from: {data_dir}")
        print(f"[DataLoader] Max samples: {max_samples}")
        
        # 查找所有 data* 文件夹
        data_folders = sorted(glob.glob(os.path.join(data_dir, "data*")))
        
        if folders_to_use:
            data_folders = [f for f in data_folders if os.path.basename(f) in folders_to_use]
        
        print(f"[DataLoader] Found {len(data_folders)} folders")
        
        total_files = 0
        
        for folder in data_folders:
            folder_name = os.path.basename(folder)
            
            # 获取 EDF 文件
            edf_files = glob.glob(os.path.join(folder, "chb*.edf"))
            edf_files = sorted(edf_files)[:max_files_per_folder]
            
            # 检查是否有对应的 seizure 标注
            seizure_annotations = {}
            for edf_file in edf_files:
                seizure_file = edf_file + ".seizures"
                if os.path.exists(seizure_file):
                    seizure_annotations[edf_file] = True
            
            for edf_file in edf_files:
                is_seizure = edf_file in seizure_annotations
                label = 1 if is_seizure else 0
                
                # 加载 EDF
                data, sfreq = load_edf_file(edf_file)
                if data is None:
                    continue
                
                # 预处理
                segments = preprocess_eeg_data(data, sfreq, target_sfreq=256, duration_sec=time_steps/256)
                
                if len(segments) == 0:
                    continue
                
                # 限制每个文件的样本数
                max_per_file = max(1, len(segments) // 2)
                
                for i, seg in enumerate(segments[:max_per_file]):
                    if seg.shape == (23, time_steps):
                        self.data.append(seg)
                        self.labels.append(label)
                        
                        if len(self.data) >= max_samples:
                            break
                
                total_files += 1
                
                if len(self.data) >= max_samples:
                    break
            
            if len(self.data) >= max_samples:
                break
        
        if len(self.data) == 0:
            raise ValueError("No valid data loaded!")
        
        self.data = np.array(self.data)
        self.labels = np.array(self.labels)
        
        # 打乱
        indices = np.random.permutation(len(self.data))
        self.data = self.data[indices]
        self.labels = self.labels[indices]
        
        print(f"[DataLoader] Loaded {len(self.data)} samples from {total_files} files")
        print(f"[DataLoader] Normal: {(self.labels == 0).sum()} ({(self.labels == 0).mean()*100:.1f}%)")
        print(f"[DataLoader] Seizure: {(self.labels == 1).sum()} ({(self.labels == 1).mean()*100:.1f}%)")
    
    def __len__(self):
        return len(self.data)
    
    def __getitem__(self, idx):
        x = self.data[idx]
        y = self.labels[idx]
        
        if self.use_all_channels:
            x = torch.from_numpy(x).float()
        else:
            x = torch.from_numpy(x[0:1, :]).float()
        
        # 数据增强（仅训练时应用）
        if self.augment and random.random() < 0.5:
            # 随机时间偏移
            shift = random.randint(-32, 32)
            x = torch.roll(x, shifts=shift, dims=1)
        if self.augment and random.random() < 0.3:
            # 随机通道丢弃（模拟通道故障）
            n_drop = random.randint(1, 4)
            drop_channels = random.sample(range(x.shape[0]), n_drop)
            x[drop_channels] = 0
        
        return x, torch.tensor(y, dtype=torch.long)


def train_teacher(model, train_loader, val_loader, device, epochs=10, lr=0.001, 
                  save_path='../models/teacher_trained.pth', print_every=5):
    """训练 Teacher 模型"""
    
    print("\n" + "="*70)
    print("                    TEACHER MODEL TRAINING")
    print("="*70)
    print(f"Epochs: {epochs}")
    print(f"Device: {device}")
    print(f"Train batches: {len(train_loader)}")
    print(f"Val batches: {len(val_loader)}")
    print("="*70)
    
    model = model.to(device)
    optimizer = torch.optim.Adam(model.parameters(), lr=lr, weight_decay=5e-4)
    scheduler = torch.optim.lr_scheduler.ReduceLROnPlateau(optimizer, mode='max', factor=0.5, patience=3)
    criterion = nn.CrossEntropyLoss()
    grad_clip = 1.0
    
    best_acc = 0
    best_epoch = 0
    
    for epoch in range(1, epochs + 1):
        epoch_start = time.time()
        
        # ========== Training ==========
        model.train()
        train_loss = 0
        train_correct = 0
        train_total = 0
        
        for batch_idx, (data, labels) in enumerate(train_loader):
            data, labels = data.to(device), labels.to(device)
            
            optimizer.zero_grad()
            logits, _, _, _ = model(data)
            loss = criterion(logits, labels)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), grad_clip)
            optimizer.step()
            
            train_loss += loss.item()
            _, predicted = torch.max(logits, 1)
            train_total += labels.size(0)
            train_correct += (predicted == labels).sum().item()
            
            # 定期打印
            if (batch_idx + 1) % print_every == 0:
                acc = train_correct / train_total * 100
                print(f"  Epoch {epoch} | Batch {batch_idx+1}/{len(train_loader)} | "
                      f"Loss: {loss.item():.4f} | Acc: {acc:.1f}%")
        
        train_loss /= len(train_loader)
        train_acc = train_correct / train_total * 100
        
        # ========== Validation ==========
        model.eval()
        val_correct = 0
        val_total = 0
        
        with torch.no_grad():
            for data, labels in val_loader:
                data, labels = data.to(device), labels.to(device)
                logits, _, _, _ = model(data)
                _, predicted = torch.max(logits, 1)
                val_total += labels.size(0)
                val_correct += (predicted == labels).sum().item()
        
        val_acc = val_correct / val_total * 100
        scheduler.step(val_acc)
        
        epoch_time = time.time() - epoch_start
        
        # ========== Print Summary ==========
        print("-"*70)
        print(f"[Epoch {epoch}/{epochs}] Time: {epoch_time:.1f}s | LR: {optimizer.param_groups[0]['lr']:.6f}")
        print(f"[Train] Loss: {train_loss:.4f} | Acc: {train_acc:.2f}%")
        print(f"[Val]   Acc: {val_acc:.2f}%")
        
        # 保存最佳模型
        if val_acc > best_acc:
            best_acc = val_acc
            best_epoch = epoch
            torch.save(model.state_dict(), save_path)
            print(f"[SAVE] Best model saved! (Acc: {val_acc:.2f}%)")
        
        print("="*70)
    
    print(f"\n[Teacher Training Complete] Best Val Acc: {best_acc:.2f}% at Epoch {best_epoch}")
    
    return model, best_acc


def train_student_with_kd(teacher_model, student_model, train_loader, val_loader, 
                           device, epochs=10, lr=0.001, save_path='../models/student_trained.pth',
                           print_every=5):
    """使用知识蒸馏训练 Student 模型"""
    
    print("\n" + "="*70)
    print("               STUDENT MODEL TRAINING (Knowledge Distillation)")
    print("="*70)
    print(f"Epochs: {epochs}")
    print(f"Device: {device}")
    print(f"Train batches: {len(train_loader)}")
    print(f"Val batches: {len(val_loader)}")
    print("="*70)
    
    teacher_model = teacher_model.to(device)
    teacher_model.eval()
    
    student_model = student_model.to(device)
    optimizer = torch.optim.Adam(student_model.parameters(), lr=lr, weight_decay=5e-4)
    scheduler = torch.optim.lr_scheduler.ReduceLROnPlateau(optimizer, mode='max', factor=0.5, patience=3)
    criterion = TCINetLoss(alpha_kd=0.4, alpha_causal=0.3, alpha_node=0.2, alpha_graph=0.1, temperature=3.0)
    grad_clip = 1.0
    
    best_acc = 0
    best_epoch = 0
    
    for epoch in range(1, epochs + 1):
        epoch_start = time.time()
        
        # ========== Training ==========
        student_model.train()
        train_loss = 0
        train_correct = 0
        train_total = 0
        
        for batch_idx, (data, labels) in enumerate(train_loader):
            data, labels = data.to(device), labels.to(device)
            
            optimizer.zero_grad()
            
            # Teacher 前向传播
            with torch.no_grad():
                teacher_output = teacher_model(data)
            
            # Student 前向传播 (只用第一个通道)
            student_output = student_model(data[:, 0:1, :])
            
            # 知识蒸馏损失
            loss, loss_dict = criterion(student_output, teacher_output, labels)
            
            loss.backward()
            torch.nn.utils.clip_grad_norm_(student_model.parameters(), grad_clip)
            optimizer.step()
            
            train_loss += loss.item()
            student_logits = student_output[0]
            _, predicted = torch.max(student_logits, 1)
            train_total += labels.size(0)
            train_correct += (predicted == labels).sum().item()
            
            # 定期打印
            if (batch_idx + 1) % print_every == 0:
                acc = train_correct / train_total * 100
                causal_sparsity = (student_output[1] < 0.01).float().mean().item()
                print(f"  Epoch {epoch} | Batch {batch_idx+1}/{len(train_loader)}")
                print(f"    Loss: {loss.item():.4f} | Acc: {acc:.1f}% | Causal Sparsity: {causal_sparsity*100:.1f}%")
                print(f"    CE: {loss_dict['ce']:.4f} | KD: {loss_dict['kd']:.4f} | Causal: {loss_dict['causal']:.4f}")
        
        train_loss /= len(train_loader)
        train_acc = train_correct / train_total * 100
        
        # ========== Validation ==========
        student_model.eval()
        val_correct = 0
        val_total = 0
        
        with torch.no_grad():
            for data, labels in val_loader:
                data, labels = data.to(device), labels.to(device)
                teacher_output = teacher_model(data)
                student_output = student_model(data[:, 0:1, :])
                student_logits = student_output[0]
                _, predicted = torch.max(student_logits, 1)
                val_total += labels.size(0)
                val_correct += (predicted == labels).sum().item()
        
        val_acc = val_correct / val_total * 100
        scheduler.step(val_acc)
        
        epoch_time = time.time() - epoch_start
        
        # ========== Print Summary ==========
        print("-"*70)
        print(f"[Epoch {epoch}/{epochs}] Time: {epoch_time:.1f}s | LR: {optimizer.param_groups[0]['lr']:.6f}")
        print(f"[Loss] Total: {train_loss:.4f} | CE: {loss_dict['ce']:.4f} | KD: {loss_dict['kd']:.4f}")
        print(f"[Train] Acc: {train_acc:.2f}%")
        print(f"[Val]   Acc: {val_acc:.2f}%")
        
        # 保存最佳模型
        if val_acc > best_acc:
            best_acc = val_acc
            best_epoch = epoch
            torch.save(student_model.state_dict(), save_path)
            print(f"[SAVE] Best model saved! (Acc: {val_acc:.2f}%)")
        
        print("="*70)
    
    print(f"\n[Student Training Complete] Best Val Acc: {best_acc:.2f}% at Epoch {best_epoch}")
    
    return student_model, best_acc


def main():
    """主训练流程"""
    
    print("\n" + "#"*70)
    print("#" + " "*20 + "TCI-Net Training System" + " "*20 + "#")
    print("#"*70)
    print(f"Start Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("#"*70)
    
    # ========== 配置 ==========
    CONFIG = {
        # 数据集路径
        'data_dir': 'G:/波士顿数据集——CHB-MIT',
        
        # 模型参数
        'n_channels': 23,
        'time_steps': 512,
        'embed_dim': 128,
        'graph_dim': 256,
        'n_classes': 2,
        
        # 训练参数
        'batch_size': 16,       # 较小批次避免内存问题
        'epochs_teacher': 20,   # Teacher 训练轮数
        'epochs_student': 20,  # Student 训练轮数
        'lr': 0.0003,
        'val_ratio': 0.2,
        'grad_clip': 1.0,
        
        # 数据加载
        'max_samples': 3000,           # 最多加载样本数
        'max_files_per_folder': 8,      # 每个文件夹最多文件数
        'print_every': 10,              # 每隔多少 batch 打印一次
        
        # 保存路径
        'teacher_save_path': '../models/teacher_chb.pth',
        'student_save_path': '../models/student_chb.pth',
    }
    
    print("\n[Configuration]")
    print("-"*70)
    print(f"  Data Dir:      {CONFIG['data_dir']}")
    print(f"  Channels:      {CONFIG['n_channels']}")
    print(f"  Time Steps:    {CONFIG['time_steps']}")
    print(f"  Embed Dim:     {CONFIG['embed_dim']}")
    print(f"  Batch Size:    {CONFIG['batch_size']}")
    print(f"  Teacher Epochs: {CONFIG['epochs_teacher']}")
    print(f"  Student Epochs:  {CONFIG['epochs_student']}")
    print(f"  Max Samples:   {CONFIG['max_samples']}")
    print(f"  Teacher Save:  {CONFIG['teacher_save_path']}")
    print(f"  Student Save:  {CONFIG['student_save_path']}")
    print("-"*70)
    
    # ========== 确认开始 ==========
    print("\n" + "="*70)
    print("确认开始训练?")
    print("="*70)
    response = input("输入 y 开始训练，输入 n 取消: ").strip().lower()
    
    if response != 'y':
        print("训练已取消。")
        return
    
    print("\n开始训练...")
    
    # ========== 设备 ==========
    device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
    print(f"\n[Device] {device}")
    if torch.cuda.is_available():
        print(f"  GPU: {torch.cuda.get_device_name(0)}")
    
    # ========== 加载数据 ==========
    print("\n[Loading Data...]")
    
    dataset = CHBmitDataset(
        data_dir=CONFIG['data_dir'],
        time_steps=CONFIG['time_steps'],
        use_all_channels=True,
        max_files_per_folder=CONFIG['max_files_per_folder'],
        max_samples=CONFIG['max_samples']
    )
    
    # 划分训练集和验证集
    n_total = len(dataset)
    n_val = int(n_total * CONFIG['val_ratio'])
    n_train = n_total - n_val
    
    indices = list(range(n_total))
    random.shuffle(indices)
    train_indices = indices[:n_train]
    val_indices = indices[n_train:]
    
    train_dataset = torch.utils.data.Subset(dataset, train_indices)
    val_dataset = torch.utils.data.Subset(dataset, val_indices)
    
    # Student 数据集 (只用第一个通道)
    class SingleChannelDataset(torch.utils.data.Dataset):
        def __init__(self, subset):
            self.subset = subset
        
        def __len__(self):
            return len(self.subset)
        
        def __getitem__(self, idx):
            x, y = self.subset[idx]
            return x[0:1, :], y  # 只取第一个通道
    
    train_student_dataset = SingleChannelDataset(train_dataset)
    val_student_dataset = SingleChannelDataset(val_dataset)
    
    print(f"\n[DataSplit]")
    print(f"  Train: {len(train_dataset)} samples")
    print(f"  Val:   {len(val_dataset)} samples")
    
    # 创建 DataLoader
    train_loader = DataLoader(train_dataset, batch_size=CONFIG['batch_size'], 
                             shuffle=True, num_workers=0, pin_memory=True)
    val_loader = DataLoader(val_dataset, batch_size=CONFIG['batch_size'], 
                           shuffle=False, num_workers=0, pin_memory=True)
    student_train_loader = DataLoader(train_student_dataset, batch_size=CONFIG['batch_size'], 
                                      shuffle=True, num_workers=0, pin_memory=True)
    student_val_loader = DataLoader(val_student_dataset, batch_size=CONFIG['batch_size'], 
                                    shuffle=False, num_workers=0, pin_memory=True)
    
    print(f"  Train batches: {len(train_loader)}")
    print(f"  Val batches:   {len(val_loader)}")
    
    # ========== 创建模型 ==========
    print("\n[Creating Models]")
    print("-"*70)
    
    teacher_model = TemporalCausalGraphTeacher(
        n_channels=CONFIG['n_channels'],
        time_steps=CONFIG['time_steps'],
        embed_dim=CONFIG['embed_dim'],
        graph_dim=CONFIG['graph_dim'],
        n_classes=CONFIG['n_classes']
    )
    teacher_params = sum(p.numel() for p in teacher_model.parameters())
    
    student_model = SingleNodeInferenceStudent(
        n_channels=CONFIG['n_channels'],
        time_steps=CONFIG['time_steps'],
        embed_dim=CONFIG['embed_dim'],
        graph_dim=CONFIG['graph_dim'],
        n_classes=CONFIG['n_classes']
    )
    student_params = sum(p.numel() for p in student_model.parameters())
    
    print(f"Teacher: {teacher_params:,} parameters")
    print(f"Student: {student_params:,} parameters")
    print(f"Compression: {student_params/teacher_params*100:.1f}%")
    print("-"*70)
    
    # ========== 训练 Teacher ==========
    print("\n" + "#"*70)
    print("#" + " "*15 + "Phase 1: Teacher Model Training" + " "*15 + "#")
    print("#"*70)
    
    teacher_model, teacher_acc = train_teacher(
        teacher_model, train_loader, val_loader,
        device=device,
        epochs=CONFIG['epochs_teacher'],
        lr=CONFIG['lr'],
        save_path=CONFIG['teacher_save_path'],
        print_every=CONFIG['print_every']
    )
    
    # ========== 训练 Student (知识蒸馏) ==========
    print("\n" + "#"*70)
    print("#" + " "*12 + "Phase 2: Student Model Training (KD)" + " "*12 + "#")
    print("#"*70)
    
    student_model, student_acc = train_student_with_kd(
        teacher_model, student_model,
        student_train_loader, student_val_loader,
        device=device,
        epochs=CONFIG['epochs_student'],
        lr=CONFIG['lr'],
        save_path=CONFIG['student_save_path'],
        print_every=CONFIG['print_every']
    )
    
    # ========== 最终结果 ==========
    print("\n" + "#"*70)
    print("#" + " "*18 + "Training Complete!" + " "*27 + "#")
    print("#"*70)
    print(f"\n[Final Results]")
    print("-"*70)
    print(f"Teacher Model Accuracy: {teacher_acc:.2f}%")
    print(f"Student Model Accuracy: {student_acc:.2f}%")
    print(f"Knowledge Distillation: {student_acc/teacher_acc*100:.1f}%")
    print("-"*70)
    print(f"\n[Models Saved]")
    print(f"  Teacher: {CONFIG['teacher_save_path']}")
    print(f"  Student: {CONFIG['student_save_path']}")
    print(f"\nEnd Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("#"*70)


if __name__ == '__main__':
    main()
