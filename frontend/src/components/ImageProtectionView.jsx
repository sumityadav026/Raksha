import React, { useEffect, useRef, useState } from 'react';
import {
  Upload,
  ScanSearch,
  CheckSquare,
  Square,
  Pencil,
  Trash2,
  ShieldCheck,
  AlertTriangle,
  Download,
  RotateCcw,
} from 'lucide-react';
import { rakshaApi } from '../api/client';

export default function ImageProtectionView({ enabledCategories, fillColor, onActionComplete }) {
  const [file, setFile] = useState(null);
  const [previewUrl, setPreviewUrl] = useState('');
  const [imgDims, setImgDims] = useState({ width: 0, height: 0 });
  const [detections, setDetections] = useState([]);
  const [selectedIds, setSelectedIds] = useState(new Set());
  const [drawMode, setDrawMode] = useState(false);
  const [dragBox, setDragBox] = useState(null);
  const [redactResult, setRedactResult] = useState(null);
  const [approved, setApproved] = useState(false);
  const [acceptUnresolvedRisk, setAcceptUnresolvedRisk] = useState(false);
  const [requireFaceRedaction, setRequireFaceRedaction] = useState(true);
  const [riskAssessment, setRiskAssessment] = useState(null);
  const [workflowStatus, setWorkflowStatus] = useState('Idle');
  const [loading, setLoading] = useState(false);
  const [stageLabel, setStageLabel] = useState('');
  const [error, setError] = useState('');

  const canvasRef = useRef(null);
  const imgObjRef = useRef(null);
  const dragStartRef = useRef(null);

  useEffect(() => {
    return () => {
      if (previewUrl) URL.revokeObjectURL(previewUrl);
    };
  }, [previewUrl]);

  // Redraw interactive canvas whenever detections, selection, or dragBox changes
  useEffect(() => {
    const canvas = canvasRef.current;
    const img = imgObjRef.current;
    if (!canvas || !img || !imgDims.width) return;

    canvas.width = imgDims.width;
    canvas.height = imgDims.height;
    const ctx = canvas.getContext('2d');
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    ctx.drawImage(img, 0, 0, imgDims.width, imgDims.height);

    detections.forEach((d) => {
      if (!d.bbox) return;
      const isSelected = selectedIds.has(d.id);
      ctx.save();
      ctx.lineWidth = Math.max(2, Math.round(imgDims.width / 350));
      if (isSelected) {
        ctx.fillStyle = 'rgba(16, 185, 129, 0.25)';
        ctx.strokeStyle = '#10B981';
        ctx.fillRect(d.bbox.x, d.bbox.y, d.bbox.width, d.bbox.height);
        ctx.strokeRect(d.bbox.x, d.bbox.y, d.bbox.width, d.bbox.height);
      } else {
        ctx.setLineDash([6, 4]);
        ctx.strokeStyle = d.bbox.mapping_ambiguous ? '#F59E0B' : '#38BDF8';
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
  }, [detections, selectedIds, dragBox, imgDims]);

  const handleFileChange = (selectedFile) => {
    if (!selectedFile) return;
    if (!['image/png', 'image/jpeg', 'image/webp'].includes(selectedFile.type)) {
      setError('Unsupported image format. Please select a PNG, JPEG, or WebP image.');
      return;
    }
    setError('');
    setFile(selectedFile);
    setDetections([]);
    setSelectedIds(new Set());
    setRedactResult(null);
    setApproved(false);

    const url = URL.createObjectURL(selectedFile);
    setPreviewUrl(url);

    const img = new Image();
    img.onload = () => {
      imgObjRef.current = img;
      setImgDims({ width: img.naturalWidth, height: img.naturalHeight });
    };
    img.src = url;
  };

  const handleScanImage = async () => {
    if (!file) return;
    setError('');
    setLoading(true);
    setWorkflowStatus('Processing');
    setStageLabel('Running local OCR, Hybrid PII detection, and QR/barcode/face checks…');
    setRedactResult(null);
    setApproved(false);
    setAcceptUnresolvedRisk(false);
    try {
      const res = await rakshaApi.detectImage(file, enabledCategories);
      const found = res.detections || [];
      setDetections(found);
      setRiskAssessment(res.risk_assessment || null);
      setSelectedIds(new Set()); // User chooses what to redact
      setWorkflowStatus(found.length > 0 ? 'PII detected' : 'Manual review required');
      onActionComplete?.();
    } catch (err) {
      setError(err.message || 'Image scan failed.');
      setWorkflowStatus('Idle');
    } finally {
      setLoading(false);
      setStageLabel('');
    }
  };

  const toggleSelect = (id) => {
    setApproved(false);
    setSelectedIds((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  const removeDetection = (id) => {
    setDetections((prev) => prev.filter((d) => d.id !== id));
    setSelectedIds((prev) => {
      const next = new Set(prev);
      next.delete(id);
      return next;
    });
  };

  const toCanvasCoords = (e) => {
    const canvas = canvasRef.current;
    const rect = canvas.getBoundingClientRect();
    const scaleX = canvas.width / rect.width;
    const scaleY = canvas.height / rect.height;
    return {
      x: Math.max(0, Math.min(canvas.width, Math.round((e.clientX - rect.left) * scaleX))),
      y: Math.max(0, Math.min(canvas.height, Math.round((e.clientY - rect.top) * scaleY))),
    };
  };

  const handleMouseDown = (e) => {
    if (!drawMode || !canvasRef.current) return;
    const pt = toCanvasCoords(e);
    dragStartRef.current = pt;
    setDragBox({ x: pt.x, y: pt.y, width: 1, height: 1 });
  };

  const handleMouseMove = (e) => {
    if (!drawMode || !dragStartRef.current) return;
    const pt = toCanvasCoords(e);
    const s = dragStartRef.current;
    setDragBox({
      x: Math.min(s.x, pt.x),
      y: Math.min(s.y, pt.y),
      width: Math.max(1, Math.abs(pt.x - s.x)),
      height: Math.max(1, Math.abs(pt.y - s.y)),
    });
  };

  const handleMouseUp = () => {
    if (!drawMode || !dragStartRef.current || !dragBox) return;
    dragStartRef.current = null;
    if (dragBox.width >= 6 && dragBox.height >= 6) {
      const id = `manual_${Date.now()}`;
      const manualDet = {
        id,
        entity: 'MANUAL_REGION',
        masked_value: `${dragBox.width}×${dragBox.height}px`,
        start: 0,
        end: 0,
        confidence: 1.0,
        source: 'manual',
        validation: 'valid',
        category: 'Other',
        selected: true,
        bbox: { ...dragBox, word_indices: [], mapping_ambiguous: false },
      };
      setDetections((prev) => [...prev, manualDet]);
      setSelectedIds((prev) => new Set([...prev, id]));
    }
    setDragBox(null);
  };

  const handleRedactAndVerify = async () => {
    if (!file) return;
    const boxes = detections
      .filter((d) => selectedIds.has(d.id) && d.bbox)
      .map((d) => ({
        x: d.bbox.x,
        y: d.bbox.y,
        width: d.bbox.width,
        height: d.bbox.height,
      }));
    if (boxes.length === 0) {
      setError('Select at least one detected entity or draw a manual region to redact.');
      return;
    }

    setError('');
    setLoading(true);
    setWorkflowStatus('Processing');
    setStageLabel('Overwriting pixels, stripping EXIF, and running 2nd-pass OCR + visual verification…');
    setAcceptUnresolvedRisk(false);
    try {
      const res = await rakshaApi.redactImage(file, boxes, fillColor, null, requireFaceRedaction);
      setRedactResult(res);
      setApproved(false);
      setWorkflowStatus(
        res.verification?.passed ? 'Verification passed' : 'Verification incomplete'
      );
      onActionComplete?.();
    } catch (err) {
      setError(err.message || 'Image redaction failed.');
      setWorkflowStatus('Manual review required');
    } finally {
      setLoading(false);
      setStageLabel('');
    }
  };

  const handleApproveAndDownload = () => {
    if (!redactResult) return;
    setApproved(true);
    const ext = redactResult.mime_type.split('/')[1] || 'png';
    const link = document.createElement('a');
    link.href = `data:${redactResult.mime_type};base64,${redactResult.redacted_image_base64}`;
    link.download = `raksha-redacted.${ext}`;
    link.click();
  };

  return (
    <div className="space-y-6">
      <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-lg font-semibold text-white">Image Privacy Protection</h2>
            <p className="text-sm text-slate-400">
              Extract text with local OCR, select entities or draw regions, overwrite pixels irreversibly, and verify with 2nd-pass OCR.
            </p>
          </div>
          <label className="flex items-center gap-2 px-4 py-2 rounded-lg bg-slate-800 hover:bg-slate-700 text-sm font-medium text-slate-200 border border-slate-700 cursor-pointer transition">
            <Upload className="w-4 h-4 text-sky-400" />
            <span>{file ? 'Change Image' : 'Select Image (PNG/JPG/WebP)'}</span>
            <input
              type="file"
              accept="image/png,image/jpeg,image/webp"
              className="hidden"
              onChange={(e) => handleFileChange(e.target.files?.[0])}
            />
          </label>
        </div>

        {error && (
          <div className="flex items-center gap-2 text-sm text-amber-300 bg-amber-500/10 border border-amber-500/30 rounded-lg px-3 py-2">
            <AlertTriangle className="w-4 h-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        {file && (
          <div className="flex flex-wrap items-center gap-3">
            <button
              onClick={handleScanImage}
              disabled={loading}
              className="flex items-center gap-2 px-4 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-500 disabled:opacity-50 text-sm font-medium text-white cursor-pointer"
            >
              <ScanSearch className="w-4 h-4" />
              {loading && stageLabel ? 'Processing…' : 'Scan Image for PII'}
            </button>

            <button
              onClick={() => setDrawMode((v) => !v)}
              className={`flex items-center gap-1.5 px-3.5 py-2 rounded-lg text-sm border cursor-pointer transition ${
                drawMode
                  ? 'bg-rose-500/20 border-rose-500/50 text-rose-200'
                  : 'bg-slate-800 border-slate-700 text-slate-200 hover:bg-slate-700'
              }`}
            >
              <Pencil className="w-4 h-4" />
              {drawMode ? 'Drawing Mode ON (Drag on Image)' : 'Draw Manual Box'}
            </button>

            <label className="flex items-center gap-2 text-xs text-slate-300 cursor-pointer ml-1">
              <input
                type="checkbox"
                checked={requireFaceRedaction}
                onChange={(e) => setRequireFaceRedaction(e.target.checked)}
                className="accent-emerald-500"
              />
              Require Face Redaction
            </label>

            <span className="ml-auto text-xs px-2.5 py-1 rounded-full bg-slate-800 text-sky-300 border border-slate-700">
              Status: {workflowStatus}
            </span>

            {stageLabel && <span className="text-xs text-sky-300 w-full">{stageLabel}</span>}
          </div>
        )}

        {riskAssessment && detections.length > 0 && (
          <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3 text-xs space-y-1">
            <div className="flex items-center gap-2">
              <span className="text-slate-400 font-semibold">Privacy Risk:</span>
              <span
                className={`font-bold px-2 py-0.5 rounded-full ${
                  riskAssessment.level === 'Critical'
                    ? 'bg-rose-500/20 text-rose-300'
                    : riskAssessment.level === 'High'
                    ? 'bg-amber-500/20 text-amber-300'
                    : 'bg-sky-500/20 text-sky-300'
                }`}
              >
                {riskAssessment.level} ({riskAssessment.score}/100)
              </span>
            </div>
            <p className="text-slate-400">{riskAssessment.reasons.join(' • ')}</p>
          </div>
        )}
      </div>

      {file && (
        <div className="grid grid-cols-1 lg:grid-cols-5 gap-6">
          {/* Interactive Canvas */}
          <div className="lg:col-span-3 rounded-xl border border-slate-800 bg-slate-900/60 p-4 space-y-3">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-semibold text-slate-200">
                Original Image & Detection Boxes ({imgDims.width}×{imgDims.height}px)
              </h3>
              <span className="text-xs text-slate-400">
                Green = selected • Blue = detected • Amber = partial-word mapping
              </span>
            </div>
            <div className="rounded-lg overflow-hidden border border-slate-800 bg-slate-950 flex items-center justify-center">
              <canvas
                ref={canvasRef}
                onMouseDown={handleMouseDown}
                onMouseMove={handleMouseMove}
                onMouseUp={handleMouseUp}
                className={`max-w-full max-h-[480px] object-contain ${
                  drawMode ? 'cursor-crosshair' : 'cursor-default'
                }`}
              />
            </div>
          </div>

          {/* Entity Selection List */}
          <div className="lg:col-span-2 rounded-xl border border-slate-800 bg-slate-900/60 p-4 flex flex-col space-y-3">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-semibold text-slate-200">
                Detected Regions ({detections.length})
              </h3>
              {detections.length > 0 && (
                <div className="flex gap-2">
                  <button
                    onClick={() => setSelectedIds(new Set(detections.map((d) => d.id)))}
                    className="text-xs px-2 py-1 rounded bg-slate-800 text-slate-200 hover:bg-slate-700 cursor-pointer"
                  >
                    All
                  </button>
                  <button
                    onClick={() => setSelectedIds(new Set())}
                    className="text-xs px-2 py-1 rounded bg-slate-800 text-slate-200 hover:bg-slate-700 cursor-pointer"
                  >
                    None
                  </button>
                </div>
              )}
            </div>

            {detections.length === 0 ? (
              <div className="flex-1 flex items-center justify-center text-center text-xs text-slate-500 py-12">
                Click "Scan Image for PII" or enable "Draw Manual Box" to select regions for redaction.
              </div>
            ) : (
              <div className="space-y-2 overflow-y-auto max-h-[380px] pr-1">
                {detections.map((d) => {
                  const isSelected = selectedIds.has(d.id);
                  return (
                    <div
                      key={d.id}
                      onClick={() => toggleSelect(d.id)}
                      className={`p-2.5 rounded-lg border cursor-pointer transition flex items-start justify-between gap-2 ${
                        isSelected
                          ? 'bg-emerald-500/10 border-emerald-500/40'
                          : 'bg-slate-950/60 border-slate-800 hover:border-slate-700'
                      }`}
                    >
                      <div className="flex items-start gap-2.5 min-w-0">
                        {isSelected ? (
                          <CheckSquare className="w-4 h-4 text-emerald-400 shrink-0 mt-0.5" />
                        ) : (
                          <Square className="w-4 h-4 text-slate-500 shrink-0 mt-0.5" />
                        )}
                        <div className="min-w-0">
                          <div className="flex items-center gap-1.5 flex-wrap">
                            <span className="text-xs font-semibold text-sky-300">{d.entity}</span>
                            <span className="text-[11px] text-slate-500">
                              {Math.round(d.confidence * 100)}%
                            </span>
                            {d.bbox?.mapping_ambiguous && (
                              <span className="text-[10px] px-1.5 py-0.5 rounded bg-amber-500/15 text-amber-300">
                                partial match
                              </span>
                            )}
                          </div>
                          <p className="font-mono text-xs text-slate-300 truncate mt-0.5">
                            {d.masked_value}
                          </p>
                        </div>
                      </div>
                      <button
                        onClick={(e) => {
                          e.stopPropagation();
                          removeDetection(d.id);
                        }}
                        title="Remove detection"
                        className="text-slate-500 hover:text-rose-400 p-1 cursor-pointer"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  );
                })}
              </div>
            )}

            <button
              onClick={handleRedactAndVerify}
              disabled={selectedIds.size === 0 || loading}
              className="w-full py-2.5 rounded-lg bg-sky-600 hover:bg-sky-500 disabled:opacity-40 text-sm font-medium text-white cursor-pointer transition mt-auto"
            >
              Redact Selected ({selectedIds.size}) & Verify
            </button>
          </div>
        </div>
      )}

      {/* Final Preview + Second-Pass OCR Verification + Approval */}
      {redactResult && (
        <div className="rounded-xl border border-emerald-500/30 bg-slate-900/70 p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2.5">
              <ShieldCheck className="w-5 h-5 text-emerald-400" />
              <h3 className="font-semibold text-white">
                Redacted Preview & Second-Pass OCR Verification
              </h3>
            </div>
            <div className="flex items-center gap-2">
              <button
                onClick={() => setRedactResult(null)}
                className="flex items-center gap-1.5 text-xs px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-300 border border-slate-700 cursor-pointer"
              >
                <RotateCcw className="w-3.5 h-3.5" />
                Back / Edit
              </button>
              <button
                onClick={handleApproveAndDownload}
                disabled={!redactResult.verification.passed && !acceptUnresolvedRisk}
                className={`flex items-center gap-1.5 text-xs px-4 py-1.5 rounded-lg font-medium text-white cursor-pointer disabled:opacity-40 disabled:cursor-not-allowed ${
                  redactResult.verification.passed
                    ? 'bg-emerald-600 hover:bg-emerald-500'
                    : 'bg-amber-600 hover:bg-amber-500'
                }`}
              >
                <Download className="w-3.5 h-3.5" />
                {approved
                  ? 'Approved & Downloaded'
                  : redactResult.verification.passed
                  ? 'Approve & Download Redacted Image'
                  : 'Download with Risk Warning'}
              </button>
            </div>
          </div>

          <div
            className={`rounded-lg border p-3 text-xs flex items-start gap-2.5 ${
              redactResult.verification.passed
                ? 'bg-emerald-500/10 border-emerald-500/30 text-emerald-200'
                : 'bg-amber-500/10 border-amber-500/30 text-amber-200'
            }`}
          >
            {redactResult.verification.passed ? (
              <ShieldCheck className="w-4 h-4 shrink-0 mt-0.5 text-emerald-400" />
            ) : (
              <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5 text-amber-400" />
            )}
            <div className="space-y-1.5">
              <p className="font-medium">
                {redactResult.verification.passed
                  ? 'Verification passed: OCR, structured PII, QR/barcode, and face checks found no unresolved regions.'
                  : redactResult.verification.warning}
              </p>
              {redactResult.verification.checks && (
                <div className="flex flex-wrap gap-2 text-[11px]">
                  {Object.entries(redactResult.verification.checks).map(([k, v]) => (
                    <span key={k} className="px-2 py-0.5 rounded bg-slate-900/70 border border-slate-700/70">
                      {k}: {v}
                    </span>
                  ))}
                </div>
              )}
              {!redactResult.verification.passed && (
                <label className="flex items-center gap-2 text-[11px] text-amber-100 cursor-pointer pt-1">
                  <input
                    type="checkbox"
                    checked={acceptUnresolvedRisk}
                    onChange={(e) => setAcceptUnresolvedRisk(e.target.checked)}
                    className="accent-amber-500"
                  />
                  I understand unresolved sensitive regions remain and want to export anyway.
                </label>
              )}
              <p className="text-[11px] opacity-80">
                EXIF/Metadata stripped: {redactResult.exif_stripped ? 'Yes' : 'No'} •{' '}
                {redactResult.verification.disclaimer}
              </p>
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div className="rounded-lg border border-slate-800 bg-slate-950 p-3">
              <p className="text-xs font-medium text-slate-400 mb-2">Original</p>
              <img src={previewUrl} alt="Original" className="max-h-80 mx-auto rounded" />
            </div>
            <div className="rounded-lg border border-emerald-500/30 bg-slate-950 p-3">
              <p className="text-xs font-medium text-emerald-400 mb-2">
                Redacted Flattened Export ({redactResult.mime_type})
              </p>
              <img
                src={`data:${redactResult.mime_type};base64,${redactResult.redacted_image_base64}`}
                alt="Redacted"
                className="max-h-80 mx-auto rounded"
              />
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
