"""Check-in API endpoints."""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, HTTPException, Query

from app.database import get_db
from app.schemas.checkin import (
    AssignIDRequest,
    AssignTagRequest,
    AttendeePublic,
    CheckInRequest,
    CheckInResponse,
    ResetCheckinRequest,
)
from app.services.checkin_service import process_checkin, reset_checkin
from app.services.id_assignment import assign_id_card, assign_tag

router = APIRouter(prefix="/api", tags=["checkin"])


@router.post("/checkin", response_model=CheckInResponse)
def checkin(req: CheckInRequest):
    result = process_checkin(
        identifier=req.identifier,
        identifier_type=req.identifier_type,
        device_id=req.device_id,
        operator=req.operator,
    )
    attendee_data = result.get("attendee")
    attendee_pub = None
    if attendee_data:
        attendee_pub = AttendeePublic(
            id=attendee_data["id"],
            registration_id=attendee_data.get("registration_id"),
            name=attendee_data["name"],
            organization=attendee_data.get("organization"),
            designation=attendee_data.get("designation"),
            event_type=attendee_data.get("event_type"),
            registration_status=attendee_data.get("registration_status"),
            id_card_number=attendee_data.get("id_card_number"),
            tag_number=attendee_data.get("tag_number"),
            checked_in=bool(attendee_data.get("checked_in", 0)),
            checked_in_at=attendee_data.get("checked_in_at"),
        )

    return CheckInResponse(
        success=result["success"],
        status=result["status"],
        message=result.get("message"),
        attendee=attendee_pub,
    )


@router.get("/attendees/{attendee_id}")
def get_attendee(attendee_id: int):
    with get_db() as conn:
        row = conn.execute(
            "SELECT * FROM attendees WHERE id = ?", (attendee_id,)
        ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Attendee not found")
    return dict(row)


@router.get("/attendees")
def list_attendees(
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=500),
    search: Optional[str] = Query(None),
    checked_in: Optional[bool] = Query(None),
):
    offset = (page - 1) * page_size
    conditions = []
    params: list = []

    if search:
        conditions.append(
            "(name LIKE ? OR registration_id LIKE ? OR id_card_number LIKE ? OR tag_number LIKE ?)"
        )
        like = f"%{search}%"
        params.extend([like, like, like, like])

    if checked_in is not None:
        conditions.append("checked_in = ?")
        params.append(1 if checked_in else 0)

    where = ("WHERE " + " AND ".join(conditions)) if conditions else ""

    with get_db() as conn:
        total = conn.execute(
            f"SELECT COUNT(*) FROM attendees {where}", params
        ).fetchone()[0]
        rows = conn.execute(
            f"SELECT * FROM attendees {where} ORDER BY id LIMIT ? OFFSET ?",
            params + [page_size, offset],
        ).fetchall()

    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "attendees": [dict(r) for r in rows],
    }


@router.post("/attendees/{attendee_id}/assign-id")
def assign_id(attendee_id: int, req: AssignIDRequest):
    try:
        updated = assign_id_card(attendee_id, req.id_card_number)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    return {"success": True, "attendee": updated}


@router.post("/attendees/{attendee_id}/assign-tag")
def assign_tag_endpoint(attendee_id: int, req: AssignTagRequest):
    try:
        updated = assign_tag(attendee_id, req.tag_number)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    return {"success": True, "attendee": updated}


@router.post("/checkin/{attendee_id}/reset")
def reset_checkin_endpoint(attendee_id: int, req: ResetCheckinRequest):
    ok = reset_checkin(attendee_id, operator=req.operator, reason=req.reason)
    if not ok:
        raise HTTPException(status_code=404, detail="Attendee not found")
    return {"success": True, "message": "Check-in reset successfully"}
