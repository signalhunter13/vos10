import React from "react";

export default function SystemHeader({ industryLabel }) {
  return (
    <div data-testid="system-header" className="px-6 pt-6">
      <div className="flex items-start gap-3">
        <div
          data-testid="vos10-logo"
          className="h-9 w-9 rounded-lg border border-slate-300 bg-white flex items-center justify-center"
          aria-label="VOS-10 logo"
        >
          {/* Monochrome minimal geometric mark */}
          <svg
            width="18"
            height="18"
            viewBox="0 0 18 18"
            fill="none"
            xmlns="http://www.w3.org/2000/svg"
          >
            <path
              d="M9 1.5L15.5 5.25V12.75L9 16.5L2.5 12.75V5.25L9 1.5Z"
              stroke="#1F2933"
              strokeWidth="1.2"
              fill="none"
            />
            <path
              d="M9 4.2L12.9 6.45V11.55L9 13.8L5.1 11.55V6.45L9 4.2Z"
              stroke="#1F2933"
              strokeWidth="1.0"
              opacity="0.65"
              fill="none"
            />
          </svg>
        </div>

        <div className="min-w-0">
          <div
            data-testid="system-header-title"
            className="text-sm font-semibold text-slate-900"
          >
            VOS-10
          </div>
          <div
            data-testid="system-header-subtitle"
            className="text-xs text-slate-600"
          >
            Valuation Orchestration System
          </div>
        </div>
      </div>

      <div
        data-testid="system-context-line"
        className="mt-4 text-xs text-slate-600"
      >
        Industry: <span className="font-semibold">{industryLabel || "—"}</span> • Models: DCF, Trading Comps, Multiples • Human-controlled assumptions
      </div>

      <div className="mt-5 border-b border-slate-200" />
    </div>
  );
}
