"""Multi-threaded RTSP, local video, webcam, and synthetic crowd stream ingestion."""

from __future__ import annotations

import logging
import math
import queue
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Deque, Dict, List, Literal, Optional, Tuple, Union

import cv2
import numpy as np

from src.config import CameraConfig, get_project_root
from src.vision.detector import Track

logger = logging.getLogger(__name__)

ScenarioType = Literal["auto_cycle", "normal", "surge", "counterflow", "crush"]


@dataclass
class FramePacket:
    """Container for a single ingested video frame and source metadata."""

    camera_id: str
    frame_id: int
    timestamp: float
    frame: np.ndarray
    width: int
    height: int
    source_fps: float
    is_synthetic: bool = False
    scenario: str = "live"
    simulated_tracks: Optional[List[Track]] = None
    simulated_motion: Optional[Dict[str, float]] = None


@dataclass
class StreamStatus:
    """Operational telemetry for an active camera stream reader."""

    camera_id: str
    source: str
    connected: bool
    is_synthetic: bool
    scenario: str
    actual_fps: float
    target_fps: int
    frames_read: int
    dropped_frames: int
    reconnect_count: int
    last_error: Optional[str] = None


class _SyntheticAgent:
    """Simulated pedestrian agent with social-force-like kinematics."""

    def __init__(
        self,
        rng: np.random.Generator,
        width: int,
        height: int,
        group: int,
        agent_id: int = 1,
    ) -> None:
        self.rng = rng
        self.width = width
        self.height = height
        self.group = group
        self.agent_id = agent_id
        self.phase = float(rng.uniform(0, 2 * math.pi))
        self.trajectory: Deque[Tuple[float, float]] = deque(maxlen=24)
        self.jacket_color = tuple(
            int(c)
            for c in rng.choice(
                [
                    (190, 125, 70),
                    (75, 130, 195),
                    (145, 165, 95),
                    (175, 175, 185),
                    (90, 95, 165),
                    (205, 155, 85),
                    (130, 110, 160),
                ]
            )
        )
        self.pants_color = (45, 50, 62)
        self.reset(group)

    def reset(self, group: Optional[int] = None) -> None:
        if group is not None:
            self.group = group
        if self.group == 0:
            self.x = float(self.rng.uniform(25, self.width * 0.22))
            self.y = float(self.rng.uniform(self.height * 0.26, self.height * 0.84))
            self.vx = float(self.rng.uniform(1.8, 3.4))
            self.vy = float(self.rng.uniform(-0.4, 0.4))
        else:
            self.x = float(self.rng.uniform(self.width * 0.78, self.width - 25))
            self.y = float(self.rng.uniform(self.height * 0.26, self.height * 0.84))
            self.vx = float(-self.rng.uniform(1.8, 3.4))
            self.vy = float(self.rng.uniform(-0.4, 0.4))
        self.trajectory.clear()
        self.trajectory.append((self.x, self.y))


class SyntheticCrowdGenerator:
    """Procedural realistic concourse/stadium video generator for zero-dependency demos & fallback."""

    def __init__(
        self,
        width: int = 960,
        height: int = 540,
        seed: int = 42,
        mode: str = "station_concourse",
        scenario: ScenarioType = "auto_cycle",
    ) -> None:
        self.width = width
        self.height = height
        self.mode = mode
        self.scenario: ScenarioType = scenario
        self.rng = np.random.default_rng(seed)
        self.frame_idx = 0
        self.start_time = time.monotonic()
        self.background = self._build_environment_background()
        self.agents: List[_SyntheticAgent] = [
            _SyntheticAgent(self.rng, width, height, i % 2, agent_id=i + 1) for i in range(95)
        ]
        self.last_tracks: List[Track] = []
        self.last_motion_hints: Dict[str, float] = {}

    def set_scenario(self, scenario: ScenarioType) -> None:
        self.scenario = scenario
        self.start_time = time.monotonic()

    def _build_environment_background(self) -> np.ndarray:
        bg = np.full((self.height, self.width, 3), (26, 30, 38), dtype=np.uint8)

        # Concourse floor gradient & perspective grid tiles
        floor_top = int(self.height * 0.18)
        for y in range(floor_top, self.height):
            t = (y - floor_top) / max(1, self.height - floor_top)
            shade = int(34 + 22 * t)
            bg[y, :] = (shade, shade + 4, shade + 10)

        # Subtle tiled lines
        for x in range(0, self.width, 64):
            cv2.line(bg, (x, floor_top), (x, self.height), (42, 48, 58), 1)
        for y in range(floor_top, self.height, 48):
            cv2.line(bg, (0, y), (self.width, y), (42, 48, 58), 1)

        # Top architectural wall & gate signage
        cv2.rectangle(bg, (0, 0), (self.width, floor_top), (18, 22, 29), -1)
        cv2.line(bg, (0, floor_top), (self.width, floor_top), (64, 82, 108), 2)

        # Turnstile / Gate bottleneck pillars
        gate_y1 = int(self.height * 0.25)
        gate_y2 = int(self.height * 0.36)
        gate_x_l = int(self.width * 0.34)
        gate_x_r = int(self.width * 0.66)
        for px in (gate_x_l, int(self.width * 0.50), gate_x_r):
            cv2.rectangle(bg, (px - 10, gate_y1), (px + 10, gate_y2), (72, 84, 102), -1)
            cv2.rectangle(bg, (px - 10, gate_y1), (px + 10, gate_y2), (110, 130, 155), 1)

        # Yellow safety tactile floor strips
        cv2.line(
            bg,
            (int(self.width * 0.26), int(self.height * 0.86)),
            (int(self.width * 0.74), int(self.height * 0.86)),
            (45, 140, 175),
            2,
        )
        if "overbridge" in self.mode:
            label = "NORTH PLATFORM OVERBRIDGE"
        elif "exit" in self.mode:
            label = "MAIN EXIT FUNNEL B"
        elif "station" in self.mode or "cam_01" in self.mode:
            label = "TERMINAL 1 CONCOURSE"
        else:
            label = "STADIUM SECTOR B GATE 4"
        cv2.putText(
            bg,
            label,
            (24, 38),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.6,
            (130, 150, 175),
            1,
            cv2.LINE_AA,
        )
        return bg

    def _current_phase(self) -> Tuple[str, int, float, float, float]:
        """Return (phase_name, active_count, speed_mult, turbulence, convergence)."""
        if self.scenario == "normal":
            return ("normal", 22, 1.0, 0.12, 0.0)
        if self.scenario == "surge":
            return ("surge", 56, 1.65, 0.56, 0.78)
        if self.scenario == "counterflow":
            return ("counterflow", 70, 2.25, 0.88, 0.50)
        if self.scenario == "crush":
            return ("crush", 84, 2.90, 0.98, 0.96)

        # auto_cycle: 80s progression demonstrating early warning 2-5 min forecast dynamics
        elapsed = (time.monotonic() - self.start_time) % 80.0
        if elapsed < 18.0:
            return ("normal", 20, 1.0, 0.10, 0.0)
        if elapsed < 38.0:
            prog = (elapsed - 18.0) / 20.0
            return ("surge", int(24 + 34 * prog), 1.1 + 0.5 * prog, 0.18 + 0.35 * prog, 0.30 + 0.42 * prog)
        if elapsed < 60.0:
            prog = (elapsed - 38.0) / 22.0
            return ("crush", int(58 + 26 * prog), 1.65 + 1.15 * prog, 0.58 + 0.40 * prog, 0.75 + 0.22 * prog)
        prog = (elapsed - 60.0) / 20.0
        return ("dispersal", max(20, int(84 - 62 * prog)), max(1.0, 2.0 - prog), max(0.15, 0.7 - 0.55 * prog), max(0.0, 0.5 - 0.5 * prog))

    def next_frame(self) -> Tuple[np.ndarray, str]:
        frame = self.background.copy()
        phase_name, active_count, speed_mult, turbulence, convergence = self._current_phase()

        cx = self.width * 0.50
        cy = self.height * 0.57
        min_y = self.height * 0.24
        max_y = self.height * 0.87

        active = self.agents[:active_count]
        for idx, ag in enumerate(active):
            ag.phase += 0.24 * speed_mult

            # Directional target force
            if convergence > 0.25:
                dx = cx - ag.x
                dy = cy - ag.y
                dist = max(12.0, math.hypot(dx, dy))
                # Pull strongly into the bottleneck zone while keeping dense turbulent swirl inside
                radial_pull = convergence * (3.2 if dist > 110 else 2.2 if dist > 32 else -0.7)
                swirl = turbulence * 2.4 * (1.0 if idx % 2 == 0 else -1.0)
                tx = (dx / dist) * radial_pull - (dy / dist) * swirl
                ty = (dy / dist) * radial_pull + (dx / dist) * swirl
                jitter_x = float(self.rng.normal(0, 1.8 * turbulence))
                jitter_y = float(self.rng.normal(0, 1.8 * turbulence))
                ag.vx = 0.70 * ag.vx + 0.30 * (tx + jitter_x) * speed_mult
                ag.vy = 0.70 * ag.vy + 0.30 * (ty + jitter_y) * speed_mult
            else:
                base_vx = 2.2 if ag.group == 0 else -2.2
                jitter_y = float(self.rng.normal(0, 0.35 + turbulence))
                ag.vx = 0.85 * ag.vx + 0.15 * base_vx * speed_mult
                ag.vy = 0.85 * ag.vy + 0.15 * jitter_y

            # Clamp velocities
            max_v = 7.2 * speed_mult
            mag = math.hypot(ag.vx, ag.vy)
            if mag > max_v:
                ag.vx = (ag.vx / mag) * max_v
                ag.vy = (ag.vy / mag) * max_v

            ag.x += ag.vx
            ag.y += ag.vy

            if ag.y < min_y:
                ag.y = min_y
                ag.vy = abs(ag.vy) + 0.5
            elif ag.y > max_y:
                ag.y = max_y
                ag.vy = -abs(ag.vy) - 0.5

            if ag.x < 18 or ag.x > self.width - 18:
                if convergence > 0.4:
                    ag.x = float(np.clip(ag.x, 22, self.width - 22))
                    ag.vx *= -0.8
                else:
                    ag.reset()

        # Depth-sort by y coordinate so nearer people occlude farther ones realistically
        tracks: List[Track] = []
        angles: List[float] = []
        speeds_px: List[float] = []
        for ag in sorted(active, key=lambda a: a.y):
            depth_scale = 0.78 + 0.42 * ((ag.y - min_y) / max(1.0, max_y - min_y))
            px = int(ag.x)
            py = int(ag.y)
            body_h = int(34 * depth_scale)
            body_w = int(14 * depth_scale)
            head_r = max(4, int(5.5 * depth_scale))
            stride = int(math.sin(ag.phase) * 4.5 * depth_scale)

            # Ground shadow
            cv2.ellipse(
                frame,
                (px, py + 2),
                (int(body_w * 0.75), max(3, int(4 * depth_scale))),
                0,
                0,
                360,
                (16, 18, 22),
                -1,
            )
            # Legs (animated stride)
            hip_y = py - int(body_h * 0.38)
            cv2.line(frame, (px - 3, hip_y), (px - 4 - stride, py), ag.pants_color, max(2, int(3 * depth_scale)))
            cv2.line(frame, (px + 3, hip_y), (px + 4 + stride, py), ag.pants_color, max(2, int(3 * depth_scale)))
            # Torso jacket
            shoulder_y = py - int(body_h * 0.78)
            cv2.rectangle(
                frame,
                (px - body_w // 2, shoulder_y),
                (px + body_w // 2, hip_y + 2),
                ag.jacket_color,
                -1,
            )
            # Head
            cv2.circle(frame, (px, shoulder_y - head_r), head_r, (195, 165, 145), -1)
            cv2.circle(frame, (px, shoulder_y - head_r - 1), head_r, (42, 34, 32), 1)

            ag.trajectory.append((float(ag.x), float(ag.y)))
            x1 = float(max(0.0, ag.x - body_w * 0.65))
            y1 = float(max(0.0, shoulder_y - head_r * 2.0))
            x2 = float(min(float(self.width - 1), ag.x + body_w * 0.65))
            y2 = float(min(float(self.height - 1), float(py)))
            vx_px = float(ag.vx * 12.0)
            vy_px = float(ag.vy * 12.0)
            spd_px = float(math.hypot(vx_px, vy_px))
            speeds_px.append(spd_px)
            angles.append(math.atan2(ag.vy, ag.vx) % (2.0 * math.pi))
            tracks.append(
                Track(
                    track_id=ag.agent_id,
                    bbox=(x1, y1, x2, y2),
                    confidence=0.94,
                    center=(0.5 * (x1 + x2), 0.5 * (y1 + y2)),
                    footpoint=(float(ag.x), float(ag.y)),
                    velocity=(vx_px, vy_px),
                    speed_px=spd_px,
                    age=self.frame_idx + 1,
                    hits=self.frame_idx + 1,
                    time_since_update=0,
                    trajectory=list(ag.trajectory),
                )
            )

        self.last_tracks = tracks
        # Compute ground-truth kinematic hints for synthetic crowd telemetry
        sim_entropy = float(np.clip(turbulence * 0.92, 0.05, 0.98))
        if len(angles) >= 4:
            hist, _ = np.histogram(np.asarray(angles), bins=16, range=(0.0, 2.0 * math.pi))
            hsum = float(np.sum(hist))
            if hsum > 0:
                probs = hist / hsum
                nz = probs[probs > 1e-9]
                ang_ent = float(np.clip(-np.sum(nz * np.log(nz)) / math.log(16), 0.0, 1.0))
                sim_entropy = max(sim_entropy, ang_ent)
        mean_spd = float(np.mean(speeds_px)) if speeds_px else 0.0
        p95_spd = float(np.percentile(speeds_px, 95)) if speeds_px else 0.0
        self.last_motion_hints = {
            "mean_speed_px": mean_spd,
            "p95_speed_px": p95_spd,
            "angular_entropy": round(sim_entropy, 4),
            "entropy_score": round(float(np.clip(sim_entropy * 100.0, 0.0, 100.0)), 2),
            "velocity_spike_score": round(float(np.clip((speed_mult - 1.0) * 46.0, 0.0, 96.0)), 2),
            "compression_score": round(float(np.clip(convergence * 94.0, 0.0, 96.0)), 2),
            "counterflow_score": round(float(np.clip(turbulence * 88.0, 0.0, 95.0)), 2),
        }

        self.frame_idx += 1
        return frame, phase_name


class StreamReader:
    """Multi-threaded camera/video stream reader with bounded drop-oldest queue."""

    def __init__(self, camera_config: CameraConfig, queue_size: int = 2) -> None:
        self.config = camera_config
        self.queue: queue.Queue[FramePacket] = queue.Queue(maxsize=queue_size)
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._lock = threading.Lock()

        self._source: Union[str, int] = camera_config.source
        self._synthetic_gen: Optional[SyntheticCrowdGenerator] = None
        self._desired_scenario: Optional[ScenarioType] = None
        self._connected = False
        self._is_synthetic = False
        self._scenario: str = "live"
        self._frames_read = 0
        self._dropped_frames = 0
        self._reconnect_count = 0
        self._last_error: Optional[str] = None
        self._actual_fps = float(camera_config.fps_target)
        self._force_reopen = False
        self._standby = False

    def set_standby(self, standby: bool) -> None:
        with self._lock:
            self._standby = standby

    def is_standby(self) -> bool:
        with self._lock:
            return self._standby

    def _sleep_interruptible(self, duration_sec: float, initial_standby: bool) -> None:
        deadline = time.monotonic() + max(0.0, duration_sec)
        while not self._stop_event.is_set():
            with self._lock:
                if self._force_reopen or self._standby != initial_standby:
                    return
            rem = deadline - time.monotonic()
            if rem <= 0:
                return
            time.sleep(min(0.1, rem))

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._capture_loop,
            name=f"StreamReader-{self.config.id}",
            daemon=True,
        )
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2.5)
        self._connected = False

    def switch_source(self, source: Union[str, int]) -> None:
        with self._lock:
            self._source = source
            self._force_reopen = True
            self._last_error = None
        # Drain stale frames
        while not self.queue.empty():
            try:
                self.queue.get_nowait()
            except queue.Empty:
                break

    def set_synthetic_scenario(self, scenario: ScenarioType) -> bool:
        with self._lock:
            self._desired_scenario = scenario
            self._scenario = scenario
            if self._synthetic_gen is not None:
                self._synthetic_gen.set_scenario(scenario)
                return True
        return False

    def read(self, timeout: float = 0.5) -> Optional[FramePacket]:
        try:
            return self.queue.get(timeout=timeout)
        except queue.Empty:
            return None

    def get_status(self) -> StreamStatus:
        with self._lock:
            return StreamStatus(
                camera_id=self.config.id,
                source=str(self._source),
                connected=self._connected,
                is_synthetic=self._is_synthetic,
                scenario=self._scenario,
                actual_fps=round(self._actual_fps, 1),
                target_fps=self.config.fps_target,
                frames_read=self._frames_read,
                dropped_frames=self._dropped_frames,
                reconnect_count=self._reconnect_count,
                last_error=self._last_error,
            )

    def _enqueue(self, packet: FramePacket) -> None:
        if self.queue.full():
            try:
                self.queue.get_nowait()
                self._dropped_frames += 1
            except queue.Empty:
                pass
        try:
            self.queue.put_nowait(packet)
        except queue.Full:
            self._dropped_frames += 1

    def _resolve_source(self, source: Union[str, int]) -> Union[str, int]:
        if isinstance(source, int):
            return source
        src_str = source.strip()
        if src_str.isdigit():
            return int(src_str)
        if src_str.startswith(("rtsp://", "http://", "https://", "synthetic://")):
            return src_str
        p = Path(src_str)
        if not p.is_absolute():
            p = get_project_root() / p
        return str(p)

    def _init_synthetic(self, mode_hint: str = "station_concourse") -> SyntheticCrowdGenerator:
        w, h = self.config.resolution
        seed = abs(hash(self.config.id)) % 10000
        with self._lock:
            initial_scen: ScenarioType = self._desired_scenario or "auto_cycle"
        gen = SyntheticCrowdGenerator(width=w, height=h, seed=seed, mode=mode_hint, scenario=initial_scen)
        with self._lock:
            self._synthetic_gen = gen
            self._is_synthetic = True
            self._connected = True
        return gen

    def _capture_loop(self) -> None:
        target_interval = 1.0 / max(1, self.config.fps_target)
        backoff = 1.0
        cap: Optional[cv2.VideoCapture] = None

        while not self._stop_event.is_set():
            with self._lock:
                raw_source = self._source
                self._force_reopen = False

            resolved = self._resolve_source(raw_source)

            # Mode 1: Explicit synthetic stream
            if isinstance(resolved, str) and resolved.startswith("synthetic://"):
                mode = resolved.replace("synthetic://", "") or "station_concourse"
                gen = self._init_synthetic(mode)
                self._run_synthetic_loop(gen, target_interval)
                continue

            # Mode 2: Local video file / RTSP / Webcam via OpenCV
            is_file = isinstance(resolved, str) and not resolved.startswith(("rtsp://", "http://", "https://"))
            if is_file and not Path(resolved).exists():
                msg = f"Video file not found: {resolved}"
                if self.config.fallback_synthetic:
                    logger.warning("[%s] %s — falling back to synthetic crowd simulator.", self.config.id, msg)
                    with self._lock:
                        self._last_error = f"{msg} (synthetic fallback active)"
                    gen = self._init_synthetic("station_concourse")
                    self._run_synthetic_loop(gen, target_interval)
                    continue
                with self._lock:
                    self._connected = False
                    self._last_error = msg
                time.sleep(min(backoff, 5.0))
                backoff = min(backoff * 1.5, 10.0)
                continue

            try:
                if isinstance(resolved, str) and resolved.startswith("rtsp://"):
                    cap = cv2.VideoCapture(resolved, cv2.CAP_FFMPEG)
                    cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
                else:
                    cap = cv2.VideoCapture(resolved)

                if not cap.isOpened():
                    raise RuntimeError(f"Unable to open capture source: {resolved}")

                native_fps = cap.get(cv2.CAP_PROP_FPS)
                if not native_fps or math.isnan(native_fps) or native_fps <= 1.0 or native_fps > 120.0:
                    native_fps = float(self.config.fps_target)

                with self._lock:
                    self._connected = True
                    self._is_synthetic = False
                    self._synthetic_gen = None
                    self._scenario = "live"
                    self._last_error = None

                backoff = 1.0
                fps_timer = time.monotonic()
                fps_count = 0

                while not self._stop_event.is_set():
                    with self._lock:
                        if self._force_reopen:
                            break

                    t0 = time.monotonic()
                    ret, frame = cap.read()
                    if not ret or frame is None:
                        if is_file and self.config.loop:
                            cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                            continue
                        raise RuntimeError("Stream ended or failed to read frame")

                    tw, th = self.config.resolution
                    if frame.shape[1] != tw or frame.shape[0] != th:
                        frame = cv2.resize(frame, (tw, th), interpolation=cv2.INTER_AREA)

                    self._frames_read += 1
                    fps_count += 1
                    now = time.monotonic()
                    if now - fps_timer >= 1.0:
                        self._actual_fps = fps_count / (now - fps_timer)
                        fps_timer = now
                        fps_count = 0

                    self._enqueue(
                        FramePacket(
                            camera_id=self.config.id,
                            frame_id=self._frames_read,
                            timestamp=time.time(),
                            frame=frame,
                            width=tw,
                            height=th,
                            source_fps=float(native_fps),
                            is_synthetic=False,
                            scenario="live",
                        )
                    )

                    elapsed = time.monotonic() - t0
                    standby_now = self.is_standby()
                    eff_interval = 2.0 if standby_now else target_interval
                    sleep_for = eff_interval - elapsed
                    if sleep_for > 0:
                        self._sleep_interruptible(sleep_for, standby_now)

            except Exception as exc:
                logger.warning("[%s] Stream issue: %s", self.config.id, exc)
                with self._lock:
                    self._connected = False
                    self._reconnect_count += 1
                    self._last_error = str(exc)

                if self.config.fallback_synthetic and not self._force_reopen:
                    logger.info("[%s] Switching to synthetic fallback stream.", self.config.id)
                    gen = self._init_synthetic("station_concourse")
                    self._run_synthetic_loop(gen, target_interval)
                else:
                    time.sleep(backoff)
                    backoff = min(backoff * 1.5, 10.0)
            finally:
                if cap is not None:
                    cap.release()
                    cap = None

    def _run_synthetic_loop(self, gen: SyntheticCrowdGenerator, target_interval: float) -> None:
        fps_timer = time.monotonic()
        fps_count = 0
        while not self._stop_event.is_set():
            with self._lock:
                if self._force_reopen:
                    return
            t0 = time.monotonic()
            frame, phase = gen.next_frame()
            self._frames_read += 1
            fps_count += 1
            now = time.monotonic()
            if now - fps_timer >= 1.0:
                self._actual_fps = fps_count / (now - fps_timer)
                fps_timer = now
                fps_count = 0

            with self._lock:
                self._scenario = phase

            self._enqueue(
                FramePacket(
                    camera_id=self.config.id,
                    frame_id=self._frames_read,
                    timestamp=time.time(),
                    frame=frame,
                    width=gen.width,
                    height=gen.height,
                    source_fps=float(self.config.fps_target),
                    is_synthetic=True,
                    scenario=phase,
                    simulated_tracks=list(gen.last_tracks),
                    simulated_motion=dict(gen.last_motion_hints),
                )
            )
            elapsed = time.monotonic() - t0
            standby_now = self.is_standby()
            eff_interval = 2.0 if standby_now else target_interval
            sleep_for = eff_interval - elapsed
            if sleep_for > 0:
                self._sleep_interruptible(sleep_for, standby_now)


class StreamManager:
    """Lifecycle manager for multiple concurrent camera StreamReaders."""

    def __init__(self, cameras: List[CameraConfig]) -> None:
        self.readers: Dict[str, StreamReader] = {
            cam.id: StreamReader(cam) for cam in cameras if cam.enabled
        }

    def start_all(self) -> None:
        for reader in self.readers.values():
            reader.start()

    def stop_all(self) -> None:
        for reader in self.readers.values():
            reader.stop()

    def get_reader(self, camera_id: str) -> Optional[StreamReader]:
        return self.readers.get(camera_id)

    def statuses(self) -> List[StreamStatus]:
        return [reader.get_status() for reader in self.readers.values()]
