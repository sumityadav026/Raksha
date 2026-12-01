"""Privacy-preserving aggregate statistics store (stores counts and entity types only, never PII)."""

import json
from datetime import datetime, timezone
from threading import Lock
from typing import Dict, List

from app.core.config import settings
from app.schemas.pii import StatsResponse


_lock = Lock()

_DEFAULT_STATS = {
    "total_scans": 0,
    "text_scans": 0,
    "image_scans": 0,
    "total_entities_detected": 0,
    "entities_redacted": 0,
    "text_protected_count": 0,
    "images_protected_count": 0,
    "recent_activity": [],
}


def _load_stats() -> dict:
    if not settings.stats_file.exists():
        return dict(_DEFAULT_STATS, recent_activity=[])
    try:
        data = json.loads(settings.stats_file.read_text(encoding="utf-8"))
        for k, v in _DEFAULT_STATS.items():
            data.setdefault(k, v if not isinstance(v, list) else [])
        return data
    except Exception:
        return dict(_DEFAULT_STATS, recent_activity=[])


def _save_stats(data: dict) -> None:
    settings.stats_file.parent.mkdir(parents=True, exist_ok=True)
    settings.stats_file.write_text(json.dumps(data, indent=2), encoding="utf-8")


def record_scan(scan_type: str, entities_detected: int, entity_types: List[str]) -> None:
    """Record a scan event without storing any actual text, images, or PII values."""
    with _lock:
        data = _load_stats()
        data["total_scans"] += 1
        if scan_type == "text":
            data["text_scans"] += 1
        elif scan_type == "image":
            data["image_scans"] += 1
        data["total_entities_detected"] += entities_detected
        summary_types = ", ".join(sorted(set(entity_types))) if entity_types else "None"
        data["recent_activity"].insert(
            0,
            {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "action": f"{scan_type}_scan",
                "details": f"Detected {entities_detected} entities ({summary_types})",
            },
        )
        data["recent_activity"] = data["recent_activity"][:25]
        _save_stats(data)


def record_redaction(kind: str, redacted_count: int) -> None:
    """Record an approved redaction event without storing any sensitive content."""
    with _lock:
        data = _load_stats()
        data["entities_redacted"] += redacted_count
        if kind == "text":
            data["text_protected_count"] += 1
        elif kind == "image":
            data["images_protected_count"] += 1
        data["recent_activity"].insert(
            0,
            {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "action": f"{kind}_redacted",
                "details": f"Protected {redacted_count} selected regions/entities",
            },
        )
        data["recent_activity"] = data["recent_activity"][:25]
        _save_stats(data)


def get_stats() -> StatsResponse:
    """Return aggregate statistics."""
    with _lock:
        data = _load_stats()
        return StatsResponse(**data)


def clear_stats() -> StatsResponse:
    """Reset aggregate statistics."""
    with _lock:
        fresh = dict(_DEFAULT_STATS, recent_activity=[])
        _save_stats(fresh)
        return StatsResponse(**fresh)
