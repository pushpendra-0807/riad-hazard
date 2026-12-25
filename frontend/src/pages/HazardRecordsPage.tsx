import React, { useEffect, useState } from 'react';
import {
  Database,
  LayoutGrid,
  List,
  Search,
  Download,
  Trash2,
  GitMerge,
  X,
} from 'lucide-react';
import { apiFetch, formatCoords, Hazard, severityBadgeClass } from '../lib/api';

export function HazardRecordsPage() {
  const [hazards, setHazards] = useState<Hazard[]>([]);
  const [view, setView] = useState<'table' | 'gallery'>('table');
  const [search, setSearch] = useState('');
  const [severity, setSeverity] = useState('');
  const [className, setClassName] = useState('');
  const [selectedIds, setSelectedIds] = useState<number[]>([]);
  const [detail, setDetail] = useState<Hazard | null>(null);
  const [loading, setLoading] = useState(true);

  async function load() {
    setLoading(true);
    const params = new URLSearchParams();
    if (search.trim()) params.set('search', search.trim());
    if (severity) params.set('severity', severity);
    if (className) params.set('class_name', className);
    try {
      const res = await apiFetch<{ hazards: Hazard[] }>(`/api/v1/hazards?${params.toString()}`);
      setHazards(res.hazards);
    } catch {
      setHazards([]);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    load();
  }, [severity, className]);

  async function deleteRecord(id: number) {
    if (!confirm('Delete this hazard record permanently?')) return;
    await apiFetch(`/api/v1/hazards/${id}`, { method: 'DELETE' });
    setDetail(null);
    load();
  }

  async function mergeSelected() {
    if (selectedIds.length < 2) return;
    const [primary, ...dups] = selectedIds;
    await apiFetch('/api/v1/hazards/merge-duplicates', {
      method: 'POST',
      body: JSON.stringify({ primary_hazard_id: primary, duplicate_hazard_ids: dups }),
    });
    setSelectedIds([]);
    load();
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-white tracking-tight flex items-center gap-2.5">
            <Database className="w-6 h-6 text-amber-400" />
            Hazard Records &amp; Evidence Gallery
          </h1>
          <p className="text-sm text-slate-400">
            Persistent hazard records with original &amp; annotated evidence, filtering, and duplicate merging
          </p>
        </div>
        <div className="flex items-center gap-2">
          {selectedIds.length >= 2 && (
            <button onClick={mergeSelected} className="rg-btn-primary">
              <GitMerge className="w-4 h-4" /> Merge ({selectedIds.length}) Duplicates
            </button>
          )}
          <button
            onClick={() => setView('table')}
            className={`rg-btn ${view === 'table' ? 'border-amber-500 text-amber-300' : ''}`}
          >
            <List className="w-4 h-4" /> Table
          </button>
          <button
            onClick={() => setView('gallery')}
            className={`rg-btn ${view === 'gallery' ? 'border-amber-500 text-amber-300' : ''}`}
          >
            <LayoutGrid className="w-4 h-4" /> Gallery
          </button>
        </div>
      </div>

      {/* Filters */}
      <div className="rg-card p-3.5 flex flex-wrap gap-2.5 items-center">
        <div className="relative flex-1 min-w-[200px]">
          <Search className="w-4 h-4 text-slate-500 absolute left-3 top-2.5" />
          <input
            className="rg-input pl-9"
            placeholder="Search hazard ID, road, notes..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && load()}
          />
        </div>
        <select className="rg-input w-44" value={className} onChange={(e) => setClassName(e.target.value)}>
          <option value="">All Hazard Types</option>
          <option value="pothole">Pothole</option>
          <option value="alligator_crack">Alligator Crack</option>
          <option value="longitudinal_crack">Longitudinal Crack</option>
          <option value="transverse_crack">Transverse Crack</option>
        </select>
        <select className="rg-input w-40" value={severity} onChange={(e) => setSeverity(e.target.value)}>
          <option value="">All Severities</option>
          <option value="Low">Low</option>
          <option value="Moderate">Moderate</option>
          <option value="High">High</option>
          <option value="Critical">Critical</option>
        </select>
        <button onClick={load} className="rg-btn">
          Apply
        </button>
      </div>

      {loading ? (
        <div className="rg-card p-10 text-center text-sm text-slate-400">Loading records...</div>
      ) : hazards.length === 0 ? (
        <div className="rg-card p-10 text-center text-sm text-slate-500">
          No matching hazard records found.
        </div>
      ) : view === 'table' ? (
        <div className="rg-card overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="text-left text-[11px] uppercase tracking-wider text-slate-400 border-b border-[#243044]">
                <th className="p-3 w-8"></th>
                <th className="p-3">Hazard ID</th>
                <th className="p-3">Type</th>
                <th className="p-3">Severity</th>
                <th className="p-3">Confidence</th>
                <th className="p-3">Dimensions</th>
                <th className="p-3">GPS</th>
                <th className="p-3">Captured</th>
                <th className="p-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#1E293B]">
              {hazards.map((h) => (
                <tr key={h.id} className="hover:bg-[#17202E]/70">
                  <td className="p-3">
                    <input
                      type="checkbox"
                      checked={selectedIds.includes(h.id)}
                      onChange={(e) =>
                        setSelectedIds((prev) =>
                          e.target.checked ? [...prev, h.id] : prev.filter((x) => x !== h.id)
                        )
                      }
                      className="accent-amber-500"
                    />
                  </td>
                  <td
                    className="p-3 font-mono text-xs text-amber-300 cursor-pointer hover:underline"
                    onClick={() => setDetail(h)}
                  >
                    {h.hazard_code}
                  </td>
                  <td className="p-3 text-slate-200">{h.display_name}</td>
                  <td className="p-3">
                    <span className={`text-[11px] font-semibold px-2 py-0.5 rounded-full ${severityBadgeClass(h.severity)}`}>
                      {h.severity}
                    </span>
                  </td>
                  <td className="p-3 font-mono text-xs">{Math.round(h.confidence * 100)}%</td>
                  <td className="p-3 text-xs text-slate-300">
                    {h.is_calibrated && h.est_width_cm
                      ? `~${h.est_width_cm}×${h.est_length_cm} cm`
                      : 'Uncalibrated'}
                  </td>
                  <td className="p-3 font-mono text-xs text-slate-400">
                    {formatCoords(h.latitude, h.longitude)}
                  </td>
                  <td className="p-3 text-xs text-slate-400">
                    {h.captured_at.slice(0, 16).replace('T', ' ')}
                  </td>
                  <td className="p-3 text-right">
                    <button
                      onClick={() => setDetail(h)}
                      className="text-xs text-amber-400 hover:underline mr-3"
                    >
                      Inspect
                    </button>
                    <button onClick={() => deleteRecord(h.id)} className="text-slate-500 hover:text-red-400">
                      <Trash2 className="w-4 h-4 inline" />
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4">
          {hazards.map((h) => (
            <div
              key={h.id}
              onClick={() => setDetail(h)}
              className="rg-card overflow-hidden cursor-pointer hover:border-amber-500/60 transition-colors"
            >
              <div className="aspect-video bg-[#0A0E14] flex items-center justify-center">
                {h.annotated_image_url ? (
                  <img
                    src={h.annotated_image_url}
                    alt={h.hazard_code}
                    className="w-full h-full object-cover"
                  />
                ) : (
                  <span className="text-xs text-slate-600">No evidence image</span>
                )}
              </div>
              <div className="p-3 space-y-1.5">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-mono text-xs text-amber-300">{h.hazard_code}</span>
                  <span className={`text-[10px] font-semibold px-2 py-0.5 rounded-full ${severityBadgeClass(h.severity)}`}>
                    {h.severity}
                  </span>
                </div>
                <div className="text-sm font-semibold text-white">{h.display_name}</div>
                <div className="text-[11px] font-mono text-slate-400">
                  {formatCoords(h.latitude, h.longitude)}
                </div>
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Detail Modal */}
      {detail && (
        <div className="fixed inset-0 z-50 bg-black/80 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="rg-card w-full max-w-4xl max-h-[90vh] overflow-y-auto p-5 space-y-4">
            <div className="flex items-center justify-between">
              <div>
                <div className="text-xs font-mono text-amber-400">{detail.hazard_code}</div>
                <h2 className="text-xl font-bold text-white">{detail.display_name}</h2>
              </div>
              <button onClick={() => setDetail(null)} className="text-slate-400 hover:text-white">
                <X className="w-5 h-5" />
              </button>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              <div className="space-y-1.5">
                <div className="text-xs text-slate-400">Annotated Evidence</div>
                <div className="rounded-lg overflow-hidden bg-black border border-[#243044] aspect-video flex items-center justify-center">
                  {detail.annotated_image_url ? (
                    <img src={detail.annotated_image_url} className="w-full h-full object-contain" alt="Annotated" />
                  ) : (
                    <span className="text-xs text-slate-500">Unavailable</span>
                  )}
                </div>
              </div>
              <div className="space-y-1.5">
                <div className="text-xs text-slate-400">Original Frame</div>
                <div className="rounded-lg overflow-hidden bg-black border border-[#243044] aspect-video flex items-center justify-center">
                  {detail.original_image_url ? (
                    <img src={detail.original_image_url} className="w-full h-full object-contain" alt="Original" />
                  ) : (
                    <span className="text-xs text-slate-500">Unavailable</span>
                  )}
                </div>
              </div>
            </div>

            <div className="grid grid-cols-2 md:grid-cols-4 gap-2.5 text-xs">
              <div className="bg-[#17202E] p-2.5 rounded-lg">
                <div className="text-slate-400">Severity</div>
                <div className="font-semibold text-white mt-0.5">{detail.severity}</div>
              </div>
              <div className="bg-[#17202E] p-2.5 rounded-lg">
                <div className="text-slate-400">Confidence</div>
                <div className="font-mono text-white mt-0.5">{Math.round(detail.confidence * 100)}%</div>
              </div>
              <div className="bg-[#17202E] p-2.5 rounded-lg">
                <div className="text-slate-400">Dimensions</div>
                <div className="font-mono text-white mt-0.5">
                  {detail.is_calibrated && detail.est_width_cm
                    ? `~${detail.est_width_cm}×${detail.est_length_cm} cm`
                    : 'Uncalibrated'}
                </div>
              </div>
              <div className="bg-[#17202E] p-2.5 rounded-lg">
                <div className="text-slate-400">GPS Coordinates</div>
                <div className="font-mono text-white mt-0.5">{formatCoords(detail.latitude, detail.longitude)}</div>
              </div>
            </div>

            <div className="flex flex-wrap gap-2 justify-end pt-2 border-t border-[#243044]">
              {detail.annotated_image_url && (
                <a href={detail.annotated_image_url} download className="rg-btn">
                  <Download className="w-4 h-4" /> Download Annotated
                </a>
              )}
              {detail.original_image_url && (
                <a href={detail.original_image_url} download className="rg-btn">
                  <Download className="w-4 h-4" /> Download Original
                </a>
              )}
              <button onClick={() => deleteRecord(detail.id)} className="rg-btn-danger">
                <Trash2 className="w-4 h-4" /> Delete Record
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
