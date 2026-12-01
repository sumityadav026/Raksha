import React from 'react';
import { Sliders, Globe, Lock, Trash2 } from 'lucide-react';

const ALL_CATEGORIES = [
  'Personal',
  'Contact',
  'Government ID',
  'Financial',
  'Credentials',
  'Location',
  'Other',
];

const SUPPORTED_SITES = [
  { name: 'WhatsApp Web', scope: 'Browser-only (web.whatsapp.com)', status: 'Supported via DataTransfer + File Input' },
  { name: 'Gmail', scope: 'mail.google.com', status: 'Supported via File Input + Compose Drop' },
  { name: 'Instagram Web', scope: 'instagram.com', status: 'Supported via File Input Interception' },
  { name: 'LinkedIn', scope: 'linkedin.com', status: 'Supported via File Input Interception' },
  { name: 'Telegram Web', scope: 'web.telegram.org', status: 'Supported via File Input + Drop' },
];

export default function SettingsView({
  enabledCategories,
  setEnabledCategories,
  fillColor,
  setFillColor,
  modelStatus,
  onClearStats,
}) {
  const toggleCategory = (cat) => {
    setEnabledCategories((prev) =>
      prev.includes(cat) ? prev.filter((c) => c !== cat) : [...prev, cat]
    );
  };

  return (
    <div className="space-y-6">
      <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5 space-y-4">
        <div className="flex items-center gap-2 text-white font-semibold">
          <Sliders className="w-4 h-4 text-sky-400" />
          <h3>Detection Categories & Redaction Style</h3>
        </div>

        <div className="space-y-2">
          <p className="text-xs text-slate-400">Active PII Categories</p>
          <div className="flex flex-wrap gap-2">
            {ALL_CATEGORIES.map((cat) => {
              const active = enabledCategories.includes(cat);
              return (
                <button
                  key={cat}
                  onClick={() => toggleCategory(cat)}
                  className={`px-3 py-1.5 rounded-lg text-xs font-medium border cursor-pointer transition ${
                    active
                      ? 'bg-emerald-500/15 border-emerald-500/40 text-emerald-300'
                      : 'bg-slate-950 border-slate-800 text-slate-400 hover:border-slate-700'
                  }`}
                >
                  {cat}
                </button>
              );
            })}
          </div>
        </div>

        <div className="pt-2 flex items-center gap-4">
          <label className="text-xs text-slate-400">Default Pixel Redaction Fill:</label>
          <div className="flex items-center gap-2">
            {['#000000', '#0F172A', '#1E293B'].map((c) => (
              <button
                key={c}
                onClick={() => setFillColor(c)}
                style={{ backgroundColor: c }}
                className={`w-7 h-7 rounded-md border-2 cursor-pointer ${
                  fillColor === c ? 'border-emerald-400 scale-110' : 'border-slate-700'
                }`}
                title={c}
              />
            ))}
          </div>
        </div>
      </div>

      <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5 space-y-3">
        <div className="flex items-center gap-2 text-white font-semibold">
          <Globe className="w-4 h-4 text-emerald-400" />
          <h3>Chrome Extension Website Integrations (Browser-Only Scope)</h3>
        </div>
        <p className="text-xs text-slate-400">
          Raksha protects outgoing uploads in supported Chrome browser tabs. Native desktop or mobile apps (such as native WhatsApp) are outside browser extension scope.
        </p>
        <div className="divide-y divide-slate-800/80 text-sm">
          {SUPPORTED_SITES.map((s) => (
            <div key={s.name} className="py-2.5 flex flex-wrap items-center justify-between gap-2">
              <div>
                <span className="font-medium text-slate-200">{s.name}</span>
                <span className="text-xs text-slate-500 ml-2">{s.scope}</span>
              </div>
              <span className="text-xs px-2.5 py-0.5 rounded-full bg-emerald-500/10 text-emerald-300 border border-emerald-500/20">
                {s.status}
              </span>
            </div>
          ))}
        </div>
      </div>

      <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5 flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-start gap-3">
          <Lock className="w-5 h-5 text-emerald-400 mt-0.5" />
          <div>
            <h4 className="text-sm font-semibold text-white">Local-Only Privacy Guarantee</h4>
            <p className="text-xs text-slate-400 mt-0.5">
              Model: {modelStatus?.bert_loaded ? modelStatus.bert_model_path : 'Structured Rules'} •
              Original text and images are never persisted or sent to external AI APIs.
            </p>
          </div>
        </div>
        <button
          onClick={onClearStats}
          className="flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-rose-500/10 hover:bg-rose-500/20 text-rose-300 border border-rose-500/30 text-xs font-medium cursor-pointer"
        >
          <Trash2 className="w-3.5 h-3.5" />
          Reset Aggregate Stats
        </button>
      </div>
    </div>
  );
}
