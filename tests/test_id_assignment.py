"""Tests for ID card and tag assignment."""
from __future__ import annotations

import pytest


@pytest.fixture
def fresh_attendee(db):
    """Insert a fresh attendee for ID assignment tests."""
    from app.services.normalization import normalize_phone, normalize_email
    db.execute(
        """INSERT INTO attendees
           (name, phone, normalized_phone, email, normalized_email, registration_id)
           VALUES (?, ?, ?, ?, ?, ?)""",
        ("Jane Doe", "8888888888", normalize_phone("8888888888"),
         "jane@example.com", normalize_email("jane@example.com"), "REG-ID-001"),
    )
    db.commit()
    row = db.execute("SELECT id FROM attendees WHERE registration_id='REG-ID-001'").fetchone()
    yield row["id"]
    db.execute("DELETE FROM attendees WHERE id=?", (row["id"],))
    db.commit()


class TestIDAssignment:
    def test_assign_id_card(self, fresh_attendee):
        from app.services.id_assignment import assign_id_card
        updated = assign_id_card(fresh_attendee, "A-0001")
        assert updated["id_card_number"] == "A-0001"

    def test_assign_id_card_auto(self, fresh_attendee):
        from app.services.id_assignment import assign_id_card
        updated = assign_id_card(fresh_attendee)
        assert updated["id_card_number"] is not None
        assert updated["id_card_number"].startswith("A-")

    def test_assign_tag(self, fresh_attendee):
        from app.services.id_assignment import assign_tag
        updated = assign_tag(fresh_attendee, "T-0001")
        assert updated["tag_number"] == "T-0001"

    def test_assign_tag_auto(self, fresh_attendee):
        from app.services.id_assignment import assign_tag
        updated = assign_tag(fresh_attendee)
        assert updated["tag_number"] is not None
        assert updated["tag_number"].startswith("T-")

    def test_id_card_conflict(self, fresh_attendee, db):
        from app.services.id_assignment import assign_id_card
        from app.services.normalization import normalize_phone, normalize_email

        # Create second attendee with same ID
        db.execute(
            """INSERT INTO attendees
               (name, phone, normalized_phone, email, normalized_email,
                registration_id, id_card_number)
               VALUES (?,?,?,?,?,?,?)""",
            ("Other Person", "7777777777", normalize_phone("7777777777"),
             "other@example.com", normalize_email("other@example.com"),
             "REG-ID-002", "A-0001"),
        )
        db.commit()

        with pytest.raises(ValueError, match="already assigned"):
            assign_id_card(fresh_attendee, "A-0001")

        db.execute("DELETE FROM attendees WHERE registration_id='REG-ID-002'")
        db.commit()

    def test_assign_nonexistent_attendee(self):
        from app.services.id_assignment import assign_id_card
        with pytest.raises(ValueError, match="not found"):
            assign_id_card(99999, "A-XXXX")
