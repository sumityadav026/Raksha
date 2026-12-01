"""Tests for selective text redaction, OCR bounding-box mapping, and irreversible pixel redaction."""

import io
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from app.schemas.pii import OCRWord, RedactionSpan
from app.services.image_redactor import redact_image_pixels
from app.services.ocr_service import extract_ocr_with_boxes, map_span_to_bounding_box
from app.services.text_redactor import redact_selected_text


def test_selective_text_redaction_preserves_unselected_and_offsets():
    text = "My name is Rahul Sharma. My email is rahul@example.com and my phone number is 9876543210."
    email_start = text.index("rahul@example.com")
    email_end = email_start + len("rahul@example.com")
    phone_start = text.index("9876543210")
    phone_end = phone_start + len("9876543210")

    # Select only EMAIL and PHONE, leave PERSON unselected
    res = redact_selected_text(
        text,
        [
            RedactionSpan(entity="EMAIL", start=email_start, end=email_end),
            RedactionSpan(entity="PHONE", start=phone_start, end=phone_end),
        ],
    )
    assert res.redacted_count == 2
    assert res.sanitized_text == (
        "My name is Rahul Sharma. My email is [EMAIL REDACTED] and my phone number is [PHONE REDACTED]."
    )


def test_text_redaction_unicode_repeated_and_overlapping():
    text = "Contact: rahul@example.com / rahul@example.com — नमस्ते!"
    s1 = text.index("rahul@example.com")
    e1 = s1 + len("rahul@example.com")
    s2 = text.rindex("rahul@example.com")
    e2 = s2 + len("rahul@example.com")

    res = redact_selected_text(
        text,
        [
            RedactionSpan(entity="EMAIL", start=s1, end=e1),
            RedactionSpan(entity="EMAIL", start=s2, end=e2),
        ],
    )
    assert res.sanitized_text == "Contact: [EMAIL REDACTED] / [EMAIL REDACTED] — नमस्ते!"

    # Empty text
    empty_res = redact_selected_text("", [])
    assert empty_res.sanitized_text == ""
    assert empty_res.redacted_count == 0


def test_partial_word_bounding_box_mapping():
    words = [
        OCRWord(
            index=0,
            text="Email:rahul@example.com",
            x=100,
            y=50,
            width=230,
            height=20,
            confidence=0.95,
            char_start=0,
            char_end=23,
        )
    ]
    # Span for "rahul@example.com" -> [6, 23)
    bbox = map_span_to_bounding_box(6, 23, words, 800, 600, padding=0)
    assert bbox is not None
    assert bbox.mapping_ambiguous is True
    assert bbox.x > 100
    assert bbox.x + bbox.width <= 330


def test_synthetic_image_ocr_pixel_redaction_and_exif_strip():
    # Create a synthetic white image with high-contrast text and fake EXIF metadata
    img = Image.new("RGB", (900, 320), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 28)
    except Exception:
        font = ImageFont.load_default()

    draw.text((40, 40), "Name: Rahul Sharma", fill=(0, 0, 0), font=font)
    draw.text((40, 110), "Email: rahul@example.com", fill=(0, 0, 0), font=font)
    draw.text((40, 180), "PAN: ABCDE1234F", fill=(0, 0, 0), font=font)

    exif = Image.Exif()
    exif[0x010F] = "TestCameraMaker"  # Make tag
    buf = io.BytesIO()
    img.save(buf, format="JPEG", exif=exif.tobytes(), quality=95)
    orig_bytes = buf.getvalue()

    ocr_res = extract_ocr_with_boxes(orig_bytes)
    assert "rahul@example.com" in ocr_res.full_text.lower() or "ABCDE1234F" in ocr_res.full_text

    # Locate email span in OCR text and map to bbox
    idx = ocr_res.full_text.lower().find("rahul@example.com")
    assert idx != -1
    bbox = map_span_to_bounding_box(
        idx, idx + len("rahul@example.com"), ocr_res.words, ocr_res.image_width, ocr_res.image_height
    )
    assert bbox is not None

    # Irreversibly redact that box
    redacted_bytes, mime, exif_stripped = redact_image_pixels(
        orig_bytes,
        boxes=[{"x": bbox.x, "y": bbox.y, "width": bbox.width, "height": bbox.height}],
        fill_color="#000000",
        output_mime="image/png",
    )
    assert exif_stripped is True
    assert mime == "image/png"

    # Verify EXIF stripped and pixels in redacted box are purely black (0, 0, 0)
    with Image.open(io.BytesIO(redacted_bytes)) as red_img:
        assert len(red_img.getexif()) == 0
        arr = np.array(red_img)
        region = arr[bbox.y : bbox.y + bbox.height, bbox.x : bbox.x + bbox.width]
        assert np.all(region == 0), "Original pixel values must be completely overwritten"

    # Second-pass OCR must not recover the redacted email
    ocr_after = extract_ocr_with_boxes(redacted_bytes)
    assert "rahul@example.com" not in ocr_after.full_text.lower()
