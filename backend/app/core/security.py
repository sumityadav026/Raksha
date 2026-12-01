"""Security utilities: MIME validation, origin checks, and privacy-safe logging."""

import logging
import secrets
from typing import Optional, Tuple
from fastapi import Header, HTTPException, Request, status

from app.core.config import settings


def get_privacy_logger(name: str = "raksha") -> logging.Logger:
    """Return a logger configured to never log sensitive PII payloads."""
    logger = logging.getLogger(name)
    if not logger.handlers:
        handler = logging.StreamHandler()
        formatter = logging.Formatter(
            "%(asctime)s | %(levelname)s | %(name)s | %(message)s"
        )
        handler.setFormatter(formatter)
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
    return logger


logger = get_privacy_logger()


def mask_sensitive_value(value: str, entity_type: str = "") -> str:
    """Mask sensitive value for safe UI/table display without exposing full secrets."""
    if not value:
        return ""
    clean = value.strip()
    n = len(clean)
    if n <= 3:
        return "*" * n
    if entity_type in {"EMAIL"} and "@" in clean:
        local, domain = clean.split("@", 1)
        vis = local[:2] if len(local) > 2 else local[:1]
        return f"{vis}{'*' * max(2, len(local) - len(vis))}@{domain}"
    if n <= 6:
        return f"{clean[0]}{'*' * (n - 2)}{clean[-1]}"
    return f"{clean[:2]}{'*' * min(8, n - 4)}{clean[-2:]}"


def detect_image_mime_from_bytes(data: bytes) -> Optional[str]:
    """Verify image format using magic bytes rather than trusting file extension."""
    if len(data) < 12:
        return None
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def validate_image_upload(data: bytes, declared_mime: Optional[str] = None) -> Tuple[str, int]:
    """Validate uploaded image size and magic bytes."""
    size = len(data)
    if size == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded image is empty.",
        )
    if size > settings.max_image_size_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"Image exceeds maximum allowed size of {settings.max_image_size_bytes // (1024 * 1024)} MB.",
        )
    actual_mime = detect_image_mime_from_bytes(data)
    if actual_mime not in settings.supported_image_mimes:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Unsupported image format. Only PNG, JPEG, and WebP are supported.",
        )
    return actual_mime, size


async def verify_local_client(
    request: Request,
    x_raksha_token: Optional[str] = Header(default=None),
) -> None:
    """Restrict access to local UI / Chrome Extension origins and optional token."""
    origin = request.headers.get("origin")
    if origin:
        is_allowed_local = origin in settings.allowed_origins
        is_extension = settings.allow_extension_origins and origin.startswith(
            "chrome-extension://"
        )
        if not (is_allowed_local or is_extension):
            logger.warning("Blocked request from unauthorized origin.")
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Origin not authorized for local Raksha API.",
            )

    if settings.local_api_token:
        if not x_raksha_token or not secrets.compare_digest(
            x_raksha_token, settings.local_api_token
        ):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or missing Raksha local API token.",
            )
