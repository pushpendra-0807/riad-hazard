import React from 'react';

export function RoadGuardLogo({ compact = false }: { compact?: boolean }) {
  return (
    <div className="flex items-center gap-2.5 select-none">
      <div className="w-9 h-9 rounded-lg bg-[#0A0E14] border border-amber-500/40 flex items-center justify-center shadow-lg shadow-amber-500/10 shrink-0">
        <svg viewBox="0 0 32 32" className="w-6 h-6" aria-hidden="true">
          <path
            d="M16 3L27 8v7c0 7.2-4.7 12.6-11 14-6.3-1.4-11-6.8-11-14V8l11-5z"
            fill="#111822"
            stroke="#F59E0B"
            strokeWidth="2.2"
          />
          <path
            d="M11.5 22l3.2-10h2.6l3.2 10"
            stroke="#F59E0B"
            strokeWidth="2"
            strokeLinecap="round"
            fill="none"
          />
          <line
            x1="16"
            y1="13"
            x2="16"
            y2="22"
            stroke="#FDE68A"
            strokeWidth="1.5"
            strokeDasharray="2 2"
          />
        </svg>
      </div>
      {!compact && (
        <div className="leading-tight min-w-0">
          <div className="text-[15px] font-extrabold tracking-wide text-white truncate">
            ROADGUARD <span className="text-amber-400">AI</span>
          </div>
          <div className="text-[10px] font-medium uppercase tracking-widest text-slate-400 truncate">
            Hazard Intelligence
          </div>
        </div>
      )}
    </div>
  );
}
