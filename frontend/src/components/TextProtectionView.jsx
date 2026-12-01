import React, { useRef, useState } from 'react';
import {
  ScanSearch,
  CheckSquare,
  Square,
  Copy,
  Check,
  RotateCcw,
  PlusCircle,
  ShieldCheck,
  AlertTriangle,
} from 'lucide-react';
import { rakshaApi } from '../api/client';

const SAMPLE_TEXT =
  'My name is Rahul Sharma. My email is rahul@example.com, phone is +91 9876543210, PAN is ABCDE1234F, and UPI ID is rahul.sharma@okicici.';

export default function TextProtectionView({ enabledCategories, onActionComplete }) {
  const [text, setText] = useState('');
  const [detections, setDetections] = useState([]);
  const [selectedIds, setSelectedIds] = useState(new Set());
  const [sanitized, setSanitized] = useState(null);
  const [approved, setApproved] = useState(false);
  const [copied, setCopied] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [modelUsed, setModelUsed] = useState('');
  const [riskAssessment, setRiskAssessment] = useState(null);
  const textareaRef = useRef(null);

  const handleScan = async () => {
    if (!text.trim()) {
      setError('Please enter text to scan.');
      return;
    }
    setError('');
    setLoading(true);
    setSanitized(null);
    setApproved(false);
    try {
      const res = await rakshaApi.detectText(text, enabledCategories);
      setDetections(res.detections || []);
      setSelectedIds(new Set()); // User remains in control: nothing auto-redacted
      setModelUsed(res.model_used || '');
      setRiskAssessment(res.risk_assessment || null);
      onActionComplete?.();
    } catch (err) {
      setError(err.message || 'Failed to scan text.');
    } finally {
      setLoading(false);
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

  const selectAll = () => {
    setApproved(false);
    setSelectedIds(new Set(detections.map((d) => d.id)));
  };

  const deselectAll = () => {
    setApproved(false);
    setSelectedIds(new Set());
  };

  const handleAddManualSelection = () => {
    const el = textareaRef.current;
    if (!el) return;
    const start = el.selectionStart;
    const end = el.selectionEnd;
    if (start === end) {
      setError('Highlight a span inside the input text first to add a manual redaction.');
      return;
    }
    const snippet = text.slice(start, end);
    const id = `manual_${Date.now()}`;
    const masked = snippet.length <= 2 ? '**' : `${snippet[0]}***${snippet[snippet.length - 1]}`;
    const manualDet = {
      id,
      entity: 'MANUAL',
      masked_value: masked,
      start,
      end,
      confidence: 1.0,
      source: 'manual',
      validation: 'valid',
      category: 'Other',
      selected: true,
    };
    setDetections((prev) => [...prev, manualDet].sort((a, b) => a.start - b.start));
    setSelectedIds((prev) => new Set([...prev, id]));
    setError('');
  };

  const handleGeneratePreview = async () => {
    const chosen = detections.filter((d) => selectedIds.has(d.id));
    if (chosen.length === 0) {
      setError('Select at least one detected entity to redact.');
      return;
    }
    setError('');
    setLoading(true);
    try {
      const spans = chosen.map((d) => ({
        id: d.id,
        entity: d.entity,
        start: d.start,
        end: d.end,
      }));
      const res = await rakshaApi.redactText(text, spans);
      setSanitized(res);
      setApproved(false);
      onActionComplete?.();
    } catch (err) {
      setError(err.message || 'Redaction failed.');
    } finally {
      setLoading(false);
    }
  };

  const handleUndoPreview = () => {
    setSanitized(null);
    setApproved(false);
  };

  const handleApproveAndCopy = async () => {
    if (!sanitized) return;
    try {
      await navigator.clipboard.writeText(sanitized.sanitized_text);
      setApproved(true);
      setCopied(true);
      setTimeout(() => setCopied(false), 2500);
    } catch {
      setApproved(true);
    }
  };

  return (
    <div className="space-y-6">
      <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-lg font-semibold text-white">Text Privacy Protection</h2>
            <p className="text-sm text-slate-400">
              Detect sensitive entities locally, select exactly what to redact, verify the diff, and approve before sharing.
            </p>
          </div>
          <button
            onClick={() => {
              setText(SAMPLE_TEXT);
              setDetections([]);
              setSanitized(null);
              setApproved(false);
              setError('');
            }}
            className="text-xs px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-sky-300 border border-slate-700 transition cursor-pointer"
          >
            Load Synthetic Example
          </button>
        </div>

        <textarea
          ref={textareaRef}
          rows={5}
          value={text}
          onChange={(e) => {
            setText(e.target.value);
            setDetections([]);
            setSanitized(null);
            setApproved(false);
          }}
          placeholder="Paste or type text you plan to share online..."
          className="w-full rounded-xl border border-slate-700 bg-slate-950/80 p-3.5 text-sm text-slate-100 placeholder-slate-500 focus:outline-none focus:ring-2 focus:ring-emerald-500/50"
        />

        {error && (
          <div className="flex items-center gap-2 text-sm text-amber-300 bg-amber-500/10 border border-amber-500/30 rounded-lg px-3 py-2">
            <AlertTriangle className="w-4 h-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        <div className="flex flex-wrap items-center gap-3">
          <button
            onClick={handleScan}
            disabled={loading}
            className="flex items-center gap-2 px-4 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-500 disabled:opacity-50 text-sm font-medium text-white transition cursor-pointer"
          >
            <ScanSearch className="w-4 h-4" />
            {loading ? 'Scanning…' : 'Scan Text'}
          </button>
          <button
            onClick={handleAddManualSelection}
            className="flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-slate-800 hover:bg-slate-700 text-sm text-slate-200 border border-slate-700 transition cursor-pointer"
          >
            <PlusCircle className="w-4 h-4 text-sky-400" />
            Add Highlighted Span
          </button>
          {modelUsed && (
            <span className="text-xs text-slate-500 ml-auto">Engine: {modelUsed}</span>
          )}
        </div>
      </div>

      {/* Risk Assessment */}
      {riskAssessment && detections.length > 0 && (
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4 flex flex-wrap items-start justify-between gap-3">
          <div>
            <div className="flex items-center gap-2">
              <span className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                Privacy Risk:
              </span>
              <span
                className={`text-xs font-bold px-2.5 py-0.5 rounded-full ${
                  riskAssessment.level === 'Critical'
                    ? 'bg-rose-500/20 text-rose-300 border border-rose-500/40'
                    : riskAssessment.level === 'High'
                    ? 'bg-amber-500/20 text-amber-300 border border-amber-500/40'
                    : riskAssessment.level === 'Medium'
                    ? 'bg-sky-500/20 text-sky-300 border border-sky-500/40'
                    : 'bg-emerald-500/20 text-emerald-300 border border-emerald-500/40'
                }`}
              >
                {riskAssessment.level} ({riskAssessment.score}/100)
              </span>
            </div>
            <ul className="text-xs text-slate-400 mt-1.5 list-disc list-inside space-y-0.5">
              {riskAssessment.reasons.map((r, i) => (
                <li key={i}>{r}</li>
              ))}
            </ul>
          </div>
        </div>
      )}

      {/* Detections Table */}
      {detections.length > 0 && (
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h3 className="font-semibold text-white">
              Detected Entities ({detections.length}) — {selectedIds.size} Selected
            </h3>
            <div className="flex items-center gap-2">
              <button
                onClick={selectAll}
                className="text-xs px-2.5 py-1.5 rounded bg-slate-800 hover:bg-slate-700 text-slate-200 border border-slate-700 cursor-pointer"
              >
                Select All
              </button>
              <button
                onClick={deselectAll}
                className="text-xs px-2.5 py-1.5 rounded bg-slate-800 hover:bg-slate-700 text-slate-200 border border-slate-700 cursor-pointer"
              >
                Deselect All
              </button>
              <button
                onClick={handleGeneratePreview}
                disabled={selectedIds.size === 0 || loading}
                className="text-xs px-3.5 py-1.5 rounded bg-sky-600 hover:bg-sky-500 disabled:opacity-40 font-medium text-white cursor-pointer"
              >
                Preview Sanitized Text
              </button>
            </div>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-sm text-left">
              <thead className="text-xs uppercase text-slate-400 border-b border-slate-800">
                <tr>
                  <th className="py-2 pr-3">Redact</th>
                  <th className="py-2 pr-3">Entity</th>
                  <th className="py-2 pr-3">Masked Value</th>
                  <th className="py-2 pr-3">Source</th>
                  <th className="py-2 pr-3">Validation</th>
                  <th className="py-2">Confidence</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {detections.map((d) => {
                  const isSelected = selectedIds.has(d.id);
                  return (
                    <tr
                      key={d.id}
                      onClick={() => toggleSelect(d.id)}
                      className={`cursor-pointer transition ${
                        isSelected ? 'bg-emerald-500/5' : 'hover:bg-slate-800/40'
                      }`}
                    >
                      <td className="py-2.5 pr-3">
                        {isSelected ? (
                          <CheckSquare className="w-4 h-4 text-emerald-400" />
                        ) : (
                          <Square className="w-4 h-4 text-slate-500" />
                        )}
                      </td>
                      <td className="py-2.5 pr-3">
                        <span className="px-2 py-0.5 rounded text-xs font-semibold bg-slate-800 text-sky-300 border border-slate-700">
                          {d.entity}
                        </span>
                      </td>
                      <td className="py-2.5 pr-3 font-mono text-xs text-slate-200">{d.masked_value}</td>
                      <td className="py-2.5 pr-3 text-xs text-slate-400">{d.source}</td>
                      <td className="py-2.5 pr-3 text-xs">
                        <span
                          className={`px-2 py-0.5 rounded ${
                            d.validation === 'valid'
                              ? 'bg-emerald-500/15 text-emerald-300'
                              : d.validation === 'invalid'
                              ? 'bg-rose-500/15 text-rose-300'
                              : 'bg-slate-800 text-slate-300'
                          }`}
                        >
                          {d.validation}
                        </span>
                      </td>
                      <td className="py-2.5 text-xs tabular-nums text-slate-300">
                        {Math.round(d.confidence * 100)}%
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Original vs Sanitized Comparison & Approval */}
      {sanitized && (
        <div className="rounded-xl border border-emerald-500/30 bg-slate-900/70 p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h3 className="font-semibold text-white flex items-center gap-2">
              <ShieldCheck className="w-5 h-5 text-emerald-400" />
              Original vs Sanitized Comparison ({sanitized.redacted_count} redacted)
            </h3>
            <div className="flex items-center gap-2">
              <button
                onClick={handleUndoPreview}
                className="flex items-center gap-1.5 text-xs px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-300 border border-slate-700 cursor-pointer"
              >
                <RotateCcw className="w-3.5 h-3.5" />
                Undo
              </button>
              <button
                onClick={handleApproveAndCopy}
                className="flex items-center gap-1.5 text-xs px-4 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 font-medium text-white cursor-pointer"
              >
                {copied ? <Check className="w-3.5 h-3.5" /> : <Copy className="w-3.5 h-3.5" />}
                {copied ? 'Approved & Copied!' : 'Approve & Copy Sanitized Text'}
              </button>
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-3.5">
              <p className="text-xs font-medium text-slate-400 mb-2">Original Text</p>
              <p className="text-sm text-slate-300 whitespace-pre-wrap break-words">{text}</p>
            </div>
            <div className="rounded-lg border border-emerald-500/30 bg-slate-950/70 p-3.5">
              <p className="text-xs font-medium text-emerald-400 mb-2">Sanitized Text (Outgoing)</p>
              <p className="text-sm text-emerald-100 whitespace-pre-wrap break-words">
                {sanitized.sanitized_text}
              </p>
            </div>
          </div>

          {approved && (
            <p className="text-xs text-emerald-300">
              Approved! Only the sanitized text was copied to your clipboard.
            </p>
          )}
        </div>
      )}
    </div>
  );
}
