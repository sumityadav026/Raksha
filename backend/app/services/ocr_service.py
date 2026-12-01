"""Tesseract OCR extraction with contrast/resolution preprocessing and span-to-bbox mapping."""

import io
import time
from typing import List, Optional, Tuple

import cv2
import numpy as np
import pytesseract
from PIL import Image, ImageOps

from app.schemas.pii import BoundingBox, ImageOCRResponse, OCRWord


def is_tesseract_available() -> Tuple[bool, Optional[str]]:
    """Check whether Tesseract binary is installed and callable."""
    try:
        version = str(pytesseract.get_tesseract_version())
        return True, version
    except Exception:
        return False, None


def _get_ocr_lang() -> str:
    """Use eng+hin if Hindi traineddata is installed, otherwise fall back to eng."""
    try:
        langs = set(pytesseract.get_languages(config=""))
        if "hin" in langs and "eng" in langs:
            return "eng+hin"
    except Exception:
        pass
    return "eng"


def _preprocess_for_ocr(rgb: np.ndarray) -> Tuple[np.ndarray, float]:
    """Enhance contrast (CLAHE) and upscale small images for better OCR under blur/shadows."""
    h, w = rgb.shape[:2]
    scale = 1.0
    max_dim = max(h, w)
    if max_dim < 1200:
        scale = min(2.5, 1400.0 / max(1, max_dim))
        new_w = max(1, int(round(w * scale)))
        new_h = max(1, int(round(h * scale)))
        rgb_scaled = cv2.resize(rgb, (new_w, new_h), interpolation=cv2.INTER_CUBIC)
    else:
        rgb_scaled = rgb

    gray = cv2.cvtColor(rgb_scaled, cv2.COLOR_RGB2GRAY)
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    enhanced = clahe.apply(gray)
    # Mild unsharp mask to improve blurry text edges
    blur = cv2.GaussianBlur(enhanced, (0, 0), 1.5)
    sharpened = cv2.addWeighted(enhanced, 1.35, blur, -0.35, 0)
    return sharpened, scale


def _detect_osd_rotation(gray: np.ndarray) -> int:
    """Detect 90/180/270 degree orientation via Tesseract OSD if enough text is present."""
    try:
        osd = pytesseract.image_to_osd(gray, output_type=pytesseract.Output.DICT)
        rot = int(osd.get("rotate", 0))
        if rot in (90, 180, 270):
            return rot
    except Exception:
        pass
    return 0


def _inverse_rotate_box(
    x: int, y: int, w: int, h: int, rot_deg: int, orig_w: int, orig_h: int
) -> Tuple[int, int, int, int]:
    """Map bounding box from rotated OCR image back to original image coordinates."""
    if rot_deg == 90:
        # Clockwise 90 deg was applied: (x', y') -> orig (y', orig_h - x' - w')
        nx = y
        ny = orig_h - (x + w)
        return max(0, nx), max(0, ny), max(1, h), max(1, w)
    if rot_deg == 180:
        nx = orig_w - (x + w)
        ny = orig_h - (y + h)
        return max(0, nx), max(0, ny), max(1, w), max(1, h)
    if rot_deg == 270:
        # Clockwise 270 deg was applied: (x', y') -> orig (orig_w - y' - h', x')
        nx = orig_w - (y + h)
        ny = x
        return max(0, nx), max(0, ny), max(1, h), max(1, w)
    return x, y, w, h


def extract_ocr_with_boxes(image_bytes: bytes) -> ImageOCRResponse:
    """Run Tesseract OCR on image bytes and preserve word-level coordinates and char offsets."""
    t0 = time.perf_counter()

    with Image.open(io.BytesIO(image_bytes)) as img:
        img = ImageOps.exif_transpose(img)
        if img.mode != "RGB":
            img = img.convert("RGB")
        width, height = img.size
        rgb = np.array(img, dtype=np.uint8)

    preprocessed, scale = _preprocess_for_ocr(rgb)

    rot_deg = _detect_osd_rotation(preprocessed)
    ocr_input = preprocessed
    if rot_deg == 90:
        ocr_input = cv2.rotate(preprocessed, cv2.ROTATE_90_CLOCKWISE)
    elif rot_deg == 180:
        ocr_input = cv2.rotate(preprocessed, cv2.ROTATE_180)
    elif rot_deg == 270:
        ocr_input = cv2.rotate(preprocessed, cv2.ROTATE_90_COUNTERCLOCKWISE)

    lang = _get_ocr_lang()
    data = pytesseract.image_to_data(
        ocr_input,
        lang=lang,
        output_type=pytesseract.Output.DICT,
        config="--psm 3",
    )

    words: List[OCRWord] = []
    text_parts: List[str] = []
    cursor = 0
    prev_line_key: Optional[Tuple[int, int, int]] = None

    n = len(data["text"])
    for i in range(n):
        raw_word = (data["text"][i] or "").strip()
        if not raw_word:
            continue

        try:
            conf_val = float(data["conf"][i])
        except (TypeError, ValueError):
            conf_val = 0.0
        if conf_val < 0:
            conf_val = 0.0

        block_num = int(data["block_num"][i])
        par_num = int(data["par_num"][i])
        line_num = int(data["line_num"][i])
        line_key = (block_num, par_num, line_num)

        if text_parts:
            sep = "\n" if (prev_line_key is not None and line_key != prev_line_key) else " "
            text_parts.append(sep)
            cursor += len(sep)

        char_start = cursor
        text_parts.append(raw_word)
        cursor += len(raw_word)
        char_end = cursor

        rx = int(round(int(data["left"][i]) / scale))
        ry = int(round(int(data["top"][i]) / scale))
        rw = max(1, int(round(int(data["width"][i]) / scale)))
        rh = max(1, int(round(int(data["height"][i]) / scale)))

        x, y, w, h = _inverse_rotate_box(rx, ry, rw, rh, rot_deg, width, height)

        x = max(0, min(x, max(0, width - 1)))
        y = max(0, min(y, max(0, height - 1)))
        w = min(w, width - x)
        h = min(h, height - y)

        words.append(
            OCRWord(
                index=len(words),
                text=raw_word,
                x=x,
                y=y,
                width=max(1, w),
                height=max(1, h),
                confidence=round(min(1.0, conf_val / 100.0), 4),
                char_start=char_start,
                char_end=char_end,
                line_num=line_num,
                block_num=block_num,
            )
        )
        prev_line_key = line_key

    full_text = "".join(text_parts)
    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)

    return ImageOCRResponse(
        full_text=full_text,
        words=words,
        image_width=width,
        image_height=height,
        ocr_engine=f"tesseract ({lang})",
        processing_time_ms=elapsed_ms,
    )


def map_span_to_bounding_box(
    span_start: int,
    span_end: int,
    words: List[OCRWord],
    image_width: int,
    image_height: int,
    padding: Optional[int] = None,
) -> Optional[BoundingBox]:
    """Map a character span [span_start, span_end) to the union bounding box of overlapping OCR words."""
    overlapping: List[OCRWord] = []
    for w in words:
        if w.char_end > span_start and w.char_start < span_end:
            overlapping.append(w)

    if not overlapping:
        return None

    ambiguous = False
    boxes: List[Tuple[int, int, int, int]] = []

    for w in overlapping:
        wx1, wy1 = w.x, w.y
        wx2, wy2 = w.x + w.width, w.y + w.height
        word_len = max(1, w.char_end - w.char_start)

        overlap_start = max(span_start, w.char_start)
        overlap_end = min(span_end, w.char_end)
        if (overlap_start > w.char_start or overlap_end < w.char_end) and word_len > 1:
            rel_start = (overlap_start - w.char_start) / word_len
            rel_end = (overlap_end - w.char_start) / word_len
            interp_x1 = int(round(wx1 + rel_start * w.width))
            interp_x2 = int(round(wx1 + rel_end * w.width))
            if interp_x2 > interp_x1:
                wx1, wx2 = interp_x1, interp_x2
            ambiguous = True

        boxes.append((wx1, wy1, wx2, wy2))

    raw_min_x = min(b[0] for b in boxes)
    raw_min_y = min(b[1] for b in boxes)
    raw_max_x = max(b[2] for b in boxes)
    raw_max_y = max(b[3] for b in boxes)
    box_h = max(1, raw_max_y - raw_min_y)

    if padding is None:
        pad_x = max(8, int(round(box_h * 0.28)))
        pad_y = max(5, int(round(box_h * 0.20)))
    else:
        pad_x = padding
        pad_y = padding

    min_x = max(0, raw_min_x - pad_x)
    min_y = max(0, raw_min_y - pad_y)
    max_x = min(image_width, raw_max_x + pad_x)
    max_y = min(image_height, raw_max_y + pad_y)

    return BoundingBox(
        x=min_x,
        y=min_y,
        width=max(1, max_x - min_x),
        height=max(1, max_y - min_y),
        word_indices=[w.index for w in overlapping],
        mapping_ambiguous=ambiguous,
    )
