"""Tests for import / column mapping logic."""
from __future__ import annotations

import pytest
from app.services.importer import (
    suggest_column_mapping,
    _map_row,
    _upsert_attendee,
    validate_rows,
)


class TestColumnMapping:
    def test_suggest_name(self):
        mapping = suggest_column_mapping(["Full Name", "Mobile Number", "Email ID"])
        assert mapping.get("name") == "Full Name"

    def test_suggest_phone(self):
        mapping = suggest_column_mapping(["Name", "Mobile Number", "Email"])
        assert mapping.get("phone") == "Mobile Number"

    def test_suggest_email(self):
        mapping = suggest_column_mapping(["Name", "Phone", "Email ID"])
        assert mapping.get("email") == "Email ID"

    def test_suggest_registration_id(self):
        mapping = suggest_column_mapping(["Name", "Ticket ID", "Email"])
        assert mapping.get("registration_id") == "Ticket ID"

    def test_suggest_organization(self):
        mapping = suggest_column_mapping(["Name", "Company", "Email"])
        assert mapping.get("organization") == "Company"

    def test_no_match_returns_empty(self):
        mapping = suggest_column_mapping(["Col1", "Col2", "Col3"])
        assert mapping == {}


class TestRowMapping:
    def test_map_basic_row(self):
        row = {
            "Full Name": "John Doe",
            "Mobile": "9876543210",
            "Email": "john@example.com",
        }
        mapping = {"name": "Full Name", "phone": "Mobile", "email": "Email"}
        result = _map_row(row, mapping)
        assert result["name"] == "John Doe"
        assert result["phone"] == "9876543210"
        assert result["email"] == "john@example.com"
        assert result["normalized_email"] == "john@example.com"

    def test_extra_columns_go_to_extra_data(self):
        import json
        row = {"Name": "Jane", "Extra Col": "extra value"}
        mapping = {"name": "Name"}
        result = _map_row(row, mapping)
        extra = json.loads(result["extra_data"])
        assert extra.get("Extra Col") == "extra value"

    def test_empty_phone_normalized_to_none(self):
        row = {"Name": "Joe", "Phone": ""}
        mapping = {"name": "Name", "phone": "Phone"}
        result = _map_row(row, mapping)
        assert result["normalized_phone"] is None


class TestUpsert:
    def test_insert_new_attendee(self, db):
        data = {
            "registration_id": "TEST-UPSERT-001",
            "name": "Test Person",
            "phone": "1111111111",
            "normalized_phone": "911111111111",
            "email": "test.upsert@example.com",
            "normalized_email": "test.upsert@example.com",
            "organization": None,
            "designation": None,
            "event_type": None,
            "registration_status": "CONFIRMED",
            "id_card_number": None,
            "tag_number": None,
            "extra_data": None,
        }
        result = _upsert_attendee(db, data)
        assert result == "created"
        db.execute("DELETE FROM attendees WHERE registration_id='TEST-UPSERT-001'")
        db.commit()

    def test_update_existing_by_reg_id(self, db):
        data = {
            "registration_id": "TEST-UPSERT-002",
            "name": "Update Test",
            "phone": "2222222222",
            "normalized_phone": "912222222222",
            "email": "update.test@example.com",
            "normalized_email": "update.test@example.com",
            "organization": "Old Org",
            "designation": None, "event_type": None,
            "registration_status": "CONFIRMED",
            "id_card_number": None, "tag_number": None, "extra_data": None,
        }
        _upsert_attendee(db, data)
        db.commit()

        data["organization"] = "New Org"
        result = _upsert_attendee(db, data)
        assert result == "updated"

        db.execute("DELETE FROM attendees WHERE registration_id='TEST-UPSERT-002'")
        db.commit()


class TestValidation:
    def test_detects_duplicate_phones(self):
        rows = [
            {"Phone": "9876543210", "Name": "A", "Email": "a@x.com"},
            {"Phone": "9876543210", "Name": "B", "Email": "b@x.com"},
        ]
        mapping = {"phone": "Phone", "name": "Name", "email": "Email"}
        warnings = validate_rows(rows, mapping)
        w_types = [w["field"] for w in warnings]
        assert "phone" in w_types

    def test_detects_missing_name(self):
        rows = [
            {"Phone": "111", "Name": "", "Email": "a@x.com"},
        ]
        mapping = {"phone": "Phone", "name": "Name", "email": "Email"}
        warnings = validate_rows(rows, mapping)
        w_types = [w["field"] for w in warnings]
        assert "name" in w_types


class TestPerformance:
    """Smoke test with 10,000 records — ensures indexing works."""

    def test_bulk_insert_and_lookup(self, db):
        import time
        from app.services.normalization import normalize_phone, normalize_email

        # Insert 10,000 test attendees
        records = []
        for i in range(10_000):
            ph = f"{9000000000 + i}"
            em = f"perf{i}@test.com"
            records.append((
                f"PERF-{i:05d}", f"Perf User {i}",
                ph, normalize_phone(ph),
                em, normalize_email(em),
                "CONFIRMED",
            ))

        db.executemany(
            """INSERT OR IGNORE INTO attendees
               (registration_id, name, phone, normalized_phone, email, normalized_email, registration_status)
               VALUES (?,?,?,?,?,?,?)""",
            records,
        )
        db.commit()

        # Benchmark phone lookup
        start = time.perf_counter()
        for i in range(100):
            idx = i * 100
            phone = normalize_phone(f"{9000000000 + idx}")
            row = db.execute(
                "SELECT id FROM attendees WHERE normalized_phone=?", (phone,)
            ).fetchone()
            assert row is not None
        elapsed = time.perf_counter() - start
        avg_ms = elapsed / 100 * 1000
        print(f"\n  Avg phone lookup: {avg_ms:.2f} ms over 10k records")
        assert avg_ms < 50, f"Phone lookup too slow: {avg_ms:.2f} ms"

        # Benchmark email lookup
        start = time.perf_counter()
        for i in range(100):
            idx = i * 100
            em = f"perf{idx}@test.com"
            row = db.execute(
                "SELECT id FROM attendees WHERE normalized_email=?", (em,)
            ).fetchone()
            assert row is not None
        elapsed = time.perf_counter() - start
        avg_ms = elapsed / 100 * 1000
        print(f"  Avg email lookup: {avg_ms:.2f} ms over 10k records")
        assert avg_ms < 50, f"Email lookup too slow: {avg_ms:.2f} ms"

        # Cleanup
        db.execute("DELETE FROM attendees WHERE registration_id LIKE 'PERF-%'")
        db.commit()
