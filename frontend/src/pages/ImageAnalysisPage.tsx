import React, { useEffect, useState } from 'react';
import { Upload, ScanSearch, Loader2, Save, Image as ImageIcon } from 'lucide-react';
import { apiFetch, severityBadgeClass } from '../lib/api';
import { ModelStatusBanner } from '../components/ModelStatusBanner';

interface SampleItem {
  filename: string;
  url: string;
}

export function ImageAnalysisPage() {
  const [samples, setSamples] = useState<SampleItem[]>([]);
  const [file, setFile] = useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string>('');
  const [conf, setConf] = useState(0.25);
  const [saveRecords, setSaveRecords] = useState(true);
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<any>(null);
  const [error, setError] = useState('');

  useEffect(() => {
    apiFetch<{ samples: SampleItem[] }>('/api/v1/detect/samples')
      .then((r) => setSamples(r.samples))
      .catch(() => {});
  }, []);

  function onSelectFile(f: File | null) {
    setFile(f);
    setResult(null);
    setError('');
    if (f) setPreviewUrl(URL.createObjectURL(f));
  }

  async function selectSample(s: SampleItem) {
    try {
      const res = await fetch(s.url);
      const blob = await res.blob();
      const f = new File([blob], s.filename, { type: 'image/jpeg' });
      onSelectFile(f);
    } catch {
      setError('Failed to load sample image.');
    }
  }

  async function runAnalysis() {
    if (!file) return;
    setLoading(true);
    setError('');
    try {
      const fd = new FormData();
      fd.append('file', file);
      fd.append('conf', String(conf));
      fd.append('save_records', String(saveRecords));
      const res = await apiFetch('/api/v1/detect/image', { method: 'POST', body: fd });
      setResult(res);
    } catch (err: any) {
      setError(err.message || 'Image analysis failed.');
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-bold text-white tracking-tight">Image Analysis</h1>
        <p className="text-sm text-slate-400">
          Upload a road photo or test bundled RDD2022 India samples with calibrated size estimation
        </p>
      </div>

      {result && (
        <ModelStatusBanner status={result.model_status} message={result.model_message} />
      )}

      <div className="grid grid-cols-1 xl:grid-cols-3 gap-4">
        <div className="xl:col-span-2 space-y-3">
          <div className="rg-card p-4">
            <div className="aspect-video bg-[#0A0E14] rounded-lg border border-[#243044] overflow-hidden flex items-center justify-center relative">
              {result?.annotated_image ? (
                <img
                  src={result.annotated_image}
                  alt="Annotated road hazard output"
                  className="max-w-full max-h-full object-contain"
                />
              ) : previewUrl ? (
                <img
                  src={previewUrl}
                  alt="Selected road photo"
                  className="max-w-full max-h-full object-contain"
                />
              ) : (
                <div className="text-center text-slate-500 p-6">
                  <ImageIcon className="w-10 h-10 mx-auto mb-2 opacity-60" />
                  <div className="text-sm">Drop or select a road photo, or pick a sample below</div>
                </div>
              )}
            </div>

            {samples.length > 0 && (
              <div className="mt-4">
                <div className="text-xs font-medium uppercase tracking-wider text-slate-400 mb-2">
                  Bundled RDD2022 India Samples (Real Road Photos)
                </div>
                <div className="grid grid-cols-6 sm:grid-cols-12 gap-1.5">
                  {samples.map((s) => (
                    <button
                      key={s.filename}
                      onClick={() => selectSample(s)}
                      className="rounded-md overflow-hidden border border-[#243044] hover:border-amber-500 aspect-square"
                      title={s.filename}
                    >
                      <img src={s.url} alt={s.filename} className="w-full h-full object-cover" />
                    </button>
                  ))}
                </div>
              </div>
            )}
          </div>
        </div>

        <div className="space-y-3.5">
          <div className="rg-card p-4 space-y-3.5">
            <label className="rg-btn w-full cursor-pointer">
              <Upload className="w-4 h-4" />
              {file ? file.name : 'Choose Road Photo'}
              <input
                type="file"
                accept="image/*"
                className="hidden"
                onChange={(e) => onSelectFile(e.target.files?.[0] || null)}
              />
            </label>

            <div>
              <div className="flex justify-between text-xs mb-1">
                <span className="uppercase tracking-wider text-slate-400">Confidence</span>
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

            <label className="flex items-center gap-2 text-xs text-slate-300 cursor-pointer">
              <input
                type="checkbox"
                checked={saveRecords}
                onChange={(e) => setSaveRecords(e.target.checked)}
                className="accent-amber-500"
              />
              <Save className="w-3.5 h-3.5 text-amber-400" />
              Save detected hazards to database
            </label>

            <button
              onClick={runAnalysis}
              disabled={!file || loading}
              className="rg-btn-primary w-full"
            >
              {loading ? <Loader2 className="w-4 h-4 animate-spin" /> : <ScanSearch className="w-4 h-4" />}
              Analyze Image
            </button>

            {error && (
              <div className="text-xs text-red-300 bg-red-500/10 border border-red-500/30 rounded-lg p-2.5">
                {error}
              </div>
            )}
          </div>

          {result && (
            <div className="rg-card p-4 space-y-3">
              <div className="flex items-center justify-between">
                <h3 className="text-sm font-semibold text-white">Analysis Results</h3>
                <span className="text-xs font-mono text-slate-400">{result.inference_ms} ms</span>
              </div>
              <div className="grid grid-cols-2 gap-2 text-xs">
                <div className="bg-[#17202E] rounded-lg p-2">
                  <div className="text-slate-400">Visibility</div>
                  <div className="font-mono text-white font-semibold">{result.visibility_score}/100</div>
                </div>
                <div className="bg-[#17202E] rounded-lg p-2">
                  <div className="text-slate-400">Calibration</div>
                  <div className="font-mono text-white font-semibold">
                    {result.is_calibrated ? 'Active' : 'Uncalibrated'}
                  </div>
                </div>
              </div>

              {result.detections?.length === 0 ? (
                <div className="text-xs text-slate-400 bg-[#17202E] rounded-lg p-3">
                  No hazards detected above {Math.round(conf * 100)}% confidence. Note: absence of detections does not guarantee a safe road.
                </div>
              ) : (
                <div className="space-y-2 max-h-72 overflow-y-auto">
                  {result.detections.map((d: any, i: number) => (
                    <div key={i} className="p-2.5 rounded-lg bg-[#17202E] border border-[#243044] text-xs space-y-1">
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-semibold text-white">{d.display_name}</span>
                        <span className={`px-1.5 py-0.5 rounded-full text-[10px] font-semibold ${severityBadgeClass(d.severity)}`}>
                          {d.severity}
                        </span>
                      </div>
                      <div className="font-mono text-slate-400 flex justify-between">
                        <span>Conf: {Math.round(d.confidence * 100)}%</span>
                        <span>
                          {d.dimensions?.is_calibrated
                            ? `~${d.dimensions.est_width_cm}×${d.dimensions.est_length_cm} cm`
                            : `${d.dimensions?.pixel_width}×${d.dimensions?.pixel_height} px (uncalibrated)`}
                        </span>
                      </div>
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
