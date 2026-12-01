# Raksha FastAPI Reference (`/api/v1`)

Base URL: `http://127.0.0.1:8000/api/v1`

- `GET /health` — Backend liveness and local-only status.
- `GET /model/status` — BERT NER load state, device (`mps`/`cuda`/`cpu`), Tesseract OCR availability/version, and supported entity types.
- `GET /stats` — Privacy-safe aggregate scan/redaction counts and entity-type activity log.
- `POST /stats/clear` — Reset aggregate statistics.
- `POST /text/detect` — Run Hybrid PII detection (BERT NER + Indian structured rules/checksums).
- `POST /text/redact` — Apply selective, offset-safe back-to-front text redaction for user-selected spans.
- `POST /image/ocr` — Extract Tesseract OCR full text and word-level bounding boxes.
- `POST /image/detect` — Run OCR + Hybrid PII detection + character-span-to-bounding-box mapping.
- `POST /image/redact` — Irreversibly overwrite selected pixel boxes, strip EXIF/metadata, run second-pass OCR verification, and return base64 redacted image + verification report.
- `POST /image/verify` — Run second-pass OCR verification on an exported image.
