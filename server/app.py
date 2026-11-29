import json
import mimetypes
import os
import re
import secrets
import sqlite3
import threading
import urllib.parse
from datetime import datetime, timezone
from http import HTTPStatus
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from server.auth import (
    SESSION_TTL_DAYS,
    generate_session_token,
    hash_password,
    utc_now_iso,
    verify_password,
)
from server.db import (
    DEFAULT_CLIENT_PERMISSIONS,
    PLAN_PERIODS,
    SELF_REGISTERED_PERMISSIONS,
    create_personal_project,
    ensure_default_project,
    ensure_user_seed_data,
    get_admin_login,
    get_connection,
    init_db,
    row_to_dict,
    serialize_permissions,
)
from server.instagram import (
    MetaApiError,
    build_oauth_url,
    exchange_oauth_code,
    fetch_instagram_metrics,
)

ROOT_DIR = Path(__file__).resolve().parent.parent
DIST_DIR = ROOT_DIR / 'dist'
SESSION_COOKIE_NAME = 'cp_session'
SESSION_MAX_AGE = SESSION_TTL_DAYS * 86400


class AppState:
    def __init__(self, db_path: Path | None = None):
        self.db_path = db_path
        self.lock = threading.RLock()
        self.conn = get_connection(db_path)
        init_db(self.conn)
        self.oauth_states: dict[str, int] = {}

    def close(self) -> None:
        with self.lock:
            self.conn.close()


def _get_allowed_origins() -> list[str]:
    raw = os.environ.get('ALLOWED_ORIGINS', '').strip()
    if not raw:
        return []
    return [o.strip().rstrip('/') for o in raw.split(',') if o.strip()]


def _parse_cookie_token(cookie_header: str | None) -> str | None:
    if not cookie_header:
        return None
    cookie = SimpleCookie()
    try:
        cookie.load(cookie_header)
    except Exception:
        return None
    morsel = cookie.get(SESSION_COOKIE_NAME)
    return morsel.value if morsel else None


def _get_user_permissions(conn: sqlite3.Connection, user: sqlite3.Row) -> dict[str, bool]:
    if user['role'] == 'ADMIN':
        return {
            'can_view_strategy': True,
            'can_edit_strategy': True,
            'can_add_topics': True,
            'can_edit_content_plan': True,
            'can_edit_scripts': True,
            'can_comment': True,
        }
    perm_row = conn.execute(
        'SELECT * FROM client_permissions WHERE user_id = ?',
        (user['id'],),
    ).fetchone()
    return serialize_permissions(perm_row)


def _serialize_user(conn: sqlite3.Connection, user: sqlite3.Row) -> dict[str, Any]:
    return {
        'id': user['id'],
        'login': user['login'],
        'display_name': user['display_name'],
        'role': user['role'],
        'is_managed': bool(user['is_managed']),
        'permissions': _get_user_permissions(conn, user),
    }


def _authenticate_request(
    conn: sqlite3.Connection,
    cookie_header: str | None,
    auth_header: str | None,
) -> dict[str, Any] | None:
    token = _parse_cookie_token(cookie_header)
    if not token and auth_header and auth_header.lower().startswith('bearer '):
        token = auth_header[7:].strip()
    if not token:
        return None

    row = conn.execute(
        """
        SELECT s.token, s.expires_at, u.*
        FROM sessions s
        JOIN users u ON u.id = s.user_id
        WHERE s.token = ?
        """,
        (token,),
    ).fetchone()
    if not row:
        return None

    try:
        expires_at = datetime.fromisoformat(row['expires_at'])
        if expires_at < datetime.now(timezone.utc):
            conn.execute('DELETE FROM sessions WHERE token = ?', (token,))
            conn.commit()
            return None
    except ValueError:
        return None

    user_dict = _serialize_user(conn, row)
    user_dict['_token'] = token
    return user_dict


def _can_access_project(
    conn: sqlite3.Connection,
    project: sqlite3.Row,
    current_user: dict[str, Any],
) -> bool:
    if project['client_user_id'] == current_user['id']:
        return True
    if current_user['role'] != 'ADMIN':
        return False
    # Admin can access Admin's own projects (or legacy unowned default) and Admin-managed client projects.
    if project['client_user_id'] is None:
        return True
    owner = conn.execute(
        'SELECT is_managed FROM users WHERE id = ?',
        (project['client_user_id'],),
    ).fetchone()
    return bool(owner and owner['is_managed'])


def _validate_client_plan_write(
    user: dict[str, Any],
    existing_pairs: list[tuple[str, str]],
    new_pairs: list[tuple[str, str]],
) -> str | None:
    """Return an error message if a CLIENT violates content plan edit/add permissions."""
    if user['role'] == 'ADMIN':
        return None
    can_edit = user['permissions']['can_edit_content_plan']
    can_add = user['permissions']['can_add_topics']
    if can_edit:
        return None
    if not can_add:
        return 'Контент-планды өңдеу рұқсаты жоқ.'
    for idx in range(min(len(existing_pairs), len(new_pairs))):
        old_t, old_r = existing_pairs[idx]
        new_t, new_r = new_pairs[idx]
        if (old_t != '' and new_t != old_t) or new_r != old_r:
            return 'Бар жолдарды өңдеу рұқсаты өшірілген.'
    return None


def _load_project_detail(
    conn: sqlite3.Connection,
    project_id: int,
    current_user: dict[str, Any],
) -> tuple[int, dict[str, Any]]:
    project = conn.execute(
        """
        SELECT p.*, u.login AS client_login, u.display_name AS client_display_name
        FROM projects p
        LEFT JOIN users u ON u.id = p.client_user_id
        WHERE p.id = ?
        """,
        (project_id,),
    ).fetchone()
    if not project:
        return 404, {'error': 'Жоба табылмады.'}

    if not _can_access_project(conn, project, current_user):
        return 403, {'error': 'Бұл жобаға кіруге рұқсатыңыз жоқ.'}

    is_admin = current_user['role'] == 'ADMIN'
    perms = current_user['permissions']
    can_view_strategy = is_admin or perms['can_view_strategy']

    plan_rows = conn.execute(
        """
        SELECT id, sort_order, topic, reference_url
        FROM project_plan_rows
        WHERE project_id = ?
        ORDER BY sort_order ASC, id ASC
        """,
        (project_id,),
    ).fetchall()

    comments = conn.execute(
        """
        SELECT c.id, c.body, c.created_at, u.id AS author_id, u.display_name AS author_name, u.role AS author_role
        FROM project_comments c
        JOIN users u ON u.id = c.author_user_id
        WHERE c.project_id = ?
        ORDER BY c.id ASC
        """,
        (project_id,),
    ).fetchall()

    return 200, {
        'id': project['id'],
        'name': project['name'],
        'is_default': bool(project['is_default']),
        'client_user_id': project['client_user_id'],
        'client_login': project['client_login'],
        'client_display_name': project['client_display_name'],
        'strategy_text': project['strategy_text'] if can_view_strategy else '',
        'can_view_strategy': can_view_strategy,
        'script_title': project['script_title'],
        'script_body': project['script_body'],
        'plan_rows': [row_to_dict(r) for r in plan_rows],
        'comments': [row_to_dict(c) for c in comments],
        'updated_at': project['updated_at'],
    }


def make_handler(app_state: AppState):
    class ContentPlannerHandler(BaseHTTPRequestHandler):
        protocol_version = 'HTTP/1.1'

        def log_message(self, format: str, *args: Any) -> None:
            pass

        def _is_https_request(self) -> bool:
            env_secure = os.environ.get('COOKIE_SECURE', '').strip().lower()
            if env_secure in ('1', 'true', 'yes'):
                return True
            proto = (self.headers.get('X-Forwarded-Proto') or '').lower()
            return proto == 'https'

        def _session_cookie_header(self, token: str, clear: bool = False) -> str:
            samesite = os.environ.get('COOKIE_SAMESITE', 'Lax').strip() or 'Lax'
            parts = [
                f'{SESSION_COOKIE_NAME}={token}',
                'HttpOnly',
                f'SameSite={samesite}',
                'Path=/',
            ]
            if clear:
                parts.append('Max-Age=0')
            else:
                parts.append(f'Max-Age={SESSION_MAX_AGE}')
            if self._is_https_request() or samesite.lower() == 'none':
                parts.append('Secure')
            return '; '.join(parts)

        def _append_cors_headers(self) -> None:
            origin = (self.headers.get('Origin') or '').rstrip('/')
            allowed = _get_allowed_origins()
            if origin and (origin in allowed or '*' in allowed):
                self.send_header('Access-Control-Allow-Origin', origin)
                self.send_header('Access-Control-Allow-Credentials', 'true')
                self.send_header('Vary', 'Origin')
                self.send_header('Access-Control-Allow-Headers', 'Content-Type, Authorization')
                self.send_header('Access-Control-Allow-Methods', 'GET, POST, PUT, PATCH, DELETE, OPTIONS')

        def _send_json(
            self,
            status: int,
            payload: Any,
            extra_headers: list[tuple[str, str]] | None = None,
        ) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode('utf-8')
            self.send_response(status)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('X-Frame-Options', 'SAMEORIGIN')
            self._append_cors_headers()
            if extra_headers:
                for name, value in extra_headers:
                    self.send_header(name, value)
            self.end_headers()
            self.wfile.write(body)

        def _read_json_body(self) -> dict[str, Any] | None:
            length_str = self.headers.get('Content-Length', '0')
            try:
                length = int(length_str)
            except ValueError:
                return None
            if length < 0 or length > 2_000_000:
                return None
            raw = self.rfile.read(length) if length > 0 else b'{}'
            try:
                data = json.loads(raw.decode('utf-8'))
            except (UnicodeDecodeError, json.JSONDecodeError):
                return None
            return data if isinstance(data, dict) else None

        def _require_user(self) -> dict[str, Any] | None:
            user = _authenticate_request(
                app_state.conn,
                self.headers.get('Cookie'),
                self.headers.get('Authorization'),
            )
            if not user:
                self._send_json(HTTPStatus.UNAUTHORIZED, {'error': 'Жүйеге кіру қажет.'})
                return None
            return user

        def _require_admin(self) -> dict[str, Any] | None:
            user = self._require_user()
            if not user:
                return None
            if user['role'] != 'ADMIN':
                self._send_json(HTTPStatus.FORBIDDEN, {'error': 'Тек әкімшіге рұқсат етілген.'})
                return None
            return user

        def _serve_static(self, raw_path: str) -> None:
            if not DIST_DIR.exists():
                self._send_json(
                    HTTPStatus.NOT_FOUND,
                    {'error': 'Frontend build табылмады. Vite арқылы іске қосыңыз.'},
                )
                return

            rel = urllib.parse.unquote(raw_path.lstrip('/')) or 'index.html'
            candidate = (DIST_DIR / rel).resolve()
            if not str(candidate).startswith(str(DIST_DIR.resolve())) or not candidate.is_file():
                candidate = (DIST_DIR / 'index.html').resolve()

            data = candidate.read_bytes()
            mime, _ = mimetypes.guess_type(str(candidate))
            self.send_response(HTTPStatus.OK)
            self.send_header('Content-Type', mime or 'application/octet-stream')
            self.send_header('Content-Length', str(len(data)))
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.end_headers()
            self.wfile.write(data)

        def do_OPTIONS(self) -> None:
            self.send_response(HTTPStatus.NO_CONTENT)
            self.send_header('Content-Length', '0')
            self._append_cors_headers()
            self.end_headers()

        def do_GET(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path
            query = urllib.parse.parse_qs(parsed.query)

            if not path.startswith('/api/'):
                self._serve_static(path)
                return

            with app_state.lock:
                conn = app_state.conn

                if path == '/api/health':
                    self._send_json(200, {'ok': True})
                    return

                if path == '/api/auth/me':
                    admin_count = conn.execute(
                        "SELECT COUNT(*) FROM users WHERE role = 'ADMIN'"
                    ).fetchone()[0]
                    user = _authenticate_request(
                        conn,
                        self.headers.get('Cookie'),
                        self.headers.get('Authorization'),
                    )
                    user_payload = (
                        {k: v for k, v in user.items() if k != '_token'}
                        if user
                        else None
                    )
                    self._send_json(
                        200,
                        {
                            'needs_setup': admin_count == 0,
                            'admin_login': get_admin_login() if admin_count == 0 else None,
                            'user': user_payload,
                        },
                    )
                    return

                user = self._require_user()
                if not user:
                    return

                if path == '/api/instagram/callback':
                    code = (query.get('code') or [''])[0]
                    state_val = (query.get('state') or [''])[0]
                    expected_uid = app_state.oauth_states.pop(state_val, None)
                    if not code or expected_uid is None or expected_uid != user['id']:
                        self._send_json(403, {'error': 'Жарамсыз немесе бөтен OAuth сұранысы.'})
                        return
                    try:
                        token = exchange_oauth_code(code)
                        self._send_json(
                            200,
                            {
                                'access_token': token,
                                'message': 'OAuth токен алынды. Статистика бетінде Instagram Business ID арқылы қосыңыз.',
                            },
                        )
                    except MetaApiError as exc:
                        self._send_json(exc.status_code, {'error': str(exc)})
                    return

                if path == '/api/settings':
                    rows = conn.execute('SELECT key, value FROM app_settings').fetchall()
                    settings_map = {r['key']: r['value'] for r in rows}
                    user_rows = conn.execute(
                        'SELECT key, value FROM user_settings WHERE user_id = ?',
                        (user['id'],),
                    ).fetchall()
                    user_map = {r['key']: r['value'] for r in user_rows}
                    self._send_json(
                        200,
                        {
                            'reels_turnkey_price': settings_map.get('reels_turnkey_price', '300 000 тг'),
                            'whatsapp_phone': settings_map.get('whatsapp_phone', ''),
                            'user_settings': user_map,
                        },
                    )
                    return

                if path == '/api/content-plan':
                    period = (query.get('period') or ['week'])[0]
                    if period not in PLAN_PERIODS:
                        self._send_json(400, {'error': 'Жарамсыз кезең.'})
                        return
                    ensure_user_seed_data(conn, user['id'])
                    conn.commit()
                    rows = conn.execute(
                        """
                        SELECT id, sort_order, topic, reference_url
                        FROM content_plan_rows
                        WHERE user_id = ? AND period = ?
                        ORDER BY sort_order ASC, id ASC
                        """,
                        (user['id'], period),
                    ).fetchall()
                    self._send_json(200, {'period': period, 'rows': [row_to_dict(r) for r in rows]})
                    return

                if path == '/api/reels':
                    ensure_user_seed_data(conn, user['id'])
                    conn.commit()
                    row = conn.execute(
                        'SELECT title, script, updated_at FROM reels_notes WHERE user_id = ?',
                        (user['id'],),
                    ).fetchone()
                    self._send_json(200, row_to_dict(row))
                    return

                if path == '/api/stories':
                    ensure_user_seed_data(conn, user['id'])
                    conn.commit()
                    row = conn.execute(
                        'SELECT content, updated_at FROM stories_plans WHERE user_id = ?',
                        (user['id'],),
                    ).fetchone()
                    self._send_json(200, row_to_dict(row))
                    return

                if path == '/api/ideas':
                    rows = conn.execute(
                        """
                        SELECT id, sort_order, title, reference_url
                        FROM ideas_rows
                        WHERE user_id = ?
                        ORDER BY sort_order ASC, id ASC
                        """,
                        (user['id'],),
                    ).fetchall()
                    self._send_json(200, {'rows': [row_to_dict(r) for r in rows]})
                    return

                if path == '/api/projects':
                    if user['role'] == 'ADMIN':
                        ensure_default_project(conn, user['id'])
                        conn.commit()
                        rows = conn.execute(
                            """
                            SELECT p.id, p.name, p.is_default, p.client_user_id, p.updated_at,
                                   u.login AS client_login, u.display_name AS client_display_name
                            FROM projects p
                            LEFT JOIN users u ON u.id = p.client_user_id
                            WHERE p.client_user_id = ?
                               OR p.client_user_id IS NULL
                               OR u.is_managed = 1
                            ORDER BY p.is_default DESC, p.id ASC
                            """,
                            (user['id'],),
                        ).fetchall()
                    else:
                        rows = conn.execute(
                            """
                            SELECT p.id, p.name, p.is_default, p.client_user_id, p.updated_at,
                                   u.login AS client_login, u.display_name AS client_display_name
                            FROM projects p
                            LEFT JOIN users u ON u.id = p.client_user_id
                            WHERE p.client_user_id = ?
                            ORDER BY p.id ASC
                            """,
                            (user['id'],),
                        ).fetchall()
                    self._send_json(200, {'projects': [row_to_dict(r) for r in rows]})
                    return

                project_match = re.fullmatch(r'/api/projects/(\d+)', path)
                if project_match:
                    project_id = int(project_match.group(1))
                    status, payload = _load_project_detail(conn, project_id, user)
                    self._send_json(status, payload)
                    return

                if path == '/api/admin/clients':
                    if user['role'] != 'ADMIN':
                        self._send_json(403, {'error': 'Тек әкімшіге рұқсат етілген.'})
                        return
                    client_rows = conn.execute(
                        """
                        SELECT u.id, u.login, u.display_name, u.created_at,
                               cp.can_view_strategy, cp.can_edit_strategy, cp.can_add_topics,
                               cp.can_edit_content_plan, cp.can_edit_scripts, cp.can_comment
                        FROM users u
                        LEFT JOIN client_permissions cp ON cp.user_id = u.id
                        WHERE u.role = 'CLIENT' AND u.is_managed = 1
                        ORDER BY u.id ASC
                        """
                    ).fetchall()
                    result = []
                    for c in client_rows:
                        proj_rows = conn.execute(
                            'SELECT id, name FROM projects WHERE client_user_id = ? ORDER BY id ASC',
                            (c['id'],),
                        ).fetchall()
                        result.append(
                            {
                                'id': c['id'],
                                'login': c['login'],
                                'display_name': c['display_name'],
                                'created_at': c['created_at'],
                                'permissions': serialize_permissions(c),
                                'projects': [row_to_dict(p) for p in proj_rows],
                            }
                        )
                    self._send_json(200, {'clients': result})
                    return

                if path == '/api/instagram/status':
                    state_token = secrets.token_urlsafe(16)
                    app_state.oauth_states[state_token] = user['id']
                    oauth_info = build_oauth_url(state_token)

                    conn_row = conn.execute(
                        'SELECT * FROM instagram_connections WHERE user_id = ?',
                        (user['id'],),
                    ).fetchone()
                    if not conn_row:
                        self._send_json(
                            200,
                            {
                                'connected': False,
                                'ig_account_id': None,
                                'ig_username': None,
                                'last_synced_at': None,
                                'metrics': None,
                                'oauth': oauth_info,
                            },
                        )
                        return

                    cached_metrics = None
                    if conn_row['cached_metrics_json']:
                        try:
                            cached_metrics = json.loads(conn_row['cached_metrics_json'])
                        except json.JSONDecodeError:
                            cached_metrics = None
                    self._send_json(
                        200,
                        {
                            'connected': True,
                            'ig_account_id': conn_row['ig_account_id'],
                            'ig_username': conn_row['ig_username'],
                            'last_synced_at': conn_row['last_synced_at'],
                            'metrics': cached_metrics,
                            'oauth': oauth_info,
                        },
                    )
                    return

            self._send_json(404, {'error': 'Маршрут табылмады.'})

        def do_POST(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path
            data = self._read_json_body()
            if data is None:
                self._send_json(400, {'error': 'Жарамсыз JSON дерегі.'})
                return

            with app_state.lock:
                conn = app_state.conn

                if path == '/api/auth/setup':
                    admin_count = conn.execute(
                        "SELECT COUNT(*) FROM users WHERE role = 'ADMIN'"
                    ).fetchone()[0]
                    if admin_count > 0:
                        self._send_json(409, {'error': 'Әкімші аккаунты бапталып қойған.'})
                        return

                    expected_admin = get_admin_login()
                    login = str(data.get('login', '')).strip()
                    password = str(data.get('password', ''))
                    display_name = str(data.get('display_name', '')).strip() or login
                    if login.lower() != expected_admin.lower():
                        self._send_json(
                            403,
                            {'error': f'Әкімші рөлі тек «{expected_admin}» аккаунтына беріледі.'},
                        )
                        return
                    if len(login) < 3 or len(password) < 4:
                        self._send_json(
                            400,
                            {'error': 'Логин кемінде 3 таңба, құпия сөз кемінде 4 таңба болуы тиіс.'},
                        )
                        return
                    if conn.execute('SELECT id FROM users WHERE LOWER(login) = LOWER(?)', (login,)).fetchone():
                        self._send_json(409, {'error': 'Бұл логин бос емес.'})
                        return

                    now = utc_now_iso()
                    cursor = conn.execute(
                        """
                        INSERT INTO users (login, display_name, role, is_managed, password_hash, created_at)
                        VALUES (?, ?, 'ADMIN', 0, ?, ?)
                        """,
                        (login, display_name, hash_password(password), now),
                    )
                    admin_id = cursor.lastrowid
                    ensure_default_project(conn, admin_id)
                    ensure_user_seed_data(conn, admin_id)
                    token, created_at, expires_at = generate_session_token()
                    conn.execute(
                        'INSERT INTO sessions (token, user_id, created_at, expires_at) VALUES (?, ?, ?, ?)',
                        (token, admin_id, created_at, expires_at),
                    )
                    conn.commit()
                    user_row = conn.execute('SELECT * FROM users WHERE id = ?', (admin_id,)).fetchone()
                    self._send_json(
                        201,
                        {'user': _serialize_user(conn, user_row)},
                        extra_headers=[('Set-Cookie', self._session_cookie_header(token))],
                    )
                    return

                if path == '/api/auth/register':
                    login = str(data.get('login', '')).strip()
                    password = str(data.get('password', ''))
                    display_name = str(data.get('display_name', '')).strip() or login
                    if len(login) < 3 or len(password) < 4:
                        self._send_json(
                            400,
                            {'error': 'Логин кемінде 3 таңба, құпия сөз кемінде 4 таңба болуы тиіс.'},
                        )
                        return
                    if login.lower() == get_admin_login().lower():
                        self._send_json(
                            403,
                            {'error': 'Бұл логин жүйе әкімшісіне резервтелген.'},
                        )
                        return
                    if conn.execute('SELECT id FROM users WHERE LOWER(login) = LOWER(?)', (login,)).fetchone():
                        self._send_json(409, {'error': 'Бұл логин бұрыннан бар.'})
                        return

                    now = utc_now_iso()
                    # Self-registered users always receive standard CLIENT role (never ADMIN).
                    cursor = conn.execute(
                        """
                        INSERT INTO users (login, display_name, role, is_managed, password_hash, created_at)
                        VALUES (?, ?, 'CLIENT', 0, ?, ?)
                        """,
                        (login, display_name, hash_password(password), now),
                    )
                    user_id = cursor.lastrowid
                    conn.execute(
                        """
                        INSERT INTO client_permissions (
                            user_id, can_view_strategy, can_edit_strategy,
                            can_add_topics, can_edit_content_plan, can_edit_scripts, can_comment
                        ) VALUES (?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            user_id,
                            SELF_REGISTERED_PERMISSIONS['can_view_strategy'],
                            SELF_REGISTERED_PERMISSIONS['can_edit_strategy'],
                            SELF_REGISTERED_PERMISSIONS['can_add_topics'],
                            SELF_REGISTERED_PERMISSIONS['can_edit_content_plan'],
                            SELF_REGISTERED_PERMISSIONS['can_edit_scripts'],
                            SELF_REGISTERED_PERMISSIONS['can_comment'],
                        ),
                    )
                    ensure_user_seed_data(conn, user_id)
                    create_personal_project(conn, user_id, 'Мой личный бренд')
                    token, created_at, expires_at = generate_session_token()
                    conn.execute(
                        'INSERT INTO sessions (token, user_id, created_at, expires_at) VALUES (?, ?, ?, ?)',
                        (token, user_id, created_at, expires_at),
                    )
                    conn.commit()
                    user_row = conn.execute('SELECT * FROM users WHERE id = ?', (user_id,)).fetchone()
                    self._send_json(
                        201,
                        {'user': _serialize_user(conn, user_row)},
                        extra_headers=[('Set-Cookie', self._session_cookie_header(token))],
                    )
                    return

                if path == '/api/auth/login':
                    login = str(data.get('login', '')).strip()
                    password = str(data.get('password', ''))
                    user_row = conn.execute(
                        'SELECT * FROM users WHERE LOWER(login) = LOWER(?)',
                        (login,),
                    ).fetchone()
                    if not user_row or not verify_password(password, user_row['password_hash']):
                        self._send_json(401, {'error': 'Логин немесе құпия сөз қате.'})
                        return

                    token, created_at, expires_at = generate_session_token()
                    conn.execute(
                        'INSERT INTO sessions (token, user_id, created_at, expires_at) VALUES (?, ?, ?, ?)',
                        (token, user_row['id'], created_at, expires_at),
                    )
                    conn.commit()
                    self._send_json(
                        200,
                        {'user': _serialize_user(conn, user_row)},
                        extra_headers=[('Set-Cookie', self._session_cookie_header(token))],
                    )
                    return

                if path == '/api/auth/logout':
                    user = _authenticate_request(
                        conn,
                        self.headers.get('Cookie'),
                        self.headers.get('Authorization'),
                    )
                    if user and user.get('_token'):
                        conn.execute('DELETE FROM sessions WHERE token = ?', (user['_token'],))
                        conn.commit()
                    self._send_json(
                        200,
                        {'ok': True},
                        extra_headers=[('Set-Cookie', self._session_cookie_header('', clear=True))],
                    )
                    return

                user = self._require_user()
                if not user:
                    return

                if path == '/api/projects':
                    name = str(data.get('name', '')).strip()
                    if not name:
                        self._send_json(400, {'error': 'Жоба атауын енгізіңіз.'})
                        return

                    if user['role'] == 'ADMIN':
                        client_user_id = data.get('client_user_id')
                        if client_user_id is not None:
                            client_exists = conn.execute(
                                "SELECT id FROM users WHERE id = ? AND role = 'CLIENT' AND is_managed = 1",
                                (client_user_id,),
                            ).fetchone()
                            if not client_exists:
                                self._send_json(400, {'error': 'Көрсетілген клиент табылмады.'})
                                return
                        else:
                            client_user_id = user['id']
                    else:
                        if user['is_managed']:
                            self._send_json(403, {'error': 'Жаңа жоба құру тек әкімшіге рұқсат етілген.'})
                            return
                        client_user_id = user['id']

                    project_id = create_personal_project(conn, int(client_user_id), name)
                    conn.commit()
                    _, detail = _load_project_detail(conn, project_id, user)
                    self._send_json(201, detail)
                    return

                comment_match = re.fullmatch(r'/api/projects/(\d+)/comments', path)
                if comment_match:
                    project_id = int(comment_match.group(1))
                    project = conn.execute(
                        'SELECT * FROM projects WHERE id = ?',
                        (project_id,),
                    ).fetchone()
                    if not project:
                        self._send_json(404, {'error': 'Жоба табылмады.'})
                        return
                    if not _can_access_project(conn, project, user):
                        self._send_json(403, {'error': 'Бұл жобаға кіруге рұқсатыңыз жоқ.'})
                        return
                    if user['role'] != 'ADMIN' and not user['permissions']['can_comment']:
                        self._send_json(403, {'error': 'Пікір қалдыру рұқсаты өшірілген.'})
                        return
                    body = str(data.get('body', '')).strip()
                    if not body:
                        self._send_json(400, {'error': 'Пікір мәтіні бос болмауы тиіс.'})
                        return
                    conn.execute(
                        """
                        INSERT INTO project_comments (project_id, author_user_id, body, created_at)
                        VALUES (?, ?, ?, ?)
                        """,
                        (project_id, user['id'], body, utc_now_iso()),
                    )
                    conn.commit()
                    _, detail = _load_project_detail(conn, project_id, user)
                    self._send_json(201, detail)
                    return

                if path == '/api/admin/clients':
                    if user['role'] != 'ADMIN':
                        self._send_json(403, {'error': 'Тек әкімшіге рұқсат етілген.'})
                        return
                    login = str(data.get('login', '')).strip()
                    password = str(data.get('password', ''))
                    display_name = str(data.get('display_name', '')).strip() or login
                    project_name = str(data.get('project_name', '')).strip() or display_name
                    existing_project_id = data.get('project_id')
                    perms_input = data.get('permissions') or {}

                    if len(login) < 3 or len(password) < 4:
                        self._send_json(
                            400,
                            {'error': 'Логин кемінде 3 таңба, құпия сөз кемінде 4 таңба болуы тиіс.'},
                        )
                        return

                    if conn.execute('SELECT id FROM users WHERE LOWER(login) = LOWER(?)', (login,)).fetchone():
                        self._send_json(409, {'error': 'Бұл логин бос емес.'})
                        return

                    now = utc_now_iso()
                    cursor = conn.execute(
                        """
                        INSERT INTO users (login, display_name, role, is_managed, password_hash, created_at)
                        VALUES (?, ?, 'CLIENT', 1, ?, ?)
                        """,
                        (login, display_name, hash_password(password), now),
                    )
                    client_id = cursor.lastrowid
                    perm_vals = {
                        k: int(bool(perms_input.get(k, DEFAULT_CLIENT_PERMISSIONS[k])))
                        for k in DEFAULT_CLIENT_PERMISSIONS
                    }
                    conn.execute(
                        """
                        INSERT INTO client_permissions (
                            user_id, can_view_strategy, can_edit_strategy,
                            can_add_topics, can_edit_content_plan, can_edit_scripts, can_comment
                        ) VALUES (?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            client_id,
                            perm_vals['can_view_strategy'],
                            perm_vals['can_edit_strategy'],
                            perm_vals['can_add_topics'],
                            perm_vals['can_edit_content_plan'],
                            perm_vals['can_edit_scripts'],
                            perm_vals['can_comment'],
                        ),
                    )
                    ensure_user_seed_data(conn, client_id)

                    if existing_project_id:
                        conn.execute(
                            'UPDATE projects SET client_user_id = ?, updated_at = ? WHERE id = ? AND is_default = 0',
                            (client_id, now, int(existing_project_id)),
                        )
                    else:
                        create_personal_project(conn, client_id, project_name)

                    conn.commit()
                    self._send_json(201, {'id': client_id, 'login': login, 'display_name': display_name})
                    return

                if path == '/api/instagram/connect':
                    ig_account_id = str(data.get('ig_account_id', '')).strip()
                    access_token = str(data.get('access_token', '')).strip()
                    if not ig_account_id or not access_token:
                        self._send_json(
                            400,
                            {'error': 'Instagram Business Account ID және Access Token енгізіңіз.'},
                        )
                        return
                    try:
                        username, metrics = fetch_instagram_metrics(ig_account_id, access_token)
                    except MetaApiError as exc:
                        self._send_json(exc.status_code, {'error': str(exc)})
                        return

                    now = utc_now_iso()
                    conn.execute(
                        """
                        INSERT INTO instagram_connections (user_id, ig_account_id, ig_username, access_token, connected_at, last_synced_at, cached_metrics_json)
                        VALUES (?, ?, ?, ?, ?, ?, ?)
                        ON CONFLICT(user_id) DO UPDATE SET
                            ig_account_id = excluded.ig_account_id,
                            ig_username = excluded.ig_username,
                            access_token = excluded.access_token,
                            last_synced_at = excluded.last_synced_at,
                            cached_metrics_json = excluded.cached_metrics_json
                        """,
                        (
                            user['id'],
                            ig_account_id,
                            username,
                            access_token,
                            now,
                            now,
                            json.dumps(metrics),
                        ),
                    )
                    conn.commit()
                    self._send_json(
                        200,
                        {
                            'connected': True,
                            'ig_account_id': ig_account_id,
                            'ig_username': username,
                            'last_synced_at': now,
                            'metrics': metrics,
                        },
                    )
                    return

                if path == '/api/instagram/refresh':
                    conn_row = conn.execute(
                        'SELECT * FROM instagram_connections WHERE user_id = ?',
                        (user['id'],),
                    ).fetchone()
                    if not conn_row:
                        self._send_json(400, {'error': 'Instagram аккаунты қосылмаған.'})
                        return
                    try:
                        username, metrics = fetch_instagram_metrics(
                            conn_row['ig_account_id'],
                            conn_row['access_token'],
                        )
                    except MetaApiError as exc:
                        self._send_json(exc.status_code, {'error': str(exc)})
                        return
                    now = utc_now_iso()
                    conn.execute(
                        """
                        UPDATE instagram_connections
                        SET ig_username = ?, last_synced_at = ?, cached_metrics_json = ?
                        WHERE user_id = ?
                        """,
                        (username, now, json.dumps(metrics), user['id']),
                    )
                    conn.commit()
                    self._send_json(
                        200,
                        {
                            'connected': True,
                            'ig_account_id': conn_row['ig_account_id'],
                            'ig_username': username,
                            'last_synced_at': now,
                            'metrics': metrics,
                        },
                    )
                    return

            self._send_json(404, {'error': 'Маршрут табылмады.'})

        def do_PUT(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path
            data = self._read_json_body()
            if data is None:
                self._send_json(400, {'error': 'Жарамсыз JSON дерегі.'})
                return

            with app_state.lock:
                conn = app_state.conn
                user = self._require_user()
                if not user:
                    return

                if path == '/api/settings':
                    now = utc_now_iso()
                    if 'user_settings' in data and isinstance(data['user_settings'], dict):
                        for k, v in data['user_settings'].items():
                            conn.execute(
                                """
                                INSERT INTO user_settings (user_id, key, value, updated_at)
                                VALUES (?, ?, ?, ?)
                                ON CONFLICT(user_id, key) DO UPDATE SET
                                    value = excluded.value,
                                    updated_at = excluded.updated_at
                                """,
                                (user['id'], str(k), str(v), now),
                            )

                    if 'reels_turnkey_price' in data or 'whatsapp_phone' in data:
                        if user['role'] != 'ADMIN':
                            self._send_json(403, {'error': 'Тек әкімшіге рұқсат етілген.'})
                            return
                        if 'reels_turnkey_price' in data:
                            conn.execute(
                                """
                                INSERT INTO app_settings (key, value, updated_at)
                                VALUES ('reels_turnkey_price', ?, ?)
                                ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
                                """,
                                (str(data['reels_turnkey_price']), now),
                            )
                        if 'whatsapp_phone' in data:
                            conn.execute(
                                """
                                INSERT INTO app_settings (key, value, updated_at)
                                VALUES ('whatsapp_phone', ?, ?)
                                ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
                                """,
                                (str(data['whatsapp_phone']).strip(), now),
                            )

                    conn.commit()
                    rows = conn.execute('SELECT key, value FROM app_settings').fetchall()
                    settings_map = {r['key']: r['value'] for r in rows}
                    user_rows = conn.execute(
                        'SELECT key, value FROM user_settings WHERE user_id = ?',
                        (user['id'],),
                    ).fetchall()
                    user_map = {r['key']: r['value'] for r in user_rows}
                    self._send_json(
                        200,
                        {
                            'reels_turnkey_price': settings_map.get('reels_turnkey_price', '300 000 тг'),
                            'whatsapp_phone': settings_map.get('whatsapp_phone', ''),
                            'user_settings': user_map,
                        },
                    )
                    return

                if path == '/api/content-plan':
                    period = str(data.get('period', 'week'))
                    if period not in PLAN_PERIODS:
                        self._send_json(400, {'error': 'Жарамсыз кезең.'})
                        return
                    rows = data.get('rows')
                    if not isinstance(rows, list):
                        self._send_json(400, {'error': 'Жолдар тізімі қажет.'})
                        return

                    existing_rows = conn.execute(
                        """
                        SELECT topic, reference_url
                        FROM content_plan_rows
                        WHERE user_id = ? AND period = ?
                        ORDER BY sort_order ASC, id ASC
                        """,
                        (user['id'], period),
                    ).fetchall()
                    existing_pairs = [(r['topic'], r['reference_url']) for r in existing_rows]
                    new_pairs = [
                        (str(item.get('topic', '')), str(item.get('reference_url', '')))
                        for item in rows
                        if isinstance(item, dict)
                    ]
                    perm_error = _validate_client_plan_write(user, existing_pairs, new_pairs)
                    if perm_error:
                        self._send_json(403, {'error': perm_error})
                        return

                    conn.execute(
                        'DELETE FROM content_plan_rows WHERE user_id = ? AND period = ?',
                        (user['id'], period),
                    )
                    to_insert = [
                        (
                            user['id'],
                            period,
                            idx,
                            str(item.get('topic', '')),
                            str(item.get('reference_url', '')),
                        )
                        for idx, item in enumerate(rows)
                        if isinstance(item, dict)
                    ]
                    conn.executemany(
                        """
                        INSERT INTO content_plan_rows (user_id, period, sort_order, topic, reference_url)
                        VALUES (?, ?, ?, ?, ?)
                        """,
                        to_insert,
                    )
                    conn.commit()
                    saved_rows = conn.execute(
                        """
                        SELECT id, sort_order, topic, reference_url
                        FROM content_plan_rows
                        WHERE user_id = ? AND period = ?
                        ORDER BY sort_order ASC, id ASC
                        """,
                        (user['id'], period),
                    ).fetchall()
                    self._send_json(200, {'period': period, 'rows': [row_to_dict(r) for r in saved_rows]})
                    return

                if path == '/api/reels':
                    if user['role'] == 'CLIENT' and not user['permissions']['can_edit_scripts']:
                        self._send_json(403, {'error': 'Сценарийді өңдеу рұқсаты жоқ.'})
                        return
                    title = str(data.get('title', ''))
                    script = str(data.get('script', ''))
                    now = utc_now_iso()
                    conn.execute(
                        """
                        INSERT INTO reels_notes (user_id, title, script, updated_at)
                        VALUES (?, ?, ?, ?)
                        ON CONFLICT(user_id) DO UPDATE SET
                            title = excluded.title,
                            script = excluded.script,
                            updated_at = excluded.updated_at
                        """,
                        (user['id'], title, script, now),
                    )
                    conn.commit()
                    self._send_json(200, {'title': title, 'script': script, 'updated_at': now})
                    return

                if path == '/api/stories':
                    content = str(data.get('content', ''))
                    now = utc_now_iso()
                    conn.execute(
                        """
                        INSERT INTO stories_plans (user_id, content, updated_at)
                        VALUES (?, ?, ?)
                        ON CONFLICT(user_id) DO UPDATE SET
                            content = excluded.content,
                            updated_at = excluded.updated_at
                        """,
                        (user['id'], content, now),
                    )
                    conn.commit()
                    self._send_json(200, {'content': content, 'updated_at': now})
                    return

                if path == '/api/ideas':
                    rows = data.get('rows')
                    if not isinstance(rows, list):
                        self._send_json(400, {'error': 'Идеялар тізімі қажет.'})
                        return
                    conn.execute('DELETE FROM ideas_rows WHERE user_id = ?', (user['id'],))
                    to_insert = [
                        (
                            user['id'],
                            idx,
                            str(item.get('title', '')),
                            str(item.get('reference_url', '')),
                        )
                        for idx, item in enumerate(rows)
                        if isinstance(item, dict)
                    ]
                    conn.executemany(
                        """
                        INSERT INTO ideas_rows (user_id, sort_order, title, reference_url)
                        VALUES (?, ?, ?, ?)
                        """,
                        to_insert,
                    )
                    conn.commit()
                    saved_rows = conn.execute(
                        """
                        SELECT id, sort_order, title, reference_url
                        FROM ideas_rows
                        WHERE user_id = ?
                        ORDER BY sort_order ASC, id ASC
                        """,
                        (user['id'],),
                    ).fetchall()
                    self._send_json(200, {'rows': [row_to_dict(r) for r in saved_rows]})
                    return

                strat_match = re.fullmatch(r'/api/projects/(\d+)/strategy', path)
                if strat_match:
                    project_id = int(strat_match.group(1))
                    project = conn.execute('SELECT * FROM projects WHERE id = ?', (project_id,)).fetchone()
                    if not project:
                        self._send_json(404, {'error': 'Жоба табылмады.'})
                        return
                    if not _can_access_project(conn, project, user):
                        self._send_json(403, {'error': 'Бұл жобаға кіруге рұқсатыңыз жоқ.'})
                        return
                    if user['role'] != 'ADMIN' and not user['permissions']['can_edit_strategy']:
                        self._send_json(403, {'error': 'Контент-стратегияны өңдеу рұқсаты жоқ.'})
                        return
                    strategy_text = str(data.get('strategy_text', ''))
                    now = utc_now_iso()
                    conn.execute(
                        'UPDATE projects SET strategy_text = ?, updated_at = ? WHERE id = ?',
                        (strategy_text, now, project_id),
                    )
                    conn.commit()
                    _, detail = _load_project_detail(conn, project_id, user)
                    self._send_json(200, detail)
                    return

                plan_match = re.fullmatch(r'/api/projects/(\d+)/plan', path)
                if plan_match:
                    project_id = int(plan_match.group(1))
                    project = conn.execute('SELECT * FROM projects WHERE id = ?', (project_id,)).fetchone()
                    if not project:
                        self._send_json(404, {'error': 'Жоба табылмады.'})
                        return
                    rows = data.get('rows')
                    if not isinstance(rows, list):
                        self._send_json(400, {'error': 'Жолдар тізімі қажет.'})
                        return
                    if not _can_access_project(conn, project, user):
                        self._send_json(403, {'error': 'Бұл жобаға кіруге рұқсатыңыз жоқ.'})
                        return
                    existing_rows = conn.execute(
                        'SELECT topic, reference_url FROM project_plan_rows WHERE project_id = ? ORDER BY sort_order ASC, id ASC',
                        (project_id,),
                    ).fetchall()
                    existing_pairs = [(r['topic'], r['reference_url']) for r in existing_rows]
                    new_pairs = [
                        (str(item.get('topic', '')), str(item.get('reference_url', '')))
                        for item in rows
                        if isinstance(item, dict)
                    ]
                    perm_error = _validate_client_plan_write(user, existing_pairs, new_pairs)
                    if perm_error:
                        self._send_json(403, {'error': perm_error})
                        return

                    conn.execute('DELETE FROM project_plan_rows WHERE project_id = ?', (project_id,))
                    to_insert = [
                        (
                            project_id,
                            idx,
                            str(item.get('topic', '')),
                            str(item.get('reference_url', '')),
                        )
                        for idx, item in enumerate(rows)
                        if isinstance(item, dict)
                    ]
                    conn.executemany(
                        'INSERT INTO project_plan_rows (project_id, sort_order, topic, reference_url) VALUES (?, ?, ?, ?)',
                        to_insert,
                    )
                    conn.execute(
                        'UPDATE projects SET updated_at = ? WHERE id = ?',
                        (utc_now_iso(), project_id),
                    )
                    conn.commit()
                    _, detail = _load_project_detail(conn, project_id, user)
                    self._send_json(200, detail)
                    return

                script_match = re.fullmatch(r'/api/projects/(\d+)/script', path)
                if script_match:
                    project_id = int(script_match.group(1))
                    project = conn.execute('SELECT * FROM projects WHERE id = ?', (project_id,)).fetchone()
                    if not project:
                        self._send_json(404, {'error': 'Жоба табылмады.'})
                        return
                    if not _can_access_project(conn, project, user):
                        self._send_json(403, {'error': 'Бұл жобаға кіруге рұқсатыңыз жоқ.'})
                        return
                    if user['role'] != 'ADMIN' and not user['permissions']['can_edit_scripts']:
                        self._send_json(403, {'error': 'Сценарийді өңдеу рұқсаты жоқ.'})
                        return
                    script_title = str(data.get('script_title', ''))
                    script_body = str(data.get('script_body', ''))
                    conn.execute(
                        'UPDATE projects SET script_title = ?, script_body = ?, updated_at = ? WHERE id = ?',
                        (script_title, script_body, utc_now_iso(), project_id),
                    )
                    conn.commit()
                    _, detail = _load_project_detail(conn, project_id, user)
                    self._send_json(200, detail)
                    return

            self._send_json(404, {'error': 'Маршрут табылмады.'})

        def do_PATCH(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path
            data = self._read_json_body()
            if data is None:
                self._send_json(400, {'error': 'Жарамсыз JSON дерегі.'})
                return

            with app_state.lock:
                conn = app_state.conn
                user = self._require_user()
                if not user:
                    return

                proj_match = re.fullmatch(r'/api/projects/(\d+)', path)
                if proj_match:
                    project_id = int(proj_match.group(1))
                    project = conn.execute('SELECT * FROM projects WHERE id = ?', (project_id,)).fetchone()
                    if not project:
                        self._send_json(404, {'error': 'Жоба табылмады.'})
                        return
                    if not _can_access_project(conn, project, user):
                        self._send_json(403, {'error': 'Бұл жобаға кіруге рұқсатыңыз жоқ.'})
                        return
                    if user['role'] != 'ADMIN' and user['is_managed']:
                        self._send_json(403, {'error': 'Тек әкімшіге рұқсат етілген.'})
                        return

                    name = str(data.get('name', project['name'])).strip() or project['name']
                    client_user_id = project['client_user_id']
                    if user['role'] == 'ADMIN' and 'client_user_id' in data:
                        raw_cid = data['client_user_id']
                        client_user_id = int(raw_cid) if raw_cid else None
                    conn.execute(
                        'UPDATE projects SET name = ?, client_user_id = ?, updated_at = ? WHERE id = ?',
                        (name, client_user_id, utc_now_iso(), project_id),
                    )
                    conn.commit()
                    _, detail = _load_project_detail(conn, project_id, user)
                    self._send_json(200, detail)
                    return

                client_match = re.fullmatch(r'/api/admin/clients/(\d+)', path)
                if client_match:
                    if user['role'] != 'ADMIN':
                        self._send_json(403, {'error': 'Тек әкімшіге рұқсат етілген.'})
                        return
                    client_id = int(client_match.group(1))
                    client_row = conn.execute(
                        "SELECT * FROM users WHERE id = ? AND role = 'CLIENT' AND is_managed = 1",
                        (client_id,),
                    ).fetchone()
                    if not client_row:
                        self._send_json(404, {'error': 'Клиент табылмады.'})
                        return

                    new_display = str(data.get('display_name', client_row['display_name'])).strip() or client_row['display_name']
                    new_login = str(data.get('login', client_row['login'])).strip() or client_row['login']
                    if new_login.lower() != client_row['login'].lower():
                        if conn.execute(
                            'SELECT id FROM users WHERE LOWER(login) = LOWER(?) AND id != ?',
                            (new_login, client_id),
                        ).fetchone():
                            self._send_json(409, {'error': 'Бұл логин бос емес.'})
                            return
                    conn.execute(
                        'UPDATE users SET display_name = ?, login = ? WHERE id = ?',
                        (new_display, new_login, client_id),
                    )

                    new_password = data.get('password')
                    if isinstance(new_password, str) and new_password.strip():
                        if len(new_password) < 4:
                            self._send_json(400, {'error': 'Құпия сөз кемінде 4 таңба болуы тиіс.'})
                            return
                        conn.execute(
                            'UPDATE users SET password_hash = ? WHERE id = ?',
                            (hash_password(new_password), client_id),
                        )

                    perms = data.get('permissions')
                    if isinstance(perms, dict):
                        cur = serialize_permissions(
                            conn.execute('SELECT * FROM client_permissions WHERE user_id = ?', (client_id,)).fetchone()
                        )
                        merged = {
                            k: int(bool(perms.get(k, cur[k])))
                            for k in DEFAULT_CLIENT_PERMISSIONS
                        }
                        conn.execute(
                            """
                            INSERT INTO client_permissions (
                                user_id, can_view_strategy, can_edit_strategy,
                                can_add_topics, can_edit_content_plan, can_edit_scripts, can_comment
                            ) VALUES (?, ?, ?, ?, ?, ?, ?)
                            ON CONFLICT(user_id) DO UPDATE SET
                                can_view_strategy = excluded.can_view_strategy,
                                can_edit_strategy = excluded.can_edit_strategy,
                                can_add_topics = excluded.can_add_topics,
                                can_edit_content_plan = excluded.can_edit_content_plan,
                                can_edit_scripts = excluded.can_edit_scripts,
                                can_comment = excluded.can_comment
                            """,
                            (
                                client_id,
                                merged['can_view_strategy'],
                                merged['can_edit_strategy'],
                                merged['can_add_topics'],
                                merged['can_edit_content_plan'],
                                merged['can_edit_scripts'],
                                merged['can_comment'],
                            ),
                        )
                    conn.commit()
                    self._send_json(200, {'ok': True})
                    return

            self._send_json(404, {'error': 'Маршрут табылмады.'})

        def do_DELETE(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path

            with app_state.lock:
                conn = app_state.conn
                user = self._require_user()
                if not user:
                    return

                if path == '/api/instagram/disconnect':
                    conn.execute('DELETE FROM instagram_connections WHERE user_id = ?', (user['id'],))
                    conn.commit()
                    self._send_json(200, {'connected': False, 'metrics': None})
                    return

                proj_match = re.fullmatch(r'/api/projects/(\d+)', path)
                if proj_match:
                    project_id = int(proj_match.group(1))
                    project = conn.execute('SELECT * FROM projects WHERE id = ?', (project_id,)).fetchone()
                    if not project:
                        self._send_json(404, {'error': 'Жоба табылмады.'})
                        return
                    if not _can_access_project(conn, project, user):
                        self._send_json(403, {'error': 'Бұл жобаға кіруге рұқсатыңыз жоқ.'})
                        return
                    if user['role'] != 'ADMIN' and user['is_managed']:
                        self._send_json(403, {'error': 'Тек әкімшіге рұқсат етілген.'})
                        return
                    if project['is_default']:
                        self._send_json(400, {'error': 'Негізгі жобаны өшіруге болмайды.'})
                        return
                    conn.execute('DELETE FROM projects WHERE id = ?', (project_id,))
                    conn.commit()
                    self._send_json(200, {'ok': True})
                    return

            self._send_json(404, {'error': 'Маршрут табылмады.'})

    return ContentPlannerHandler


def run_server(host: str | None = None, port: int | None = None) -> None:
    bind_host = host or os.environ.get('HOST', '0.0.0.0')
    bind_port = port or int(os.environ.get('PORT', '8000'))
    app_state = AppState()
    server = ThreadingHTTPServer((bind_host, bind_port), make_handler(app_state))
    print(f'Content Planner API running on http://{bind_host}:{bind_port}')
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        app_state.close()


if __name__ == '__main__':
    run_server()
