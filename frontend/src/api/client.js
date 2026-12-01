const API_BASE =
  import.meta.env.VITE_RAKSHA_API_URL ||
  (typeof window !== 'undefined' && window.location.port === '5173'
    ? 'http://127.0.0.1:8000/api/v1'
    : '/api/v1');

async function request(path, options = {}) {
  const res = await fetch(`${API_BASE}${path}`, options);
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const data = await res.json();
      detail = data.detail || detail;
    } catch {
      // ignore non-JSON error body
    }
    throw new Error(detail);
  }
  return res.json();
}

export const rakshaApi = {
  getHealth: () => request('/health'),
  getModelStatus: () => request('/model/status'),
  getStats: () => request('/stats'),
  clearStats: () => request('/stats/clear', { method: 'POST' }),

  detectText: (text, enabledCategories = null) =>
    request('/text/detect', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        text,
        enabled_categories: enabledCategories,
        include_sensitivity: true,
      }),
    }),

  redactText: (text, selectedSpans) =>
    request('/text/redact', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        text,
        selected_spans: selectedSpans,
      }),
    }),

  detectImage: (file, enabledCategories = null) => {
    const form = new FormData();
    form.append('file', file);
    if (enabledCategories && enabledCategories.length > 0) {
      form.append('enabled_categories', JSON.stringify(enabledCategories));
    }
    return request('/image/detect', {
      method: 'POST',
      body: form,
    });
  },

  redactImage: (file, boxes, fillColor = '#000000', outputMime = null, requireFaceRedaction = true) => {
    const form = new FormData();
    form.append('file', file);
    form.append('boxes', JSON.stringify(boxes));
    form.append('fill_color', fillColor);
    form.append('require_face_redaction', String(requireFaceRedaction));
    if (outputMime) {
      form.append('output_mime', outputMime);
    }
    return request('/image/redact', {
      method: 'POST',
      body: form,
    });
  },
};
