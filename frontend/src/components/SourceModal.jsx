import React, { useCallback, useEffect, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import { Camera, Film, Play, Radio, RefreshCw, Upload, Video, Webcam, X } from 'lucide-react';
import { HudCorners } from './HudPrimitives.jsx';
import { apiUrl } from '../config/api.js';

const SCENARIOS = [
  { id: 'auto_cycle', label: 'Auto Cycle (Full 80s Escalation)', desc: 'Normal → Surge → Crush → Dispersal' },
  { id: 'normal', label: 'Normal Transit', desc: 'Laminar bidirectional concourse flow' },
  { id: 'surge', label: 'Bottleneck Surge', desc: 'Escalating crowd buildup at gate' },
  { id: 'counterflow', label: 'Counter-Flow Panic', desc: 'High angular entropy & colliding streams' },
  { id: 'crush', label: 'Stampede Crush Hazard', desc: 'Extreme density + inward radial compression' },
];

export default function SourceModal({
  isOpen,
  onClose,
  cameraId,
  cameras = [],
  onSwitchSource,
  onSelectScenario,
  onUploadVideos,
}) {
  const [targetCam, setTargetCam] = useState(cameraId || 'cam_01');
  const [sourceInput, setSourceInput] = useState('');
  const [uploading, setUploading] = useState(false);
  const [library, setLibrary] = useState([]);
  const [loadingLib, setLoadingLib] = useState(false);
  const [statusNote, setStatusNote] = useState('');

  useEffect(() => {
    if (cameraId) setTargetCam(cameraId);
  }, [cameraId, isOpen]);

  const fetchLibrary = useCallback(async () => {
    setLoadingLib(true);
    try {
      const res = await fetch(apiUrl('/api/videos/library'));
      if (res.ok) {
        const data = await res.json();
        setLibrary(Array.isArray(data?.videos) ? data.videos : []);
      }
    } catch {
      // Ignore transient errors
    } finally {
      setLoadingLib(false);
    }
  }, []);

  useEffect(() => {
    if (isOpen) {
      setStatusNote('');
      fetchLibrary();
    }
  }, [isOpen, fetchLibrary]);

  const cameraSlots =
    Array.isArray(cameras) && cameras.length > 0
      ? cameras
      : [
          { camera_id: 'cam_01', name: 'Cam 01' },
          { camera_id: 'cam_02', name: 'Cam 02' },
          { camera_id: 'cam_03', name: 'Cam 03' },
          { camera_id: 'cam_04', name: 'Cam 04' },
        ];

  const handleFileChange = async (e) => {
    const fileList = Array.from(e.target.files || []);
    if (fileList.length === 0) return;
    setUploading(true);
    setStatusNote('');
    try {
      const result = await onUploadVideos(targetCam, fileList);
      await fetchLibrary();
      setStatusNote(
        `Uploaded ${result?.count || fileList.length} video(s) and assigned '${result?.filename || fileList[0].name}' to ${targetCam}.`
      );
    } finally {
      setUploading(false);
      e.target.value = '';
    }
  };

  const handleSourceSubmit = async (e) => {
    e.preventDefault();
    if (!sourceInput.trim()) return;
    await onSwitchSource(targetCam, sourceInput.trim());
    onClose();
  };

  const assignSourceToSlot = async (slotId, srcPath, label) => {
    await onSwitchSource(slotId, srcPath);
    setStatusNote(`Assigned '${label}' to ${slotId}.`);
  };

  return (
    <AnimatePresence>
      {isOpen && (
        <motion.div
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 backdrop-blur-md p-4"
          onClick={onClose}
        >
          <motion.div
            initial={{ opacity: 0, scale: 0.94, y: 12 }}
            animate={{ opacity: 1, scale: 1, y: 0 }}
            exit={{ opacity: 0, scale: 0.94, y: 12 }}
            transition={{ type: 'spring', stiffness: 280, damping: 24 }}
            className="relative bg-[#091020] border border-cyan-500/45 rounded-xl max-w-2xl w-full max-h-[90vh] overflow-y-auto shadow-[0_0_50px_rgba(6,182,212,0.22)]"
            onClick={(e) => e.stopPropagation()}
          >
            <HudCorners tone="cyan" />
            <div className="sticky top-0 z-10 bg-[#091020]/95 backdrop-blur-md flex items-center justify-between px-5 py-3.5 border-b border-slate-800">
              <div className="flex items-center gap-2.5">
                <Video className="w-5 h-5 text-cyan-400" />
                <div>
                  <h3 className="text-sm font-bold text-white">Multi-Camera Feed, Playlist & Scenario Control</h3>
                  <p className="text-xs text-slate-400">Assign videos, webcams, RTSP streams, or scenarios to any slot</p>
                </div>
              </div>
              <button type="button" onClick={onClose} className="p-1.5 rounded hover:bg-slate-800 text-slate-300">
                <X className="w-4 h-4" />
              </button>
            </div>

            <div className="p-5 space-y-5 text-xs">
              {/* Target Camera Slot Selector */}
              <div>
                <div className="text-xs font-mono uppercase font-semibold text-cyan-300 mb-2 flex items-center gap-1.5">
                  <Camera className="w-4 h-4" /> Target Camera Slot
                </div>
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
                  {cameraSlots.map((cam) => (
                    <button
                      key={cam.camera_id}
                      type="button"
                      onClick={() => setTargetCam(cam.camera_id)}
                      className={`px-3 py-2 rounded-lg border text-left transition ${
                        targetCam === cam.camera_id
                          ? 'bg-cyan-500/20 border-cyan-400 text-white shadow-[0_0_14px_rgba(6,182,212,0.2)]'
                          : 'bg-[#060B18] border-slate-800 text-slate-300 hover:border-slate-600'
                      }`}
                    >
                      <div className="font-mono font-bold text-xs text-cyan-300">{cam.camera_id.toUpperCase()}</div>
                      <div className="text-xs truncate">{cam.name}</div>
                    </button>
                  ))}
                </div>
              </div>

              {statusNote && (
                <div className="px-3 py-2 rounded-lg bg-emerald-500/15 border border-emerald-500/40 text-xs font-mono text-emerald-200">
                  {statusNote}
                </div>
              )}

              {/* Multi-Video Upload */}
              <div className="pt-3 border-t border-slate-800">
                <div className="text-xs font-mono uppercase font-semibold text-slate-300 mb-2">
                  Upload Multi-Video Playlist (.mp4 / .avi / .mov / .mkv)
                </div>
                <label className="flex items-center justify-center gap-2.5 px-4 py-3.5 rounded-lg border border-dashed border-cyan-500/45 hover:border-cyan-400 bg-[#060B18] cursor-pointer transition">
                  <Upload className="w-4 h-4 text-cyan-400" />
                  <span className="text-slate-200 font-medium text-xs sm:text-sm">
                    {uploading
                      ? `Uploading videos & streaming to ${targetCam}...`
                      : `Choose one or multiple video files (auto-streams first to ${targetCam})`}
                  </span>
                  <input
                    type="file"
                    multiple
                    accept=".mp4,.avi,.mov,.mkv,.webm"
                    onChange={handleFileChange}
                    className="hidden"
                  />
                </label>
              </div>

              {/* Saved Videos Library */}
              <div className="pt-3 border-t border-slate-800">
                <div className="flex items-center justify-between mb-2">
                  <div className="text-xs font-mono uppercase font-semibold text-slate-300 flex items-center gap-1.5">
                    <Film className="w-4 h-4 text-cyan-400" /> Saved Videos Library ({library.length})
                  </div>
                  <button
                    type="button"
                    onClick={fetchLibrary}
                    className="inline-flex items-center gap-1 px-2 py-1 rounded bg-slate-800 hover:bg-slate-700 text-xs text-slate-200 transition"
                  >
                    <RefreshCw className={`w-3 h-3 ${loadingLib ? 'animate-spin' : ''}`} /> Refresh
                  </button>
                </div>
                {library.length === 0 ? (
                  <div className="py-4 text-center text-xs font-mono text-slate-400 bg-[#060B18] rounded-lg border border-slate-800">
                    No saved videos yet. Upload videos above to populate the library.
                  </div>
                ) : (
                  <div className="max-h-44 overflow-y-auto space-y-2 pr-1">
                    {library.map((vid) => (
                      <div
                        key={vid.id}
                        className="flex flex-wrap items-center justify-between gap-2 px-3 py-2 rounded-lg bg-[#060B18] border border-slate-800 hover:border-cyan-500/35"
                      >
                        <div className="min-w-0">
                          <div className="flex items-center gap-2">
                            <span className="font-mono font-semibold text-xs text-white truncate max-w-[220px]">
                              {vid.filename}
                            </span>
                            <span
                              className={`px-1.5 py-0.5 rounded text-[10px] font-mono uppercase ${
                                vid.source_type === 'uploaded'
                                  ? 'bg-cyan-500/15 text-cyan-300 border border-cyan-500/30'
                                  : 'bg-slate-800 text-slate-300'
                              }`}
                            >
                              {vid.source_type}
                            </span>
                          </div>
                          <div className="text-xs font-mono text-slate-400">{vid.size_mb} MB</div>
                        </div>
                        <div className="flex items-center gap-1">
                          {cameraSlots.map((cam, idx) => (
                            <button
                              key={cam.camera_id}
                              type="button"
                              onClick={() => assignSourceToSlot(cam.camera_id, vid.path, vid.filename)}
                              className="px-2 py-1 rounded bg-slate-800 hover:bg-cyan-500/25 border border-slate-700 hover:border-cyan-400 text-xs font-mono text-slate-200 transition"
                              title={`Assign ${vid.filename} to ${cam.camera_id}`}
                            >
                              C{idx + 1}
                            </button>
                          ))}
                          <button
                            type="button"
                            onClick={async () => {
                              await assignSourceToSlot(targetCam, vid.path, vid.filename);
                              onClose();
                            }}
                            className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-cyan-500/20 hover:bg-cyan-500/35 border border-cyan-500/45 text-xs font-semibold text-cyan-200 transition"
                          >
                            <Play className="w-3 h-3" /> Play
                          </button>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              {/* 1-Click Live Webcam & RTSP Stream */}
              <form onSubmit={handleSourceSubmit} className="pt-3 border-t border-slate-800 space-y-2.5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="text-xs font-mono uppercase font-semibold text-slate-300 flex items-center gap-1.5">
                    <Webcam className="w-4 h-4 text-emerald-400" /> Live Webcam / RTSP Stream → {targetCam}
                  </div>
                  <div className="flex items-center gap-1.5">
                    <button
                      type="button"
                      onClick={async () => {
                        await assignSourceToSlot(targetCam, '0', 'Webcam 0');
                        onClose();
                      }}
                      className="px-2.5 py-1 rounded bg-emerald-500/15 hover:bg-emerald-500/25 border border-emerald-500/40 text-xs font-mono text-emerald-200 transition"
                    >
                      Connect Webcam 0
                    </button>
                    <button
                      type="button"
                      onClick={async () => {
                        await assignSourceToSlot(targetCam, '1', 'Webcam 1');
                        onClose();
                      }}
                      className="px-2.5 py-1 rounded bg-emerald-500/15 hover:bg-emerald-500/25 border border-emerald-500/40 text-xs font-mono text-emerald-200 transition"
                    >
                      Webcam 1
                    </button>
                  </div>
                </div>
                <div className="flex gap-2">
                  <input
                    type="text"
                    value={sourceInput}
                    onChange={(e) => setSourceInput(e.target.value)}
                    placeholder="rtsp://user:pass@ip:554/stream or 0 or sample_data/demo_crowd.mp4"
                    className="flex-1 px-3 py-2 rounded-lg bg-[#060B18] border border-slate-700 text-slate-100 placeholder-slate-500 focus:outline-none focus:border-cyan-500 font-mono text-xs"
                  />
                  <button
                    type="submit"
                    className="px-4 py-2 rounded-lg bg-cyan-500 hover:bg-cyan-400 text-slate-950 font-semibold text-xs transition"
                  >
                    Connect
                  </button>
                </div>
              </form>

              {/* Interactive Synthetic Scenarios */}
              <div className="pt-3 border-t border-slate-800">
                <div className="text-xs font-mono uppercase font-semibold text-slate-300 mb-2 flex items-center gap-1.5">
                  <Radio className="w-4 h-4 text-cyan-400" /> Interactive Crowd Simulation Scenarios → {targetCam}
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                  {SCENARIOS.map((sc) => (
                    <button
                      key={sc.id}
                      type="button"
                      onClick={async () => {
                        await onSelectScenario(targetCam, sc.id);
                        onClose();
                      }}
                      className="text-left px-3 py-2.5 rounded-lg bg-[#060B18] hover:bg-slate-800/80 border border-slate-800 hover:border-cyan-500/50 transition"
                    >
                      <div className="font-semibold text-xs text-white">{sc.label}</div>
                      <div className="text-xs text-slate-400 mt-0.5">{sc.desc}</div>
                    </button>
                  ))}
                </div>
              </div>
            </div>
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  );
}
