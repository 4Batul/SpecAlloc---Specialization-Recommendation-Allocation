"""SQLite access layer. Every query in the project is parameterized."""
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timezone

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    user_id         TEXT PRIMARY KEY,
    full_name       TEXT NOT NULL,
    role            TEXT NOT NULL CHECK (role IN ('student','faculty','admin')),
    password_hash   TEXT NOT NULL,
    is_active       INTEGER NOT NULL DEFAULT 1,
    failed_attempts INTEGER NOT NULL DEFAULT 0,
    locked_until    TEXT,
    created_at      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS student_profiles (
    student_id         TEXT PRIMARY KEY REFERENCES users(user_id),
    email_enc          TEXT,
    phone_enc          TEXT,
    cgpa_enc           TEXT,
    programming_enc    TEXT,
    mathematics_enc    TEXT,
    database_enc       TEXT,
    networking_enc     TEXT,
    skills             TEXT NOT NULL DEFAULT '[]',
    interests          TEXT NOT NULL DEFAULT '[]',
    marks_updated_at   TEXT,
    marks_updated_by   TEXT,
    profile_updated_at TEXT
);

CREATE TABLE IF NOT EXISTS specializations (
    spec_id        INTEGER PRIMARY KEY AUTOINCREMENT,
    name           TEXT NOT NULL UNIQUE,
    description    TEXT NOT NULL DEFAULT '',
    seats          INTEGER NOT NULL CHECK (seats >= 0),
    min_cgpa       REAL NOT NULL DEFAULT 0,
    key_subject    TEXT NOT NULL DEFAULT 'programming',
    min_key_marks  REAL NOT NULL DEFAULT 0,
    is_active      INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS preferences (
    student_id   TEXT NOT NULL REFERENCES users(user_id),
    rank         INTEGER NOT NULL CHECK (rank BETWEEN 1 AND 3),
    spec_id      INTEGER NOT NULL REFERENCES specializations(spec_id),
    submitted_at TEXT NOT NULL,
    PRIMARY KEY (student_id, rank)
);

CREATE TABLE IF NOT EXISTS recommendations (
    student_id      TEXT PRIMARY KEY REFERENCES users(user_id),
    generated_at    TEXT NOT NULL,
    payload_enc     TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS allocations (
    student_id      TEXT PRIMARY KEY REFERENCES users(user_id),
    spec_id         INTEGER REFERENCES specializations(spec_id),
    status          TEXT NOT NULL CHECK (status IN ('Allocated','Unallocated')),
    pref_rank       INTEGER,
    merit_enc       TEXT,
    remarks         TEXT,
    run_id          TEXT,
    allocated_at    TEXT NOT NULL,
    modified_by     TEXT
);

CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_log (
    log_id    INTEGER PRIMARY KEY AUTOINCREMENT,
    ts_utc    TEXT NOT NULL,
    user_id   TEXT,
    role      TEXT,
    action    TEXT NOT NULL,
    target    TEXT,
    outcome   TEXT NOT NULL,
    details   TEXT
);
CREATE INDEX IF NOT EXISTS idx_audit_ts ON audit_log(ts_utc);
CREATE INDEX IF NOT EXISTS idx_audit_user ON audit_log(user_id);
"""


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def now_iso() -> str:
    return utcnow().isoformat(timespec="milliseconds")


def connect() -> sqlite3.Connection:
    path = config.db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


_local = threading.local()


@contextmanager
def session():
    """Transaction scope: commit on success, roll back on error.

    Re-entrant per thread: a nested call (for example the audit logger being
    called while a service already holds a transaction) reuses the outer
    connection, which avoids SQLite write-lock deadlocks. The outermost
    scope commits.
    """
    existing = getattr(_local, "conn", None)
    if existing is not None:
        yield existing
        return
    conn = connect()
    _local.conn = conn
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        _local.conn = None
        conn.close()


def init_db() -> None:
    with session() as conn:
        conn.executescript(SCHEMA)
        conn.execute(
            "INSERT OR IGNORE INTO settings(key, value) VALUES ('preferences_open', '1')"
        )
        conn.execute(
            "INSERT OR IGNORE INTO settings(key, value) VALUES ('allocation_final', '0')"
        )


def get_setting(key: str, default: str = "") -> str:
    with session() as conn:
        row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else default


def set_setting(key: str, value: str) -> None:
    with session() as conn:
        conn.execute(
            "INSERT INTO settings(key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, value),
        )
