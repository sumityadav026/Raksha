"""Explainable privacy risk scoring engine for text and image detections."""

from typing import List

from app.schemas.pii import DetectionEntity, RiskAssessment


_HIGH_RISK_IDS = {
    "AADHAAR",
    "PAN",
    "PASSPORT",
    "CREDIT_CARD",
    "BANK_ACCOUNT",
    "SOCIALNUMBER",
    "DRIVERLICENSE",
    "IDCARD",
    "PASSWORD",
    "PASS",
}

_MEDIUM_RISK_IDS = {
    "STUDENT_ID",
    "ENROLLMENT_NUMBER",
    "IDENTIFICATION_NUMBER",
    "IFSC",
    "UPI_ID",
    "PHONE",
    "EMAIL",
    "DATE_OF_BIRTH",
    "BOD",
    "PERSON",
}


def compute_risk_assessment(detections: List[DetectionEntity]) -> RiskAssessment:
    """Compute an explainable privacy risk score (0-100) and level from actual detections."""
    if not detections:
        return RiskAssessment(
            level="Low",
            score=0,
            reasons=["No sensitive PII, faces, barcodes, or QR codes detected."],
        )

    score = 0
    reasons: List[str] = []
    # Deduplicate by (entity, masked_value) so repeated occurrences don't artificially inflate risk
    unique_dets = list({(d.entity.upper(), d.masked_value): d for d in detections}.values())
    ent_types = {d.entity.upper() for d in unique_dets}

    high_ids = sorted(ent_types & _HIGH_RISK_IDS)
    med_ids = sorted(ent_types & _MEDIUM_RISK_IDS)
    has_face = "FACE" in ent_types
    has_code = bool(ent_types & {"QR_CODE", "BARCODE"})

    if high_ids:
        score += min(55, 30 + 12 * (len(high_ids) - 1))
        reasons.append(f"High-sensitivity ID/financial fields detected: {', '.join(high_ids)}")

    if med_ids:
        score += min(35, 12 + 6 * (len(med_ids) - 1))
        reasons.append(f"Personal/contact identifiers detected: {', '.join(med_ids[:5])}")

    if has_code:
        score += 20
        reasons.append("Machine-readable QR code or barcode detected (can encode full identity payload)")

    if has_face:
        score += 15
        reasons.append("Photograph / face detected")

    # Combination multiplier: identity number + name + face/code = full identity document exposure
    if (high_ids or "STUDENT_ID" in ent_types or "ENROLLMENT_NUMBER" in ent_types or "IDENTIFICATION_NUMBER" in ent_types) and (
        "PERSON" in ent_types or has_face or has_code
    ):
        score += 15
        reasons.append("Combined identity document pattern (name/photo/code paired with ID number)")

    score = min(100, score)

    if score >= 75:
        level = "Critical"
    elif score >= 45:
        level = "High"
    elif score >= 20:
        level = "Medium"
    else:
        level = "Low"

    return RiskAssessment(level=level, score=score, reasons=reasons)
