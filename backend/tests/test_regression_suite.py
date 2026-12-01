"""Comprehensive regression & QA suite for Raksha AI (Text, Documents A-F, Visual, Risk, Rotation/Blur)."""

import io
import json
import numpy as np
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from app.main import app
from app.services.bert_ner import _snap_to_word_boundaries, bert_pii_service
from app.services.hybrid_detector import hybrid_detector
from app.services.risk_scorer import compute_risk_assessment
from app.services.text_redactor import redact_selected_text
from app.schemas.pii import RedactionSpan


client = TestClient(app)


def _get_font(size: int = 26):
    try:
        return ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", size)
    except Exception:
        return ImageFont.load_default()


def _draw_barcode(draw: ImageDraw.ImageDraw, x0: int, y0: int, width: int, height: int) -> None:
    widths = [4, 2, 6, 3, 2, 5, 4, 2, 3, 6, 2, 4, 5, 2, 3, 4, 2, 6, 3, 2, 5, 2, 4, 3, 6, 2, 4, 2, 5, 3]
    cx = x0
    idx = 0
    while cx < x0 + width:
        w = widths[idx % len(widths)]
        if cx + w > x0 + width:
            break
        if idx % 2 == 0:
            draw.rectangle([cx, y0, cx + w - 1, y0 + height], fill=(0, 0, 0))
        cx += w
        idx += 1


# --- 1. Text Regression & Word-Boundary Tests ---

def test_word_boundary_snap_prevents_partial_name_leak():
    text = "Name: sumit"
    # Simulate BERT predicting only '##it' [9:11] or 'sum' [6:9]
    s1, e1 = _snap_to_word_boundaries(text, 9, 11)
    assert text[s1:e1] == "sumit"
    s2, e2 = _snap_to_word_boundaries(text, 6, 9)
    assert text[s2:e2] == "sumit"

    res = redact_selected_text(text, [RedactionSpan(entity="PERSON", start=s1, end=e1)])
    assert res.sanitized_text == "Name: [PERSON REDACTED]"
    assert "sum" not in res.sanitized_text
    assert res.validation_passed is True


def test_text_multilingual_false_positives_and_risk():
    # Ordinary text with capitalized words and a normal number should not trigger Aadhaar/PAN/StudentID
    benign = "The Quick Brown Fox jumps over 12345 lazy dogs in the park."
    benign_res = hybrid_detector.detect_text(benign)
    assert all(d.entity not in {"AADHAAR", "PAN", "STUDENT_ID", "PASSPORT"} for d in benign_res.detections)

    # Hindi + English mixed PII text
    mixed = "मेरा नाम Rahul Sharma है, DOB: 15/08/1995, Email: rahul@example.com, Phone: 9876543210"
    mixed_res = hybrid_detector.detect_text(mixed)
    ents = {d.entity for d in mixed_res.detections}
    assert {"EMAIL", "PHONE", "DATE_OF_BIRTH"}.issubset(ents)
    assert mixed_res.risk_assessment is not None
    assert mixed_res.risk_assessment.level in {"Medium", "High", "Critical"}


# --- 2. Document Image Regression Tests (A-F) ---

def test_doc_a_aadhaar_style_card():
    img = Image.new("RGB", (900, 480), (255, 255, 255))
    d = ImageDraw.Draw(img)
    f = _get_font(26)
    d.text((40, 40), "GOVERNMENT OF INDIA - AADHAAR", fill=(0, 0, 0), font=f)
    d.text((40, 110), "Name: Sakhi Kushwah", fill=(0, 0, 0), font=f)
    d.text((40, 170), "Address: 42 MG Road, Bengaluru", fill=(0, 0, 0), font=f)
    d.text((40, 230), "Aadhaar No: 1234 5678 9012", fill=(0, 0, 0), font=f)
    buf = io.BytesIO()
    img.save(buf, format="PNG")

    det = client.post("/api/v1/image/detect", files={"file": ("aadhaar.png", buf.getvalue(), "image/png")})
    assert det.status_code == 200
    dets = det.json()["detections"]
    ents = {x["entity"] for x in dets}
    assert "AADHAAR" in ents

    boxes = [{"x": x["bbox"]["x"], "y": x["bbox"]["y"], "width": x["bbox"]["width"], "height": x["bbox"]["height"]} for x in dets if x.get("bbox")]
    red = client.post(
        "/api/v1/image/redact",
        files={"file": ("aadhaar.png", buf.getvalue(), "image/png")},
        data={"boxes": json.dumps(boxes), "require_face_redaction": "false"},
    )
    assert red.status_code == 200
    assert red.json()["verification"]["passed"] is True


def test_doc_b_university_id_with_barcode_and_fail_closed():
    img = Image.new("RGB", (960, 540), (255, 255, 255))
    d = ImageDraw.Draw(img)
    f = _get_font(28)
    d.text((40, 30), "UNIVERSITY STUDENT ID", fill=(0, 0, 0), font=f)
    d.text((40, 100), "Enrollment No: BT21CSE042", fill=(0, 0, 0), font=f)
    d.text((40, 170), "DOB: 15/08/2003", fill=(0, 0, 0), font=f)
    d.text((40, 240), "Phone: 9876543210", fill=(0, 0, 0), font=f)
    _draw_barcode(d, 40, 380, 340, 85)
    buf = io.BytesIO()
    img.save(buf, format="PNG")

    det = client.post("/api/v1/image/detect", files={"file": ("uni.png", buf.getvalue(), "image/png")}).json()
    dets = det["detections"]
    ents = {x["entity"] for x in dets}
    assert "ENROLLMENT_NUMBER" in ents
    assert "BARCODE" in ents
    assert "DATE_OF_BIRTH" in ents
    assert "PHONE" in ents

    # Partial redaction (omit BARCODE) -> must fail verification
    partial_boxes = [{"x": x["bbox"]["x"], "y": x["bbox"]["y"], "width": x["bbox"]["width"], "height": x["bbox"]["height"]} for x in dets if x.get("bbox") and x["entity"] != "BARCODE"]
    p_res = client.post("/api/v1/image/redact", files={"file": ("uni.png", buf.getvalue(), "image/png")}, data={"boxes": json.dumps(partial_boxes)}).json()
    assert p_res["verification"]["passed"] is False
    assert "failed" in p_res["verification"]["checks"]["qr_barcode"]


def test_doc_c_pan_and_d_railway_and_e_passport():
    # PAN-style
    pan_res = hybrid_detector.detect_text("INCOME TAX PAN: ABCDE1234F | Name: Rahul Sharma | DOB: 15/08/1995")
    pan_ents = {d.entity for d in pan_res.detections}
    assert {"PAN", "DATE_OF_BIRTH"}.issubset(pan_ents)

    # Railway ID-style
    rly_res = hybrid_detector.detect_text("INDIAN RAILWAYS ID No: RLY20241234 | DOB: 10/05/1990 | Valid Thru: 31/12/2028")
    rly_ents = {d.entity for d in rly_res.detections}
    assert {"IDENTIFICATION_NUMBER", "DATE_OF_BIRTH", "DATE"}.issubset(rly_ents)

    # Passport-style
    pass_res = hybrid_detector.detect_text("REPUBLIC OF INDIA PASSPORT No: K1234567 | DOB: 12/03/1992 | Valid: 11/03/2032")
    pass_ents = {d.entity for d in pass_res.detections}
    assert {"PASSPORT", "DATE_OF_BIRTH", "DATE"}.issubset(pass_ents)


def test_doc_f_rotated_and_blurred_image_ocr():
    img = Image.new("RGB", (800, 260), (255, 255, 255))
    d = ImageDraw.Draw(img)
    f = _get_font(28)
    d.text((40, 60), "Email: rahul@example.com", fill=(0, 0, 0), font=f)
    d.text((40, 140), "PAN: ABCDE1234F", fill=(0, 0, 0), font=f)

    # Mild blur
    blurred = img.filter(ImageFilter.GaussianBlur(radius=0.8))
    buf = io.BytesIO()
    blurred.save(buf, format="PNG")
    res_blur = client.post("/api/v1/image/detect", files={"file": ("blur.png", buf.getvalue(), "image/png")})
    assert res_blur.status_code == 200
    assert len(res_blur.json()["detections"]) >= 1

    # 90-degree rotated image
    rot = img.rotate(90, expand=True)
    buf_rot = io.BytesIO()
    rot.save(buf_rot, format="PNG")
    res_rot = client.post("/api/v1/image/detect", files={"file": ("rot.png", buf_rot.getvalue(), "image/png")})
    assert res_rot.status_code == 200
    assert len(res_rot.json()["detections"]) >= 1


def test_organization_university_not_misclassified_as_person():
    text = (
        "Student Rahul Sharma studies at Lovely Professional University, Phagwara, Punjab. "
        "Enrollment No: BT21CSE042. Email: rahul@example.com. Sign In | Privacy Policy."
    )
    res = hybrid_detector.detect_text(text)
    orgs = [text[d.start : d.end] for d in res.detections if d.entity == "ORGANIZATION"]
    persons = [text[d.start : d.end] for d in res.detections if d.entity == "PERSON"]
    assert "Lovely Professional University" in orgs
    assert all("Lovely" not in p and "University" not in p for p in persons)
    assert any(d.entity == "ENROLLMENT_NUMBER" for d in res.detections)
    assert any(d.entity == "EMAIL" for d in res.detections)


def test_google_leetcode_github_false_positive_fixes():
    bert_pii_service.load()
    # Google Account: full name, DOB, no COUNTRY on "English (United States)"
    google_txt = "Basic info\nName\nSumit Yadav\nBirthday\nAugust 15, 1995\nLanguage\nEnglish (United States)\nEmail\nsumit@example.com"
    g_res = hybrid_detector.detect_text(google_txt)
    g_ents = [(d.entity, google_txt[d.start : d.end]) for d in g_res.detections]
    assert ("PERSON", "Sumit Yadav") in g_ents
    assert ("DATE_OF_BIRTH", "August 15, 1995") in g_ents
    assert ("EMAIL", "sumit@example.com") in g_ents
    assert all(val != "United States" for _, val in g_ents)

    # LeetCode: stats & UI tabs must not be SOCIALNUMBER or ORGANIZATION
    lc_txt = "Solved Problems\n67/979\n47/2154\n4/128\n2/995\nSubmissions\nList\nSolutions\nDiscuss"
    lc_res = hybrid_detector.detect_text(lc_txt)
    assert len(lc_res.detections) == 0

    # GitHub: years 2024/2025/2026 must not be AADHAAR; contextual username detected
    gh_txt = "Username: sumit-yadav\nRepositories 24\n2024\n2025\n2026\n450 contributions"
    gh_res = hybrid_detector.detect_text(gh_txt)
    gh_ents = [(d.entity, gh_txt[d.start : d.end]) for d in gh_res.detections]
    assert ("USERNAME", "sumit-yadav") in gh_ents
    assert all(ent != "AADHAAR" for ent, _ in gh_ents)
