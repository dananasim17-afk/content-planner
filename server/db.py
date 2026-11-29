import os
import sqlite3
from pathlib import Path
from typing import Any

from server.auth import hash_password, utc_now_iso

DEFAULT_DB_PATH = Path(__file__).resolve().parent / 'data' / 'content_planner.db'

DEFAULT_CLIENT_PERMISSIONS: dict[str, int] = {
    'can_view_strategy': 1,
    'can_edit_strategy': 0,
    'can_add_topics': 1,
    'can_edit_content_plan': 1,
    'can_edit_scripts': 1,
    'can_comment': 1,
}

SELF_REGISTERED_PERMISSIONS: dict[str, int] = {
    'can_view_strategy': 1,
    'can_edit_strategy': 1,
    'can_add_topics': 1,
    'can_edit_content_plan': 1,
    'can_edit_scripts': 1,
    'can_comment': 1,
}

PLAN_PERIODS = ('week', 'month', 'year')
INITIAL_CONTENT_PLAN_ROWS = 10


def get_admin_login() -> str:
    return os.environ.get('ADMIN_LOGIN', 'Aidana').strip() or 'Aidana'


def get_db_path() -> Path:
    env_path = os.environ.get('CONTENT_PLANNER_DB')
    return Path(env_path) if env_path else DEFAULT_DB_PATH


def get_connection(db_path: Path | None = None) -> sqlite3.Connection:
    target = db_path or get_db_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(target), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute('PRAGMA foreign_keys = ON;')
    conn.execute('PRAGMA journal_mode = WAL;')
    conn.execute('PRAGMA busy_timeout = 5000;')
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            login TEXT NOT NULL UNIQUE,
            display_name TEXT NOT NULL,
            role TEXT NOT NULL CHECK (role IN ('ADMIN', 'CLIENT')),
            is_managed INTEGER NOT NULL DEFAULT 0,
            password_hash TEXT NOT NULL,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS sessions (
            token TEXT PRIMARY KEY,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            created_at TEXT NOT NULL,
            expires_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS client_permissions (
            user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
            can_view_strategy INTEGER NOT NULL DEFAULT 1,
            can_edit_strategy INTEGER NOT NULL DEFAULT 0,
            can_add_topics INTEGER NOT NULL DEFAULT 1,
            can_edit_content_plan INTEGER NOT NULL DEFAULT 1,
            can_edit_scripts INTEGER NOT NULL DEFAULT 1,
            can_comment INTEGER NOT NULL DEFAULT 1
        );

        CREATE TABLE IF NOT EXISTS projects (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            client_user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
            is_default INTEGER NOT NULL DEFAULT 0,
            strategy_text TEXT NOT NULL DEFAULT '',
            script_title TEXT NOT NULL DEFAULT '',
            script_body TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS project_plan_rows (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
            sort_order INTEGER NOT NULL,
            topic TEXT NOT NULL DEFAULT '',
            reference_url TEXT NOT NULL DEFAULT ''
        );

        CREATE TABLE IF NOT EXISTS project_comments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
            author_user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            body TEXT NOT NULL,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS content_plan_rows (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            period TEXT NOT NULL CHECK (period IN ('week', 'month', 'year')),
            sort_order INTEGER NOT NULL,
            topic TEXT NOT NULL DEFAULT '',
            reference_url TEXT NOT NULL DEFAULT ''
        );

        CREATE TABLE IF NOT EXISTS reels_notes (
            user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
            title TEXT NOT NULL DEFAULT '',
            script TEXT NOT NULL DEFAULT '',
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS stories_plans (
            user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
            content TEXT NOT NULL DEFAULT '',
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS ideas_rows (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            sort_order INTEGER NOT NULL,
            title TEXT NOT NULL DEFAULT '',
            reference_url TEXT NOT NULL DEFAULT ''
        );

        CREATE TABLE IF NOT EXISTS app_settings (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL DEFAULT '',
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS user_settings (
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            key TEXT NOT NULL,
            value TEXT NOT NULL DEFAULT '',
            updated_at TEXT NOT NULL,
            PRIMARY KEY (user_id, key)
        );

        CREATE TABLE IF NOT EXISTS instagram_connections (
            user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
            ig_account_id TEXT NOT NULL,
            ig_username TEXT NOT NULL DEFAULT '',
            access_token TEXT NOT NULL,
            connected_at TEXT NOT NULL,
            last_synced_at TEXT NOT NULL DEFAULT '',
            cached_metrics_json TEXT NOT NULL DEFAULT ''
        );
        """
    )

    # Lightweight schema migration for existing SQLite databases.
    user_cols = {
        row['name'] for row in conn.execute('PRAGMA table_info(users)').fetchall()
    }
    if 'is_managed' not in user_cols:
        conn.execute('ALTER TABLE users ADD COLUMN is_managed INTEGER NOT NULL DEFAULT 0')
        # Preserve managed flag for pre-existing CLIENT accounts created by Admin.
        conn.execute("UPDATE users SET is_managed = 1 WHERE role = 'CLIENT'")

    now = utc_now_iso()
    default_wa = os.environ.get('WHATSAPP_PHONE', '77079750160').strip()
    conn.execute(
        """
        INSERT OR IGNORE INTO app_settings (key, value, updated_at)
        VALUES ('reels_turnkey_price', '300 000 тг', ?)
        """,
        (now,),
    )
    conn.execute(
        """
        INSERT OR IGNORE INTO app_settings (key, value, updated_at)
        VALUES ('whatsapp_phone', ?, ?)
        """,
        (default_wa, now),
    )

    seed_admin_from_env(conn)
    conn.commit()


def seed_admin_from_env(conn: sqlite3.Connection) -> None:
    """Bootstrap the sole ADMIN account (Aidana) if ADMIN_PASSWORD is provided in env."""
    admin_password = os.environ.get('ADMIN_PASSWORD', '').strip()
    if not admin_password:
        return
    has_admin = conn.execute(
        "SELECT id FROM users WHERE role = 'ADMIN' LIMIT 1"
    ).fetchone()
    if has_admin:
        return

    admin_login = get_admin_login()
    existing = conn.execute(
        'SELECT id FROM users WHERE LOWER(login) = LOWER(?)',
        (admin_login,),
    ).fetchone()
    if existing:
        conn.execute(
            "UPDATE users SET role = 'ADMIN', is_managed = 0, password_hash = ? WHERE id = ?",
            (hash_password(admin_password), existing['id']),
        )
        admin_id = existing['id']
    else:
        now = utc_now_iso()
        cursor = conn.execute(
            """
            INSERT INTO users (login, display_name, role, is_managed, password_hash, created_at)
            VALUES (?, ?, 'ADMIN', 0, ?, ?)
            """,
            (admin_login, admin_login, hash_password(admin_password), now),
        )
        admin_id = cursor.lastrowid

    ensure_default_project(conn, admin_id)
    ensure_user_seed_data(conn, admin_id)


def ensure_user_seed_data(conn: sqlite3.Connection, user_id: int) -> None:
    """Ensure a newly created user has 10 initial rows per Content Plan period."""
    for period in PLAN_PERIODS:
        count = conn.execute(
            'SELECT COUNT(*) FROM content_plan_rows WHERE user_id = ? AND period = ?',
            (user_id, period),
        ).fetchone()[0]
        if count == 0:
            conn.executemany(
                """
                INSERT INTO content_plan_rows (user_id, period, sort_order, topic, reference_url)
                VALUES (?, ?, ?, '', '')
                """,
                [(user_id, period, idx) for idx in range(INITIAL_CONTENT_PLAN_ROWS)],
            )

    now = utc_now_iso()
    conn.execute(
        """
        INSERT OR IGNORE INTO reels_notes (user_id, title, script, updated_at)
        VALUES (?, '', '', ?)
        """,
        (user_id, now),
    )
    conn.execute(
        """
        INSERT OR IGNORE INTO stories_plans (user_id, content, updated_at)
        VALUES (?, '', ?)
        """,
        (user_id, now),
    )


def ensure_default_project(conn: sqlite3.Connection, owner_user_id: int | None = None) -> None:
    if owner_user_id is not None:
        # Claim any legacy unowned default project for Admin, or check if Admin already has one.
        conn.execute(
            'UPDATE projects SET client_user_id = ? WHERE is_default = 1 AND client_user_id IS NULL',
            (owner_user_id,),
        )
        existing = conn.execute(
            'SELECT id FROM projects WHERE client_user_id = ? AND is_default = 1 LIMIT 1',
            (owner_user_id,),
        ).fetchone()
    else:
        existing = conn.execute(
            'SELECT id FROM projects WHERE is_default = 1 LIMIT 1'
        ).fetchone()

    if existing:
        return

    now = utc_now_iso()
    cursor = conn.execute(
        """
        INSERT INTO projects (name, client_user_id, is_default, strategy_text, script_title, script_body, created_at, updated_at)
        VALUES ('Мой личный бренд', ?, 1, '', '', '', ?, ?)
        """,
        (owner_user_id, now, now),
    )
    project_id = cursor.lastrowid
    conn.executemany(
        """
        INSERT INTO project_plan_rows (project_id, sort_order, topic, reference_url)
        VALUES (?, ?, '', '')
        """,
        [(project_id, idx) for idx in range(5)],
    )


def create_personal_project(conn: sqlite3.Connection, user_id: int, name: str = 'Мой личный бренд') -> int:
    now = utc_now_iso()
    cursor = conn.execute(
        """
        INSERT INTO projects (name, client_user_id, is_default, strategy_text, script_title, script_body, created_at, updated_at)
        VALUES (?, ?, 0, '', '', '', ?, ?)
        """,
        (name, user_id, now, now),
    )
    project_id = cursor.lastrowid
    conn.executemany(
        """
        INSERT INTO project_plan_rows (project_id, sort_order, topic, reference_url)
        VALUES (?, ?, '', '')
        """,
        [(project_id, idx) for idx in range(5)],
    )
    return project_id


def serialize_permissions(row: sqlite3.Row | None) -> dict[str, bool]:
    if row is None:
        return {key: bool(val) for key, val in DEFAULT_CLIENT_PERMISSIONS.items()}
    return {
        'can_view_strategy': bool(row['can_view_strategy']),
        'can_edit_strategy': bool(row['can_edit_strategy']),
        'can_add_topics': bool(row['can_add_topics']),
        'can_edit_content_plan': bool(row['can_edit_content_plan']),
        'can_edit_scripts': bool(row['can_edit_scripts']),
        'can_comment': bool(row['can_comment']),
    }


def row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
    return {key: row[key] for key in row.keys()}
