import React, { useEffect, useRef, useState } from 'react';
import L from 'leaflet';
import { Route, MapPin } from 'lucide-react';
import {
  apiFetch,
  Hazard,
  MonitoringSession,
  RoutePoint,
  SEVERITY_COLORS,
} from '../lib/api';

export function RouteMonitoringPage() {
  const mapEl = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<L.Map | null>(null);
  const layerRef = useRef<L.LayerGroup | null>(null);

  const [sessions, setSessions] = useState<MonitoringSession[]>([]);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [activeData, setActiveData] = useState<{
    session: MonitoringSession;
    hazards: Hazard[];
    route_points: RoutePoint[];
  } | null>(null);

  useEffect(() => {
    apiFetch<{ sessions: MonitoringSession[] }>('/api/v1/sessions')
      .then((r) => {
        setSessions(r.sessions);
        if (r.sessions.length) setSelectedId(r.sessions[0].id);
      })
      .catch(() => {});
  }, []);

  useEffect(() => {
    if (!mapEl.current || mapRef.current) return;
    const map = L.map(mapEl.current).setView([23.1645, 92.9376], 6); // NE India / Mizoram friendly default
    L.tileLayer('https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png', {
      attribution: '&copy; OpenStreetMap &copy; CARTO',
      maxZoom: 19,
    }).addTo(map);
    layerRef.current = L.layerGroup().addTo(map);
    mapRef.current = map;
    return () => {
      map.remove();
      mapRef.current = null;
    };
  }, []);

  useEffect(() => {
    if (!selectedId) return;
    apiFetch<{ session: MonitoringSession; hazards: Hazard[]; route_points: RoutePoint[] }>(
      `/api/v1/sessions/${selectedId}`
    )
      .then((d) => {
        setActiveData(d);
        renderOnMap(d.route_points, d.hazards);
      })
      .catch(() => {});
  }, [selectedId]);

  function renderOnMap(points: RoutePoint[], hazards: Hazard[]) {
    const map = mapRef.current;
    const group = layerRef.current;
    if (!map || !group) return;
    group.clearLayers();

    const coords: [number, number][] = points.map((p) => [p.latitude, p.longitude]);
    if (coords.length >= 2) {
      L.polyline(coords, { color: '#F59E0B', weight: 4, opacity: 0.9 }).addTo(group);
    }

    const bounds: [number, number][] = [...coords];
    for (const h of hazards) {
      if (h.latitude === null || h.longitude === null) continue;
      bounds.push([h.latitude, h.longitude]);
      L.circleMarker([h.latitude, h.longitude], {
        radius: 7,
        color: '#0A0E14',
        weight: 2,
        fillColor: SEVERITY_COLORS[h.severity] || '#F59E0B',
        fillOpacity: 0.95,
      })
        .bindPopup(
          `<div style="font-size:12px"><b>${h.hazard_code}</b><br/>${h.display_name} (${h.severity})<br/>Conf: ${Math.round(
            h.confidence * 100
          )}%</div>`
        )
        .addTo(group);
    }
    if (bounds.length > 0) {
      map.fitBounds(bounds, { padding: [36, 36], maxZoom: 16 });
    }
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-white tracking-tight flex items-center gap-2.5">
            <Route className="w-6 h-6 text-amber-400" />
            Route Monitoring
          </h1>
          <p className="text-sm text-slate-400">
            GPS route polylines and geolocated hazard distribution per monitoring session
          </p>
        </div>

        <select
          className="rg-input w-72"
          value={selectedId ?? ''}
          onChange={(e) => setSelectedId(Number(e.target.value) || null)}
        >
          {sessions.length === 0 ? (
            <option value="">No monitoring sessions recorded</option>
          ) : (
            sessions.map((s) => (
              <option key={s.id} value={s.id}>
                {s.session_code} — {s.name}
              </option>
            ))
          )}
        </select>
      </div>

      {activeData && (
        <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
          <div className="rg-card p-3.5">
            <div className="text-[11px] uppercase text-slate-400">Distance Monitored</div>
            <div className="text-xl font-bold font-mono text-white">
              {activeData.session.distance_km.toFixed(2)} km
            </div>
          </div>
          <div className="rg-card p-3.5">
            <div className="text-[11px] uppercase text-slate-400">GPS Track Points</div>
            <div className="text-xl font-bold font-mono text-sky-400">
              {activeData.route_points.length}
            </div>
          </div>
          <div className="rg-card p-3.5">
            <div className="text-[11px] uppercase text-slate-400">Unique Hazards</div>
            <div className="text-xl font-bold font-mono text-amber-400">
              {activeData.session.unique_hazards}
            </div>
          </div>
          <div className="rg-card p-3.5">
            <div className="text-[11px] uppercase text-slate-400">Critical Hazards</div>
            <div className="text-xl font-bold font-mono text-red-400">
              {activeData.session.critical_count}
            </div>
          </div>
        </div>
      )}

      <div className="rg-card overflow-hidden relative">
        <div ref={mapEl} className="w-full h-[500px]" />
        {(!activeData || activeData.route_points.length === 0) && (
          <div className="absolute bottom-4 left-4 z-[400] bg-[#111822]/90 border border-[#243044] rounded-lg px-3.5 py-2 text-xs text-slate-300 flex items-center gap-2">
            <MapPin className="w-4 h-4 text-amber-400" />
            No GPS route points saved for this session yet. Real coordinates appear automatically during live monitoring with GPS permission.
          </div>
        )}
      </div>
    </div>
  );
}
