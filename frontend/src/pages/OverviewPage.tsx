import React, { useEffect, useState } from 'react';
import {
  AlertOctagon,
  Camera,
  MapPin,
  Route,
  Activity,
  ShieldAlert,
  FileText,
  RefreshCw,
} from 'lucide-react';
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  Cell,
  PieChart,
  Pie,
} from 'recharts';
import {
  apiFetch,
  Hazard,
  MonitoringSession,
  NavSection,
  severityBadgeClass,
  SEVERITY_COLORS,
  formatCoords,
} from '../lib/api';
import { ModelStatusBanner } from '../components/ModelStatusBanner';

interface OverviewData {
  kpis: {
    total_potholes: number;
    total_hazards: number;
    critical_hazards: number;
    high_hazards: number;
    geotagged_hazards: number;
    total_sessions: number;
    high_risk_routes: number;
    terrain_sessions: number;
    total_distance_km: number;
    vehicle_inspections: number;
  };
  by_class: { class_name: string; display_name: string; count: number }[];
  by_severity: { severity: string; count: number }[];
  recent_hazards: Hazard[];
  recent_sessions: MonitoringSession[];
  model: {
    status: string;
    status_message: string;
    backend: string;
    device: string;
    model_file: string | null;
  };
}

export function OverviewPage({ onNavigate }: { onNavigate: (s: NavSection) => void }) {
  const [data, setData] = useState<OverviewData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  async function load() {
    setLoading(true);
    setError('');
    try {
      const res = await apiFetch<OverviewData>('/api/v1/overview');
      setData(res);
    } catch (e: any) {
      setError(e.message || 'Failed to load dashboard overview.');
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    load();
  }, []);

  if (loading && !data) {
    return (
      <div className="rg-card p-10 text-center text-slate-400">
        Loading ROADGUARD AI intelligence overview...
      </div>
    );
  }

  if (error) {
    return (
      <div className="rg-card p-6 border-red-500/40 text-red-300 text-sm">
        {error}
      </div>
    );
  }

  if (!data) return null;
  const { kpis } = data;

  const kpiCards = [
    { label: 'Total Potholes', value: kpis.total_potholes, icon: AlertOctagon, color: 'text-red-400' },
    { label: 'Total Road Hazards', value: kpis.total_hazards, icon: ShieldAlert, color: 'text-amber-400' },
    { label: 'Critical Hazards', value: kpis.critical_hazards, icon: Activity, color: 'text-rose-400' },
    { label: 'High-Risk Routes', value: kpis.high_risk_routes, icon: Route, color: 'text-orange-400' },
    { label: 'Monitoring Sessions', value: kpis.total_sessions, icon: Camera, color: 'text-sky-400' },
    { label: 'Distance Monitored', value: `${kpis.total_distance_km.toFixed(2)} km`, icon: MapPin, color: 'text-emerald-400' },
  ];

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-white tracking-tight">Overview Dashboard</h1>
          <p className="text-sm text-slate-400">
            Real-time road hazard metrics, monitoring activity, and database intelligence
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button onClick={load} className="rg-btn">
            <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} />
            Refresh
          </button>
          <button onClick={() => onNavigate('live')} className="rg-btn-primary">
            <Camera className="w-4 h-4" />
            Start Live Detection
          </button>
        </div>
      </div>

      <ModelStatusBanner status={data.model.status} message={data.model.status_message} />

      <div className="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-6 gap-3.5">
        {kpiCards.map((c) => {
          const Icon = c.icon;
          return (
            <div key={c.label} className="rg-card p-4">
              <div className="flex items-center justify-between mb-2">
                <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                  {c.label}
                </span>
                <Icon className={`w-4 h-4 ${c.color}`} />
              </div>
              <div className="text-2xl font-bold text-white font-mono">{c.value}</div>
            </div>
          );
        })}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="rg-card p-5">
          <h2 className="text-sm font-semibold text-white mb-4">Hazards by Severity</h2>
          {kpis.total_hazards === 0 ? (
            <div className="h-56 flex items-center justify-center text-sm text-slate-500">
              No hazards recorded yet. Run Live Detection, Image Analysis, or Video Analysis.
            </div>
          ) : (
            <div className="h-56">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={data.by_severity}>
                  <XAxis dataKey="severity" stroke="#94a3b8" fontSize={12} />
                  <YAxis stroke="#94a3b8" fontSize={12} allowDecimals={false} />
                  <Tooltip
                    contentStyle={{ background: '#111822', border: '1px solid #243044', borderRadius: 8 }}
                  />
                  <Bar dataKey="count" radius={[6, 6, 0, 0]}>
                    {data.by_severity.map((entry) => (
                      <Cell key={entry.severity} fill={SEVERITY_COLORS[entry.severity] || '#F59E0B'} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>

        <div className="rg-card p-5">
          <h2 className="text-sm font-semibold text-white mb-4">Detections by Hazard Class</h2>
          {data.by_class.length === 0 ? (
            <div className="h-56 flex items-center justify-center text-sm text-slate-500">
              No class distribution data available yet.
            </div>
          ) : (
            <div className="h-56 flex items-center">
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie
                    data={data.by_class}
                    dataKey="count"
                    nameKey="display_name"
                    cx="50%"
                    cy="50%"
                    innerRadius={52}
                    outerRadius={82}
                    paddingAngle={3}
                  >
                    {data.by_class.map((entry, idx) => (
                      <Cell
                        key={entry.class_name}
                        fill={['#EF4444', '#F59E0B', '#38BDF8', '#10B981', '#A855F7'][idx % 5]}
                      />
                    ))}
                  </Pie>
                  <Tooltip
                    contentStyle={{ background: '#111822', border: '1px solid #243044', borderRadius: 8 }}
                  />
                </PieChart>
              </ResponsiveContainer>
              <div className="space-y-1.5 pr-4 shrink-0 text-xs">
                {data.by_class.map((c, idx) => (
                  <div key={c.class_name} className="flex items-center gap-2">
                    <span
                      className="w-2.5 h-2.5 rounded-sm"
                      style={{
                        background: ['#EF4444', '#F59E0B', '#38BDF8', '#10B981', '#A855F7'][idx % 5],
                      }}
                    />
                    <span className="text-slate-300">{c.display_name}</span>
                    <span className="font-mono text-white font-semibold ml-auto pl-2">{c.count}</span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-3 gap-4">
        <div className="rg-card p-5 xl:col-span-2 overflow-hidden">
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-sm font-semibold text-white">Recent Detections</h2>
            <button onClick={() => onNavigate('hazards')} className="text-xs text-amber-400 hover:underline">
              View all records →
            </button>
          </div>
          {data.recent_hazards.length === 0 ? (
            <div className="py-8 text-center text-sm text-slate-500">
              No detections saved in the database yet.
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="text-left text-[11px] uppercase tracking-wider text-slate-400 border-b border-[#243044]">
                    <th className="py-2 pr-3">ID</th>
                    <th className="py-2 pr-3">Hazard</th>
                    <th className="py-2 pr-3">Severity</th>
                    <th className="py-2 pr-3">Conf</th>
                    <th className="py-2 pr-3">GPS</th>
                    <th className="py-2">Captured</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#1E293B]">
                  {data.recent_hazards.map((h) => (
                    <tr key={h.id} className="hover:bg-[#17202E]/60">
                      <td className="py-2.5 pr-3 font-mono text-xs text-amber-300">{h.hazard_code}</td>
                      <td className="py-2.5 pr-3 text-slate-200">{h.display_name}</td>
                      <td className="py-2.5 pr-3">
                        <span className={`text-[11px] font-semibold px-2 py-0.5 rounded-full ${severityBadgeClass(h.severity)}`}>
                          {h.severity}
                        </span>
                      </td>
                      <td className="py-2.5 pr-3 font-mono text-xs">{Math.round(h.confidence * 100)}%</td>
                      <td className="py-2.5 pr-3 font-mono text-xs text-slate-400">
                        {formatCoords(h.latitude, h.longitude)}
                      </td>
                      <td className="py-2.5 text-xs text-slate-400">
                        {h.captured_at.slice(0, 16).replace('T', ' ')}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>

        <div className="rg-card p-5">
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-sm font-semibold text-white">Recent Sessions</h2>
            <button onClick={() => onNavigate('reports')} className="text-xs text-amber-400 hover:underline flex items-center gap-1">
              <FileText className="w-3.5 h-3.5" /> Reports
            </button>
          </div>
          {data.recent_sessions.length === 0 ? (
            <div className="py-8 text-center text-sm text-slate-500">
              No monitoring sessions created yet.
            </div>
          ) : (
            <div className="space-y-2.5">
              {data.recent_sessions.map((s) => (
                <div
                  key={s.id}
                  className="p-3 rounded-lg bg-[#17202E] border border-[#243044] hover:border-amber-500/40 transition-colors"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-medium text-sm text-white truncate">{s.name}</span>
                    <span className="text-[10px] font-mono uppercase px-1.5 py-0.5 rounded bg-slate-800 text-amber-300">
                      {s.mode}
                    </span>
                  </div>
                  <div className="text-xs text-slate-400 mt-1 flex items-center justify-between font-mono">
                    <span>{s.session_code}</span>
                    <span>{s.unique_hazards} hazards · {s.distance_km.toFixed(2)} km</span>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
