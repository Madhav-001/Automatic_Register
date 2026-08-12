"""Admin API endpoints — export, backup, sync trigger."""
from __future__ import annotations

import csv
import io
import json
import os
import sqlite3
import shutil
from datetime import datetime
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse

from app.api.auth import require_admin
from app.config import get_settings
from app.database import get_db, get_connection

router = APIRouter(prefix="/api/admin", tags=["admin"])


# ---------------------------------------------------------------------------
# Export
# ---------------------------------------------------------------------------

def _rows_to_csv(rows: list, fieldnames: list) -> str:
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=fieldnames, extrasaction="ignore")
    writer.writeheader()
    writer.writerows(rows)
    return buf.getvalue()


@router.get("/export/attendees", dependencies=[Depends(require_admin)])
def export_attendees(format: str = Query("csv", pattern="^(csv|json)$")):
    with get_db() as conn:
        rows = conn.execute("SELECT * FROM attendees ORDER BY id").fetchall()
    data = [dict(r) for r in rows]

    if format == "json":
        return data

    fields = [
        "id", "registration_id", "name", "phone", "email",
        "organization", "designation", "event_type", "registration_status",
        "id_card_number", "tag_number", "checked_in", "checked_in_at",
        "created_at", "updated_at",
    ]
    content = _rows_to_csv(data, fields)
    return StreamingResponse(
        io.BytesIO(content.encode()),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=attendees.csv"},
    )


@router.get("/export/checkins", dependencies=[Depends(require_admin)])
def export_checkins(format: str = Query("csv", pattern="^(csv|json)$")):
    with get_db() as conn:
        rows = conn.execute(
            """SELECT c.*, a.name, a.registration_id, a.id_card_number
               FROM checkins c
               LEFT JOIN attendees a ON a.id = c.attendee_id
               ORDER BY c.id"""
        ).fetchall()
    data = [dict(r) for r in rows]

    if format == "json":
        return data

    fields = [
        "id", "attendee_id", "name", "registration_id", "id_card_number",
        "identifier_type", "checked_in_at", "device_id", "operator", "result",
    ]
    content = _rows_to_csv(data, fields)
    return StreamingResponse(
        io.BytesIO(content.encode()),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=checkins.csv"},
    )


@router.get("/export/id-assignments", dependencies=[Depends(require_admin)])
def export_id_assignments(format: str = Query("csv", pattern="^(csv|json)$")):
    with get_db() as conn:
        rows = conn.execute(
            """SELECT id, registration_id, name, organization,
                      id_card_number, tag_number, checked_in, checked_in_at
               FROM attendees
               WHERE id_card_number IS NOT NULL OR tag_number IS NOT NULL
               ORDER BY id"""
        ).fetchall()
    data = [dict(r) for r in rows]

    if format == "json":
        return data

    fields = [
        "id", "registration_id", "name", "organization",
        "id_card_number", "tag_number", "checked_in", "checked_in_at",
    ]
    content = _rows_to_csv(data, fields)
    return StreamingResponse(
        io.BytesIO(content.encode()),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=id_assignments.csv"},
    )


# ---------------------------------------------------------------------------
# Backup
# ---------------------------------------------------------------------------

@router.post("/backup", dependencies=[Depends(require_admin)])
def create_backup():
    settings = get_settings()
    backup_dir = Path("backups")
    backup_dir.mkdir(exist_ok=True)
    ts = datetime.now().strftime("%Y-%m-%d-%H%M%S")
    dest = backup_dir / f"event-{ts}.db"

    # Safe backup using SQLite backup API
    src_conn = get_connection()
    dest_conn = sqlite3.connect(str(dest))
    try:
        src_conn.backup(dest_conn)
    finally:
        dest_conn.close()

    return {
        "success": True,
        "backup_file": str(dest),
        "size_bytes": dest.stat().st_size,
    }


@router.get("/backups", dependencies=[Depends(require_admin)])
def list_backups():
    backup_dir = Path("backups")
    if not backup_dir.exists():
        return []
    files = sorted(backup_dir.glob("*.db"), reverse=True)
    return [
        {"filename": f.name, "size_bytes": f.stat().st_size, "created": f.stat().st_mtime}
        for f in files
    ]


# ---------------------------------------------------------------------------
# Manual sync trigger
# ---------------------------------------------------------------------------

def _background_sync():
    """Run a background sync using the last saved config."""
    from app.services.importer import run_import
    with get_db() as conn:
        row = conn.execute(
            """SELECT source FROM imports WHERE status='SUCCESS'
               ORDER BY imported_at DESC LIMIT 1"""
        ).fetchone()
    if not row:
        return
    # Column mapping from last saved mapping
    sheet_id_match = None
    from app.services.google_sheets import extract_sheet_id
    sheet_id_match = extract_sheet_id(row["source"])
    if not sheet_id_match:
        return
    with get_db() as conn:
        mapping_row = conn.execute(
            "SELECT mapping FROM column_mappings WHERE sheet_id=? ORDER BY id DESC LIMIT 1",
            (sheet_id_match,),
        ).fetchone()
    if not mapping_row:
        return
    import json as _json
    mapping = _json.loads(mapping_row["mapping"])
    run_import(row["source"], "csv", mapping)


@router.post("/sync", dependencies=[Depends(require_admin)])
def trigger_sync(background_tasks: BackgroundTasks):
    background_tasks.add_task(_background_sync)
    return {"success": True, "message": "Sync started in background"}


# ---------------------------------------------------------------------------
# Database reset (DANGER)
# ---------------------------------------------------------------------------

@router.post("/reset-checkins", dependencies=[Depends(require_admin)])
def reset_all_checkins():
    """Reset ALL check-ins. Use only for testing. Logs the action."""
    with get_db() as conn:
        conn.execute(
            "UPDATE attendees SET checked_in=0, checked_in_at=NULL, updated_at=strftime('%Y-%m-%dT%H:%M:%SZ','now')"
        )
        conn.execute(
            "INSERT INTO checkins (attendee_id, identifier_used, identifier_type, result) VALUES (NULL, 'ADMIN_RESET_ALL', 'admin', 'OVERRIDE')"
        )
        conn.commit()
    return {"success": True, "message": "All check-ins reset"}
