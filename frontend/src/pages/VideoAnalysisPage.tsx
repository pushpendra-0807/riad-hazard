import React, { useState } from 'react';
import { Upload, Film, Loader2 } from 'lucide-react';
import { apiFetch, severityBadgeClass } from '../lib/api';
import { ModelStatusBanner } from '../components/ModelStatusBanner';

export function VideoAnalysisPage() {
  const [file, setFile] = useState<File | null>(null);
  const [conf, setConf] = useState(0.25);
  const [frameSkip, setFrameSkip] = useState(2);
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<any>(null);
  const [error, setError] = useState('');

  async function runVideo() {
    if (!file) return;
    setLoading(true);
    setError('');
    setResult(null);
    try {
      const fd = new FormData();
      fd.append('file', file);
      fd.append('conf', String(conf));
      fd.append('frame_skip', String(frameSkip));
      fd.append('save_records', 'true');
      const res = await apiFetch('/api/v1/detect/video', { method: 'POST', body: fd });
      setResult(res);
    } catch (err: any) {
      setError(err.message || 'Video analysis failed.');
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-bold text-white tracking-tight">Video Analysis</h1>
        <p className="text-sm text-slate-400">
          Upload dashcam or helmet-cam clips for OpenCV + YOLO11 tracking, deduplication, and evidence capture
        </p>
      </div>

      {result && (
        <ModelStatusBanner status={result.model_status} message={result.model_message} />
      )}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <div className="rg-card p-5 space-y-4">
          <label className="rg-btn w-full cursor-pointer">
            <Upload className="w-4 h-4" />
            {file ? file.name : 'Select Road Video (MP4/MOV/AVI)'}
            <input
              type="file"
              accept="video/*"
              className="hidden"
              onChange={(e) => setFile(e.target.files?.[0] || null)}
            />
          </label>

          <div>
            <div className="flex justify-between text-xs mb-1">
              <span className="uppercase tracking-wider text-slate-400">Confidence Threshold</span>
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

          <div>
            <div className="flex justify-between text-xs mb-1">
              <span className="uppercase tracking-wider text-slate-400">Frame Skip</span>
              <span className="font-mono text-amber-400">Every {frameSkip} frame(s)</span>
            </div>
            <input
              type="range"
              min={1}
              max={10}
              step={1}
              value={frameSkip}
              onChange={(e) => setFrameSkip(parseInt(e.target.value, 10))}
              className="w-full accent-amber-500"
            />
          </div>

          <button onClick={runVideo} disabled={!file || loading} className="rg-btn-primary w-full">
            {loading ? <Loader2 className="w-4 h-4 animate-spin" /> : <Film className="w-4 h-4" />}
            {loading ? 'Processing Video...' : 'Analyze Video'}
          </button>

          {error && (
            <div className="text-xs text-red-300 bg-red-500/10 border border-red-500/30 rounded-lg p-2.5">
              {error}
            </div>
          )}
        </div>

        <div className="rg-card p-5 lg:col-span-2 space-y-4">
          {result?.annotated_video_url ? (
            <video src={result.annotated_video_url} controls className="w-full rounded-lg bg-black max-h-[420px]" />
          ) : (
            <div className="h-64 rounded-lg bg-[#0A0E14] border border-[#243044] flex flex-col items-center justify-center text-slate-500">
              <Film className="w-10 h-10 mb-2 opacity-60" />
              <div className="text-sm">Annotated video output will appear here after analysis</div>
            </div>
          )}

          {result && (
            <div className="space-y-3">
              <div className="grid grid-cols-3 gap-3 text-center">
                <div className="bg-[#17202E] rounded-lg p-3">
                  <div className="text-[11px] uppercase text-slate-400">Frames Analyzed</div>
                  <div className="text-xl font-bold font-mono text-white">{result.frames_processed}</div>
                </div>
                <div className="bg-[#17202E] rounded-lg p-3">
                  <div className="text-[11px] uppercase text-slate-400">Unique Hazards</div>
                  <div className="text-xl font-bold font-mono text-amber-400">{result.unique_hazards}</div>
                </div>
                <div className="bg-[#17202E] rounded-lg p-3">
                  <div className="text-[11px] uppercase text-slate-400">Evidence Saved</div>
                  <div className="text-xl font-bold font-mono text-emerald-400">
                    {result.saved_hazards?.length || 0}
                  </div>
                </div>
              </div>

              {result.saved_hazards?.length > 0 && (
                <div className="space-y-1.5 max-h-48 overflow-y-auto">
                  {result.saved_hazards.map((h: any) => (
                    <div key={h.id} className="flex items-center justify-between text-xs bg-[#17202E] px-3 py-2 rounded-lg">
                      <span className="font-mono text-amber-300">{h.hazard_code}</span>
                      <span className="text-slate-200">{h.display_name}</span>
                      <span className={`px-2 py-0.5 rounded-full text-[10px] font-semibold ${severityBadgeClass(h.severity)}`}>
                        {h.severity}
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
