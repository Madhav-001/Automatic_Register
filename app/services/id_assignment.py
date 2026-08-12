"""ID card and tag assignment service."""
from __future__ import annotations

import logging
import sqlite3
from typing import Optional

from app.config import get_settings
from app.database import get_connection

logger = logging.getLogger(__name__)


def _next_sequential(conn: sqlite3.Connection, column: str, prefix: str) -> str:
    """Find the next available sequential number for a given prefix."""
    rows = conn.execute(
        f"SELECT {column} FROM attendees WHERE {column} LIKE ? AND {column} IS NOT NULL",
        (f"{prefix}%",),
    ).fetchall()

    max_num = 0
    for row in rows:
        val = row[0]
        suffix = val[len(prefix):]
        try:
            num = int(suffix)
            if num > max_num:
                max_num = num
        except ValueError:
            pass

    return f"{prefix}{max_num + 1:04d}"


def assign_id_card(attendee_id: int, id_card_number: Optional[str] = None) -> dict:
    """
    Assign an ID card number to an attendee.
    If id_card_number is None or empty, auto-assign a sequential one.
    Raises ValueError on conflict or not-found.
    """
    settings = get_settings()
    conn = get_connection()

    attendee = conn.execute(
        "SELECT id, name FROM attendees WHERE id = ?", (attendee_id,)
    ).fetchone()
    if not attendee:
        raise ValueError(f"Attendee {attendee_id} not found")

    conn.execute("BEGIN IMMEDIATE")
    try:
        if not id_card_number:
            id_card_number = _next_sequential(conn, "id_card_number", settings.id_card_prefix)

        conflict = conn.execute(
            "SELECT id FROM attendees WHERE id_card_number = ? AND id != ?",
            (id_card_number, attendee_id),
        ).fetchone()
        if conflict:
            raise ValueError(f"ID card {id_card_number} is already assigned to another attendee")

        conn.execute(
            """UPDATE attendees
               SET id_card_number = ?,
                   updated_at = strftime('%Y-%m-%dT%H:%M:%SZ','now')
               WHERE id = ?""",
            (id_card_number, attendee_id),
        )
        conn.execute("COMMIT")
    except Exception:
        try:
            conn.execute("ROLLBACK")
        except Exception:
            pass
        raise

    updated = conn.execute("SELECT * FROM attendees WHERE id = ?", (attendee_id,)).fetchone()
    logger.info("ID card assigned attendee_id=%d card=%s", attendee_id, id_card_number)
    return dict(updated)


def assign_tag(attendee_id: int, tag_number: Optional[str] = None) -> dict:
    """
    Assign a tag number to an attendee.
    If tag_number is None or empty, auto-assign a sequential one.
    """
    settings = get_settings()
    conn = get_connection()

    attendee = conn.execute(
        "SELECT id, name FROM attendees WHERE id = ?", (attendee_id,)
    ).fetchone()
    if not attendee:
        raise ValueError(f"Attendee {attendee_id} not found")

    conn.execute("BEGIN IMMEDIATE")
    try:
        if not tag_number:
            tag_number = _next_sequential(conn, "tag_number", settings.tag_prefix)

        conflict = conn.execute(
            "SELECT id FROM attendees WHERE tag_number = ? AND id != ?",
            (tag_number, attendee_id),
        ).fetchone()
        if conflict:
            raise ValueError(f"Tag {tag_number} is already assigned to another attendee")

        conn.execute(
            """UPDATE attendees
               SET tag_number = ?,
                   updated_at = strftime('%Y-%m-%dT%H:%M:%SZ','now')
               WHERE id = ?""",
            (tag_number, attendee_id),
        )
        conn.execute("COMMIT")
    except Exception:
        try:
            conn.execute("ROLLBACK")
        except Exception:
            pass
        raise

    updated = conn.execute("SELECT * FROM attendees WHERE id = ?", (attendee_id,)).fetchone()
    logger.info("Tag assigned attendee_id=%d tag=%s", attendee_id, tag_number)
    return dict(updated)
