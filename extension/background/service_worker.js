const API_BASE = 'http://127.0.0.1:8000/api/v1';

const DEFAULT_SETTINGS = {
  protectionEnabled: true,
  fillColor: '#000000',
  enabledCategories: [
    'Personal',
    'Contact',
    'Government ID',
    'Financial',
    'Credentials',
    'Location',
    'Other',
  ],
};

chrome.runtime.onInstalled.addListener(async () => {
  const existing = await chrome.storage.local.get('rakshaSettings');
  if (!existing.rakshaSettings) {
    await chrome.storage.local.set({ rakshaSettings: DEFAULT_SETTINGS });
  }
});

function base64ToBlob(base64, mimeType) {
  const byteChars = atob(base64);
  const byteNums = new Array(byteChars.length);
  for (let i = 0; i < byteChars.length; i++) {
    byteNums[i] = byteChars.charCodeAt(i);
  }
  return new Blob([new Uint8Array(byteNums)], { type: mimeType });
}

async function callJsonApi(path, method = 'GET', body = null) {
  const opts = { method, headers: {} };
  if (body !== null) {
    opts.headers['Content-Type'] = 'application/json';
    opts.body = JSON.stringify(body);
  }
  const res = await fetch(`${API_BASE}${path}`, opts);
  if (!res.ok) {
    let msg = `Backend error (${res.status})`;
    try {
      const err = await res.json();
      msg = err.detail || msg;
    } catch {
      // ignore
    }
    throw new Error(msg);
  }
  return res.json();
}

async function callImageDetect({ base64, mimeType, fileName, enabledCategories }) {
  const blob = base64ToBlob(base64, mimeType);
  const form = new FormData();
  form.append('file', blob, fileName || 'image.png');
  if (enabledCategories && enabledCategories.length > 0) {
    form.append('enabled_categories', JSON.stringify(enabledCategories));
  }
  const res = await fetch(`${API_BASE}/image/detect`, { method: 'POST', body: form });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || `Image detect failed (${res.status})`);
  }
  return res.json();
}

async function callImageRedact({ base64, mimeType, fileName, boxes, fillColor }) {
  const blob = base64ToBlob(base64, mimeType);
  const form = new FormData();
  form.append('file', blob, fileName || 'image.png');
  form.append('boxes', JSON.stringify(boxes));
  form.append('fill_color', fillColor || '#000000');
  const res = await fetch(`${API_BASE}/image/redact`, { method: 'POST', body: form });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || `Image redact failed (${res.status})`);
  }
  return res.json();
}

chrome.runtime.onMessage.addListener((message, _sender, sendResponse) => {
  (async () => {
    try {
      switch (message.type) {
        case 'RAKSHA_GET_SETTINGS': {
          const data = await chrome.storage.local.get('rakshaSettings');
          sendResponse({ ok: true, data: data.rakshaSettings || DEFAULT_SETTINGS });
          break;
        }
        case 'RAKSHA_SAVE_SETTINGS': {
          await chrome.storage.local.set({ rakshaSettings: message.payload });
          sendResponse({ ok: true });
          break;
        }
        case 'RAKSHA_HEALTH': {
          const data = await callJsonApi('/health');
          sendResponse({ ok: true, data });
          break;
        }
        case 'RAKSHA_MODEL_STATUS': {
          const data = await callJsonApi('/model/status');
          sendResponse({ ok: true, data });
          break;
        }
        case 'RAKSHA_STATS': {
          const data = await callJsonApi('/stats');
          sendResponse({ ok: true, data });
          break;
        }
        case 'RAKSHA_TEXT_DETECT': {
          const data = await callJsonApi('/text/detect', 'POST', message.payload);
          sendResponse({ ok: true, data });
          break;
        }
        case 'RAKSHA_TEXT_REDACT': {
          const data = await callJsonApi('/text/redact', 'POST', message.payload);
          sendResponse({ ok: true, data });
          break;
        }
        case 'RAKSHA_IMAGE_DETECT': {
          const data = await callImageDetect(message.payload);
          sendResponse({ ok: true, data });
          break;
        }
        case 'RAKSHA_IMAGE_REDACT': {
          const data = await callImageRedact(message.payload);
          sendResponse({ ok: true, data });
          break;
        }
        default:
          sendResponse({ ok: false, error: 'Unknown message type' });
      }
    } catch (err) {
      sendResponse({ ok: false, error: err?.message || 'Service worker error' });
    }
  })();
  return true; // keep channel open for async response
});
