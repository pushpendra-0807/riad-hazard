import React, { useEffect, useRef, useState } from 'react';
import L from 'leaflet';
import { Map as MapIcon, X } from 'lucide-react';
import {
  apiFetch,
  formatCoords,
  Hazard,
  SEVERITY_COLORS,
  severityBadgeClass,
} from '../lib/api';

export function InteractiveMapPage() {
  const mapEl = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<L.Map | null>(null);
  const markersRef = useRef<L.LayerGroup | null>(null);

  const [hazards, setHazards] = useState<Hazard[]>([]);
  const [severity, setSeverity] = useState('');
  const [className, setClassName] = useState('');
  const [selected, setSelected] = useState<Hazard | null>(null);

  useEffect(() => {
    if (!mapEl.current || mapRef.current) return;
    const map = L.map(mapEl.current).setView([20.5937, 78.9629], 5);
    L.tileLayer('https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png', {
      attribution: '&copy; OpenStreetMap &copy; CARTO',
      maxZoom: 19,
    }).addTo(map);
    markersRef.current = L.layerGroup().addTo(map);
    mapRef.current = map;
    return () => {
      map.remove();
      mapRef.current = null;
    };
  }, []);

  useEffect(() => {
    const params = new URLSearchParams({ has_gps: 'true' });
    if (severity) params.set('severity', severity);
    if (className) params.set('class_name', className);

    apiFetch<{ hazards: Hazard[] }>(`/api/v1/hazards?${params.toString()}`)
      .then((res) => {
        setHazards(res.hazards);
        plotMarkers(res.hazards);
      })
      .catch(() => {});
  }, [severity, className]);

  function plotMarkers(items: Hazard[]) {
    const map = mapRef.current;
    const group = markersRef.current;
    if (!map || !group) return;
    group.clearLayers();
    const bounds: [number, number][] = [];

    for (const h of items) {
      if (h.latitude === null || h.longitude === null) continue;
      bounds.push([h.latitude, h.longitude]);
      const marker = L.circleMarker([h.latitude, h.longitude], {
        radius: 8,
        color: '#0A0E14',
        weight: 2,
        fillColor: SEVERITY_COLORS[h.severity] || '#F59E0B',
        fillOpacity: 0.95,
      });
      marker.on('click', () => setSelected(h));
      marker.addTo(group);
    }
    if (bounds.length > 0) {
      map.fitBounds(bounds, { padding: [40, 40], maxZoom: 15 });
    }
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-white tracking-tight flex items-center gap-2.5">
            <MapIcon className="w-6 h-6 text-amber-400" />
            Interactive Hazard Map
          </h1>
          <p className="text-sm text-slate-400">
            Geotagged road hazards colored by severity (Green Low · Yellow Moderate · Orange High · Red Critical)
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          <select className="rg-input w-44" value={className} onChange={(e) => setClassName(e.target.value)}>
            <option value="">All Types</option>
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
        </div>
      </div>

      <div className="rg-card overflow-hidden relative">
        <div ref={mapEl} className="w-full h-[560px]" />

        <div className="absolute top-3 right-3 z-[400] bg-[#111822]/90 border border-[#243044] rounded-lg px-3 py-2 flex items-center gap-3 text-[11px]">
          {Object.entries(SEVERITY_COLORS).map(([k, col]) => (
            <span key={k} className="flex items-center gap-1.5 text-slate-200">
              <span className="w-2.5 h-2.5 rounded-full" style={{ background: col }} />
              {k}
            </span>
          ))}
        </div>

        {hazards.length === 0 && (
          <div className="absolute bottom-4 left-4 z-[400] bg-[#111822]/90 border border-[#243044] rounded-lg px-3.5 py-2 text-xs text-slate-300">
            No geotagged hazards in the database yet. Coordinates are never fabricated — enable GPS during Live Detection to populate this map.
          </div>
        )}

        {selected && (
          <div className="absolute top-14 right-3 z-[500] w-80 rg-card p-4 shadow-2xl space-y-2.5">
            <div className="flex items-start justify-between">
              <div>
                <div className="font-mono text-xs text-amber-400">{selected.hazard_code}</div>
                <div className="text-base font-bold text-white">{selected.display_name}</div>
              </div>
              <button onClick={() => setSelected(null)} className="text-slate-400 hover:text-white">
                <X className="w-4 h-4" />
              </button>
            </div>
            {selected.annotated_image_url && (
              <img
                src={selected.annotated_image_url}
                alt={selected.hazard_code}
                className="w-full h-36 object-cover rounded-lg bg-black border border-[#243044]"
              />
            )}
            <div className="flex items-center justify-between text-xs">
              <span className={`px-2 py-0.5 rounded-full font-semibold ${severityBadgeClass(selected.severity)}`}>
                {selected.severity}
              </span>
              <span className="font-mono text-slate-300">
                {Math.round(selected.confidence * 100)}% conf
              </span>
            </div>
            <div className="text-xs font-mono text-slate-400">
              {formatCoords(selected.latitude, selected.longitude)}
            </div>
            <div className="text-[11px] text-slate-400">
              {selected.is_calibrated && selected.est_width_cm
                ? `Est. ~${selected.est_width_cm}×${selected.est_length_cm} cm`
                : 'Physical dimensions uncalibrated'}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
