import os
import numpy as np
from scipy import signal as sp_signal
import warnings
warnings.filterwarnings('ignore')

ENHANCED_CONFIG = {
    'target_fs': 256,
    'segment_length': 2,      
    'segment_overlap': 0.75,  
    'preictal_window': 30,
    'interictal_gap': 3600,
    'lowcut': 0.5,
    'highcut': 50,
    'notch_freq': 50,
}

TARGET_FS = ENHANCED_CONFIG['target_fs']
SEGMENT_LENGTH = ENHANCED_CONFIG['segment_length']
SEGMENT_OVERLAP = ENHANCED_CONFIG['segment_overlap']
LOWCUT = ENHANCED_CONFIG['lowcut']
HIGHCUT = ENHANCED_CONFIG['highcut']
NOTCH_FREQ = ENHANCED_CONFIG['notch_freq']


def bandpass_filter(data, lowcut, highcut, fs, order=5):
    """带通滤波"""
    nyq = 0.5 * fs
    low = lowcut / nyq
    high = highcut / nyq
    b, a = sp_signal.butter(order, [low, high], btype='band')
    filtered_data = sp_signal.filtfilt(b, a, data)
    return filtered_data


def notch_filter(data, notch_freq, fs, Q=30):
    """陷波滤波"""
    b, a = sp_signal.iirnotch(notch_freq, Q, fs)
    filtered_data = sp_signal.filtfilt(b, a, data)
    return filtered_data


def resample_signal(data, original_fs, target_fs):
    """重采样"""
    if original_fs == target_fs:
        return data
    num_samples = int(len(data) * target_fs / original_fs)
    resampled_data = sp_signal.resample(data, num_samples)
    return resampled_data


def standardize(data):
    """标准化"""
    return (data - np.mean(data)) / (np.std(data) + 1e-8)


def segment_signal_multichannel(data, segment_length, overlap, fs):
    """
    多导联分段
    """
    segment_samples = int(segment_length * fs)
    step_samples = int(segment_samples * (1 - overlap))

    n_channels, n_samples = data.shape
    segments = []

    for start in range(0, n_samples - segment_samples + 1, step_samples):
        segment = data[:, start:start + segment_samples]
        segments.append(segment)

    return segments




def load_eeg_file(filepath):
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
        raise ValueError(f'.mat 文件中未找到数值数组')

    else:
        raise ValueError(f'不支持的文件格式: .{ext}')



def full_pipeline(filepath, max_duration_sec=60, _emit_log=None):
    if _emit_log is None:
        _emit_log = lambda m: None

    raw_data, orig_fs = load_eeg_file(filepath)
    # raw_data: (n_channels, n_samples)

    n_channels = raw_data.shape[0]
    total_duration = raw_data.shape[1] / orig_fs
    print(f"[Preprocess] 加载完成: {n_channels} 导联, 采样率 {orig_fs}Hz, "
          f"时长 {total_duration:.1f}s")
    _emit_log(f'[数据加载] 导联数={n_channels}, 采样率={orig_fs}Hz, 时长={total_duration:.1f}s')

    if max_duration_sec and total_duration > max_duration_sec:
        max_samples = int(max_duration_sec * orig_fs)
        raw_data = raw_data[:, :max_samples]
        print(f"[Preprocess] 文件过长({total_duration:.0f}s)，网站展示截取前 {max_duration_sec}s")
        _emit_log(f'[数据截断] 时长超过 {max_duration_sec}s，截取前 {max_duration_sec}s (原始 {total_duration:.1f}s)')

    _emit_log(f'[步骤 1/5] 带通滤波: 0.5-50Hz Butterworth (order=5), 正在对 {n_channels} 个导联逐一滤波...')

    # 对每个导联独立预处理
    processed_channels = []
    for ch_idx in range(n_channels):
        ch_data = raw_data[ch_idx]
        ch_data = bandpass_filter(ch_data, LOWCUT, HIGHCUT, orig_fs)
        ch_data = notch_filter(ch_data, NOTCH_FREQ, orig_fs)
        ch_data = resample_signal(ch_data, orig_fs, TARGET_FS)
        ch_data = standardize(ch_data)
        processed_channels.append(ch_data)
        _emit_log(f'  导联 {ch_idx+1}/{n_channels}: 带通+陷波+重采样+标准化 完成')

    data = np.array(processed_channels)  # (n_channels, resampled_samples)

    print(f"[Preprocess] 预处理完成: {data.shape}, 目标采样率 {TARGET_FS}Hz")
    _emit_log(f'[步骤 1/5] 带通滤波完成 ✓  | [步骤 2/5] 陷波滤波完成 ✓  | [步骤 3/5] 重采样完成 ✓  | [步骤 4/5] Z-score标准化完成 ✓')

    # 分段
    if data.ndim == 1:
        data = data.reshape(1, -1)

    _emit_log(f'[步骤 5/5] 信号分段: 窗口={SEGMENT_LENGTH}s, 重叠={int(SEGMENT_OVERLAP*100)}%')

    segments = segment_signal_multichannel(
        data,
        segment_length=SEGMENT_LENGTH,
        overlap=SEGMENT_OVERLAP,
        fs=TARGET_FS
    )

    if len(segments) == 0:
        seg_samples = int(SEGMENT_LENGTH * TARGET_FS)
        padded = np.zeros((data.shape[0], seg_samples))
        copy_len = min(data.shape[1], seg_samples)
        padded[:, :copy_len] = data[:, :copy_len]
        segments = [padded]
        print(f"[Preprocess] 数据不足一个窗口，已 zero-pad 到 {seg_samples} 点")
        _emit_log(f'[警告] 数据不足一个窗口，zero-pad 到 {seg_samples} 点')

    segment_shape = list(segments[0].shape)
    print(f"[Preprocess] 分段完成: {len(segments)} 个片段, 每个 {segment_shape}")
    _emit_log(f'[步骤 5/5] 分段完成 ✓  共 {len(segments)} 个片段, shape={segment_shape}')

    info = {
        'num_channels': n_channels,
        'num_segments': len(segments),
        'segment_shape': segment_shape,
        'original_fs': orig_fs,
        'target_fs': TARGET_FS,
        'segment_length_sec': SEGMENT_LENGTH,
        'segment_overlap': SEGMENT_OVERLAP,
        'total_duration_sec': round(total_duration, 2),
        'processed_duration_sec': round(min(total_duration, max_duration_sec or total_duration), 2),
    }

    return segments, info


def get_raw_and_processed(filepath):
    raw_data, orig_fs = load_eeg_file(filepath)
    n_channels = raw_data.shape[0]

    raw_resampled = []
    for ch_idx in range(n_channels):
        ch = resample_signal(raw_data[ch_idx], orig_fs, TARGET_FS)
        raw_resampled.append(ch)
    raw_resampled = np.array(raw_resampled)

    processed = []
    for ch_idx in range(n_channels):
        ch = raw_data[ch_idx]
        ch = bandpass_filter(ch, LOWCUT, HIGHCUT, orig_fs)
        ch = notch_filter(ch, NOTCH_FREQ, orig_fs)
        ch = resample_signal(ch, orig_fs, TARGET_FS)
        ch = standardize(ch)
        processed.append(ch)
    processed = np.array(processed)

    return raw_resampled, processed, TARGET_FS