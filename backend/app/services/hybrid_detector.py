"""Hybrid PII detection engine combining BERT NER, structured regex, and checksum validators."""

import re
import time
import uuid
from collections import Counter
from typing import Dict, List, Optional

from app.core.security import mask_sensitive_value
from app.schemas.pii import DetectionEntity, TextDetectResponse
from app.services.bert_ner import bert_pii_service
from app.services.indian_pii import detect_indian_and_structured_pii
from app.services.risk_scorer import compute_risk_assessment


_ORG_PHRASE_RE = re.compile(
    r"\b([A-Z][a-zA-Z&\.\-]+(?:[ \t]+(?:of|for|and|&|[A-Z][a-zA-Z&\.\-]+)){1,5}[ \t]+"
    r"(?:University|Institute|College|Academy|School|Hospital|Corporation|Corp\.?|Inc\.?|Ltd\.?|Pvt\.?[ \t]*Ltd\.?|LLC|Technologies|Solutions|Services|Foundation|Bank|Ministry|Department))\b"
)

_LANGUAGE_SETTING_RE = re.compile(
    r"\b(?:English|Hindi|French|German|Spanish|Chinese|Japanese|Korean|Arabic|Portuguese|Russian|Italian|Dutch|Tamil|Telugu|Bengali|Marathi)[ \t]*\([^)\n]+\)",
    re.IGNORECASE,
)

_STAT_RATIO_RE = re.compile(r"^\d{1,5}/\d{1,5}$")
_PURE_YEAR_RE = re.compile(r"^(?:19|20)\d{2}$")

_UI_FALSE_POSITIVE_WORDS = {
    "submit", "submissions", "solutions", "list", "discuss", "problems",
    "repositories", "overview", "projects", "stars", "followers", "following",
    "login", "signin", "signup", "password", "privacy", "policy",
    "terms", "menu", "home", "search", "cancel", "approve", "continue",
    "next", "back", "settings", "dashboard", "profile", "logout", "close",
}


def _priority_score(det: DetectionEntity) -> tuple:
    """Rank detections so mathematically validated / structured rules beat ambiguous overlaps."""
    source_rank = {
        "checksum": 4,
        "regex": 3 if det.validation == "valid" else (2 if det.validation == "contextual" else 1),
        "bert": 2,
        "hybrid": 3,
        "manual": 5,
        "dom": 5,
    }.get(det.source, 1)
    span_len = det.end - det.start
    return (source_rank, det.confidence, span_len)


def _overlaps(a: DetectionEntity, b: DetectionEntity) -> bool:
    return a.start < b.end and b.start < a.end


def merge_detections(
    structured: List[DetectionEntity],
    contextual: List[DetectionEntity],
) -> List[DetectionEntity]:
    """Merge structured and contextual detections, resolving overlaps without duplicates."""
    combined = list(structured) + list(contextual)
    if not combined:
        return []

    # Sort by priority descending so higher-reliability detections claim their spans first
    combined.sort(key=_priority_score, reverse=True)

    accepted: List[DetectionEntity] = []
    for cand in combined:
        conflict = False
        for existing in accepted:
            if _overlaps(cand, existing):
                # Compute overlap ratio relative to the shorter span
                inter = min(cand.end, existing.end) - max(cand.start, existing.start)
                min_len = max(1, min(cand.end - cand.start, existing.end - existing.start))
                if inter / min_len >= 0.35:
                    conflict = True
                    break
        if not conflict:
            accepted.append(cand)

    accepted.sort(key=lambda d: d.start)
    return accepted


_MERGEABLE_ADJACENT_ENTITIES = {
    "PERSON",
    "STREET",
    "SECADDRESS",
    "CITY",
    "STATE",
    "COUNTRY",
    "ADDRESS",
    "ORGANIZATION",
}


def merge_adjacent_entities(detections: List[DetectionEntity], text: str) -> List[DetectionEntity]:
    """Merge adjacent text regions belonging to the same sensitive entity separated only by whitespace."""
    if len(detections) < 2 or not text:
        return detections

    merged: List[DetectionEntity] = [detections[0]]
    for curr in detections[1:]:
        prev = merged[-1]
        gap = text[prev.end : curr.start]
        if (
            curr.entity == prev.entity
            and curr.entity in _MERGEABLE_ADJACENT_ENTITIES
            and 0 <= curr.start - prev.end <= 2
            and (gap == "" or gap.isspace())
        ):
            new_end = max(prev.end, curr.end)
            combined_raw = text[prev.start : new_end]
            prev.end = new_end
            prev.masked_value = mask_sensitive_value(combined_raw, prev.entity)
            prev.confidence = round((prev.confidence + curr.confidence) / 2.0, 4)
        else:
            merged.append(curr)
    return merged


def _detect_organizations(text: str) -> List[DetectionEntity]:
    """Detect university/company/organization phrases to prevent PERSON misclassification."""
    orgs: List[DetectionEntity] = []
    for m in _ORG_PHRASE_RE.finditer(text):
        val = m.group(1)
        words_lower = {w.strip(".,").lower() for w in val.split()}
        if words_lower & {"submissions", "solutions", "discuss", "problems", "repositories", "list"}:
            continue
        orgs.append(
            DetectionEntity(
                id=f"org_{uuid.uuid4().hex[:10]}",
                entity="ORGANIZATION",
                masked_value=mask_sensitive_value(val, "ORGANIZATION"),
                start=m.start(1),
                end=m.end(1),
                confidence=0.90,
                source="hybrid",
                validation="contextual",
                category="Other",
                selected=False,
                note="Organization / University contextual classification",
            )
        )
    return orgs


def _filter_contextual_false_positives(
    detections: List[DetectionEntity], text: str
) -> List[DetectionEntity]:
    """Remove known non-PII platform statistics, years, UI labels, and language settings."""
    lang_spans = [(m.start(), m.end()) for m in _LANGUAGE_SETTING_RE.finditer(text)]
    cleaned: List[DetectionEntity] = []
    for d in detections:
        raw = text[d.start : d.end].strip()
        if not raw:
            continue
        # 1. Suppress COUNTRY/STATE/CITY inside "English (United States)" language settings
        if d.entity in {"COUNTRY", "STATE", "CITY", "LOCATION"}:
            if any(ls <= d.start and d.end <= le for ls, le in lang_spans):
                continue
        # 2. Suppress LeetCode-style ratio stats (67/979, 47/2154) and short numbers (<5 digits) as IDs
        if d.entity in {"SOCIALNUMBER", "IDCARD", "DRIVERLICENSE", "PASSPORT"} and d.source == "bert":
            if _STAT_RATIO_RE.match(raw) or (raw.isdigit() and len(raw) < 5):
                continue
        # 3. Suppress standalone 4-digit years (2024, 2025, 2026) as DATE or AADHAAR
        if d.entity in {"DATE", "AADHAAR"} and _PURE_YEAR_RE.match(raw):
            continue
        # 4. Suppress UI navigation words
        if raw.lower() in _UI_FALSE_POSITIVE_WORDS:
            continue
        cleaned.append(d)
    return cleaned


class HybridPIIDetector:
    """Unified local PII detection pipeline."""

    def detect_text(
        self,
        text: str,
        enabled_categories: Optional[List[str]] = None,
        include_sensitivity: bool = True,
    ) -> TextDetectResponse:
        t0 = time.perf_counter()

        structured = detect_indian_and_structured_pii(text)
        orgs = _detect_organizations(text)
        contextual = bert_pii_service.detect(text) if bert_pii_service.loaded else []

        # Drop UI false-positive words from BERT USERNAME/PERSON
        contextual = [
            d
            for d in contextual
            if not (
                d.entity in {"PERSON", "USERNAME"}
                and text[d.start : d.end].strip().lower() in _UI_FALSE_POSITIVE_WORDS
            )
        ]

        # Reclassify/suppress BERT PERSON/CITY/STATE/USERNAME that fall inside an ORGANIZATION phrase
        if orgs:
            contextual = [
                d
                for d in contextual
                if not (
                    d.entity in {"PERSON", "CITY", "STATE", "USERNAME"}
                    and any(o.start <= d.start and d.end <= o.end for o in orgs)
                )
            ]

        merged = merge_detections(structured + orgs, contextual)
        merged = merge_adjacent_entities(merged, text)
        merged = _filter_contextual_false_positives(merged, text)

        if enabled_categories:
            allowed = {c.lower() for c in enabled_categories}
            merged = [
                d
                for d in merged
                if d.category.lower() in allowed or d.entity.lower() in allowed
            ]

        entity_counts = dict(Counter(d.entity for d in merged))

        sensitivity_summary: Optional[Dict[str, float]] = None
        if include_sensitivity:
            cat_scores: Dict[str, List[float]] = {}
            for d in merged:
                cat_scores.setdefault(d.category, []).append(d.confidence)
            sensitivity_summary = {
                cat: round(max(scores), 4) for cat, scores in sorted(cat_scores.items())
            }

        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        model_used = (
            "raksha-bert-pii + indian-structured-rules"
            if bert_pii_service.loaded
            else "indian-structured-rules (bert-not-loaded)"
        )

        risk = compute_risk_assessment(merged)

        return TextDetectResponse(
            detections=merged,
            entity_counts=entity_counts,
            sensitivity_summary=sensitivity_summary,
            risk_assessment=risk,
            processing_time_ms=elapsed_ms,
            model_used=model_used,
        )


hybrid_detector = HybridPIIDetector()
