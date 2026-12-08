import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
from contextlib import closing
from datetime import date
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote, urlsplit

ROOT = Path(__file__).resolve().parent
START, END = date(2026, 12, 8), date(2026, 12, 17)
COLORS = ('#FFCFD8', '#FFA6CA', '#FF1695', '#FF9CB4', '#F47EAB', '#DA4F8E',
          '#AEE8D2', '#ACD8FF', '#D4BFFF', '#FFE38F', '#FFBA96', '#CDE79D')
FILE_LIMIT = 20 * 1024 * 1024


def connect():
    db = sqlite3.connect(ROOT / 'data' / 'planner.sqlite3')
    db.row_factory = sqlite3.Row
    db.execute('PRAGMA foreign_keys = ON')
    return db


def setup():
    (ROOT / 'data').mkdir(exist_ok=True)
    with closing(connect()) as db, db:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY, name TEXT UNIQUE, salt BLOB, password BLOB,
                color TEXT DEFAULT '#FFCFD8'
            );
            CREATE TABLE IF NOT EXISTS sessions (
                token TEXT PRIMARY KEY, owner INTEGER REFERENCES users(id), expires INTEGER
            );
            CREATE TABLE IF NOT EXISTS tasks (
                id INTEGER PRIMARY KEY, owner INTEGER REFERENCES users(id),
                day TEXT, title TEXT, done INTEGER DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS subjects (
                id INTEGER PRIMARY KEY, owner INTEGER REFERENCES users(id),
                name TEXT, note TEXT DEFAULT ''
            );
            CREATE TABLE IF NOT EXISTS files (
                id INTEGER PRIMARY KEY, subject INTEGER REFERENCES subjects(id),
                name TEXT, data BLOB
            );
        """)


def password_hash(password, salt):
    return hashlib.pbkdf2_hmac('sha256', password.encode(), salt, 600_000)


class Handler(BaseHTTPRequestHandler):
    def reply(self, status, data, kind='application/json', headers=None):
        if kind == 'application/json':
            data = json.dumps(data, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header('Content-Type', kind)
        self.send_header('Content-Length', str(len(data)))
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Cache-Control', 'no-store')
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self.dispatch()

    def do_POST(self):
        self.dispatch()

    def dispatch(self):
        try:
            with closing(connect()) as db, db:
                status, data, kind, headers = self.route(db)
            self.reply(status, data, kind, headers)
        except (ValueError, TypeError, KeyError) as exc:
            self.reply(400, {'error': str(exc) or '입력을 확인해 주세요.'})

    def route(self, db):
        path = urlsplit(self.path).path
        if self.command == 'GET':
            assets = {'/': ('index.html', 'text/html'), '/style.css': ('style.css', 'text/css'),
                      '/app.js': ('app.js', 'text/javascript')}
            if path in assets:
                file, kind = assets[path]
                return 200, (ROOT / 'static' / file).read_bytes(), kind + '; charset=utf-8', {}
        elif self.headers.get('Origin') not in (None, f'http://{self.headers.get("Host")}',
                                                 f'https://{self.headers.get("Host")}'):
            return self.result({'error': '요청 출처를 확인해 주세요.'}, 403)

        cookie = SimpleCookie(self.headers.get('Cookie', ''))
        token = cookie['session'].value if 'session' in cookie else ''
        user = db.execute('SELECT users.* FROM users JOIN sessions ON users.id = owner '
                          "WHERE token = ? AND expires > CAST(strftime('%s', 'now') AS INTEGER)", (token,)).fetchone()

        if self.command == 'POST' and path in ('/api/signup', '/api/login'):
            data = self.read_json()
            name, password = data['name'].strip().lower(), data['password']
            if not re.fullmatch(r'[a-z0-9_]{3,24}', name) or not 8 <= len(password) <= 128:
                return self.result({'error': '아이디는 영문·숫자·밑줄 3~24자, 비밀번호는 8~128자로 입력해 주세요.'}, 400)
            if path == '/api/signup':
                salt = secrets.token_bytes(16)
                try:
                    owner = db.execute('INSERT INTO users(name, salt, password) VALUES (?, ?, ?)',
                                       (name, salt, password_hash(password, salt))).lastrowid
                except sqlite3.IntegrityError:
                    return self.result({'error': '이미 사용 중인 아이디입니다.'}, 409)
            else:
                account = db.execute('SELECT * FROM users WHERE name = ?', (name,)).fetchone()
                salt = account['salt'] if account else bytes(16)
                digest = password_hash(password, salt)
                if not account or not hmac.compare_digest(digest, account['password']):
                    return self.result({'error': '아이디 또는 비밀번호를 확인해 주세요.'}, 401)
                owner = account['id']
            db.execute("DELETE FROM sessions WHERE token = ? OR expires <= CAST(strftime('%s', 'now') AS INTEGER)", (token,))
            token = secrets.token_urlsafe(32)
            db.execute("INSERT INTO sessions VALUES (?, ?, CAST(strftime('%s', 'now') AS INTEGER) + 2592000)", (token, owner))
            return self.result({}, headers={'Set-Cookie': self.cookie(token, 2592000)})

        if not user:
            return self.result({'error': '로그인해 주세요.'}, 401)
        owner = user['id']

        if self.command == 'GET':
            if path == '/api/state':
                tasks = db.execute('SELECT id, day, title, done FROM tasks WHERE owner = ? ORDER BY id', (owner,))
                subjects = db.execute('SELECT id, name, note FROM subjects WHERE owner = ? ORDER BY id', (owner,))
                files = db.execute('SELECT files.id, files.name, subject FROM files JOIN subjects '
                                   'ON subjects.id = subject WHERE owner = ? ORDER BY files.id', (owner,))
                return self.result(dict(name=user['name'], color=user['color'], tasks=list(map(dict, tasks)),
                                        subjects=list(map(dict, subjects)), files=list(map(dict, files))))
            match = re.fullmatch(r'/api/files/(\d+)', path)
            if match:
                file = db.execute('SELECT files.* FROM files JOIN subjects ON subjects.id = subject '
                                  'WHERE files.id = ? AND owner = ?', (match[1], owner)).fetchone()
                if file:
                    return 200, file['data'], 'application/octet-stream', {
                        'Content-Disposition': "attachment; filename*=UTF-8''" + quote(file['name'], safe='')}
            return self.result({'error': '파일을 찾을 수 없습니다.'}, 404)

        if path == '/api/logout':
            db.execute('DELETE FROM sessions WHERE token = ?', (token,))
            return self.result({}, headers={'Set-Cookie': self.cookie('', 0)})

        upload = re.fullmatch(r'/api/subjects/(\d+)/upload', path)
        if upload:
            subject = db.execute('SELECT id FROM subjects WHERE id = ? AND owner = ?', (upload[1], owner)).fetchone()
            if not subject:
                return self.result({'error': '과목을 찾을 수 없습니다.'}, 404)
            from urllib.parse import unquote
            name = unquote(self.headers.get('X-Filename', '')).split('/')[-1].split('\\')[-1]
            if not name or len(name) > 255:
                raise ValueError('파일 이름을 확인해 주세요.')
            db.execute('INSERT INTO files(subject, name, data) VALUES (?, ?, ?)',
                       (subject['id'], name, self.read_body(FILE_LIMIT)))
            return self.result({})

        data = self.read_json()
        if path == '/api/tasks':
            day = date.fromisoformat(data['day'])
            if not START <= day <= END:
                raise ValueError('시험 기간 안의 날짜를 선택해 주세요.')
            db.execute('INSERT INTO tasks(owner, day, title) VALUES (?, ?, ?)',
                       (owner, day.isoformat(), self.label(data['title'])))
        elif path == '/api/tasks/toggle':
            db.execute('UPDATE tasks SET done = 1 - done WHERE id = ? AND owner = ?', (int(data['id']), owner))
        elif path == '/api/tasks/delete':
            db.execute('DELETE FROM tasks WHERE id = ? AND owner = ?', (int(data['id']), owner))
        elif path == '/api/subjects':
            subject_id = db.execute('INSERT INTO subjects(owner, name) VALUES (?, ?)',
                                    (owner, self.label(data['name']))).lastrowid
            return self.result({'id': subject_id})
        elif path == '/api/subjects/delete':
            subject_id = int(data['id'])
            db.execute('DELETE FROM files WHERE subject IN (SELECT id FROM subjects WHERE id = ? AND owner = ?)',
                       (subject_id, owner))
            db.execute('DELETE FROM subjects WHERE id = ? AND owner = ?', (subject_id, owner))
        elif path == '/api/subjects/note':
            if not isinstance(data['note'], str) or len(data['note']) > 50_000:
                raise ValueError('노트는 50,000자까지 저장할 수 있습니다.')
            db.execute('UPDATE subjects SET note = ? WHERE id = ? AND owner = ?',
                       (data['note'], int(data['id']), owner))
        elif path == '/api/files/delete':
            db.execute('DELETE FROM files WHERE id = ? AND subject IN (SELECT id FROM subjects WHERE owner = ?)',
                       (int(data['id']), owner))
        elif path == '/api/color':
            if data['color'] not in COLORS:
                raise ValueError('팔레트에서 색을 선택해 주세요.')
            db.execute('UPDATE users SET color = ? WHERE id = ?', (data['color'], owner))
        else:
            return self.result({'error': '페이지를 찾을 수 없습니다.'}, 404)
        return self.result({})

    @staticmethod
    def cookie(token, age):
        return f'session={token}; Path=/; HttpOnly; SameSite=Strict; Max-Age={age}'

    @staticmethod
    def result(data, status=200, headers=None):
        return status, data, 'application/json', headers or {}

    @staticmethod
    def label(value):
        if not isinstance(value, str) or not 1 <= len(value.strip()) <= 120:
            raise ValueError('이름을 1~120자로 입력해 주세요.')
        return value.strip()

    def read_body(self, limit):
        size = int(self.headers.get('Content-Length', 0))
        if not 0 <= size <= limit:
            raise ValueError('업로드 용량 제한을 초과했습니다.')
        return self.rfile.read(size)

    def read_json(self):
        data = json.loads(self.read_body(512 * 1024))
        if not isinstance(data, dict):
            raise ValueError('입력을 확인해 주세요.')
        return data


if __name__ == '__main__':
    setup()
    port = int(os.environ.get('PORT', '8000'))
    print(f'http://127.0.0.1:{port}', flush=True)
    ThreadingHTTPServer(('127.0.0.1', port), Handler).serve_forever()
