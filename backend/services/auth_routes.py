import os
import time
import hashlib
import json
from flask import Blueprint, request, jsonify

from services.db import (
    create_user, login_user, get_user_by_uid,
    get_user_history, get_history_count, delete_history_record
)

auth_bp = Blueprint('auth', __name__)

TOKEN_SECRET = os.environ.get('TOKEN_SECRET', 'tci-net-eeg-secret-2025')


def generate_token(uid):
    ts = str(int(time.time()))
    payload = uid + '.' + ts
    sig = hashlib.sha256((payload + TOKEN_SECRET).encode()).hexdigest()[:16]
    return payload + '.' + sig


def verify_token(token):
    if not token:
        return None
    parts = token.split('.')
    if len(parts) != 3:
        return None

    uid = parts[0]
    ts = parts[1]
    sig = parts[2]

    # 验证签名
    expected_sig = hashlib.sha256((uid + '.' + ts + TOKEN_SECRET).encode()).hexdigest()[:16]
    if sig != expected_sig:
        return None

    # 验证有效期
    try:
        token_time = int(ts)
        if time.time() - token_time > 7 * 24 * 3600:
            return None
    except ValueError:
        return None

    return uid


def get_current_uid():
    auth_header = request.headers.get('Authorization', '')
    if not auth_header.startswith('Bearer '):
        return None
    token = auth_header[7:]
    return verify_token(token)

#  注册
@auth_bp.route('/api/auth/register', methods=['POST'])
def register():
    data = request.get_json() or {}
    username = data.get('username', '').strip()
    password = data.get('password', '')
    email = data.get('email', '').strip()

    if not username or not password:
        return jsonify(success=False, error='用户名和密码不能为空'), 400

    result = create_user(username, password, email)

    if not result['success']:
        return jsonify(success=False, error=result['error']), 400
    token = generate_token(result['uid'])

    return jsonify(
        success=True,
        token=token,
        user=dict(
            uid=result['uid'],
            username=result['username'],
            avatar_color=result['avatar_color']
        )
    )

#  登录
@auth_bp.route('/api/auth/login', methods=['POST'])
def login():
    data = request.get_json() or {}
    username = data.get('username', '').strip()
    password = data.get('password', '')

    if not username or not password:
        return jsonify(success=False, error='用户名和密码不能为空'), 400

    result = login_user(username, password)

    if not result['success']:
        return jsonify(success=False, error=result['error']), 400

    token = generate_token(result['uid'])

    return jsonify(
        success=True,
        token=token,
        user=dict(
            uid=result['uid'],
            username=result['username'],
            avatar_color=result['avatar_color']
        )
    )

#  获取当前用户信息
@auth_bp.route('/api/auth/me', methods=['GET'])
def get_me():
    uid = get_current_uid()
    if not uid:
        return jsonify(success=False, error='未登录或 token 已过期'), 401

    user = get_user_by_uid(uid)
    if not user:
        return jsonify(success=False, error='用户不存在'), 404

    return jsonify(
        success=True,
        user=dict(
            uid=user['uid'],
            username=user['username'],
            email=user.get('email', ''),
            avatar_color=user['avatar_color']
        )
    )

#  获取上传历史
@auth_bp.route('/api/history', methods=['GET'])
def history_list():
    uid = get_current_uid()
    if not uid:
        return jsonify(success=False, error='未登录'), 401

    page = request.args.get('page', 1, type=int)
    page_size = request.args.get('page_size', 20, type=int)
    page_size = min(page_size, 100)
    offset = (page - 1) * page_size

    records = get_user_history(uid, limit=page_size, offset=offset)
    total = get_history_count(uid)

    return jsonify(
        success=True,
        records=records,
        total=total,
        page=page,
        page_size=page_size
    )

#  删除历史记录
@auth_bp.route('/api/history/<file_id>', methods=['DELETE'])
def history_delete(file_id):
    uid = get_current_uid()
    if not uid:
        return jsonify(success=False, error='未登录'), 401

    ok = delete_history_record(uid, file_id)
    if not ok:
        return jsonify(success=False, error='记录不存在'), 404

    return jsonify(success=True)
