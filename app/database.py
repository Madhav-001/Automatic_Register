"""SQLite database setup with WAL mode, indexes, and connection helpers."""
from __future__ import annotations

import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Generator

from app.config import get_settings

# Per-thread connection cache
_local = threading.local()
# Lock to protect connection creation (not queries — WAL handles concurrency)
_conn_lock = threading.Lock()


def _apply_pragmas(conn: sqlite3.Connection) -> None:
    """Apply performance and safety PRAGMAs to a new connection."""
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA busy_timeout=10000")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.execute("PRAGMA cache_size=-64000")    # ~64 MB
    conn.execute("PRAGMA temp_store=MEMORY")
    conn.execute("PRAGMA mmap_size=268435456")  # 256 MB


def get_connection() -> sqlite3.Connection:
    """
    Return a per-thread SQLite connection.
    The connection uses isolation_level=None (manual transaction control).
    """
    settings = get_settings()
    db_path = str(settings.db_path)

    if getattr(_local, "conn", None) is None:
        with _conn_lock:
            # Double-check after acquiring lock
            if getattr(_local, "conn", None) is None:
                conn = sqlite3.connect(
                    db_path,
                    check_same_thread=False,
                    timeout=30,
                    isolation_level=None,   # autocommit; we manage transactions manually
                )
                conn.row_factory = sqlite3.Row
                _apply_pragmas(conn)
                _local.conn = conn

    return _local.conn


@contextmanager
def get_db() -> Generator[sqlite3.Connection, None, None]:
    """Context manager yielding the per-thread database connection."""
    conn = get_connection()
    try:
        yield conn
    except Exception:
        # Best-effort rollback if a transaction is open
        try:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
        except Exception:
            pass
        raise


SCHEMA_SQL = """
-- Attendees master table
CREATE TABLE IF NOT EXISTS attendees (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    registration_id     TEXT,
    name                TEXT NOT NULL,
    phone               TEXT,
    normalized_phone    TEXT,
    email               TEXT,
    normalized_email    TEXT,
    organization        TEXT,
    designation         TEXT,
    event_type          TEXT,
    registration_status TEXT DEFAULT 'CONFIRMED',
    id_card_number      TEXT UNIQUE,
    tag_number          TEXT UNIQUE,
    checked_in          INTEGER NOT NULL DEFAULT 0,
    checked_in_at       TEXT,
    notes               TEXT,
    extra_data          TEXT,
    created_at          TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now')),
    updated_at          TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now'))
);

CREATE INDEX IF NOT EXISTS idx_attendees_normalized_phone
    ON attendees(normalized_phone);

CREATE INDEX IF NOT EXISTS idx_attendees_normalized_email
    ON attendees(normalized_email);

CREATE INDEX IF NOT EXISTS idx_attendees_registration_id
    ON attendees(registration_id);

CREATE INDEX IF NOT EXISTS idx_attendees_id_card_number
    ON attendees(id_card_number);

CREATE INDEX IF NOT EXISTS idx_attendees_tag_number
    ON attendees(tag_number);

CREATE INDEX IF NOT EXISTS idx_attendees_checked_in
    ON attendees(checked_in);

-- Check-in audit log
CREATE TABLE IF NOT EXISTS checkins (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    attendee_id     INTEGER REFERENCES attendees(id),
    identifier_used TEXT,
    identifier_type TEXT,
    checked_in_at   TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now')),
    device_id       TEXT,
    operator        TEXT,
    result          TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_checkins_attendee_id
    ON checkins(attendee_id);

CREATE INDEX IF NOT EXISTS idx_checkins_checked_in_at
    ON checkins(checked_in_at);

-- Import history
CREATE TABLE IF NOT EXISTS imports (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    source          TEXT NOT NULL,
    imported_at     TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now')),
    records_read    INTEGER DEFAULT 0,
    records_created INTEGER DEFAULT 0,
    records_updated INTEGER DEFAULT 0,
    records_failed  INTEGER DEFAULT 0,
    status          TEXT NOT NULL DEFAULT 'PENDING',
    error_message   TEXT
);

-- Saved column mappings
CREATE TABLE IF NOT EXISTS column_mappings (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    sheet_id    TEXT NOT NULL,
    mapping     TEXT NOT NULL,
    created_at  TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now'))
);

-- Key-value config store
CREATE TABLE IF NOT EXISTS app_config (
    key         TEXT PRIMARY KEY,
    value       TEXT,
    updated_at  TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now'))
);
"""


def init_db() -> None:
    """Create all tables and indexes if they don't exist."""
    settings = get_settings()
    settings.db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = get_connection()
    conn.executescript(SCHEMA_SQL)


def get_db_stats() -> dict:
    conn = get_connection()
    row = conn.execute(
        "SELECT COUNT(*) as total, SUM(checked_in) as checked_in FROM attendees"
    ).fetchone()
    last_import = conn.execute(
        "SELECT imported_at FROM imports WHERE status='SUCCESS' ORDER BY imported_at DESC LIMIT 1"
    ).fetchone()
    return {
        "total_attendees": row["total"] or 0,
        "checked_in": row["checked_in"] or 0,
        "last_sync": last_import["imported_at"] if last_import else None,
    }
