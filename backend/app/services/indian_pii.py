"""Indian PII and structured identifier detection with mathematical checksums and contextual validation."""

import re
import uuid
from typing import Dict, List, Optional, Tuple

from app.core.security import mask_sensitive_value
from app.schemas.pii import DetectionEntity, SensitivityCategory, ValidationStatus


# --- Verhoeff Checksum Tables (used for Aadhaar 12-digit validation) ---
_VERHOEFF_D = (
    (0, 1, 2, 3, 4, 5, 6, 7, 8, 9),
    (1, 2, 3, 4, 0, 6, 7, 8, 9, 5),
    (2, 3, 4, 0, 1, 7, 8, 9, 5, 6),
    (3, 4, 0, 1, 2, 8, 9, 5, 6, 7),
    (4, 0, 1, 2, 3, 9, 5, 6, 7, 8),
    (5, 9, 8, 7, 6, 0, 4, 3, 2, 1),
    (6, 5, 9, 8, 7, 1, 0, 4, 3, 2),
    (7, 6, 5, 9, 8, 2, 1, 0, 4, 3),
    (8, 7, 6, 5, 9, 3, 2, 1, 0, 4),
    (9, 8, 7, 6, 5, 4, 3, 2, 1, 0),
)
_VERHOEFF_P = (
    (0, 1, 2, 3, 4, 5, 6, 7, 8, 9),
    (1, 5, 7, 6, 2, 8, 3, 0, 9, 4),
    (5, 8, 0, 3, 7, 9, 6, 1, 4, 2),
    (8, 9, 1, 6, 0, 4, 3, 5, 2, 7),
    (9, 4, 5, 3, 1, 2, 6, 8, 7, 0),
    (4, 2, 8, 6, 5, 7, 3, 9, 0, 1),
    (2, 7, 9, 3, 8, 0, 6, 4, 1, 5),
    (7, 0, 4, 6, 9, 1, 3, 2, 5, 8),
)


def verify_verhoeff(number: str) -> bool:
    """Validate a numeric string using the Verhoeff checksum algorithm.

    Note: Passing Verhoeff only indicates structural checksum validity,
    never that an identifier is genuine or belongs to a real individual.
    """
    if not number.isdigit():
        return False
    c = 0
    for i, item in enumerate(reversed(number)):
        c = _VERHOEFF_D[c][_VERHOEFF_P[i % 8][int(item)]]
    return c == 0


def verify_luhn(number: str) -> bool:
    """Validate a card number string using the Luhn (mod 10) checksum algorithm."""
    if not number.isdigit() or not (13 <= len(number) <= 19):
        return False
    total = 0
    reverse_digits = number[::-1]
    for i, ch in enumerate(reverse_digits):
        d = int(ch)
        if i % 2 == 1:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return total % 10 == 0


# --- Compiled Patterns ---
_AADHAAR_RE = re.compile(r"(?<!\d)(\d{4}[ \t\-]\d{4}[ \t\-]\d{4}|[2-9]\d{3}[ \t\-]?\d{4}[ \t\-]?\d{4})(?!\d)")
_PAN_RE = re.compile(r"\b([A-Z]{3}[ABCFGHLJPTF][A-Z]\d{4}[A-Z])\b")
_PAN_RELAXED_RE = re.compile(r"\b([A-Z]{5}\d{4}[A-Z])\b")
_CARD_RE = re.compile(r"(?<!\d)(\d{4}[\s\-]?\d{4}[\s\-]?\d{4}[\s\-]?\d{1,7}|\d{13,19})(?!\d)")
_IN_PHONE_RE = re.compile(
    r"(?<!\d)(?:(?:\+91|91|0)[\s\-]?)?([6-9]\d{4}[\s\-]?\d{5}|[6-9]\d{9})(?!\d)"
)
_IFSC_RE = re.compile(r"\b([A-Z]{4}0[A-Z0-9]{6})\b")
_EMAIL_RE = re.compile(r"\b([a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,})\b")
_UPI_RE = re.compile(r"\b([a-zA-Z0-9.\-_]{2,64}@[a-zA-Z0-9]{2,32})\b")
_PIN_RE = re.compile(r"(?<!\d)([1-9]\d{2}\s?\d{3})(?!\d)")
_BANK_ACCT_RE = re.compile(r"(?<!\d)(\d{9,18})(?!\d)")
_STUDENT_ID_RE = re.compile(
    r"(?<![A-Z0-9])((?=[A-Z0-9\-/]*\d)[A-Z]{1,6}[-/]?\d{2,10}(?:[-/]?[A-Z0-9]{1,6})*|\d{6,14})(?![A-Z0-9])"
)
_PASSPORT_RE = re.compile(r"\b([A-Z]{1,2}\d{6,8})\b")
_VOTER_ID_RE = re.compile(r"\b([A-Z]{3}\d{7})\b")
_API_KEY_RE = re.compile(r"\b((?:ghp|gho|ghu|ghs)_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|AKIA[0-9A-Z]{16}|AIza[0-9A-Za-z\-_]{30,}|sk_(?:live|test)_[0-9A-Za-z]{16,})\b")
_SECRET_CONTEXT_RE = re.compile(r"(?:api[_\s\-]?key|access[_\s\-]?token|secret[_\s\-]?key|bearer)\s*[:=]\s*['\"]?([A-Za-z0-9_\-\.]{12,})['\"]?", re.IGNORECASE)
_USERNAME_CONTEXT_RE = re.compile(
    r"(?:username|user[ \t]*name|handle|github)[ \t]*[:\n][ \t]*@?([a-zA-Z0-9][a-zA-Z0-9._\-]{2,30})\b",
    re.IGNORECASE,
)
_DATE_RE = re.compile(
    r"\b("
    r"\d{1,2}[/\-\.]\d{1,2}[/\-\.]\d{2,4}"
    r"|\d{4}[/\-\.]\d{1,2}[/\-\.]\d{1,2}"
    r"|(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*[ \t]+\d{1,2},?[ \t]+\d{4}"
    r"|\d{1,2}[ \t]+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*,?[ \t]+\d{4}"
    r")\b",
    re.IGNORECASE,
)

_UPI_HANDLES = {
    "upi", "okicici", "okaxis", "oksbi", "okhdfcbank", "ybl", "ibl", "axl",
    "paytm", "ptyes", "ptaxis", "pthdfc", "ptsbi", "sbi", "icici", "hdfcbank",
    "axisbank", "kotak", "indus", "federal", "barodampay", "apl", "rapl",
    "waicici", "wahdfcbank", "waaxis", "wasbi", "jio", "freecharge", "ikwik",
}

_PAN_CONTEXT_WORDS = {"pan", "permanent account", "income tax", "tax id", "pancard", "pan no"}
_AADHAAR_CONTEXT_WORDS = {"aadhaar", "aadhar", "uidai", "uid", "enrolment", "vid"}
_PIN_CONTEXT_WORDS = {
    "pin", "pincode", "pin code", "postal", "zip", "address", "addr",
    "delhi", "mumbai", "bengaluru", "bangalore", "chennai", "kolkata",
    "hyderabad", "pune", "ahmedabad", "jaipur", "lucknow", "india",
    "maharashtra", "karnataka", "tamil nadu", "uttar pradesh", "gujarat",
}
_BANK_CONTEXT_WORDS = {
    "account", "acct", "a/c", "ac no", "bank", "ifsc", "savings", "current",
    "beneficiary", "neft", "rtgs", "imps", "passbook",
}
_CARD_CONTEXT_WORDS = {
    "card", "credit", "debit", "visa", "mastercard", "rupay", "amex", "cvv", "expiry", "valid thru"
}
_UPI_CONTEXT_WORDS = {"upi", "vpa", "gpay", "google pay", "phonepe", "paytm", "bhim"}
_ENROLLMENT_CONTEXT_WORDS = {
    "enroll", "enrol", "enrollment", "enrolment", "batch", "usn", "prn", "matric"
}
_REGISTRATION_CONTEXT_WORDS = {"reg no", "reg.", "registration number", "registration no", "registration"}
_VOTER_CONTEXT_WORDS = {"voter", "epic", "election", "elector"}
_INSTITUTIONAL_EMAIL_DOMAINS = (".edu", ".ac.in", ".edu.in", ".edu.au", ".ac.uk")
_STUDENT_CONTEXT_WORDS = {
    "student id", "roll", "scholar", "admission", "adm no", "hall ticket", "university", "college", "student"
}
_RAILWAY_ID_CONTEXT_WORDS = {
    "railway", "irctc", "employee id", "emp id", "badge", "id no", "id:", "id #", "card no", "identity no", "uid"
}
_PASSPORT_CONTEXT_WORDS = {"passport", "travel document", "republic of india", "p<ind"}
_DOB_CONTEXT_WORDS = {"dob", "date of birth", "birth", "born"}
_DATE_CONTEXT_WORDS = {"valid", "validity", "expiry", "exp", "issued", "issue date", "valid thru"}


def _context_window(text: str, start: int, end: int, radius: int = 45) -> str:
    lo = max(0, start - radius)
    hi = min(len(text), end + radius)
    return text[lo:hi].lower()


def _has_context(window: str, keywords: set) -> bool:
    return any(kw in window for kw in keywords)


def _make_entity(
    entity: str,
    raw_value: str,
    start: int,
    end: int,
    confidence: float,
    source: str,
    validation: ValidationStatus,
    category: SensitivityCategory,
    note: Optional[str] = None,
) -> DetectionEntity:
    return DetectionEntity(
        id=f"det_{uuid.uuid4().hex[:10]}",
        entity=entity,
        masked_value=mask_sensitive_value(raw_value, entity),
        start=start,
        end=end,
        confidence=round(confidence, 4),
        source=source,  # type: ignore[arg-type]
        validation=validation,
        category=category,
        selected=False,
        note=note,
    )


def detect_indian_and_structured_pii(text: str) -> List[DetectionEntity]:
    """Run structured regex + checksum + contextual validators on input text."""
    if not text:
        return []

    results: List[DetectionEntity] = []

    # 1. Email & UPI (disambiguate @ handles and institutional emails)
    email_spans: List[Tuple[int, int]] = []
    for m in _EMAIL_RE.finditer(text):
        val = m.group(1)
        email_spans.append((m.start(1), m.end(1)))
        domain_part = val.split("@", 1)[1].lower()
        ent_lbl = (
            "INSTITUTIONAL_EMAIL"
            if any(domain_part.endswith(suf) for suf in _INSTITUTIONAL_EMAIL_DOMAINS)
            else "EMAIL"
        )
        results.append(
            _make_entity(
                entity=ent_lbl,
                raw_value=val,
                start=m.start(1),
                end=m.end(1),
                confidence=0.98,
                source="regex",
                validation="valid",
                category="Contact",
            )
        )

    for m in _UPI_RE.finditer(text):
        s, e = m.start(1), m.end(1)
        # Skip if already matched as a full email with TLD
        if any(es <= s and e <= ee for es, ee in email_spans):
            continue
        val = m.group(1)
        handle = val.split("@", 1)[1].lower()
        win = _context_window(text, s, e)
        if handle in _UPI_HANDLES or _has_context(win, _UPI_CONTEXT_WORDS):
            results.append(
                _make_entity(
                    entity="UPI_ID",
                    raw_value=val,
                    start=s,
                    end=e,
                    confidence=0.94 if handle in _UPI_HANDLES else 0.84,
                    source="regex",
                    validation="valid" if handle in _UPI_HANDLES else "contextual",
                    category="Financial",
                )
            )

    # 2. Credit / Debit Cards (Luhn checksum)
    card_spans: List[Tuple[int, int]] = []
    for m in _CARD_RE.finditer(text):
        raw = m.group(1)
        digits = re.sub(r"\D", "", raw)
        if not (13 <= len(digits) <= 19):
            continue
        if verify_luhn(digits):
            win = _context_window(text, m.start(1), m.end(1))
            has_ctx = _has_context(win, _CARD_CONTEXT_WORDS)
            conf = 0.97 if has_ctx else 0.86
            card_spans.append((m.start(1), m.end(1)))
            results.append(
                _make_entity(
                    entity="CREDIT_CARD",
                    raw_value=raw,
                    start=m.start(1),
                    end=m.end(1),
                    confidence=conf,
                    source="checksum",
                    validation="valid",
                    category="Financial",
                    note="Passed Luhn checksum validation",
                )
            )

    # 3. Aadhaar-like numbers (12 digits + Verhoeff checksum)
    aadhaar_spans: List[Tuple[int, int]] = []
    for m in _AADHAAR_RE.finditer(text):
        s, e = m.start(1), m.end(1)
        if any(cs <= s and e <= ce for cs, ce in card_spans):
            continue
        raw = m.group(1)
        digits = re.sub(r"\D", "", raw)
        if len(digits) != 12:
            continue
        win = _context_window(text, s, e)
        has_ctx = _has_context(win, _AADHAAR_CONTEXT_WORDS)
        is_spaced_4x3 = bool(re.fullmatch(r"\d{4}[ \t\-]\d{4}[ \t\-]\d{4}", raw.strip()))
        # Reject sequences of 3 four-digit years like "2024 2025 2026" unless explicit Aadhaar context
        chunks = re.findall(r"\d{4}", raw)
        if len(chunks) == 3 and all(c.startswith(("19", "20")) for c in chunks) and not has_ctx:
            continue
        verhoeff_ok = digits[0] not in {"0", "1"} and verify_verhoeff(digits)
        if verhoeff_ok:
            aadhaar_spans.append((s, e))
            results.append(
                _make_entity(
                    entity="AADHAAR",
                    raw_value=raw,
                    start=s,
                    end=e,
                    confidence=0.96 if has_ctx else 0.85,
                    source="checksum",
                    validation="valid",
                    category="Government ID",
                    note="Passed Verhoeff checksum (does not prove real-world issuance)",
                )
            )
        elif has_ctx or is_spaced_4x3:
            aadhaar_spans.append((s, e))
            results.append(
                _make_entity(
                    entity="AADHAAR",
                    raw_value=raw,
                    start=s,
                    end=e,
                    confidence=0.74 if has_ctx else 0.68,
                    source="regex",
                    validation="invalid",
                    category="Government ID",
                    note="Matched 12-digit Aadhaar format/context but failed Verhoeff checksum",
                )
            )

    # 4. PAN-like identifiers
    seen_pan_spans: set = set()
    for pattern, strict in ((_PAN_RE, True), (_PAN_RELAXED_RE, False)):
        for m in pattern.finditer(text):
            s, e = m.start(1), m.end(1)
            if (s, e) in seen_pan_spans:
                continue
            win = _context_window(text, s, e)
            has_ctx = _has_context(win, _PAN_CONTEXT_WORDS)
            if not strict and not has_ctx:
                continue
            seen_pan_spans.add((s, e))
            results.append(
                _make_entity(
                    entity="PAN",
                    raw_value=m.group(1),
                    start=s,
                    end=e,
                    confidence=0.95 if has_ctx else 0.78,
                    source="regex",
                    validation="valid" if has_ctx else "contextual",
                    category="Government ID",
                )
            )

    # 5. IFSC codes
    for m in _IFSC_RE.finditer(text):
        results.append(
            _make_entity(
                entity="IFSC",
                raw_value=m.group(1),
                start=m.start(1),
                end=m.end(1),
                confidence=0.93,
                source="regex",
                validation="valid",
                category="Financial",
            )
        )

    # 6. Indian Phone Numbers
    phone_spans: List[Tuple[int, int]] = []
    for m in _IN_PHONE_RE.finditer(text):
        s, e = m.start(0), m.end(0)
        if any(cs <= s and e <= ce for cs, ce in card_spans + aadhaar_spans):
            continue
        raw = m.group(0).strip()
        digits = re.sub(r"\D", "", raw)
        if len(digits) == 10 and digits[0] in "6789":
            valid_fmt = True
        elif len(digits) == 12 and digits.startswith("91") and digits[2] in "6789":
            valid_fmt = True
        elif len(digits) == 11 and digits.startswith("0") and digits[1] in "6789":
            valid_fmt = True
        else:
            valid_fmt = False
        if valid_fmt:
            phone_spans.append((s, e))
            results.append(
                _make_entity(
                    entity="PHONE",
                    raw_value=raw,
                    start=s,
                    end=e,
                    confidence=0.94,
                    source="regex",
                    validation="valid",
                    category="Contact",
                )
            )

    # 7. Bank Account Numbers (strictly requires banking context)
    for m in _BANK_ACCT_RE.finditer(text):
        s, e = m.start(1), m.end(1)
        if any(os <= s and e <= oe for os, oe in card_spans + aadhaar_spans + phone_spans):
            continue
        win = _context_window(text, s, e, radius=55)
        if _has_context(win, _BANK_CONTEXT_WORDS):
            results.append(
                _make_entity(
                    entity="BANK_ACCOUNT",
                    raw_value=m.group(1),
                    start=s,
                    end=e,
                    confidence=0.88,
                    source="regex",
                    validation="contextual",
                    category="Financial",
                )
            )

    # 8. Indian PIN codes (requires address/PIN context)
    for m in _PIN_RE.finditer(text):
        s, e = m.start(1), m.end(1)
        if any(os <= s and e <= oe for os, oe in card_spans + aadhaar_spans + phone_spans):
            continue
        win = _context_window(text, s, e, radius=55)
        if _has_context(win, _PIN_CONTEXT_WORDS):
            results.append(
                _make_entity(
                    entity="PIN_CODE",
                    raw_value=m.group(1),
                    start=s,
                    end=e,
                    confidence=0.85,
                    source="regex",
                    validation="contextual",
                    category="Location",
                )
            )

    # 9. Passport numbers (context-gated)
    occupied_spans = [(r.start, r.end) for r in results]
    for m in _PASSPORT_RE.finditer(text):
        s, e = m.start(1), m.end(1)
        if any(os <= s and e <= oe for os, oe in occupied_spans):
            continue
        win = _context_window(text, s, e, radius=55)
        if _has_context(win, _PASSPORT_CONTEXT_WORDS):
            occupied_spans.append((s, e))
            results.append(
                _make_entity(
                    entity="PASSPORT",
                    raw_value=m.group(1),
                    start=s,
                    end=e,
                    confidence=0.92,
                    source="regex",
                    validation="contextual",
                    category="Government ID",
                )
            )

    # 10. Student / Enrollment / Institutional Identification Numbers (context-gated)
    for m in _STUDENT_ID_RE.finditer(text):
        s, e = m.start(1), m.end(1)
        if any(os <= s and e <= oe for os, oe in occupied_spans):
            continue
        raw = m.group(1)
        if len(raw) < 5:
            continue
        win = _context_window(text, s, e, radius=65)
        if _has_context(win, _REGISTRATION_CONTEXT_WORDS):
            ent_name = "REGISTRATION_NUMBER"
        elif _has_context(win, _ENROLLMENT_CONTEXT_WORDS):
            ent_name = "ENROLLMENT_NUMBER"
        elif _has_context(win, _STUDENT_CONTEXT_WORDS):
            ent_name = "STUDENT_ID"
        elif _has_context(win, _RAILWAY_ID_CONTEXT_WORDS):
            ent_name = "IDENTIFICATION_NUMBER"
        else:
            continue
        occupied_spans.append((s, e))
        results.append(
            _make_entity(
                entity=ent_name,
                raw_value=raw,
                start=s,
                end=e,
                confidence=0.90,
                source="regex",
                validation="contextual",
                category="Government ID",
                note=f"Matched {ent_name.lower().replace('_', ' ')} context",
            )
        )

    # 11. Date of Birth & Document Validity Dates (context-gated)
    for m in _DATE_RE.finditer(text):
        s, e = m.start(1), m.end(1)
        if any(os <= s and e <= oe for os, oe in occupied_spans):
            continue
        near_left = text[max(0, s - 22) : s].lower()
        win = _context_window(text, s, e, radius=40)
        if _has_context(near_left, _DOB_CONTEXT_WORDS) or (
            not _has_context(near_left, _DATE_CONTEXT_WORDS) and _has_context(win, _DOB_CONTEXT_WORDS)
        ):
            results.append(
                _make_entity(
                    entity="DATE_OF_BIRTH",
                    raw_value=m.group(1),
                    start=s,
                    end=e,
                    confidence=0.92,
                    source="regex",
                    validation="contextual",
                    category="Personal",
                )
            )
        elif _has_context(win, _DATE_CONTEXT_WORDS):
            results.append(
                _make_entity(
                    entity="DATE",
                    raw_value=m.group(1),
                    start=s,
                    end=e,
                    confidence=0.88,
                    source="regex",
                    validation="contextual",
                    category="Personal",
                )
            )

    # 12. Voter ID (context-gated)
    for m in _VOTER_ID_RE.finditer(text):
        s, e = m.start(1), m.end(1)
        if any(os <= s and e <= oe for os, oe in occupied_spans):
            continue
        win = _context_window(text, s, e, radius=50)
        if _has_context(win, _VOTER_CONTEXT_WORDS):
            occupied_spans.append((s, e))
            results.append(
                _make_entity(
                    entity="VOTER_ID",
                    raw_value=m.group(1),
                    start=s,
                    end=e,
                    confidence=0.91,
                    source="regex",
                    validation="contextual",
                    category="Government ID",
                )
            )

    # 13. API Keys, Access Tokens & Secret Keys
    for m in _API_KEY_RE.finditer(text):
        s, e = m.start(1), m.end(1)
        occupied_spans.append((s, e))
        results.append(
            _make_entity(
                entity="API_KEY",
                raw_value=m.group(1),
                start=s,
                end=e,
                confidence=0.96,
                source="regex",
                validation="valid",
                category="Credentials",
            )
        )

    for m in _SECRET_CONTEXT_RE.finditer(text):
        s, e = m.start(1), m.end(1)
        if any(os <= s and e <= oe for os, oe in occupied_spans):
            continue
        low_prefix = text[m.start(0) : s].lower()
        ent_lbl = (
            "ACCESS_TOKEN"
            if "token" in low_prefix or "bearer" in low_prefix
            else ("SECRET_KEY" if "secret" in low_prefix else "API_KEY")
        )
        results.append(
            _make_entity(
                entity=ent_lbl,
                raw_value=m.group(1),
                start=s,
                end=e,
                confidence=0.92,
                source="regex",
                validation="contextual",
                category="Credentials",
            )
        )

    # 14. Contextual Usernames / Handles
    for m in _USERNAME_CONTEXT_RE.finditer(text):
        s, e = m.start(1), m.end(1)
        if any(os <= s and e <= oe for os, oe in occupied_spans):
            continue
        occupied_spans.append((s, e))
        results.append(
            _make_entity(
                entity="USERNAME",
                raw_value=m.group(1),
                start=s,
                end=e,
                confidence=0.88,
                source="regex",
                validation="contextual",
                category="Credentials",
            )
        )

    return results
