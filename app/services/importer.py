"""Google Sheet → SQLite import logic with column mapping and idempotency."""
from __future__ import annotations

import json
import logging
import re
from typing import Any, Dict, List, Optional, Tuple

from app.database import get_db
from app.services.normalization import normalize_email, normalize_phone
from app.services.google_sheets import fetch_sheet_data

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Column mapping suggestions
# ---------------------------------------------------------------------------

# Map internal field names to common header aliases
_FIELD_ALIASES: Dict[str, List[str]] = {
    "name": ["name", "full name", "fullname", "attendee name", "attendee", "participant"],
    "phone": [
        "phone", "mobile", "mobile number", "phone number", "contact",
        "cell", "telephone", "tel", "contact number", "mob", "ph",
    ],
    "email": ["email", "email id", "email address", "e-mail", "mail"],
    "registration_id": [
        "registration id", "reg id", "ticket id", "ticket number",
        "booking id", "booking number", "ref", "reference", "id",
    ],
    "organization": [
        "organization", "organisation", "company", "employer",
        "institute", "institution", "school", "college", "university",
    ],
    "designation": [
        "designation", "role", "title", "job title", "position",
        "occupation", "department",
    ],
    "event_type": [
        "event type", "category", "ticket type", "pass type", "session",
        "track", "event category",
    ],
    "registration_status": [
        "status", "registration status", "payment status", "confirmed",
    ],
    "id_card_number": ["id card", "id card number", "badge", "badge number"],
    "tag_number": ["tag", "tag number", "lanyard", "wristband"],
}


def suggest_column_mapping(headers: List[str]) -> Dict[str, str]:
    """
    Given sheet headers, suggest a mapping from internal field → sheet column.
    Returns {internal_field: sheet_column}.
    """
    lower_headers = {h.lower().strip(): h for h in headers}
    mapping: Dict[str, str] = {}

    for field, aliases in _FIELD_ALIASES.items():
        for alias in aliases:
            if alias in lower_headers:
                mapping[field] = lower_headers[alias]
                break

    return mapping


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------

def validate_rows(
    rows: List[Dict[str, Any]],
    mapping: Dict[str, str],
) -> List[Dict[str, Any]]:
    """
    Validate rows before import.
    Returns a list of warning dicts: {field, message, count}.
    """
    warnings = []
    name_col = mapping.get("name")
    phone_col = mapping.get("phone")
    email_col = mapping.get("email")
    reg_col = mapping.get("registration_id")

    no_name = sum(1 for r in rows if not r.get(name_col, "").strip()) if name_col else 0
    no_email = sum(1 for r in rows if not r.get(email_col, "").strip()) if email_col else 0

    # Duplicate detection
    seen_phones: Dict[str, int] = {}
    seen_emails: Dict[str, int] = {}
    seen_regs: Dict[str, int] = {}

    for r in rows:
        if phone_col:
            ph = normalize_phone(r.get(phone_col, "")) or ""
            if ph:
                seen_phones[ph] = seen_phones.get(ph, 0) + 1
        if email_col:
            em = normalize_email(r.get(email_col, "")) or ""
            if em:
                seen_emails[em] = seen_emails.get(em, 0) + 1
        if reg_col:
            rid = (r.get(reg_col, "") or "").strip()
            if rid:
                seen_regs[rid] = seen_regs.get(rid, 0) + 1

    dup_phones = sum(1 for c in seen_phones.values() if c > 1)
    dup_emails = sum(1 for c in seen_emails.values() if c > 1)
    dup_regs = sum(1 for c in seen_regs.values() if c > 1)

    if no_name > 0:
        warnings.append({"field": "name", "message": "rows have no name", "count": no_name})
    if no_email > 0:
        warnings.append({"field": "email", "message": "rows have no email", "count": no_email})
    if dup_phones > 0:
        warnings.append({"field": "phone", "message": "duplicate phone numbers in sheet", "count": dup_phones})
    if dup_emails > 0:
        warnings.append({"field": "email", "message": "duplicate email addresses in sheet", "count": dup_emails})
    if dup_regs > 0:
        warnings.append({"field": "registration_id", "message": "duplicate registration IDs in sheet", "count": dup_regs})

    return warnings


# ---------------------------------------------------------------------------
# Row → attendee dict
# ---------------------------------------------------------------------------

def _map_row(row: Dict[str, Any], mapping: Dict[str, str]) -> Dict[str, Any]:
    """Convert a sheet row to an attendee dict using the column mapping."""
    def get(field: str) -> Optional[str]:
        col = mapping.get(field)
        if not col:
            return None
        val = row.get(col, "")
        return val.strip() if val else None

    # Collect unmapped columns into extra_data
    mapped_cols = set(mapping.values())
    extra = {k: v for k, v in row.items() if k not in mapped_cols and v}

    phone = get("phone")
    email = get("email")

    return {
        "registration_id": get("registration_id"),
        "name": get("name") or "Unknown",
        "phone": phone,
        "normalized_phone": normalize_phone(phone),
        "email": email,
        "normalized_email": normalize_email(email),
        "organization": get("organization"),
        "designation": get("designation"),
        "event_type": get("event_type"),
        "registration_status": get("registration_status") or "CONFIRMED",
        "id_card_number": get("id_card_number"),
        "tag_number": get("tag_number"),
        "extra_data": json.dumps(extra) if extra else None,
    }


# ---------------------------------------------------------------------------
# Import engine
# ---------------------------------------------------------------------------

def _upsert_attendee(conn, data: Dict[str, Any]) -> str:
    """
    Insert or update an attendee.
    Uniqueness priority: registration_id → email → normalized_phone.
    Returns 'created' | 'updated' | 'skipped'.
    """
    existing = None

    if data.get("registration_id"):
        existing = conn.execute(
            "SELECT id FROM attendees WHERE registration_id = ? LIMIT 1",
            (data["registration_id"],),
        ).fetchone()

    if not existing and data.get("normalized_email"):
        existing = conn.execute(
            "SELECT id FROM attendees WHERE normalized_email = ? LIMIT 1",
            (data["normalized_email"],),
        ).fetchone()

    if not existing and data.get("normalized_phone"):
        existing = conn.execute(
            "SELECT id FROM attendees WHERE normalized_phone = ? LIMIT 1",
            (data["normalized_phone"],),
        ).fetchone()

    if existing:
        conn.execute(
            """UPDATE attendees SET
               registration_id = COALESCE(?, registration_id),
               name = COALESCE(NULLIF(?, ''), name),
               phone = COALESCE(?, phone),
               normalized_phone = COALESCE(?, normalized_phone),
               email = COALESCE(?, email),
               normalized_email = COALESCE(?, normalized_email),
               organization = COALESCE(?, organization),
               designation = COALESCE(?, designation),
               event_type = COALESCE(?, event_type),
               registration_status = COALESCE(?, registration_status),
               id_card_number = COALESCE(?, id_card_number),
               tag_number = COALESCE(?, tag_number),
               extra_data = COALESCE(?, extra_data),
               updated_at = strftime('%Y-%m-%dT%H:%M:%SZ','now')
             WHERE id = ?""",
            (
                data["registration_id"], data["name"],
                data["phone"], data["normalized_phone"],
                data["email"], data["normalized_email"],
                data["organization"], data["designation"],
                data["event_type"], data["registration_status"],
                data["id_card_number"], data["tag_number"],
                data["extra_data"],
                existing["id"],
            ),
        )
        return "updated"
    else:
        conn.execute(
            """INSERT INTO attendees
               (registration_id, name, phone, normalized_phone,
                email, normalized_email, organization, designation,
                event_type, registration_status, id_card_number, tag_number, extra_data)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                data["registration_id"], data["name"],
                data["phone"], data["normalized_phone"],
                data["email"], data["normalized_email"],
                data["organization"], data["designation"],
                data["event_type"], data["registration_status"],
                data["id_card_number"], data["tag_number"],
                data["extra_data"],
            ),
        )
        return "created"


def run_import(
    source_url: str,
    import_method: str,
    column_mapping: Dict[str, str],
    sheet_name: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Full import pipeline.
    Returns import summary dict.
    """
    logger.info("Starting import from %s method=%s", source_url, import_method)

    # Record import start
    with get_db() as conn:
        cur = conn.execute(
            "INSERT INTO imports (source, status) VALUES (?, 'PENDING')",
            (source_url,),
        )
        import_id = cur.lastrowid
        conn.commit()

    try:
        headers, rows = fetch_sheet_data(source_url, import_method, sheet_name)
    except RuntimeError as exc:
        with get_db() as conn:
            conn.execute(
                "UPDATE imports SET status='FAILED', error_message=? WHERE id=?",
                (str(exc), import_id),
            )
            conn.commit()
        return {
            "import_id": import_id,
            "records_read": 0,
            "records_created": 0,
            "records_updated": 0,
            "records_failed": 0,
            "status": "FAILED",
            "error_message": str(exc),
            "warnings": [],
        }

    records_read = len(rows)
    created = updated = failed = 0

    with get_db() as conn:
        conn.execute("BEGIN")
        for row in rows:
            try:
                data = _map_row(row, column_mapping)
                if not data["name"] or data["name"] == "Unknown":
                    if not data["normalized_phone"] and not data["normalized_email"]:
                        failed += 1
                        continue
                result = _upsert_attendee(conn, data)
                if result == "created":
                    created += 1
                else:
                    updated += 1
            except Exception as exc:
                logger.warning("Import row error: %s", exc)
                failed += 1
        conn.execute("COMMIT")

    with get_db() as conn:
        conn.execute(
            """UPDATE imports SET
               status='SUCCESS',
               records_read=?,
               records_created=?,
               records_updated=?,
               records_failed=?
             WHERE id=?""",
            (records_read, created, updated, failed, import_id),
        )
        conn.commit()

    logger.info(
        "Import complete id=%d read=%d created=%d updated=%d failed=%d",
        import_id, records_read, created, updated, failed,
    )
    return {
        "import_id": import_id,
        "records_read": records_read,
        "records_created": created,
        "records_updated": updated,
        "records_failed": failed,
        "status": "SUCCESS",
        "error_message": None,
        "warnings": [],
    }


def preview_import(
    source_url: str,
    import_method: str,
    sheet_name: Optional[str] = None,
    max_rows: int = 10,
) -> Dict[str, Any]:
    """Fetch sheet headers + first N rows for preview."""
    headers, rows = fetch_sheet_data(source_url, import_method, sheet_name)
    suggested = suggest_column_mapping(headers)
    return {
        "headers": headers,
        "rows": rows[:max_rows],
        "total_rows": len(rows),
        "suggested_mapping": suggested,
    }
