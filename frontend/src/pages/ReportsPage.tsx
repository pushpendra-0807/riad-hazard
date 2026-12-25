import React, { useEffect, useState } from 'react';
import { FileText, Download, Table } from 'lucide-react';
import { apiFetch, MonitoringSession } from '../lib/api';

export function ReportsPage() {
  const [sessions, setSessions] = useState<MonitoringSession[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    apiFetch<{ sessions: MonitoringSession[] }>('/api/v1/sessions')
      .then((r) => setSessions(r.sessions))
      .catch(() => {})
      .finally(() => setLoading(false));
  }, []);

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-white tracking-tight flex items-center gap-2.5">
            <FileText className="w-6 h-6 text-amber-400" />
            Reports &amp; Exports
          </h1>
          <p className="text-sm text-slate-400">
            Generate downloadable PDF and CSV intelligence reports directly from saved database records
          </p>
        </div>

        <a href="/api/v1/reports/hazards/csv" className="rg-btn-primary">
          <Table className="w-4 h-4" />
          Export All Hazards (CSV)
        </a>
      </div>

      <div className="rg-card overflow-x-auto">
        {loading ? (
          <div className="p-10 text-center text-sm text-slate-400">Loading monitoring sessions...</div>
        ) : sessions.length === 0 ? (
          <div className="p-10 text-center text-sm text-slate-500">
            No monitoring sessions recorded yet. Start a session in <strong>Live Detection</strong> to generate session PDF reports.
          </div>
        ) : (
          <table className="w-full text-sm">
            <thead>
              <tr className="text-left text-[11px] uppercase tracking-wider text-slate-400 border-b border-[#243044]">
                <th className="p-3.5">Session ID</th>
                <th className="p-3.5">Name</th>
                <th className="p-3.5">Mode</th>
                <th className="p-3.5">Hazards</th>
                <th className="p-3.5">Distance</th>
                <th className="p-3.5">Started</th>
                <th className="p-3.5 text-right">Downloads</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#1E293B]">
              {sessions.map((s) => (
                <tr key={s.id} className="hover:bg-[#17202E]/60">
                  <td className="p-3.5 font-mono text-xs text-amber-300">{s.session_code}</td>
                  <td className="p-3.5 text-white font-medium">{s.name}</td>
                  <td className="p-3.5 uppercase text-[11px] font-mono text-slate-300">{s.mode}</td>
                  <td className="p-3.5 font-mono text-xs">
                    {s.unique_hazards} ({s.pothole_count} potholes)
                  </td>
                  <td className="p-3.5 font-mono text-xs">{s.distance_km.toFixed(2)} km</td>
                  <td className="p-3.5 text-xs text-slate-400">
                    {s.started_at.slice(0, 16).replace('T', ' ')}
                  </td>
                  <td className="p-3.5 text-right whitespace-nowrap">
                    <a
                      href={`/api/v1/reports/session/${s.id}/pdf`}
                      className="rg-btn text-xs py-1.5 px-2.5 mr-2"
                    >
                      <Download className="w-3.5 h-3.5" /> PDF
                    </a>
                    <a
                      href={`/api/v1/reports/session/${s.id}/csv`}
                      className="rg-btn text-xs py-1.5 px-2.5"
                    >
                      <Download className="w-3.5 h-3.5" /> CSV
                    </a>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}
