import React, { useEffect, useState } from 'react';
import { Mountain, AlertTriangle, ShieldAlert, CheckCircle2, XCircle } from 'lucide-react';
import { apiFetch, MonitoringSession, TerrainSummary } from '../lib/api';

export function TerrainIntelligencePage() {
  const [sessions, setSessions] = useState<MonitoringSession[]>([]);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [summary, setSummary] = useState<TerrainSummary | null>(null);
  const [taxonomy, setTaxonomy] = useState<any[]>([]);

  useEffect(() => {
    apiFetch<{ sessions: MonitoringSession[] }>('/api/v1/sessions')
      .then((r) => {
        setSessions(r.sessions);
        if (r.sessions.length) setSelectedId(r.sessions[0].id);
      })
      .catch(() => {});
    apiFetch<{ taxonomy: any[] }>('/api/v1/model/info')
      .then((r) => setTaxonomy(r.taxonomy || []))
      .catch(() => {});
  }, []);

  useEffect(() => {
    if (!selectedId) return;
    apiFetch<{ terrain: TerrainSummary }>(`/api/v1/sessions/${selectedId}/terrain-summary`)
      .then((r) => setSummary(r.terrain))
      .catch(() => setSummary(null));
  }, [selectedId]);

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-white tracking-tight flex items-center gap-2.5">
            <Mountain className="w-6 h-6 text-amber-400" />
            Road Terrain Intelligence
          </h1>
          <p className="text-sm text-slate-400">
            Mountain Road &amp; Remote Terrain assessment (Mizoram, hill routes, narrow passes, and difficult corridors)
          </p>
        </div>

        <select
          className="rg-input w-72"
          value={selectedId ?? ''}
          onChange={(e) => setSelectedId(Number(e.target.value) || null)}
        >
          {sessions.length === 0 ? (
            <option value="">No monitoring sessions yet</option>
          ) : (
            sessions.map((s) => (
              <option key={s.id} value={s.id}>
                {s.session_code} — {s.name} ({s.mode})
              </option>
            ))
          )}
        </select>
      </div>

      <div className="rounded-xl border border-amber-500/35 bg-amber-500/10 p-4 flex items-start gap-3 text-xs text-amber-100 leading-relaxed">
        <AlertTriangle className="w-5 h-5 text-amber-400 shrink-0 mt-0.5" />
        <div>
          <div className="font-semibold text-amber-300 mb-0.5">
            Technical Scope &amp; Sensor Requirements (Remote / Mountain Mode)
          </div>
          Camera-only YOLO11 trained on RDD2022 India detects potholes and 3 crack types only. It{' '}
          <strong>cannot reliably detect</strong> steep gradients, sharp blind bends, landslide debris,
          fallen rocks, weak shoulders, or load-bearing limits without additional annotated datasets and
          IMU/GPS/DEM mapping inputs. Absence of detections never proves a mountain road is safe.
        </div>
      </div>

      {summary ? (
        <>
          <div className="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-6 gap-3">
            {[
              { k: 'Condition Score', v: `${summary.road_condition_score.toFixed(1)}/100` },
              { k: 'Route Risk', v: summary.route_risk_classification },
              { k: 'Hazard Density', v: summary.hazard_density_per_km !== null ? `${summary.hazard_density_per_km}/km` : 'No GPS dist.' },
              { k: 'Potholes', v: summary.pothole_count },
              { k: 'Obstructions', v: summary.obstruction_count },
              { k: 'Visibility Heuristic', v: summary.avg_visibility_score !== null ? `${summary.avg_visibility_score}/100` : 'N/A' },
            ].map((card) => (
              <div key={card.k} className="rg-card p-3.5">
                <div className="text-[11px] uppercase tracking-wider text-slate-400">{card.k}</div>
                <div className="text-lg font-bold font-mono text-white mt-1 truncate">{card.v}</div>
              </div>
            ))}
          </div>

          {summary.warnings.length > 0 && (
            <div className="rg-card p-4 space-y-2">
              <div className="text-sm font-semibold text-white flex items-center gap-2">
                <ShieldAlert className="w-4 h-4 text-orange-400" />
                Route Condition Warnings
              </div>
              {summary.warnings.map((w, i) => (
                <div key={i} className="text-xs text-slate-300 bg-[#17202E] border-l-2 border-amber-500 px-3 py-2 rounded-r-lg">
                  {w}
                </div>
              ))}
            </div>
          )}
        </>
      ) : (
        <div className="rg-card p-8 text-center text-sm text-slate-400">
          Start a monitoring session in <strong>Live Detection</strong> (select Mountain or Remote Terrain Mode)
          to view its computed road condition score and hazard density here.
        </div>
      )}

      <div className="rg-card p-5">
        <h2 className="text-sm font-semibold text-white mb-3">
          Terrain Hazard Taxonomy &amp; Current Model Support Matrix
        </h2>
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-2.5">
          {taxonomy.map((t) => (
            <div
              key={t.code}
              className="p-3 rounded-lg bg-[#17202E] border border-[#243044] flex items-start gap-2.5"
            >
              {t.supported ? (
                <CheckCircle2 className="w-4 h-4 text-emerald-400 shrink-0 mt-0.5" />
              ) : (
                <XCircle className="w-4 h-4 text-slate-500 shrink-0 mt-0.5" />
              )}
              <div className="min-w-0">
                <div className="text-xs font-semibold text-white flex items-center gap-1.5">
                  <span className="font-mono text-[10px] text-amber-300">{t.code}</span>
                  {t.display_name}
                </div>
                <div className="text-[11px] text-slate-400 mt-0.5">{t.source}</div>
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
