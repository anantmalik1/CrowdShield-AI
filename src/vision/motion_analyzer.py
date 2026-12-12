"""Dense Farneback optical flow, velocity spike, directional entropy & compression analyzer."""

from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass
from typing import Deque, Optional

import cv2
import numpy as np

from src.config import MotionConfig


@dataclass
class MotionMetrics:
    """Instantaneous physical crowd dynamics derived from dense optical flow."""

    mean_speed_mps: float = 0.0
    p95_speed_mps: float = 0.0
    max_speed_mps: float = 0.0
    velocity_spike_score: float = 0.0
    angular_entropy: float = 0.0
    entropy_score: float = 0.0
    counterflow_score: float = 0.0
    compression_score: float = 0.0
    crowd_pressure: float = 0.0
    dominant_angle_deg: float = 0.0
    active_flow_ratio: float = 0.0
    is_camera_shake: bool = False
    flow_field: Optional[np.ndarray] = None


class MotionAnalyzer:
    """Computes Farneback optical flow and crowd-turbulence physics metrics."""

    def __init__(self, config: MotionConfig, pixels_per_meter: float = 25.0) -> None:
        self.config = config
        self.pixels_per_meter = max(1.0, float(pixels_per_meter))
        self._prev_gray: Optional[np.ndarray] = None
        self._speed_baseline: Deque[float] = deque(maxlen=max(10, config.baseline_window))

    def reset(self) -> None:
        self._prev_gray = None
        self._speed_baseline.clear()

    def analyze(self, frame: np.ndarray, dt: float = 0.05) -> MotionMetrics:
        scale = self.config.flow_scale
        target_w = max(64, int(round(frame.shape[1] * scale)))
        target_h = max(48, int(round(frame.shape[0] * scale)))

        resized = cv2.resize(frame, (target_w, target_h), interpolation=cv2.INTER_AREA)
        gray = cv2.cvtColor(resized, cv2.COLOR_BGR2GRAY)

        if self._prev_gray is None or self._prev_gray.shape != gray.shape:
            self._prev_gray = gray
            return MotionMetrics()

        flow = cv2.calcOpticalFlowFarneback(
            self._prev_gray,
            gray,
            None,
            pyr_scale=self.config.pyr_scale,
            levels=self.config.levels,
            winsize=self.config.winsize,
            iterations=self.config.iterations,
            poly_n=self.config.poly_n,
            poly_sigma=self.config.poly_sigma,
            flags=0,
        )
        self._prev_gray = gray

        u = flow[..., 0]
        v = flow[..., 1]
        mag, ang = cv2.cartToPolar(u, v, angleInDegrees=False)

        active_mask = mag >= self.config.min_flow_magnitude
        active_count = int(np.count_nonzero(active_mask))
        total_pixels = mag.size
        active_ratio = active_count / max(1, total_pixels)

        # Convert downscaled pixels/frame to meters/second
        px_to_mps = 1.0 / (scale * self.pixels_per_meter * max(dt, 1e-3))

        if active_count < 20:
            self._speed_baseline.append(0.0)
            return MotionMetrics(active_flow_ratio=round(active_ratio, 4), flow_field=flow)

        active_mag = mag[active_mask]
        active_ang = ang[active_mask]
        speeds_mps = active_mag * px_to_mps

        mean_speed = float(np.mean(speeds_mps))
        p95_speed = float(np.percentile(speeds_mps, 95))
        max_speed = float(np.max(speeds_mps))
        speed_var = float(np.var(speeds_mps))

        # Circular coherence (Mean Resultant Length R in [0, 1]) - immune to 0/2pi bin-edge splitting
        sum_u = float(np.sum(u[active_mask]))
        sum_v = float(np.sum(v[active_mask]))
        sum_mag = float(np.sum(active_mag))
        circular_coherence = float(np.hypot(sum_u, sum_v) / max(1e-8, sum_mag))

        # Directional Shannon Entropy across angular bins weighted by flow magnitude
        bins = self.config.entropy_bins
        hist, _ = np.histogram(
            active_ang,
            bins=bins,
            range=(0.0, 2.0 * math.pi),
            weights=active_mag,
        )
        hist_sum = float(np.sum(hist))
        if hist_sum > 1e-8:
            probs = hist / hist_sum
            nz = probs[probs > 1e-9]
            shannon = -float(np.sum(nz * np.log(nz)))
            angular_entropy = float(np.clip(shannon / math.log(bins), 0.0, 1.0))
            dominant_angle_deg = float((math.degrees(math.atan2(sum_v, sum_u)) + 360.0) % 360.0)
        else:
            probs = np.zeros(bins, dtype=np.float64)
            angular_entropy = 0.0
            dominant_angle_deg = 0.0

        # Counter-flow index: antipodal momentum overlap (opposing crowd streams)
        half = bins // 2
        antipodal = 2.0 * float(np.sum(np.sqrt(probs[:half] * probs[half : half * 2])))
        counterflow_score = float(np.clip(antipodal * 100.0, 0.0, 100.0))

        # Camera-shake check: whole frame shifting uniformly in one coherent direction (scale-invariant px)
        median_full_px = float(np.median(mag)) / max(0.1, scale)
        is_camera_shake = (
            active_ratio >= self.config.camera_shake_uniformity
            and median_full_px >= self.config.camera_shake_min_mag
            and circular_coherence >= 0.90
        )

        # Spatial divergence: negative divergence = mass convergence into bottleneck
        du_dx = np.gradient(u, axis=1)
        dv_dy = np.gradient(v, axis=0)
        divergence = du_dx + dv_dy
        neg_div = np.maximum(0.0, -divergence[active_mask])
        conv_p90 = float(np.percentile(neg_div, 90)) if neg_div.size > 0 else 0.0
        compression_score = float(np.clip(100.0 * (1.0 - math.exp(-conv_p90 / 0.85)), 0.0, 100.0))

        # Velocity spike relative to rolling normal baseline + absolute run speed
        if len(self._speed_baseline) >= 10:
            base_arr = np.asarray(self._speed_baseline, dtype=np.float32)
            base_mean = float(np.mean(base_arr))
            base_std = max(0.30, float(np.std(base_arr)))
            z_score = max(0.0, (p95_speed - base_mean) / base_std)
        else:
            z_score = max(0.0, p95_speed - 1.2)

        # Avoid poisoning baseline during active panic spikes
        if z_score < self.config.velocity_spike_sigma and not is_camera_shake:
            self._speed_baseline.append(p95_speed)

        rel_spike = min(100.0, (z_score / max(0.5, self.config.velocity_spike_sigma)) * 62.0)
        abs_surge = min(100.0, max(0.0, (p95_speed - 1.4) / 2.6) * 100.0)
        velocity_spike_score = float(np.clip(0.55 * rel_spike + 0.45 * abs_surge, 0.0, 100.0))

        # Combined directional chaos score (blending entropy & counterflow opposition)
        entropy_score = float(np.clip((0.72 * angular_entropy * 100.0) + (0.28 * counterflow_score), 0.0, 100.0))

        # Helbing crowd-turbulence velocity variance factor (scaled cleanly for telemetry)
        crowd_pressure = float(round(speed_var * max(0.1, active_ratio * 4.0), 3))

        if is_camera_shake:
            entropy_score = 0.0
            velocity_spike_score = 0.0
            compression_score = 0.0
            counterflow_score = 0.0

        return MotionMetrics(
            mean_speed_mps=round(mean_speed, 3),
            p95_speed_mps=round(p95_speed, 3),
            max_speed_mps=round(max_speed, 3),
            velocity_spike_score=round(velocity_spike_score, 2),
            angular_entropy=round(angular_entropy, 4),
            entropy_score=round(entropy_score, 2),
            counterflow_score=round(counterflow_score, 2),
            compression_score=round(compression_score, 2),
            crowd_pressure=crowd_pressure,
            dominant_angle_deg=round(dominant_angle_deg, 1),
            active_flow_ratio=round(active_ratio, 4),
            is_camera_shake=is_camera_shake,
            flow_field=flow,
        )
