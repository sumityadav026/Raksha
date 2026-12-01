/**
 * Raksha Webpage Scanner, Input-Field Monitor, and Pre-Submit Privacy Guard.
 * - Never inspects input[type="password"] or payment card/CVV fields.
 * - Never silently modifies or submits user content.
 */
(function () {
  const SENSITIVE_FIELD_RE = /password|passwd|cvv|cvc|cc-number|cardnumber|pin|otp/i;
  let lastWarnedHash = '';
  let bypassNextSubmit = new WeakSet();

  function isExcludedField(el) {
    if (!el) return true;
    if (el.tagName === 'INPUT') {
      const type = (el.type || '').toLowerCase();
      if (type === 'password' || type === 'hidden' || type === 'file') return true;
      if (!['text', 'email', 'search', 'url', 'tel', ''].includes(type)) return true;
    }
    const attrs = `${el.name || ''} ${el.id || ''} ${el.getAttribute?.('autocomplete') || ''}`;
    return SENSITIVE_FIELD_RE.test(attrs);
  }

  function getFieldText(el) {
    if (!el) return '';
    if (el.isContentEditable) return el.innerText || '';
    return el.value || '';
  }

  function setFieldText(el, newText) {
    if (!el) return;
    if (el.isContentEditable) {
      el.innerText = newText;
    } else {
      el.value = newText;
    }
    el.dispatchEvent(new Event('input', { bubbles: true }));
  }

  function sendBg(type, payload = {}) {
    return new Promise((resolve, reject) => {
      if (!chrome?.runtime?.id) {
        reject(new Error('Extension reloaded; refresh tab.'));
        return;
      }
      chrome.runtime.sendMessage({ type, payload }, (resp) => {
        if (chrome.runtime.lastError || !resp?.ok) {
          reject(new Error(chrome.runtime.lastError?.message || resp?.error || 'Backend offline'));
          return;
        }
        resolve(resp.data);
      });
    });
  }

  function showPreSubmitModal({ fieldEl, text, detections, risk, onAllow, onCancel }) {
    const existing = document.getElementById('raksha-presubmit-host');
    if (existing) existing.remove();

    const host = document.createElement('div');
    host.id = 'raksha-presubmit-host';
    host.style.cssText = 'position:fixed;inset:0;z-index:2147483646;';
    const shadow = host.attachShadow({ mode: 'closed' });

    const selectedIds = new Set();
    shadow.innerHTML = `
      <style>
        * { box-sizing: border-box; font-family: Inter, -apple-system, sans-serif; }
        .bg { position: fixed; inset: 0; background: rgba(2,6,23,0.75); display: flex; align-items: center; justify-content: center; padding: 16px; }
        .card { width: 100%; max-width: 480px; background: #0f172a; color: #f1f5f9; border: 1px solid #334155; border-radius: 12px; padding: 18px; box-shadow: 0 20px 45px rgba(0,0,0,0.6); }
        h3 { margin: 0 0 6px; font-size: 15px; color: #fbbf24; }
        p { margin: 0 0 10px; font-size: 12px; color: #cbd5e1; }
        .list { max-height: 180px; overflow-y: auto; display: flex; flex-direction: column; gap: 6px; margin: 10px 0; }
        .item { display: flex; gap: 8px; align-items: center; padding: 7px; border-radius: 8px; border: 1px solid #1e293b; background: #020617; font-size: 12px; cursor: pointer; }
        .btns { display: flex; gap: 8px; justify-content: flex-end; margin-top: 12px; }
        button { border: none; border-radius: 8px; padding: 8px 12px; font-size: 12px; font-weight: 600; cursor: pointer; }
        .cancel { background: #1e293b; color: #e2e8f0; }
        .allow { background: #b45309; color: #fff; }
        .redact { background: #059669; color: #fff; }
      </style>
      <div class="bg">
        <div class="card">
          <h3>Raksha Pre-Submit Privacy Warning (${risk?.level || 'Sensitive'} Risk)</h3>
          <p>Detected ${detections.length} potential PII entities in your outgoing text. Choose an action:</p>
          <div id="rk-ps-list" class="list"></div>
          <div class="btns">
            <button id="rk-ps-cancel" class="cancel">Cancel</button>
            <button id="rk-ps-allow" class="allow">Allow Original</button>
            <button id="rk-ps-redact" class="redact">Redact Selected &amp; Replace</button>
          </div>
        </div>
      </div>
    `;
    document.documentElement.appendChild(host);

    const listEl = shadow.getElementById('rk-ps-list');
    detections.forEach((d) => {
      const row = document.createElement('label');
      row.className = 'item';
      const cb = document.createElement('input');
      cb.type = 'checkbox';
      cb.onchange = () => {
        if (cb.checked) selectedIds.add(d.id);
        else selectedIds.delete(d.id);
      };
      const txt = document.createElement('span');
      txt.textContent = `${d.entity}: ${d.masked_value}`;
      row.appendChild(cb);
      row.appendChild(txt);
      listEl.appendChild(row);
    });

    shadow.getElementById('rk-ps-cancel').onclick = () => {
      host.remove();
      onCancel();
    };
    shadow.getElementById('rk-ps-allow').onclick = () => {
      host.remove();
      onAllow();
    };
    shadow.getElementById('rk-ps-redact').onclick = async () => {
      const chosen = detections.filter((d) => selectedIds.has(d.id));
      if (chosen.length === 0) return;
      try {
        const res = await sendBg('RAKSHA_TEXT_REDACT', {
          text,
          selected_spans: chosen.map((d) => ({
            id: d.id,
            entity: d.entity,
            start: d.start,
            end: d.end,
          })),
        });
        setFieldText(fieldEl, res.sanitized_text);
        host.remove();
      } catch {
        host.remove();
      }
    };
  }

  // Live typing monitor (debounced, non-intrusive badge)
  let typingTimer = null;
  document.addEventListener(
    'input',
    (e) => {
      const el = e.target;
      if (isExcludedField(el)) return;
      const text = getFieldText(el);
      if (text.trim().length < 10) return;
      clearTimeout(typingTimer);
      typingTimer = setTimeout(async () => {
        if (text === lastWarnedHash) return;
        try {
          const res = await sendBg('RAKSHA_TEXT_DETECT', { text, include_sensitivity: true });
          if (res.detections?.length > 0) {
            lastWarnedHash = text;
            el.dataset.rakshaDetectedCount = String(res.detections.length);
            el.title = `Raksha: ${res.detections.length} potential PII entities detected (${res.risk_assessment?.level || 'Check'})`;
          } else {
            delete el.dataset.rakshaDetectedCount;
          }
        } catch {
          // silent if backend offline during typing
        }
      }, 900);
    },
    true
  );

  // Pre-submit guard on standard HTML forms
  document.addEventListener(
    'submit',
    async (e) => {
      const form = e.target;
      if (!(form instanceof HTMLFormElement) || bypassNextSubmit.has(form)) return;
      if (form.querySelector('input[type="password"]')) return;

      const fields = Array.from(form.querySelectorAll('textarea, input[type="text"], input[type="email"]')).filter(
        (f) => !isExcludedField(f) && getFieldText(f).trim().length >= 8
      );
      if (fields.length === 0) return;

      const targetField = fields[0];
      const text = getFieldText(targetField);

      e.preventDefault();
      e.stopImmediatePropagation();

      try {
        const res = await sendBg('RAKSHA_TEXT_DETECT', { text, include_sensitivity: true });
        if (!res.detections || res.detections.length === 0) {
          bypassNextSubmit.add(form);
          form.submit();
          return;
        }
        showPreSubmitModal({
          fieldEl: targetField,
          text,
          detections: res.detections,
          risk: res.risk_assessment,
          onAllow: () => {
            bypassNextSubmit.add(form);
            form.submit();
          },
          onCancel: () => {},
        });
      } catch {
        // Fail-safe: do not break form if backend is offline
        bypassNextSubmit.add(form);
        form.submit();
      }
    },
    true
  );

  // Pre-submit guard handled above; webpage extraction lives in content/webpage_scanner.js
})();
