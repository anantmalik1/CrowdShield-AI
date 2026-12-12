import React from 'react';
import { motion } from 'framer-motion';
import { AlertTriangle, Clock, ShieldCheck, Sparkles, TrendingUp, Activity } from 'lucide-react';
import { AnimatedNumber, HudCorners } from './HudPrimitives.jsx';

const LEVEL_STYLES = {
  LOW: {
    color: '#10B981',
    glow: 'rgba(16, 185, 129, 0.35)',
    bg: 'bg-emerald-500/15',
    border: 'border-emerald-500/40',
    text: 'text-emerald-300',
    label: 'LOW • LAMINAR FLOW',
    tone: 'emerald',
  },
  ELEVATED: {
    color: '#F59E0B',
    glow: 'rgba(245, 158, 11, 0.42)',
    bg: 'bg-amber-500/15',
    border: 'border-amber-500/45',
    text: 'text-amber-300',
    label: 'ELEVATED • MONITORING',
    tone: 'amber',
  },
  HIGH: {
    color: '#F97316',
    glow: 'rgba(249, 115, 22, 0.48)',
    bg: 'bg-orange-500/20',
    border: 'border-orange-500/50',
    text: 'text-orange-300',
    label: 'HIGH • TURBULENCE ALERT',
    tone: 'amber',
  },
  CRITICAL: {
    color: '#EF4444',
    glow: 'rgba(239, 68, 68, 0.58)',
    bg: 'bg-red-500/20',
    border: 'border-red-500/60',
    text: 'text-red-300',
    label: 'CRITICAL • CRUSH HAZARD',
    tone: 'red',
  },
};

function toFiniteNumber(value, fallback = 0) {
  const num = Number(value);
  return Number.isFinite(num) ? num : fallback;
}

function FactorBar({ label, value, weightLabel }) {
  const pct = Math.min(100, Math.max(0, toFiniteNumber(value, 0)));
  const barColor =
    pct >= 80
      ? 'bg-gradient-to-r from-red-500 to-rose-400 shadow-[0_0_10px_rgba(239,68,68,0.6)]'
      : pct >= 60
      ? 'bg-gradient-to-r from-orange-500 to-amber-400'
      : pct >= 35
      ? 'bg-gradient-to-r from-amber-400 to-yellow-300'
      : 'bg-gradient-to-r from-cyan-500 to-emerald-400';

  return (
    <div className="space-y-1.5">
      <div className="flex items-center justify-between text-xs sm:text-sm">
        <span className="text-slate-200 font-medium">{label}</span>
        <span className="font-mono tabular-nums text-slate-300">
          <span className="text-white font-bold">
            <AnimatedNumber value={pct} decimals={1} suffix="%" />
          </span>
          <span className="ml-1.5 text-xs text-slate-400">({weightLabel})</span>
        </span>
      </div>
      <div className="h-2 w-full rounded-full bg-slate-800/90 overflow-hidden">
        <motion.div
          className={`h-full rounded-full ${barColor}`}
          initial={{ width: 0 }}
          animate={{ width: `${pct}%` }}
          transition={{ type: 'spring', stiffness: 130, damping: 20 }}
        />
      </div>
    </div>
  );
}

export default function RiskGauge({ telemetry }) {
  const score = toFiniteNumber(telemetry?.risk_score, 0);
  const level = telemetry?.risk_level || 'LOW';
  const style = LEVEL_STYLES[level] || LEVEL_STYLES.LOW;
  const breakdown = telemetry?.breakdown ?? {};
  const rawTtc = telemetry?.time_to_critical_min;
  const ttc = rawTtc != null && Number.isFinite(Number(rawTtc)) ? Number(rawTtc) : null;
  const predicted3m = toFiniteNumber(telemetry?.predicted_risk_3min, score);
  const slope = toFiniteNumber(telemetry?.risk_slope_per_min, 0);
  const earlyWarning = Boolean(telemetry?.early_warning);
  const suppressedReason = telemetry?.suppressed_reason;
  const persistence = toFiniteNumber(telemetry?.persistence_progress, 0);
  const tacticalRec = telemetry?.tactical_recommendation;
  const medicalEmergency = Boolean(telemetry?.medical_emergency);

  const clamped = Math.min(100, Math.max(0, score));
  const isHeartbeat = clamped >= 75 || level === 'CRITICAL';

  const radius = 86;
  const circumference = Math.PI * radius;
  const dashOffset = circumference * (1 - clamped / 100);
  const needleAngle = -90 + (clamped / 100) * 180;

  return (
    <motion.div
      animate={
        isHeartbeat
          ? {
              scale: [1, 1.012, 1, 1.02, 1],
              boxShadow: [
                '0 0 24px rgba(239,68,68,0.18)',
                '0 0 42px rgba(239,68,68,0.45)',
                '0 0 24px rgba(239,68,68,0.18)',
              ],
            }
          : { scale: 1 }
      }
      transition={
        isHeartbeat
          ? { duration: 1.35, repeat: Infinity, ease: 'easeInOut' }
          : { duration: 0.3 }
      }
      className={`relative rounded-xl border p-4 flex flex-col justify-between h-full hud-panel overflow-hidden ${
        isHeartbeat ? 'border-red-500/55' : 'border-cyan-500/25'
      }`}
    >
      <HudCorners tone={style.tone} />

      <div className="flex items-center justify-between gap-2 pb-2.5 border-b border-slate-800/80">
        <div>
          <h2 className="text-sm font-bold uppercase tracking-wider text-cyan-200">
            Predictive Risk Engine
          </h2>
          <p className="text-xs text-slate-300">15s Sliding Window + Synergy Model</p>
        </div>
        <motion.span
          key={level}
          initial={{ scale: 0.9, opacity: 0.7 }}
          animate={{ scale: 1, opacity: 1 }}
          className={`inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-mono font-bold border ${style.bg} ${style.border} ${style.text}`}
        >
          <span
            className={`w-2 h-2 rounded-full ${
              level === 'CRITICAL' || level === 'HIGH' || isHeartbeat ? 'animate-ping' : ''
            }`}
            style={{ backgroundColor: style.color }}
          />
          {level}
        </motion.span>
      </div>

      {/* 3D-Style Multi-Ring Kinetic Radial Gauge */}
      <div className="relative flex flex-col items-center justify-center pt-2 pb-2" style={{ perspective: '700px' }}>
        <div
          className="relative w-full max-w-[255px] flex items-center justify-center"
          style={{ transform: 'rotateX(10deg)' }}
        >
          <div
            aria-hidden="true"
            className="pointer-events-none absolute inset-4 rounded-full blur-2xl opacity-45 transition-colors duration-500"
            style={{ background: `radial-gradient(circle, ${style.glow}, transparent 70%)` }}
          />

          <svg viewBox="0 0 240 140" className="w-full overflow-visible">
            <defs>
              <filter id="neonGlow" x="-20%" y="-20%" width="140%" height="140%">
                <feGaussianBlur stdDeviation="2.5" result="blur" />
                <feMerge>
                  <feMergeNode in="blur" />
                  <feMergeNode in="SourceGraphic" />
                </feMerge>
              </filter>
            </defs>

            <motion.path
              d="M 18 114 A 102 102 0 0 1 222 114"
              fill="none"
              stroke="rgba(34,211,238,0.24)"
              strokeWidth="2"
              strokeDasharray="4 6"
              animate={{ strokeDashoffset: [0, -20] }}
              transition={{ duration: 4, repeat: Infinity, ease: 'linear' }}
            />

            <path
              d="M 48 114 A 72 72 0 0 1 192 114"
              fill="none"
              stroke="rgba(148,163,184,0.2)"
              strokeWidth="2"
              strokeDasharray="2 8"
            />

            <path
              d="M 34 114 A 86 86 0 0 1 206 114"
              fill="none"
              stroke="#131E35"
              strokeWidth="12"
              strokeLinecap="round"
            />

            <motion.path
              d="M 34 114 A 86 86 0 0 1 206 114"
              fill="none"
              stroke={style.color}
              strokeWidth="12"
              strokeLinecap="round"
              strokeDasharray={circumference}
              initial={{ strokeDashoffset: circumference }}
              animate={{ strokeDashoffset: dashOffset }}
              transition={{ type: 'spring', stiffness: 90, damping: 18 }}
              filter="url(#neonGlow)"
            />

            <motion.g
              style={{ originX: '120px', originY: '114px' }}
              initial={{ rotate: -90 }}
              animate={{ rotate: needleAngle }}
              transition={{ type: 'spring', stiffness: 100, damping: 16 }}
            >
              <line
                x1="120"
                y1="114"
                x2="120"
                y2="34"
                stroke="#F8FAFC"
                strokeWidth="2.4"
                strokeLinecap="round"
              />
              <circle cx="120" cy="34" r="3.4" fill={style.color} />
              <circle cx="120" cy="114" r="5.5" fill="#0F172A" stroke={style.color} strokeWidth="2.5" />
            </motion.g>

            <text x="14" y="133" className="fill-slate-300 text-xs font-mono font-semibold">
              0%
            </text>
            <text x="108" y="10" className="fill-slate-300 text-xs font-mono font-semibold">
              50%
            </text>
            <text x="196" y="133" className="fill-slate-300 text-xs font-mono font-semibold">
              100%
            </text>
          </svg>
        </div>

        <div className="-mt-5 text-center">
          <div className="text-4xl sm:text-5xl font-bold font-mono tabular-nums tracking-tight text-white drop-shadow-[0_0_14px_rgba(34,211,238,0.28)]">
            <AnimatedNumber value={score} decimals={1} />
            <span className="text-xl text-slate-300 ml-0.5">%</span>
          </div>
          <div className={`text-xs font-mono font-bold mt-1 ${style.text}`}>{style.label}</div>
        </div>
      </div>

      {/* 2-5 Min Early Warning Forecast Box */}
      <div
        className={`mt-2 rounded-lg border p-3 transition-colors ${
          earlyWarning
            ? 'bg-orange-950/35 border-orange-500/45 shadow-[0_0_18px_rgba(249,115,22,0.16)]'
            : 'bg-[#070B17]/85 border-slate-800/80'
        }`}
      >
        <div className="flex items-center justify-between text-xs mb-2">
          <span className="inline-flex items-center gap-1.5 font-semibold text-slate-100">
            <TrendingUp className={`w-4 h-4 ${earlyWarning ? 'text-orange-400' : 'text-cyan-400'}`} />
            2–5 Min Predictive Forecast
          </span>
          <span
            className={`font-mono text-xs font-bold ${
              slope > 1.5 ? 'text-orange-300' : slope < -1.5 ? 'text-emerald-300' : 'text-slate-300'
            }`}
          >
            {slope >= 0 ? '+' : ''}
            <AnimatedNumber value={slope} decimals={1} suffix="%/min" />
          </span>
        </div>

        <div className="grid grid-cols-2 gap-2.5 text-xs">
          <div className="bg-[#0B1222]/90 rounded-lg px-3 py-2 border border-slate-800/80">
            <div className="text-xs text-slate-400 uppercase font-medium">+3m Projected</div>
            <div className="font-mono font-bold text-lg tabular-nums text-white mt-0.5">
              <AnimatedNumber value={predicted3m} decimals={1} suffix="%" />
            </div>
          </div>
          <div className="bg-[#0B1222]/90 rounded-lg px-3 py-2 border border-slate-800/80">
            <div className="text-xs text-slate-400 uppercase font-medium flex items-center gap-1">
              <Clock className="w-3.5 h-3.5" /> Est. TTC
            </div>
            <div
              className={`font-mono font-bold text-lg tabular-nums mt-0.5 ${
                ttc !== null && ttc <= 5.0 ? 'text-orange-300' : 'text-slate-200'
              }`}
            >
              {ttc !== null ? `${ttc.toFixed(1)} min` : 'Stable'}
            </div>
          </div>
        </div>

        {suppressedReason ? (
          <div className="mt-2 flex items-center gap-1.5 text-xs text-cyan-300 font-mono">
            <ShieldCheck className="w-4 h-4 shrink-0 text-cyan-400" />
            <span className="truncate" title={suppressedReason}>
              FP Filter: {suppressedReason}
            </span>
          </div>
        ) : persistence > 0 && persistence < 1 ? (
          <div className="mt-2 flex items-center gap-1.5 text-xs text-amber-300 font-mono">
            <Activity className="w-4 h-4 shrink-0" />
            <span>Verifying persistence: {Math.round(persistence * 100)}%</span>
          </div>
        ) : earlyWarning ? (
          <div className="mt-2 flex items-center gap-1.5 text-xs text-orange-300 font-semibold">
            <AlertTriangle className="w-4 h-4 shrink-0 text-orange-400" />
            <span>Early crush trajectory detected — prep crowd diversion</span>
          </div>
        ) : null}
      </div>

      {/* AI Tactical Action Recommendation Banner */}
      {tacticalRec && (
        <div
          className={`mt-2.5 rounded-lg border p-3 ${
            medicalEmergency
              ? 'bg-fuchsia-950/45 border-fuchsia-500/60 text-fuchsia-100'
              : level === 'CRITICAL'
              ? 'bg-red-950/45 border-red-500/50 text-red-100'
              : level === 'HIGH' || level === 'ELEVATED'
              ? 'bg-amber-950/35 border-amber-500/45 text-amber-100'
              : 'bg-cyan-950/25 border-cyan-500/30 text-slate-200'
          }`}
        >
          <div className="flex items-center gap-1.5 text-[11px] font-mono font-bold uppercase tracking-wider text-cyan-300 mb-1">
            <Sparkles className="w-3.5 h-3.5 text-cyan-400" />
            AI Tactical Action Advisor
          </div>
          <p className="text-xs leading-relaxed font-medium">{tacticalRec}</p>
        </div>
      )}

      {/* 5-Factor Physics Breakdown */}
      <div className="mt-3 pt-3 border-t border-slate-800/80 space-y-2.5">
        <FactorBar label="Crowd Density" value={breakdown.density_score} weightLabel="w=0.30" />
        <FactorBar label="Directional Entropy" value={breakdown.entropy_score} weightLabel="w=0.25" />
        <FactorBar label="Velocity Spike" value={breakdown.velocity_spike_score} weightLabel="w=0.20" />
        <FactorBar label="Radial Compression" value={breakdown.compression_score} weightLabel="w=0.15" />
        <FactorBar label="Zone Saturation" value={breakdown.zone_pressure_score} weightLabel="w=0.10" />
      </div>
    </motion.div>
  );
}
