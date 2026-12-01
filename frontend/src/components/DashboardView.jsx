import React from 'react';
import {
  ShieldCheck,
  ShieldAlert,
  FileText,
  Image as ImageIcon,
  Cpu,
  ScanSearch,
  Activity,
  Trash2,
} from 'lucide-react';

export default function DashboardView({ stats, modelStatus, backendOnline, onNavigate, onClearStats }) {
  const cards = [
    {
      label: 'Total Scans',
      value: stats?.total_scans ?? 0,
      icon: ScanSearch,
      accent: 'text-sky-400',
      bg: 'bg-sky-500/10 border-sky-500/20',
    },
    {
      label: 'Sensitive Entities Detected',
      value: stats?.total_entities_detected ?? 0,
      icon: ShieldAlert,
      accent: 'text-amber-400',
      bg: 'bg-amber-500/10 border-amber-500/20',
    },
    {
      label: 'Texts Protected',
      value: stats?.text_protected_count ?? 0,
      icon: FileText,
      accent: 'text-emerald-400',
      bg: 'bg-emerald-500/10 border-emerald-500/20',
    },
    {
      label: 'Images Protected',
      value: stats?.images_protected_count ?? 0,
      icon: ImageIcon,
      accent: 'text-violet-400',
      bg: 'bg-violet-500/10 border-violet-500/20',
    },
  ];

  return (
    <div className="space-y-6">
      {/* Status Banner */}
      <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-5 flex flex-col md:flex-row md:items-center md:justify-between gap-4">
        <div className="flex items-start gap-4">
          <div
            className={`p-3 rounded-xl border ${
              backendOnline
                ? 'bg-emerald-500/10 border-emerald-500/30 text-emerald-400'
                : 'bg-rose-500/10 border-rose-500/30 text-rose-400'
            }`}
          >
            <ShieldCheck className="w-7 h-7" />
          </div>
          <div>
            <div className="flex items-center gap-2.5">
              <h2 className="text-lg font-semibold text-white">Local Privacy Shield</h2>
              <span
                className={`text-xs font-medium px-2.5 py-0.5 rounded-full border ${
                  backendOnline
                    ? 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30'
                    : 'bg-rose-500/15 text-rose-300 border-rose-500/30'
                }`}
              >
                {backendOnline ? 'Active • 127.0.0.1 Local Inference' : 'Backend Offline'}
              </span>
            </div>
            <p className="text-sm text-slate-400 mt-1">
              All text analysis, OCR, and pixel redaction run locally on your machine. Original files never leave your device.
            </p>
          </div>
        </div>
        <div className="flex items-center gap-3 shrink-0">
          <button
            onClick={() => onNavigate('text')}
            className="px-4 py-2 rounded-lg bg-slate-800 hover:bg-slate-700 text-sm font-medium text-slate-200 border border-slate-700 transition cursor-pointer"
          >
            Protect Text
          </button>
          <button
            onClick={() => onNavigate('image')}
            className="px-4 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-sm font-medium text-white transition cursor-pointer"
          >
            Protect Image
          </button>
        </div>
      </div>

      {/* Real Metric Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {cards.map((c) => {
          const Icon = c.icon;
          return (
            <div
              key={c.label}
              className="rounded-xl border border-slate-800 bg-slate-900/60 p-4 flex items-center justify-between"
            >
              <div>
                <p className="text-xs font-medium uppercase tracking-wider text-slate-400">{c.label}</p>
                <p className="text-2xl font-bold text-white mt-1 tabular-nums">{c.value}</p>
              </div>
              <div className={`p-2.5 rounded-lg border ${c.bg} ${c.accent}`}>
                <Icon className="w-5 h-5" />
              </div>
            </div>
          );
        })}
      </div>

      {/* Model & Engine Status + Recent Privacy-Safe Activity */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5 space-y-4">
          <div className="flex items-center gap-2 text-slate-200 font-semibold">
            <Cpu className="w-4 h-4 text-sky-400" />
            <h3>Inference & OCR Engines</h3>
          </div>
          <div className="space-y-3 text-sm">
            <div className="flex items-center justify-between py-2 border-b border-slate-800/80">
              <span className="text-slate-400">Fine-Tuned BERT NER</span>
              <span
                className={`px-2 py-0.5 rounded text-xs font-medium ${
                  modelStatus?.bert_loaded
                    ? 'bg-emerald-500/15 text-emerald-300'
                    : 'bg-amber-500/15 text-amber-300'
                }`}
              >
                {modelStatus?.bert_loaded ? `Loaded (${modelStatus.bert_device})` : 'Not Loaded'}
              </span>
            </div>
            <div className="flex items-center justify-between py-2 border-b border-slate-800/80">
              <span className="text-slate-400">Indian PII & Checksums</span>
              <span className="px-2 py-0.5 rounded text-xs font-medium bg-emerald-500/15 text-emerald-300">
                {modelStatus?.indian_validators_active ? 'Active (Verhoeff + Luhn)' : 'Inactive'}
              </span>
            </div>
            <div className="flex items-center justify-between py-2 border-b border-slate-800/80">
              <span className="text-slate-400">Tesseract OCR</span>
              <span
                className={`px-2 py-0.5 rounded text-xs font-medium ${
                  modelStatus?.ocr_available
                    ? 'bg-emerald-500/15 text-emerald-300'
                    : 'bg-rose-500/15 text-rose-300'
                }`}
              >
                {modelStatus?.ocr_available ? `v${modelStatus.ocr_version}` : 'Unavailable'}
              </span>
            </div>
            <div className="pt-1">
              <p className="text-xs text-slate-500">
                Supported Entities ({modelStatus?.supported_entities?.length ?? 0}):{' '}
                <span className="text-slate-400">
                  {(modelStatus?.supported_entities || []).slice(0, 10).join(', ')}
                  {(modelStatus?.supported_entities?.length ?? 0) > 10 ? '…' : ''}
                </span>
              </p>
            </div>
          </div>
        </div>

        <div className="lg:col-span-2 rounded-xl border border-slate-800 bg-slate-900/60 p-5 flex flex-col">
          <div className="flex items-center justify-between mb-4">
            <div className="flex items-center gap-2 text-slate-200 font-semibold">
              <Activity className="w-4 h-4 text-emerald-400" />
              <h3>Recent Activity (Privacy-Safe Metadata)</h3>
            </div>
            {stats?.recent_activity?.length > 0 && (
              <button
                onClick={onClearStats}
                className="flex items-center gap-1.5 text-xs text-slate-400 hover:text-rose-400 transition cursor-pointer"
              >
                <Trash2 className="w-3.5 h-3.5" />
                Clear History
              </button>
            )}
          </div>

          {!stats?.recent_activity || stats.recent_activity.length === 0 ? (
            <div className="flex-1 flex flex-col items-center justify-center text-center py-10 text-slate-500">
              <ScanSearch className="w-8 h-8 mb-2 opacity-50" />
              <p className="text-sm font-medium text-slate-400">No scans recorded yet</p>
              <p className="text-xs mt-1 max-w-sm">
                Run a text or image privacy scan to see real aggregate counts and entity-type summaries here. No PII values are ever stored.
              </p>
            </div>
          ) : (
            <div className="divide-y divide-slate-800/80 overflow-y-auto max-h-64">
              {stats.recent_activity.map((item, idx) => (
                <div key={idx} className="py-2.5 flex items-center justify-between gap-4 text-sm">
                  <div>
                    <span className="font-mono text-xs px-2 py-0.5 rounded bg-slate-800 text-sky-300 mr-2">
                      {item.action}
                    </span>
                    <span className="text-slate-300">{item.details}</span>
                  </div>
                  <span className="text-xs text-slate-500 shrink-0">
                    {new Date(item.timestamp).toLocaleTimeString()}
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
