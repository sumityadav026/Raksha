# Known Limitations

Raksha is designed to be honest about its security boundaries and technical limitations:

1. **Browser-Only Scope**: As a Chrome Manifest V3 extension, Raksha only operates inside supported Chrome browser tabs. It does **not** protect native desktop or mobile applications (such as native WhatsApp Desktop, WhatsApp Mobile, or native email clients).
2. **Not a Universal Network Firewall**: Raksha intercepts standard `<input type="file">` and `drop` upload flows on supported websites. Custom binary WebSocket streams, WebRTC screen sharing, or clipboard paste uploads that bypass standard file inputs are not universally intercepted.
3. **OCR Errors & Visual Complexity**: Tesseract OCR accuracy degrades on low-resolution images, heavy compression artifacts, stylized/handwritten fonts, skewed text, or low-contrast backgrounds. Missed OCR text will not be detected automatically; users should use the **Draw Manual Box** tool for such regions.
4. **Model False Positives & False Negatives**:
   - Fine-tuned BERT NER may miss unusual names or Indian regional entities not well-represented in AI4Privacy, or flag non-sensitive words as entities.
   - Verhoeff checksum validation on Aadhaar-like numbers and Luhn validation on card numbers verify structural mathematical validity only—they do **not** prove an identifier is genuine or issued to a real person.
5. **Limits of Second-Pass OCR Verification**: Second-pass OCR checks whether machine-readable text remains in the exported image. Passing second-pass OCR reduces risk but is **not** a mathematical proof that no information remains (e.g., partial glyphs or non-textual visual cues).
6. **Original File on User Device**: Redaction creates a new sanitized copy for upload; it does not delete the original file from the user's local filesystem.
7. **Live Website DOM Changes**: Third-party web apps (WhatsApp Web, Gmail, Instagram Web, LinkedIn, Telegram Web) update their DOM structures frequently; adapter selectors may require periodic maintenance.
