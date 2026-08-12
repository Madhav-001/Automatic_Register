"""Shared test fixtures."""
from __future__ import annotations

import os
import tempfile
from pathlib import Path

import pytest

# Use a temp database for all tests
_tmp = tempfile.mkdtemp()
_db  = str(Path(_tmp) / "test_event.db")

os.environ["DATABASE_PATH"] = _db
os.environ["ADMIN_PASSWORD"] = "testpassword"
os.environ["SECRET_KEY"]    = "test-secret-key-for-tests-only"
os.environ["DEFAULT_COUNTRY_CODE"] = "91"

from app.config import get_settings
get_settings.cache_clear()

from app.database import init_db, get_connection


@pytest.fixture(autouse=True, scope="session")
def init_database():
    init_db()
    yield


@pytest.fixture
def db():
    """Return the shared per-thread connection (same one services use)."""
    conn = get_connection()
    yield conn


@pytest.fixture
def client():
    from fastapi.testclient import TestClient
    from app.main import create_app
    return TestClient(create_app())


@pytest.fixture
def authed_client(client):
    """Client with admin session cookie set."""
    res = client.post("/api/auth/login", data={"password": "testpassword"})
    assert res.status_code == 200
    return client


@pytest.fixture
def sample_attendee(db):
    """Insert a sample attendee and return their id."""
    from app.services.normalization import normalize_phone, normalize_email

    # Clean up any leftover from a previous run first
    existing = db.execute(
        "SELECT id FROM attendees WHERE registration_id='REG-001'"
    ).fetchone()
    if existing:
        db.execute("DELETE FROM checkins WHERE attendee_id=?", (existing["id"],))
        db.execute("DELETE FROM attendees WHERE id=?", (existing["id"],))
        db.commit()

    phone = "9876543210"
    email = "john@example.com"
    db.execute(
        """INSERT INTO attendees
           (name, phone, normalized_phone, email, normalized_email,
            registration_id, registration_status)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (
            "John Doe", phone, normalize_phone(phone),
            email, normalize_email(email),
            "REG-001", "CONFIRMED",
        ),
    )
    db.commit()

    row = db.execute(
        "SELECT id FROM attendees WHERE registration_id='REG-001'"
    ).fetchone()
    attendee_id = row["id"]

    yield attendee_id

    # Teardown: delete checkins first (FK), then attendee
    db.execute("DELETE FROM checkins WHERE attendee_id=?", (attendee_id,))
    db.execute("DELETE FROM attendees WHERE id=?", (attendee_id,))
    db.commit()
