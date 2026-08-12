"""Pydantic schemas for check-in API."""
from __future__ import annotations

from typing import Optional
from pydantic import BaseModel, field_validator


class CheckInRequest(BaseModel):
    identifier: str
    identifier_type: Optional[str] = None  # 'phone' | 'email' | None (auto-detect)
    device_id: Optional[str] = None
    operator: Optional[str] = None

    @field_validator("identifier")
    @classmethod
    def identifier_not_empty(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("identifier must not be empty")
        return v


class AttendeePublic(BaseModel):
    id: int
    registration_id: Optional[str] = None
    name: str
    organization: Optional[str] = None
    designation: Optional[str] = None
    event_type: Optional[str] = None
    registration_status: Optional[str] = None
    id_card_number: Optional[str] = None
    tag_number: Optional[str] = None
    checked_in: bool = False
    checked_in_at: Optional[str] = None


class CheckInResponse(BaseModel):
    success: bool
    status: str  # VERIFIED | ALREADY_CHECKED_IN | NOT_REGISTERED
    message: Optional[str] = None
    attendee: Optional[AttendeePublic] = None


class AssignIDRequest(BaseModel):
    id_card_number: str


class AssignTagRequest(BaseModel):
    tag_number: str


class ResetCheckinRequest(BaseModel):
    reason: Optional[str] = None
    operator: Optional[str] = None
