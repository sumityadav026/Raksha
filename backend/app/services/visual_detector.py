"""Visual PII detection for faces, 1D barcodes, and QR codes using OpenCV."""

import io
import uuid
from typing import List, Tuple

import cv2
import numpy as np
from PIL import Image, ImageOps

from app.schemas.pii import BoundingBox, DetectionEntity


_FACE_CASCADE_PRIMARY = (
    cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    if hasattr(cv2, "CascadeClassifier")
    else None
)
_FACE_CASCADE_ALT = (
    cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_alt2.xml")
    if hasattr(cv2, "CascadeClassifier")
    else None
)
_QR_DETECTOR = cv2.QRCodeDetector() if hasattr(cv2, "QRCodeDetector") else None


def _box_iou(a: Tuple[int, int, int, int], b: Tuple[int, int, int, int]) -> float:
    ax1, ay1, aw, ah = a
    bx1, by1, bw, bh = b
    ax2, ay2 = ax1 + aw, ay1 + ah
    bx2, by2 = bx1 + bw, by1 + bh
    ix1, iy1 = max(ax1, bx1), max(ay1, by1)
    ix2, iy2 = min(ax2, bx2), min(ay2, by2)
    if ix2 <= ix1 or iy2 <= iy1:
        return 0.0
    inter = (ix2 - ix1) * (iy2 - iy1)
    union = aw * ah + bw * bh - inter
    return inter / max(1, union)


def _dedup_boxes(boxes: List[Tuple[int, int, int, int]], iou_thresh: float = 0.35) -> List[Tuple[int, int, int, int]]:
    kept: List[Tuple[int, int, int, int]] = []
    for b in sorted(boxes, key=lambda x: x[2] * x[3], reverse=True):
        if all(_box_iou(b, k) < iou_thresh for k in kept):
            kept.append(b)
    return kept


def _load_rgb_array(image_bytes: bytes) -> np.ndarray:
    with Image.open(io.BytesIO(image_bytes)) as img:
        img = ImageOps.exif_transpose(img)
        if img.mode != "RGB":
            img = img.convert("RGB")
        return np.array(img, dtype=np.uint8)


def detect_faces(rgb: np.ndarray) -> List[DetectionEntity]:
    """Detect human faces/photographs in an RGB image array."""
    if _FACE_CASCADE_PRIMARY is None and _FACE_CASCADE_ALT is None:
        return []
    h, w = rgb.shape[:2]
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    gray_eq = cv2.equalizeHist(gray)

    min_dim = max(28, int(min(h, w) * 0.05))
    raw_boxes: List[Tuple[int, int, int, int]] = []

    if _FACE_CASCADE_PRIMARY is not None and not _FACE_CASCADE_PRIMARY.empty():
        found = _FACE_CASCADE_PRIMARY.detectMultiScale(
            gray_eq, scaleFactor=1.1, minNeighbors=5, minSize=(min_dim, min_dim)
        )
        for (x, y, bw, bh) in found:
            raw_boxes.append((int(x), int(y), int(bw), int(bh)))

    if not raw_boxes and _FACE_CASCADE_ALT is not None and not _FACE_CASCADE_ALT.empty():
        found = _FACE_CASCADE_ALT.detectMultiScale(
            gray_eq, scaleFactor=1.1, minNeighbors=5, minSize=(min_dim, min_dim)
        )
        for (x, y, bw, bh) in found:
            raw_boxes.append((int(x), int(y), int(bw), int(bh)))

    detections: List[DetectionEntity] = []
    for (x, y, bw, bh) in _dedup_boxes(raw_boxes):
        pad_x = int(bw * 0.14)
        pad_y = int(bh * 0.18)
        nx = max(0, x - pad_x)
        ny = max(0, y - pad_y)
        nx2 = min(w, x + bw + pad_x)
        ny2 = min(h, y + bh + pad_y)
        detections.append(
            DetectionEntity(
                id=f"vis_{uuid.uuid4().hex[:10]}",
                entity="FACE",
                masked_value="[PHOTOGRAPH / FACE]",
                start=0,
                end=0,
                confidence=0.88,
                source="visual",
                validation="contextual",
                category="Personal",
                selected=False,
                bbox=BoundingBox(
                    x=nx,
                    y=ny,
                    width=max(1, nx2 - nx),
                    height=max(1, ny2 - ny),
                    word_indices=[],
                    mapping_ambiguous=False,
                ),
                note="Optional face/photograph redaction",
            )
        )
    return detections


def detect_qr_codes(rgb: np.ndarray) -> List[DetectionEntity]:
    """Detect QR codes in an RGB image array independently of OCR."""
    if _QR_DETECTOR is None:
        return []
    h, w = rgb.shape[:2]
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    boxes: List[Tuple[int, int, int, int]] = []

    try:
        ok, points = _QR_DETECTOR.detectMulti(gray)
        if ok and points is not None:
            for pts in points:
                xs = [int(p[0]) for p in pts]
                ys = [int(p[1]) for p in pts]
                x1, y1 = max(0, min(xs) - 10), max(0, min(ys) - 10)
                x2, y2 = min(w, max(xs) + 10), min(h, max(ys) + 10)
                if x2 - x1 >= 18 and y2 - y1 >= 18:
                    boxes.append((x1, y1, x2 - x1, y2 - y1))
    except Exception:
        pass

    if not boxes:
        try:
            ok, pts = _QR_DETECTOR.detect(gray)
            if ok and pts is not None and len(pts) > 0:
                pts_arr = pts[0] if pts.ndim == 3 else pts
                xs = [int(p[0]) for p in pts_arr]
                ys = [int(p[1]) for p in pts_arr]
                x1, y1 = max(0, min(xs) - 10), max(0, min(ys) - 10)
                x2, y2 = min(w, max(xs) + 10), min(h, max(ys) + 10)
                if x2 - x1 >= 18 and y2 - y1 >= 18:
                    boxes.append((x1, y1, x2 - x1, y2 - y1))
        except Exception:
            pass

    detections: List[DetectionEntity] = []
    for (x, y, bw, bh) in _dedup_boxes(boxes):
        detections.append(
            DetectionEntity(
                id=f"vis_{uuid.uuid4().hex[:10]}",
                entity="QR_CODE",
                masked_value="[QR CODE]",
                start=0,
                end=0,
                confidence=0.94,
                source="visual",
                validation="valid",
                category="Credentials",
                selected=False,
                bbox=BoundingBox(
                    x=x,
                    y=y,
                    width=bw,
                    height=bh,
                    word_indices=[],
                    mapping_ambiguous=False,
                ),
            )
        )
    return detections


def _count_barcode_transitions(roi_gray: np.ndarray) -> int:
    """Count black-white transitions along the middle horizontal band of a candidate barcode."""
    rh, rw = roi_gray.shape[:2]
    if rh < 10 or rw < 30:
        return 0
    band = roi_gray[rh // 3 : (2 * rh) // 3, :]
    col_means = band.mean(axis=0)
    thresh = (float(col_means.max()) + float(col_means.min())) / 2.0
    if float(col_means.max()) - float(col_means.min()) < 40.0:
        return 0
    binary = col_means < thresh
    return int(np.sum(binary[1:] != binary[:-1]))


def detect_barcodes(rgb: np.ndarray) -> List[DetectionEntity]:
    """Detect 1D barcodes using directional Sobel gradient + morphological closing."""
    h, w = rgb.shape[:2]
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)

    grad_x = cv2.Sobel(gray, ddepth=cv2.CV_32F, dx=1, dy=0, ksize=-1)
    grad_y = cv2.Sobel(gray, ddepth=cv2.CV_32F, dx=0, dy=1, ksize=-1)
    gradient = cv2.subtract(grad_x, grad_y)
    gradient = cv2.convertScaleAbs(gradient)

    blurred = cv2.GaussianBlur(gradient, (9, 9), 0)
    _, thresh = cv2.threshold(blurred, 180, 255, cv2.THRESH_BINARY)

    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (21, 7))
    closed = cv2.morphologyEx(thresh, cv2.MORPH_CLOSE, kernel)
    closed = cv2.erode(closed, None, iterations=2)
    closed = cv2.dilate(closed, None, iterations=2)

    contours, _ = cv2.findContours(closed, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    candidate_boxes: List[Tuple[int, int, int, int]] = []

    for cnt in contours:
        x, y, bw, bh = cv2.boundingRect(cnt)
        if bw < 50 or bh < 18:
            continue
        if bw > int(w * 0.85) or bh > int(h * 0.55):
            continue
        if bw / max(1, bh) < 1.5:
            continue

        roi = gray[y : y + bh, x : x + bw]
        if _count_barcode_transitions(roi) >= 16:
            pad = 10
            nx = max(0, x - pad)
            ny = max(0, y - pad)
            nx2 = min(w, x + bw + pad)
            ny2 = min(h, y + bh + pad)
            candidate_boxes.append((nx, ny, nx2 - nx, ny2 - ny))

    detections: List[DetectionEntity] = []
    for (x, y, bw, bh) in _dedup_boxes(candidate_boxes):
        detections.append(
            DetectionEntity(
                id=f"vis_{uuid.uuid4().hex[:10]}",
                entity="BARCODE",
                masked_value="[1D BARCODE]",
                start=0,
                end=0,
                confidence=0.91,
                source="visual",
                validation="valid",
                category="Credentials",
                selected=False,
                bbox=BoundingBox(
                    x=x,
                    y=y,
                    width=bw,
                    height=bh,
                    word_indices=[],
                    mapping_ambiguous=False,
                ),
            )
        )
    return detections


def detect_visual_pii(image_bytes: bytes) -> List[DetectionEntity]:
    """Run all visual detectors (QR codes, 1D barcodes, faces) on image bytes."""
    rgb = _load_rgb_array(image_bytes)
    results: List[DetectionEntity] = []
    results.extend(detect_qr_codes(rgb))
    results.extend(detect_barcodes(rgb))
    results.extend(detect_faces(rgb))
    return results
