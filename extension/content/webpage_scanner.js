/**
 * Raksha Automatic Webpage DOM Extractor & Non-Destructive Highlighter.
 * - Extracts visible text from headings, paragraphs, tables, labels, list items,
 *   contenteditable areas, and non-sensitive inputs without modifying the DOM.
 * - Maps detected character spans back to exact DOM Text nodes using Range.getClientRects()
 *   to render non-destructive highlight overlays with entity labels and confidence scores.
 */
(function () {
  if (window.__RAKSHA_WEBPAGE_SCANNER__) return;
  window.__RAKSHA_WEBPAGE_SCANNER__ = true;

  const SKIP_TAGS = new Set([
    'SCRIPT', 'STYLE', 'NOSCRIPT', 'SVG', 'CANVAS', 'TEMPLATE', 'IFRAME', 'OBJECT', 'NAV', 'FOOTER'
  ]);
  const SENSITIVE_ATTR_RE = /password|passwd|cvv|cvc|cc-number|cardnumber|pin|otp/i;
  const OVERLAY_ID = 'raksha-highlight-overlay-root';

  let lastSegments = [];
  let lastExtractedHash = '';

  const CATEGORY_COLORS = {
    'Government ID': { border: '#f43f5e', bg: 'rgba(244, 63, 94, 0.16)', badge: '#be123c' },
    Financial: { border: '#f59e0b', bg: 'rgba(245, 158, 11, 0.16)', badge: '#b45309' },
    Contact: { border: '#38bdf8', bg: 'rgba(56, 189, 248, 0.16)', badge: '#0369a1' },
    Personal: { border: '#10b981', bg: 'rgba(16, 185, 129, 0.16)', badge: '#047857' },
    Location: { border: '#a78bfa', bg: 'rgba(167, 139, 250, 0.16)', badge: '#6d28d9' },
    Credentials: { border: '#fb7185', bg: 'rgba(251, 113, 133, 0.16)', badge: '#9f1239' },
    Other: { border: '#94a3b8', bg: 'rgba(148, 163, 184, 0.16)', badge: '#334155' },
  };

  function isElementVisible(el) {
    if (!el || el.nodeType !== Node.ELEMENT_NODE) return false;
    if (SKIP_TAGS.has(el.tagName)) return false;
    if (el.id === OVERLAY_ID || el.id === 'raksha-privacy-modal-host' || el.id === 'raksha-presubmit-host') {
      return false;
    }
    if (el.getAttribute('aria-hidden') === 'true' || el.hidden) return false;
    const style = window.getComputedStyle(el);
    if (style.display === 'none' || style.visibility === 'hidden' || style.opacity === '0') {
      return false;
    }
    return true;
  }

  function isSensitiveInput(el) {
    if (!el) return false;
    if (el.tagName === 'INPUT' && (el.type || '').toLowerCase() === 'password') return true;
    const attrs = `${el.name || ''} ${el.id || ''} ${el.getAttribute?.('autocomplete') || ''}`;
    return SENSITIVE_ATTR_RE.test(attrs);
  }

  function extractVisibleDomText(maxChars = 25000) {
    const segments = [];
    const parts = [];
    let cursor = 0;

    if (!document.body) {
      return { text: '', segments: [], url: window.location.hostname, fullUrl: window.location.href };
    }

    function walkRoot(rootNode) {
      const walker = document.createTreeWalker(rootNode, NodeFilter.SHOW_TEXT, {
        acceptNode(node) {
          const raw = node.nodeValue || '';
          if (!raw.trim()) return NodeFilter.FILTER_REJECT;
          let parent = node.parentElement;
          while (parent && parent !== rootNode) {
            if (!isElementVisible(parent) || isSensitiveInput(parent)) {
              return NodeFilter.FILTER_REJECT;
            }
            parent = parent.parentElement;
          }
          return NodeFilter.FILTER_ACCEPT;
        },
      });

      let node;
      while ((node = walker.nextNode())) {
        const val = node.nodeValue;
        if (cursor + val.length + 1 > maxChars) break;
        if (parts.length > 0) {
          parts.push('\n');
          cursor += 1;
        }
        const start = cursor;
        parts.push(val);
        cursor += val.length;
        segments.push({ kind: 'text', node, start, end: cursor });
      }

      // Traverse supported open Shadow DOM roots
      const allEls = rootNode.querySelectorAll ? rootNode.querySelectorAll('*') : [];
      for (let i = 0; i < allEls.length; i++) {
        if (allEls[i].shadowRoot && isElementVisible(allEls[i])) {
          walkRoot(allEls[i].shadowRoot);
        }
      }
    }

    walkRoot(document.body);

    // Also include non-sensitive textarea / text input values
    const inputs = document.querySelectorAll('textarea, input[type="text"], input[type="email"], input[type="search"]');
    inputs.forEach((inp) => {
      if (!isElementVisible(inp) || isSensitiveInput(inp)) return;
      const val = (inp.value || '').trim();
      if (!val || cursor + val.length + 1 > maxChars) return;
      if (parts.length > 0) {
        parts.push('\n');
        cursor += 1;
      }
      const start = cursor;
      parts.push(val);
      cursor += val.length;
      segments.push({ kind: 'input', element: inp, start, end: cursor });
    });

    const text = parts.join('');
    lastSegments = segments;
    lastExtractedHash = `${text.length}:${text.slice(0, 120)}:${text.slice(-120)}`;

    return {
      text,
      url: window.location.hostname || 'local-file',
      fullUrl: window.location.href,
      segmentCount: segments.length,
    };
  }

  function clearHighlights() {
    const existing = document.getElementById(OVERLAY_ID);
    if (existing) existing.remove();
  }

  function highlightDetections(detections) {
    clearHighlights();
    if (!detections || detections.length === 0 || lastSegments.length === 0) return 0;

    const root = document.createElement('div');
    root.id = OVERLAY_ID;
    root.style.cssText = 'position:absolute;top:0;left:0;width:0;height:0;z-index:2147483640;pointer-events:none;';
    document.documentElement.appendChild(root);

    let rendered = 0;
    const scrollX = window.scrollX || window.pageXOffset || 0;
    const scrollY = window.scrollY || window.pageYOffset || 0;

    detections.forEach((det) => {
      const palette = CATEGORY_COLORS[det.category] || CATEGORY_COLORS.Other;
      const matching = lastSegments.filter((s) => s.end > det.start && s.start < det.end);

      matching.forEach((seg) => {
        if (seg.kind === 'text' && seg.node && seg.node.isConnected) {
          try {
            const localStart = Math.max(0, det.start - seg.start);
            const localEnd = Math.min(seg.node.nodeValue.length, det.end - seg.start);
            if (localEnd <= localStart) return;
            const range = document.createRange();
            range.setStart(seg.node, localStart);
            range.setEnd(seg.node, localEnd);
            const rects = range.getClientRects();
            for (let i = 0; i < rects.length; i++) {
              const r = rects[i];
              if (r.width < 2 || r.height < 2) continue;
              const box = document.createElement('div');
              box.style.cssText = `
                position:absolute;
                left:${r.left + scrollX - 2}px;
                top:${r.top + scrollY - 1}px;
                width:${r.width + 4}px;
                height:${r.height + 2}px;
                background:${palette.bg};
                border:1.5px solid ${palette.border};
                border-radius:3px;
                pointer-events:none;
              `;
              if (i === 0) {
                const tag = document.createElement('span');
                tag.textContent = `${det.entity} ${Math.round(det.confidence * 100)}%`;
                tag.style.cssText = `
                  position:absolute;
                  top:-15px;
                  left:0;
                  background:${palette.badge};
                  color:#fff;
                  font-size:9px;
                  font-weight:700;
                  font-family:Inter,-apple-system,sans-serif;
                  padding:1px 4px;
                  border-radius:3px;
                  white-space:nowrap;
                `;
                box.appendChild(tag);
              }
              root.appendChild(box);
              rendered++;
            }
          } catch {
            // ignore detached text nodes
          }
        } else if (seg.kind === 'input' && seg.element && seg.element.isConnected) {
          const r = seg.element.getBoundingClientRect();
          if (r.width < 4 || r.height < 4) return;
          const box = document.createElement('div');
          box.style.cssText = `
            position:absolute;
            left:${r.left + scrollX}px;
            top:${r.top + scrollY}px;
            width:${r.width}px;
            height:${r.height}px;
            border:2px solid ${palette.border};
            border-radius:4px;
            pointer-events:none;
          `;
          root.appendChild(box);
          rendered++;
        }
      });
    });

    return rendered;
  }

  // Debounced dynamic DOM change observer (only notifies if content hash actually changed)
  let domTimer = null;
  if (document.body) {
    const observer = new MutationObserver(() => {
      if (!lastExtractedHash) return;
      clearTimeout(domTimer);
      domTimer = setTimeout(() => {
        const sample = (document.body?.innerText || '').slice(0, 25000);
        const nextHash = `${sample.length}:${sample.slice(0, 120)}:${sample.slice(-120)}`;
        if (nextHash !== lastExtractedHash && chrome?.runtime?.id) {
          chrome.runtime.sendMessage({
            type: 'RAKSHA_PAGE_CHANGED',
            payload: { url: window.location.hostname, reason: 'dom_updated' },
          }).catch(() => {});
        }
      }, 1800);
    });
    observer.observe(document.body, { childList: true, subtree: true });
  }

  chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
    if (msg?.type === 'RAKSHA_EXTRACT_PAGE_TEXT') {
      const extracted = extractVisibleDomText();
      sendResponse({ ok: true, ...extracted });
    } else if (msg?.type === 'RAKSHA_HIGHLIGHT_PAGE') {
      const count = highlightDetections(msg.payload?.detections || []);
      sendResponse({ ok: true, highlighted: count });
    } else if (msg?.type === 'RAKSHA_CLEAR_HIGHLIGHTS') {
      clearHighlights();
      sendResponse({ ok: true });
    }
  });
})();
