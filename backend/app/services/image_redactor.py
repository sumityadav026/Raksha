"""Irreversible pixel-level image redaction and metadata stripping."""

import io
from typing import Dict, List, Tuple

import numpy as np
from PIL import Image, ImageOps


def _parse_hex_color(hex_color: str) -> Tuple[int, int, int]:
    """Convert a #RRGGBB hex string to an (R, G, B) tuple, defaulting to solid black."""
    clean = (hex_color or "").strip().lstrip("#")
    if len(clean) == 6:
        try:
            return (
                int(clean[0:2], 16),
                int(clean[2:4], 16),
                int(clean[4:6], 16),
            )
        except ValueError:
            pass
    return (0, 0, 0)


def redact_image_pixels(
    image_bytes: bytes,
    boxes: List[Dict[str, int]],
    fill_color: str = "#000000",
    output_mime: str = "image/png",
) -> Tuple[bytes, str, bool]:
    """Overwrite selected pixel regions with an opaque solid fill and strip all metadata.

    Returns:
        (exported_bytes, exported_mime, exif_stripped)
    """
    rgb_fill = _parse_hex_color(fill_color)

    with Image.open(io.BytesIO(image_bytes)) as img:
        img = ImageOps.exif_transpose(img)
        if img.mode != "RGB":
            img = img.convert("RGB")
        arr = np.array(img, dtype=np.uint8)

    height, width = arr.shape[:2]

    for box in boxes:
        x = max(0, int(box["x"]))
        y = max(0, int(box["y"]))
        w = max(1, int(box["width"]))
        h = max(1, int(box["height"]))
        x2 = min(width, x + w)
        y2 = min(height, y + h)
        if x < x2 and y < y2:
            # Irreversible pixel overwrite in memory
            arr[y:y2, x:x2] = rgb_fill

    # Build a brand new Image from raw pixel buffer — no EXIF, XMP, or ICC metadata carried over
    clean_img = Image.fromarray(arr, mode="RGB")

    out_buf = io.BytesIO()
    if output_mime == "image/jpeg":
        clean_img.save(out_buf, format="JPEG", quality=95, optimize=True)
        final_mime = "image/jpeg"
    elif output_mime == "image/webp":
        clean_img.save(out_buf, format="WEBP", quality=95, method=4)
        final_mime = "image/webp"
    else:
        clean_img.save(out_buf, format="PNG", optimize=True)
        final_mime = "image/png"

    return out_buf.getvalue(), final_mime, True
