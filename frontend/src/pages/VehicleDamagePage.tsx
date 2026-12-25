import React, { useEffect, useState } from 'react';
import { Car, AlertTriangle, Calculator, CheckCircle2 } from 'lucide-react';
import { apiFetch, VehicleProfile, VehicleRiskResult } from '../lib/api';

const ALL_COMPONENTS = [
  'Tyres',
  'Wheels and rims',
  'Suspension',
  'Shock absorbers',
  'Underbody',
  'Steering alignment',
];

export function VehicleDamagePage() {
  const [profiles, setProfiles] = useState<VehicleProfile[]>([]);
  const [vehicleCategory, setVehicleCategory] = useState('suv');
  const [className, setClassName] = useState('pothole');
  const [severity, setSeverity] = useState('High');
  const [speedKmh, setSpeedKmh] = useState<string>('45');
  const [widthCm, setWidthCm] = useState<string>('');
  const [lengthCm, setLengthCm] = useState<string>('');
  const [depthCm, setDepthCm] = useState<string>('');
  const [result, setResult] = useState<VehicleRiskResult | null>(null);

  // Real-world inspection feedback state
  const [actualDamage, setActualDamage] = useState(false);
  const [selectedComponents, setSelectedComponents] = useState<string[]>([]);
  const [repairCost, setRepairCost] = useState('');
  const [inspNote, setInspNote] = useState('');
  const [inspMsg, setInspMsg] = useState('');

  useEffect(() => {
    apiFetch<{ profiles: VehicleProfile[] }>('/api/v1/vehicle-profiles')
      .then((r) => setProfiles(r.profiles))
      .catch(() => {});
  }, []);

  async function calculate() {
    const res = await apiFetch<VehicleRiskResult>('/api/v1/vehicle-risk', {
      method: 'POST',
      body: JSON.stringify({
        vehicle_category: vehicleCategory,
        class_name: className,
        severity,
        speed_kmh: speedKmh ? Number(speedKmh) : null,
        est_width_cm: widthCm ? Number(widthCm) : null,
        est_length_cm: lengthCm ? Number(lengthCm) : null,
        est_depth_cm: depthCm ? Number(depthCm) : null,
      }),
    });
    setResult(res);
  }

  useEffect(() => {
    calculate().catch(() => {});
  }, [vehicleCategory, className, severity, speedKmh, widthCm, lengthCm, depthCm]);

  async function submitInspection(e: React.FormEvent) {
    e.preventDefault();
    setInspMsg('');
    try {
      await apiFetch('/api/v1/hazards/inspections', {
        method: 'POST',
        body: JSON.stringify({
          vehicle_category: vehicleCategory,
          speed_kmh: speedKmh ? Number(speedKmh) : null,
          actual_damage: actualDamage,
          affected_components: selectedComponents,
          repair_cost_inr: repairCost ? Number(repairCost) : null,
          notes: inspNote,
        }),
      });
      setInspMsg('Inspection feedback saved to database for future model calibration.');
      setInspNote('');
      setRepairCost('');
    } catch (err: any) {
      setInspMsg(err.message || 'Failed to save inspection log.');
    }
  }

  const riskColor =
    result?.risk_classification === 'Critical Risk'
      ? 'text-red-400'
      : result?.risk_classification === 'High Risk'
      ? 'text-orange-400'
      : result?.risk_classification === 'Moderate Risk'
      ? 'text-yellow-300'
      : 'text-emerald-400';

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-bold text-white tracking-tight flex items-center gap-2.5">
          <Car className="w-6 h-6 text-amber-400" />
          Vehicle Damage Risk Analyzer
        </h1>
        <p className="text-sm text-slate-400">
          Transparent experimental rule-based estimator across 9 vehicle profiles
        </p>
      </div>

      <div className="rounded-xl border border-amber-500/35 bg-amber-500/10 p-3.5 flex items-start gap-2.5 text-xs text-amber-100">
        <AlertTriangle className="w-4 h-4 text-amber-400 shrink-0 mt-0.5" />
        <span>
          <strong>Experimental Risk Score (Not a Probability):</strong> No validated real-world vehicle-damage dataset is bundled in this project. Scores (0–100) are calculated from transparent rule-based factors and should be calibrated using logged vehicle inspection records below.
        </span>
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-3 gap-4">
        <div className="rg-card p-5 space-y-3.5">
          <h2 className="text-sm font-semibold text-white flex items-center gap-2">
            <Calculator className="w-4 h-4 text-amber-400" /> Input Parameters
          </h2>

          <div>
            <label className="rg-label">Vehicle Category</label>
            <select
              className="rg-input"
              value={vehicleCategory}
              onChange={(e) => setVehicleCategory(e.target.value)}
            >
              {profiles.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.label} (clearance {p.ground_clearance_mm} mm)
                </option>
              ))}
            </select>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="rg-label">Hazard Type</label>
              <select className="rg-input" value={className} onChange={(e) => setClassName(e.target.value)}>
                <option value="pothole">Pothole</option>
                <option value="alligator_crack">Alligator Crack</option>
                <option value="longitudinal_crack">Longitudinal Crack</option>
                <option value="transverse_crack">Transverse Crack</option>
                <option value="fallen_rocks">Fallen Rocks</option>
                <option value="landslide_debris">Landslide Debris</option>
                <option value="road_edge_deterioration">Road-Edge Damage</option>
              </select>
            </div>
            <div>
              <label className="rg-label">Severity</label>
              <select className="rg-input" value={severity} onChange={(e) => setSeverity(e.target.value)}>
                <option value="Low">Low</option>
                <option value="Moderate">Moderate</option>
                <option value="High">High</option>
                <option value="Critical">Critical</option>
              </select>
            </div>
          </div>

          <div>
            <label className="rg-label">Vehicle Speed (km/h, optional)</label>
            <input
              type="number"
              className="rg-input"
              value={speedKmh}
              onChange={(e) => setSpeedKmh(e.target.value)}
              placeholder="e.g. 45"
              min={0}
              max={200}
            />
          </div>

          <div className="grid grid-cols-3 gap-2">
            <div>
              <label className="rg-label">Width (cm)</label>
              <input
                type="number"
                className="rg-input"
                value={widthCm}
                onChange={(e) => setWidthCm(e.target.value)}
                placeholder="opt."
              />
            </div>
            <div>
              <label className="rg-label">Length (cm)</label>
              <input
                type="number"
                className="rg-input"
                value={lengthCm}
                onChange={(e) => setLengthCm(e.target.value)}
                placeholder="opt."
              />
            </div>
            <div>
              <label className="rg-label">Depth (cm)</label>
              <input
                type="number"
                className="rg-input"
                value={depthCm}
                onChange={(e) => setDepthCm(e.target.value)}
                placeholder="opt."
              />
            </div>
          </div>
        </div>

        <div className="rg-card p-5 space-y-4">
          {result && (
            <>
              <div className="flex items-center justify-between">
                <div>
                  <div className="text-xs uppercase tracking-wider text-slate-400">
                    Experimental Risk Score
                  </div>
                  <div className={`text-4xl font-extrabold font-mono mt-1 ${riskColor}`}>
                    {result.risk_score}
                    <span className="text-lg text-slate-500 font-normal"> / 100</span>
                  </div>
                </div>
                <span className={`px-3 py-1.5 rounded-full text-xs font-bold bg-[#17202E] border border-[#243044] ${riskColor}`}>
                  {result.risk_classification}
                </span>
              </div>

              <div className="h-2.5 rounded-full bg-[#0A0E14] overflow-hidden">
                <div
                  className="h-full rounded-full transition-all duration-300"
                  style={{
                    width: `${Math.min(100, result.risk_score)}%`,
                    background:
                      result.risk_score >= 75
                        ? '#EF4444'
                        : result.risk_score >= 55
                        ? '#F97316'
                        : result.risk_score >= 32
                        ? '#EAB308'
                        : '#10B981',
                  }}
                />
              </div>

              <div>
                <div className="text-xs font-semibold uppercase tracking-wider text-slate-400 mb-2">
                  Potentially Affected Components
                </div>
                <div className="space-y-1.5">
                  {result.affected_components.map((c) => (
                    <div key={c.name} className="p-2.5 rounded-lg bg-[#17202E] text-xs">
                      <div className="flex justify-between font-semibold text-white">
                        <span>{c.name}</span>
                        <span className={c.impact === 'High' ? 'text-red-300' : 'text-amber-300'}>
                          {c.impact}
                        </span>
                      </div>
                      <div className="text-slate-400 mt-0.5">{c.reason}</div>
                    </div>
                  ))}
                </div>
              </div>

              <div>
                <div className="text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1.5">
                  Calculation Breakdown
                </div>
                <ul className="space-y-1 text-xs text-slate-300 list-disc list-inside">
                  {result.explanation.map((line, i) => (
                    <li key={i}>{line}</li>
                  ))}
                </ul>
              </div>
            </>
          )}
        </div>

        <form onSubmit={submitInspection} className="rg-card p-5 space-y-3.5">
          <h2 className="text-sm font-semibold text-white">Log Real-World Inspection Feedback</h2>
          <p className="text-xs text-slate-400">
            Save verified inspection outcomes so future ML damage prediction models can be trained on real data.
          </p>

          <label className="flex items-center gap-2 text-xs text-slate-200 cursor-pointer">
            <input
              type="checkbox"
              checked={actualDamage}
              onChange={(e) => setActualDamage(e.target.checked)}
              className="accent-amber-500"
            />
            Actual vehicle damage occurred
          </label>

          <div>
            <div className="rg-label">Damaged Components</div>
            <div className="flex flex-wrap gap-1.5">
              {ALL_COMPONENTS.map((comp) => {
                const active = selectedComponents.includes(comp);
                return (
                  <button
                    type="button"
                    key={comp}
                    onClick={() =>
                      setSelectedComponents((prev) =>
                        active ? prev.filter((x) => x !== comp) : [...prev, comp]
                      )
                    }
                    className={`px-2.5 py-1 rounded-md text-[11px] border ${
                      active
                        ? 'bg-amber-500/20 border-amber-500 text-amber-200'
                        : 'bg-[#17202E] border-[#243044] text-slate-400'
                    }`}
                  >
                    {comp}
                  </button>
                );
              })}
            </div>
          </div>

          <div>
            <label className="rg-label">Repair Cost (INR, optional)</label>
            <input
              type="number"
              className="rg-input"
              value={repairCost}
              onChange={(e) => setRepairCost(e.target.value)}
              placeholder="e.g. 2500"
            />
          </div>

          <div>
            <label className="rg-label">Inspection Notes</label>
            <textarea
              className="rg-input min-h-[70px]"
              value={inspNote}
              onChange={(e) => setInspNote(e.target.value)}
              placeholder="Describe impact conditions and observed wear..."
            />
          </div>

          <button type="submit" className="rg-btn-primary w-full">
            Save Inspection Record
          </button>

          {inspMsg && (
            <div className="text-xs text-emerald-300 flex items-center gap-1.5">
              <CheckCircle2 className="w-4 h-4 shrink-0" />
              {inspMsg}
            </div>
          )}
        </form>
      </div>
    </div>
  );
}
