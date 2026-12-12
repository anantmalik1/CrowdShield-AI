import React, { useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import { Bell, CheckCircle2, Eye, Send, ShieldAlert, Volume2, VolumeX, X } from 'lucide-react';
import { HudCorners } from './HudPrimitives.jsx';
import { apiUrl } from '../config/api.js';

const LEVEL_PILL = {
  CRITICAL: 'bg-red-500/20 text-red-200 border-red-500/55 shadow-[0_0_12px_rgba(239,68,68,0.28)]',
  HIGH: 'bg-orange-500/20 text-orange-200 border-orange-500/50',
  ELEVATED: 'bg-amber-500/20 text-amber-200 border-amber-500/45',
  LOW: 'bg-emerald-500/15 text-emerald-200 border-emerald-500/40',
};

export default function IncidentPanel({
  incidents,
  alertLogs,
  cooldowns,
  alertConfig,
  sirenArmed,
  sirenMuted,
  sirenActive,
  onToggleSiren,
  onAcknowledge,
}) {
  const [selectedIncident, setSelectedIncident] = useState(null);
  const [tab, setTab] = useState('incidents');
  const incidentList = Array.isArray(incidents) ? incidents : [];
  const logList = Array.isArray(alertLogs) ? alertLogs : [];
  const safeCooldowns = cooldowns && typeof cooldowns === 'object' ? cooldowns : {};

  const latestTelegramLog = logList.find((l) => String(l.channel || '').toLowerCase().includes('telegram'));
  const telegramConfigured = Boolean(alertConfig?.telegram_configured);
  const dispatchMode = alertConfig?.dispatch_mode || (telegramConfigured ? 'LIVE DISPATCH' : 'DRY_RUN');
  const telegramEnabled = alertConfig?.telegram_enabled ?? true;
  const telegramStatusLabel = !telegramEnabled
    ? 'TELEGRAM: OFF'
    : dispatchMode === 'LIVE DISPATCH'
    ? latestTelegramLog
      ? `LIVE • TG:${latestTelegramLog.status}`
      : 'LIVE DISPATCH READY'
    : 'DRY_RUN (LOCAL LOG)';
  const telegramBadgeCls = !telegramEnabled
    ? 'bg-slate-800/80 border-slate-700 text-slate-400'
    : dispatchMode === 'LIVE DISPATCH'
    ? 'bg-emerald-500/15 border-emerald-500/45 text-emerald-200'
    : 'bg-amber-500/15 border-amber-500/40 text-amber-200';

  return (
    <div className="relative rounded-xl border border-cyan-500/25 p-4 hud-panel overflow-hidden h-full flex flex-col">
      <HudCorners tone={sirenActive ? 'red' : 'cyan'} />

      <div className="flex flex-wrap items-center justify-between gap-2.5 pb-3 border-b border-slate-800/80">
        <div className="flex items-center gap-2.5">
          <ShieldAlert className={`w-5 h-5 ${sirenActive ? 'text-red-400 animate-pulse' : 'text-orange-400'}`} />
          <div>
            <h2 className="text-sm font-bold uppercase tracking-wider text-cyan-200">
              Live Incident Alert Feed & Telegram Dispatch
            </h2>
            <p className="text-xs text-slate-300">
              Real-time triggered hazards, annotated snapshots & Telegram/Twilio delivery log
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <span className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md border text-xs font-mono font-semibold ${telegramBadgeCls}`}>
            <Send className="w-3.5 h-3.5" />
            {telegramStatusLabel}
          </span>

          {typeof onToggleSiren === 'function' && (
            <button
              type="button"
              onClick={onToggleSiren}
              className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md border text-xs font-mono font-semibold transition ${
                sirenMuted
                  ? 'bg-slate-900/90 border-slate-700 text-slate-300 hover:text-white'
                  : sirenActive
                  ? 'bg-red-500/25 border-red-400/70 text-red-100 animate-pulse'
                  : 'bg-emerald-500/15 border-emerald-500/45 text-emerald-200 hover:bg-emerald-500/25'
              }`}
              title="Mute or unmute critical alert audio siren"
            >
              {sirenMuted ? <VolumeX className="w-3.5 h-3.5" /> : <Volume2 className="w-3.5 h-3.5" />}
              {sirenMuted
                ? 'Mute Siren'
                : sirenActive && sirenArmed
                ? 'SIREN ACTIVE'
                : sirenArmed
                ? 'Siren Armed (Live)'
                : 'Siren Ready'}
            </button>
          )}

          {Object.keys(safeCooldowns).length > 0 && (
            <span className="px-2.5 py-1 rounded-md bg-amber-500/15 border border-amber-500/40 text-xs font-mono text-amber-200">
              Cooldown:{' '}
              {Object.entries(safeCooldowns)
                .map(([cam, sec]) => `${cam} (${sec}s)`)
                .join(', ')}
            </span>
          )}

          <div className="inline-flex rounded-lg bg-[#060B18] border border-slate-800 p-0.5 text-xs font-medium">
            <button
              type="button"
              onClick={() => setTab('incidents')}
              className={`px-3 py-1 rounded-md transition ${
                tab === 'incidents' ? 'bg-cyan-500/20 text-cyan-200 border border-cyan-500/35' : 'text-slate-300 hover:text-white'
              }`}
            >
              Incidents ({incidentList.length})
            </button>
            <button
              type="button"
              onClick={() => setTab('alerts')}
              className={`px-3 py-1 rounded-md transition ${
                tab === 'alerts' ? 'bg-cyan-500/20 text-cyan-200 border border-cyan-500/35' : 'text-slate-300 hover:text-white'
              }`}
            >
              Dispatches ({logList.length})
            </button>
          </div>
        </div>
      </div>

      {tab === 'incidents' ? (
        <div className="mt-3 overflow-y-auto max-h-[320px] pr-1 space-y-2.5 flex-1">
          {incidentList.length === 0 ? (
            <div className="py-10 text-center text-xs sm:text-sm font-mono text-slate-400">
              No high-risk incidents logged yet. Select <strong className="text-cyan-300">Bottleneck Surge</strong> / <strong className="text-red-300">Stampede Crush Hazard</strong> in Feed / Scenario or click <strong className="text-orange-300">Test Alert</strong>.
            </div>
          ) : (
            <AnimatePresence initial={false}>
              {incidentList.map((inc) => {
                const isCrit = inc.risk_level === 'CRITICAL';
                const isMed =
                  String(inc.dominant_zone || '').includes('PERSON DOWN') ||
                  String(inc.advisory_message || '').includes('PERSON DOWN');
                return (
                  <motion.div
                    key={inc.id}
                    initial={{ opacity: 0, x: -14 }}
                    animate={{ opacity: 1, x: 0 }}
                    exit={{ opacity: 0, x: 14 }}
                    transition={{ duration: 0.25 }}
                    className={`rounded-lg border p-3 flex flex-wrap sm:flex-nowrap items-center justify-between gap-3 transition-colors ${
                      isMed
                        ? 'bg-fuchsia-950/40 border-fuchsia-500/65 shadow-[0_0_20px_rgba(217,70,239,0.22)]'
                        : isCrit
                        ? 'bg-red-950/30 border-red-500/45 shadow-[0_0_16px_rgba(239,68,68,0.16)]'
                        : 'bg-[#060B18]/90 border-slate-800/85 hover:border-cyan-500/35'
                    }`}
                  >
                    {/* Snapshot Thumbnail + Core Alert Details */}
                    <div className="flex items-center gap-3 min-w-0 flex-1">
                      {inc.snapshot_filename ? (
                        <button
                          type="button"
                          onClick={() => setSelectedIncident(inc)}
                          className="shrink-0 relative group rounded-md overflow-hidden border border-slate-700 hover:border-cyan-400 transition"
                          title="Click to inspect full snapshot"
                        >
                          <img
                            src={apiUrl(`/api/snapshots/${inc.snapshot_filename}`)}
                            alt={`Snapshot ${inc.id}`}
                            className="w-24 h-14 object-cover bg-black"
                          />
                          <span className="absolute inset-0 bg-black/45 opacity-0 group-hover:opacity-100 flex items-center justify-center transition">
                            <Eye className="w-4 h-4 text-cyan-300" />
                          </span>
                        </button>
                      ) : null}

                      <div className="min-w-0 space-y-1">
                        <div className="flex flex-wrap items-center gap-2">
                          <span
                            className={`inline-flex items-center px-2.5 py-0.5 rounded border font-mono text-xs font-bold ${
                              LEVEL_PILL[inc.risk_level] || LEVEL_PILL.HIGH
                            }`}
                          >
                            {Number(inc.risk_score ?? 0).toFixed(1)}% {inc.risk_level || 'HIGH'}
                          </span>
                          <span className="text-xs font-mono text-slate-300">
                            {inc.timestamp ? new Date(inc.timestamp * 1000).toLocaleTimeString() : '--'}
                          </span>
                          <span className="px-2 py-0.5 rounded bg-slate-800/90 border border-slate-700 text-xs font-mono text-cyan-200">
                            {inc.alert_status || 'LOCAL_LOG'}
                          </span>
                        </div>
                        <div className="text-sm font-semibold text-white truncate">
                          {inc.camera_name || inc.camera_id} • <span className="text-cyan-300">{inc.dominant_zone || inc.camera_id}</span>
                        </div>
                        <div className="text-xs font-mono text-slate-300">
                          {inc.person_count ?? 0} pax • {Number(inc.max_density_ppm2 ?? 0).toFixed(2)} p/m² • Entropy {Number(inc.angular_entropy ?? 0).toFixed(2)}
                        </div>
                      </div>
                    </div>

                    {/* Action Controls */}
                    <div className="flex items-center gap-2 shrink-0">
                      {inc.snapshot_filename && (
                        <button
                          type="button"
                          onClick={() => setSelectedIncident(inc)}
                          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs font-medium text-slate-100 transition"
                        >
                          <Eye className="w-3.5 h-3.5 text-cyan-400" /> Snapshot
                        </button>
                      )}
                      {inc.acknowledged ? (
                        <span className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg bg-emerald-500/10 border border-emerald-500/35 text-emerald-300 font-mono text-xs">
                          <CheckCircle2 className="w-3.5 h-3.5" /> Ack ({inc.acknowledged_by})
                        </span>
                      ) : (
                        <button
                          type="button"
                          onClick={() => onAcknowledge(inc.id)}
                          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-emerald-500/15 hover:bg-emerald-500/25 border border-emerald-500/45 text-xs font-semibold text-emerald-200 transition"
                        >
                          Acknowledge
                        </button>
                      )}
                    </div>
                  </motion.div>
                );
              })}
            </AnimatePresence>
          )}
        </div>
      ) : (
        <div className="mt-3 overflow-x-auto max-h-[320px] overflow-y-auto flex-1">
          {logList.length === 0 ? (
            <div className="py-10 text-center text-xs sm:text-sm font-mono text-slate-400">
              No outbound Telegram / Twilio dispatches recorded yet.
            </div>
          ) : (
            <table className="w-full text-left text-xs border-collapse">
              <thead>
                <tr className="border-b border-slate-800 text-xs font-mono uppercase text-slate-400">
                  <th className="py-2 pr-3">Sent At</th>
                  <th className="py-2 pr-3">Camera</th>
                  <th className="py-2 pr-3">Channel</th>
                  <th className="py-2 pr-3">Recipient</th>
                  <th className="py-2 pr-3">Status</th>
                  <th className="py-2">Detail</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60 font-mono text-xs">
                {logList.map((log) => (
                  <tr key={log.id} className="hover:bg-slate-800/25">
                    <td className="py-2.5 pr-3 text-slate-200 whitespace-nowrap">
                      {log.sent_at ? new Date(log.sent_at * 1000).toLocaleTimeString() : '--'}
                    </td>
                    <td className="py-2.5 pr-3 text-slate-100">{log.camera_id}</td>
                    <td className="py-2.5 pr-3 text-cyan-300 font-semibold">{log.channel}</td>
                    <td className="py-2.5 pr-3 text-slate-300">{log.recipient}</td>
                    <td className="py-2.5 pr-3">
                      <span
                        className={`px-2 py-0.5 rounded border font-semibold ${
                          log.status === 'SENT'
                            ? 'bg-emerald-500/15 text-emerald-200 border-emerald-500/35'
                            : log.status === 'DRY_RUN'
                            ? 'bg-amber-500/15 text-amber-200 border-amber-500/35'
                            : 'bg-red-500/15 text-red-200 border-red-500/35'
                        }`}
                      >
                        {log.status}
                      </span>
                    </td>
                    <td className="py-2.5 text-slate-300 truncate max-w-xs">{log.error_message || 'Delivered'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      )}

      {/* Animated Forensic Snapshot Inspection Modal */}
      <AnimatePresence>
        {selectedIncident && (
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 backdrop-blur-md p-4"
            onClick={() => setSelectedIncident(null)}
          >
            <motion.div
              initial={{ opacity: 0, scale: 0.94, y: 12 }}
              animate={{ opacity: 1, scale: 1, y: 0 }}
              exit={{ opacity: 0, scale: 0.94, y: 12 }}
              transition={{ type: 'spring', stiffness: 280, damping: 24 }}
              className="relative bg-[#091020] border border-cyan-500/45 rounded-xl max-w-3xl w-full overflow-hidden shadow-[0_0_50px_rgba(6,182,212,0.22)]"
              onClick={(e) => e.stopPropagation()}
            >
              <HudCorners tone={selectedIncident.risk_level === 'CRITICAL' ? 'red' : 'cyan'} />
              <div className="flex items-center justify-between px-4 py-3 border-b border-slate-800">
                <div className="flex items-center gap-2">
                  <Bell className="w-4 h-4 text-orange-400" />
                  <span className="text-sm font-bold text-white">
                    Incident #{selectedIncident.id} • {selectedIncident.camera_name}
                  </span>
                </div>
                <button
                  type="button"
                  onClick={() => setSelectedIncident(null)}
                  className="p-1.5 rounded hover:bg-slate-800 text-slate-300"
                >
                  <X className="w-4 h-4" />
                </button>
              </div>
              <div className="p-4 space-y-3">
                <img
                  src={apiUrl(`/api/snapshots/${selectedIncident.snapshot_filename}`)}
                  alt={`Incident ${selectedIncident.id} annotated snapshot`}
                  className="w-full rounded-lg border border-slate-800 bg-black"
                />
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5 text-xs font-mono">
                  <div className="bg-[#060B18] p-2.5 rounded border border-slate-800">
                    <div className="text-xs text-slate-400">RISK SCORE</div>
                    <div className="text-sm text-white font-bold mt-0.5">
                      {Number(selectedIncident.risk_score ?? 0).toFixed(1)}% ({selectedIncident.risk_level || 'HIGH'})
                    </div>
                  </div>
                  <div className="bg-[#060B18] p-2.5 rounded border border-slate-800">
                    <div className="text-xs text-slate-400">CROWD COUNT</div>
                    <div className="text-sm text-white font-bold mt-0.5">{selectedIncident.person_count ?? 0} pax</div>
                  </div>
                  <div className="bg-[#060B18] p-2.5 rounded border border-slate-800">
                    <div className="text-xs text-slate-400">PEAK DENSITY</div>
                    <div className="text-sm text-white font-bold mt-0.5">
                      {Number(selectedIncident.max_density_ppm2 ?? 0).toFixed(2)} p/m²
                    </div>
                  </div>
                  <div className="bg-[#060B18] p-2.5 rounded border border-slate-800">
                    <div className="text-xs text-slate-400">ANGULAR ENTROPY</div>
                    <div className="text-sm text-white font-bold mt-0.5">
                      {Number(selectedIncident.angular_entropy ?? 0).toFixed(3)}
                    </div>
                  </div>
                </div>
                <p className="text-xs sm:text-sm text-slate-200 bg-[#060B18] p-3 rounded border border-slate-800">
                  {selectedIncident.advisory_message}
                </p>
              </div>
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}
