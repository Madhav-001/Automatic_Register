"""Tests for REST API endpoints."""
from __future__ import annotations

import pytest


class TestHealth:
    def test_health_ok(self, client):
        res = client.get("/api/health")
        assert res.status_code == 200
        data = res.json()
        assert data["status"] == "ok"
        assert "attendees" in data
        assert "checked_in" in data


class TestAuth:
    def test_login_success(self, client):
        res = client.post("/api/auth/login", data={"password": "testpassword"})
        assert res.status_code == 200
        assert res.json()["success"] is True

    def test_login_fail(self, client):
        res = client.post("/api/auth/login", data={"password": "wrongpassword"})
        assert res.status_code == 401

    def test_logout(self, authed_client):
        res = authed_client.post("/api/auth/logout")
        assert res.status_code == 200

    def test_auth_status_authenticated(self, authed_client):
        res = authed_client.get("/api/auth/status")
        assert res.status_code == 200
        assert res.json()["authenticated"] is True

    def test_auth_status_unauthenticated(self, client):
        res = client.get("/api/auth/status")
        assert res.status_code == 200
        assert res.json()["authenticated"] is False


class TestAttendeeAPI:
    def test_get_attendee(self, sample_attendee, client):
        res = client.get(f"/api/attendees/{sample_attendee}")
        assert res.status_code == 200
        data = res.json()
        assert data["name"] == "John Doe"

    def test_get_nonexistent_attendee(self, client):
        res = client.get("/api/attendees/99999")
        assert res.status_code == 404

    def test_list_attendees_requires_no_auth(self, client):
        # List is public (for multi-station use)
        res = client.get("/api/attendees")
        assert res.status_code == 200

    def test_list_attendees_pagination(self, client):
        res = client.get("/api/attendees?page=1&page_size=10")
        assert res.status_code == 200
        data = res.json()
        assert "attendees" in data
        assert "total" in data


class TestStatsAPI:
    def test_stats_requires_auth(self, client):
        res = client.get("/api/stats")
        assert res.status_code == 401

    def test_stats_with_auth(self, authed_client):
        res = authed_client.get("/api/stats")
        assert res.status_code == 200
        data = res.json()
        assert "total_registered" in data
        assert "checked_in" in data


class TestImportAPI:
    def test_preview_requires_auth(self, client):
        res = client.post("/api/import/preview", json={
            "source_url": "https://example.com/test.csv",
            "import_method": "csv",
        })
        assert res.status_code == 401

    def test_import_requires_auth(self, client):
        res = client.post("/api/import", json={
            "source_url": "https://example.com/test.csv",
            "import_method": "csv",
            "column_mapping": {"name": "Name"},
        })
        assert res.status_code == 401

    def test_import_requires_column_mapping(self, authed_client):
        res = authed_client.post("/api/import", json={
            "source_url": "https://example.com/test.csv",
            "import_method": "csv",
        })
        # column_mapping is None → our explicit 400 check
        assert res.status_code in (400, 422)


class TestIDAssignmentAPI:
    def test_assign_id_card(self, sample_attendee, authed_client, db):
        # Clear any existing assignment
        db.execute("UPDATE attendees SET id_card_number=NULL WHERE id=?", (sample_attendee,))
        db.commit()

        res = authed_client.post(
            f"/api/attendees/{sample_attendee}/assign-id",
            json={"id_card_number": "A-TEST-001"},
        )
        assert res.status_code == 200
        assert res.json()["success"] is True

    def test_assign_tag(self, sample_attendee, authed_client, db):
        db.execute("UPDATE attendees SET tag_number=NULL WHERE id=?", (sample_attendee,))
        db.commit()

        res = authed_client.post(
            f"/api/attendees/{sample_attendee}/assign-tag",
            json={"tag_number": "T-TEST-001"},
        )
        assert res.status_code == 200

    def test_assign_duplicate_id_card_fails(self, sample_attendee, authed_client, db):
        db.execute(
            "UPDATE attendees SET id_card_number='A-DUPE-001' WHERE id=?",
            (sample_attendee,),
        )
        # Insert another attendee
        db.execute(
            """INSERT INTO attendees (name, registration_id, registration_status)
               VALUES ('Other', 'REG-DUPE-TEST', 'CONFIRMED')"""
        )
        db.commit()
        other = db.execute(
            "SELECT id FROM attendees WHERE registration_id='REG-DUPE-TEST'"
        ).fetchone()["id"]

        res = authed_client.post(
            f"/api/attendees/{other}/assign-id",
            json={"id_card_number": "A-DUPE-001"},
        )
        assert res.status_code == 409

        db.execute("DELETE FROM attendees WHERE registration_id='REG-DUPE-TEST'")
        db.commit()


class TestCheckinResetAPI:
    def test_reset_checkin(self, sample_attendee, authed_client, db):
        db.execute(
            "UPDATE attendees SET checked_in=1, checked_in_at=datetime('now') WHERE id=?",
            (sample_attendee,),
        )
        db.commit()

        res = authed_client.post(
            f"/api/checkin/{sample_attendee}/reset",
            json={"reason": "test", "operator": "admin"},
        )
        assert res.status_code == 200
        assert res.json()["success"] is True
