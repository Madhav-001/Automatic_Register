"""Tests for check-in logic."""
from __future__ import annotations

import pytest


class TestCheckinService:
    def test_phone_lookup_success(self, sample_attendee, db):
        from app.services.checkin_service import process_checkin
        # Reset checked_in to ensure clean state
        db.execute("UPDATE attendees SET checked_in=0, checked_in_at=NULL WHERE id=?", (sample_attendee,))
        db.commit()

        result = process_checkin("9876543210")
        assert result["status"] == "VERIFIED"
        assert result["success"] is True
        assert result["attendee"]["name"] == "John Doe"

    def test_email_lookup_success(self, sample_attendee, db):
        from app.services.checkin_service import process_checkin
        db.execute("UPDATE attendees SET checked_in=0, checked_in_at=NULL WHERE id=?", (sample_attendee,))
        db.commit()

        result = process_checkin("john@example.com")
        assert result["status"] == "VERIFIED"
        assert result["success"] is True

    def test_email_case_insensitive(self, sample_attendee, db):
        from app.services.checkin_service import process_checkin
        db.execute("UPDATE attendees SET checked_in=0, checked_in_at=NULL WHERE id=?", (sample_attendee,))
        db.commit()

        result = process_checkin("JOHN@EXAMPLE.COM")
        assert result["status"] == "VERIFIED"

    def test_phone_with_spaces(self, sample_attendee, db):
        from app.services.checkin_service import process_checkin
        db.execute("UPDATE attendees SET checked_in=0, checked_in_at=NULL WHERE id=?", (sample_attendee,))
        db.commit()

        result = process_checkin("9876 543 210")
        assert result["status"] == "VERIFIED"

    def test_unregistered_phone(self):
        from app.services.checkin_service import process_checkin
        result = process_checkin("0000000000")
        assert result["status"] == "NOT_REGISTERED"
        assert result["success"] is False

    def test_unregistered_email(self):
        from app.services.checkin_service import process_checkin
        result = process_checkin("notfound@nowhere.com")
        assert result["status"] == "NOT_REGISTERED"

    def test_duplicate_checkin(self, sample_attendee, db):
        from app.services.checkin_service import process_checkin
        db.execute("UPDATE attendees SET checked_in=0, checked_in_at=NULL WHERE id=?", (sample_attendee,))
        db.commit()

        r1 = process_checkin("9876543210")
        assert r1["status"] == "VERIFIED"

        r2 = process_checkin("9876543210")
        assert r2["status"] == "ALREADY_CHECKED_IN"
        assert r2["success"] is True


class TestCheckinReset:
    def test_reset_checkin(self, sample_attendee, db):
        from app.services.checkin_service import process_checkin, reset_checkin
        db.execute("UPDATE attendees SET checked_in=0, checked_in_at=NULL WHERE id=?", (sample_attendee,))
        db.commit()

        process_checkin("9876543210")

        row = db.execute("SELECT checked_in FROM attendees WHERE id=?", (sample_attendee,)).fetchone()
        assert row["checked_in"] == 1

        reset_checkin(sample_attendee, operator="admin", reason="test reset")

        row = db.execute("SELECT checked_in FROM attendees WHERE id=?", (sample_attendee,)).fetchone()
        assert row["checked_in"] == 0

    def test_reset_nonexistent(self):
        from app.services.checkin_service import reset_checkin
        result = reset_checkin(99999)
        assert result is False


class TestCheckinAPI:
    def test_api_verified(self, sample_attendee, client, db):
        db.execute("UPDATE attendees SET checked_in=0, checked_in_at=NULL WHERE id=?", (sample_attendee,))
        db.commit()

        res = client.post("/api/checkin", json={"identifier": "9876543210"})
        assert res.status_code == 200
        data = res.json()
        assert data["status"] in ("VERIFIED", "ALREADY_CHECKED_IN")

    def test_api_not_found(self, client):
        res = client.post("/api/checkin", json={"identifier": "0000000001"})
        assert res.status_code == 200
        assert res.json()["status"] == "NOT_REGISTERED"

    def test_api_empty_identifier(self, client):
        res = client.post("/api/checkin", json={"identifier": ""})
        assert res.status_code == 422
