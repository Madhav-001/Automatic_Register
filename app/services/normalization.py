"""Phone and email normalization utilities."""
from __future__ import annotations

import re
from typing import Optional

from app.config import get_settings


# ---------------------------------------------------------------------------
# Email normalization
# ---------------------------------------------------------------------------

def normalize_email(email: Optional[str]) -> Optional[str]:
    """Lowercase + strip whitespace. Returns None if blank."""
    if not email:
        return None
    result = email.strip().lower()
    return result if result else None


def mask_email(email: str) -> str:
    """Mask email for logging: j***@example.com"""
    parts = email.split("@")
    if len(parts) != 2:
        return "***"
    local, domain = parts
    if len(local) <= 1:
        return f"*@{domain}"
    return f"{local[0]}***@{domain}"


# ---------------------------------------------------------------------------
# Phone normalization
# ---------------------------------------------------------------------------

_STRIP_CHARS = re.compile(r"[\s\-\.\(\)\/]")
_LEADING_ZEROS = re.compile(r"^0+")


def normalize_phone(
    phone: Optional[str],
    country_code: Optional[str] = None,
) -> Optional[str]:
    """
    Normalize a phone number to E.164-like digits-only string.

    Strategy:
    1. Strip whitespace, dashes, parens, dots.
    2. Strip leading '+'.
    3. If starts with the country code, keep as-is (digits only).
    4. If starts with '0', replace leading '0' with country_code.
    5. If shorter than 10 digits, prepend country_code.

    Returns None if phone is blank or clearly invalid (< 5 digits).
    """
    if not phone:
        return None

    settings = get_settings()
    cc = (country_code or settings.default_country_code).lstrip("+")

    # Remove formatting characters
    cleaned = _STRIP_CHARS.sub("", phone)

    # Remove leading '+'
    if cleaned.startswith("+"):
        cleaned = cleaned[1:]

    # Remove non-digit characters left over
    cleaned = re.sub(r"\D", "", cleaned)

    if not cleaned:
        return None

    # Sanity: real phone numbers have at least 5 digits
    if len(cleaned) < 5:
        return None

    # Already starts with country code (e.g. 919876543210)
    if cleaned.startswith(cc):
        return cleaned

    # Starts with leading zero (e.g. 09876543210) → replace with CC
    if cleaned.startswith("0"):
        cleaned = cc + cleaned[1:]
        return cleaned

    # Short local number (10 digits for India, etc.) → prepend CC
    local_length = 10  # sensible default; doesn't need to be exact
    if len(cleaned) <= local_length:
        return cc + cleaned

    return cleaned


def mask_phone(phone: str) -> str:
    """Mask phone for logging: ******3210"""
    if len(phone) <= 4:
        return "****"
    return "*" * (len(phone) - 4) + phone[-4:]


# ---------------------------------------------------------------------------
# Identifier type detection
# ---------------------------------------------------------------------------

def detect_identifier_type(identifier: str) -> str:
    """Return 'email' if identifier looks like an email, else 'phone'."""
    return "email" if "@" in identifier else "phone"
