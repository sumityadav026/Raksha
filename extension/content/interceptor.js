/**
 * Raksha Content Script Interceptor
 * Intercepts outgoing image uploads on supported websites, prevents premature upload of the original,
 * runs local OCR + Hybrid PII detection, lets the user selectively redact & verify, and supplies
 * the verified redacted image via DataTransfer.
 */
(function () {
  const SUPPORTED_MIMES = new Set(['image/png', 'image/jpeg', 'image/webp']);
  const bypassInputs = new WeakSet();
  let activeModalHost = null;

  function sendBg(type, payload = {}) {
    return new Promise((resolve, reject) => {
      if (!chrome?.runtime?.id) {
        reject(new Error('Extension was reloaded. Please refresh this browser tab (Cmd+R / F5) and try again.'));
        return;
      }
      try {
        chrome.runtime.sendMessage({ type, payload }, (resp) => {
          if (chrome.runtime.lastError) {
            const msg = chrome.runtime.lastError.message || '';
            if (msg.includes('context invalidated')) {
              reject(new Error('Extension was reloaded. Please refresh this browser tab (Cmd+R / F5) and try again.'));
            } else {
              reject(new Error(msg));
            }
            return;
          }
          if (!resp || !resp.ok) {
            reject(new Error(resp?.error || 'Raksha backend unavailable'));
            return;
          }
          resolve(resp.data);
        });
      } catch (err) {
        reject(new Error('Extension was reloaded. Please refresh this browser tab (Cmd+R / F5) and try again.'));
      }
    });
  }

  function fileToBase64(file) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => {
        const result = reader.result || '';
        const idx = String(result).indexOf(',');
        resolve(idx >= 0 ? String(result).slice(idx + 1) : String(result));
      };
      reader.onerror = () => reject(new Error('Failed to read local file'));
      reader.readAsDataURL(file);
    });
  }

  function base64ToFile(base64, mimeType, originalName) {
    const byteChars = atob(base64);
    const arr = new Uint8Array(byteChars.length);
    for (let i = 0; i < byteChars.length; i++) {
      arr[i] = byteChars.charCodeAt(i);
    }
    const ext = mimeType.split('/')[1] || 'png';
    const baseName = (originalName || 'image').replace(/\.[^.]+$/, '');
    const newName = `${baseName}_raksha_redacted.${ext}`;
    return new File([arr], newName, { type: mimeType, lastModified: Date.now() });
  }

  function closeModal() {
    if (activeModalHost) {
      activeModalHost.remove();
      activeModalHost = null;
    }
  }

  function openReviewModal({ file, adapter, onApprove, onCancel }) {
    closeModal();

    const host = document.createElement('div');
    host.id = 'raksha-privacy-modal-host';
    host.style.cssText = 'position:fixed;inset:0;z-index:2147483647;';
    const shadow = host.attachShadow({ mode: 'closed' });

    shadow.innerHTML = `
      <style>
        * { box-sizing: border-box; font-family: Inter, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; }
        .backdrop { position: fixed; inset: 0; background: rgba(2, 6, 23, 0.82); backdrop-filter: blur(4px); display: flex; align-items: center; justify-content: center; padding: 16px; }
        .panel { width: 100%; max-width: 920px; max-height: 92vh; overflow-y: auto; background: #0f172a; color: #f1f5f9; border: 1px solid #334155; border-radius: 14px; padding: 20px; box-shadow: 0 25px 50px rgba(0,0,0,0.6); }
        .hdr { display: flex; align-items: center; justify-content: space-between; border-bottom: 1px solid #1e293b; padding-bottom: 12px; margin-bottom: 14px; }
        .title { font-size: 16px; font-weight: 700; color: #10b981; margin: 0; }
        .sub { font-size: 12px; color: #94a3b8; margin: 2px 0 0; }
        .grid { display: grid; grid-template-columns: 1.4fr 1fr; gap: 16px; }
        @media (max-width: 760px) { .grid { grid-template-columns: 1fr; } }
        .card { background: #020617; border: 1px solid #1e293b; border-radius: 10px; padding: 12px; }
        canvas { max-width: 100%; max-height: 360px; display: block; margin: 0 auto; border-radius: 6px; }
        .list { max-height: 260px; overflow-y: auto; display: flex; flex-direction: column; gap: 8px; margin-top: 8px; }
        .item { display: flex; align-items: flex-start; gap: 8px; padding: 8px; border-radius: 8px; border: 1px solid #1e293b; background: #0f172a; cursor: pointer; font-size: 12px; }
        .item.sel { border-color: #10b981; background: rgba(16,185,129,0.1); }
        .badge { font-size: 10px; font-weight: 700; padding: 2px 6px; border-radius: 4px; background: #1e293b; color: #38bdf8; }
        .btn-row { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 14px; justify-content: flex-end; }
        button { border: none; border-radius: 8px; padding: 8px 14px; font-size: 12px; font-weight: 600; cursor: pointer; }
        .btn-sec { background: #1e293b; color: #e2e8f0; }
        .btn-pri { background: #0284c7; color: #fff; }
        .btn-ok { background: #059669; color: #fff; }
        .btn-danger { background: #be123c; color: #fff; }
        button:disabled { opacity: 0.45; cursor: not-allowed; }
        .status { font-size: 12px; padding: 10px; border-radius: 8px; margin-bottom: 12px; background: #1e293b; color: #cbd5e1; }
        .status.warn { background: rgba(245,158,11,0.12); border: 1px solid rgba(245,158,11,0.4); color: #fcd34d; }
        .status.good { background: rgba(16,185,129,0.12); border: 1px solid rgba(16,185,129,0.4); color: #6ee7b7; }
        .preview-img { max-width: 100%; max-height: 280px; border-radius: 8px; display: block; margin: 8px auto 0; }
      </style>
      <div class="backdrop">
        <div class="panel">
          <div class="hdr">
            <div>
              <h2 class="title">Raksha Privacy Shield — Pre-Upload Review</h2>
              <p class="sub">Site: ${adapter.name} • Local OCR + Selective Pixel Redaction</p>
            </div>
            <button class="btn-sec" id="rk-close">Cancel Upload</button>
          </div>
          <div id="rk-status" class="status">Running local OCR and PII detection…</div>
          <div id="rk-main" class="grid">
            <div class="card">
              <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
                <span style="font-size:12px;font-weight:600;">Image Preview & Regions</span>
                <button class="btn-sec" id="rk-draw-btn" style="padding:4px 10px;">Draw Manual Box</button>
              </div>
              <canvas id="rk-canvas"></canvas>
            </div>
            <div class="card">
              <div style="display:flex;justify-content:space-between;align-items:center;">
                <span style="font-size:12px;font-weight:600;">Detected Entities</span>
                <div style="display:flex;gap:6px;">
                  <button class="btn-sec" id="rk-all" style="padding:4px 8px;">All</button>
                  <button class="btn-sec" id="rk-none" style="padding:4px 8px;">None</button>
                </div>
              </div>
              <div id="rk-list" class="list"></div>
            </div>
          </div>
          <div id="rk-verify-box" style="display:none;margin-top:14px;" class="card">
            <div style="font-size:12px;font-weight:600;color:#10b981;">Redacted Export Preview (EXIF Stripped)</div>
            <img id="rk-redacted-img" class="preview-img" />
            <label id="rk-risk-accept-row" style="display:none;margin-top:10px;font-size:11px;color:#fcd34d;gap:6px;align-items:center;cursor:pointer;">
              <input type="checkbox" id="rk-risk-accept" />
              <span>I understand unresolved sensitive regions remain and want to share anyway.</span>
            </label>
          </div>
          <div class="btn-row">
            <button class="btn-pri" id="rk-redact" disabled>Redact Selected & Verify</button>
            <button class="btn-ok" id="rk-approve" style="display:none;">Approve & Share Redacted Image</button>
          </div>
        </div>
      </div>
    `;

    document.documentElement.appendChild(host);
    activeModalHost = host;

    const statusEl = shadow.getElementById('rk-status');
    const canvas = shadow.getElementById('rk-canvas');
    const listEl = shadow.getElementById('rk-list');
    const redactBtn = shadow.getElementById('rk-redact');
    const approveBtn = shadow.getElementById('rk-approve');
    const verifyBox = shadow.getElementById('rk-verify-box');
    const redactedImgEl = shadow.getElementById('rk-redacted-img');
    const riskAcceptRow = shadow.getElementById('rk-risk-accept-row');
    const riskAcceptCb = shadow.getElementById('rk-risk-accept');
    const drawBtn = shadow.getElementById('rk-draw-btn');

    let detections = [];
    let selectedIds = new Set();
    let imgObj = new Image();
    let base64Orig = '';
    let drawMode = false;
    let dragStart = null;
    let dragBox = null;
    let latestRedacted = null;
    let settings = { fillColor: '#000000', enabledCategories: null };

    shadow.getElementById('rk-close').onclick = () => {
      closeModal();
      onCancel();
    };

    function redrawCanvas() {
      if (!imgObj.naturalWidth) return;
      canvas.width = imgObj.naturalWidth;
      canvas.height = imgObj.naturalHeight;
      const ctx = canvas.getContext('2d');
      ctx.clearRect(0, 0, canvas.width, canvas.height);
      ctx.drawImage(imgObj, 0, 0);
      detections.forEach((d) => {
        if (!d.bbox) return;
        const sel = selectedIds.has(d.id);
        ctx.save();
        ctx.lineWidth = Math.max(2, Math.round(canvas.width / 350));
        if (sel) {
          ctx.fillStyle = 'rgba(16, 185, 129, 0.28)';
          ctx.strokeStyle = '#10B981';
          ctx.fillRect(d.bbox.x, d.bbox.y, d.bbox.width, d.bbox.height);
          ctx.strokeRect(d.bbox.x, d.bbox.y, d.bbox.width, d.bbox.height);
        } else {
          ctx.setLineDash([6, 4]);
          ctx.strokeStyle = '#38BDF8';
          ctx.strokeRect(d.bbox.x, d.bbox.y, d.bbox.width, d.bbox.height);
        }
        ctx.restore();
      });
      if (dragBox) {
        ctx.save();
        ctx.fillStyle = 'rgba(244, 63, 94, 0.25)';
        ctx.strokeStyle = '#F43F5E';
        ctx.lineWidth = 2;
        ctx.fillRect(dragBox.x, dragBox.y, dragBox.width, dragBox.height);
        ctx.strokeRect(dragBox.x, dragBox.y, dragBox.width, dragBox.height);
        ctx.restore();
      }
    }

    function renderList() {
      listEl.innerHTML = '';
      if (detections.length === 0) {
        listEl.innerHTML = '<div style="font-size:12px;color:#64748b;padding:12px 0;">No sensitive entities detected. You can draw a manual box or cancel to upload normally.</div>';
      }
      detections.forEach((d) => {
        const sel = selectedIds.has(d.id);
        const row = document.createElement('div');
        row.className = `item ${sel ? 'sel' : ''}`;
        row.innerHTML = `
          <input type="checkbox" ${sel ? 'checked' : ''} style="margin-top:2px;" />
          <div style="min-width:0;flex:1;">
            <div><span class="badge">${d.entity}</span> <span style="color:#94a3b8;font-size:11px;">${Math.round(d.confidence * 100)}%</span></div>
            <div style="font-family:monospace;color:#cbd5e1;margin-top:3px;word-break:break-all;">${d.masked_value}</div>
          </div>
        `;
        row.onclick = () => {
          if (selectedIds.has(d.id)) selectedIds.delete(d.id);
          else selectedIds.add(d.id);
          latestRedacted = null;
          approveBtn.style.display = 'none';
          verifyBox.style.display = 'none';
          renderList();
          redrawCanvas();
        };
        listEl.appendChild(row);
      });
      redactBtn.disabled = selectedIds.size === 0;
    }

    shadow.getElementById('rk-all').onclick = () => {
      selectedIds = new Set(detections.map((d) => d.id));
      renderList();
      redrawCanvas();
    };
    shadow.getElementById('rk-none').onclick = () => {
      selectedIds = new Set();
      renderList();
      redrawCanvas();
    };

    drawBtn.onclick = () => {
      drawMode = !drawMode;
      drawBtn.textContent = drawMode ? 'Drawing ON (Drag Image)' : 'Draw Manual Box';
      canvas.style.cursor = drawMode ? 'crosshair' : 'default';
    };

    function canvasPt(e) {
      const r = canvas.getBoundingClientRect();
      return {
        x: Math.max(0, Math.min(canvas.width, Math.round((e.clientX - r.left) * (canvas.width / r.width)))),
        y: Math.max(0, Math.min(canvas.height, Math.round((e.clientY - r.top) * (canvas.height / r.height)))),
      };
    }

    canvas.onmousedown = (e) => {
      if (!drawMode) return;
      dragStart = canvasPt(e);
      dragBox = { x: dragStart.x, y: dragStart.y, width: 1, height: 1 };
    };
    canvas.onmousemove = (e) => {
      if (!drawMode || !dragStart) return;
      const p = canvasPt(e);
      dragBox = {
        x: Math.min(dragStart.x, p.x),
        y: Math.min(dragStart.y, p.y),
        width: Math.max(1, Math.abs(p.x - dragStart.x)),
        height: Math.max(1, Math.abs(p.y - dragStart.y)),
      };
      redrawCanvas();
    };
    canvas.onmouseup = () => {
      if (!drawMode || !dragStart || !dragBox) return;
      dragStart = null;
      if (dragBox.width >= 6 && dragBox.height >= 6) {
        const id = `manual_${Date.now()}`;
        detections.push({
          id,
          entity: 'MANUAL',
          masked_value: `${dragBox.width}×${dragBox.height}px`,
          confidence: 1.0,
          bbox: { ...dragBox },
        });
        selectedIds.add(id);
        renderList();
      }
      dragBox = null;
      redrawCanvas();
    };

    redactBtn.onclick = async () => {
      const boxes = detections
        .filter((d) => selectedIds.has(d.id) && d.bbox)
        .map((d) => ({ x: d.bbox.x, y: d.bbox.y, width: d.bbox.width, height: d.bbox.height }));
      if (boxes.length === 0) return;

      redactBtn.disabled = true;
      statusEl.className = 'status';
      statusEl.textContent = 'Overwriting pixels irreversibly, stripping EXIF, and running 2nd-pass OCR…';
      try {
        const res = await sendBg('RAKSHA_IMAGE_REDACT', {
          base64: base64Orig,
          mimeType: file.type,
          fileName: file.name,
          boxes,
          fillColor: settings.fillColor,
        });
        latestRedacted = res;
        redactedImgEl.src = `data:${res.mime_type};base64,${res.redacted_image_base64}`;
        verifyBox.style.display = 'block';
        approveBtn.style.display = 'inline-block';
        riskAcceptCb.checked = false;
        if (res.verification?.passed) {
          riskAcceptRow.style.display = 'none';
          approveBtn.disabled = false;
          approveBtn.textContent = 'Approve & Share Redacted Image';
          statusEl.className = 'status good';
          statusEl.textContent = 'Verification passed (OCR, structured PII, QR/barcode, face). Ready to share.';
        } else {
          riskAcceptRow.style.display = 'flex';
          approveBtn.disabled = true;
          approveBtn.textContent = 'Share with Unresolved Risk';
          riskAcceptCb.onchange = () => {
            approveBtn.disabled = !riskAcceptCb.checked;
          };
          statusEl.className = 'status warn';
          statusEl.textContent = res.verification?.warning || 'Verification incomplete: unresolved regions remain.';
        }
      } catch (err) {
        statusEl.className = 'status warn';
        statusEl.textContent = `Redaction failed: ${err.message}. Original upload remains blocked.`;
      } finally {
        redactBtn.disabled = false;
      }
    };

    approveBtn.onclick = () => {
      if (!latestRedacted) return;
      const redactedFile = base64ToFile(
        latestRedacted.redacted_image_base64,
        latestRedacted.mime_type,
        file.name
      );
      closeModal();
      onApprove(redactedFile);
    };

    // Load file preview & run detection
    (async () => {
      try {
        settings = await sendBg('RAKSHA_GET_SETTINGS').catch(() => settings);
        base64Orig = await fileToBase64(file);
        imgObj.onload = () => redrawCanvas();
        imgObj.src = `data:${file.type};base64,${base64Orig}`;

        const detRes = await sendBg('RAKSHA_IMAGE_DETECT', {
          base64: base64Orig,
          mimeType: file.type,
          fileName: file.name,
          enabledCategories: settings.enabledCategories,
        });
        detections = detRes.detections || [];
        renderList();
        redrawCanvas();
        statusEl.className = detections.length > 0 ? 'status warn' : 'status good';
        statusEl.textContent =
          detections.length > 0
            ? `Detected ${detections.length} potential sensitive entities. Select which ones to redact.`
            : 'No sensitive PII detected by OCR + AI. You may still draw manual boxes or cancel.';
      } catch (err) {
        statusEl.className = 'status warn';
        statusEl.textContent = `Local Raksha backend error: ${err.message}. Upload is paused to protect privacy.`;
      }
    })();
  }

  document.addEventListener(
    'change',
    (e) => {
      const target = e.target;
      if (!(target instanceof HTMLInputElement) || target.type !== 'file') return;
      if (bypassInputs.has(target)) {
        bypassInputs.delete(target);
        return;
      }
      const adapter = window.__RAKSHA_ADAPTERS__.getActiveAdapter();
      if (adapter.isLoginElement(target)) return;

      const files = target.files;
      if (!files || files.length === 0) return;
      const file = files[0];
      if (!SUPPORTED_MIMES.has(file.type)) return;

      // Pause original upload immediately
      e.stopImmediatePropagation();
      e.preventDefault();
      target.value = '';

      openReviewModal({
        file,
        adapter,
        onApprove: (redactedFile) => {
          const check = window.__RAKSHA_ADAPTERS__.replaceInputFileVerified(target, redactedFile);
          if (!check.ok) {
            alert(`Raksha blocked upload: ${check.reason}`);
            return;
          }
          bypassInputs.add(target);
          target.dispatchEvent(new Event('change', { bubbles: true }));
        },
        onCancel: () => {
          target.value = '';
        },
      });
    },
    true
  );

  // Intercept drag-and-drop image uploads
  let bypassNextDrop = false;
  document.addEventListener(
    'drop',
    (e) => {
      if (bypassNextDrop) {
        bypassNextDrop = false;
        return;
      }
      const files = e.dataTransfer?.files;
      if (!files || files.length === 0) return;
      const file = files[0];
      if (!SUPPORTED_MIMES.has(file.type)) return;

      const adapter = window.__RAKSHA_ADAPTERS__.getActiveAdapter();
      const dropTarget = e.target instanceof Element ? e.target : document.body;
      if (adapter.isLoginElement(dropTarget)) return;

      e.stopImmediatePropagation();
      e.preventDefault();

      openReviewModal({
        file,
        adapter,
        onApprove: (redactedFile) => {
          try {
            const dt = new DataTransfer();
            dt.items.add(redactedFile);
            const syntheticDrop = new DragEvent('drop', {
              bubbles: true,
              cancelable: true,
              dataTransfer: dt,
            });
            bypassNextDrop = true;
            dropTarget.dispatchEvent(syntheticDrop);
          } catch (err) {
            alert(`Raksha blocked drag-drop upload: ${err?.message || 'Could not dispatch redacted file.'}`);
          }
        },
        onCancel: () => {},
      });
    },
    true
  );
})();
