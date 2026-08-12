"""Google Sheets integration — CSV export and Sheets API methods."""
from __future__ import annotations

import csv
import io
import logging
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import parse_qs, urlparse

import httpx

from app.config import get_settings

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# URL helpers
# ---------------------------------------------------------------------------

_SHEET_ID_RE = re.compile(r"/spreadsheets/d/([a-zA-Z0-9_-]+)")


def extract_sheet_id(url: str) -> Optional[str]:
    """Extract the spreadsheet ID from a Google Sheets URL."""
    m = _SHEET_ID_RE.search(url)
    return m.group(1) if m else None


def extract_gid(url: str) -> Optional[str]:
    """Extract the gid (sheet tab ID) from a Google Sheets URL, if present."""
    parsed = urlparse(url)
    # gid may appear in the query string (?gid=123456) or the fragment (#gid=123456)
    for part in (parsed.query, parsed.fragment):
        qs = parse_qs(part)
        if "gid" in qs:
            return qs["gid"][0]
    return None


def _gviz_csv_url(sheet_id: str, sheet_name: Optional[str] = None, gid: Optional[str] = None) -> str:
    """
    Build the /gviz/tq CSV URL.

    This endpoint works for:
      - Sheets shared as "Anyone with the link can view"
      - Publicly published sheets

    It does NOT require authentication cookies.
    """
    base = f"https://docs.google.com/spreadsheets/d/{sheet_id}/gviz/tq?tqx=out:csv"
    if sheet_name:
        # sheet= takes the tab name (more reliable than gid for named tabs)
        import urllib.parse
        base += f"&sheet={urllib.parse.quote(sheet_name)}"
    elif gid:
        base += f"&gid={gid}"
    return base


def _export_csv_url(sheet_id: str, gid: str = "0") -> str:
    """
    Build the /export CSV URL.
    Works only for 'Published to web' sheets.
    """
    return (
        f"https://docs.google.com/spreadsheets/d/{sheet_id}"
        f"/export?format=csv&gid={gid}"
    )


# ---------------------------------------------------------------------------
# Method A — Shared / Published sheet (CSV, no auth needed)
# ---------------------------------------------------------------------------

def fetch_csv(
    url: str,
    timeout: int = 30,
    sheet_name: Optional[str] = None,
) -> Tuple[List[str], List[Dict[str, Any]]]:
    """
    Fetch a Google Sheet as CSV. Handles three URL types:

    1. Regular sheet URL (https://docs.google.com/spreadsheets/d/<ID>/edit...)
       → converts to /gviz/tq CSV endpoint (works for "anyone with link" sharing)
    2. Already a /gviz/tq or /export URL → uses as-is
    3. Any other CSV URL → fetches directly

    Raises RuntimeError with a user-friendly message on failure.
    """
    actual_url = url

    if "docs.google.com/spreadsheets" in url:
        sheet_id = extract_sheet_id(url)
        if not sheet_id:
            raise RuntimeError(
                "Could not extract spreadsheet ID from URL.\n"
                "Expected a URL like: https://docs.google.com/spreadsheets/d/<ID>/edit"
            )

        # Prefer /gviz/tq — works for "Anyone with the link" sharing
        if "/gviz/tq" not in url and "/export" not in url:
            gid = extract_gid(url)
            actual_url = _gviz_csv_url(sheet_id, sheet_name=sheet_name, gid=gid)
            logger.info("Converted sheet URL to gviz CSV: %s", actual_url)

    logger.info("Fetching CSV from: %s", actual_url)

    try:
        resp = httpx.get(
            actual_url,
            timeout=timeout,
            follow_redirects=True,
            headers={
                # Mimic a browser to avoid some bot-detection redirects
                "User-Agent": "Mozilla/5.0 (compatible; EventCheckin/1.0)",
                "Accept": "text/csv,text/plain,*/*",
            },
        )
    except httpx.RequestError as exc:
        raise RuntimeError(
            f"Unable to reach Google Sheets. Check your internet connection.\nDetail: {exc}"
        )

    # ── Diagnose failures with helpful messages ──────────────────────────────
    if resp.status_code == 401:
        raise RuntimeError(
            "Authentication required (401).\n"
            "The sheet is private. Options:\n"
            "  • Change sharing to 'Anyone with the link can view', OR\n"
            "  • Use the Google Sheets API method with a service account."
        )

    if resp.status_code == 403:
        raise RuntimeError(
            "Access denied (403).\n"
            "The sheet sharing is set to restricted.\n"
            "Options:\n"
            "  • In Google Sheets: Share → Change to 'Anyone with the link can view'\n"
            "  • Or use File → Share → Publish to web → CSV format\n"
            "  • Or use the Google Sheets API method with a service account."
        )

    if resp.status_code == 404:
        raise RuntimeError(
            "Sheet not found (404). Check the URL and try again.\n"
            "Make sure the spreadsheet ID in the URL is correct."
        )

    if resp.status_code == 400:
        # 400 from /export URL usually means the sheet is not published.
        # Retry with /gviz/tq if we used /export.
        if "/export" in actual_url and "docs.google.com" in actual_url:
            sheet_id = extract_sheet_id(actual_url)
            if sheet_id:
                fallback_url = _gviz_csv_url(sheet_id, sheet_name=sheet_name)
                logger.info("Retrying with gviz fallback: %s", fallback_url)
                return _fetch_and_parse(fallback_url, timeout, original_url=url)
        raise RuntimeError(
            "Google returned HTTP 400.\n\n"
            "This usually means the sheet is not accessible without login.\n\n"
            "How to fix:\n"
            "  1. Open your Google Sheet\n"
            "  2. Click Share (top right)\n"
            "  3. Under 'General access', change from 'Restricted' to "
            "'Anyone with the link'\n"
            "  4. Set role to 'Viewer'\n"
            "  5. Click Done, then try importing again.\n\n"
            "If your sheet must remain private, use the Google Sheets API method "
            "with a service account instead."
        )

    if resp.status_code != 200:
        raise RuntimeError(
            f"Unexpected response: HTTP {resp.status_code}.\n"
            "Check the sheet URL and sharing permissions."
        )

    return _parse_csv_response(resp.text, actual_url)


def _fetch_and_parse(
    url: str,
    timeout: int,
    original_url: str = "",
) -> Tuple[List[str], List[Dict[str, Any]]]:
    """Fetch a URL and parse as CSV, with minimal error handling (used for retries)."""
    try:
        resp = httpx.get(
            url,
            timeout=timeout,
            follow_redirects=True,
            headers={"User-Agent": "Mozilla/5.0 (compatible; EventCheckin/1.0)"},
        )
    except httpx.RequestError as exc:
        raise RuntimeError(f"Network error on retry: {exc}")

    if resp.status_code != 200:
        raise RuntimeError(
            f"Google returned HTTP {resp.status_code} on retry.\n\n"
            "How to fix — make the sheet accessible:\n"
            "  1. Open your Google Sheet\n"
            "  2. Click Share (top right)\n"
            "  3. Change 'General access' to 'Anyone with the link'\n"
            "  4. Role: Viewer\n"
            "  5. Click Done and try again.\n\n"
            "Alternatively use File → Share → Publish to web → CSV."
        )

    return _parse_csv_response(resp.text, url)


def _parse_csv_response(text: str, source_url: str) -> Tuple[List[str], List[Dict[str, Any]]]:
    """
    Parse CSV text into (headers, rows).
    Handles the HTML login page redirect that Google sometimes returns.
    """
    stripped = text.strip()

    # Google sometimes returns an HTML login page instead of CSV
    if stripped.startswith("<!DOCTYPE") or stripped.startswith("<html"):
        raise RuntimeError(
            "Google returned an HTML page instead of CSV data.\n"
            "This means the sheet requires a login to access.\n\n"
            "How to fix:\n"
            "  1. Open your Google Sheet\n"
            "  2. Click Share → change 'General access' to 'Anyone with the link'\n"
            "  3. Role: Viewer → Done\n"
            "  4. Try importing again."
        )

    # /gviz/tq sometimes wraps the CSV in a JS callback: google.visualization.Query.setResponse(...)
    # Strip it if present
    if stripped.startswith("google.visualization"):
        # Extract the inner JSON/CSV — the CSV portion is inside the table data
        # For tqx=out:csv this should not happen, but guard anyway
        raise RuntimeError(
            "Unexpected response format from Google Sheets.\n"
            "Try using File → Share → Publish to web → CSV format instead."
        )

    reader = csv.DictReader(io.StringIO(text))
    headers = list(reader.fieldnames or [])
    rows = list(reader)

    if not headers:
        raise RuntimeError(
            "The sheet appears to be empty, or the first row has no headers.\n"
            "Make sure the first row of your sheet contains column names."
        )

    logger.info("Parsed CSV: %d columns, %d rows", len(headers), len(rows))
    return headers, rows


# ---------------------------------------------------------------------------
# Method B — Google Sheets API (service account)
# ---------------------------------------------------------------------------

def _load_service_account_credentials(cred_file: str):
    """Load Google service account credentials JSON."""
    try:
        from google.oauth2 import service_account
    except ImportError:
        raise RuntimeError(
            "Google API libraries not installed.\n"
            "Run: pip install google-auth google-api-python-client"
        )

    path = Path(cred_file)
    if not path.exists():
        raise RuntimeError(
            f"Service account file not found: {cred_file}\n"
            "Follow the README instructions to create and download a service account key."
        )

    creds = service_account.Credentials.from_service_account_file(
        str(path),
        scopes=["https://www.googleapis.com/auth/spreadsheets.readonly"],
    )
    return creds


def fetch_via_api(
    sheet_id: str,
    sheet_name: Optional[str] = None,
    cred_file: Optional[str] = None,
) -> Tuple[List[str], List[Dict[str, Any]]]:
    """
    Fetch sheet data using the Sheets API + service account.
    Returns (headers, rows).
    """
    try:
        from googleapiclient.discovery import build as gapi_build
    except ImportError:
        raise RuntimeError(
            "Google API libraries not installed.\n"
            "Run: pip install google-auth google-api-python-client"
        )

    settings = get_settings()
    cred_path = cred_file or settings.google_service_account_file
    creds = _load_service_account_credentials(cred_path)

    service = gapi_build("sheets", "v4", credentials=creds, cache_discovery=False)

    range_name = sheet_name or "Sheet1"
    try:
        result = (
            service.spreadsheets()
            .values()
            .get(spreadsheetId=sheet_id, range=range_name)
            .execute()
        )
    except Exception as exc:
        error_str = str(exc)
        if "403" in error_str or "permission" in error_str.lower():
            raise RuntimeError(
                "Permission denied accessing the sheet via API.\n"
                "Share the Google Sheet with the service account email "
                f"(found in {cred_path} under 'client_email') and try again."
            )
        raise RuntimeError(f"Google Sheets API error: {exc}")

    values = result.get("values", [])
    if not values:
        return [], []

    headers = values[0]
    rows = []
    for row_vals in values[1:]:
        padded = row_vals + [""] * (len(headers) - len(row_vals))
        rows.append(dict(zip(headers, padded)))

    return headers, rows


# ---------------------------------------------------------------------------
# Unified fetch dispatcher
# ---------------------------------------------------------------------------

def fetch_sheet_data(
    source_url: str,
    import_method: str = "csv",
    sheet_name: Optional[str] = None,
) -> Tuple[List[str], List[Dict[str, Any]]]:
    """
    Unified entry point. Dispatches to CSV or API based on import_method.

    import_method:
      'csv' — uses /gviz/tq endpoint (works for "anyone with link" sharing)
      'api' — uses Google Sheets API with service account credentials
    """
    if import_method == "api":
        sheet_id = extract_sheet_id(source_url)
        if not sheet_id:
            raise RuntimeError(
                "Could not extract spreadsheet ID from URL.\n"
                "Expected format: https://docs.google.com/spreadsheets/d/<ID>/..."
            )
        return fetch_via_api(sheet_id, sheet_name)
    else:
        return fetch_csv(source_url, sheet_name=sheet_name)
