"""Dual-backend database layer: zero-config SQLite locally + PostgreSQL via DATABASE_URL."""

from __future__ import annotations

import re
import sqlite3
import ssl
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse

from flask import Flask, current_app, g

SQLITE_SCHEMA_SQL = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    username TEXT NOT NULL UNIQUE,
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    bio TEXT NOT NULL DEFAULT '',
    avatar_path TEXT NOT NULL DEFAULT '',
    website_url TEXT NOT NULL DEFAULT '',
    twitter_handle TEXT NOT NULL DEFAULT '',
    github_handle TEXT NOT NULL DEFAULT '',
    is_admin INTEGER NOT NULL DEFAULT 0,
    is_verified INTEGER NOT NULL DEFAULT 0,
    is_active INTEGER NOT NULL DEFAULT 1,
    verified_at TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS posts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    author_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    slug TEXT NOT NULL UNIQUE,
    subtitle TEXT NOT NULL DEFAULT '',
    content_html TEXT NOT NULL,
    content_text TEXT NOT NULL,
    cover_image TEXT NOT NULL DEFAULT '',
    category TEXT NOT NULL DEFAULT 'Vichaar',
    status TEXT NOT NULL DEFAULT 'draft' CHECK (status IN ('draft', 'published')),
    read_time_mins INTEGER NOT NULL DEFAULT 1,
    views_count INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
    published_at TEXT
);

CREATE TABLE IF NOT EXISTS post_tags (
    post_id INTEGER NOT NULL REFERENCES posts(id) ON DELETE CASCADE,
    tag TEXT NOT NULL,
    PRIMARY KEY (post_id, tag)
);

CREATE TABLE IF NOT EXISTS likes (
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    post_id INTEGER NOT NULL REFERENCES posts(id) ON DELETE CASCADE,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (user_id, post_id)
);

CREATE TABLE IF NOT EXISTS bookmarks (
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    post_id INTEGER NOT NULL REFERENCES posts(id) ON DELETE CASCADE,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (user_id, post_id)
);

CREATE TABLE IF NOT EXISTS comments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    post_id INTEGER NOT NULL REFERENCES posts(id) ON DELETE CASCADE,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    parent_id INTEGER REFERENCES comments(id) ON DELETE CASCADE,
    body TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS follows (
    follower_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    following_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (follower_id, following_id),
    CHECK (follower_id != following_id)
);

CREATE TABLE IF NOT EXISTS media (
    id TEXT PRIMARY KEY,
    content_type TEXT NOT NULL,
    data BLOB NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_posts_status_pub ON posts(status, published_at DESC);
CREATE INDEX IF NOT EXISTS idx_posts_author ON posts(author_id, status);
CREATE INDEX IF NOT EXISTS idx_posts_category ON posts(category, status);
CREATE INDEX IF NOT EXISTS idx_post_tags_tag ON post_tags(tag);
CREATE INDEX IF NOT EXISTS idx_comments_post ON comments(post_id, created_at ASC);
CREATE INDEX IF NOT EXISTS idx_likes_post ON likes(post_id);
CREATE INDEX IF NOT EXISTS idx_follows_following ON follows(following_id);
"""

PG_UTC_DEFAULT = "to_char(CURRENT_TIMESTAMP AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI:SS')"

PG_SCHEMA_STATEMENTS = [
    f"""
    CREATE TABLE IF NOT EXISTS users (
        id SERIAL PRIMARY KEY,
        name TEXT NOT NULL,
        username TEXT NOT NULL UNIQUE,
        email TEXT NOT NULL UNIQUE,
        password_hash TEXT NOT NULL,
        bio TEXT NOT NULL DEFAULT '',
        avatar_path TEXT NOT NULL DEFAULT '',
        website_url TEXT NOT NULL DEFAULT '',
        twitter_handle TEXT NOT NULL DEFAULT '',
        github_handle TEXT NOT NULL DEFAULT '',
        is_admin INTEGER NOT NULL DEFAULT 0,
        is_verified INTEGER NOT NULL DEFAULT 0,
        is_active INTEGER NOT NULL DEFAULT 1,
        verified_at TEXT,
        created_at TEXT NOT NULL DEFAULT ({PG_UTC_DEFAULT})
    )
    """,
    f"""
    CREATE TABLE IF NOT EXISTS posts (
        id SERIAL PRIMARY KEY,
        author_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        title TEXT NOT NULL,
        slug TEXT NOT NULL UNIQUE,
        subtitle TEXT NOT NULL DEFAULT '',
        content_html TEXT NOT NULL,
        content_text TEXT NOT NULL,
        cover_image TEXT NOT NULL DEFAULT '',
        category TEXT NOT NULL DEFAULT 'Vichaar',
        status TEXT NOT NULL DEFAULT 'draft' CHECK (status IN ('draft', 'published')),
        read_time_mins INTEGER NOT NULL DEFAULT 1,
        views_count INTEGER NOT NULL DEFAULT 0,
        created_at TEXT NOT NULL DEFAULT ({PG_UTC_DEFAULT}),
        updated_at TEXT NOT NULL DEFAULT ({PG_UTC_DEFAULT}),
        published_at TEXT
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS post_tags (
        post_id INTEGER NOT NULL REFERENCES posts(id) ON DELETE CASCADE,
        tag TEXT NOT NULL,
        PRIMARY KEY (post_id, tag)
    )
    """,
    f"""
    CREATE TABLE IF NOT EXISTS likes (
        user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        post_id INTEGER NOT NULL REFERENCES posts(id) ON DELETE CASCADE,
        created_at TEXT NOT NULL DEFAULT ({PG_UTC_DEFAULT}),
        PRIMARY KEY (user_id, post_id)
    )
    """,
    f"""
    CREATE TABLE IF NOT EXISTS bookmarks (
        user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        post_id INTEGER NOT NULL REFERENCES posts(id) ON DELETE CASCADE,
        created_at TEXT NOT NULL DEFAULT ({PG_UTC_DEFAULT}),
        PRIMARY KEY (user_id, post_id)
    )
    """,
    f"""
    CREATE TABLE IF NOT EXISTS comments (
        id SERIAL PRIMARY KEY,
        post_id INTEGER NOT NULL REFERENCES posts(id) ON DELETE CASCADE,
        user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        parent_id INTEGER REFERENCES comments(id) ON DELETE CASCADE,
        body TEXT NOT NULL,
        created_at TEXT NOT NULL DEFAULT ({PG_UTC_DEFAULT})
    )
    """,
    f"""
    CREATE TABLE IF NOT EXISTS follows (
        follower_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        following_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        created_at TEXT NOT NULL DEFAULT ({PG_UTC_DEFAULT}),
        PRIMARY KEY (follower_id, following_id),
        CHECK (follower_id != following_id)
    )
    """,
    f"""
    CREATE TABLE IF NOT EXISTS media (
        id TEXT PRIMARY KEY,
        content_type TEXT NOT NULL,
        data BYTEA NOT NULL,
        created_at TEXT NOT NULL DEFAULT ({PG_UTC_DEFAULT})
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_posts_status_pub ON posts(status, published_at DESC)",
    "CREATE INDEX IF NOT EXISTS idx_posts_author ON posts(author_id, status)",
    "CREATE INDEX IF NOT EXISTS idx_posts_category ON posts(category, status)",
    "CREATE INDEX IF NOT EXISTS idx_post_tags_tag ON post_tags(tag)",
    "CREATE INDEX IF NOT EXISTS idx_comments_post ON comments(post_id, created_at ASC)",
    "CREATE INDEX IF NOT EXISTS idx_likes_post ON likes(post_id)",
    "CREATE INDEX IF NOT EXISTS idx_follows_following ON follows(following_id)",
]

INSERT_AUTOINCREMENT_TABLES_RE = re.compile(
    r"^\s*INSERT\s+INTO\s+(users|posts|comments)\b", re.IGNORECASE
)
INSERT_OR_IGNORE_RE = re.compile(r"\bINSERT\s+OR\s+IGNORE\s+INTO\b", re.IGNORECASE)
DATETIME_NOW_RE = re.compile(r"datetime\s*\(\s*'now'\s*\)", re.IGNORECASE)


class DbRow(dict):
    """Dictionary row supporting both row['col'] and row[0] like sqlite3.Row."""

    def __init__(self, columns: list[str], values: tuple[Any, ...]) -> None:
        super().__init__(zip(columns, values))
        self._values = tuple(values)

    def __getitem__(self, key: str | int) -> Any:
        if isinstance(key, int):
            return self._values[key]
        return super().__getitem__(key)


def _replace_qmarks_outside_quotes(sql: str) -> str:
    """Convert SQLite '?' placeholders to PostgreSQL '%s' outside string literals."""
    out: list[str] = []
    in_quote = False
    i = 0
    n = len(sql)
    while i < n:
        ch = sql[i]
        if ch == "'":
            out.append(ch)
            if in_quote and i + 1 < n and sql[i + 1] == "'":
                out.append("'")
                i += 2
                continue
            in_quote = not in_quote
        elif ch == "%" and not in_quote:
            out.append("%%")
        elif ch == "?" and not in_quote:
            out.append("%s")
        else:
            out.append(ch)
        i += 1
    return "".join(out)


def translate_sql_for_postgres(sql: str) -> tuple[str, bool]:
    """Translate SQLite-style SQL queries into PostgreSQL-compatible SQL."""
    cleaned = DATETIME_NOW_RE.sub(PG_UTC_DEFAULT, sql.strip())
    is_ignore = bool(INSERT_OR_IGNORE_RE.search(cleaned))
    if is_ignore:
        cleaned = INSERT_OR_IGNORE_RE.sub("INSERT INTO", cleaned)
        cleaned = cleaned.rstrip("; \n\t") + " ON CONFLICT DO NOTHING"

    returns_id = False
    if (
        not is_ignore
        and INSERT_AUTOINCREMENT_TABLES_RE.match(cleaned)
        and "RETURNING" not in cleaned.upper()
    ):
        cleaned = cleaned.rstrip("; \n\t") + " RETURNING id"
        returns_id = True

    return _replace_qmarks_outside_quotes(cleaned), returns_id


class PgCursorWrapper:
    """Wrap a pg8000 DB-API cursor to match sqlite3.Cursor's DbRow interface."""

    def __init__(self, raw_cursor: Any, lastrowid: int | None = None) -> None:
        self._cur = raw_cursor
        self.lastrowid = lastrowid
        self.rowcount = getattr(raw_cursor, "rowcount", -1)
        self._columns = (
            [desc[0] for desc in raw_cursor.description]
            if getattr(raw_cursor, "description", None)
            else []
        )

    def fetchone(self) -> DbRow | None:
        row = self._cur.fetchone()
        if row is None:
            return None
        return DbRow(self._columns, row)

    def fetchall(self) -> list[DbRow]:
        rows = self._cur.fetchall()
        return [DbRow(self._columns, r) for r in rows]


class PgConnectionWrapper:
    """Wrap pg8000 connection with sqlite3-like .execute(), .commit(), .close()."""

    def __init__(self, raw_conn: Any) -> None:
        self._conn = raw_conn

    def execute(self, sql: str, params: tuple[Any, ...] | list[Any] = ()) -> PgCursorWrapper:
        pg_sql, returns_id = translate_sql_for_postgres(sql)
        cur = self._conn.cursor()
        cur.execute(pg_sql, tuple(params))
        last_id: int | None = None
        if returns_id:
            row = cur.fetchone()
            if row is not None:
                last_id = int(row[0])
        return PgCursorWrapper(cur, lastrowid=last_id)

    def commit(self) -> None:
        self._conn.commit()

    def rollback(self) -> None:
        self._conn.rollback()

    def close(self) -> None:
        self._conn.close()


def _connect_postgres(database_url: str) -> PgConnectionWrapper:
    """Open a PostgreSQL connection via pg8000 from a DATABASE_URL string."""
    import pg8000.dbapi

    parsed = urlparse(database_url)
    qs = parse_qs(parsed.query)
    host = parsed.hostname or "localhost"
    port = parsed.port or 5432
    database = (parsed.path or "").lstrip("/")
    user = unquote(parsed.username or "")
    password = unquote(parsed.password or "")

    sslmode = (qs.get("sslmode", [""])[0] or "").lower()
    use_ssl = sslmode in ("require", "verify-ca", "verify-full") or (
        host not in ("localhost", "127.0.0.1") and sslmode != "disable"
    )
    ssl_ctx = ssl.create_default_context() if use_ssl else None

    raw_conn = pg8000.dbapi.connect(
        user=user,
        password=password,
        host=host,
        port=port,
        database=database,
        ssl_context=ssl_ctx,
        timeout=15,
    )
    return PgConnectionWrapper(raw_conn)


def get_db() -> Any:
    """Return a request-scoped database connection (PostgreSQL if configured, else SQLite)."""
    if "db" not in g:
        db_url = current_app.config.get("DATABASE_URL") or ""
        if db_url:
            g.db = _connect_postgres(db_url)
        else:
            db_path = Path(current_app.config["DATABASE_PATH"])
            db_path.parent.mkdir(parents=True, exist_ok=True)
            conn = sqlite3.connect(db_path, detect_types=sqlite3.PARSE_DECLTYPES)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON;")
            if not current_app.config.get("TESTING"):
                conn.execute("PRAGMA journal_mode = WAL;")
            g.db = conn
    return g.db


def close_db(_error: BaseException | None = None) -> None:
    """Close the request-scoped database connection if opened."""
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


def _run_sqlite_migrations(db: sqlite3.Connection) -> None:
    """Safely add newer columns to existing SQLite databases."""
    user_cols = {
        row["name"] for row in db.execute("PRAGMA table_info(users)").fetchall()
    }
    migrations = {
        "is_admin": "ALTER TABLE users ADD COLUMN is_admin INTEGER NOT NULL DEFAULT 0",
        "is_verified": "ALTER TABLE users ADD COLUMN is_verified INTEGER NOT NULL DEFAULT 0",
        "is_active": "ALTER TABLE users ADD COLUMN is_active INTEGER NOT NULL DEFAULT 1",
        "verified_at": "ALTER TABLE users ADD COLUMN verified_at TEXT",
    }
    for col_name, alter_sql in migrations.items():
        if col_name not in user_cols:
            db.execute(alter_sql)


def init_db(app: Flask) -> None:
    """Initialize schema tables for SQLite or PostgreSQL and register teardown."""
    app.teardown_appcontext(close_db)
    with app.app_context():
        db = get_db()
        if app.config.get("DATABASE_URL"):
            for stmt in PG_SCHEMA_STATEMENTS:
                db.execute(stmt)
        else:
            db.executescript(SQLITE_SCHEMA_SQL)
            _run_sqlite_migrations(db)
        db.commit()
