import os
import sqlite3
import hashlib
import uuid
import time

DB_DIR = os.path.join(os.path.dirname(__file__), '..', '..', 'data')
DB_PATH = os.path.join(DB_DIR, 'eeg_platform.db')


def get_conn():
    os.makedirs(DB_DIR, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row  
    conn.execute('PRAGMA journal_mode=WAL')  
    conn.execute('PRAGMA foreign_keys=ON')
    return conn


def init_db():
    conn = get_conn()
    cursor = conn.cursor()
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            uid           TEXT    NOT NULL UNIQUE,
            username      TEXT    NOT NULL UNIQUE,
            email         TEXT    DEFAULT '',
            password_hash TEXT    NOT NULL,
            salt          TEXT    NOT NULL,
            avatar_color  TEXT    DEFAULT '#6366f1',
            created_at    REAL    NOT NULL,
            last_login    REAL    DEFAULT 0
        )
    ''')
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS upload_history (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id         INTEGER NOT NULL,
            file_id         TEXT    NOT NULL,
            filename        TEXT    NOT NULL,
            file_format     TEXT    DEFAULT '',
            file_size       INTEGER DEFAULT 0,
            upload_time     REAL    NOT NULL,
            preprocess_done INTEGER DEFAULT 0,
            predict_done    INTEGER DEFAULT 0,
            seizure_prob    REAL    DEFAULT -1,
            is_seizure      INTEGER DEFAULT 0,
            num_segments    INTEGER DEFAULT 0,
            num_channels    INTEGER DEFAULT 0,
            duration_sec    REAL    DEFAULT 0,
            result_json     TEXT    DEFAULT '',
            note            TEXT    DEFAULT '',
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
        )
    ''')
    cursor.execute('''
        CREATE INDEX IF NOT EXISTS idx_history_user
        ON upload_history(user_id, upload_time DESC)
    ''')

    conn.commit()
    conn.close()
    print('[DB] 数据库初始化完成: %s' % DB_PATH)

def hash_password(password, salt):
    return hashlib.sha256((salt + password).encode('utf-8')).hexdigest()


def generate_avatar_color():
    import random
    colors = [
        '#6366f1', '#8b5cf6', '#a855f7',  
        '#3b82f6', '#0ea5e9', '#06b6d4',  
        '#14b8a6', '#10b981', '#22c55e',  
        '#f59e0b', '#f97316', '#ef4444',  
    ]
    return random.choice(colors)


def create_user(username, password, email=''):
    username = username.strip()
    if len(username) < 2 or len(username) > 32:
        return {'success': False, 'error': '用户名长度需 2-32 个字符'}
    if len(password) < 4:
        return {'success': False, 'error': '密码长度至少 4 个字符'}

    conn = get_conn()
    cursor = conn.cursor()

    # 检查用户名是否已存在
    cursor.execute('SELECT id FROM users WHERE username = ?', (username,))
    if cursor.fetchone():
        conn.close()
        return {'success': False, 'error': '用户名已被注册'}

    # 检查邮箱是否已存在
    if email:
        cursor.execute('SELECT id FROM users WHERE email = ?', (email,))
        if cursor.fetchone():
            conn.close()
            return {'success': False, 'error': '邮箱已被注册'}

    uid = str(uuid.uuid4())[:8]
    salt = uuid.uuid4().hex[:16]
    pw_hash = hash_password(password, salt)
    avatar_color = generate_avatar_color()
    now = time.time()

    cursor.execute('''
        INSERT INTO users (uid, username, email, password_hash, salt, avatar_color, created_at, last_login)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    ''', (uid, username, email, pw_hash, salt, avatar_color, now, now))

    conn.commit()
    conn.close()

    return {
        'success': True,
        'uid': uid,
        'username': username,
        'avatar_color': avatar_color
    }


def login_user(username, password):
    conn = get_conn()
    cursor = conn.cursor()

    cursor.execute('SELECT * FROM users WHERE username = ?', (username,))
    row = cursor.fetchone()

    if not row:
        conn.close()
        return {'success': False, 'error': '用户名不存在'}

    pw_hash = hash_password(password, row['salt'])
    if pw_hash != row['password_hash']:
        conn.close()
        return {'success': False, 'error': '密码错误'}

    cursor.execute('UPDATE users SET last_login = ? WHERE id = ?', (time.time(), row['id']))
    conn.commit()
    conn.close()

    return {
        'success': True,
        'uid': row['uid'],
        'username': row['username'],
        'avatar_color': row['avatar_color']
    }


def get_user_by_uid(uid):
    conn = get_conn()
    cursor = conn.cursor()
    cursor.execute('SELECT id, uid, username, email, avatar_color, created_at FROM users WHERE uid = ?', (uid,))
    row = cursor.fetchone()
    conn.close()
    if not row:
        return None
    return dict(row)

#  上传历史相关操作
def add_upload_record(uid, file_id, filename, file_format, file_size):
    conn = get_conn()
    cursor = conn.cursor()
    cursor.execute('SELECT id FROM users WHERE uid = ?', (uid,))
    user = cursor.fetchone()
    if not user:
        conn.close()
        return False

    cursor.execute('''
        INSERT INTO upload_history (user_id, file_id, filename, file_format, file_size, upload_time)
        VALUES (?, ?, ?, ?, ?, ?)
    ''', (user['id'], file_id, filename, file_format, file_size, time.time()))

    conn.commit()
    conn.close()
    return True


def update_preprocess_record(file_id, num_channels, num_segments, duration_sec):
    conn = get_conn()
    conn.execute('''
        UPDATE upload_history
        SET preprocess_done = 1, num_channels = ?, num_segments = ?, duration_sec = ?
        WHERE file_id = ?
    ''', (num_channels, num_segments, duration_sec, file_id))
    conn.commit()
    conn.close()


def update_predict_record(file_id, seizure_prob, is_seizure, result_json=''):
    conn = get_conn()
    conn.execute('''
        UPDATE upload_history
        SET predict_done = 1, seizure_prob = ?, is_seizure = ?, result_json = ?
        WHERE file_id = ?
    ''', (seizure_prob, 1 if is_seizure else 0, result_json, file_id))
    conn.commit()
    conn.close()


def get_user_history(uid, limit=50, offset=0):
    conn = get_conn()
    cursor = conn.cursor()

    cursor.execute('SELECT id FROM users WHERE uid = ?', (uid,))
    user = cursor.fetchone()
    if not user:
        conn.close()
        return []

    cursor.execute('''
        SELECT file_id, filename, file_format, file_size,
               upload_time, preprocess_done, predict_done,
               seizure_prob, is_seizure, num_segments,
               num_channels, duration_sec, note
        FROM upload_history
        WHERE user_id = ?
        ORDER BY upload_time DESC
        LIMIT ? OFFSET ?
    ''', (user['id'], limit, offset))

    rows = cursor.fetchall()
    conn.close()

    result = []
    for r in rows:
        item = dict(r)
        import datetime
        item['upload_time_str'] = datetime.datetime.fromtimestamp(
            item['upload_time']
        ).strftime('%Y-%m-%d %H:%M')
        size = item['file_size']
        if size < 1024:
            item['file_size_str'] = '%d B' % size
        elif size < 1024 * 1024:
            item['file_size_str'] = '%.1f KB' % (size / 1024)
        else:
            item['file_size_str'] = '%.1f MB' % (size / 1024 / 1024)
        result.append(item)

    return result


def get_history_count(uid):
    conn = get_conn()
    cursor = conn.cursor()
    cursor.execute('SELECT id FROM users WHERE uid = ?', (uid,))
    user = cursor.fetchone()
    if not user:
        conn.close()
        return 0
    cursor.execute('SELECT COUNT(*) as cnt FROM upload_history WHERE user_id = ?', (user['id'],))
    row = cursor.fetchone()
    conn.close()
    return row['cnt'] if row else 0


def delete_history_record(uid, file_id):
    conn = get_conn()
    cursor = conn.cursor()
    cursor.execute('SELECT id FROM users WHERE uid = ?', (uid,))
    user = cursor.fetchone()
    if not user:
        conn.close()
        return False
    cursor.execute('DELETE FROM upload_history WHERE user_id = ? AND file_id = ?', (user['id'], file_id))
    conn.commit()
    affected = cursor.rowcount
    conn.close()
    return affected > 0
