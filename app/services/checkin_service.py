"""Core check-in business logic."""
from __future__ import annotations

import logging
import sqlite3
from typing import Optional

from app.database import get_connection, get_db
from app.services.normalization import (
    detect_identifier_type,
    mask_email,
    mask_phone,
    normalize_email,
    normalize_phone,
)

logger = logging.getLogger(__name__)


def _row_to_dict(row: sqlite3.Row) -> dict:
    return dict(row)


def lookup_attendee(identifier: str, identifier_type: Optional[str] = None) -> Optional[dict]:
    """
    Look up an attendee by phone or email.
    Uses indexed exact lookup — target < 5 ms on SQLite.
    """
    itype = identifier_type or detect_identifier_type(identifier)
    conn = get_connection()

    if itype == "email":
        norm = normalize_email(identifier)
        if not norm:
            return None
        row = conn.execute(
            "SELECT * FROM attendees WHERE normalized_email = ? LIMIT 1",
            (norm,),
        ).fetchone()
    else:
        norm = normalize_phone(identifier)
        if not norm:
            return None
        row = conn.execute(
            "SELECT * FROM attendees WHERE normalized_phone = ? LIMIT 1",
            (norm,),
        ).fetchone()

    return _row_to_dict(row) if row else None


def process_checkin(
    identifier: str,
    identifier_type: Optional[str] = None,
    device_id: Optional[str] = None,
    operator: Optional[str] = None,
) -> dict:
    """
    Perform a check-in lookup + record.
    Returns dict with: success, status, attendee, message.
    """
    itype = identifier_type or detect_identifier_type(identifier)
    attendee = lookup_attendee(identifier, itype)

    if itype == "email":
        masked = mask_email(normalize_email(identifier) or identifier)
    else:
        masked = mask_phone(normalize_phone(identifier) or identifier)

    if attendee is None:
        _record_checkin_audit(
            attendee_id=None,
            identifier_used=masked,
            identifier_type=itype,
            device_id=device_id,
            operator=operator,
            result="NOT_REGISTERED",
        )
        logger.info("Check-in NOT_REGISTERED identifier_type=%s masked=%s", itype, masked)
        return {
            "success": False,
            "status": "NOT_REGISTERED",
            "message": "Attendee not found. Please register.",
            "attendee": None,
        }

    if attendee["checked_in"]:
        _record_checkin_audit(
            attendee_id=attendee["id"],
            identifier_used=masked,
            identifier_type=itype,
            device_id=device_id,
            operator=operator,
            result="ALREADY_CHECKED_IN",
        )
        logger.info("Check-in ALREADY_CHECKED_IN attendee_id=%d", attendee["id"])
        return {
            "success": True,
            "status": "ALREADY_CHECKED_IN",
            "message": f"Already checked in at {attendee['checked_in_at']}",
            "attendee": attendee,
        }

    # First check-in — BEGIN IMMEDIATE to handle concurrent requests safely
    conn = get_connection()
    conn.execute("BEGIN IMMEDIATE")
    try:
        # Re-read inside the transaction to catch a concurrent check-in
        row = conn.execute(
            "SELECT checked_in, checked_in_at FROM attendees WHERE id = ?",
            (attendee["id"],),
        ).fetchone()

        if row and row["checked_in"]:
            conn.execute("ROLLBACK")
            _record_checkin_audit(
                attendee_id=attendee["id"],
                identifier_used=masked,
                identifier_type=itype,
                device_id=device_id,
                operator=operator,
                result="ALREADY_CHECKED_IN",
            )
            attendee["checked_in"] = 1
            attendee["checked_in_at"] = row["checked_in_at"]
            return {
                "success": True,
                "status": "ALREADY_CHECKED_IN",
                "message": f"Already checked in at {row['checked_in_at']}",
                "attendee": attendee,
            }

        conn.execute(
            """UPDATE attendees
               SET checked_in = 1,
                   checked_in_at = strftime('%Y-%m-%dT%H:%M:%SZ','now'),
                   updated_at = strftime('%Y-%m-%dT%H:%M:%SZ','now')
               WHERE id = ?""",
            (attendee["id"],),
        )
        conn.execute("COMMIT")
    except Exception:
        try:
            conn.execute("ROLLBACK")
        except Exception:
            pass
        raise

    # Re-fetch updated row
    updated = conn.execute(
        "SELECT * FROM attendees WHERE id = ?", (attendee["id"],)
    ).fetchone()
    if updated:
        attendee = _row_to_dict(updated)

    _record_checkin_audit(
        attendee_id=attendee["id"],
        identifier_used=masked,
        identifier_type=itype,
        device_id=device_id,
        operator=operator,
        result="SUCCESS",
    )
    logger.info("Check-in SUCCESS attendee_id=%d", attendee["id"])
    return {
        "success": True,
        "status": "VERIFIED",
        "message": "Check-in successful.",
        "attendee": attendee,
    }


def reset_checkin(attendee_id: int, operator: Optional[str] = None, reason: Optional[str] = None) -> bool:
    """Admin override: reset check-in status and log the override."""
    conn = get_connection()
    result = conn.execute(
        "SELECT id FROM attendees WHERE id = ?", (attendee_id,)
    ).fetchone()
    if not result:
        return False

    conn.execute(
        """UPDATE attendees
           SET checked_in = 0,
               checked_in_at = NULL,
               updated_at = strftime('%Y-%m-%dT%H:%M:%SZ','now')
           WHERE id = ?""",
        (attendee_id,),
    )
    conn.execute(
        """INSERT INTO checkins
           (attendee_id, identifier_used, identifier_type, device_id, operator, result)
           VALUES (?, ?, 'admin', ?, ?, 'OVERRIDE')""",
        (attendee_id, reason or "manual reset", None, operator),
    )
    conn.commit()
    logger.warning("Check-in OVERRIDE attendee_id=%d operator=%s", attendee_id, operator)
    return True


def _record_checkin_audit(
    attendee_id: Optional[int],
    identifier_used: str,
    identifier_type: str,
    device_id: Optional[str],
    operator: Optional[str],
    result: str,
) -> None:
    conn = get_connection()
    conn.execute(
        """INSERT INTO checkins
           (attendee_id, identifier_used, identifier_type, device_id, operator, result)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (attendee_id, identifier_used, identifier_type, device_id, operator, result),
    )
    conn.commit()
