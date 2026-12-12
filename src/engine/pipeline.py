"""Real-time multi-camera computer vision & predictive risk orchestration pipeline."""

from __future__ import annotations

import asyncio
import base64
import logging
import threading
import time
from dataclasses import asdict
from typing import Any, Dict, List, Optional, Tuple, Union

import cv2
import numpy as np

from src.alerts.notifier import AlertNotifier, AlertPayload
from src.config import AppConfig, CameraConfig, ZoneConfig
from src.database.db import CrowdDatabase
from src.engine.risk_scorer import RiskAssessment, RiskScorer
from src.engine.tactical_advisor import TacticalAdvisor
from src.ingestion.stream_reader import ScenarioType, StreamManager, StreamReader
from src.vision.detector import PersonDetector, Track
from src.vision.heatmap import HeatmapRenderer, OverlayOptions
from src.vision.motion_analyzer import MotionAnalyzer, MotionMetrics
from src.vision.zone_monitor import ZoneMonitor, ZoneSummary

logger = logging.getLogger(__name__)


class CameraWorker:
    """Dedicated per-camera processing worker connecting ingestion, CV, risk scoring, and alerts."""

    def __init__(
        self,
        cam_config: CameraConfig,
        app_config: AppConfig,
        reader: StreamReader,
        db: CrowdDatabase,
        notifier: AlertNotifier,
        loop: Optional[asyncio.AbstractEventLoop] = None,
        shared_detector: Optional[PersonDetector] = None,
        advisor: Optional[TacticalAdvisor] = None,
        is_active_view: bool = True,
    ) -> None:
        self.cam_config = cam_config
        self.app_config = app_config
        self.reader = reader
        self.db = db
        self.notifier = notifier
        self.loop = loop
        self.advisor = advisor or TacticalAdvisor()
        self._is_active_view = is_active_view

        self.detector = PersonDetector(
            app_config.vision.detector,
            app_config.vision.tracker,
            shared_backend=shared_detector,
        )
        self.motion_analyzer = MotionAnalyzer(
            app_config.vision.motion, pixels_per_meter=cam_config.pixels_per_meter
        )
        self.zone_monitor = ZoneMonitor(
            cam_config.zones,
            pixels_per_meter=cam_config.pixels_per_meter,
            flow_scale=app_config.vision.motion.flow_scale,
        )
        self.risk_scorer = RiskScorer(app_config.risk_engine)
        self.renderer = HeatmapRenderer(app_config.vision.heatmap)

        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._wake_event = threading.Event()
        self._thread: Optional[threading.Thread] = None

        self._latest_telemetry: Dict[str, Any] = self._empty_telemetry()
        self._latest_jpeg: Optional[bytes] = None
        self._latest_frame: Optional[np.ndarray] = None
        self._frame_seq: int = 0
        self._last_db_telemetry_ts: float = 0.0
        self._alert_in_flight = False

    def _empty_telemetry(self) -> Dict[str, Any]:
        return {
            "camera_id": self.cam_config.id,
            "camera_name": self.cam_config.name,
            "location": self.cam_config.location,
            "timestamp": time.time(),
            "frame_id": 0,
            "fps": 0.0,
            "inference_ms": 0.0,
            "detector_backend": self.detector.active_backend,
            "person_count": 0,
            "risk_score": 0.0,
            "raw_risk_score": 0.0,
            "risk_level": "LOW",
            "alert_triggered": False,
            "early_warning": False,
            "predicted_risk_3min": 0.0,
            "risk_slope_per_min": 0.0,
            "time_to_critical_min": None,
            "suppressed_reason": None,
            "persistence_progress": 0.0,
            "advisory_message": "Initializing video stream...",
            "tactical_recommendation": "Normal laminar circulation: maintain standard observation cadence.",
            "medical_emergency": False,
            "fallen_count": 0,
            "fallen_tracks": [],
            "standby": not self._is_active_view,
            "breakdown": {
                "density_score": 0.0,
                "entropy_score": 0.0,
                "velocity_spike_score": 0.0,
                "compression_score": 0.0,
                "zone_pressure_score": 0.0,
            },
            "motion": {
                "mean_speed_mps": 0.0,
                "p95_speed_mps": 0.0,
                "max_speed_mps": 0.0,
                "angular_entropy": 0.0,
                "counterflow_score": 0.0,
                "compression_score": 0.0,
                "crowd_pressure": 0.0,
                "dominant_angle_deg": 0.0,
                "is_camera_shake": False,
            },
            "zones": [],
            "max_density_ppm2": 0.0,
            "dominant_zone": None,
            "stream": asdict(self.reader.get_status()),
            "overlays": asdict(self.renderer.options),
            "cooldown_remaining_sec": 0.0,
        }

    def start(self, loop: Optional[asyncio.AbstractEventLoop] = None) -> None:
        if loop is not None:
            self.loop = loop
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._run_loop,
            name=f"PipelineWorker-{self.cam_config.id}",
            daemon=True,
        )
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=3.0)

    def set_active_view(self, active: bool) -> None:
        with self._lock:
            self._is_active_view = active
            self._latest_telemetry["standby"] = not active
        if active:
            self._wake_event.set()

    def set_overlays(self, **kwargs: bool) -> Dict[str, Any]:
        with self._lock:
            for key, val in kwargs.items():
                if hasattr(self.renderer.options, key) and isinstance(val, bool):
                    setattr(self.renderer.options, key, val)
            opts_dict = asdict(self.renderer.options)
            self._latest_telemetry["overlays"] = opts_dict
            return opts_dict

    def update_zones(self, zones: List[ZoneConfig]) -> None:
        self.cam_config.zones = zones
        self.zone_monitor.update_zones(zones)

    def reset_analytics(self) -> None:
        self.detector.tracker.reset()
        self.motion_analyzer.reset()
        self.risk_scorer.reset()
        self.renderer.reset()

    def get_latest_packet(self) -> Tuple[Optional[bytes], Dict[str, Any], int]:
        with self._lock:
            return self._latest_jpeg, dict(self._latest_telemetry), self._frame_seq

    def get_latest_frame_copy(self) -> Optional[np.ndarray]:
        with self._lock:
            return self._latest_frame.copy() if self._latest_frame is not None else None

    def _run_loop(self) -> None:
        prev_ts: Optional[float] = None
        proc_fps = 0.0
        fps_timer = time.monotonic()
        fps_frames = 0
        target_interval = 1.0 / max(1, self.cam_config.fps_target)

        while not self._stop_event.is_set():
            loop_start = time.monotonic()
            packet = self.reader.read(timeout=0.35)
            if packet is None:
                continue

            now = packet.timestamp
            dt = (now - prev_ts) if prev_ts is not None else (1.0 / max(1, self.cam_config.fps_target))
            dt = max(0.015, min(0.5, dt))
            prev_ts = now

            t0 = time.perf_counter()
            active_view = self._is_active_view
            if active_view:
                motion: MotionMetrics = self.motion_analyzer.analyze(packet.frame, dt=dt)
            else:
                motion = MotionMetrics()

            tracks: List[Track]
            if packet.is_synthetic and packet.simulated_tracks is not None:
                tracks = packet.simulated_tracks
                det_ms = 0.4
                hints = packet.simulated_motion or {}
                px_per_m = max(1.0, self.cam_config.pixels_per_meter)
                sim_mean_mps = float(hints.get("mean_speed_px", 0.0)) / px_per_m
                sim_p95_mps = float(hints.get("p95_speed_px", 0.0)) / px_per_m
                motion.mean_speed_mps = round(max(motion.mean_speed_mps, sim_mean_mps), 3)
                motion.p95_speed_mps = round(max(motion.p95_speed_mps, sim_p95_mps), 3)
                motion.max_speed_mps = round(max(motion.max_speed_mps, sim_p95_mps * 1.15), 3)
                motion.angular_entropy = round(max(motion.angular_entropy, float(hints.get("angular_entropy", 0.0))), 4)
                motion.entropy_score = round(max(motion.entropy_score, float(hints.get("entropy_score", 0.0))), 2)
                motion.velocity_spike_score = round(
                    max(motion.velocity_spike_score, float(hints.get("velocity_spike_score", 0.0))), 2
                )
                motion.compression_score = round(
                    max(motion.compression_score, float(hints.get("compression_score", 0.0))), 2
                )
                motion.counterflow_score = round(
                    max(motion.counterflow_score, float(hints.get("counterflow_score", 0.0))), 2
                )
            elif active_view:
                tracks, det_ms = self.detector.detect_and_track(packet.frame, dt=dt)
                if not tracks and motion.active_flow_ratio >= 0.025 and not motion.is_camera_shake:
                    tracks, fb_ms = self.detector.detect_crowd_fallback(packet.frame, dt=dt)
                    det_ms += fb_ms
            else:
                # Lightweight background monitoring (1 frame / 2s): single forced pass without optical flow
                tracks, det_ms = self.detector.detect_and_track(packet.frame, dt=dt, force_infer=True)

            zone_summary: ZoneSummary = self.zone_monitor.evaluate(
                tracks, packet.frame.shape, motion=motion, dt=dt
            )
            assessment: RiskAssessment = self.risk_scorer.evaluate(
                timestamp=now,
                person_count=len(tracks),
                motion=motion,
                zone_summary=zone_summary,
            )

            # Fallen person / medical emergency evaluation
            fallen_tracks = [t for t in tracks if t.is_fallen]
            medical_emergency = len(fallen_tracks) > 0
            frame_h, frame_w = packet.frame.shape[:2]
            fallen_payload = [
                {
                    "track_id": t.track_id,
                    "center_norm": [
                        round(float(t.center[0]) / max(1, frame_w), 4),
                        round(float(t.center[1]) / max(1, frame_h), 4),
                    ],
                    "duration_sec": round(t.fallen_duration_sec, 1),
                }
                for t in fallen_tracks
            ]

            effective_risk_score = assessment.risk_score
            effective_risk_level = assessment.risk_level
            effective_alert_triggered = assessment.alert_triggered
            effective_advisory = assessment.advisory_message
            effective_dominant_zone = zone_summary.dominant_zone_name
            if medical_emergency:
                effective_risk_score = max(effective_risk_score, 90.0)
                effective_risk_level = "CRITICAL"
                effective_alert_triggered = True
                top_fallen = fallen_tracks[0]
                zone_ctx = effective_dominant_zone or self.cam_config.name
                effective_dominant_zone = f"MEDICAL EMERGENCY: PERSON DOWN ({zone_ctx})"
                effective_advisory = (
                    f"MEDICAL EMERGENCY: PERSON DOWN in {zone_ctx} "
                    f"(Track #{top_fallen.track_id}, immobile {top_fallen.fallen_duration_sec:.1f}s)."
                )

            zones_dicts = [asdict(z) for z in zone_summary.zones]
            tactical_rec = self.advisor.advise(
                camera_id=self.cam_config.id,
                camera_name=self.cam_config.name,
                risk_level=effective_risk_level,
                risk_score=effective_risk_score,
                dominant_zone=zone_summary.dominant_zone_name,
                max_density_ppm2=zone_summary.max_density_ppm2,
                angular_entropy=motion.angular_entropy,
                counterflow_score=motion.counterflow_score,
                compression_score=motion.compression_score,
                person_count=len(tracks),
                medical_emergency=medical_emergency,
                fallen_count=len(fallen_tracks),
                zones=zones_dicts,
            )

            need_jpeg = active_view or (self._latest_jpeg is None) or effective_alert_triggered
            if need_jpeg:
                annotated = self.renderer.render(
                    packet.frame,
                    tracks=tracks,
                    zones=zone_summary.zones,
                    motion=motion,
                    risk_score=effective_risk_score,
                    risk_level=effective_risk_level,
                )
                ok, encoded = cv2.imencode(
                    ".jpg",
                    annotated,
                    [cv2.IMWRITE_JPEG_QUALITY, self.app_config.server.jpeg_quality],
                )
                jpeg_bytes = encoded.tobytes() if ok else None
            else:
                annotated = self._latest_frame if self._latest_frame is not None else packet.frame
                jpeg_bytes = self._latest_jpeg
            total_ms = (time.perf_counter() - t0) * 1000.0

            fps_frames += 1
            m_now = time.monotonic()
            if m_now - fps_timer >= 1.0:
                proc_fps = fps_frames / (m_now - fps_timer)
                fps_timer = m_now
                fps_frames = 0

            stream_status = asdict(self.reader.get_status())
            cooldown_rem = self.notifier.cooldown_remaining(self.cam_config.id, effective_risk_level)

            telemetry: Dict[str, Any] = {
                "camera_id": self.cam_config.id,
                "camera_name": self.cam_config.name,
                "location": self.cam_config.location,
                "timestamp": now,
                "frame_id": packet.frame_id,
                "fps": round(proc_fps if proc_fps > 0 else stream_status["actual_fps"], 1),
                "inference_ms": round(total_ms, 1),
                "detector_ms": round(det_ms, 1),
                "detector_backend": self.detector.active_backend,
                "person_count": len(tracks),
                "risk_score": effective_risk_score,
                "raw_risk_score": assessment.raw_risk_score,
                "risk_level": effective_risk_level,
                "alert_triggered": effective_alert_triggered,
                "early_warning": assessment.early_warning,
                "predicted_risk_3min": assessment.predicted_risk_3min,
                "risk_slope_per_min": assessment.risk_slope_per_min,
                "time_to_critical_min": assessment.time_to_critical_min,
                "suppressed_reason": assessment.suppressed_reason,
                "persistence_progress": assessment.persistence_progress,
                "advisory_message": effective_advisory,
                "tactical_recommendation": tactical_rec,
                "medical_emergency": medical_emergency,
                "fallen_count": len(fallen_tracks),
                "fallen_tracks": fallen_payload,
                "standby": not active_view,
                "breakdown": asdict(assessment.breakdown),
                "motion": {
                    "mean_speed_mps": motion.mean_speed_mps,
                    "p95_speed_mps": motion.p95_speed_mps,
                    "max_speed_mps": motion.max_speed_mps,
                    "angular_entropy": motion.angular_entropy,
                    "counterflow_score": motion.counterflow_score,
                    "compression_score": motion.compression_score,
                    "crowd_pressure": motion.crowd_pressure,
                    "dominant_angle_deg": motion.dominant_angle_deg,
                    "is_camera_shake": motion.is_camera_shake,
                },
                "zones": zones_dicts,
                "max_density_ppm2": zone_summary.max_density_ppm2,
                "dominant_zone": effective_dominant_zone,
                "stream": stream_status,
                "overlays": asdict(self.renderer.options),
                "cooldown_remaining_sec": round(cooldown_rem, 1),
            }

            with self._lock:
                self._latest_telemetry = telemetry
                self._latest_jpeg = jpeg_bytes
                self._latest_frame = annotated
                self._frame_seq += 1

            # Periodic SQLite time-series telemetry persistence
            if now - self._last_db_telemetry_ts >= self.app_config.database.telemetry_interval_seconds:
                self._last_db_telemetry_ts = now
                self.db.log_telemetry(
                    camera_id=self.cam_config.id,
                    timestamp=now,
                    risk_score=effective_risk_score,
                    person_count=len(tracks),
                    density_ppm2=zone_summary.max_density_ppm2,
                    mean_speed_mps=motion.mean_speed_mps,
                    angular_entropy=motion.angular_entropy,
                    compression_score=motion.compression_score,
                    fps=telemetry["fps"],
                )

            # Asynchronous alert dispatch on verified HIGH / CRITICAL / MEDICAL EMERGENCY alert
            if effective_alert_triggered and not self._alert_in_flight and cooldown_rem <= 0.0:
                alert_assessment = RiskAssessment(
                    timestamp=assessment.timestamp,
                    risk_score=effective_risk_score,
                    raw_risk_score=assessment.raw_risk_score,
                    risk_level=effective_risk_level,
                    alert_triggered=True,
                    early_warning=assessment.early_warning,
                    predicted_risk_3min=assessment.predicted_risk_3min,
                    risk_slope_per_min=assessment.risk_slope_per_min,
                    time_to_critical_min=assessment.time_to_critical_min,
                    suppressed_reason=assessment.suppressed_reason,
                    persistence_progress=assessment.persistence_progress,
                    advisory_message=effective_advisory,
                    breakdown=assessment.breakdown,
                )
                self._schedule_alert(
                    annotated_frame=annotated.copy(),
                    assessment=alert_assessment,
                    person_count=len(tracks),
                    motion=motion,
                    zone_summary=zone_summary,
                    dominant_zone_override=effective_dominant_zone,
                    tactical_recommendation=tactical_rec,
                )

            # Yield briefly & pace cleanly (wakes immediately if camera becomes active)
            elapsed_loop = time.monotonic() - loop_start
            pace = 2.0 if not active_view else target_interval
            wait_sec = max(0.008, pace - elapsed_loop)
            if not active_view:
                self._wake_event.wait(timeout=wait_sec)
                self._wake_event.clear()
            else:
                time.sleep(wait_sec)

    def _schedule_alert(
        self,
        annotated_frame: np.ndarray,
        assessment: RiskAssessment,
        person_count: int,
        motion: MotionMetrics,
        zone_summary: ZoneSummary,
        dominant_zone_override: Optional[str] = None,
        tactical_recommendation: Optional[str] = None,
    ) -> None:
        if self.loop is None or self.loop.is_closed():
            return

        dom_zone = dominant_zone_override or zone_summary.dominant_zone_name
        payload = AlertPayload(
            camera_id=self.cam_config.id,
            camera_name=self.cam_config.name,
            location=self.cam_config.location,
            risk_score=assessment.risk_score,
            risk_level=assessment.risk_level,
            person_count=person_count,
            max_density_ppm2=zone_summary.max_density_ppm2,
            angular_entropy=motion.angular_entropy,
            velocity_spike_score=motion.velocity_spike_score,
            compression_score=motion.compression_score,
            predicted_ttc_min=assessment.time_to_critical_min,
            dominant_zone=dom_zone,
            advisory_message=assessment.advisory_message,
            tactical_recommendation=tactical_recommendation,
            annotated_frame=annotated_frame,
        )

        self._alert_in_flight = True

        async def _dispatch_and_record() -> None:
            try:
                res = await self.notifier.dispatch(payload)
                if res.dispatched:
                    channels = ",".join(o.channel for o in res.outcomes)
                    statuses = ",".join(f"{o.channel}:{o.status}" for o in res.outcomes)
                    incident_id = self.db.log_incident(
                        camera_id=self.cam_config.id,
                        camera_name=self.cam_config.name,
                        timestamp=assessment.timestamp,
                        risk_score=assessment.risk_score,
                        risk_level=assessment.risk_level,
                        person_count=person_count,
                        max_density_ppm2=zone_summary.max_density_ppm2,
                        angular_entropy=motion.angular_entropy,
                        velocity_spike=motion.velocity_spike_score,
                        compression_score=motion.compression_score,
                        predicted_ttc_min=assessment.time_to_critical_min,
                        dominant_zone=dom_zone,
                        advisory_message=assessment.advisory_message,
                        snapshot_path=res.snapshot_path,
                        snapshot_filename=res.snapshot_filename,
                        alert_channels=channels,
                        alert_status=statuses,
                    )
                    for outcome in res.outcomes:
                        self.db.log_alert_dispatch(
                            incident_id=incident_id,
                            camera_id=self.cam_config.id,
                            channel=outcome.channel,
                            recipient=outcome.recipient,
                            status=outcome.status,
                            error_message=outcome.error_message,
                        )
            except Exception as exc:
                logger.exception("Error dispatching alert for %s: %s", self.cam_config.id, exc)
            finally:
                self._alert_in_flight = False

        asyncio.run_coroutine_threadsafe(_dispatch_and_record(), self.loop)


class CrowdShieldPipeline:
    """Top-level multi-camera orchestration facade shared with FastAPI endpoints."""

    def __init__(self, config: AppConfig) -> None:
        self.config = config
        self.start_time = time.time()
        self.db = CrowdDatabase(config.database)
        self.notifier = AlertNotifier(config.alerts)
        self.advisor = TacticalAdvisor()
        self.stream_manager = StreamManager(config.cameras)
        self.workers: Dict[str, CameraWorker] = {}
        self._shared_detector: Optional[PersonDetector] = None
        self.active_camera_id: Optional[str] = None

        enabled_cams = [cam for cam in config.cameras if cam.enabled]
        if enabled_cams:
            self.active_camera_id = enabled_cams[0].id

        for idx, cam in enumerate(enabled_cams):
            reader = self.stream_manager.get_reader(cam.id)
            if reader is None:
                continue
            is_active = idx == 0
            reader.set_standby(not is_active)
            worker = CameraWorker(
                cam_config=cam,
                app_config=config,
                reader=reader,
                db=self.db,
                notifier=self.notifier,
                shared_detector=self._shared_detector,
                advisor=self.advisor,
                is_active_view=is_active,
            )
            if self._shared_detector is None:
                self._shared_detector = worker.detector
            self.workers[cam.id] = worker

    def start(self, loop: Optional[asyncio.AbstractEventLoop] = None) -> None:
        self.stream_manager.start_all()
        for worker in self.workers.values():
            worker.start(loop=loop)
        logger.info("CrowdShield AI pipeline started (%d active cameras).", len(self.workers))

    def stop(self) -> None:
        for worker in self.workers.values():
            worker.stop()
        self.stream_manager.stop_all()
        self.db.close()
        logger.info("CrowdShield AI pipeline stopped.")

    def get_worker(self, camera_id: str) -> Optional[CameraWorker]:
        return self.workers.get(camera_id)

    def set_active_camera(self, camera_id: str) -> bool:
        if camera_id not in self.workers:
            return False
        self.active_camera_id = camera_id
        for cid, worker in self.workers.items():
            is_active = cid == camera_id
            worker.set_active_view(is_active)
            reader = self.stream_manager.get_reader(cid)
            if reader is not None:
                reader.set_standby(not is_active)
        return True

    def get_all_telemetry(self) -> Dict[str, Any]:
        cameras = {}
        for cam_id, worker in self.workers.items():
            _, tel, _ = worker.get_latest_packet()
            cameras[cam_id] = tel
        return {
            "timestamp": time.time(),
            "uptime_sec": round(time.time() - self.start_time, 1),
            "cameras": cameras,
            "stats": self.db.get_summary_stats(),
            "cooldowns": self.notifier.get_all_cooldowns(),
        }

    def set_scenario(self, camera_id: str, scenario: ScenarioType) -> bool:
        reader = self.stream_manager.get_reader(camera_id)
        worker = self.workers.get(camera_id)
        if reader is None or worker is None:
            return False
        if not reader.get_status().is_synthetic:
            reader.set_synthetic_scenario(scenario)
            reader.switch_source(f"synthetic://{camera_id}")
            for _ in range(16):
                if reader.get_status().is_synthetic:
                    break
                time.sleep(0.05)
        ok = reader.set_synthetic_scenario(scenario)
        if ok:
            worker.reset_analytics()
        return ok

    def switch_source(self, camera_id: str, source: str) -> bool:
        reader = self.stream_manager.get_reader(camera_id)
        worker = self.workers.get(camera_id)
        if reader is None or worker is None:
            return False
        parsed_source: Union[str, int] = int(source) if source.isdigit() else source
        reader.switch_source(parsed_source)
        worker.reset_analytics()
        return True

    async def trigger_test_alert(self, camera_id: str) -> Dict[str, Any]:
        worker = self.workers.get(camera_id)
        if worker is None:
            raise KeyError(f"Unknown camera_id: {camera_id}")

        _, tel, _ = worker.get_latest_packet()
        frame = worker.get_latest_frame_copy()
        if frame is None:
            frame = np.zeros((540, 960, 3), dtype=np.uint8)
            cv2.putText(frame, "CROWDSHIELD AI DIAGNOSTIC SNAPSHOT", (160, 270), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (255, 255, 255), 2)

        payload = AlertPayload(
            camera_id=camera_id,
            camera_name=worker.cam_config.name,
            location=worker.cam_config.location,
            risk_score=max(76.5, float(tel.get("risk_score", 76.5))),
            risk_level="HIGH",
            person_count=int(tel.get("person_count", 0)),
            max_density_ppm2=float(tel.get("max_density_ppm2", 0.0)),
            angular_entropy=float(tel.get("motion", {}).get("angular_entropy", 0.0)),
            velocity_spike_score=float(tel.get("breakdown", {}).get("velocity_spike_score", 0.0)),
            compression_score=float(tel.get("motion", {}).get("compression_score", 0.0)),
            predicted_ttc_min=tel.get("time_to_critical_min") or 3.2,
            dominant_zone=tel.get("dominant_zone") or "Diagnostic Test Zone",
            advisory_message="Operator-initiated diagnostic alert verification.",
            tactical_recommendation=tel.get("tactical_recommendation")
            or "Diagnostic alert test: verify control-room alarm routing and standby marshals.",
            annotated_frame=frame,
            is_test=True,
        )
        res = await self.notifier.dispatch(payload, bypass_cooldown=True)
        channels = ",".join(o.channel for o in res.outcomes)
        statuses = ",".join(f"{o.channel}:{o.status}" for o in res.outcomes)

        incident_id = self.db.log_incident(
            camera_id=camera_id,
            camera_name=worker.cam_config.name,
            timestamp=time.time(),
            risk_score=payload.risk_score,
            risk_level=payload.risk_level,
            person_count=payload.person_count,
            max_density_ppm2=payload.max_density_ppm2,
            angular_entropy=payload.angular_entropy,
            velocity_spike=payload.velocity_spike_score,
            compression_score=payload.compression_score,
            predicted_ttc_min=payload.predicted_ttc_min,
            dominant_zone=payload.dominant_zone,
            advisory_message=payload.advisory_message,
            snapshot_path=res.snapshot_path,
            snapshot_filename=res.snapshot_filename,
            alert_channels=channels,
            alert_status=statuses,
        )
        for o in res.outcomes:
            self.db.log_alert_dispatch(
                incident_id=incident_id,
                camera_id=camera_id,
                channel=o.channel,
                recipient=o.recipient,
                status=o.status,
                error_message=o.error_message,
            )

        return {
            "incident_id": incident_id,
            "snapshot_filename": res.snapshot_filename,
            "outcomes": [asdict(o) for o in res.outcomes],
        }
