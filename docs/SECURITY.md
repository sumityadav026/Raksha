# Raksha Security Architecture & Guarantees

## 1. Local-Only Processing
- The FastAPI backend binds to `127.0.0.1:8000` by default.
- Original images and text are processed locally in memory using local BERT weights and local Tesseract OCR.
- No sensitive text or images are sent to external AI APIs or third-party cloud services.

## 2. No Sensitive Data Persistence or Logging
- Application logs record only scan counts and entity counts (`Detected 3 entities`), never raw text, matched PII strings, or image contents.
- `stats_service.py` stores only aggregate counters and entity-type labels (e.g., `EMAIL, PAN`).
- UI and detection responses display masked values (`ra***@example.com`) rather than unnecessary plaintext secrets.

## 3. Irreversible Pixel Redaction & Metadata Stripping
- Selected image regions are overwritten directly in the decoded RGB NumPy pixel buffer (`arr[y:y2, x:x2] = fill_rgb`).
- Raksha does **not** use CSS blur, semi-transparent overlays, or removable HTML/SVG layers.
- A brand-new `PIL.Image.fromarray(arr)` object is encoded to PNG/JPEG/WebP, stripping EXIF, XMP, and ICC metadata.

## 4. Upload Interception & Verification
- When an image is selected on a supported site, the original `change` or `drop` event is paused (`stopImmediatePropagation` + `preventDefault`) and the input value is cleared.
- After user approval, the redacted file is assigned via `DataTransfer` and verified (`name` and `size` match) before dispatching the upload event.
- If `DataTransfer` replacement fails, Raksha blocks the upload and warns the user instead of silently allowing the original file through.

## 5. API & Origin Controls
- CORS and `verify_local_client` restrict access to `http://localhost:5173`, `http://127.0.0.1:5173`, and `chrome-extension://*` origins. Requests from arbitrary web origins receive `403 Forbidden`.
- Optional `RAKSHA_LOCAL_API_TOKEN` header (`X-Raksha-Token`) is supported for stricter local authentication.
- Uploaded files are validated by magic bytes (`PNG`, `JPEG`, `WebP`) and capped at 15 MB.

## 6. Password Field Protection
- `dom_password_guard.js` inspects `input[type="password"]` purely at the DOM level and never reads or transmits password values to BERT or the backend.
