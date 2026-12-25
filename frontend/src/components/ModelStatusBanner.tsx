import React from 'react';
import { AlertTriangle, Cpu } from 'lucide-react';

export function ModelStatusBanner({
  status,
  message,
}: {
  status?: string;
  message?: string;
}) {
  if (!status || status === 'ready') return null;

  return (
    <div className="rounded-xl border border-amber-500/40 bg-amber-500/10 px-4 py-3 flex items-start gap-3 text-sm text-amber-100">
      {status === 'weights_missing' ? (
        <AlertTriangle className="w-5 h-5 text-amber-400 shrink-0 mt-0.5" />
      ) : (
        <Cpu className="w-5 h-5 text-amber-400 shrink-0 mt-0.5" />
      )}
      <div className="min-w-0">
        <div className="font-semibold text-amber-300">
          Model Weights Not Loaded ({status.replace('_', ' ')})
        </div>
        <p className="text-xs text-amber-100/80 mt-0.5 leading-relaxed">
          {message ||
            'No trained YOLO11 weights (.pt or .onnx) were found. ROADGUARD AI never fabricates detections. Place your trained RDD2022 weights in models/ or train with python -m src.train.'}
        </p>
      </div>
    </div>
  );
}
