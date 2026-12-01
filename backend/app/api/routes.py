"""FastAPI routes for Raksha Privacy Shield."""

import base64
import json
import time
from typing import List, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status

from app.core.config import settings
from app.core.security import logger, validate_image_upload, verify_local_client
from app.schemas.pii import (
    HealthResponse,
    ImageDetectResponse,
    ImageOCRResponse,
    ImageRedactResponse,
    ImageVerifyResponse,
    ModelStatusResponse,
    StatsResponse,
    TextDetectRequest,
    TextDetectResponse,
    TextRedactRequest,
    TextRedactResponse,
)
from app.services.bert_ner import bert_pii_service
from app.services.hybrid_detector import hybrid_detector
from app.services.image_redactor import redact_image_pixels
from app.services.ocr_service import (
    extract_ocr_with_boxes,
    is_tesseract_available,
    map_span_to_bounding_box,
)
from app.services.risk_scorer import compute_risk_assessment
from app.services.stats_service import clear_stats, get_stats, record_redaction, record_scan
from app.services.text_redactor import redact_selected_text
from app.services.visual_detector import detect_visual_pii


router = APIRouter(dependencies=[Depends(verify_local_client)])


@router.get("/health", response_model=HealthResponse)
async def health_check() -> HealthResponse:
    return HealthResponse(
        status="ok",
        version=settings.app_version,
        local_only=True,
    )


@router.get("/model/status", response_model=ModelStatusResponse)
async def model_status() -> ModelStatusResponse:
    ocr_ok, ocr_ver = is_tesseract_available()
    structured_entities = [
        "AADHAAR",
        "PAN",
        "CREDIT_CARD",
        "PHONE",
        "EMAIL",
        "UPI_ID",
        "IFSC",
        "BANK_ACCOUNT",
        "PIN_CODE",
        "STUDENT_ID",
        "ENROLLMENT_NUMBER",
        "IDENTIFICATION_NUMBER",
        "PASSPORT",
        "DATE_OF_BIRTH",
        "DATE",
        "FACE",
        "BARCODE",
        "QR_CODE",
        "ORGANIZATION",
    ]
    all_entities = sorted(set(structured_entities + bert_pii_service.supported_entities()))
    return ModelStatusResponse(
        bert_loaded=bert_pii_service.loaded,
        bert_model_path=bert_pii_service.model_path,
        bert_device=bert_pii_service.device,
        sensitivity_classifier_loaded=False,
        ocr_available=ocr_ok,
        ocr_version=ocr_ver,
        supported_entities=all_entities,
        indian_validators_active=True,
    )


@router.get("/stats", response_model=StatsResponse)
async def read_stats() -> StatsResponse:
    return get_stats()


@router.post("/stats/clear", response_model=StatsResponse)
async def reset_stats() -> StatsResponse:
    return clear_stats()


@router.post("/text/detect", response_model=TextDetectResponse)
async def detect_text_pii(payload: TextDetectRequest) -> TextDetectResponse:
    res = hybrid_detector.detect_text(
        text=payload.text,
        enabled_categories=payload.enabled_categories,
        include_sensitivity=payload.include_sensitivity,
    )
    record_scan(
        scan_type="text",
        entities_detected=len(res.detections),
        entity_types=[d.entity for d in res.detections],
    )
    logger.info("Text scan completed: detected=%d", len(res.detections))
    return res


@router.post("/text/redact", response_model=TextRedactResponse)
async def redact_text_pii(payload: TextRedactRequest) -> TextRedactResponse:
    res = redact_selected_text(payload.text, payload.selected_spans)
    if res.redacted_count > 0:
        record_redaction("text", res.redacted_count)
    logger.info("Text redaction completed: redacted=%d", res.redacted_count)
    return res


@router.post("/image/ocr", response_model=ImageOCRResponse)
async def image_ocr(file: UploadFile = File(...)) -> ImageOCRResponse:
    data = await file.read()
    validate_image_upload(data, file.content_type)
    return extract_ocr_with_boxes(data)


@router.post("/image/detect", response_model=ImageDetectResponse)
async def image_detect(
    file: UploadFile = File(...),
    enabled_categories: Optional[str] = Form(default=None),
) -> ImageDetectResponse:
    t0 = time.perf_counter()
    data = await file.read()
    validate_image_upload(data, file.content_type)

    ocr_res = extract_ocr_with_boxes(data)
    cats: Optional[List[str]] = None
    if enabled_categories:
        try:
            cats = json.loads(enabled_categories)
        except Exception:
            cats = [c.strip() for c in enabled_categories.split(",") if c.strip()]

    text_res = hybrid_detector.detect_text(
        text=ocr_res.full_text,
        enabled_categories=cats,
        include_sensitivity=True,
    )

    mapped_detections = []
    for det in text_res.detections:
        bbox = map_span_to_bounding_box(
            span_start=det.start,
            span_end=det.end,
            words=ocr_res.words,
            image_width=ocr_res.image_width,
            image_height=ocr_res.image_height,
        )
        if bbox is not None:
            det.bbox = bbox
            mapped_detections.append(det)

    # Visual PII detection (QR codes, 1D barcodes, faces)
    visual_detections = detect_visual_pii(data)
    if cats:
        allowed = {c.lower() for c in cats}
        visual_detections = [
            v for v in visual_detections if v.category.lower() in allowed or v.entity.lower() in allowed
        ]
    mapped_detections.extend(visual_detections)

    risk = compute_risk_assessment(mapped_detections)

    record_scan(
        scan_type="image",
        entities_detected=len(mapped_detections),
        entity_types=[d.entity for d in mapped_detections],
    )
    logger.info("Image scan completed: detected=%d", len(mapped_detections))

    return ImageDetectResponse(
        full_text=ocr_res.full_text,
        words=ocr_res.words,
        detections=mapped_detections,
        risk_assessment=risk,
        image_width=ocr_res.image_width,
        image_height=ocr_res.image_height,
        processing_time_ms=round((time.perf_counter() - t0) * 1000.0, 2),
        model_used=text_res.model_used,
    )


def _verify_redacted_bytes(
    redacted_bytes: bytes, require_face_redaction: bool = True
) -> ImageVerifyResponse:
    ocr_after = extract_ocr_with_boxes(redacted_bytes)
    text_after = hybrid_detector.detect_text(ocr_after.full_text, include_sensitivity=False)
    residual_text = []
    for det in text_after.detections:
        bbox = map_span_to_bounding_box(
            span_start=det.start,
            span_end=det.end,
            words=ocr_after.words,
            image_width=ocr_after.image_width,
            image_height=ocr_after.image_height,
        )
        if bbox is not None:
            det.bbox = bbox
        residual_text.append(det)

    visual_after = detect_visual_pii(redacted_bytes)
    residual_codes = [v for v in visual_after if v.entity in {"QR_CODE", "BARCODE"}]
    residual_faces = [v for v in visual_after if v.entity == "FACE"]

    structured_count = sum(1 for d in residual_text if d.source in {"regex", "checksum"})
    ocr_bert_count = len(residual_text) - structured_count

    unresolved = list(residual_text) + list(residual_codes)
    if require_face_redaction:
        unresolved.extend(residual_faces)

    checks = {
        "ocr_text": "passed" if ocr_bert_count == 0 else f"failed ({ocr_bert_count} residual)",
        "structured_pii": "passed" if structured_count == 0 else f"failed ({structured_count} residual)",
        "qr_barcode": "passed" if len(residual_codes) == 0 else f"failed ({len(residual_codes)} residual)",
        "face": (
            "passed"
            if len(residual_faces) == 0
            else ("preserved (optional)" if not require_face_redaction else f"failed ({len(residual_faces)} remaining)")
        ),
    }

    passed = len(unresolved) == 0
    if passed:
        warning = None
    else:
        summary = ", ".join(sorted({d.entity for d in unresolved}))
        warning = (
            f"Verification incomplete: {len(unresolved)} unresolved sensitive region(s) remain "
            f"({summary}). Draw manual boxes or select remaining regions before sharing."
        )

    return ImageVerifyResponse(
        passed=passed,
        residual_detections=unresolved,
        residual_text_length=len(ocr_after.full_text.strip()),
        checks=checks,
        warning=warning,
    )


@router.post("/image/redact", response_model=ImageRedactResponse)
async def image_redact(
    file: UploadFile = File(...),
    boxes: str = Form(...),
    fill_color: str = Form(default="#000000"),
    output_mime: Optional[str] = Form(default=None),
    require_face_redaction: bool = Form(default=True),
) -> ImageRedactResponse:
    data = await file.read()
    actual_mime, _ = validate_image_upload(data, file.content_type)

    try:
        parsed_boxes = json.loads(boxes)
        if not isinstance(parsed_boxes, list):
            raise ValueError("boxes must be a JSON array")
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid boxes payload: {exc}",
        )

    target_mime = output_mime if output_mime in settings.supported_image_mimes else actual_mime
    redacted_bytes, final_mime, exif_stripped = redact_image_pixels(
        image_bytes=data,
        boxes=parsed_boxes,
        fill_color=fill_color,
        output_mime=target_mime,
    )

    verification = _verify_redacted_bytes(
        redacted_bytes, require_face_redaction=require_face_redaction
    )
    if len(parsed_boxes) > 0:
        record_redaction("image", len(parsed_boxes))
    logger.info("Image redaction completed: regions=%d, verify_passed=%s", len(parsed_boxes), verification.passed)

    return ImageRedactResponse(
        redacted_image_base64=base64.b64encode(redacted_bytes).decode("ascii"),
        mime_type=final_mime,
        redacted_regions_count=len(parsed_boxes),
        exif_stripped=exif_stripped,
        verification=verification,
    )


@router.post("/image/verify", response_model=ImageVerifyResponse)
async def image_verify(file: UploadFile = File(...)) -> ImageVerifyResponse:
    data = await file.read()
    validate_image_upload(data, file.content_type)
    return _verify_redacted_bytes(data)
