"""Temporal sliding-window Risk Scoring Engine (0-100%) with false-positive suppression & TTC forecasting."""

from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass
from typing import Deque, Literal, Optional, Tuple

import numpy as np

from src.config import RiskEngineConfig
from src.vision.motion_analyzer import MotionMetrics
from src.vision.zone_monitor import ZoneSummary

RiskLevel = Literal["LOW", "ELEVATED", "HIGH", "CRITICAL"]


@dataclass
class RiskBreakdown:
    """Normalized [0-100] contribution scores for each crowd-physics dimension."""

    density_score: float = 0.0
    entropy_score: float = 0.0
    velocity_spike_score: float = 0.0
    compression_score: float = 0.0
    zone_pressure_score: float = 0.0


@dataclass
class RiskAssessment:
    """Complete risk evaluation, false-positive status, and 2-5 min forecast."""

    timestamp: float
    risk_score: float
    raw_risk_score: float
    risk_level: RiskLevel
    alert_triggered: bool
    early_warning: bool
    predicted_risk_3min: float
    risk_slope_per_min: float
    time_to_critical_min: Optional[float]
    suppressed_reason: Optional[str]
    persistence_progress: float
    advisory_message: str
    breakdown: RiskBreakdown


@dataclass
class _WindowSample:
    timestamp: float
    raw_score: float
    smoothed_score: float
    density_ppm2: float


class RiskScorer:
    """Sliding-window predictive risk scoring engine with hysteresis & persistence gating."""

    def __init__(self, config: RiskEngineConfig) -> None:
        self.config = config
        self._samples: Deque[_WindowSample] = deque()
        self._ema_score: float = 0.0
        self._initialized: bool = False
        self._current_level: RiskLevel = "LOW"
        self._high_start_ts: Optional[float] = None
        self._high_frame_count: int = 0

    def reset(self) -> None:
        self._samples.clear()
        self._ema_score = 0.0
        self._initialized = False
        self._current_level = "LOW"
        self._high_start_ts = None
        self._high_frame_count = 0

    @staticmethod
    def _density_to_score(max_density_ppm2: float) -> float:
        # Calibrated to Fruin crowd safety: ~2.0 p/m2 -> 57, ~3.8 p/m2 -> 88, 4.5+ -> 94+
        if max_density_ppm2 <= 0.0:
            return 0.0
        score = 100.0 * (1.0 - math.exp(-((max_density_ppm2 / 2.25) ** 1.45)))
        return float(np.clip(score, 0.0, 100.0))

    def _apply_hysteresis(self, score: float) -> RiskLevel:
        th = self.config.thresholds
        drop = self.config.suppression.hysteresis_drop
        cur = self._current_level

        if cur == "CRITICAL":
            if score >= th.critical - drop:
                return "CRITICAL"
            cur = "HIGH"

        if cur == "HIGH":
            if score >= th.critical:
                return "CRITICAL"
            if score >= th.high - drop:
                return "HIGH"
            cur = "ELEVATED"

        if cur == "ELEVATED":
            if score >= th.critical:
                return "CRITICAL"
            if score >= th.high:
                return "HIGH"
            if score >= th.elevated - drop:
                return "ELEVATED"
            cur = "LOW"

        # cur == "LOW"
        if score >= th.critical:
            return "CRITICAL"
        if score >= th.high:
            return "HIGH"
        if score >= th.elevated:
            return "ELEVATED"
        return "LOW"

    def _compute_forecast(self, now: float, current_score: float) -> Tuple[float, float, Optional[float], bool]:
        fc = self.config.forecast
        trend_cutoff = now - fc.trend_window_seconds
        trend_pts = [s for s in self._samples if s.timestamp >= trend_cutoff]

        if len(trend_pts) < 8 or (trend_pts[-1].timestamp - trend_pts[0].timestamp) < 4.0:
            return round(current_score, 1), 0.0, None, False

        t0 = trend_pts[0].timestamp
        xs = np.array([s.timestamp - t0 for s in trend_pts], dtype=np.float64)
        ys = np.array([s.smoothed_score for s in trend_pts], dtype=np.float64)

        # Weight recent points slightly higher for faster reaction to emerging buildup
        weights = np.linspace(0.5, 1.5, len(xs))
        w_sum = np.sum(weights)
        x_mean = np.sum(weights * xs) / w_sum
        y_mean = np.sum(weights * ys) / w_sum
        denom = float(np.sum(weights * ((xs - x_mean) ** 2)))
        if denom < 1e-6:
            return round(current_score, 1), 0.0, None, False

        slope_per_sec = float(np.sum(weights * (xs - x_mean) * (ys - y_mean)) / denom)
        slope_per_min = slope_per_sec * 60.0
        # Dampen noisy extreme extrapolations
        slope_per_min = float(np.clip(slope_per_min, -45.0, 45.0))

        predicted_3min = float(np.clip(current_score + slope_per_min * fc.horizon_minutes, 0.0, 100.0))

        crit_th = self.config.thresholds.critical
        ttc: Optional[float] = None
        early_warning = False

        if current_score < crit_th and slope_per_min > 1.8:
            ttc = (crit_th - current_score) / slope_per_min
            if 0.2 <= ttc <= fc.early_warning_ttc_minutes and current_score >= self.config.thresholds.low:
                early_warning = True
        elif current_score >= self.config.thresholds.high and predicted_3min >= crit_th:
            early_warning = True
            ttc = max(0.3, (crit_th - current_score) / max(1.0, slope_per_min))

        return (
            round(predicted_3min, 1),
            round(slope_per_min, 2),
            round(ttc, 2) if ttc is not None else None,
            early_warning,
        )

    def evaluate(
        self,
        timestamp: float,
        person_count: int,
        motion: MotionMetrics,
        zone_summary: ZoneSummary,
    ) -> RiskAssessment:
        sup = self.config.suppression
        weights = self.config.weights

        density_score = self._density_to_score(zone_summary.max_density_ppm2)
        zone_pressure_score = float(np.clip(zone_summary.zone_pressure_score, 0.0, 100.0))
        entropy_score = float(np.clip(motion.entropy_score, 0.0, 100.0))
        vel_spike_score = float(np.clip(motion.velocity_spike_score, 0.0, 100.0))
        compression_score = float(np.clip(motion.compression_score, 0.0, 100.0))

        suppressed_reason: Optional[str] = None

        # False-positive filter 1: Camera shake / global jitter
        if sup.suppress_camera_shake and motion.is_camera_shake:
            entropy_score = 0.0
            vel_spike_score = 0.0
            compression_score = 0.0
            suppressed_reason = "Camera shake filtered"

        # False-positive filter 2: Minimum crowd gate for turbulence metrics
        elif person_count < sup.min_people_for_turbulence:
            gate = person_count / max(1, sup.min_people_for_turbulence)
            if max(entropy_score, vel_spike_score, compression_score) > 35.0:
                suppressed_reason = f"Below min crowd threshold ({person_count}/{sup.min_people_for_turbulence} pax)"
            entropy_score *= gate
            vel_spike_score *= gate
            compression_score *= gate

        # Weighted linear combination + non-linear high-density turbulence synergy
        w_sum = (
            weights.density * density_score
            + weights.entropy * entropy_score
            + weights.velocity_spike * vel_spike_score
            + weights.compression * compression_score
            + weights.zone_pressure * zone_pressure_score
        )
        turbulence_composite = 0.45 * entropy_score + 0.30 * vel_spike_score + 0.25 * compression_score
        synergy_boost = 0.24 * (density_score / 100.0) * turbulence_composite
        raw_score = float(np.clip(w_sum + synergy_boost, 0.0, 100.0))

        # Sliding temporal window pruning
        max_keep = max(self.config.window_seconds, self.config.forecast.trend_window_seconds, 20.0)
        while self._samples and self._samples[0].timestamp < (timestamp - max_keep):
            self._samples.popleft()

        # EMA + short sliding-window median smoothing to absorb 1-frame detector outliers
        if not self._initialized:
            self._ema_score = raw_score
            self._initialized = True
        else:
            alpha = self.config.ema_alpha
            self._ema_score = alpha * raw_score + (1.0 - alpha) * self._ema_score

        recent_cutoff = timestamp - min(5.0, self.config.window_seconds)
        recent_raw = [s.raw_score for s in self._samples if s.timestamp >= recent_cutoff] + [raw_score]
        median_recent = float(np.median(recent_raw))
        smoothed_score = float(np.clip(0.65 * self._ema_score + 0.35 * median_recent, 0.0, 100.0))

        self._samples.append(
            _WindowSample(
                timestamp=timestamp,
                raw_score=raw_score,
                smoothed_score=smoothed_score,
                density_ppm2=zone_summary.max_density_ppm2,
            )
        )

        # Hysteresis classification
        self._current_level = self._apply_hysteresis(smoothed_score)

        # False-positive filter 3: Temporal persistence requirement before triggering alert
        alert_triggered = False
        persistence_progress = 0.0
        if smoothed_score >= self.config.thresholds.high:
            if self._high_start_ts is None:
                self._high_start_ts = timestamp
                self._high_frame_count = 1
            else:
                self._high_frame_count += 1

            elapsed_high = timestamp - self._high_start_ts
            frame_prog = min(1.0, self._high_frame_count / max(1, sup.min_persistence_frames))
            time_prog = min(1.0, elapsed_high / max(0.1, sup.min_persistence_seconds))
            persistence_progress = min(frame_prog, time_prog)

            if persistence_progress >= 1.0:
                alert_triggered = True
            elif suppressed_reason is None:
                suppressed_reason = (
                    f"Persistence verification ({self._high_frame_count}/{sup.min_persistence_frames} frames, "
                    f"{elapsed_high:.1f}/{sup.min_persistence_seconds:.1f}s)"
                )
        else:
            self._high_start_ts = None
            self._high_frame_count = 0

        predicted_3min, slope_per_min, ttc, early_warning = self._compute_forecast(timestamp, smoothed_score)

        zone_label = zone_summary.dominant_zone_name or "Primary Concourse"
        if self._current_level == "CRITICAL":
            advisory = (
                f"CRITICAL STAMPEDE RISK in {zone_label} ({zone_summary.max_density_ppm2:.1f} p/m2, "
                f"entropy {motion.angular_entropy:.2f}). Open emergency bypass gates immediately."
            )
        elif self._current_level == "HIGH":
            advisory = (
                f"HIGH TURBULENCE & DENSITY in {zone_label}. Deploy crowd marshals and throttle inbound flow."
            )
        elif early_warning and ttc is not None:
            advisory = (
                f"EARLY WARNING ({ttc:.1f} min lead): Risk escalating +{slope_per_min:.1f}%/min in {zone_label}. "
                "Prepare barrier redirection."
            )
        elif self._current_level == "ELEVATED":
            advisory = f"Elevated crowd load in {zone_label}. Monitor bottleneck flow rate."
        else:
            advisory = "Normal laminar crowd circulation across monitored zones."

        return RiskAssessment(
            timestamp=timestamp,
            risk_score=round(smoothed_score, 1),
            raw_risk_score=round(raw_score, 1),
            risk_level=self._current_level,
            alert_triggered=alert_triggered,
            early_warning=early_warning,
            predicted_risk_3min=predicted_3min,
            risk_slope_per_min=slope_per_min,
            time_to_critical_min=ttc,
            suppressed_reason=suppressed_reason,
            persistence_progress=round(persistence_progress, 2),
            advisory_message=advisory,
            breakdown=RiskBreakdown(
                density_score=round(density_score, 1),
                entropy_score=round(entropy_score, 1),
                velocity_spike_score=round(vel_spike_score, 1),
                compression_score=round(compression_score, 1),
                zone_pressure_score=round(zone_pressure_score, 1),
            ),
        )
