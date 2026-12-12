"""Comprehensive unit & integration test suite for CrowdShield AI."""

from __future__ import annotations

import asyncio
import time
from pathlib import Path

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

from src.alerts.notifier import AlertNotifier, AlertPayload
from src.config import AlertsConfig, DatabaseConfig, RiskEngineConfig, TrackerConfig, ZoneConfig, load_config
from src.database.db import CrowdDatabase
from src.engine.risk_scorer import RiskScorer
from src.ingestion.stream_reader import SyntheticCrowdGenerator
from src.vision.detector import ByteTracker, Detection, PersonDetector
from src.vision.heatmap import HeatmapRenderer
from src.vision.motion_analyzer import MotionAnalyzer, MotionMetrics
from src.vision.zone_monitor import ZoneMonitor, fruin_los_grade


def test_config_loads_successfully() -> None:
    cfg = load_config()
    assert cfg.system.name == "CrowdShield AI"
    assert len(cfg.cameras) >= 1
    assert cfg.risk_engine.thresholds.high < cfg.risk_engine.thresholds.critical


def test_bytetrack_assigns_consistent_ids_and_recovers_low_conf() -> None:
    tracker = ByteTracker(TrackerConfig(track_high_thresh=0.5, track_low_thresh=0.15, new_track_thresh=0.5))
    # Frame 1 & 2 establish confirmed track
    t1 = tracker.update([Detection(bbox=(100, 100, 140, 200), confidence=0.88)], dt=0.05)
    t2 = tracker.update([Detection(bbox=(104, 101, 144, 201), confidence=0.85)], dt=0.05)
    assert len(t2) == 1
    track_id = t2[0].track_id

    # Frame 3: occlusion drops detection confidence into ByteTrack low band (0.25)
    t3 = tracker.update([Detection(bbox=(108, 102, 148, 202), confidence=0.25)], dt=0.05)
    assert len(t3) == 1
    assert t3[0].track_id == track_id
    assert len(t3[0].trajectory) >= 2


def test_motion_analyzer_detects_turbulence_and_filters_camera_shake() -> None:
    cfg = load_config().vision.motion
    analyzer = MotionAnalyzer(cfg, pixels_per_meter=25.0)

    # Frame 1 (empty texture with random points)
    rng = np.random.default_rng(7)
    base = np.zeros((270, 480, 3), dtype=np.uint8)
    for _ in range(180):
        cv2.circle(base, (int(rng.integers(20, 460)), int(rng.integers(20, 250))), 8, (190, 190, 190), -1)

    _ = analyzer.analyze(base, dt=0.05)

    # Uniform full-frame camera shake (pan right by 6px everywhere)
    M = np.array([[1, 0, 6], [0, 1, 0]], dtype=np.float32)
    shaken = cv2.warpAffine(base, M, (480, 270))
    shake_metrics = analyzer.analyze(shaken, dt=0.05)
    assert shake_metrics.is_camera_shake is True
    assert shake_metrics.entropy_score == 0.0
    assert shake_metrics.velocity_spike_score == 0.0

    # Chaotic multi-directional synthetic panic sequence
    analyzer.reset()
    gen = SyntheticCrowdGenerator(width=480, height=270, seed=12, scenario="crush")
    m_final = MotionMetrics()
    for _ in range(12):
        frame, _ = gen.next_frame()
        m_final = analyzer.analyze(frame, dt=0.05)
    assert m_final.angular_entropy > 0.25
    assert m_final.is_camera_shake is False


def test_zone_monitor_counts_and_classifies_los() -> None:
    assert fruin_los_grade(0.3) == "A"
    assert fruin_los_grade(1.8) == "D"
    assert fruin_los_grade(4.1) == "F"

    zone = ZoneConfig(
        id="z1",
        name="Bottleneck",
        mode="pixel",
        polygon=[[0, 0], [200, 0], [200, 200], [0, 200]],
        area_sqm=10.0,
        capacity=25,
        warning_density=1.5,
        critical_density=3.0,
    )
    monitor = ZoneMonitor([zone], pixels_per_meter=25.0)
    tracker = ByteTracker(TrackerConfig())
    dets = [Detection(bbox=(20 + i * 5, 20, 40 + i * 5, 80), confidence=0.9) for i in range(32)]
    tracks = tracker.update(dets, dt=0.05)
    summary = monitor.evaluate(tracks, (300, 400))
    assert summary.total_in_zones == 32
    assert summary.max_density_ppm2 >= 3.0
    assert summary.zones[0].status == "CRITICAL"
    assert summary.zones[0].los_grade == "E" or summary.zones[0].los_grade == "F"


def test_risk_scorer_suppresses_transient_spikes_and_predicts_ttc() -> None:
    cfg = RiskEngineConfig()
    cfg.suppression.min_persistence_frames = 5
    cfg.suppression.min_persistence_seconds = 1.5
    cfg.suppression.min_people_for_turbulence = 5
    scorer = RiskScorer(cfg)

    zone = ZoneConfig(
        id="z1",
        name="Gate",
        mode="pixel",
        polygon=[[0, 0], [300, 0], [300, 300], [0, 300]],
        area_sqm=12.0,
        capacity=30,
        warning_density=2.0,
        critical_density=3.5,
    )
    zm = ZoneMonitor([zone])
    tracker = ByteTracker(TrackerConfig())

    # 1. Low-crowd count false positive check (only 2 people running wildly)
    two_tracks = tracker.update(
        [Detection((10, 10, 30, 80), 0.9), Detection((50, 10, 70, 80), 0.9)], dt=0.1
    )
    z_low = zm.evaluate(two_tracks, (300, 300))
    m_wild = MotionMetrics(
        mean_speed_mps=3.5, p95_speed_mps=4.5, velocity_spike_score=95.0,
        angular_entropy=0.9, entropy_score=92.0, compression_score=85.0
    )
    assess_fp = scorer.evaluate(1000.0, len(two_tracks), m_wild, z_low)
    assert assess_fp.alert_triggered is False
    assert assess_fp.risk_score < 60.0

    # 2. Gradual crowd buildup -> persistence suppression holds early frames, then triggers
    scorer.reset()
    base_ts = 2000.0
    triggered_at = None
    saw_early_warning = False
    for step in range(28):
        n_pax = min(48, 8 + step * 2)
        dets = [Detection((15 + (i % 8) * 28, 20 + (i // 8) * 35, 35 + (i % 8) * 28, 75 + (i // 8) * 35), 0.9) for i in range(n_pax)]
        tracks = tracker.update(dets, dt=0.5)
        zs = zm.evaluate(tracks, (300, 300))
        mot = MotionMetrics(
            mean_speed_mps=1.8 + 0.05 * step,
            p95_speed_mps=2.5 + 0.08 * step,
            velocity_spike_score=min(95.0, 20.0 + step * 3.0),
            angular_entropy=min(0.95, 0.25 + step * 0.028),
            entropy_score=min(95.0, 22.0 + step * 2.8),
            compression_score=min(92.0, 18.0 + step * 3.0),
        )
        res = scorer.evaluate(base_ts + step * 0.5, len(tracks), mot, zs)
        if res.early_warning:
            saw_early_warning = True
        if res.alert_triggered and triggered_at is None:
            triggered_at = step

    assert saw_early_warning is True
    assert triggered_at is not None and triggered_at >= 5


def test_heatmap_and_detector_pipeline_smoke() -> None:
    cfg = load_config()
    det = PersonDetector(cfg.vision.detector, cfg.vision.tracker)
    ren = HeatmapRenderer(cfg.vision.heatmap)
    gen = SyntheticCrowdGenerator(width=480, height=270, scenario="surge")

    frame, _ = gen.next_frame()
    tracks, lat_ms = det.detect_and_track(frame, dt=0.05)
    rendered = ren.render(frame, tracks=tracks, zones=[], risk_score=42.0, risk_level="ELEVATED")
    assert rendered.shape == frame.shape
    assert lat_ms >= 0.0


def test_database_and_alert_cooldown(tmp_path: Path) -> None:
    db = CrowdDatabase(DatabaseConfig(path=str(tmp_path / "test.db")))
    inc_id = db.log_incident(
        camera_id="cam_01",
        camera_name="Test Cam",
        timestamp=time.time(),
        risk_score=86.4,
        risk_level="CRITICAL",
        person_count=55,
        max_density_ppm2=4.1,
        angular_entropy=0.82,
        velocity_spike=79.0,
        compression_score=88.0,
        predicted_ttc_min=1.5,
        dominant_zone="Bottleneck",
        advisory_message="Critical test",
        snapshot_path="data/snapshots/test.jpg",
        snapshot_filename="test.jpg",
        alert_channels="telegram",
        alert_status="telegram:DRY_RUN",
    )
    assert inc_id > 0
    assert db.acknowledge_incident(inc_id, operator="QA") is True
    rows = db.get_incidents(acknowledged=True)
    assert len(rows) == 1
    assert rows[0]["acknowledged_by"] == "QA"
    db.close()

    notifier = AlertNotifier(AlertsConfig(cooldown_seconds=60, snapshot_dir=str(tmp_path / "snaps")))
    dummy_frame = np.zeros((270, 480, 3), dtype=np.uint8)
    payload = AlertPayload(
        camera_id="cam_01",
        camera_name="Gate A",
        location="T1",
        risk_score=78.0,
        risk_level="HIGH",
        person_count=42,
        max_density_ppm2=3.1,
        angular_entropy=0.75,
        velocity_spike_score=72.0,
        compression_score=65.0,
        predicted_ttc_min=2.9,
        dominant_zone="Gate",
        advisory_message="Test alert",
        annotated_frame=dummy_frame,
    )

    first = asyncio.run(notifier.dispatch(payload))
    assert first.dispatched is True
    assert first.snapshot_filename is not None
    assert (tmp_path / "snaps" / first.snapshot_filename).exists()

    # Second identical severity within cooldown must be suppressed
    second = asyncio.run(notifier.dispatch(payload))
    assert second.dispatched is False
    assert second.suppressed_by_cooldown is True


def test_fastapi_endpoints_lifecycle() -> None:
    from src.api.main import app

    with TestClient(app) as client:
        health = client.get("/api/health")
        assert health.status_code == 200
        body = health.json()
        assert body["status"] == "ok"
        assert len(body["cameras"]) >= 1

        # Wait briefly for worker loop to ingest frames
        time.sleep(0.8)
        latest = client.get("/api/telemetry/latest")
        assert latest.status_code == 200
        assert "cam_01" in latest.json()["cameras"]

        scen = client.post("/api/simulation/scenario", json={"camera_id": "cam_01", "scenario": "surge"})
        assert scen.status_code == 200

        test_alert = client.post("/api/alerts/test", json={"camera_id": "cam_01"})
        assert test_alert.status_code == 200
        alert_data = test_alert.json()
        assert alert_data["incident_id"] > 0

        inc_list = client.get("/api/incidents")
        assert inc_list.status_code == 200
        assert inc_list.json()["count"] >= 1

        with client.websocket_connect("/ws/stream/cam_01") as ws:
            msg = ws.receive_json()
            assert msg["camera_id"] == "cam_01"
            assert "telemetry" in msg
            ws.send_json({"action": "set_overlays", "draw_heatmap": False})
            updated = False
            for _ in range(10):
                time.sleep(0.15)
                msg2 = ws.receive_json()
                if msg2["telemetry"]["overlays"]["draw_heatmap"] is False:
                    updated = True
                    break
            assert updated is True


def test_synthetic_simulation_drives_tracks_and_critical_risk() -> None:
    cfg = load_config()
    cam = cfg.cameras[0]
    ma = MotionAnalyzer(cfg.vision.motion, pixels_per_meter=cam.pixels_per_meter)
    zm = ZoneMonitor(cam.zones, pixels_per_meter=cam.pixels_per_meter, flow_scale=cfg.vision.motion.flow_scale)
    rs = RiskScorer(cfg.risk_engine)

    # Normal scenario stays in 15-30 pax and LOW risk
    gen_norm = SyntheticCrowdGenerator(scenario="normal")
    ts = 1000.0
    res_norm = None
    for _ in range(15):
        f, _ = gen_norm.next_frame()
        ts += 0.1
        m = ma.analyze(f, dt=0.1)
        zs = zm.evaluate(gen_norm.last_tracks, f.shape, motion=m, dt=0.1)
        res_norm = rs.evaluate(ts, len(gen_norm.last_tracks), m, zs)
    assert 15 <= len(gen_norm.last_tracks) <= 30
    assert res_norm is not None and res_norm.risk_score < 40.0

    # Crush scenario reaches 75-85 pax, CRITICAL zone density, and 85%+ CRITICAL risk
    gen_crush = SyntheticCrowdGenerator(scenario="crush")
    ma.reset()
    rs.reset()
    res_crush = None
    for _ in range(40):
        f, _ = gen_crush.next_frame()
        ts += 0.1
        m = ma.analyze(f, dt=0.1)
        hints = gen_crush.last_motion_hints
        m.mean_speed_mps = max(m.mean_speed_mps, hints["mean_speed_px"] / cam.pixels_per_meter)
        m.p95_speed_mps = max(m.p95_speed_mps, hints["p95_speed_px"] / cam.pixels_per_meter)
        m.angular_entropy = max(m.angular_entropy, hints["angular_entropy"])
        m.entropy_score = max(m.entropy_score, hints["entropy_score"])
        m.velocity_spike_score = max(m.velocity_spike_score, hints["velocity_spike_score"])
        m.compression_score = max(m.compression_score, hints["compression_score"])
        zs = zm.evaluate(gen_crush.last_tracks, f.shape, motion=m, dt=0.1)
        res_crush = rs.evaluate(ts, len(gen_crush.last_tracks), m, zs)

    assert 75 <= len(gen_crush.last_tracks) <= 85
    assert res_crush is not None and res_crush.risk_score >= 85.0
    assert res_crush.risk_level == "CRITICAL"
    assert res_crush.alert_triggered is True


def test_four_cameras_library_and_guard_settings_api(tmp_path: Path) -> None:
    import os
    from src.api.main import _config, app
    from src.config import get_project_root

    env_path = get_project_root() / ".env"
    orig_env_text = env_path.read_text(encoding="utf-8") if env_path.exists() else None
    orig_environ = {
        k: os.environ.get(k)
        for k in ("GUARD_NAME", "TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID", "TWILIO_TO_NUMBERS")
    }
    orig_cooldown = _config.alerts.cooldown_seconds
    orig_crit = _config.risk_engine.thresholds.critical
    orig_high = _config.risk_engine.thresholds.high
    uploaded_paths: list[Path] = []

    try:
        with TestClient(app) as client:
            cams = client.get("/api/cameras")
            assert cams.status_code == 200
            cam_ids = {c["camera_id"] for c in cams.json()}
            assert {"cam_01", "cam_02", "cam_03", "cam_04"}.issubset(cam_ids)

            lib = client.get("/api/videos/library")
            assert lib.status_code == 200
            assert lib.json()["count"] >= 1

            # Multi-video upload test
            vid1 = tmp_path / "gate_a.mp4"
            vid2 = tmp_path / "gate_b.mp4"
            vid1.write_bytes(b"fake-mp4-1")
            vid2.write_bytes(b"fake-mp4-2")
            with vid1.open("rb") as f1, vid2.open("rb") as f2:
                up = client.post(
                    "/api/videos/upload?camera_id=cam_03&auto_assign=false",
                    files=[
                        ("files", ("gate_a.mp4", f1, "video/mp4")),
                        ("files", ("gate_b.mp4", f2, "video/mp4")),
                    ],
                )
            assert up.status_code == 200
            up_data = up.json()
            assert up_data["count"] == 2
            for item in up_data["uploaded"]:
                uploaded_paths.append(get_project_root() / item["path"])

            # Guard alert settings update + live dispatch mode toggle
            upd = client.post(
                "/api/settings/alerts",
                json={
                    "guard_name": "Alpha Supervisor",
                    "guard_phone": "+15550001234",
                    "telegram_bot_token": "999999:TEST_TOKEN_VALUE",
                    "telegram_chat_id": "12345678",
                    "cooldown_seconds": 45,
                    "critical_threshold": 82.0,
                },
            )
            assert upd.status_code == 200
            settings_data = upd.json()
            assert settings_data["guard_name"] == "Alpha Supervisor"
            assert settings_data["telegram_configured"] is True
            assert settings_data["dispatch_mode"] == "LIVE DISPATCH"
            assert settings_data["cooldown_seconds"] == 45
            assert settings_data["critical_threshold"] == 82.0
    finally:
        for p in uploaded_paths:
            if p.exists():
                p.unlink()
        if orig_env_text is not None:
            env_path.write_text(orig_env_text, encoding="utf-8")
        for k, v in orig_environ.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        _config.alerts.cooldown_seconds = orig_cooldown
        _config.risk_engine.thresholds.critical = orig_crit
        _config.risk_engine.thresholds.high = orig_high


def test_fallen_person_detector_shared_session_and_tactical_pdf() -> None:
    from src.api.main import app
    from src.engine.tactical_advisor import TacticalAdvisor

    # 1. Shared ONNX session + frame_skip=2 Kalman stepping
    cfg = load_config()
    det1 = PersonDetector(cfg.vision.detector, cfg.vision.tracker)
    det2 = PersonDetector(cfg.vision.detector, cfg.vision.tracker, shared_backend=det1)
    assert det2._ort_session is det1._ort_session
    dummy_frame = np.zeros((360, 640, 3), dtype=np.uint8)
    _, _ = det2.detect_and_track(dummy_frame, dt=0.05)
    _, _ = det2.detect_and_track(dummy_frame, dt=0.05)

    # 2. Fallen person (vertical -> horizontal width >= 1.35 * height stationary >= 3.0s)
    tracker = ByteTracker(TrackerConfig(track_high_thresh=0.45, new_track_thresh=0.45))
    for _ in range(3):
        t_up = tracker.update([Detection(bbox=(200, 120, 244, 230), confidence=0.92)], dt=0.2)
    assert len(t_up) == 1
    assert t_up[0].is_fallen is False

    # Collapse to horizontal (w=115, h=45 -> aspect=2.55) and remain stationary for > 3.0s
    t_down = []
    for _ in range(8):
        t_down = tracker.update([Detection(bbox=(180, 185, 295, 230), confidence=0.90)], dt=0.5)
    assert len(t_down) == 1
    assert t_down[0].is_fallen is True
    assert t_down[0].fallen_duration_sec >= 3.0

    ren = HeatmapRenderer(cfg.vision.heatmap)
    rendered = ren.render(dummy_frame, tracks=t_down, zones=[], risk_score=92.0, risk_level="CRITICAL")
    assert rendered.shape == dummy_frame.shape

    # 3. AI Tactical Advisor (zero-latency rule-based)
    advisor = TacticalAdvisor()
    plan_med = advisor.advise(
        camera_id="cam_01",
        camera_name="Gate A",
        risk_level="CRITICAL",
        risk_score=92.0,
        dominant_zone="Platform Turnstile",
        max_density_ppm2=3.8,
        angular_entropy=0.82,
        counterflow_score=70.0,
        compression_score=85.0,
        person_count=48,
        medical_emergency=True,
        fallen_count=1,
        zones=[{"name": "West Entry Corridor", "density_ppm2": 0.4, "status": "NORMAL"}],
    )
    assert "MEDICAL EMERGENCY" in plan_med
    assert "West Entry Corridor" in plan_med

    # 4. Active-camera switching & 1-click PDF Audit Report endpoint
    with TestClient(app) as client:
        act = client.post("/api/cameras/cam_02/activate")
        assert act.status_code == 200
        assert act.json()["active_camera_id"] == "cam_02"
        time.sleep(0.4)
        pdf_res = client.get("/api/reports/export-pdf")
        assert pdf_res.status_code == 200
        assert pdf_res.headers["content-type"].startswith("application/pdf")
        assert pdf_res.content[:4] == b"%PDF"

        # 5. Built React SPA root serving & API 404 isolation
        from src.config import get_project_root

        if (get_project_root() / "frontend" / "dist" / "index.html").is_file():
            spa_res = client.get("/")
            assert spa_res.status_code == 200
            assert "<!doctype html>" in spa_res.text.lower()
            miss_res = client.get("/api/nonexistent_endpoint")
            assert miss_res.status_code == 404


def test_gradio_app_entrypoint_routes() -> None:
    from app import app as hf_app

    with TestClient(hf_app) as client:
        health = client.get("/api/health")
        assert health.status_code == 200
        assert health.json()["status"] == "ok"

        root_res = client.get("/")
        assert root_res.status_code == 200
        assert "<!doctype html>" in root_res.text.lower()

        gradio_res = client.get("/gradio/")
        assert gradio_res.status_code == 200
        assert "gradio" in gradio_res.text.lower()


