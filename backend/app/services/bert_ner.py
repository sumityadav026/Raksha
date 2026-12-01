"""Local BERT token-classification inference service for contextual PII detection."""

import uuid
from typing import Dict, List, Optional, Tuple

import torch
from transformers import AutoModelForTokenClassification, AutoTokenizer

from app.core.config import settings
from app.core.security import logger, mask_sensitive_value
from app.schemas.pii import DetectionEntity, SensitivityCategory


_ENTITY_CATEGORY_MAP: Dict[str, SensitivityCategory] = {
    "PERSON": "Personal",
    "FIRSTNAME": "Personal",
    "LASTNAME": "Personal",
    "MIDDLENAME": "Personal",
    "USERNAME": "Credentials",
    "EMAIL": "Contact",
    "PHONE": "Contact",
    "PHONENUMBER": "Contact",
    "ADDRESS": "Location",
    "STREET": "Location",
    "CITY": "Location",
    "STATE": "Location",
    "ZIPCODE": "Location",
    "LOCATION": "Location",
    "CREDITCARDNUMBER": "Financial",
    "IBAN": "Financial",
    "ACCOUNTNUMBER": "Financial",
    "BIC": "Financial",
    "SSN": "Government ID",
    "PASSPORT": "Government ID",
    "DRIVERLICENSE": "Government ID",
    "IDCARD": "Government ID",
    "PASSWORD": "Credentials",
    "PIN": "Credentials",
    "DATE": "Personal",
    "DATE_OF_BIRTH": "Personal",
    "BOD": "Personal",
    "DOB": "Personal",
    "AGE": "Personal",
    "GENDER": "Personal",
    "SEX": "Personal",
    "POSTAL_CODE": "Location",
    "ORGANIZATION": "Other",
    "IP": "Credentials",
    "MAC": "Credentials",
    "URL": "Contact",
}


_ENTITY_CONFIDENCE_THRESHOLDS: Dict[str, float] = {
    "PERSON": 0.50,
    "DATE": 0.62,
    "TIME": 0.65,
    "BUILDING": 0.62,
    "USERNAME": 0.65,
    "PASS": 0.65,
}

_WORD_SNAP_ENTITIES = {"PERSON", "CITY", "STATE", "COUNTRY", "STREET", "USERNAME"}

_BERT_LABEL_NORMALIZE: Dict[str, str] = {
    "BOD": "DATE_OF_BIRTH",
    "SEX": "GENDER",
    "POSTCODE": "POSTAL_CODE",
}

_SURNAME_SKIP = {
    "University", "College", "Institute", "School", "Bank", "Limited", "Ltd",
    "Inc", "Corp", "Solutions", "Services", "Technologies", "Foundation",
    "Road", "Street", "Nagar", "Colony", "India", "Punjab", "Karnataka",
    "Email", "Phone", "Address", "Birthday", "Gender", "Language", "Repositories",
    "Name", "Student", "Employee", "User", "Profile", "Basic", "Info", "Contact",
    "Dear", "Hello", "Hi", "From", "To", "Subject", "Signed", "By", "At", "In", "On",
}


def _snap_to_word_boundaries(text: str, start: int, end: int) -> Tuple[int, int]:
    """Expand a subword-aligned span to full alphanumeric word boundaries to prevent partial-word leakage."""
    n = len(text)
    s = max(0, min(start, n))
    e = max(0, min(end, n))
    while s > 0 and text[s - 1].isalnum():
        s -= 1
    while e < n and text[e].isalnum():
        e += 1
    return s, e


def _expand_person_full_name(text: str, start: int, end: int) -> Tuple[int, int]:
    """Include immediately adjacent capitalized first/last name on the same line."""
    n = len(text)
    s, e = start, end
    # Look backward on the same line for a capitalized first name
    if s >= 3 and text[s - 1] in (" ", "\t"):
        i = s - 2
        while i >= 0 and text[i].isalpha():
            i -= 1
        prev_start = i + 1
        prev_word = text[prev_start : s - 1]
        if (
            2 <= len(prev_word) <= 24
            and prev_word[0].isupper()
            and prev_word[1:].islower()
            and prev_word not in _SURNAME_SKIP
            and (prev_start == 0 or not text[prev_start - 1].isalnum())
        ):
            s = prev_start
    # Look forward on the same line for a capitalized surname
    if e < n and text[e] in (" ", "\t"):
        rest = text[e + 1 :]
        j = 0
        while j < len(rest) and rest[j].isalpha():
            j += 1
        if 2 <= j <= 24:
            next_word = rest[:j]
            if next_word[0].isupper() and next_word[1:].islower() and next_word not in _SURNAME_SKIP:
                e = e + 1 + j
    return s, e


class BertPIIService:
    """Singleton wrapper around the fine-tuned BERT NER model."""

    def __init__(self) -> None:
        self.model = None
        self.tokenizer = None
        self.id2label: Dict[int, str] = {}
        self.device: str = "cpu"
        self.loaded: bool = False
        self.model_path: str = str(settings.model_dir)

    def load(self) -> bool:
        """Load the fine-tuned model and tokenizer once into memory."""
        if self.loaded:
            return True

        model_dir = settings.model_dir
        if not model_dir.exists() or not (model_dir / "config.json").exists():
            logger.info("Fine-tuned BERT model not found at %s; running with structured detectors until trained.", model_dir)
            self.loaded = False
            return False

        try:
            if torch.backends.mps.is_available():
                self.device = "mps"
            elif torch.cuda.is_available():
                self.device = "cuda"
            else:
                self.device = "cpu"

            self.tokenizer = AutoTokenizer.from_pretrained(str(model_dir), use_fast=True)
            self.model = AutoModelForTokenClassification.from_pretrained(str(model_dir))
            self.model.to(self.device)
            self.model.eval()
            self.id2label = {int(k): v for k, v in self.model.config.id2label.items()}
            self.loaded = True
            logger.info("Loaded Raksha BERT NER model on device=%s", self.device)
            return True
        except Exception as exc:
            logger.error("Failed to load BERT NER model: %s", type(exc).__name__)
            self.loaded = False
            return False

    def supported_entities(self) -> List[str]:
        if not self.loaded:
            return []
        entities = set()
        for lbl in self.id2label.values():
            if lbl != "O" and "-" in lbl:
                entities.add(lbl.split("-", 1)[1])
        return sorted(entities)

    def detect(self, text: str) -> List[DetectionEntity]:
        """Run contextual BERT NER with sliding window and offset mapping."""
        if not self.loaded or not text.strip():
            return []

        encoded = self.tokenizer(
            text,
            return_offsets_mapping=True,
            return_overflowing_tokens=True,
            max_length=settings.max_sequence_length,
            stride=32,
            truncation=True,
            padding=False,
        )

        raw_spans: List[Tuple[int, int, str, float]] = []

        num_chunks = len(encoded["input_ids"])
        for chunk_idx in range(num_chunks):
            input_ids = torch.tensor([encoded["input_ids"][chunk_idx]], device=self.device)
            attention_mask = torch.tensor([encoded["attention_mask"][chunk_idx]], device=self.device)
            offsets = encoded["offset_mapping"][chunk_idx]

            with torch.no_grad():
                logits = self.model(input_ids=input_ids, attention_mask=attention_mask).logits
                probs = torch.softmax(logits, dim=-1)[0]
                pred_ids = torch.argmax(probs, dim=-1).tolist()
                pred_scores = probs.max(dim=-1).values.tolist()

            current_ent: Optional[str] = None
            current_start: int = -1
            current_end: int = -1
            current_scores: List[float] = []

            for tok_idx, (pred_id, score, (c_start, c_end)) in enumerate(
                zip(pred_ids, pred_scores, offsets)
            ):
                # Special tokens have (0, 0) offset
                if c_start == 0 and c_end == 0:
                    continue

                label = self.id2label.get(pred_id, "O")
                is_same_word_cont = (
                    current_ent is not None
                    and c_start == current_end
                    and label == f"I-{current_ent}"
                    and score >= 0.35
                )
                if label == "O" or (score < settings.bert_confidence_threshold and not is_same_word_cont):
                    if current_ent is not None:
                        raw_spans.append(
                            (current_start, current_end, current_ent, sum(current_scores) / len(current_scores))
                        )
                        current_ent = None
                        current_scores = []
                    continue

                prefix, ent_type = label.split("-", 1) if "-" in label else ("B", label)

                if prefix == "B" or current_ent != ent_type:
                    if current_ent is not None:
                        raw_spans.append(
                            (current_start, current_end, current_ent, sum(current_scores) / len(current_scores))
                        )
                    current_ent = ent_type
                    current_start = c_start
                    current_end = c_end
                    current_scores = [score]
                else:
                    # Continue I- entity
                    current_end = c_end
                    current_scores.append(score)

            if current_ent is not None:
                raw_spans.append(
                    (current_start, current_end, current_ent, sum(current_scores) / len(current_scores))
                )

        # Deduplicate spans from overlapping stride windows & snap word-level entities
        deduped: Dict[Tuple[int, int, str], float] = {}
        for s, e, ent, conf in raw_spans:
            if e <= s:
                continue
            norm_ent = _BERT_LABEL_NORMALIZE.get(ent.upper(), ent.upper())
            min_conf = _ENTITY_CONFIDENCE_THRESHOLDS.get(ent.upper(), settings.bert_confidence_threshold)
            if conf < min_conf:
                continue
            if norm_ent in _WORD_SNAP_ENTITIES:
                s, e = _snap_to_word_boundaries(text, s, e)
            if norm_ent == "PERSON":
                s, e = _expand_person_full_name(text, s, e)
            key = (s, e, norm_ent)
            if key not in deduped or conf > deduped[key]:
                deduped[key] = conf

        detections: List[DetectionEntity] = []
        for (s, e, ent), conf in sorted(deduped.items(), key=lambda x: x[0][0]):
            snippet = text[s:e]
            if not snippet.strip():
                continue
            category = _ENTITY_CATEGORY_MAP.get(ent.upper(), "Other")
            detections.append(
                DetectionEntity(
                    id=f"det_{uuid.uuid4().hex[:10]}",
                    entity=ent,
                    masked_value=mask_sensitive_value(snippet, ent),
                    start=s,
                    end=e,
                    confidence=round(conf, 4),
                    source="bert",
                    validation="contextual",
                    category=category,
                    selected=False,
                )
            )

        return detections


bert_pii_service = BertPIIService()
