"""Tests for phone and email normalization."""
from __future__ import annotations

import pytest
from app.services.normalization import (
    normalize_email,
    normalize_phone,
    mask_email,
    mask_phone,
    detect_identifier_type,
)


class TestEmailNormalization:
    def test_lowercase(self):
        assert normalize_email("JOHN@EXAMPLE.COM") == "john@example.com"

    def test_strip_whitespace(self):
        assert normalize_email("  user@test.com  ") == "user@test.com"

    def test_mixed_case(self):
        assert normalize_email("John.Doe@Example.COM") == "john.doe@example.com"

    def test_none_returns_none(self):
        assert normalize_email(None) is None

    def test_empty_returns_none(self):
        assert normalize_email("") is None
        assert normalize_email("   ") is None


class TestPhoneNormalization:
    def test_with_country_code_prefix(self):
        assert normalize_phone("+91 98765 43210", "91") == "919876543210"

    def test_local_10_digit(self):
        assert normalize_phone("9876543210", "91") == "919876543210"

    def test_leading_zero(self):
        assert normalize_phone("09876543210", "91") == "919876543210"

    def test_with_dashes(self):
        assert normalize_phone("98765-43210", "91") == "919876543210"

    def test_with_spaces(self):
        assert normalize_phone("9876 543 210", "91") == "919876543210"

    def test_already_has_country_code(self):
        assert normalize_phone("919876543210", "91") == "919876543210"

    def test_international_plus(self):
        assert normalize_phone("+919876543210", "91") == "919876543210"

    def test_none_returns_none(self):
        assert normalize_phone(None) is None

    def test_empty_returns_none(self):
        assert normalize_phone("") is None

    def test_too_short_returns_none(self):
        assert normalize_phone("123", "91") is None

    def test_us_number(self):
        result = normalize_phone("2025551234", "1")
        assert result == "12025551234"


class TestMasking:
    def test_mask_email(self):
        assert mask_email("john@example.com") == "j***@example.com"

    def test_mask_phone(self):
        assert mask_phone("919876543210") == "********3210"

    def test_mask_short_phone(self):
        assert mask_phone("1234") == "****"


class TestIdentifierType:
    def test_email_detected(self):
        assert detect_identifier_type("john@example.com") == "email"

    def test_phone_detected(self):
        assert detect_identifier_type("9876543210") == "phone"

    def test_phone_with_plus(self):
        assert detect_identifier_type("+919876543210") == "phone"
