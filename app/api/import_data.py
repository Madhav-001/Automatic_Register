"""Import API endpoints."""
from __future__ import annotations

from typing import Dict

from fastapi import APIRouter, Depends, HTTPException

from app.api.auth import require_admin
from app.database import get_db
from app.schemas.imports import ImportRequest, PreviewRequest, PreviewResponse, ImportResult
from app.services.importer import run_import, preview_import, validate_rows, suggest_column_mapping

router = APIRouter(prefix="/api", tags=["import"])


@router.post("/import/preview", response_model=PreviewResponse, dependencies=[Depends(require_admin)])
def import_preview(req: PreviewRequest):
    try:
        result = preview_import(
            source_url=req.source_url,
            import_method=req.import_method,
            sheet_name=req.sheet_name,
            max_rows=req.max_rows,
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return result


@router.post("/import", response_model=ImportResult, dependencies=[Depends(require_admin)])
def do_import(req: ImportRequest):
    if not req.column_mapping:
        raise HTTPException(
            status_code=400,
            detail="column_mapping is required. Use /api/import/preview to get the suggested mapping first.",
        )

    result = run_import(
        source_url=req.source_url,
        import_method=req.import_method,
        column_mapping=req.column_mapping,
        sheet_name=req.sheet_name,
    )
    if result["status"] == "FAILED":
        raise HTTPException(status_code=400, detail=result.get("error_message", "Import failed"))
    return result


@router.get("/imports", dependencies=[Depends(require_admin)])
def list_imports():
    with get_db() as conn:
        rows = conn.execute(
            "SELECT * FROM imports ORDER BY imported_at DESC LIMIT 50"
        ).fetchall()
    return [dict(r) for r in rows]
