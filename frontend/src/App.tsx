import React, { useEffect, useState } from 'react';
import {
  LayoutDashboard,
  Camera,
  Image as ImageIcon,
  Film,
  Mountain,
  Car,
  Route,
  Database,
  Map as MapIcon,
  FileText,
  Settings,
  Menu,
  X,
  Wifi,
  WifiOff,
  LogIn,
  LogOut,
  Shield,
} from 'lucide-react';
import { apiFetch, getStoredToken, NavSection, setStoredToken, User } from './lib/api';
import { getOfflinePendingCounts, syncOfflineQueue } from './lib/offlineDb';
import { RoadGuardLogo } from './components/Logo';
import { AuthModal } from './components/AuthModal';
import { OverviewPage } from './pages/OverviewPage';
import { LiveDetectionPage } from './pages/LiveDetectionPage';
import { ImageAnalysisPage } from './pages/ImageAnalysisPage';
import { VideoAnalysisPage } from './pages/VideoAnalysisPage';
import { TerrainIntelligencePage } from './pages/TerrainIntelligencePage';
import { VehicleDamagePage } from './pages/VehicleDamagePage';
import { RouteMonitoringPage } from './pages/RouteMonitoringPage';
import { HazardRecordsPage } from './pages/HazardRecordsPage';
import { InteractiveMapPage } from './pages/InteractiveMapPage';
import { ReportsPage } from './pages/ReportsPage';
import { SettingsPage } from './pages/SettingsPage';

const NAV_ITEMS: { id: NavSection; label: string; icon: any }[] = [
  { id: 'overview', label: 'Overview', icon: LayoutDashboard },
  { id: 'live', label: 'Live Detection', icon: Camera },
  { id: 'image', label: 'Image Analysis', icon: ImageIcon },
  { id: 'video', label: 'Video Analysis', icon: Film },
  { id: 'terrain', label: 'Road Terrain Intelligence', icon: Mountain },
  { id: 'vehicle-risk', label: 'Vehicle Damage Analyzer', icon: Car },
  { id: 'routes', label: 'Route Monitoring', icon: Route },
  { id: 'hazards', label: 'Hazard Records', icon: Database },
  { id: 'map', label: 'Interactive Map', icon: MapIcon },
  { id: 'reports', label: 'Reports', icon: FileText },
  { id: 'settings', label: 'Settings', icon: Settings },
];

export default function App() {
  const [section, setSection] = useState<NavSection>('overview');
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [online, setOnline] = useState(navigator.onLine);
  const [pendingSync, setPendingSync] = useState(0);
  const [user, setUser] = useState<User | null>(null);
  const [showAuth, setShowAuth] = useState(false);

  async function refreshPending() {
    try {
      const c = await getOfflinePendingCounts();
      setPendingSync(c.total);
    } catch {
      // ignore
    }
  }

  useEffect(() => {
    if (getStoredToken()) {
      apiFetch<{ user: User }>('/api/v1/auth/me')
        .then((r) => setUser(r.user))
        .catch(() => setStoredToken(null));
    }
    refreshPending();

    const onOnline = async () => {
      setOnline(true);
      try {
        await syncOfflineQueue();
      } catch {
        // retry later
      }
      refreshPending();
    };
    const onOffline = () => setOnline(false);
    window.addEventListener('online', onOnline);
    window.addEventListener('offline', onOffline);
    return () => {
      window.removeEventListener('online', onOnline);
      window.removeEventListener('offline', onOffline);
    };
  }, []);

  async function handleLogout() {
    try {
      await apiFetch('/api/v1/auth/logout', { method: 'POST' });
    } catch {
      // ignore
    }
    setStoredToken(null);
    setUser(null);
  }

  function renderPage() {
    switch (section) {
      case 'overview':
        return <OverviewPage onNavigate={setSection} />;
      case 'live':
        return <LiveDetectionPage onPendingSyncChange={refreshPending} />;
      case 'image':
        return <ImageAnalysisPage />;
      case 'video':
        return <VideoAnalysisPage />;
      case 'terrain':
        return <TerrainIntelligencePage />;
      case 'vehicle-risk':
        return <VehicleDamagePage />;
      case 'routes':
        return <RouteMonitoringPage />;
      case 'hazards':
        return <HazardRecordsPage />;
      case 'map':
        return <InteractiveMapPage />;
      case 'reports':
        return <ReportsPage />;
      case 'settings':
        return <SettingsPage user={user} onPendingSyncChange={refreshPending} />;
      default:
        return <OverviewPage onNavigate={setSection} />;
    }
  }

  return (
    <div className="min-h-screen flex bg-[#0A0E14] text-slate-100">
      {/* Mobile Overlay */}
      {sidebarOpen && (
        <div
          className="fixed inset-0 z-30 bg-black/60 lg:hidden"
          onClick={() => setSidebarOpen(false)}
        />
      )}

      {/* Sidebar */}
      <aside
        className={`fixed lg:sticky top-0 left-0 z-40 h-screen w-64 bg-[#0D131C] border-r border-[#1E293B] flex flex-col transition-transform duration-200 ${
          sidebarOpen ? 'translate-x-0' : '-translate-x-full lg:translate-x-0'
        }`}
      >
        <div className="h-16 px-4 flex items-center justify-between border-b border-[#1E293B]">
          <RoadGuardLogo />
          <button
            className="lg:hidden text-slate-400 hover:text-white"
            onClick={() => setSidebarOpen(false)}
            aria-label="Close navigation"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <nav className="flex-1 overflow-y-auto p-3 space-y-1">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active = section === item.id;
            return (
              <button
                key={item.id}
                onClick={() => {
                  setSection(item.id);
                  setSidebarOpen(false);
                }}
                className={`w-full flex items-center gap-3 px-3 py-2.5 rounded-lg text-[13px] font-medium transition-colors text-left ${
                  active
                    ? 'bg-amber-500/15 text-amber-300 border border-amber-500/35'
                    : 'text-slate-400 hover:text-slate-100 hover:bg-[#17202E] border border-transparent'
                }`}
              >
                <Icon className="w-4 h-4 shrink-0" />
                <span className="truncate">{item.label}</span>
              </button>
            );
          })}
        </nav>

        <div className="p-3 border-t border-[#1E293B] text-[10px] text-slate-500 leading-snug">
          <div className="font-semibold text-slate-400">ROADGUARD AI v2.0</div>
          Intelligent Road Safety &amp; Hazard Intelligence System
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex-1 flex flex-col min-w-0">
        <header className="sticky top-0 z-20 h-16 bg-[#0D131C]/90 backdrop-blur border-b border-[#1E293B] px-4 lg:px-6 flex items-center justify-between gap-3">
          <div className="flex items-center gap-3 min-w-0">
            <button
              className="lg:hidden text-slate-300 hover:text-white"
              onClick={() => setSidebarOpen(true)}
              aria-label="Open navigation"
            >
              <Menu className="w-5 h-5" />
            </button>
            <div className="hidden sm:block text-xs text-slate-400 truncate">
              Intelligent Road Safety and Hazard Intelligence System
            </div>
          </div>

          <div className="flex items-center gap-2.5 shrink-0">
            <span
              className={`px-2.5 py-1 rounded-full text-[11px] font-medium flex items-center gap-1.5 border ${
                online
                  ? 'bg-emerald-500/10 text-emerald-300 border-emerald-500/30'
                  : 'bg-red-500/15 text-red-300 border-red-500/35'
              }`}
            >
              {online ? <Wifi className="w-3.5 h-3.5" /> : <WifiOff className="w-3.5 h-3.5" />}
              {online ? 'Online' : 'Offline'}
              {pendingSync > 0 && (
                <span className="ml-1 px-1.5 py-0.2 rounded bg-amber-500/20 text-amber-300 font-mono">
                  {pendingSync} queued
                </span>
              )}
            </span>

            {user ? (
              <div className="flex items-center gap-2">
                <span className="hidden md:inline-flex items-center gap-1.5 text-xs text-slate-300 bg-[#17202E] border border-[#243044] rounded-lg px-2.5 py-1.5">
                  <Shield className="w-3.5 h-3.5 text-amber-400" />
                  {user.username}
                  <span className="text-[10px] uppercase text-amber-300">({user.role})</span>
                </span>
                <button onClick={handleLogout} className="rg-btn py-1.5 px-2.5 text-xs">
                  <LogOut className="w-3.5 h-3.5" /> Sign Out
                </button>
              </div>
            ) : (
              <button onClick={() => setShowAuth(true)} className="rg-btn py-1.5 px-3 text-xs">
                <LogIn className="w-3.5 h-3.5" /> Sign In
              </button>
            )}
          </div>
        </header>

        <main className="flex-1 p-4 lg:p-6 max-w-[1600px] w-full mx-auto">
          {renderPage()}
        </main>
      </div>

      {showAuth && (
        <AuthModal onClose={() => setShowAuth(false)} onSuccess={(u) => setUser(u)} />
      )}
    </div>
  );
}
