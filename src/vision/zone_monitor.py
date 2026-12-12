"""Polygon-based zone crowd density estimation and Fruin Level-of-Service (LOS) evaluator."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, List, Literal, Optional, Tuple

import cv2
import numpy as np

from src.config import ZoneConfig
from src.vision.detector import Track
from src.vision.motion_analyzer import MotionMetrics


def fruin_los_grade(density_ppm2: float) -> Literal["A", "B", "C", "D", "E", "F"]:
    """Map crowd density (people/m^2) to Fruin pedestrian Level of Service."""
    if density_ppm2 < 0.5:
        return "A"
    if density_ppm2 < 1.0:
        return "B"
    if density_ppm2 < 1.5:
        return "C"
    if density_ppm2 < 2.2:
        return "D"
    if density_ppm2 < 3.8:
        return "E"
    return "F"


@dataclass
class ZoneMetrics:
    """Real-time density and kinematics summary for a single monitored polygon zone."""

    zone_id: str
    name: str
    person_count: int
    area_sqm: float
    capacity: int
    density_ppm2: float
    occupancy_ratio: float
    los_grade: str
    mean_speed_mps: float
    local_entropy: float
    status: Literal["NORMAL", "WARNING", "CRITICAL"]
    polygon_px: List[List[int]] = field(default_factory=list)


@dataclass
class ZoneSummary:
    """Aggregated spatial density state across all zones in a camera frame."""

    zones: List[ZoneMetrics]
    total_in_zones: int
    max_density_ppm2: float
    avg_density_ppm2: float
    dominant_zone_id: Optional[str]
    dominant_zone_name: Optional[str]
    zone_pressure_score: float


class ZoneMonitor:
    """Monitors polygon-bounded regions for localized crowd buildup & crush density."""

    def __init__(self, zones: List[ZoneConfig], pixels_per_meter: float = 25.0, flow_scale: float = 0.5) -> None:
        self.zones = list(zones)
        self.pixels_per_meter = max(1.0, float(pixels_per_meter))
        self.flow_scale = flow_scale
        self._mask_cache: Dict[Tuple[str, int, int], np.ndarray] = {}

    def update_zones(self, zones: List[ZoneConfig]) -> None:
        self.zones = list(zones)
        self._mask_cache.clear()

    @staticmethod
    def _resolve_polygon(zone: ZoneConfig, width: int, height: int) -> np.ndarray:
        pts = np.asarray(zone.polygon, dtype=np.float32)
        if zone.mode == "normalized":
            pts[:, 0] *= width
            pts[:, 1] *= height
        return np.round(pts).astype(np.int32)

    def _get_flow_mask(self, zone: ZoneConfig, poly_px: np.ndarray, flow_h: int, flow_w: int, frame_w: int, frame_h: int) -> np.ndarray:
        key = (zone.id, flow_w, flow_h)
        cached = self._mask_cache.get(key)
        if cached is not None:
            return cached

        sx = flow_w / max(1, frame_w)
        sy = flow_h / max(1, frame_h)
        scaled = np.round(poly_px.astype(np.float32) * np.array([sx, sy])).astype(np.int32)
        mask = np.zeros((flow_h, flow_w), dtype=np.uint8)
        cv2.fillPoly(mask, [scaled], 1)
        bool_mask = mask.astype(bool)
        self._mask_cache[key] = bool_mask
        return bool_mask

    def evaluate(
        self,
        tracks: List[Track],
        frame_shape: Tuple[int, int],
        motion: Optional[MotionMetrics] = None,
        dt: float = 0.05,
    ) -> ZoneSummary:
        frame_h, frame_w = frame_shape[:2]
        if not self.zones:
            # Fallback single virtual concourse estimate
            est_area = (frame_w / self.pixels_per_meter) * (frame_h / self.pixels_per_meter) * 0.65
            density = len(tracks) / max(1.0, est_area)
            pressure = min(100.0, (density / 4.0) * 100.0)
            return ZoneSummary(
                zones=[],
                total_in_zones=len(tracks),
                max_density_ppm2=round(density, 3),
                avg_density_ppm2=round(density, 3),
                dominant_zone_id=None,
                dominant_zone_name=None,
                zone_pressure_score=round(pressure, 2),
            )

        flow = motion.flow_field if motion is not None else None
        flow_mag = None
        flow_ang = None
        if flow is not None:
            flow_mag, flow_ang = cv2.cartToPolar(flow[..., 0], flow[..., 1], angleInDegrees=False)

        zone_metrics: List[ZoneMetrics] = []
        total_in_zones = 0
        max_density = 0.0
        max_pressure = 0.0
        dominant_id: Optional[str] = None
        dominant_name: Optional[str] = None

        px_to_mps = 1.0 / (self.flow_scale * self.pixels_per_meter * max(dt, 1e-3))

        for zone in self.zones:
            poly_px = self._resolve_polygon(zone, frame_w, frame_h)
            contour = poly_px.reshape((-1, 1, 2))

            count = 0
            for trk in tracks:
                fx, fy = trk.footpoint
                # Check footpoint first, fallback to center if slightly above polygon bottom edge
                inside = cv2.pointPolygonTest(contour, (float(fx), float(fy)), False)
                if inside < 0:
                    cx, cy = trk.center
                    inside = cv2.pointPolygonTest(contour, (float(cx), float(cy)), False)
                if inside >= 0:
                    count += 1

            total_in_zones += count
            density = count / zone.area_sqm
            occupancy = count / zone.capacity

            # Sample optical flow inside this specific polygon zone
            z_speed = 0.0
            z_entropy = 0.0
            if flow is not None and flow_mag is not None and flow_ang is not None:
                fh, fw = flow.shape[:2]
                mask = self._get_flow_mask(zone, poly_px, fh, fw, frame_w, frame_h)
                z_mags = flow_mag[mask]
                active_idx = z_mags >= 0.45
                if np.count_nonzero(active_idx) >= 8:
                    act_mag = z_mags[active_idx]
                    act_ang = flow_ang[mask][active_idx]
                    z_speed = float(np.mean(act_mag) * px_to_mps)
                    hist, _ = np.histogram(act_ang, bins=12, range=(0.0, 2.0 * math.pi), weights=act_mag)
                    hsum = float(np.sum(hist))
                    if hsum > 1e-8:
                        probs = hist / hsum
                        nz = probs[probs > 1e-9]
                        z_entropy = float(np.clip(-np.sum(nz * np.log(nz)) / math.log(12), 0.0, 1.0))

            if density >= zone.critical_density or occupancy >= 0.95:
                status: Literal["NORMAL", "WARNING", "CRITICAL"] = "CRITICAL"
            elif density >= zone.warning_density or occupancy >= 0.68:
                status = "WARNING"
            else:
                status = "NORMAL"

            # Pressure metric normalized to critical threshold & capacity
            z_pressure = min(
                100.0,
                max(
                    (density / zone.critical_density) * 85.0,
                    occupancy * 85.0,
                ),
            )
            if density > max_density or z_pressure > max_pressure:
                max_density = max(max_density, density)
                if z_pressure >= max_pressure:
                    max_pressure = z_pressure
                    dominant_id = zone.id
                    dominant_name = zone.name

            zone_metrics.append(
                ZoneMetrics(
                    zone_id=zone.id,
                    name=zone.name,
                    person_count=count,
                    area_sqm=zone.area_sqm,
                    capacity=zone.capacity,
                    density_ppm2=round(density, 3),
                    occupancy_ratio=round(occupancy, 3),
                    los_grade=fruin_los_grade(density),
                    mean_speed_mps=round(z_speed, 3),
                    local_entropy=round(z_entropy, 3),
                    status=status,
                    polygon_px=poly_px.tolist(),
                )
            )

        avg_density = float(np.mean([z.density_ppm2 for z in zone_metrics])) if zone_metrics else 0.0
        return ZoneSummary(
            zones=zone_metrics,
            total_in_zones=total_in_zones,
            max_density_ppm2=round(max_density, 3),
            avg_density_ppm2=round(avg_density, 3),
            dominant_zone_id=dominant_id,
            dominant_zone_name=dominant_name,
            zone_pressure_score=round(max_pressure, 2),
        )
