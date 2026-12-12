import React from 'react';
import { motion } from 'framer-motion';
import { Layers, Users } from 'lucide-react';
import { AnimatedNumber, HudCorners } from './HudPrimitives.jsx';

const STATUS_BADGES = {
  NORMAL: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/40',
  WARNING: 'bg-amber-500/15 text-amber-300 border-amber-500/45 animate-pulse',
  CRITICAL: 'bg-red-500/20 text-red-300 border-red-500/60 animate-pulse',
};

export default function ZoneMatrix({ zones }) {
  const list = Array.isArray(zones) ? zones : [];

  return (
    <div className="relative rounded-xl border border-cyan-500/25 p-4 flex flex-col hud-panel overflow-hidden h-full">
      <HudCorners tone="cyan" />

      <div className="flex items-center justify-between pb-3 border-b border-slate-800/80">
        <div className="flex items-center gap-2.5">
          <Layers className="w-4 h-4 text-cyan-400" />
          <div>
            <h2 className="text-sm font-bold uppercase tracking-wider text-cyan-200">
              Polygon Zone Capacity & Fruin LOS
            </h2>
            <p className="text-xs text-slate-300">Spatial bottleneck density breakdown</p>
          </div>
        </div>
        <span className="text-xs font-mono font-semibold text-cyan-300">{list.length} zones active</span>
      </div>

      <div className="mt-3 space-y-3 flex-1">
        {list.length === 0 ? (
          <div className="text-xs sm:text-sm text-slate-400 py-8 text-center font-mono">
            Awaiting spatial zone telemetry from active camera...
          </div>
        ) : (
          list.map((z, idx) => {
            if (!z) return null;
            const occRatio = Number(z.occupancy_ratio ?? 0);
            const occPct = Math.min(100, Math.max(0, Math.round((Number.isFinite(occRatio) ? occRatio : 0) * 100)));
            const speedNum = Number(z.mean_speed_mps ?? 0);
            const densityNum = Number(z.density_ppm2 ?? 0);
            const status = z.status || 'NORMAL';
            const barColor =
              status === 'CRITICAL'
                ? 'bg-gradient-to-r from-red-600 to-rose-400 shadow-[0_0_10px_rgba(239,68,68,0.65)]'
                : status === 'WARNING'
                ? 'bg-gradient-to-r from-amber-500 to-yellow-300'
                : 'bg-gradient-to-r from-cyan-500 to-emerald-400';

            return (
              <motion.div
                key={z.zone_id || z.name || idx}
                layout
                className={`rounded-lg border p-3.5 space-y-2.5 bg-[#060B18]/90 transition-colors ${
                  status === 'CRITICAL'
                    ? 'border-red-500/50 shadow-[0_0_18px_rgba(239,68,68,0.18)]'
                    : status === 'WARNING'
                    ? 'border-amber-500/40'
                    : 'border-slate-800/80'
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <div className="min-w-0">
                    <div className="text-sm font-bold text-white truncate">{z.name || 'Zone'}</div>
                    <div className="text-xs font-mono text-slate-300 mt-0.5">
                      {z.area_sqm ?? 0} m² • Cap {z.capacity ?? 0} pax • Speed {(Number.isFinite(speedNum) ? speedNum : 0).toFixed(2)} m/s
                    </div>
                  </div>
                  <div className="flex items-center gap-1.5 shrink-0">
                    <span className="px-2.5 py-0.5 rounded bg-slate-800 text-slate-100 font-mono text-xs font-bold">
                      LOS-{z.los_grade || 'A'}
                    </span>
                    <span
                      className={`px-2.5 py-0.5 rounded border font-mono text-xs font-bold ${
                        STATUS_BADGES[status] || STATUS_BADGES.NORMAL
                      }`}
                    >
                      {status}
                    </span>
                  </div>
                </div>

                <div className="flex items-center justify-between text-sm font-mono tabular-nums">
                  <span className="inline-flex items-center gap-1.5 text-slate-200">
                    <Users className="w-4 h-4 text-cyan-400" />
                    <strong className="text-base text-white"><AnimatedNumber value={z.person_count ?? 0} /></strong>
                    <span className="text-slate-400">/ {z.capacity ?? 0} pax</span>
                  </span>
                  <span className="text-slate-200">
                    <strong className="text-base text-white"><AnimatedNumber value={Number.isFinite(densityNum) ? densityNum : 0} decimals={2} /></strong>{' '}
                    <span className="text-xs text-slate-400">p/m²</span>
                  </span>
                </div>

                <div className="h-2 w-full rounded-full bg-slate-800/90 overflow-hidden">
                  <motion.div
                    className={`h-full rounded-full ${barColor}`}
                    initial={{ width: 0 }}
                    animate={{ width: `${occPct}%` }}
                    transition={{ type: 'spring', stiffness: 120, damping: 20 }}
                  />
                </div>
              </motion.div>
            );
          })
        )}
      </div>
    </div>
  );
}
