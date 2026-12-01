# Raksha System Architecture

```
┌─────────────────────────────────────────────────────────────────────────┐
│                         Chrome Browser (User)                           │
│                                                                         │
│  ┌──────────────────────┐   ┌───────────────────────┐                   │
│  │  Supported Websites  │   │   Raksha Extension    │                   │
│  │  - WhatsApp Web      │◄──┤  - Content Interceptor│                   │
│  │  - Gmail             │   │  - Site Adapters      │                   │
│  │  - Instagram Web     │   │  - Shadow DOM Modal   │                   │
│  │  - LinkedIn          │   │  - Side Panel & Popup │                   │
│  │  - Telegram Web      │   └───────────┬───────────┘                   │
│  └──────────────────────┘               │                               │
└─────────────────────────────────────────┼───────────────────────────────┘
                                          │ HTTP (127.0.0.1:8000)
                                          │ Origin + CORS Restricted
┌─────────────────────────────────────────▼───────────────────────────────┐
│                   Local FastAPI Backend (127.0.0.1)                     │
│                                                                         │
│  ┌──────────────────┐  ┌────────────────────┐  ┌─────────────────────┐  │
│  │ Hybrid PII Engine│  │ Tesseract OCR      │  │ Irreversible Image  │  │
│  │ - BERT NER (MPS) │  │ - Word BBoxes      │  │ Redactor            │  │
│  │ - Indian Rules   │  │ - Span-to-BBox Map │  │ - Pixel Overwrite   │  │
│  │ - Verhoeff/Luhn  │  │ - 2nd-Pass Verify  │  │ - EXIF/Meta Strip   │  │
│  └──────────────────┘  └────────────────────┘  └─────────────────────┘  │
└─────────────────────────────────────────────────────────────────────────┘
```

## Component Responsibilities
1. **Extension Content Interceptor & Site Adapters**: Pauses outgoing `<input type="file">` and `drop` image events, displays an isolated Shadow DOM review modal, and uses `DataTransfer` with strict post-assignment verification so the original file is never uploaded when protection is active.
2. **Background Service Worker**: Relays local `127.0.0.1:8000` API calls from HTTPS content scripts to avoid mixed-content/CSP restrictions and manages user settings in `chrome.storage.local`.
3. **FastAPI Local Backend**: Loads the fine-tuned BERT NER model once at startup, validates uploaded images via magic bytes (`PNG`, `JPEG`, `WebP`), runs Tesseract OCR + Hybrid PII detection, and returns newly encoded, metadata-stripped redacted images.
4. **React Frontend**: Provides a full-screen Dashboard, Text Protection, Image Protection (with interactive Canvas + manual box drawing), and Settings.
