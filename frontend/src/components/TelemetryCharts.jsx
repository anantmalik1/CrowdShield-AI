import React, { useMemo, useState } from 'react';
import { motion } from 'framer-motion';
import { Activity } from 'lucide-react';
import { HudCorners } from './HudPrimitives.jsx';

export default function TelemetryCharts({ history }) {
  const [hoverIdx, setHoverIdx] = useState(null);
  const [visibleSeries, setVisibleSeries] = useState({
    risk: true,
    velocity: true,
    entropy: true,
    density: true,
    compression: false,
  });

  const points = useMemo(() => {
    if (!Array.isArray(history) || history.length === 0) return [];
    return history.slice(-90);
  }, [history]);

  const width = 720;
  const height = 220;
  const pad = { top: 20, right: 18, bottom: 28, left: 42 };
  const plotW = width - pad.left - pad.right;
  const plotH = height - pad.top - pad.bottom;

  const getCoords = (accessor) => {
    if (points.length < 2) return [];
    return points.map((pt, idx) => {
      const x = pad.left + (idx / Math.max(1, points.length - 1)) * plotW;
      const raw = Number(accessor(pt));
      const val = Math.min(100, Math.max(0, Number.isFinite(raw) ? raw : 0));
      const y = pad.top + plotH - (val / 100) * plotH;
      return { x, y };
    });
  };

  const buildPath = (accessor) => {
    const coords = getCoords(accessor);
    if (coords.length < 2) return '';
    return coords.map((c, idx) => `${idx === 0 ? 'M' : 'L'} ${c.x.toFixed(1)} ${c.y.toFixed(1)}`).join(' ');
  };

  const buildArea = (accessor) => {
    if (points.length < 2) return '';
    const line = buildPath(accessor);
    const lastX = pad.left + plotW;
    const baseY = pad.top + plotH;
    return `${line} L ${lastX.toFixed(1)} ${baseY} L ${pad.left} ${baseY} Z`;
  };

  const riskPath = buildPath((p) => Number(p.risk_score ?? 0));
  const riskArea = buildArea((p) => Number(p.risk_score ?? 0));
  const velocityPath = buildPath((p) => Math.min(100, (Number(p.mean_speed_mps ?? 0) / 5.0) * 100));
  const velocityArea = buildArea((p) => Math.min(100, (Number(p.mean_speed_mps ?? 0) / 5.0) * 100));
  const entropyPath = buildPath((p) => Number(p.angular_entropy ?? 0) * 100);
  const densityPath = buildPath((p) => Math.min(100, (Number(p.density_ppm2 ?? 0) / 5.0) * 100));
  const compressionPath = buildPath((p) => Number(p.compression_score ?? 0));

  const yHigh = pad.top + plotH - (70 / 100) * plotH;
  const yCrit = pad.top + plotH - (85 / 100) * plotH;

  const activePoint = hoverIdx !== null && points[hoverIdx] ? points[hoverIdx] : points[points.length - 1];
  const latestRiskCoords = getCoords((p) => Number(p.risk_score ?? 0));
  const latestDot = latestRiskCoords[latestRiskCoords.length - 1];

  const toggle = (key) => setVisibleSeries((prev) => ({ ...prev, [key]: !prev[key] }));

  return (
    <div className="relative rounded-xl border border-cyan-500/25 p-4 flex flex-col justify-between hud-panel overflow-hidden">
      <HudCorners tone="cyan" />

      <div className="flex flex-wrap items-center justify-between gap-2 pb-3 border-b border-slate-800/80">
        <div className="flex items-center gap-2.5">
          <Activity className="w-4 h-4 text-cyan-400" />
          <div>
            <h2 className="text-sm font-bold uppercase tracking-wider text-cyan-200">
              Kinetic Velocity & Entropy Waveforms
            </h2>
            <p className="text-xs text-slate-300">
              Real-time sliding trend ({points.length} samples)
            </p>
          </div>
        </div>

        {/* Series Legend Toggles */}
        <div className="flex flex-wrap items-center gap-2 text-xs font-mono">
          <button
            type="button"
            onClick={() => toggle('risk')}
            className={`px-2.5 py-1 rounded border transition ${
              visibleSeries.risk
                ? 'border-cyan-500/50 bg-cyan-500/15 text-cyan-200'
                : 'border-slate-800 text-slate-400'
            }`}
          >
            ● Risk %
          </button>
          <button
            type="button"
            onClick={() => toggle('velocity')}
            className={`px-2.5 py-1 rounded border transition ${
              visibleSeries.velocity
                ? 'border-emerald-500/50 bg-emerald-500/15 text-emerald-200'
                : 'border-slate-800 text-slate-400'
            }`}
          >
            ● Velocity (/5 m/s)
          </button>
          <button
            type="button"
            onClick={() => toggle('entropy')}
            className={`px-2.5 py-1 rounded border transition ${
              visibleSeries.entropy
                ? 'border-amber-500/50 bg-amber-500/15 text-amber-200'
                : 'border-slate-800 text-slate-400'
            }`}
          >
            ● Entropy %
          </button>
          <button
            type="button"
            onClick={() => toggle('density')}
            className={`px-2.5 py-1 rounded border transition ${
              visibleSeries.density
                ? 'border-violet-500/50 bg-violet-500/15 text-violet-200'
                : 'border-slate-800 text-slate-400'
            }`}
          >
            ● Density
          </button>
          <button
            type="button"
            onClick={() => toggle('compression')}
            className={`px-2.5 py-1 rounded border transition ${
              visibleSeries.compression
                ? 'border-rose-500/50 bg-rose-500/15 text-rose-200'
                : 'border-slate-800 text-slate-400'
            }`}
          >
            ● Compression %
          </button>
        </div>
      </div>

      {/* Responsive SVG Telemetry Plot */}
      <div className="relative mt-2">
        <svg
          viewBox={`0 0 ${width} ${height}`}
          className="w-full h-52 select-none"
          onMouseLeave={() => setHoverIdx(null)}
          onMouseMove={(e) => {
            if (points.length < 2) return;
            const rect = e.currentTarget.getBoundingClientRect();
            const relX = ((e.clientX - rect.left) / (rect.width || 1)) * width;
            const norm = (relX - pad.left) / plotW;
            const idx = Math.round(Math.min(1, Math.max(0, norm)) * (points.length - 1));
            setHoverIdx(idx);
          }}
        >
          <defs>
            <linearGradient id="riskFillGrad" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="#22D3EE" stopOpacity="0.28" />
              <stop offset="100%" stopColor="#22D3EE" stopOpacity="0.01" />
            </linearGradient>
            <linearGradient id="velFillGrad" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="#10B981" stopOpacity="0.22" />
              <stop offset="100%" stopColor="#10B981" stopOpacity="0.01" />
            </linearGradient>
          </defs>

          {/* Horizontal Y grid */}
          {[0, 25, 50, 75, 100].map((val) => {
            const y = pad.top + plotH - (val / 100) * plotH;
            return (
              <g key={val}>
                <line x1={pad.left} y1={y} x2={pad.left + plotW} y2={y} stroke="#162238" strokeWidth="1" />
                <text x={pad.left - 8} y={y + 4} textAnchor="end" className="fill-slate-300 text-xs font-mono">
                  {val}
                </text>
              </g>
            );
          })}

          {/* Threshold reference lines */}
          <line
            x1={pad.left}
            y1={yHigh}
            x2={pad.left + plotW}
            y2={yHigh}
            stroke="#F97316"
            strokeOpacity="0.5"
            strokeDasharray="4 4"
          />
          <text x={pad.left + plotW - 4} y={yHigh - 4} textAnchor="end" className="fill-orange-300 text-[11px] font-mono font-semibold">
            HIGH (70%)
          </text>

          <line
            x1={pad.left}
            y1={yCrit}
            x2={pad.left + plotW}
            y2={yCrit}
            stroke="#EF4444"
            strokeOpacity="0.6"
            strokeDasharray="4 4"
          />
          <text x={pad.left + plotW - 4} y={yCrit - 4} textAnchor="end" className="fill-red-300 text-[11px] font-mono font-semibold">
            CRITICAL (85%)
          </text>

          {/* Waveform Areas & Paths */}
          {visibleSeries.velocity && velocityArea && <path d={velocityArea} fill="url(#velFillGrad)" />}
          {visibleSeries.risk && riskArea && <path d={riskArea} fill="url(#riskFillGrad)" />}
          {visibleSeries.compression && compressionPath && (
            <path d={compressionPath} fill="none" stroke="#FB7185" strokeWidth="1.8" strokeDasharray="3 2" />
          )}
          {visibleSeries.density && densityPath && (
            <path d={densityPath} fill="none" stroke="#A78BFA" strokeWidth="1.9" />
          )}
          {visibleSeries.velocity && velocityPath && (
            <path d={velocityPath} fill="none" stroke="#10B981" strokeWidth="2.1" />
          )}
          {visibleSeries.entropy && entropyPath && (
            <path d={entropyPath} fill="none" stroke="#FBBF24" strokeWidth="2.1" />
          )}
          {visibleSeries.risk && riskPath && (
            <path d={riskPath} fill="none" stroke="#22D3EE" strokeWidth="2.6" />
          )}

          {/* Pulsing latest live signal beacon */}
          {visibleSeries.risk && latestDot && (
            <g>
              <motion.circle
                cx={latestDot.x}
                cy={latestDot.y}
                r="6"
                fill="none"
                stroke="#22D3EE"
                strokeWidth="1.5"
                animate={{ r: [4, 10, 4], opacity: [0.85, 0.12, 0.85] }}
                transition={{ duration: 1.8, repeat: Infinity }}
              />
              <circle cx={latestDot.x} cy={latestDot.y} r="3.5" fill="#22D3EE" />
            </g>
          )}

          {hoverIdx !== null && points.length > 1 && (
            <line
              x1={pad.left + (hoverIdx / (points.length - 1)) * plotW}
              y1={pad.top}
              x2={pad.left + (hoverIdx / (points.length - 1)) * plotW}
              y2={pad.top + plotH}
              stroke="#38BDF8"
              strokeWidth="1"
              strokeDasharray="2 2"
            />
          )}
        </svg>

        {/* Live / Hovered Readout Strip */}
        {activePoint ? (
          <div className="mt-1.5 flex flex-wrap items-center justify-between gap-3 px-3 py-2 rounded-lg bg-[#060A16]/90 border border-cyan-500/25 text-xs font-mono tabular-nums">
            <span className="text-slate-300">
              {new Date((activePoint.timestamp || Date.now() / 1000) * 1000).toLocaleTimeString()}
            </span>
            <div className="flex flex-wrap items-center gap-4">
              <span className="text-cyan-300">
                RISK: <strong className="text-white">{Number(activePoint.risk_score ?? 0).toFixed(1)}%</strong>
              </span>
              <span className="text-emerald-300">
                VEL: <strong className="text-white">{Number(activePoint.mean_speed_mps ?? 0).toFixed(2)} m/s</strong>
              </span>
              <span className="text-amber-300">
                ENTROPY: <strong className="text-white">{(Number(activePoint.angular_entropy ?? 0) * 100).toFixed(1)}%</strong>
              </span>
              <span className="text-violet-300">
                DENSITY: <strong className="text-white">{Number(activePoint.density_ppm2 ?? 0).toFixed(2)} p/m²</strong>
              </span>
              <span className="text-slate-200">
                PAX: <strong className="text-white">{activePoint.person_count ?? 0}</strong>
              </span>
            </div>
          </div>
        ) : (
          <div className="text-center text-xs sm:text-sm text-slate-400 py-3 font-mono">
            Awaiting live telemetry waveform samples...
          </div>
        )}
      </div>
    </div>
  );
}
