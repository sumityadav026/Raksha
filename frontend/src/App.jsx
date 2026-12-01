import React, { useCallback, useEffect, useState } from 'react';
import { Shield, LayoutDashboard, FileText, Image as ImageIcon, Settings, RefreshCw } from 'lucide-react';
import { rakshaApi } from './api/client';
import DashboardView from './components/DashboardView';
import TextProtectionView from './components/TextProtectionView';
import ImageProtectionView from './components/ImageProtectionView';
import SettingsView from './components/SettingsView';

const DEFAULT_CATEGORIES = [
  'Personal',
  'Contact',
  'Government ID',
  'Financial',
  'Credentials',
  'Location',
  'Other',
];

export default function App() {
  const [tab, setTab] = useState('dashboard');
  const [backendOnline, setBackendOnline] = useState(false);
  const [modelStatus, setModelStatus] = useState(null);
  const [stats, setStats] = useState(null);
  const [enabledCategories, setEnabledCategories] = useState(DEFAULT_CATEGORIES);
  const [fillColor, setFillColor] = useState('#000000');

  const refreshData = useCallback(async () => {
    try {
      const [health, model, st] = await Promise.all([
        rakshaApi.getHealth(),
        rakshaApi.getModelStatus(),
        rakshaApi.getStats(),
      ]);
      setBackendOnline(health.status === 'ok');
      setModelStatus(model);
      setStats(st);
    } catch {
      setBackendOnline(false);
    }
  }, []);

  useEffect(() => {
    refreshData();
  }, [refreshData]);

  const handleClearStats = async () => {
    try {
      const fresh = await rakshaApi.clearStats();
      setStats(fresh);
    } catch {
      // ignore
    }
  };

  const navItems = [
    { id: 'dashboard', label: 'Dashboard', icon: LayoutDashboard },
    { id: 'text', label: 'Text Protection', icon: FileText },
    { id: 'image', label: 'Image Protection', icon: ImageIcon },
    { id: 'settings', label: 'Settings', icon: Settings },
  ];

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 flex flex-col">
      {/* Header */}
      <header className="border-b border-slate-800/90 bg-slate-900/80 backdrop-blur sticky top-0 z-20">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 h-16 flex items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <div className="p-2 rounded-lg bg-emerald-500/15 border border-emerald-500/30 text-emerald-400">
              <Shield className="w-5 h-5" />
            </div>
            <div>
              <h1 className="text-base font-bold tracking-tight text-white">RAKSHA</h1>
              <p className="text-[11px] text-slate-400 leading-none">AI Browser Privacy Shield</p>
            </div>
          </div>

          <nav className="flex items-center gap-1 sm:gap-2">
            {navItems.map((item) => {
              const Icon = item.icon;
              const active = tab === item.id;
              return (
                <button
                  key={item.id}
                  onClick={() => setTab(item.id)}
                  className={`flex items-center gap-2 px-3 py-2 rounded-lg text-xs sm:text-sm font-medium transition cursor-pointer ${
                    active
                      ? 'bg-emerald-500/15 text-emerald-300 border border-emerald-500/30'
                      : 'text-slate-400 hover:text-slate-200 hover:bg-slate-800/70'
                  }`}
                >
                  <Icon className="w-4 h-4" />
                  <span className="hidden sm:inline">{item.label}</span>
                </button>
              );
            })}
          </nav>

          <button
            onClick={refreshData}
            title="Refresh backend status"
            className="p-2 rounded-lg text-slate-400 hover:text-white hover:bg-slate-800 transition cursor-pointer"
          >
            <RefreshCw className="w-4 h-4" />
          </button>
        </div>
      </header>

      {/* Main Content */}
      <main className="flex-1 max-w-7xl w-full mx-auto px-4 sm:px-6 py-6">
        {tab === 'dashboard' && (
          <DashboardView
            stats={stats}
            modelStatus={modelStatus}
            backendOnline={backendOnline}
            onNavigate={setTab}
            onClearStats={handleClearStats}
          />
        )}
        {tab === 'text' && (
          <TextProtectionView
            enabledCategories={enabledCategories}
            onActionComplete={refreshData}
          />
        )}
        {tab === 'image' && (
          <ImageProtectionView
            enabledCategories={enabledCategories}
            fillColor={fillColor}
            onActionComplete={refreshData}
          />
        )}
        {tab === 'settings' && (
          <SettingsView
            enabledCategories={enabledCategories}
            setEnabledCategories={setEnabledCategories}
            fillColor={fillColor}
            setFillColor={setFillColor}
            modelStatus={modelStatus}
            onClearStats={handleClearStats}
          />
        )}
      </main>
    </div>
  );
}
