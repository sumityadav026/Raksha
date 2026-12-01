const SAMPLE_TEXT =
  'My name is Rahul Sharma, born on 15/08/1995. Email: rahul@example.com, Phone: 9876543210, Address: 42 MG Road, Bengaluru.';

let detections = [];
let selectedIds = new Set();

function sendBg(type, payload = {}) {
  return new Promise((resolve, reject) => {
    chrome.runtime.sendMessage({ type, payload }, (resp) => {
      if (chrome.runtime.lastError) {
        reject(new Error(chrome.runtime.lastError.message));
        return;
      }
      if (!resp?.ok) {
        reject(new Error(resp?.error || 'Local Raksha backend unavailable'));
        return;
      }
      resolve(resp.data);
    });
  });
}

function setFeedback(kind, message) {
  const el = document.getElementById('scan-feedback');
  if (!el) return;
  if (!message) {
    el.className = 'feedback';
    el.textContent = '';
    return;
  }
  el.className = `feedback ${kind}`;
  el.textContent = message;
}

function renderDetections() {
  const listEl = document.getElementById('scan-results');
  const redactBtn = document.getElementById('redact-btn');
  listEl.innerHTML = '';

  detections.forEach((d) => {
    const sel = selectedIds.has(d.id);
    const row = document.createElement('label');
    row.className = `item ${sel ? 'sel' : ''}`;

    const cb = document.createElement('input');
    cb.type = 'checkbox';
    cb.checked = sel;
    cb.style.marginTop = '2px';
    cb.addEventListener('change', () => {
      if (cb.checked) selectedIds.add(d.id);
      else selectedIds.delete(d.id);
      row.className = `item ${cb.checked ? 'sel' : ''}`;
      redactBtn.disabled = selectedIds.size === 0;
    });

    const body = document.createElement('div');
    body.style.minWidth = '0';
    body.style.flex = '1';

    const top = document.createElement('div');
    const badge = document.createElement('span');
    badge.className = 'badge';
    badge.textContent = d.entity;

    const meta = document.createElement('span');
    meta.className = 'src';
    meta.textContent = `${d.source} • ${Math.round(d.confidence * 100)}%`;

    top.appendChild(badge);
    top.appendChild(meta);

    const val = document.createElement('div');
    val.style.fontFamily = 'monospace';
    val.style.color = '#cbd5e1';
    val.style.marginTop = '3px';
    val.style.wordBreak = 'break-all';
    val.textContent = d.masked_value;

    body.appendChild(top);
    body.appendChild(val);
    row.appendChild(cb);
    row.appendChild(body);
    listEl.appendChild(row);
  });

  redactBtn.disabled = selectedIds.size === 0;
}

async function refreshStatus() {
  const pill = document.getElementById('status-pill');
  try {
    const [health, model, stats] = await Promise.all([
      sendBg('RAKSHA_HEALTH'),
      sendBg('RAKSHA_MODEL_STATUS'),
      sendBg('RAKSHA_STATS'),
    ]);
    pill.textContent = health.status === 'ok' ? 'Local Active' : 'Offline';
    pill.className = 'pill ok';
    document.getElementById('bert-st').textContent = model.bert_loaded ? `Ready (${model.bert_device})` : 'Rules Only';
    document.getElementById('ocr-st').textContent = model.ocr_available ? `v${model.ocr_version}` : 'Unavailable';
    document.getElementById('scans-st').textContent = String(stats.total_scans ?? 0);
    document.getElementById('prot-st').textContent = String(stats.entities_redacted ?? 0);
  } catch {
    pill.textContent = 'Backend Offline';
    pill.className = 'pill bad';
  }
}

async function handleScanText() {
  const inputEl = document.getElementById('scan-input');
  const scanBtn = document.getElementById('scan-btn');
  const outEl = document.getElementById('sanitized-output');
  const text = inputEl.value;

  outEl.style.display = 'none';
  outEl.textContent = '';

  if (!text.trim()) {
    setFeedback('err', 'Please enter or paste text before clicking Scan Text.');
    return;
  }

  scanBtn.disabled = true;
  scanBtn.textContent = 'Scanning…';
  setFeedback('info', 'Running local BERT NER + Indian structured PII detection…');

  try {
    const res = await sendBg('RAKSHA_TEXT_DETECT', {
      text,
      include_sensitivity: true,
    });
    detections = res.detections || [];
    selectedIds = new Set();
    renderDetections();
    await refreshStatus();

    if (detections.length === 0) {
      setFeedback('ok', `Scan complete (${res.processing_time_ms} ms): No sensitive PII detected.`);
    } else {
      setFeedback(
        'ok',
        `Detected ${detections.length} entities in ${res.processing_time_ms} ms (${res.model_used}). Select entities to redact.`
      );
    }
  } catch (err) {
    detections = [];
    selectedIds = new Set();
    renderDetections();
    setFeedback('err', `Scan failed: ${err.message}. Ensure local backend is running on 127.0.0.1:8000.`);
  } finally {
    scanBtn.disabled = false;
    scanBtn.textContent = 'Scan Text';
  }
}

async function handleRedactSelected() {
  const inputEl = document.getElementById('scan-input');
  const redactBtn = document.getElementById('redact-btn');
  const outEl = document.getElementById('sanitized-output');
  const chosen = detections.filter((d) => selectedIds.has(d.id));

  if (chosen.length === 0) {
    setFeedback('err', 'Select at least one detected entity to redact.');
    return;
  }

  redactBtn.disabled = true;
  redactBtn.textContent = 'Redacting…';
  try {
    const res = await sendBg('RAKSHA_TEXT_REDACT', {
      text: inputEl.value,
      selected_spans: chosen.map((d) => ({
        id: d.id,
        entity: d.entity,
        start: d.start,
        end: d.end,
      })),
    });
    outEl.style.display = 'block';
    outEl.textContent = res.sanitized_text;
    await navigator.clipboard.writeText(res.sanitized_text).catch(() => {});
    await refreshStatus();
    setFeedback('ok', `Redacted ${res.redacted_count} selected entities and copied sanitized text.`);
  } catch (err) {
    setFeedback('err', `Redaction failed: ${err.message}`);
  } finally {
    redactBtn.disabled = selectedIds.size === 0;
    redactBtn.textContent = 'Redact Selected';
  }
}

document.addEventListener('DOMContentLoaded', () => {
  document.getElementById('scan-btn').addEventListener('click', handleScanText);
  document.getElementById('redact-btn').addEventListener('click', handleRedactSelected);
  document.getElementById('load-sample-btn').addEventListener('click', () => {
    document.getElementById('scan-input').value = SAMPLE_TEXT;
    detections = [];
    selectedIds = new Set();
    renderDetections();
    document.getElementById('sanitized-output').style.display = 'none';
    setFeedback('', '');
  });

  document.getElementById('open-sidepanel').addEventListener('click', async () => {
    const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
    if (tab?.windowId && chrome.sidePanel?.open) {
      await chrome.sidePanel.open({ windowId: tab.windowId });
    }
    window.close();
  });

  document.getElementById('open-dashboard').addEventListener('click', () => {
    chrome.tabs.create({ url: 'http://127.0.0.1:8000' });
  });

  refreshStatus();
});
