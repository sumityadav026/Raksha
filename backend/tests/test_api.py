"""End-to-end FastAPI integration and security tests for Raksha."""

import io
import json
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw, ImageFont

from app.main import app


client = TestClient(app)


def test_health_and_model_status():
    r = client.get("/api/v1/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"
    assert r.json()["local_only"] is True

    m = client.get("/api/v1/model/status")
    assert m.status_code == 200
    data = m.json()
    assert data["ocr_available"] is True
    assert data["indian_validators_active"] is True
    assert "AADHAAR" in data["supported_entities"]


def test_unauthorized_origin_blocked():
    r = client.get("/api/v1/health", headers={"Origin": "https://evil-site.example.com"})
    assert r.status_code == 403


def test_text_detect_and_selective_redact_flow():
    text = "Reach Rahul at rahul@example.com or 9876543210, PAN ABCDE1234F."
    d_res = client.post("/api/v1/text/detect", json={"text": text})
    assert d_res.status_code == 200
    dets = d_res.json()["detections"]
    assert len(dets) >= 3

    # Select only EMAIL
    email_det = next(d for d in dets if d["entity"] == "EMAIL")
    r_res = client.post(
        "/api/v1/text/redact",
        json={
            "text": text,
            "selected_spans": [
                {
                    "id": email_det["id"],
                    "entity": email_det["entity"],
                    "start": email_det["start"],
                    "end": email_det["end"],
                }
            ],
        },
    )
    assert r_res.status_code == 200
    sanitized = r_res.json()["sanitized_text"]
    assert "[EMAIL REDACTED]" in sanitized
    assert "9876543210" in sanitized
    assert "ABCDE1234F" in sanitized


def test_image_detect_redact_and_verify_flow():
    img = Image.new("RGB", (800, 260), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 28)
    except Exception:
        font = ImageFont.load_default()
    draw.text((40, 60), "Email: rahul@example.com", fill=(0, 0, 0), font=font)
    draw.text((40, 140), "PAN: ABCDE1234F", fill=(0, 0, 0), font=font)

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    png_bytes = buf.getvalue()

    det_res = client.post(
        "/api/v1/image/detect",
        files={"file": ("test.png", png_bytes, "image/png")},
    )
    assert det_res.status_code == 200
    dets = det_res.json()["detections"]
    assert len(dets) >= 1

    boxes = [
        {
            "x": d["bbox"]["x"],
            "y": d["bbox"]["y"],
            "width": d["bbox"]["width"],
            "height": d["bbox"]["height"],
        }
        for d in dets
        if d.get("bbox")
    ]
    red_res = client.post(
        "/api/v1/image/redact",
        files={"file": ("test.png", png_bytes, "image/png")},
        data={"boxes": json.dumps(boxes), "fill_color": "#000000"},
    )
    assert red_res.status_code == 200
    body = red_res.json()
    assert body["exif_stripped"] is True
    assert body["redacted_regions_count"] == len(boxes)
    assert body["verification"]["passed"] is True


def test_unsupported_mime_rejected():
    r = client.post(
        "/api/v1/image/detect",
        files={"file": ("bad.txt", b"not an image", "text/plain")},
    )
    assert r.status_code == 415
