"""Stats and health API endpoints."""
from __future__ import annotations

from fastapi import APIRouter, Depends

from app.api.auth import require_admin
from app.config import get_settings
from app.database import get_db, get_db_stats

router = APIRouter(prefix="/api", tags=["stats"])


@router.get("/health")
def health():
    settings = get_settings()
    try:
        stats = get_db_stats()
        db_status = "ok"
    except Exception:
        db_status = "error"
        stats = {"total_attendees": 0, "checked_in": 0, "last_sync": None}

    return {
        "status": "ok",
        "database": db_status,
        "attendees": stats["total_attendees"],
        "checked_in": stats["checked_in"],
        "last_sync": stats["last_sync"],
    }


@router.get("/stats", dependencies=[Depends(require_admin)])
def detailed_stats():
    with get_db() as conn:
        total = conn.execute("SELECT COUNT(*) FROM attendees").fetchone()[0]
        checked_in = conn.execute(
            "SELECT COUNT(*) FROM attendees WHERE checked_in=1"
        ).fetchone()[0]
        remaining = total - checked_in

        # Check-in rate: checkins in last 60 minutes
        rate = conn.execute(
            """SELECT COUNT(*) FROM checkins
               WHERE result='SUCCESS'
               AND checked_in_at >= datetime('now','-1 hour')"""
        ).fetchone()[0]

        # Last 10 check-ins
        recent = conn.execute(
            """SELECT c.id, c.checked_in_at, c.result, c.identifier_type,
                      a.name, a.id_card_number, a.tag_number
               FROM checkins c
               LEFT JOIN attendees a ON a.id = c.attendee_id
               WHERE c.result IN ('SUCCESS','ALREADY_CHECKED_IN')
               ORDER BY c.checked_in_at DESC LIMIT 10"""
        ).fetchall()

        # Failed lookups last hour
        failed = conn.execute(
            """SELECT COUNT(*) FROM checkins
               WHERE result='NOT_REGISTERED'
               AND checked_in_at >= datetime('now','-1 hour')"""
        ).fetchone()[0]

        # Import status
        last_import = conn.execute(
            "SELECT * FROM imports ORDER BY imported_at DESC LIMIT 1"
        ).fetchone()

        # Duplicate check-in attempts
        duplicates = conn.execute(
            """SELECT COUNT(*) FROM checkins WHERE result='ALREADY_CHECKED_IN'"""
        ).fetchone()[0]

    return {
        "total_registered": total,
        "checked_in": checked_in,
        "remaining": remaining,
        "checkin_rate_per_hour": rate,
        "failed_lookups_last_hour": failed,
        "duplicate_checkin_attempts": duplicates,
        "last_10_checkins": [dict(r) for r in recent],
        "last_import": dict(last_import) if last_import else None,
    }
