"""Unit tests for Indian PII detection, checksum validation, and hybrid merging."""

from app.schemas.pii import DetectionEntity
from app.services.hybrid_detector import merge_detections
from app.services.indian_pii import (
    detect_indian_and_structured_pii,
    verify_luhn,
    verify_verhoeff,
)


def _generate_verhoeff_number(prefix11: str) -> str:
    """Compute a valid Verhoeff check digit for a synthetic 11-digit prefix."""
    from app.services.indian_pii import _VERHOEFF_D, _VERHOEFF_P

    inv = (0, 4, 3, 2, 1, 5, 6, 7, 8, 9)
    c = 0
    for i, item in enumerate(reversed(prefix11)):
        c = _VERHOEFF_D[c][_VERHOEFF_P[(i + 1) % 8][int(item)]]
    return prefix11 + str(inv[c])


def test_verhoeff_checksum():
    valid_synthetic = _generate_verhoeff_number("23456789012")
    assert verify_verhoeff(valid_synthetic) is True
    # Flip last digit -> invalid
    bad_last = str((int(valid_synthetic[-1]) + 1) % 10)
    assert verify_verhoeff(valid_synthetic[:-1] + bad_last) is False
    assert verify_verhoeff("notdigits") is False


def test_luhn_checksum():
    # Standard synthetic test card numbers (Stripe/Luhn test)
    assert verify_luhn("4242424242424242") is True
    assert verify_luhn("4242424242424243") is False
    assert verify_luhn("12345") is False


def test_indian_pii_detection_synthetic():
    valid_aadhaar = _generate_verhoeff_number("23456789012")
    formatted_aadhaar = f"{valid_aadhaar[:4]} {valid_aadhaar[4:8]} {valid_aadhaar[8:]}"
    text = (
        f"My Aadhaar is {formatted_aadhaar}, PAN is ABCDE1234F, "
        "IFSC is SBIN0001234, UPI is rahul.test@okicici, "
        "phone +91 9876543210, email rahul@example.com, "
        "account 123456789012, PIN 110001 New Delhi."
    )
    dets = detect_indian_and_structured_pii(text)
    entities = {d.entity: d for d in dets}

    assert "AADHAAR" in entities
    assert entities["AADHAAR"].validation == "valid"
    assert entities["AADHAAR"].source == "checksum"

    assert "PAN" in entities
    assert entities["PAN"].validation == "valid"

    assert "IFSC" in entities
    assert "UPI_ID" in entities
    assert "PHONE" in entities
    assert "EMAIL" in entities
    assert "BANK_ACCOUNT" in entities
    assert "PIN_CODE" in entities


def test_merge_detections_prefers_checksum_over_bert():
    structured = [
        DetectionEntity(
            id="s1",
            entity="AADHAAR",
            masked_value="23********12",
            start=10,
            end=24,
            confidence=0.96,
            source="checksum",
            validation="valid",
            category="Government ID",
            selected=False,
        )
    ]
    bert = [
        DetectionEntity(
            id="b1",
            entity="IDCARD",
            masked_value="23********12",
            start=10,
            end=24,
            confidence=0.88,
            source="bert",
            validation="contextual",
            category="Government ID",
            selected=False,
        )
    ]
    merged = merge_detections(structured, bert)
    assert len(merged) == 1
    assert merged[0].entity == "AADHAAR"
    assert merged[0].source == "checksum"
