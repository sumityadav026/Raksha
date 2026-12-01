"""Selective, offset-safe text redaction service with post-redaction validation."""

from typing import List

from app.schemas.pii import RedactionSpan, TextRedactResponse


def redact_selected_text(text: str, selected_spans: List[RedactionSpan]) -> TextRedactResponse:
    """Replace only user-selected character spans from right to left, then validate output."""
    if not text or not selected_spans:
        return TextRedactResponse(
            sanitized_text=text,
            redacted_count=0,
            applied_entities=[],
            validation_passed=True,
            remaining_exposed=[],
        )

    text_len = len(text)
    valid_spans: List[RedactionSpan] = []
    for sp in selected_spans:
        s = max(0, min(sp.start, text_len))
        e = max(0, min(sp.end, text_len))
        if e > s:
            valid_spans.append(
                RedactionSpan(
                    id=sp.id,
                    entity=sp.entity,
                    start=s,
                    end=e,
                    replacement=sp.replacement,
                )
            )

    if not valid_spans:
        return TextRedactResponse(
            sanitized_text=text,
            redacted_count=0,
            applied_entities=[],
            validation_passed=True,
            remaining_exposed=[],
        )

    # Sort ascending by start, then descending by length to merge overlapping/adjacent spans
    valid_spans.sort(key=lambda x: (x.start, -(x.end - x.start)))
    merged: List[RedactionSpan] = []
    for sp in valid_spans:
        if not merged:
            merged.append(sp)
            continue
        prev = merged[-1]
        if sp.start < prev.end:
            if sp.end > prev.end:
                prev.end = sp.end
            if sp.entity not in prev.entity:
                prev.entity = f"{prev.entity}+{sp.entity}"
        else:
            merged.append(sp)

    # Capture original sensitive values for selected spans
    selected_originals = [
        (sp.entity, text[sp.start : sp.end]) for sp in merged
    ]

    # Apply replacements strictly from right to left on original offsets
    chars = list(text)
    applied_entities: List[str] = []
    for sp in reversed(merged):
        tag = sp.replacement if sp.replacement is not None else f"[{sp.entity} REDACTED]"
        chars[sp.start : sp.end] = list(tag)
        applied_entities.append(sp.entity)

    applied_entities.reverse()
    sanitized_text = "".join(chars)

    # Validate that selected sensitive values are no longer exposed when all their occurrences were selected
    remaining_exposed: List[str] = []
    for ent, orig_val in selected_originals:
        if len(orig_val.strip()) < 3:
            continue
        # Count occurrences in original vs selected
        total_occ = text.count(orig_val)
        selected_occ = sum(1 for _, v in selected_originals if v == orig_val)
        if selected_occ >= total_occ and orig_val in sanitized_text:
            remaining_exposed.append(ent)

    return TextRedactResponse(
        sanitized_text=sanitized_text,
        redacted_count=len(merged),
        applied_entities=applied_entities,
        validation_passed=len(remaining_exposed) == 0,
        remaining_exposed=remaining_exposed,
    )
