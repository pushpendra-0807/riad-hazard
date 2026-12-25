import React, { useEffect, useRef, useState } from 'react';
import {
  Camera,
  Play,
  Pause,
  Square,
  Circle,
  MapPin,
  Mountain,
  WifiOff,
  CheckCircle2,
  RefreshCw,
} from 'lucide-react';
import { apiFetch, formatCoords, MonitoringSession, VehicleProfile } from '../lib/api';
import { queueOfflineRoutePoint, queueOfflineSession } from '../lib/offlineDb';
import { ModelStatusBanner } from '../components/ModelStatusBanner';

interface LiveDetectionBox {
  class_name: string;
  display_name: string;
  confidence: number;
  bbox: number[];
  severity: string;
  track_id?: number;
  hazard_code?: string;
}

export function LiveDetectionPage({
  onPendingSyncChange,
}: {
  onPendingSyncChange?: () => void;
}) {
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const overlayRef = useRef<HTMLCanvasElement | null>(null);
  const captureRef = useRef<HTMLCanvasElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const loopRef = useRef<number | null>(null);
  const gpsWatchRef = useRef<number | null>(null);
  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const recordedChunksRef = useRef<Blob[]>([]);
  const runningRef = useRef(false);
  const pausedRef = useRef(false);
  const inFlightRef = useRef(false);

  const [devices, setDevices] = useState<MediaDeviceInfo[]>([]);
  const [selectedDeviceId, setSelectedDeviceId] = useState('');
  const [facingMode, setFacingMode] = useState<'environment' | 'user'>('environment');
  const [cameraStatus, setCameraStatus] = useState<'idle' | 'active' | 'paused' | 'error'>('idle');
  const [cameraError, setCameraError] = useState('');
  const [isRecording, setIsRecording] = useState(false);

  const [mode, setMode] = useState<'standard' | 'mountain' | 'remote'>('standard');
  const [vehicleProfile, setVehicleProfile] = useState('suv');
  const [profiles, setProfiles] = useState<VehicleProfile[]>([]);
  const [conf, setConf] = useState(0.25);
  const [sessionName, setSessionName] = useState('Road Monitoring Run');
  const [activeSession, setActiveSession] = useState<MonitoringSession | null>(null);
  const [offlineSessionId, setOfflineSessionId] = useState<string | null>(null);

  const [fps, setFps] = useState(0);
  const [latencyMs, setLatencyMs] = useState(0);
  const [totalHazards, setTotalHazards] = useState(0);
  const [uniquePotholes, setUniquePotholes] = useState(0);
  const [uniqueTracks, setUniqueTracks] = useState(0);
  const [visibilityScore, setVisibilityScore] = useState<number | null>(null);
  const [durationSec, setDurationSec] = useState(0);
  const [modelStatus, setModelStatus] = useState('ready');
  const [modelMessage, setModelMessage] = useState('');
  const [lastDetections, setLastDetections] = useState<LiveDetectionBox[]>([]);

  const [gps, setGps] = useState<{
    lat: number | null;
    lon: number | null;
    acc: number | null;
    speedKmh: number | null;
    status: string;
  }>({ lat: null, lon: null, acc: null, speedKmh: null, status: 'Initializing' });

  const gpsRef = useRef(gps);
  gpsRef.current = gps;
  const activeSessionRef = useRef<MonitoringSession | null>(null);
  activeSessionRef.current = activeSession;
  const offlineSessionRef = useRef<string | null>(null);
  offlineSessionRef.current = offlineSessionId;

  useEffect(() => {
    apiFetch<{ profiles: VehicleProfile[] }>('/api/v1/vehicle-profiles')
      .then((r) => setProfiles(r.profiles))
      .catch(() => {});
    apiFetch('/api/v1/model/info')
      .then((r) => {
        setModelStatus(r.status);
        setModelMessage(r.status_message);
      })
      .catch(() => {});
    refreshDevices();
    return () => {
      stopAll();
    };
  }, []);

  useEffect(() => {
    if (cameraStatus !== 'active') return;
    const t = window.setInterval(() => setDurationSec((s) => s + 1), 1000);
    return () => window.clearInterval(t);
  }, [cameraStatus]);

  async function refreshDevices() {
    try {
      if (!navigator.mediaDevices?.enumerateDevices) return;
      const list = await navigator.mediaDevices.enumerateDevices();
      const vids = list.filter((d) => d.kind === 'videoinput');
      setDevices(vids);
      if (vids.length && !selectedDeviceId) {
        setSelectedDeviceId(vids[0].deviceId);
      }
    } catch {
      // ignore until camera permission granted
    }
  }

  function startGpsWatch() {
    if (!('geolocation' in navigator)) {
      setGps((prev) => ({ ...prev, status: 'GPS unavailable on device' }));
      return;
    }
    setGps((prev) => ({ ...prev, status: 'Acquiring GPS...' }));
    gpsWatchRef.current = navigator.geolocation.watchPosition(
      async (pos) => {
        const lat = pos.coords.latitude;
        const lon = pos.coords.longitude;
        const acc = pos.coords.accuracy;
        const speedKmh = pos.coords.speed !== null && pos.coords.speed >= 0 ? pos.coords.speed * 3.6 : null;
        setGps({ lat, lon, acc, speedKmh, status: `GPS locked (±${Math.round(acc)} m)` });

        const sess = activeSessionRef.current;
        if (sess) {
          try {
            await apiFetch(`/api/v1/sessions/${sess.id}/route-points`, {
              method: 'POST',
              body: JSON.stringify({
                latitude: lat,
                longitude: lon,
                accuracy_m: acc,
                speed_kmh: speedKmh,
                recorded_at: new Date(pos.timestamp).toISOString(),
              }),
            });
          } catch {
            if (offlineSessionRef.current) {
              await queueOfflineRoutePoint({
                session_offline_id: offlineSessionRef.current,
                latitude: lat,
                longitude: lon,
                accuracy_m: acc,
                speed_kmh: speedKmh,
                recorded_at: new Date(pos.timestamp).toISOString(),
              });
              onPendingSyncChange?.();
            }
          }
        } else if (offlineSessionRef.current) {
          await queueOfflineRoutePoint({
            session_offline_id: offlineSessionRef.current,
            latitude: lat,
            longitude: lon,
            accuracy_m: acc,
            speed_kmh: speedKmh,
            recorded_at: new Date(pos.timestamp).toISOString(),
          });
          onPendingSyncChange?.();
        }
      },
      (err) => {
        setGps((prev) => ({
          ...prev,
          lat: null,
          lon: null,
          status: `GPS unavailable (${err.message})`,
        }));
      },
      { enableHighAccuracy: true, maximumAge: 3000, timeout: 10000 }
    );
  }

  function stopGpsWatch() {
    if (gpsWatchRef.current !== null && 'geolocation' in navigator) {
      navigator.geolocation.clearWatch(gpsWatchRef.current);
      gpsWatchRef.current = null;
    }
  }

  async function startMonitoring() {
    setCameraError('');
    try {
      const constraints: MediaStreamConstraints = {
        video: selectedDeviceId
          ? { deviceId: { exact: selectedDeviceId }, width: { ideal: 1280 }, height: { ideal: 720 } }
          : { facingMode: { ideal: facingMode }, width: { ideal: 1280 }, height: { ideal: 720 } },
        audio: false,
      };
      const stream = await navigator.mediaDevices.getUserMedia(constraints);
      streamRef.current = stream;
      if (videoRef.current) {
        videoRef.current.srcObject = stream;
        await videoRef.current.play();
      }
      await refreshDevices();

      // Create monitoring session (online or offline IndexedDB fallback)
      const clientId = `off-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
      try {
        const res = await apiFetch<{ session: MonitoringSession }>('/api/v1/sessions', {
          method: 'POST',
          body: JSON.stringify({
            name: `${sessionName} (${new Date().toLocaleTimeString()})`,
            mode,
            vehicle_profile: vehicleProfile,
            detection_source: 'webcam',
            offline_client_id: clientId,
          }),
        });
        setActiveSession(res.session);
        setOfflineSessionId(null);
      } catch {
        await queueOfflineSession({
          offline_client_id: clientId,
          name: `${sessionName} (Offline)`,
          mode,
          vehicle_profile: vehicleProfile,
          detection_source: 'offline_webcam',
          started_at: new Date().toISOString(),
        });
        setActiveSession(null);
        setOfflineSessionId(clientId);
        onPendingSyncChange?.();
      }

      // Reset backend tracker
      const fd = new FormData();
      fd.append('tracker_key', clientId);
      apiFetch('/api/v1/detect/tracker/reset', { method: 'POST', body: fd }).catch(() => {});

      setTotalHazards(0);
      setUniquePotholes(0);
      setUniqueTracks(0);
      setDurationSec(0);
      runningRef.current = true;
      pausedRef.current = false;
      setCameraStatus('active');
      startGpsWatch();
      runDetectionLoop(clientId);
    } catch (err: any) {
      setCameraStatus('error');
      setCameraError(
        err.message || 'Could not access camera. Please grant browser camera permission.'
      );
    }
  }

  function drawOverlay(dets: LiveDetectionBox[], srcW: number, srcH: number) {
    const canvas = overlayRef.current;
    const video = videoRef.current;
    if (!canvas || !video) return;
    canvas.width = video.videoWidth || srcW;
    canvas.height = video.videoHeight || srcH;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;
    ctx.clearRect(0, 0, canvas.width, canvas.height);

    const sx = canvas.width / Math.max(1, srcW);
    const sy = canvas.height / Math.max(1, srcH);

    for (const d of dets) {
      const [x1, y1, x2, y2] = d.bbox;
      const rx = x1 * sx;
      const ry = y1 * sy;
      const rw = (x2 - x1) * sx;
      const rh = (y2 - y1) * sy;

      const color =
        d.severity === 'Critical'
          ? '#EF4444'
          : d.severity === 'High'
          ? '#F97316'
          : d.severity === 'Moderate'
          ? '#EAB308'
          : '#10B981';

      ctx.strokeStyle = color;
      ctx.lineWidth = 3;
      ctx.strokeRect(rx, ry, rw, rh);

      const label = `${d.hazard_code || (d.track_id ? `#${d.track_id}` : '')} ${d.display_name} ${Math.round(
        d.confidence * 100
      )}%`.trim();
      ctx.font = '600 13px Inter, sans-serif';
      const tw = ctx.measureText(label).width;
      const ty = Math.max(20, ry - 6);
      ctx.fillStyle = color;
      ctx.fillRect(rx, ty - 16, tw + 10, 20);
      ctx.fillStyle = d.severity === 'Moderate' ? '#0F172A' : '#FFFFFF';
      ctx.fillText(label, rx + 5, ty - 2);
    }
  }

  function runDetectionLoop(trackerKey: string) {
    let lastTick = performance.now();
    const tick = async () => {
      if (!runningRef.current) return;
      if (!pausedRef.current && !inFlightRef.current && videoRef.current && videoRef.current.readyState >= 2) {
        inFlightRef.current = true;
        try {
          const video = videoRef.current;
          const cap = captureRef.current || document.createElement('canvas');
          captureRef.current = cap;
          const targetW = Math.min(960, video.videoWidth || 640);
          const targetH = Math.round(
            targetW * ((video.videoHeight || 480) / Math.max(1, video.videoWidth || 640))
          );
          cap.width = targetW;
          cap.height = targetH;
          const ctx = cap.getContext('2d');
          ctx?.drawImage(video, 0, 0, targetW, targetH);

          const blob: Blob | null = await new Promise((resolve) =>
            cap.toBlob(resolve, 'image/jpeg', 0.78)
          );
          if (blob) {
            const fd = new FormData();
            fd.append('file', blob, 'frame.jpg');
            fd.append('conf', String(conf));
            fd.append('tracker_key', trackerKey);
            fd.append('vehicle_profile', vehicleProfile);
            fd.append('detection_source', 'webcam');
            if (activeSessionRef.current) {
              fd.append('session_id', String(activeSessionRef.current.id));
            }
            if (gpsRef.current.lat !== null && gpsRef.current.lon !== null) {
              fd.append('latitude', String(gpsRef.current.lat));
              fd.append('longitude', String(gpsRef.current.lon));
              if (gpsRef.current.acc !== null) fd.append('gps_accuracy_m', String(gpsRef.current.acc));
              if (gpsRef.current.speedKmh !== null) fd.append('speed_kmh', String(gpsRef.current.speedKmh));
            }

            const res = await apiFetch('/api/v1/detect/frame', { method: 'POST', body: fd });
            const now = performance.now();
            const dt = Math.max(1, now - lastTick);
            lastTick = now;
            setFps(Number((1000 / dt).toFixed(1)));
            setLatencyMs(res.inference_ms || 0);
            setModelStatus(res.model_status);
            setModelMessage(res.model_message || '');
            setVisibilityScore(res.visibility_score ?? null);
            setLastDetections(res.detections || []);
            setUniqueTracks(res.unique_tracks || 0);
            setTotalHazards((prev) => prev + (res.detections?.length || 0));
            if (res.newly_saved?.length) {
              const newPotholes = res.newly_saved.filter((h: any) => h.class_name === 'pothole' && !h.is_duplicate).length;
              setUniquePotholes((p) => p + newPotholes);
            }
            drawOverlay(res.detections || [], res.frame_width || targetW, res.frame_height || targetH);
          }
        } catch {
          // Network or server temporarily unavailable; keep video alive
        } finally {
          inFlightRef.current = false;
        }
      }
      loopRef.current = window.setTimeout(tick, 180);
    };
    tick();
  }

  function pauseMonitoring() {
    pausedRef.current = true;
    setCameraStatus('paused');
  }

  function resumeMonitoring() {
    pausedRef.current = false;
    setCameraStatus('active');
  }

  function toggleRecord() {
    if (!streamRef.current) return;
    if (isRecording) {
      mediaRecorderRef.current?.stop();
      setIsRecording(false);
    } else {
      recordedChunksRef.current = [];
      const mr = new MediaRecorder(streamRef.current, { mimeType: 'video/webm' });
      mr.ondataavailable = (e) => {
        if (e.data.size > 0) recordedChunksRef.current.push(e.data);
      };
      mr.onstop = () => {
        const blob = new Blob(recordedChunksRef.current, { type: 'video/webm' });
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = `ROADGUARD_${Date.now()}.webm`;
        a.click();
        URL.revokeObjectURL(url);
      };
      mr.start();
      mediaRecorderRef.current = mr;
      setIsRecording(true);
    }
  }

  async function stopAll() {
    runningRef.current = false;
    pausedRef.current = false;
    if (loopRef.current !== null) {
      clearTimeout(loopRef.current);
      loopRef.current = null;
    }
    if (isRecording) {
      mediaRecorderRef.current?.stop();
      setIsRecording(false);
    }
    stopGpsWatch();
    streamRef.current?.getTracks().forEach((t) => t.stop());
    streamRef.current = null;
    if (videoRef.current) videoRef.current.srcObject = null;
    const ctx = overlayRef.current?.getContext('2d');
    if (ctx && overlayRef.current) ctx.clearRect(0, 0, overlayRef.current.width, overlayRef.current.height);

    if (activeSessionRef.current) {
      try {
        await apiFetch(`/api/v1/sessions/${activeSessionRef.current.id}`, {
          method: 'PATCH',
          body: JSON.stringify({ status: 'completed' }),
        });
      } catch {
        // ignore
      }
    }
    setCameraStatus('idle');
  }

  const fmtDuration = `${String(Math.floor(durationSec / 60)).padStart(2, '0')}:${String(
    durationSec % 60
  ).padStart(2, '0')}`;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-white tracking-tight">Live Detection</h1>
          <p className="text-sm text-slate-400">
            Real-time webcam, USB camera, or mobile road monitoring with tracking &amp; GPS capture
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {cameraStatus === 'idle' || cameraStatus === 'error' ? (
            <button onClick={startMonitoring} className="rg-btn-primary">
              <Play className="w-4 h-4" /> Start Monitoring
            </button>
          ) : (
            <>
              {cameraStatus === 'active' ? (
                <button onClick={pauseMonitoring} className="rg-btn">
                  <Pause className="w-4 h-4" /> Pause
                </button>
              ) : (
                <button onClick={resumeMonitoring} className="rg-btn-primary">
                  <Play className="w-4 h-4" /> Resume
                </button>
              )}
              <button
                onClick={toggleRecord}
                className={`rg-btn ${isRecording ? 'border-red-500 text-red-300 bg-red-500/15' : ''}`}
              >
                <Circle className={`w-3.5 h-3.5 ${isRecording ? 'fill-red-500 text-red-500 animate-pulse' : ''}`} />
                {isRecording ? 'Stop Recording' : 'Record'}
              </button>
              <button onClick={stopAll} className="rg-btn-danger">
                <Square className="w-4 h-4" /> Stop
              </button>
            </>
          )}
        </div>
      </div>

      <ModelStatusBanner status={modelStatus} message={modelMessage} />

      {offlineSessionId && (
        <div className="rounded-xl border border-sky-500/40 bg-sky-500/10 px-4 py-2.5 flex items-center gap-2.5 text-xs text-sky-200">
          <WifiOff className="w-4 h-4 shrink-0" />
          Offline Mode active — GPS route points and captured events are queued locally in IndexedDB and will sync automatically when connectivity returns.
        </div>
      )}

      <div className="grid grid-cols-1 xl:grid-cols-3 gap-4">
        {/* Live Camera Viewport */}
        <div className="xl:col-span-2 space-y-3">
          <div className="rg-card overflow-hidden relative bg-black aspect-video flex items-center justify-center">
            <video ref={videoRef} playsInline muted className="w-full h-full object-contain" />
            <canvas ref={overlayRef} className="absolute inset-0 w-full h-full object-contain pointer-events-none" />
            {cameraStatus === 'idle' && (
              <div className="absolute inset-0 flex flex-col items-center justify-center text-slate-400 p-6 text-center bg-[#0A0E14]/90">
                <Camera className="w-12 h-12 text-amber-400/70 mb-3" />
                <div className="text-base font-semibold text-white">Camera Ready</div>
                <p className="text-xs text-slate-400 max-w-sm mt-1">
                  Select your laptop webcam, external USB camera, or mobile rear camera and click Start Monitoring.
                </p>
              </div>
            )}
            {cameraError && (
              <div className="absolute inset-x-4 bottom-4 rounded-lg bg-red-500/20 border border-red-500/50 p-3 text-xs text-red-200">
                {cameraError}
              </div>
            )}
            <div className="absolute top-3 left-3 flex items-center gap-2">
              <span
                className={`px-2.5 py-1 rounded-full text-[11px] font-semibold uppercase tracking-wider flex items-center gap-1.5 backdrop-blur ${
                  cameraStatus === 'active'
                    ? 'bg-emerald-500/20 text-emerald-300 border border-emerald-500/40'
                    : cameraStatus === 'paused'
                    ? 'bg-yellow-500/20 text-yellow-200 border border-yellow-500/40'
                    : 'bg-slate-900/80 text-slate-300 border border-slate-700'
                }`}
              >
                <span
                  className={`w-2 h-2 rounded-full ${
                    cameraStatus === 'active' ? 'bg-emerald-400 animate-pulse' : 'bg-slate-500'
                  }`}
                />
                {cameraStatus}
              </span>
              {isRecording && (
                <span className="px-2.5 py-1 rounded-full text-[11px] font-semibold uppercase bg-red-500/25 text-red-200 border border-red-500/40">
                  REC
                </span>
              )}
              {mode !== 'standard' && (
                <span className="px-2.5 py-1 rounded-full text-[11px] font-semibold uppercase bg-amber-500/25 text-amber-200 border border-amber-500/40 flex items-center gap-1">
                  <Mountain className="w-3 h-3" /> {mode}
                </span>
              )}
            </div>
          </div>

          {/* Live Telemetry Strip */}
          <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-6 gap-2.5">
            {[
              { k: 'FPS', v: fps.toFixed(1) },
              { k: 'Inference', v: `${latencyMs.toFixed(0)} ms` },
              { k: 'Total Hits', v: totalHazards },
              { k: 'Tracked IDs', v: uniqueTracks },
              { k: 'Unique Potholes', v: uniquePotholes },
              { k: 'Duration', v: fmtDuration },
            ].map((item) => (
              <div key={item.k} className="rg-card px-3 py-2.5">
                <div className="text-[10px] uppercase tracking-wider text-slate-400">{item.k}</div>
                <div className="text-base font-bold font-mono text-white mt-0.5">{item.v}</div>
              </div>
            ))}
          </div>
        </div>

        {/* Control Sidebar */}
        <div className="space-y-3.5">
          <div className="rg-card p-4 space-y-3.5">
            <h2 className="text-sm font-semibold text-white">Monitoring Configuration</h2>

            <div>
              <label className="rg-label">Session Name</label>
              <input
                className="rg-input"
                value={sessionName}
                onChange={(e) => setSessionName(e.target.value)}
                disabled={cameraStatus === 'active'}
              />
            </div>

            <div>
              <label className="rg-label">Camera Source</label>
              <div className="flex gap-2">
                <select
                  className="rg-input flex-1"
                  value={selectedDeviceId}
                  onChange={(e) => setSelectedDeviceId(e.target.value)}
                  disabled={cameraStatus === 'active'}
                >
                  {devices.length === 0 ? (
                    <option value="">Default camera ({facingMode})</option>
                  ) : (
                    devices.map((d, i) => (
                      <option key={d.deviceId} value={d.deviceId}>
                        {d.label || `Camera ${i + 1}`}
                      </option>
                    ))
                  )}
                </select>
                <button
                  onClick={refreshDevices}
                  className="rg-btn px-2.5"
                  title="Refresh camera list"
                >
                  <RefreshCw className="w-4 h-4" />
                </button>
              </div>
            </div>

            <div>
              <label className="rg-label">Monitoring Mode</label>
              <select
                className="rg-input"
                value={mode}
                onChange={(e) => setMode(e.target.value as any)}
                disabled={cameraStatus === 'active'}
              >
                <option value="standard">Standard Road Monitoring</option>
                <option value="mountain">Mountain Road Analysis</option>
                <option value="remote">Remote Terrain Mode (Mizoram / Hills)</option>
              </select>
            </div>

            <div>
              <label className="rg-label">Vehicle Profile</label>
              <select
                className="rg-input"
                value={vehicleProfile}
                onChange={(e) => setVehicleProfile(e.target.value)}
              >
                {profiles.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.label} ({p.ground_clearance_mm} mm)
                  </option>
                ))}
              </select>
            </div>

            <div>
              <div className="flex justify-between text-xs mb-1">
                <span className="uppercase tracking-wider text-slate-400 font-medium">
                  Confidence Threshold
                </span>
                <span className="font-mono text-amber-400">{Math.round(conf * 100)}%</span>
              </div>
              <input
                type="range"
                min={0.05}
                max={0.9}
                step={0.05}
                value={conf}
                onChange={(e) => setConf(parseFloat(e.target.value))}
                className="w-full accent-amber-500"
              />
            </div>

            <div className="flex gap-2">
              <button
                onClick={() => setFacingMode((f) => (f === 'environment' ? 'user' : 'environment'))}
                className="rg-btn flex-1 text-xs"
                disabled={cameraStatus === 'active'}
              >
                Lens: {facingMode === 'environment' ? 'Rear' : 'Front'}
              </button>
            </div>
          </div>

          <div className="rg-card p-4 space-y-2.5">
            <div className="flex items-center gap-2 text-sm font-semibold text-white">
              <MapPin className="w-4 h-4 text-amber-400" />
              Live GPS Telemetry
            </div>
            <div className="text-xs font-mono text-slate-200 bg-[#0D131C] border border-[#243044] rounded-lg px-3 py-2">
              {formatCoords(gps.lat, gps.lon)}
            </div>
            <div className="flex items-center justify-between text-xs text-slate-400">
              <span>{gps.status}</span>
              {gps.speedKmh !== null && (
                <span className="font-mono text-amber-300">{gps.speedKmh.toFixed(1)} km/h</span>
              )}
            </div>
            {visibilityScore !== null && (
              <div className="text-xs text-slate-400 pt-1 border-t border-[#243044] flex justify-between">
                <span>Frame visibility heuristic</span>
                <span className="font-mono text-white">{visibilityScore}/100</span>
              </div>
            )}
          </div>

          <div className="rg-card p-4">
            <div className="text-sm font-semibold text-white mb-2">Current Frame Detections</div>
            {lastDetections.length === 0 ? (
              <div className="text-xs text-slate-500 flex items-center gap-1.5">
                <CheckCircle2 className="w-3.5 h-3.5 text-slate-600" />
                No hazards in current frame.
              </div>
            ) : (
              <div className="space-y-1.5 max-h-40 overflow-y-auto">
                {lastDetections.map((d, i) => (
                  <div
                    key={i}
                    className="flex items-center justify-between text-xs bg-[#17202E] rounded-lg px-2.5 py-1.5"
                  >
                    <span className="text-slate-200">{d.display_name}</span>
                    <span className="font-mono text-amber-300">
                      {Math.round(d.confidence * 100)}%
                    </span>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
