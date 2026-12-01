function sendBg(type, payload = {}) {
  return new Promise((resolve, reject) => {
    chrome.runtime.sendMessage({ type, payload }, (resp) => {
      if (chrome.runtime.lastError || !resp?.ok) {
        reject(new Error(chrome.runtime.lastError?.message || resp?.error || 'Backend unavailable'));
        return;
      }
      resolve(resp.data);
    });
  });
}

let detections = [];
let selectedIds = new Set();
let lastScannedText = '';
let activeTabId = null;

const inputEl = document.getElementById('sp-input');
const scanBtn = document.getElementById('sp-scan');
const redactBtn = document.getElementById('sp-redact');
const scanPageBtn = document.getElementById('sp-scan-page');
const clearHlBtn = document.getElementById('sp-clear-hl');
const listEl = document.getElementById('sp-list');
const outEl = document.getElementById('sp-out');
const feedbackEl = document.getElementById('sp-feedback');
const riskEl = document.getElementById('sp-risk');
const domainEl = document.getElementById('sp-domain');
const pageNoticeEl = document.getElementById('sp-page-notice');
const summaryEl = document.getElementById('sp-summary');
const totalEl = document.getElementById('sp-total');
const statusLblEl = document.getElementById('sp-status-lbl');
const catsEl = document.getElementById('sp-cats');
const selBarEl = document.getElementById('sp-sel-bar');

function setFeedback(kind, msg) {
  if (!msg) {
    feedbackEl.className = 'feedback';
    feedbackEl.textContent = '';
    return;
  }
  feedbackEl.className = `feedback ${kind}`;
  feedbackEl.textContent = msg;
}

function showRisk(risk) {
  if (!risk || !riskEl) return;
  const cls = risk.level === 'Critical' || risk.level === 'High' ? 'err' : 'info';
  riskEl.className = `feedback ${cls}`;
  riskEl.textContent = `Risk: ${risk.level} (${risk.score}/100) — ${(risk.reasons || []).join(' ')}`;
}

function renderSummary(dets, statusText) {
  summaryEl.style.display = 'block';
  totalEl.textContent = String(dets.length);
  statusLblEl.textContent = statusText;
  catsEl.innerHTML = '';
  const counts = {};
  dets.forEach((d) => {
    counts[d.category || 'Other'] = (counts[d.category || 'Other'] || 0) + 1;
  });
  Object.entries(counts).forEach(([cat, n]) => {
    const pill = document.createElement('span');
    pill.className = 'cat-pill';
    pill.textContent = `${cat}: ${n}`;
    catsEl.appendChild(pill);
  });
  selBarEl.style.display = dets.length > 0 ? 'flex' : 'none';
}

function render() {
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

    const info = document.createElement('div');
    info.style.cssText = 'min-width:0;flex:1;';
    const top = document.createElement('div');
    const badge = document.createElement('span');
    badge.className = 'badge';
    badge.textContent = d.entity;
    const meta = document.createElement('span');
    meta.style.cssText = 'color:#94a3b8;font-size:10px;margin-left:5px;';
    meta.textContent = `${d.category || 'Other'} • ${Math.round(d.confidence * 100)}% • @${d.start}-${d.end}`;
    top.appendChild(badge);
    top.appendChild(meta);
    if (d.confidence < 0.75 || d.validation === 'invalid') {
      const unc = document.createElement('span');
      unc.style.cssText = 'color:#fcd34d;font-size:9px;margin-left:5px;font-weight:600;';
      unc.textContent = '⚠ Uncertain';
      top.appendChild(unc);
    }

    const val = document.createElement('div');
    val.style.cssText = 'color:#cbd5e1;margin-top:3px;font-family:monospace;word-break:break-all;';
    val.textContent = d.masked_value;

    info.appendChild(top);
    info.appendChild(val);
    row.appendChild(cb);
    row.appendChild(info);
    listEl.appendChild(row);
  });
  redactBtn.disabled = selectedIds.size === 0;
}

document.getElementById('sp-all').addEventListener('click', () => {
  selectedIds = new Set(detections.map((d) => d.id));
  render();
});

document.getElementById('sp-none').addEventListener('click', () => {
  selectedIds = new Set();
  render();
});

async function ensureScannerInjected(tabId) {
  try {
    const ping = await new Promise((resolve) => {
      chrome.tabs.sendMessage(tabId, { type: 'RAKSHA_EXTRACT_PAGE_TEXT' }, (r) => {
        if (chrome.runtime.lastError || !r?.ok) resolve(null);
        else resolve(r);
      });
    });
    if (ping) return ping;
  } catch {
    // inject below
  }
  await chrome.scripting.executeScript({
    target: { tabId },
    files: ['content/webpage_scanner.js'],
  });
  return new Promise((resolve, reject) => {
    chrome.tabs.sendMessage(tabId, { type: 'RAKSHA_EXTRACT_PAGE_TEXT' }, (r) => {
      if (chrome.runtime.lastError || !r?.ok) {
        reject(new Error('Cannot access this browser page (e.g. chrome:// pages are restricted).'));
        return;
      }
      resolve(r);
    });
  });
}

scanBtn.addEventListener('click', async () => {
  const text = inputEl.value;
  outEl.style.display = 'none';
  if (!text.trim()) {
    setFeedback('err', 'Please enter text or click "Scan Visible Webpage".');
    return;
  }
  scanBtn.disabled = true;
  scanBtn.textContent = 'Scanning…';
  setFeedback('info', 'Running local BERT NER + regex detection…');
  try {
    lastScannedText = text;
    domainEl.textContent = 'Manual Text Box';
    const res = await sendBg('RAKSHA_TEXT_DETECT', { text, include_sensitivity: true });
    detections = res.detections || [];
    selectedIds = new Set();
    render();
    renderSummary(detections, `Scanned (${res.processing_time_ms} ms)`);
    showRisk(res.risk_assessment);
    setFeedback(
      'ok',
      detections.length > 0
        ? `Detected ${detections.length} entities. Select items to redact.`
        : 'Scan complete: No sensitive PII detected.'
    );
  } catch (err) {
    setFeedback('err', `Scan failed: ${err.message}`);
  } finally {
    scanBtn.disabled = false;
    scanBtn.textContent = 'Scan Text Box';
  }
});

scanPageBtn.addEventListener('click', async () => {
  outEl.style.display = 'none';
  pageNoticeEl.className = 'feedback';
  riskEl.className = 'feedback';
  scanPageBtn.disabled = true;
  scanPageBtn.textContent = 'Scanning Page…';
  setFeedback('info', 'Extracting visible DOM text from active tab (local-only)…');
  try {
    const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
    if (!tab?.id) throw new Error('No active browser tab found.');
    activeTabId = tab.id;

    const pageRes = await ensureScannerInjected(tab.id);
    domainEl.textContent = pageRes.url || 'Active Tab';

    if (!pageRes.text?.trim()) {
      detections = [];
      selectedIds = new Set();
      render();
      renderSummary([], 'Empty');
      setFeedback('ok', 'No visible text found on this webpage.');
      return;
    }

    lastScannedText = pageRes.text;
    const res = await sendBg('RAKSHA_TEXT_DETECT', { text: pageRes.text, include_sensitivity: true });
    detections = res.detections || [];
    selectedIds = new Set();
    render();
    renderSummary(detections, `Scanned (${res.processing_time_ms} ms)`);
    showRisk(res.risk_assessment);

    // Highlight exact spans non-destructively on the webpage
    chrome.tabs.sendMessage(
      tab.id,
      { type: 'RAKSHA_HIGHLIGHT_PAGE', payload: { detections } },
      () => {}
    );

    setFeedback(
      'ok',
      `Scanned ${pageRes.url}: ${detections.length} entities detected & highlighted on page.`
    );
  } catch (err) {
    setFeedback('err', err.message);
  } finally {
    scanPageBtn.disabled = false;
    scanPageBtn.textContent = 'Rescan Page';
  }
});

clearHlBtn.addEventListener('click', async () => {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  if (tab?.id) {
    chrome.tabs.sendMessage(tab.id, { type: 'RAKSHA_CLEAR_HIGHLIGHTS' }, () => {});
  }
});

redactBtn.addEventListener('click', async () => {
  const chosen = detections.filter((d) => selectedIds.has(d.id));
  if (chosen.length === 0 || !lastScannedText) {
    setFeedback('err', 'Select at least one detected entity to redact.');
    return;
  }
  redactBtn.disabled = true;
  redactBtn.textContent = 'Redacting…';
  try {
    const res = await sendBg('RAKSHA_TEXT_REDACT', {
      text: lastScannedText,
      selected_spans: chosen.map((d) => ({ id: d.id, entity: d.entity, start: d.start, end: d.end })),
    });
    outEl.style.display = 'block';
    outEl.textContent = res.sanitized_text;
    await navigator.clipboard.writeText(res.sanitized_text).catch(() => {});
    setFeedback('ok', `Redacted ${res.redacted_count} selected entities and copied sanitized text.`);
  } catch (err) {
    setFeedback('err', `Redaction failed: ${err.message}`);
  } finally {
    redactBtn.disabled = selectedIds.size === 0;
    redactBtn.textContent = 'Redact Selected';
  }
});

// Automatic page change & dynamic DOM update notifications
chrome.tabs?.onUpdated?.addListener((tabId, changeInfo, tab) => {
  if (changeInfo.status === 'complete' && tab.active) {
    let host = 'new page';
    try {
      host = new URL(tab.url).hostname || host;
    } catch {}
    domainEl.textContent = host;
    pageNoticeEl.className = 'feedback warn';
    pageNoticeEl.textContent = `Navigated to ${host}. Click "Scan Visible Webpage" to scan the new page.`;
  }
});

chrome.tabs?.onActivated?.addListener(async ({ tabId }) => {
  if (tabId !== activeTabId) {
    try {
      const tab = await chrome.tabs.get(tabId);
      const host = new URL(tab.url).hostname || 'tab';
      domainEl.textContent = host;
      pageNoticeEl.className = 'feedback warn';
      pageNoticeEl.textContent = `Switched to ${host}. Click "Scan Visible Webpage" to scan.`;
    } catch {}
  }
});

chrome.runtime.onMessage.addListener((msg) => {
  if (msg?.type === 'RAKSHA_PAGE_CHANGED') {
    pageNoticeEl.className = 'feedback warn';
    pageNoticeEl.textContent = `Dynamic content updated on ${msg.payload?.url || 'page'}. Click "Scan Visible Webpage" to rescan.`;
  }
});
