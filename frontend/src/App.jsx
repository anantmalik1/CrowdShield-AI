import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import {
  Activity,
  AlertTriangle,
  ArrowLeftRight,
  BellRing,
  Box,
  Camera,
  CheckCircle2,
  Columns2,
  Cpu,
  Eye,
  FileDown,
  Flame,
  Gauge,
  Layers,
  Maximize2,
  Navigation,
  Settings2,
  Shield,
  ShieldCheck,
  Users,
  Video,
  Volume2,
  VolumeX,
  Wind,
} from 'lucide-react';
import RiskGauge from './components/RiskGauge.jsx';
import TelemetryCharts from './components/TelemetryCharts.jsx';
import ZoneMatrix from './components/ZoneMatrix.jsx';
import IncidentPanel from './components/IncidentPanel.jsx';
import SourceModal from './components/SourceModal.jsx';
import GuardSettingsModal from './components/GuardSettingsModal.jsx';
import ErrorBoundary from './components/ErrorBoundary.jsx';
import { apiUrl, wsUrl } from './config/api.js';
import SpatialCrowdTwin from './components/SpatialCrowdTwin.jsx';
import { AnimatedNumber, HudCorners, HudPanel } from './components/HudPrimitives.jsx';
import { useAlertSiren } from './hooks/useAlertSiren.js';

function safeNum(value, fallback = 0) {
  const n = Number(value);
  return Number.isFinite(n) ? n : fallback;
}

const DEFAULT_CAMERA_SLOTS = [
  { camera_id: 'cam_01', name: 'Central Concourse Gate A' },
  { camera_id: 'cam_02', name: 'Stadium South Gate 4' },
  { camera_id: 'cam_03', name: 'North Platform Overbridge' },
  { camera_id: 'cam_04', name: 'Main Exit Funnel B' },
];

function StatPill({ icon: Icon, label, valueNode, accent = 'text-cyan-400', glow = 'border-cyan-500/25' }) {
  return (
    <motion.div
      whileHover={{ y: -2 }}
      transition={{ duration: 0.18 }}
      className={`relative rounded-xl border ${glow} px-3.5 py-3 flex items-center gap-3 hud-panel overflow-hidden`}
    >
      <HudCorners tone="cyan" size="w-2 h-2" />
      <div className={`p-2 rounded-lg bg-slate-900/90 border border-slate-800 shrink-0 ${accent}`}>
        <Icon className="w-5 h-5" />
      </div>
      <div className="min-w-0">
        <div className="text-xs font-semibold uppercase tracking-wider text-slate-300 truncate">{label}</div>
        <div className="text-2xl xl:text-3xl font-mono font-bold tabular-nums text-white truncate leading-tight mt-0.5">
          {valueNode}
        </div>
      </div>
    </motion.div>
  );
}

function VisionFeedPanel({
  activeCam,
  telemetry,
  frameSrc,
  overlays,
  toggleOverlay,
  compact = false,
  onSwapFocus,
  isPrimary = false,
}) {
  const overlayButtons = [
    {
      key: 'draw_tracks',
      label: 'Bounding Boxes',
      short: 'Boxes',
      icon: Eye,
      activeCls: 'bg-emerald-500/20 border-emerald-400/55 text-emerald-200 shadow-[0_0_12px_rgba(16,185,129,0.25)]',
    },
    {
      key: 'draw_heatmap',
      label: 'Heatmap',
      short: 'Heat',
      icon: Flame,
      activeCls: 'bg-orange-500/20 border-orange-400/55 text-orange-200 shadow-[0_0_12px_rgba(249,115,22,0.25)]',
    },
    {
      key: 'draw_flow_vectors',
      label: 'Optical Flow Vectors',
      short: 'Flow',
      icon: Wind,
      activeCls: 'bg-cyan-500/20 border-cyan-400/55 text-cyan-200 shadow-[0_0_12px_rgba(34,211,238,0.25)]',
    },
    {
      key: 'draw_zones',
      label: 'Polygon Zones',
      short: 'Zones',
      icon: Layers,
      activeCls: 'bg-violet-500/20 border-violet-400/55 text-violet-200 shadow-[0_0_12px_rgba(167,139,250,0.25)]',
    },
  ];

  return (
    <div className="w-full h-full flex flex-col">
      <div className="flex flex-wrap items-center justify-between gap-2 pb-2 border-b border-cyan-500/20">
        <div className="flex items-center gap-2 min-w-0">
          <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded bg-red-500/15 border border-red-500/45 text-xs font-mono font-bold text-red-300">
            <span className="w-2 h-2 rounded-full bg-red-500 animate-pulse" /> LIVE AI VISION
          </span>
          {!compact && (
            <>
              <span className="text-sm font-bold text-white truncate">
                {telemetry?.camera_name || activeCam}
              </span>
              <span className="text-xs font-mono text-slate-300 hidden sm:inline">
                • {telemetry?.location || 'Monitoring Sector'}
              </span>
            </>
          )}
          {telemetry?.stream?.scenario && telemetry.stream.scenario !== 'live' && (
            <span className="px-2.5 py-0.5 rounded bg-cyan-500/15 border border-cyan-500/40 text-xs font-mono uppercase font-semibold text-cyan-200">
              {telemetry.stream.scenario}
            </span>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-1.5 text-xs font-mono">
          {!compact &&
            overlayButtons.map((btn) => {
              const Icon = btn.icon;
              const active = Boolean(overlays[btn.key]);
              return (
                <motion.button
                  key={btn.key}
                  type="button"
                  whileTap={{ scale: 0.94 }}
                  onClick={() => toggleOverlay(btn.key)}
                  className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded border transition ${
                    active
                      ? btn.activeCls
                      : 'bg-slate-900/80 border-slate-800 text-slate-400 hover:text-slate-200'
                  }`}
                >
                  <Icon className="w-3.5 h-3.5" /> {btn.label}
                </motion.button>
              );
            })}
          {typeof onSwapFocus === 'function' && (
            <button
              type="button"
              onClick={onSwapFocus}
              className="inline-flex items-center gap-1 px-2.5 py-1 rounded border border-cyan-500/40 bg-cyan-500/15 hover:bg-cyan-500/25 text-cyan-200 transition"
              title="Swap main focus with 3D Spatial Twin"
            >
              <Maximize2 className="w-3.5 h-3.5" /> {isPrimary ? 'Focus 3D' : 'Expand'}
            </button>
          )}
        </div>
      </div>

      <div
        className={`relative mt-2 rounded-lg overflow-hidden bg-[#03050C] border border-cyan-500/20 flex items-center justify-center ${
          compact ? 'aspect-video' : 'flex-1 min-h-[300px] aspect-video'
        }`}
      >
        {frameSrc ? (
          <img
            src={frameSrc}
            alt={`Live CrowdShield AI vision stream ${activeCam}`}
            className="w-full h-full object-contain"
          />
        ) : (
          <div className="text-center space-y-2 text-slate-300 font-mono text-xs p-4">
            <div className="w-7 h-7 border-2 border-cyan-500/40 border-t-cyan-400 rounded-full animate-spin mx-auto" />
            <p>Streaming CV pipeline ({activeCam})...</p>
          </div>
        )}

        <div className="pointer-events-none absolute bottom-2 left-2 px-2.5 py-1 rounded bg-[#050811]/85 backdrop-blur-sm border border-cyan-500/30 text-xs font-mono text-slate-200">
          ZONE: <strong className="text-white">{telemetry?.dominant_zone || 'Concourse'}</strong>
          {' • '}COUNTERFLOW: <strong className="text-cyan-300">{safeNum(telemetry?.motion?.counterflow_score, 0).toFixed(0)}%</strong>
        </div>
      </div>

      {compact && (
        <div className="mt-2 grid grid-cols-4 gap-1.5 text-xs font-mono">
          {overlayButtons.map((btn) => {
            const Icon = btn.icon;
            const active = Boolean(overlays[btn.key]);
            return (
              <motion.button
                key={btn.key}
                type="button"
                whileTap={{ scale: 0.94 }}
                onClick={() => toggleOverlay(btn.key)}
                className={`inline-flex items-center justify-center gap-1 px-1.5 py-1 rounded border transition ${
                  active
                    ? btn.activeCls
                    : 'bg-slate-900/80 border-slate-800 text-slate-400 hover:text-slate-200'
                }`}
                title={btn.label}
              >
                <Icon className="w-3 h-3" /> {btn.short}
              </motion.button>
            );
          })}
        </div>
      )}
    </div>
  );
}

export default function App() {
  const [cameras, setCameras] = useState([]);
  const [cameraTelemetryMap, setCameraTelemetryMap] = useState({});
  const [activeCam, setActiveCam] = useState('cam_01');
  const [frameSrc, setFrameSrc] = useState(null);
  const [telemetry, setTelemetry] = useState(null);
  const [wsConnected, setWsConnected] = useState(false);
  const [history, setHistory] = useState([]);
  const [incidents, setIncidents] = useState([]);
  const [alertLogs, setAlertLogs] = useState([]);
  const [cooldowns, setCooldowns] = useState({});
  const [alertConfig, setAlertConfig] = useState(null);
  const [criticalThreshold, setCriticalThreshold] = useState(85);
  const [sourceModalOpen, setSourceModalOpen] = useState(false);
  const [guardModalOpen, setGuardModalOpen] = useState(false);
  const [exportingPdf, setExportingPdf] = useState(false);
  const [toastMsg, setToastMsg] = useState(null);
  const [sirenArmed, setSirenArmed] = useState(false);
  const [sirenMuted, setSirenMuted] = useState(false);
  const [testAlarmActive, setTestAlarmActive] = useState(false);
  const [alarmAcked, setAlarmAcked] = useState(false);
  const [stageMode, setStageMode] = useState('twin');
  const [overlays, setOverlays] = useState({
    draw_heatmap: true,
    draw_flow_vectors: true,
    draw_tracks: true,
    draw_zones: true,
  });

  const wsRef = useRef(null);
  const overlaysRef = useRef(overlays);
  overlaysRef.current = overlays;

  // Evaluate critical threat & medical emergency across ALL 4 cameras simultaneously
  const criticalCameras = useMemo(() => {
    const entries = Object.values(cameraTelemetryMap);
    return entries.filter((tel) => {
      if (!tel) return false;
      const score = safeNum(tel.risk_score, 0);
      return Boolean(tel.medical_emergency) || tel.risk_level === 'CRITICAL' || score >= Math.min(criticalThreshold, 75);
    });
  }, [cameraTelemetryMap, criticalThreshold]);

  const medicalEmergencyActive = useMemo(
    () => Boolean(telemetry?.medical_emergency) || Object.values(cameraTelemetryMap).some((t) => Boolean(t?.medical_emergency)),
    [telemetry?.medical_emergency, cameraTelemetryMap]
  );

  // Reset acknowledged latch automatically once all cameras drop out of critical state
  useEffect(() => {
    if (criticalCameras.length === 0 && !testAlarmActive && alarmAcked) {
      setAlarmAcked(false);
    }
  }, [criticalCameras.length, testAlarmActive, alarmAcked]);

  const anyCriticalActive = (criticalCameras.length > 0 && !alarmAcked) || testAlarmActive;
  const { unlockAudio, playConfirmationChime } = useAlertSiren({
    active: anyCriticalActive,
    armed: sirenArmed,
    muted: sirenMuted,
  });

  const handleSirenToggle = () => {
    unlockAudio();
    if (!sirenArmed) {
      setSirenArmed(true);
      setSirenMuted(false);
      playConfirmationChime();
      showToast('Emergency audio siren ARMED (Live).');
      return;
    }
    if (sirenMuted) {
      setSirenMuted(false);
      playConfirmationChime();
      showToast('Emergency audio siren unmuted.');
    } else {
      setSirenMuted(true);
      setTestAlarmActive(false);
      showToast('Audio siren muted.');
    }
  };

  const showToast = useCallback((msg) => {
    setToastMsg(msg);
    setTimeout(() => setToastMsg(null), 4000);
  }, []);

  const fetchSystemData = useCallback(async () => {
    try {
      const [camRes, incRes, logRes, histRes, cfgRes] = await Promise.all([
        fetch(apiUrl('/api/cameras')),
        fetch(apiUrl('/api/incidents?limit=25')),
        fetch(apiUrl('/api/alerts/logs?limit=25')),
        fetch(apiUrl(`/api/telemetry/history?camera_id=${encodeURIComponent(activeCam)}&minutes=15&limit=90`)),
        fetch(apiUrl('/api/config')),
      ]);
      if (camRes.ok) {
        const camList = await camRes.json();
        setCameras(camList);
        if (Array.isArray(camList)) {
          setCameraTelemetryMap((prev) => {
            const next = { ...prev };
            for (const c of camList) {
              if (c?.camera_id && c?.telemetry) {
                next[c.camera_id] = c.telemetry;
              }
            }
            return next;
          });
          if (camList.length > 0 && !camList.some((c) => c.camera_id === activeCam)) {
            setActiveCam(camList[0].camera_id);
          }
        }
      }
      if (incRes.ok) {
        const data = await incRes.json();
        setIncidents(data.incidents || []);
      }
      if (logRes.ok) {
        const data = await logRes.json();
        setAlertLogs(data.logs || []);
        setCooldowns(data.cooldowns || {});
      }
      if (histRes.ok) {
        const data = await histRes.json();
        if (Array.isArray(data.series) && data.series.length > 0) {
          setHistory(data.series);
        }
      }
      if (cfgRes.ok) {
        const cfg = await cfgRes.json();
        if (cfg?.alerts) setAlertConfig(cfg.alerts);
        if (cfg?.risk_engine?.thresholds?.critical != null) {
          setCriticalThreshold(Number(cfg.risk_engine.thresholds.critical));
        }
      }
    } catch {
      // Backend still starting up
    }
  }, [activeCam]);

  useEffect(() => {
    fetchSystemData();
    const timer = setInterval(fetchSystemData, 3500);
    return () => clearInterval(timer);
  }, [fetchSystemData]);

  // Global telemetry WebSocket for all 4 camera risk indicator dots
  useEffect(() => {
    let closed = false;
    let reconnectTimer = null;
    let globalWs = null;

    const connectGlobal = () => {
      if (closed) return;
      globalWs = new WebSocket(wsUrl('/ws/telemetry'));
      globalWs.onmessage = (ev) => {
        try {
          const msg = JSON.parse(ev.data);
          const camsObj = msg?.data?.cameras;
          if (camsObj && typeof camsObj === 'object') {
            setCameraTelemetryMap((prev) => ({ ...prev, ...camsObj }));
          }
        } catch {
          // Ignore malformed message
        }
      };
      globalWs.onclose = () => {
        if (!closed) reconnectTimer = setTimeout(connectGlobal, 2000);
      };
      globalWs.onerror = () => globalWs?.close();
    };

    connectGlobal();
    return () => {
      closed = true;
      if (reconnectTimer) clearTimeout(reconnectTimer);
      if (globalWs) globalWs.close();
    };
  }, []);

  // Per-camera live frame & telemetry WebSocket
  useEffect(() => {
    let closed = false;
    let reconnectTimer = null;

    const connect = () => {
      if (closed) return;
      const streamSocketUrl = wsUrl(`/ws/stream/${encodeURIComponent(activeCam)}`);
      const ws = new WebSocket(streamSocketUrl);
      wsRef.current = ws;

      ws.onopen = () => {
        setWsConnected(true);
        ws.send(JSON.stringify({ action: 'set_overlays', ...overlaysRef.current }));
      };

      ws.onmessage = (event) => {
        try {
          const msg = JSON.parse(event.data);
          if (msg.frame_b64) {
            setFrameSrc(`data:image/jpeg;base64,${msg.frame_b64}`);
          }
          if (msg.telemetry) {
            const tel = msg.telemetry;
            setTelemetry(tel);
            setCameraTelemetryMap((prev) => ({ ...prev, [activeCam]: tel }));
            if (tel.overlays) {
              setOverlays((prev) => ({
                ...prev,
                draw_heatmap: Boolean(tel.overlays.draw_heatmap ?? prev.draw_heatmap),
                draw_flow_vectors: Boolean(tel.overlays.draw_flow_vectors ?? prev.draw_flow_vectors),
                draw_tracks: Boolean(tel.overlays.draw_tracks ?? prev.draw_tracks),
                draw_zones: Boolean(tel.overlays.draw_zones ?? prev.draw_zones),
              }));
            }
            setHistory((prev) => {
              const ts = safeNum(tel.timestamp, Date.now() / 1000);
              const nextPt = {
                timestamp: ts,
                risk_score: safeNum(tel.risk_score, 0),
                person_count: safeNum(tel.person_count, 0),
                density_ppm2: safeNum(tel.max_density_ppm2, 0),
                mean_speed_mps: safeNum(tel.motion?.mean_speed_mps, 0),
                angular_entropy: safeNum(tel.motion?.angular_entropy, 0),
                compression_score: safeNum(tel.motion?.compression_score, 0),
              };
              const last = prev[prev.length - 1];
              if (last && nextPt.timestamp - last.timestamp < 0.7) {
                return prev;
              }
              return [...prev.slice(-89), nextPt];
            });
          }
        } catch {
          // Ignore malformed WS message
        }
      };

      ws.onclose = () => {
        setWsConnected(false);
        if (!closed) {
          reconnectTimer = setTimeout(connect, 1500);
        }
      };

      ws.onerror = () => {
        ws.close();
      };
    };

    setHistory([]);
    setFrameSrc(null);
    fetch(apiUrl(`/api/cameras/${encodeURIComponent(activeCam)}/activate`), { method: 'POST' }).catch(() => {});
    connect();

    return () => {
      closed = true;
      if (reconnectTimer) clearTimeout(reconnectTimer);
      if (wsRef.current) wsRef.current.close();
    };
  }, [activeCam]);

  const toggleOverlay = async (key) => {
    const nextVal = !overlays[key];
    setOverlays((prev) => ({ ...prev, [key]: nextVal }));
    if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ action: 'set_overlays', [key]: nextVal }));
    } else {
      try {
        await fetch(apiUrl(`/api/cameras/${encodeURIComponent(activeCam)}/overlays`), {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ [key]: nextVal }),
        });
      } catch {
        showToast('Failed to update overlay setting.');
      }
    }
  };

  const handleTestAlert = async () => {
    unlockAudio();
    setSirenArmed(true);
    setSirenMuted(false);
    setAlarmAcked(false);
    setTestAlarmActive(true);
    try {
      const res = await fetch(apiUrl('/api/alerts/test'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ camera_id: activeCam }),
      });
      if (res.ok) {
        const data = await res.json();
        const outcomes = Array.isArray(data?.outcomes) ? data.outcomes : [];
        showToast(`Test Alert #${data.incident_id} triggered (${outcomes.map((o) => `${o.channel}:${o.status}`).join(', ')})`);
        fetchSystemData();
      } else {
        showToast('Test alert request failed.');
      }
    } catch {
      showToast('Backend unreachable while triggering test alert.');
    }
  };

  const handleExportPdf = async () => {
    setExportingPdf(true);
    try {
      const res = await fetch(apiUrl('/api/reports/export-pdf'));
      if (!res.ok) {
        showToast('Failed to generate PDF audit report.');
        return;
      }
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      const stamp = new Date().toISOString().slice(0, 19).replace(/[:T]/g, '-');
      a.download = `crowdshield_audit_report_${stamp}.pdf`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
      showToast('Exported CrowdShield AI Safety & Incident Audit PDF.');
    } catch {
      showToast('Error exporting PDF audit report.');
    } finally {
      setExportingPdf(false);
    }
  };

  const handleAcknowledgeAlarm = () => {
    setTestAlarmActive(false);
    setAlarmAcked(true);
    showToast('Active alarm acknowledged & siren silenced.');
  };

  const handleAcknowledgeIncident = async (incidentId) => {
    setTestAlarmActive(false);
    setAlarmAcked(true);
    try {
      const res = await fetch(apiUrl(`/api/incidents/${incidentId}/acknowledge`), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ operator: 'SOC Lead' }),
      });
      if (res.ok) {
        showToast(`Incident #${incidentId} acknowledged — alarm silenced.`);
        fetchSystemData();
      }
    } catch {
      showToast('Failed to acknowledge incident.');
    }
  };

  const handleSwitchSource = async (camId, source) => {
    try {
      const res = await fetch(apiUrl(`/api/cameras/${encodeURIComponent(camId)}/source`), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ source }),
      });
      if (res.ok) {
        showToast(`Switched ${camId} stream source.`);
        fetchSystemData();
      }
    } catch {
      showToast(`Failed to switch ${camId} stream source.`);
    }
  };

  const handleSelectScenario = async (camId, scenario) => {
    unlockAudio();
    if (!sirenArmed) setSirenArmed(true);
    setAlarmAcked(false);
    try {
      const res = await fetch(apiUrl('/api/simulation/scenario'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ camera_id: camId, scenario }),
      });
      if (res.ok) {
        showToast(`Scenario switched to '${scenario}' on ${camId}.`);
        fetchSystemData();
      } else {
        showToast(`Scenario switch failed for ${camId}.`);
      }
    } catch {
      showToast(`Failed to switch scenario to '${scenario}'.`);
    }
  };

  const handleUploadVideos = async (camId, fileList) => {
    try {
      const form = new FormData();
      for (const f of fileList) {
        form.append('files', f);
      }
      const res = await fetch(
        apiUrl(`/api/videos/upload?camera_id=${encodeURIComponent(camId)}&auto_assign=true`),
        {
          method: 'POST',
          body: form,
        }
      );
      if (res.ok) {
        const data = await res.json();
        showToast(`Uploaded ${data.count || fileList.length} video(s) — streaming ${data.filename} on ${camId}.`);
        fetchSystemData();
        return data;
      }
      showToast('Failed to upload video file(s).');
      return null;
    } catch {
      showToast('Upload error while sending video file(s).');
      return null;
    }
  };

  const activeCameraObj = useMemo(
    () => (Array.isArray(cameras) ? cameras.find((c) => c.camera_id === activeCam) : null) || null,
    [cameras, activeCam]
  );

  const cameraList = Array.isArray(cameras) && cameras.length > 0 ? cameras : DEFAULT_CAMERA_SLOTS;
  const riskLevel = telemetry?.risk_level || 'LOW';
  const isCritical = riskLevel === 'CRITICAL';
  const isHigh = riskLevel === 'HIGH';
  const earlyWarning = Boolean(telemetry?.early_warning);
  const stageTone = isCritical || anyCriticalActive ? 'red' : isHigh ? 'amber' : 'cyan';
  const swapFocus = () => setStageMode((m) => (m === 'cctv' ? 'twin' : 'cctv'));
  const isLiveDispatch = alertConfig?.dispatch_mode === 'LIVE DISPATCH';

  return (
    <div className="min-h-screen hud-grid-bg text-slate-100 flex flex-col text-sm">
      {/* Top Tactical Command Bar */}
      <header className="sticky top-0 z-30 border-b border-cyan-500/25 bg-[#050811]/90 backdrop-blur-xl shadow-[0_4px_30px_rgba(0,0,0,0.45)]">
        <div className="max-w-[1720px] mx-auto px-4 py-2.5 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="relative w-10 h-10 rounded-xl bg-gradient-to-br from-cyan-500/25 via-blue-600/20 to-emerald-500/15 border border-cyan-400/45 flex items-center justify-center shadow-[0_0_20px_rgba(6,182,212,0.25)]">
              <Shield className="w-5 h-5 text-cyan-300" />
            </div>
            <div>
              <div className="flex items-center gap-2.5">
                <h1 className="text-base sm:text-lg font-bold tracking-wider text-white">
                  CROWDSHIELD AI <span className="text-cyan-400 font-mono text-xs font-bold">3D HUD</span>
                </h1>
                <span className="hidden sm:inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-mono font-semibold bg-emerald-500/15 text-emerald-200 border border-emerald-500/40">
                  <span className={`w-2 h-2 rounded-full ${wsConnected ? 'bg-emerald-400 animate-ping' : 'bg-amber-400'}`} />
                  {wsConnected ? 'LIVE TELEMETRY' : 'SYNCING'}
                </span>
              </div>
              <p className="text-xs text-slate-300">
                4-Camera Spatial Digital Twin • Stampede Command Center
              </p>
            </div>
          </div>

          {/* 4 Camera Tabs with Live Risk Indicator Dots */}
          <div className="flex flex-wrap items-center gap-2">
            <div className="inline-flex flex-wrap rounded-lg bg-[#080F20]/90 border border-slate-800 p-0.5 gap-0.5">
              {cameraList.map((cam, idx) => {
                const camTel = cameraTelemetryMap[cam.camera_id];
                const camLevel = camTel?.risk_level || 'LOW';
                const camScore = safeNum(camTel?.risk_score, 0);
                const dotClass =
                  camLevel === 'CRITICAL' || camScore >= Math.min(criticalThreshold, 75)
                    ? 'bg-red-500 shadow-[0_0_8px_#ef4444] animate-ping'
                    : camLevel === 'HIGH' || camLevel === 'ELEVATED'
                    ? 'bg-amber-400 shadow-[0_0_8px_#f59e0b]'
                    : 'bg-emerald-400 shadow-[0_0_6px_#10b981]';

                return (
                  <button
                    key={cam.camera_id}
                    type="button"
                    onClick={() => setActiveCam(cam.camera_id)}
                    className={`inline-flex items-center gap-2 px-2.5 py-1.5 rounded-md text-xs font-medium transition ${
                      activeCam === cam.camera_id
                        ? 'bg-cyan-500/20 text-white border border-cyan-400/50 shadow-[0_0_12px_rgba(6,182,212,0.2)]'
                        : 'text-slate-300 hover:text-white border border-transparent'
                    }`}
                    title={`${cam.name} • Risk ${camScore.toFixed(1)}% (${camLevel})`}
                  >
                    <span className={`w-2 h-2 rounded-full shrink-0 ${dotClass}`} />
                    <Camera className="w-3.5 h-3.5 text-cyan-400 shrink-0" />
                    <span className="hidden xl:inline">{cam.name}</span>
                    <span className="xl:hidden font-mono">C{idx + 1}</span>
                    <span className="font-mono text-[11px] text-slate-300">{camScore.toFixed(0)}%</span>
                  </button>
                );
              })}
            </div>

            {/* Stage Mode Switcher */}
            <div className="inline-flex rounded-lg bg-[#080F20]/90 border border-slate-800 p-0.5 text-xs font-mono">
              <button
                type="button"
                onClick={() => setStageMode('twin')}
                className={`inline-flex items-center gap-1 px-2.5 py-1.5 rounded-md transition ${
                  stageMode === 'twin'
                    ? 'bg-cyan-500/20 text-cyan-100 border border-cyan-400/45'
                    : 'text-slate-300 hover:text-white'
                }`}
              >
                <Box className="w-3.5 h-3.5" /> 3D Twin
              </button>
              <button
                type="button"
                onClick={() => setStageMode('split')}
                className={`inline-flex items-center gap-1 px-2.5 py-1.5 rounded-md transition ${
                  stageMode === 'split'
                    ? 'bg-cyan-500/20 text-cyan-100 border border-cyan-400/45'
                    : 'text-slate-300 hover:text-white'
                }`}
              >
                <Columns2 className="w-3.5 h-3.5" /> Split
              </button>
              <button
                type="button"
                onClick={() => setStageMode('cctv')}
                className={`inline-flex items-center gap-1 px-2.5 py-1.5 rounded-md transition ${
                  stageMode === 'cctv'
                    ? 'bg-cyan-500/20 text-cyan-100 border border-cyan-400/45'
                    : 'text-slate-300 hover:text-white'
                }`}
              >
                <Video className="w-3.5 h-3.5" /> CCTV
              </button>
              <button
                type="button"
                onClick={swapFocus}
                className="inline-flex items-center gap-1 px-2 py-1.5 rounded-md text-cyan-300 hover:bg-cyan-500/10 transition"
                title="Swap focus between 3D Twin and Live CCTV"
              >
                <ArrowLeftRight className="w-3.5 h-3.5" />
              </button>
            </div>

            {/* Audio Siren Arm / Mute Toggle */}
            <button
              type="button"
              onClick={handleSirenToggle}
              className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border text-xs font-semibold transition ${
                sirenMuted
                  ? 'bg-[#080F20]/90 border-slate-700 text-slate-300 hover:text-white'
                  : anyCriticalActive && sirenArmed
                  ? 'bg-red-500/30 border-red-400 text-white animate-pulse shadow-[0_0_20px_rgba(239,68,68,0.5)]'
                  : sirenArmed
                  ? 'bg-emerald-500/20 border-emerald-400/55 text-emerald-200 hover:bg-emerald-500/30'
                  : 'bg-cyan-500/15 border-cyan-500/45 text-cyan-200 hover:bg-cyan-500/25'
              }`}
              title="Click to arm/unlock Web Audio siren or mute active emergency alarm"
            >
              {sirenMuted ? <VolumeX className="w-4 h-4" /> : <Volume2 className="w-4 h-4" />}
              {sirenMuted
                ? 'Siren Muted'
                : anyCriticalActive && sirenArmed
                ? 'Mute Siren'
                : sirenArmed
                ? 'Siren Armed (Live)'
                : 'Siren Ready'}
            </button>

            <button
              type="button"
              onClick={() => setSourceModalOpen(true)}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#080F20]/90 hover:bg-slate-800 border border-cyan-500/35 text-xs font-medium text-slate-100 transition"
            >
              <Settings2 className="w-4 h-4 text-cyan-400" />
              Feed / Scenario
            </button>

            <button
              type="button"
              onClick={handleTestAlert}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-orange-500/20 hover:bg-orange-500/30 border border-orange-500/50 text-xs font-semibold text-orange-200 transition shadow-[0_0_16px_rgba(249,115,22,0.18)]"
            >
              <BellRing className="w-4 h-4" />
              Test Alert
            </button>

            <button
              type="button"
              onClick={() => setGuardModalOpen(true)}
              className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border text-xs font-semibold transition ${
                isLiveDispatch
                  ? 'bg-emerald-500/15 hover:bg-emerald-500/25 border-emerald-500/50 text-emerald-200'
                  : 'bg-cyan-500/15 hover:bg-cyan-500/25 border-cyan-500/45 text-cyan-200'
              }`}
              title="Configure guard phone, Telegram Bot Token & Chat ID without editing .env"
            >
              <ShieldCheck className="w-4 h-4" />
              Guard Alert Setup
              <span
                className={`w-2 h-2 rounded-full ${isLiveDispatch ? 'bg-emerald-400' : 'bg-amber-400'}`}
              />
            </button>

            <button
              type="button"
              onClick={handleExportPdf}
              disabled={exportingPdf}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-900/90 hover:bg-slate-800 border border-cyan-500/35 text-xs font-semibold text-cyan-200 transition disabled:opacity-60"
              title="Download executive shift safety & incident audit PDF report"
            >
              <FileDown className="w-4 h-4 text-cyan-400" />
              {exportingPdf ? 'Exporting...' : 'Export PDF Report'}
            </button>
          </div>
        </div>
      </header>

      {/* Toast Feedback */}
      <AnimatePresence>
        {toastMsg && (
          <motion.div
            initial={{ opacity: 0, y: 18, scale: 0.96 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: 12, scale: 0.96 }}
            className="fixed bottom-4 right-4 z-50 px-4 py-2.5 rounded-lg bg-[#091224]/95 backdrop-blur-md border border-cyan-400/55 text-xs sm:text-sm font-mono text-cyan-100 shadow-[0_0_24px_rgba(6,182,212,0.35)]"
          >
            {toastMsg}
          </motion.div>
        )}
      </AnimatePresence>

      {/* Main Command Center Content */}
      <main className="flex-1 max-w-[1720px] w-full mx-auto p-4 space-y-4">
        {/* Global Multi-Camera Critical Alarm / Early Warning Banner */}
        <AnimatePresence>
          {(anyCriticalActive || isCritical || isHigh || earlyWarning) && (
            <motion.div
              initial={{ opacity: 0, y: -10 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -10 }}
              className={`relative rounded-xl border px-4 py-3 flex flex-wrap items-center justify-between gap-3 backdrop-blur-xl ${
                anyCriticalActive || isCritical
                  ? 'bg-red-950/65 border-red-500/75 text-red-50 shadow-[0_0_32px_rgba(239,68,68,0.35)]'
                  : 'bg-orange-950/50 border-orange-500/60 text-orange-50 shadow-[0_0_24px_rgba(249,115,22,0.2)]'
              }`}
            >
              <HudCorners tone={anyCriticalActive || isCritical ? 'red' : 'amber'} />
              <div className="flex items-center gap-3">
                <AlertTriangle
                  className={`w-5 h-5 shrink-0 ${
                    anyCriticalActive || isCritical ? 'text-red-400 animate-ping' : 'text-orange-400'
                  }`}
                />
                <div>
                  <div className="text-xs sm:text-sm font-mono font-bold uppercase tracking-wider">
                    {testAlarmActive
                      ? 'EMERGENCY SIREN ACTIVE • TEST ALERT DISPATCHED'
                      : medicalEmergencyActive
                      ? 'MEDICAL EMERGENCY: PERSON DOWN DETECTED'
                      : criticalCameras.length > 0
                      ? `CRITICAL HAZARD ON ${criticalCameras.map((c) => c.camera_id.toUpperCase()).join(', ')}`
                      : isHigh
                      ? 'HIGH CROWD TURBULENCE ALERT'
                      : 'PREDICTIVE EARLY WARNING (2–5 MIN LEAD WINDOW)'}
                  </div>
                  <div className="text-xs sm:text-sm text-slate-100 mt-0.5">
                    {telemetry?.tactical_recommendation || telemetry?.advisory_message || 'Immediate crowd diversion recommended.'}
                  </div>
                </div>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                {telemetry?.time_to_critical_min != null && Number.isFinite(Number(telemetry.time_to_critical_min)) && (
                  <div className="px-3 py-1.5 rounded-lg bg-black/50 border border-white/20 font-mono text-xs sm:text-sm">
                    EST. TTC: <strong className="text-white">{Number(telemetry.time_to_critical_min).toFixed(1)} min</strong>
                  </div>
                )}
                {anyCriticalActive && (
                  <button
                    type="button"
                    onClick={handleAcknowledgeAlarm}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-emerald-500 hover:bg-emerald-400 text-slate-950 font-bold text-xs transition"
                  >
                    <CheckCircle2 className="w-4 h-4" /> Acknowledge & Silence
                  </button>
                )}
              </div>
            </motion.div>
          )}
        </AnimatePresence>

        {/* Top Rolling Kinetic Telemetry Strip */}
        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
          <StatPill
            icon={Users}
            label="Detected Crowd"
            valueNode={
              <>
                <AnimatedNumber value={safeNum(telemetry?.person_count, 0)} />
                <span className="text-sm font-semibold text-cyan-300 ml-1">pax</span>
              </>
            }
          />
          <StatPill
            icon={Gauge}
            label="Peak Zone Density"
            valueNode={
              <>
                <AnimatedNumber value={safeNum(telemetry?.max_density_ppm2, 0)} decimals={2} />
                <span className="text-sm font-semibold text-violet-300 ml-1">p/m²</span>
              </>
            }
            accent="text-violet-400"
          />
          <StatPill
            icon={Wind}
            label="Angular Entropy"
            valueNode={
              <>
                <AnimatedNumber value={safeNum(telemetry?.motion?.angular_entropy, 0) * 100} decimals={1} />
                <span className="text-sm font-semibold text-amber-300 ml-0.5">%</span>
              </>
            }
            accent="text-amber-400"
          />
          <StatPill
            icon={Navigation}
            label="Flow Velocity (P95)"
            valueNode={
              <>
                <AnimatedNumber value={safeNum(telemetry?.motion?.p95_speed_mps, 0)} decimals={2} />
                <span className="text-sm font-semibold text-emerald-300 ml-1">m/s</span>
              </>
            }
            accent="text-emerald-400"
          />
          <StatPill
            icon={Activity}
            label="Pipeline Speed"
            valueNode={
              <>
                <AnimatedNumber value={safeNum(telemetry?.fps, 0)} decimals={1} />
                <span className="text-xs font-semibold text-cyan-300 ml-1">
                  FPS • {safeNum(telemetry?.inference_ms, 0).toFixed(0)}ms
                </span>
              </>
            }
            accent="text-cyan-400"
          />
          <StatPill
            icon={Cpu}
            label="Detector Engine"
            valueNode={<span className="text-lg xl:text-xl">{telemetry?.detector_backend || 'initializing'}</span>}
            accent="text-sky-400"
          />
        </div>

        {/* Primary Stage: 3D Spatial Twin + Split/PiP Live AI Vision Feed (8 cols) + Radial Risk Gauge (4 cols) */}
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-stretch">
          <div className="lg:col-span-8 flex flex-col gap-4">
            {stageMode === 'split' ? (
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4 h-full">
                <motion.div layout transition={{ type: 'spring', stiffness: 220, damping: 24 }} className="h-full">
                  <HudPanel tone={stageTone} scanline className="p-3.5 h-full">
                    <SpatialCrowdTwin
                      telemetry={telemetry}
                      activeCamera={activeCameraObj}
                      onToggleFocus={() => setStageMode('twin')}
                      isPrimary
                    />
                  </HudPanel>
                </motion.div>
                <motion.div layout transition={{ type: 'spring', stiffness: 220, damping: 24 }} className="h-full">
                  <HudPanel tone="cyan" scanline className="p-3.5 h-full">
                    <VisionFeedPanel
                      activeCam={activeCam}
                      telemetry={telemetry}
                      frameSrc={frameSrc}
                      overlays={overlays}
                      toggleOverlay={toggleOverlay}
                      onSwapFocus={() => setStageMode('cctv')}
                      isPrimary
                    />
                  </HudPanel>
                </motion.div>
              </div>
            ) : (
              <div className="relative h-full">
                <HudPanel tone={stageTone} scanline className="p-3.5 h-full min-h-[450px]">
                  <motion.div
                    key={stageMode}
                    layout
                    initial={{ opacity: 0.88 }}
                    animate={{ opacity: 1 }}
                    transition={{ duration: 0.28 }}
                    className="h-full"
                  >
                    {stageMode === 'twin' ? (
                      <SpatialCrowdTwin
                        telemetry={telemetry}
                        activeCamera={activeCameraObj}
                        onToggleFocus={swapFocus}
                        isPrimary
                      />
                    ) : (
                      <VisionFeedPanel
                        activeCam={activeCam}
                        telemetry={telemetry}
                        frameSrc={frameSrc}
                        overlays={overlays}
                        toggleOverlay={toggleOverlay}
                        onSwapFocus={swapFocus}
                        isPrimary
                      />
                    )}
                  </motion.div>
                </HudPanel>

                {/* Picture-in-Picture Dock */}
                <motion.div
                  layout
                  transition={{ type: 'spring', stiffness: 240, damping: 26 }}
                  className="mt-3 lg:mt-0 lg:absolute lg:bottom-4 lg:right-4 lg:w-[320px] xl:w-[360px] z-20"
                >
                  <HudPanel tone="cyan" className="p-2.5 shadow-[0_14px_45px_rgba(0,0,0,0.75)]">
                    {stageMode === 'twin' ? (
                      <VisionFeedPanel
                        activeCam={activeCam}
                        telemetry={telemetry}
                        frameSrc={frameSrc}
                        overlays={overlays}
                        toggleOverlay={toggleOverlay}
                        compact
                        onSwapFocus={swapFocus}
                        isPrimary={false}
                      />
                    ) : (
                      <SpatialCrowdTwin
                        telemetry={telemetry}
                        activeCamera={activeCameraObj}
                        compact
                        onToggleFocus={swapFocus}
                        isPrimary={false}
                      />
                    )}
                  </HudPanel>
                </motion.div>
              </div>
            )}
          </div>

          <div className="lg:col-span-4">
            <ErrorBoundary compact title="Risk Gauge Error">
              <RiskGauge telemetry={telemetry} />
            </ErrorBoundary>
          </div>
        </div>

        {/* Main Viewport Row 3: Live Incident Alert Feed + Telegram Dispatch Status (7 cols) & Zone Matrix (5 cols) */}
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-stretch">
          <div className="lg:col-span-7">
            <ErrorBoundary compact title="Incident Panel Error">
              <IncidentPanel
                incidents={incidents}
                alertLogs={alertLogs}
                cooldowns={cooldowns}
                alertConfig={alertConfig}
                sirenArmed={sirenArmed}
                sirenMuted={sirenMuted}
                sirenActive={anyCriticalActive}
                onToggleSiren={handleSirenToggle}
                onAcknowledge={handleAcknowledgeIncident}
              />
            </ErrorBoundary>
          </div>
          <div className="lg:col-span-5">
            <ErrorBoundary compact title="Zone Matrix Error">
              <ZoneMatrix zones={telemetry?.zones} />
            </ErrorBoundary>
          </div>
        </div>

        {/* Row 4: Kinetic Velocity & Entropy Waveforms */}
        <ErrorBoundary compact title="Telemetry Charts Error">
          <TelemetryCharts history={history} />
        </ErrorBoundary>
      </main>

      <SourceModal
        isOpen={sourceModalOpen}
        onClose={() => setSourceModalOpen(false)}
        cameraId={activeCam}
        cameras={cameraList}
        onSwitchSource={handleSwitchSource}
        onSelectScenario={handleSelectScenario}
        onUploadVideos={handleUploadVideos}
      />

      <GuardSettingsModal
        isOpen={guardModalOpen}
        onClose={() => setGuardModalOpen(false)}
        activeCam={activeCam}
        onSettingsSaved={() => fetchSystemData()}
        onTestAlertDispatched={() => {
          unlockAudio();
          setSirenArmed(true);
          setSirenMuted(false);
          setTestAlarmActive(true);
          fetchSystemData();
        }}
      />
    </div>
  );
}
