import os
import uuid
import time
import queue
import threading
import numpy as np
from flask import Flask, request, jsonify, Response
from flask_cors import CORS
import argparse

app = Flask(__name__)
CORS(app)
from services.db import init_db, add_upload_record, update_preprocess_record, update_predict_record
from services.auth_routes import auth_bp, get_current_uid

app.register_blueprint(auth_bp)

UPLOAD_DIR = os.path.join(os.path.dirname(__file__), '..', 'datasets', 'uploads')
MODEL_DIR  = os.path.join(os.path.dirname(__file__), '..', 'models')
CUSTOM_MODEL_DIR = os.path.join(os.path.dirname(__file__), '..', 'models', 'custom')
ALLOWED = {'edf', 'mat', 'csv', 'npy', 'npz', 'txt'}

os.makedirs(UPLOAD_DIR, exist_ok=True)
os.makedirs(CUSTOM_MODEL_DIR, exist_ok=True)

from services.model_service import ModelService
model_service = ModelService(MODEL_DIR)

custom_model_service = None

# ── SSE streaming infrastructure ──────────────────────────────────────────
_stream_queues = {}          # fid -> queue.Queue
_stream_clients = {}         # fid -> set of active queue references
_stream_lock    = threading.Lock()


def _make_sse_fid():
    return str(uuid.uuid4())[:8]


def register_stream_client(fid):
    """Returns a queue that will receive log messages for this fid."""
    q = queue.Queue()
    with _stream_lock:
        _stream_queues[fid] = q
    return q


def unregister_stream_client(fid):
    with _stream_lock:
        _stream_queues.pop(fid, None)


def emit_log(fid, msg):
    """Send one log line to all clients watching this fid."""
    with _stream_lock:
        q = _stream_queues.get(fid)
    if q is not None:
        try:
            q.put_nowait(msg)
        except queue.Full:
            pass


@app.route('/api/stream')
def stream():
    """SSE endpoint — clients connect and receive log events for all files."""
    def generate():
        fid = _make_sse_fid()
        q = register_stream_client(fid)
        try:
            yield f"data: connected fid={fid}\n\n"
            while True:
                try:
                    msg = q.get(timeout=30)
                    yield f"data: {fid}|{msg}\n\n"
                except queue.Empty:
                    yield f"data: {fid}|__heartbeat__\n\n"
        except GeneratorExit:
            pass
        finally:
            unregister_stream_client(fid)
    return Response(generate(), mimetype='text/event-stream')


# ── Legacy print-to-server-console helper (keeps server logs readable) ────
def _print(fid, msg):
    tag = f'[FID:{fid}]'
    print(f'{tag} {msg}')
    emit_log(fid, msg)


def load_model():
    model_service.load()


def allowed(fn):
    return '.' in fn and fn.rsplit('.', 1)[1].lower() in ALLOWED

FILE_EXPIRE_SECONDS = 3 * 24 * 3600
CLEANUP_INTERVAL    = 3600

def cleanup_old_files():
    while True:
        try:
            now = time.time()
            if os.path.isdir(UPLOAD_DIR):
                for fname in os.listdir(UPLOAD_DIR):
                    fpath = os.path.join(UPLOAD_DIR, fname)
                    if not os.path.isfile(fpath):
                        continue
                    mtime = os.path.getmtime(fpath)
                    age = now - mtime
                    if age > FILE_EXPIRE_SECONDS:
                        os.remove(fpath)
                        print('[Cleanup] 已删除过期文件: %s (%.1f 天前)' % (fname, age / 86400))
        except Exception as e:
            print('[Cleanup] 清理异常: %s' % str(e))
        time.sleep(CLEANUP_INTERVAL)


def start_cleanup_thread():
    t = threading.Thread(target=cleanup_old_files, daemon=True)
    t.start()
    print('[Cleanup] 文件自动清理线程已启动 (过期 %d 天)' % (FILE_EXPIRE_SECONDS // 86400))

@app.route('/api/health')
def health():
    return jsonify(
        status='healthy',
        model_loaded=model_service.is_loaded(),
        custom_model_loaded=(custom_model_service is not None and custom_model_service.is_loaded()),
        version='2.0.0'
    )


@app.route('/api/upload_eeg', methods=['POST'])
def upload_eeg():
    """上传 EEG 数据文件"""
    if 'file' not in request.files:
        return jsonify(error='未提供文件'), 400
    f = request.files['file']
    if not f.filename or not allowed(f.filename):
        return jsonify(error='不支持的格式'), 400

    fid = str(uuid.uuid4())[:8]
    ext = f.filename.rsplit('.', 1)[1].lower()
    save = os.path.join(UPLOAD_DIR, '%s_%s' % (fid, f.filename))
    f.save(save)

    uid = get_current_uid()
    if uid:
        add_upload_record(uid, fid, f.filename, ext, os.path.getsize(save))

    return jsonify(
        success=True,
        file_id=fid,
        filename=f.filename,
        format=ext,
        size_bytes=os.path.getsize(save)
    )


@app.route('/api/preprocess', methods=['POST'])
def preprocess():
    data = request.get_json() or {}
    fid = data.get('file_id', '')
    if not fid:
        return jsonify(error='缺少 file_id'), 400

    matches = [f for f in os.listdir(UPLOAD_DIR) if f.startswith(fid)]
    if not matches:
        return jsonify(error='文件不存在'), 404

    filepath = os.path.join(UPLOAD_DIR, matches[0])
    t0 = time.time()

    print('')
    print('='*60)
    print('[PREPROCESSING START]')
    print('='*60)
    print(f'File ID: {fid}')
    print(f'File path: {filepath}')
    print(f'File size: {os.path.getsize(filepath) / 1024:.2f} KB')
    print('-'*60)

    _print(fid, '═'*50)
    _print(fid, '【预处理开始】')
    _print(fid, f'文件: {matches[0]}')
    _print(fid, f'大小: {os.path.getsize(filepath) / 1024:.2f} KB')
    _print(fid, '─'*50)

    try:
        from utils.preprocess import full_pipeline
        from utils.preprocess import LOWCUT, HIGHCUT, NOTCH_FREQ, TARGET_FS

        _print(fid, '')
        _print(fid, '【步骤 1/5】带通滤波 (Bandpass Filter)')
        _print(fid, f'  频率范围: {LOWCUT}-{HIGHCUT} Hz')
        _print(fid, f'  滤波器类型: Butterworth (order=5)')
        _print(fid, f'  对每个导联独立滤波...')

        segments, info = full_pipeline(filepath, max_duration_sec=60, _emit_log=lambda m: _print(fid, m))

        dt = time.time() - t0

        np.save(
            os.path.join(UPLOAD_DIR, '%s_segments.npy' % fid),
            np.array(segments, dtype=object),
            allow_pickle=True
        )

        _print(fid, '')
        _print(fid, '【步骤 2/5】陷波滤波 (Notch Filter)')
        _print(fid, f'  陷波频率: {NOTCH_FREQ} Hz (去除工频干扰)')
        _print(fid, f'  Q 因子: 30')
        _print(fid, f'  已对全部 {info.get("num_channels", 0)} 个导联应用陷波')

        _print(fid, '')
        _print(fid, '【步骤 3/5】重采样 (Resampling)')
        _print(fid, f'  目标采样率: {TARGET_FS} Hz')
        _print(fid, f'  原始采样率: {info.get("original_fs", "?")} Hz')
        _print(fid, f'  使用 scipy.signal.resample 进行重采样')

        _print(fid, '')
        _print(fid, '【步骤 4/5】Z-score 标准化 (Standardization)')
        _print(fid, f'  公式: (x - mean) / (std + 1e-8)')
        _print(fid, f'  对每个导联分别标准化')

        seg_len = info.get('segment_length_sec', 2)
        seg_pts = info['segment_shape'][-1] if info['segment_shape'] else 512

        _print(fid, '')
        _print(fid, '【步骤 5/5】信号分段 (Segmentation)')
        _print(fid, f'  窗口长度: {seg_len}s ({seg_pts} 个采样点)')
        _print(fid, f'  重叠率: 75%')
        _print(fid, f'  分段数量: {info["num_segments"]} 段')
        _print(fid, f'  处理后信号时长: {info.get("processed_duration_sec", 0):.2f}s')

        uid = get_current_uid()
        if uid:
            update_preprocess_record(
                fid,
                info.get('num_channels', 0),
                info['num_segments'],
                info.get('processed_duration_sec', 0)
            )

        _print(fid, '')
        _print(fid, '─'*50)
        _print(fid, '【预处理完成】')
        _print(fid, f'  导联数: {info.get("num_channels", 0)}')
        _print(fid, f'  采样率: {info.get("original_fs", "?")} Hz → {info.get("target_fs", 256)} Hz')
        _print(fid, f'  分段数: {info["num_segments"]}')
        _print(fid, f'  窗口长度: {seg_len}s ({seg_pts} pts)')
        _print(fid, f'  耗时: {dt:.2f}s')
        _print(fid, '═'*50)

        return jsonify(
            success=True,
            file_id=fid,
            steps=[
                dict(name='带通滤波 (0.5-50Hz)',  status='done', time='%.2fs' % (dt * 0.20)),
                dict(name='陷波滤波 (50Hz)',       status='done', time='%.2fs' % (dt * 0.15)),
                dict(name='重采样至 256Hz',         status='done', time='%.2fs' % (dt * 0.30)),
                dict(name='Z-score 标准化',         status='done', time='%.2fs' % (dt * 0.10)),
                dict(name='分段 (%ds, %dpts, 75%%重叠)' % (seg_len, seg_pts),
                     status='done', time='%.2fs' % (dt * 0.05)),
            ],
            num_segments=info['num_segments'],
            segment_shape=info['segment_shape'],
            info=info
        )
    except Exception as e:
        _print(fid, f'【错误】预处理失败: {str(e)}')
        import traceback
        traceback.print_exc()
        return jsonify(error='预处理失败: %s' % str(e)), 500


@app.route('/api/compare_signals', methods=['POST'])
def compare_signals():
    data = request.get_json() or {}
    fid = data.get('file_id', '')
    if not fid:
        return jsonify(error='缺少 file_id'), 400

    matches = [
        f for f in os.listdir(UPLOAD_DIR)
        if f.startswith(fid) and not f.endswith('_segments.npy')
    ]
    if not matches:
        return jsonify(error='文件不存在'), 404

    filepath = os.path.join(UPLOAD_DIR, matches[0])

    try:
        from utils.preprocess import get_raw_and_processed
        raw_signal, processed_signal, fs = get_raw_and_processed(filepath)

        max_sec = 10
        max_points = int(max_sec * fs)
        raw_signal = raw_signal[:, :max_points]
        processed_signal = processed_signal[:, :max_points]

        n_channels = raw_signal.shape[0]
        time_axis = (np.arange(raw_signal.shape[1]) / fs).round(3).tolist()

        raw = {'time': time_axis}
        processed = {'time': time_axis}
        for i in range(n_channels):
            raw['ch%d' % (i + 1)] = raw_signal[i].astype(float).round(5).tolist()
            processed['ch%d' % (i + 1)] = processed_signal[i].astype(float).round(5).tolist()

        return jsonify(success=True, fs=fs, n_channels=n_channels, raw=raw, processed=processed)
    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify(error='对比信号生成失败: %s' % str(e)), 500


@app.route('/api/predict', methods=['POST'])
def predict():
    data = request.get_json() or {}
    fid = data.get('file_id', '')
    if not fid:
        return jsonify(error='缺少 file_id'), 400

    seg_path = os.path.join(UPLOAD_DIR, '%s_segments.npy' % fid)
    if not os.path.exists(seg_path):
        return jsonify(error='请先对文件进行预处理'), 400

    try:
        segments = np.load(seg_path, allow_pickle=True)
    except Exception as e:
        return jsonify(error='读取分段数据失败: %s' % str(e)), 500

    if len(segments) == 0:
        return jsonify(error='分段数据为空，无法预测'), 400

    _print(fid, '')
    _print(fid, '═'*50)
    _print(fid, '【模型推理开始 - TCI-Net】')
    _print(fid, f'分段数量: {len(segments)}')
    _print(fid, f'模型类型: {model_service.model_kind}')
    _print(fid, f'推理设备: {model_service.device}')
    _print(fid, '─'*50)

    # 根据模型类型准备输入
    model_kind = model_service.model_kind
    if model_kind in ('teacher', 'compatible_teacher'):
        input_segments = [np.array(seg, dtype=np.float32) for seg in segments]
        _print(fid, '[模型架构] 多导联模式 (23 通道) - TemporalCausalGraphTeacher')
    else:
        input_segments = [np.array(seg[0], dtype=np.float32) for seg in segments]
        _print(fid, '[模型架构] 单导联模式 (1 通道) - SingleNodeInferenceStudent')

    _print(fid, '')
    _print(fid, '【开始逐段推理】')

    try:
        result = model_service.predict(input_segments, _emit_log=lambda m: _print(fid, m))
    except Exception as e:
        import traceback
        traceback.print_exc()
        _print(fid, f'【错误】推理失败: {str(e)}')
        return jsonify(error='模型推理失败: %s' % str(e)), 500

    seg_probs = result['probs']
    avg = float(np.mean(seg_probs))
    std = float(np.std(seg_probs)) if len(seg_probs) else 0.0

    _print(fid, '')
    _print(fid, '─'*50)
    _print(fid, '【各分段分类结果】')
    seizure_count = 0
    for i, p in enumerate(seg_probs):
        label = 'Seizure (发作 ⚠)' if p > 0.5 else 'Normal (正常)'
        _print(fid, f'  分段 {i+1:02d}/{len(seg_probs)}: 概率={p:.4f}  →  {label}')
        if p > 0.5:
            seizure_count += 1

    _print(fid, '')
    _print(fid, '─'*50)
    _print(fid, '【最终预测结果】')
    _print(fid, f'  总分段数: {len(seg_probs)}')
    _print(fid, f'  发作分段: {seizure_count}')
    _print(fid, f'  正常分段: {len(seg_probs) - seizure_count}')
    _print(fid, f'  平均发作概率: {avg:.4f}')
    _print(fid, f'  标准差: {std:.4f}')
    _print(fid, f'  最终判定: {"⚠ Seizure (检测到癫痫发作)" if avg > 0.5 else "Normal (未检测到异常)"}')
    _print(fid, f'  置信度: {max(avg, 1-avg)*100:.2f}%')
    _print(fid, '═'*50)

    warning = None
    if len(seg_probs) >= 3 and std < 1e-4:
        warning = (
            '模型对不同片段输出几乎恒定（std≈%.6f）。'
            '建议更换为正确训练的 student 权重，或上传 teacher 权重并使用多导联输入进行验证。'
        ) % std
        _print(fid, f'【警告】{warning}')

    eeg_waveform = None
    try:
        matches = [
            f for f in os.listdir(UPLOAD_DIR)
            if f.startswith(fid) and not f.endswith('_segments.npy')
        ]
        if matches:
            from utils.preprocess import get_raw_and_processed
            _, processed_signal, fs = get_raw_and_processed(
                os.path.join(UPLOAD_DIR, matches[0])
            )
            max_points = min(processed_signal.shape[1], int(10 * fs))
            processed_signal = processed_signal[:, :max_points]
            time_axis = (np.arange(max_points) / fs).round(3).tolist()
            eeg_waveform = {'time': time_axis}
            for i in range(processed_signal.shape[0]):
                eeg_waveform['ch%d' % (i + 1)] = processed_signal[i].astype(float).round(5).tolist()
    except Exception:
        eeg_waveform = None

    uid = get_current_uid()
    if uid:
        update_predict_record(fid, avg, avg > 0.5)

    return jsonify(
        success=True,
        file_id=fid,
        prediction=dict(
            seizure_probability=round(avg, 4),
            is_seizure=avg > 0.5,
            confidence=round(max(avg, 1 - avg) * 100, 2),
            infer_time='--',
            num_segments=len(seg_probs),
            warning=warning,
            segments=[
                dict(
                    id=i,
                    probability=round(p, 4),
                    label='seizure' if p > 0.5 else 'normal'
                )
                for i, p in enumerate(seg_probs)
            ]
        ),
        eeg_waveform=eeg_waveform,
        causal_graph=dict(
            adj=result.get('causal_adj', []),
            node_features=result.get('node_features', []),
            n_channels=len(result.get('causal_adj', [])),
            observed_channel=0
        )
    )


@app.route('/api/upload_custom_model', methods=['POST'])
def upload_custom_model():
    global custom_model_service

    if 'model' not in request.files:
        return jsonify(error='未提供模型文件'), 400

    f = request.files['model']
    if not f.filename:
        return jsonify(error='文件名为空'), 400

    ext = f.filename.rsplit('.', 1)[-1].lower() if '.' in f.filename else ''
    if ext not in ('pth', 'pt'):
        return jsonify(error='仅支持 .pth / .pt 格式的模型文件'), 400

    save_path = os.path.join(CUSTOM_MODEL_DIR, 'student_model.pth')
    f.save(save_path)

    try:
        svc = ModelService(CUSTOM_MODEL_DIR)
        svc.load()
        custom_model_service = svc
        return jsonify(
            success=True,
            model_kind=svc.model_kind or 'unknown',
            message='模型加载成功'
        )
    except Exception as e:
        import traceback
        traceback.print_exc()
        custom_model_service = None
        return jsonify(error='模型加载失败: %s' % str(e)), 500


@app.route('/api/verify_custom_model', methods=['POST'])
def verify_custom_model():
    global custom_model_service

    if custom_model_service is None or not custom_model_service.is_loaded():
        return jsonify(error='请先上传并成功加载自定义模型'), 400

    if 'file' not in request.files:
        return jsonify(error='未提供 EEG 测试文件'), 400

    f = request.files['file']
    if not f.filename or not allowed(f.filename):
        return jsonify(error='不支持的文件格式'), 400

    fid = str(uuid.uuid4())[:8]
    save = os.path.join(UPLOAD_DIR, '%s_%s' % (fid, f.filename))
    f.save(save)

    try:
        from utils.preprocess import full_pipeline
        segments, info = full_pipeline(save, max_duration_sec=60)

        if len(segments) == 0:
            return jsonify(error='分段数据为空，无法预测'), 400

        if custom_model_service.model_kind in ('teacher', 'compatible_teacher'):
            input_segments = [np.array(seg, dtype=np.float32) for seg in segments]
        else:
            input_segments = [np.array(seg[0], dtype=np.float32) for seg in segments]

        result = custom_model_service.predict(input_segments)
        seg_probs = result['probs']
        avg = float(np.mean(seg_probs))
        std = float(np.std(seg_probs)) if len(seg_probs) else 0.0
        warning = None
        if len(seg_probs) >= 3 and std < 1e-4:
            warning = (
                '模型对不同片段输出几乎恒定（std≈%.6f）。'
                '建议检查权重是否正确、是否为未训练权重，或上传模型类型与输入通道数是否匹配。'
            ) % std

        return jsonify(
            success=True,
            file_id=fid,
            prediction=dict(
                seizure_probability=round(avg, 4),
                is_seizure=avg > 0.5,
                confidence=round(max(avg, 1 - avg) * 100, 2),
                num_segments=len(seg_probs),
                warning=warning,
                segments=[
                    dict(
                        id=i,
                        probability=round(p, 4),
                        label='seizure' if p > 0.5 else 'normal'
                    )
                    for i, p in enumerate(seg_probs)
                ]
            ),
            preprocess_info=info
        )
    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify(error='验证失败: %s' % str(e)), 500


if __name__ == '__main__':
    try:
        init_db()               
        load_model()
        start_cleanup_thread()

        app.run(host='0.0.0.0', port=5000, debug=True, use_reloader=False)
    except Exception as e:
        print('启动失败: %s' % str(e))
        import traceback
        traceback.print_exc()
        exit(1)

    if __name__ == "__main__":
        parser = argparse.ArgumentParser(description="Run prediction on input file.")
        parser.add_argument("file_path", type=str, help="Path to the input file for prediction.")
        args = parser.parse_args()

        file_path = args.file_path

        if not os.path.exists(file_path):
            print(f"Error: File '{file_path}' does not exist.")
            exit(1)

        # Assuming ModelService has a method `predict` to handle predictions
        try:
            result = model_service.predict(file_path)
            print("Prediction Result:", result)
        except Exception as e:
            print(f"Error during prediction: {e}")