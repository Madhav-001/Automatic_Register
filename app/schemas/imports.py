"""Pydantic schemas for import API."""
from __future__ import annotations

from typing import Any, Dict, List, Optional
from pydantic import BaseModel


class ImportRequest(BaseModel):
    source_url: str
    import_method: str = "csv"   # csv | api
    sheet_name: Optional[str] = None
    column_mapping: Optional[Dict[str, str]] = None


class PreviewRequest(BaseModel):
    source_url: str
    import_method: str = "csv"
    sheet_name: Optional[str] = None
    max_rows: int = 10


class PreviewResponse(BaseModel):
    headers: List[str]
    rows: List[Dict[str, Any]]
    total_rows: int
    suggested_mapping: Dict[str, str]


class ValidationWarning(BaseModel):
    field: str
    message: str
    count: int


class ImportResult(BaseModel):
    import_id: int
    records_read: int
    records_created: int
    records_updated: int
    records_failed: int
    status: str
    error_message: Optional[str] = None
    warnings: List[ValidationWarning] = []
