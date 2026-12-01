# Raksha — AI-Powered Browser Privacy Shield

Raksha is a local-first, AI-powered browser privacy protection system that detects sensitive information in text and images before users share them through websites.

Core workflow:
**Detect → Identify → Select → Redact → Verify → Preview → Approve → Share Safely**

Raksha never automatically hides every detected entity. Users remain in full control of which entities or image regions are redacted.

## Key Features
- **Hybrid PII Detection Engine**: Combines a fine-tuned BERT token-classification model (`bert-base-cased` trained on `ai4privacy/pii-masking-300k`) with an Indian-specific structured identifier & checksum layer (Aadhaar Verhoeff, Credit/Debit Card Luhn, PAN, IFSC, UPI ID, Indian mobile numbers, Bank Account, PIN code, Email).
- **Selective Text Protection**: Offset-safe back-to-front replacement preserving punctuation, Unicode, and formatting, with manual span selection and side-by-side comparison.
- **Irreversible Image Redaction**: Local Tesseract OCR with word bounding boxes, character-span-to-bounding-box mapping (including partial-word interpolation), interactive Canvas selection + manual box drawing, pixel-level opaque replacement (no CSS blur or overlays), EXIF/metadata stripping, and second-pass OCR verification.
- **Chrome Extension (Manifest V3)**: File input and drag-and-drop interception with `DataTransfer` replacement verification for WhatsApp Web, Gmail, Instagram Web, LinkedIn, and Telegram Web (browser-only scope), plus DOM-based `input[type="password"]` inspection, popup, and side panel.
- **Polished Security Dashboard**: React + Vite + Tailwind CSS UI displaying real local backend metrics, model status, and privacy-safe activity metadata.

## Project Structure
```
Raksha/
├── backend/
│   ├── app/
│   │   ├── api/routes.py          # FastAPI v1 endpoints
│   │   ├── core/config.py         # Settings & limits
│   │   ├── core/security.py       # Origin checks, MIME magic-byte validation, privacy-safe logging
│   │   ├── schemas/pii.py         # Pydantic request/response schemas
│   │   └── services/
│   │       ├── bert_ner.py        # Local BERT NER singleton inference
│   │       ├── indian_pii.py      # Verhoeff, Luhn, PAN, IFSC, UPI, PIN, Phone, Email rules
│   │       ├── hybrid_detector.py # Deduplicated merge engine
│   │       ├── ocr_service.py     # Tesseract OCR + span-to-bbox mapping
│   │       ├── image_redactor.py  # Pixel overwrite + EXIF stripping
│   │       ├── text_redactor.py   # Offset-safe selective text redaction
│   │       └── stats_service.py   # Privacy-safe aggregate counters
│   ├── datasets/                  # AI4Privacy dataset inspection script & report
│   ├── evaluation/                # Held-out test evaluation metrics
│   ├── models/                    # Fine-tuned BERT checkpoint
│   ├── training/                  # Reproducible training & evaluation pipeline
│   └── tests/                     # Pytest unit & API integration tests
├── frontend/                      # React + Vite + Tailwind CSS dashboard
├── extension/                     # Chrome Manifest V3 extension
├── docs/                          # Architecture, Dataset, Training, Security, Limitations, API docs
├── tests/e2e/                     # Mock website adapter verification harness
└── requirements.txt
```

## Setup & Running

### 1. Backend Setup
```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```
Ensure Tesseract OCR (`tesseract`) is installed on your system (e.g. `brew install tesseract` on macOS).

Start the local FastAPI backend:
```bash
PYTHONPATH=backend .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000
```

### 2. Frontend Setup
```bash
cd frontend
npm install
npm run dev
```
Open `http://127.0.0.1:5173`.

### 3. Chrome Extension Installation
1. Open Chrome and navigate to `chrome://extensions`.
2. Enable **Developer mode** (top right).
3. Click **Load unpacked** and select the `extension/` directory.

### 4. Dataset Inspection & Model Training
```bash
.venv/bin/python backend/datasets/inspect_ai4privacy.py
.venv/bin/python backend/training/train_bert_ner.py --epochs 3 --max-train-samples 12000 --max-val-samples 2000 --max-test-samples 2000
```

### 5. Running Tests
```bash
PYTHONPATH=backend .venv/bin/pytest backend/tests -v
```

## Documentation
- [Architecture](docs/ARCHITECTURE.md)
- [Dataset & Licensing](docs/DATASET.md)
- [Model Training & Evaluation](docs/MODEL_TRAINING.md)
- [Security](docs/SECURITY.md)
- [Limitations](docs/LIMITATIONS.md)
- [API Reference](docs/API.md)
