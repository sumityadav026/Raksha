"""Pydantic schemas for Raksha PII detection, redaction, and status endpoints."""

from typing import Dict, List, Literal, Optional
from pydantic import BaseModel, Field, field_validator


DetectionSource = Literal["bert", "regex", "checksum", "hybrid", "manual", "dom", "visual"]
ValidationStatus = Literal["valid", "invalid", "unverified", "contextual"]
SensitivityCategory = Literal[
    "Personal",
    "Financial",
    "Government ID",
    "Credentials",
    "Contact",
    "Location",
    "Other",
]


class BoundingBox(BaseModel):
    """Pixel-space bounding box on an image."""

    x: int = Field(ge=0)
    y: int = Field(ge=0)
    width: int = Field(gt=0)
    height: int = Field(gt=0)
    word_indices: List[int] = Field(default_factory=list)
    mapping_ambiguous: bool = False


class DetectionEntity(BaseModel):
    """Single detected PII entity with provenance, validation, and user selection state."""

    id: str
    entity: str
    masked_value: str
    start: int = Field(ge=0)
    end: int = Field(ge=0)
    confidence: float = Field(ge=0.0, le=1.0)
    source: DetectionSource
    validation: ValidationStatus = "unverified"
    category: SensitivityCategory = "Other"
    selected: bool = False
    bbox: Optional[BoundingBox] = None
    note: Optional[str] = None


class TextDetectRequest(BaseModel):
    """Request payload for text PII detection."""

    text: str = Field(..., max_length=100_000)
    enabled_categories: Optional[List[str]] = None
    include_sensitivity: bool = True


class RiskAssessment(BaseModel):
    """Explainable privacy risk score computed from detected entities and document context."""

    level: Literal["Low", "Medium", "High", "Critical"]
    score: int = Field(ge=0, le=100)
    reasons: List[str] = Field(default_factory=list)


class TextDetectResponse(BaseModel):
    """Response payload for text PII detection."""

    detections: List[DetectionEntity]
    entity_counts: Dict[str, int]
    sensitivity_summary: Optional[Dict[str, float]] = None
    risk_assessment: Optional[RiskAssessment] = None
    processing_time_ms: float
    model_used: str


class RedactionSpan(BaseModel):
    """Explicit span selected by user for redaction."""

    id: Optional[str] = None
    entity: str
    start: int = Field(ge=0)
    end: int = Field(gt=0)
    replacement: Optional[str] = None

    @field_validator("end")
    @classmethod
    def end_after_start(cls, v: int, info) -> int:
        start = info.data.get("start", 0)
        if v <= start:
            raise ValueError("end must be greater than start")
        return v


class TextRedactRequest(BaseModel):
    """Request payload for selective text redaction."""

    text: str = Field(..., max_length=100_000)
    selected_spans: List[RedactionSpan]


class TextRedactResponse(BaseModel):
    """Response payload for selective text redaction."""

    sanitized_text: str
    redacted_count: int
    applied_entities: List[str]
    validation_passed: bool = True
    remaining_exposed: List[str] = Field(default_factory=list)


class OCRWord(BaseModel):
    """Single word extracted by Tesseract OCR with pixel coordinates."""

    index: int
    text: str
    x: int
    y: int
    width: int
    height: int
    confidence: float
    char_start: int
    char_end: int
    line_num: int = 0
    block_num: int = 0


class ImageOCRResponse(BaseModel):
    """OCR extraction result."""

    full_text: str
    words: List[OCRWord]
    image_width: int
    image_height: int
    ocr_engine: str
    processing_time_ms: float


class ImageDetectResponse(BaseModel):
    """Combined OCR + PII detection + span-to-bbox mapping result."""

    full_text: str
    words: List[OCRWord]
    detections: List[DetectionEntity]
    risk_assessment: Optional[RiskAssessment] = None
    image_width: int
    image_height: int
    processing_time_ms: float
    model_used: str


class ManualBox(BaseModel):
    """User-drawn manual redaction box."""

    x: int = Field(ge=0)
    y: int = Field(ge=0)
    width: int = Field(gt=0)
    height: int = Field(gt=0)
    label: str = "MANUAL"


class ImageRedactResponse(BaseModel):
    """Response metadata when returning JSON verification or base64 preview."""

    redacted_image_base64: str
    mime_type: str
    redacted_regions_count: int
    exif_stripped: bool
    verification: "ImageVerifyResponse"


class ImageVerifyResponse(BaseModel):
    """Second-pass OCR + visual verification result."""

    passed: bool
    residual_detections: List[DetectionEntity]
    residual_text_length: int
    checks: Dict[str, str] = Field(default_factory=dict)
    warning: Optional[str] = None
    disclaimer: str = (
        "Second-pass OCR and visual checks verify readable text, structured PII, QR/barcodes, "
        "and faces. Passing these checks reduces risk but is not a mathematical proof of complete privacy."
    )


class ModelStatusResponse(BaseModel):
    """Status of loaded AI/ML models and OCR engine."""

    bert_loaded: bool
    bert_model_path: str
    bert_device: str
    sensitivity_classifier_loaded: bool
    ocr_available: bool
    ocr_version: Optional[str] = None
    supported_entities: List[str]
    indian_validators_active: bool


class HealthResponse(BaseModel):
    """Backend health check response."""

    status: str
    version: str
    local_only: bool


class StatsResponse(BaseModel):
    """Privacy-safe aggregate statistics (no PII values stored)."""

    total_scans: int
    text_scans: int
    image_scans: int
    total_entities_detected: int
    entities_redacted: int
    text_protected_count: int
    images_protected_count: int
    recent_activity: List[Dict[str, str]]
