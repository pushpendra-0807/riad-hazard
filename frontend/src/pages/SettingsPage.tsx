import React, { useEffect, useState } from 'react';
import {
  Settings,
  Cpu,
  Ruler,
  DatabaseBackup,
  RefreshCw,
  CheckCircle2,
  ShieldCheck,
} from 'lucide-react';
import { apiFetch, User } from '../lib/api';
import { getOfflinePendingCounts, syncOfflineQueue } from '../lib/offlineDb';

export function SettingsPage({
  user,
  onPendingSyncChange,
}: {
  user: User | null;
  onPendingSyncChange?: () => void;
}) {
  const [modelInfo, setModelInfo] = useState<any>(null);
  const [pending, setPending] = useState({ sessions: 0, route_points: 0, hazards: 0, total: 0 });
  const [syncMsg, setSyncMsg] = useState('');
  const [backupMsg, setBackupMsg] = useState('');

  // Calibration state
  const [calName, setCalName] = useState('Front Windshield Dashcam');
  const [camHeight, setCamHeight] = useState('125');
  const [tiltDeg, setTiltDeg] = useState('16');
  const [fovH, setFovH] = useState('72');
  const [fovV, setFovV] = useState('44');
  const [refCm, setRefCm] = useState('');
  const [refPx, setRefPx] = useState('');
  const [calMsg, setCalMsg] = useState('');

  useEffect(() => {
    apiFetch('/api/v1/model/info').then(setModelInfo).catch(() => {});
    apiFetch('/api/v1/calibration')
      .then((r) => {
        if (r.active) {
          setCalName(r.active.name);
          setCamHeight(String(r.active.camera_height_cm));
          setTiltDeg(String(r.active.tilt_deg));
          setFovH(String(r.active.fov_h_deg));
          setFovV(String(r.active.fov_v_deg));
          setRefCm(r.active.ref_object_width_cm ? String(r.active.ref_object_width_cm) : '');
          setRefPx(r.active.ref_pixel_width ? String(r.active.ref_pixel_width) : '');
        }
      })
      .catch(() => {});
    getOfflinePendingCounts().then(setPending).catch(() => {});
  }, []);

  async function saveCalibration(e: React.FormEvent) {
    e.preventDefault();
    setCalMsg('');
    try {
      await apiFetch('/api/v1/calibration', {
        method: 'POST',
        body: JSON.stringify({
          name: calName,
          camera_height_cm: Number(camHeight),
          tilt_deg: Number(tiltDeg),
          fov_h_deg: Number(fovH),
          fov_v_deg: Number(fovV),
          ref_object_width_cm: refCm ? Number(refCm) : null,
          ref_pixel_width: refPx ? Number(refPx) : null,
          is_active: true,
        }),
      });
      setCalMsg('Active camera calibration saved. Dimension estimates will use this profile.');
    } catch (err: any) {
      setCalMsg(err.message || 'Failed to save calibration.');
    }
  }

  async function handleSyncNow() {
    setSyncMsg('');
    try {
      const res = await syncOfflineQueue();
      setSyncMsg(
        `Synced ${res.synced_sessions} session(s), ${res.synced_route_points} GPS point(s), ${res.synced_hazards} hazard(s).`
      );
      setPending(await getOfflinePendingCounts());
      onPendingSyncChange?.();
    } catch (err: any) {
      setSyncMsg(err.message || 'Sync failed — check network connection.');
    }
  }

  async function handleBackup() {
    setBackupMsg('');
    try {
      const res = await apiFetch('/api/v1/system/backup', { method: 'POST' });
      setBackupMsg(`Created backup: ${res.backup_file} (${Math.round(res.size_bytes / 1024)} KB)`);
    } catch (err: any) {
      setBackupMsg(err.message || 'Admin sign-in required for database backup.');
    }
  }

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-bold text-white tracking-tight flex items-center gap-2.5">
          <Settings className="w-6 h-6 text-amber-400" />
          Settings, Calibration &amp; Model Info
        </h1>
        <p className="text-sm text-slate-400">
          Camera scale calibration, offline sync management, model benchmarks, and open-source attribution
        </p>
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-2 gap-4">
        {/* Camera Calibration */}
        <form onSubmit={saveCalibration} className="rg-card p-5 space-y-3.5">
          <div className="flex items-center gap-2 text-sm font-semibold text-white">
            <Ruler className="w-4 h-4 text-amber-400" />
            Pothole Size Calibration (Optional)
          </div>
          <p className="text-xs text-slate-400">
            Without calibration, ROADGUARD AI only reports pixel dimensions rather than guessing centimetres.
            Provide camera mounting geometry OR a known reference object width in the road plane.
          </p>
          <div>
            <label className="rg-label">Profile Name</label>
            <input className="rg-input" value={calName} onChange={(e) => setCalName(e.target.value)} />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="rg-label">Camera Height (cm)</label>
              <input type="number" className="rg-input" value={camHeight} onChange={(e) => setCamHeight(e.target.value)} />
            </div>
            <div>
              <label className="rg-label">Downward Tilt (deg)</label>
              <input type="number" className="rg-input" value={tiltDeg} onChange={(e) => setTiltDeg(e.target.value)} />
            </div>
            <div>
              <label className="rg-label">Horizontal FOV (deg)</label>
              <input type="number" className="rg-input" value={fovH} onChange={(e) => setFovH(e.target.value)} />
            </div>
            <div>
              <label className="rg-label">Vertical FOV (deg)</label>
              <input type="number" className="rg-input" value={fovV} onChange={(e) => setFovV(e.target.value)} />
            </div>
          </div>
          <div className="grid grid-cols-2 gap-3 pt-2 border-t border-[#243044]">
            <div>
              <label className="rg-label">Ref. Object Width (cm)</label>
              <input type="number" className="rg-input" value={refCm} onChange={(e) => setRefCm(e.target.value)} placeholder="optional" />
            </div>
            <div>
              <label className="rg-label">Ref. Width in Pixels</label>
              <input type="number" className="rg-input" value={refPx} onChange={(e) => setRefPx(e.target.value)} placeholder="optional" />
            </div>
          </div>
          <button type="submit" className="rg-btn-primary">
            Save Active Calibration
          </button>
          {calMsg && (
            <div className="text-xs text-emerald-300 flex items-center gap-1.5">
              <CheckCircle2 className="w-4 h-4 shrink-0" /> {calMsg}
            </div>
          )}
        </form>

        {/* Offline Sync & DB Backup */}
        <div className="space-y-4">
          <div className="rg-card p-5 space-y-3">
            <div className="flex items-center gap-2 text-sm font-semibold text-white">
              <RefreshCw className="w-4 h-4 text-sky-400" />
              Offline Sync Queue (IndexedDB)
            </div>
            <div className="grid grid-cols-3 gap-2.5 text-center">
              <div className="bg-[#17202E] rounded-lg p-2.5">
                <div className="text-[11px] text-slate-400">Sessions</div>
                <div className="font-mono font-bold text-white">{pending.sessions}</div>
              </div>
              <div className="bg-[#17202E] rounded-lg p-2.5">
                <div className="text-[11px] text-slate-400">GPS Points</div>
                <div className="font-mono font-bold text-white">{pending.route_points}</div>
              </div>
              <div className="bg-[#17202E] rounded-lg p-2.5">
                <div className="text-[11px] text-slate-400">Hazards</div>
                <div className="font-mono font-bold text-white">{pending.hazards}</div>
              </div>
            </div>
            <button onClick={handleSyncNow} className="rg-btn">
              <RefreshCw className="w-4 h-4" /> Sync Offline Queue Now
            </button>
            {syncMsg && <div className="text-xs text-amber-200">{syncMsg}</div>}
          </div>

          <div className="rg-card p-5 space-y-3">
            <div className="flex items-center gap-2 text-sm font-semibold text-white">
              <DatabaseBackup className="w-4 h-4 text-emerald-400" />
              Database Administration &amp; Backup
            </div>
            <p className="text-xs text-slate-400">
              Current session role:{' '}
              <span className="font-mono text-white">{user ? `${user.username} (${user.role})` : 'Guest'}</span>.
              Hot SQLite backups require administrator sign-in.
            </p>
            <button onClick={handleBackup} className="rg-btn">
              <DatabaseBackup className="w-4 h-4" /> Create Database Backup
            </button>
            {backupMsg && <div className="text-xs text-slate-300">{backupMsg}</div>}
          </div>
        </div>
      </div>

      {/* Model Info & Real Benchmarks */}
      {modelInfo && (
        <div className="rg-card p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2 text-sm font-semibold text-white">
              <Cpu className="w-4 h-4 text-amber-400" />
              Model Information &amp; Held-Out Test Benchmarks (RDD2022 India)
            </div>
            <span className="text-xs font-mono px-2.5 py-1 rounded-full bg-[#17202E] text-amber-300 border border-[#243044]">
              Status: {modelInfo.status} · Device: {modelInfo.device}
            </span>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-3 text-xs">
            <div className="bg-[#17202E] p-3 rounded-lg">
              <div className="text-slate-400">Architecture</div>
              <div className="text-white font-semibold mt-0.5">{modelInfo.architecture}</div>
            </div>
            <div className="bg-[#17202E] p-3 rounded-lg">
              <div className="text-slate-400">Dataset</div>
              <div className="text-white font-semibold mt-0.5">{modelInfo.training_dataset}</div>
            </div>
            <div className="bg-[#17202E] p-3 rounded-lg">
              <div className="text-slate-400">Active Weights</div>
              <div className="text-white font-mono mt-0.5">{modelInfo.model_file || 'None loaded'}</div>
            </div>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead>
                <tr className="text-left uppercase tracking-wider text-slate-400 border-b border-[#243044]">
                  <th className="py-2 pr-3">Model</th>
                  <th className="py-2 pr-3">Params</th>
                  <th className="py-2 pr-3">mAP@0.5</th>
                  <th className="py-2 pr-3">mAP@0.5:0.95</th>
                  <th className="py-2 pr-3">Precision</th>
                  <th className="py-2 pr-3">Recall</th>
                  <th className="py-2">Inference (ms/img)</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#1E293B] font-mono">
                {modelInfo.benchmarks?.map((b: any) => (
                  <tr key={b.source_file}>
                    <td className="py-2 pr-3 text-amber-300">{b.model}</td>
                    <td className="py-2 pr-3">{b.params_M}M</td>
                    <td className="py-2 pr-3 text-white">{b.mAP50}</td>
                    <td className="py-2 pr-3">{b.mAP50_95}</td>
                    <td className="py-2 pr-3">{b.precision}</td>
                    <td className="py-2 pr-3">{b.recall}</td>
                    <td className="py-2">{b.ms_per_image?.inference ?? '-'} ms</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="text-[11px] text-slate-500">
            Benchmarks above are loaded directly from <code className="text-slate-400">results/*.json</code> (real held-out RDD2022 India test split of 775 images). No fabricated accuracy figures are displayed.
          </p>
        </div>
      )}

      {/* Attribution & Open-Source Notice */}
      <div className="rg-card p-5 space-y-2 text-xs text-slate-300 leading-relaxed">
        <div className="flex items-center gap-2 text-sm font-semibold text-white">
          <ShieldCheck className="w-4 h-4 text-amber-400" />
          About ROADGUARD AI &amp; Open-Source Attributions
        </div>
        <p>
          <strong>ROADGUARD AI</strong> — Intelligent Road Safety and Hazard Intelligence System (v2.0.0).
        </p>
        <p className="text-slate-400">
          Original starting codebase licensed under the MIT License (Copyright &copy; 2026 Vivek Vagale).
          Road damage taxonomy and benchmark results derive from <strong>RDD2022</strong> (Arya, D., Maeda, H.,
          Ghosh, S. K., Toshniwal, D., &amp; Sekimoto, Y., 2022, figshare, CC BY 4.0) using <strong>YOLO11</strong>
          (Ultralytics). Map tiles provided by OpenStreetMap contributors and CARTO.
          See <code className="text-slate-300">LICENSE</code> and <code className="text-slate-300">THIRD_PARTY_NOTICES.md</code>.
        </p>
      </div>
    </div>
  );
}
