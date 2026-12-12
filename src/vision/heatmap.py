"""Real-time Gaussian crowd density heatmap, optical flow vector & tracking overlay renderer."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

import cv2
import numpy as np

from src.config import HeatmapConfig
from src.vision.detector import Track
from src.vision.motion_analyzer import MotionMetrics
from src.vision.zone_monitor import ZoneMetrics


_COLORMAPS: Dict[str, int] = {
    "turbo": cv2.COLORMAP_TURBO,
    "inferno": cv2.COLORMAP_INFERNO,
    "jet": cv2.COLORMAP_JET,
}

_ZONE_COLORS: Dict[str, Tuple[int, int, int]] = {
    "NORMAL": (110, 220, 120),
    "WARNING": (55, 185, 255),
    "CRITICAL": (75, 70, 255),
}


@dataclass
class OverlayOptions:
    """Runtime toggles for visual surveillance layers."""

    draw_heatmap: bool = True
    draw_flow_vectors: bool = True
    draw_tracks: bool = True
    draw_zones: bool = True
    draw_hud: bool = False


class HeatmapRenderer:
    """Maintains temporal Gaussian density surface and renders tactical video overlays."""

    def __init__(self, config: HeatmapConfig) -> None:
        self.config = config
        self.options = OverlayOptions(
            draw_heatmap=config.draw_heatmap,
            draw_flow_vectors=config.draw_flow_vectors,
            draw_tracks=config.draw_tracks,
            draw_zones=config.draw_zones,
            draw_hud=config.draw_hud,
        )
        self._heat_scale = 0.25
        self._accum_buffer: Optional[np.ndarray] = None
        self._kernel = self._build_gaussian_kernel(config.gaussian_sigma * self._heat_scale)

    @staticmethod
    def _build_gaussian_kernel(sigma: float) -> np.ndarray:
        sigma = max(1.5, float(sigma))
        radius = max(4, round(sigma * 2.2))
        ax = np.arange(-radius, radius + 1, dtype=np.float32)
        xx, yy = np.meshgrid(ax, ax)
        kernel = np.exp(-(xx ** 2 + yy ** 2) / (2.0 * (sigma ** 2)))
        return kernel.astype(np.float32)

    def reset(self) -> None:
        self._accum_buffer = None

    def _update_density_surface(self, height: int, width: int, tracks: List[Track]) -> np.ndarray:
        sh = max(32, round(height * self._heat_scale))
        sw = max(32, round(width * self._heat_scale))
        if self._accum_buffer is None or self._accum_buffer.shape != (sh, sw):
            self._accum_buffer = np.zeros((sh, sw), dtype=np.float32)

        instant = np.zeros((sh, sw), dtype=np.float32)
        kr = self._kernel.shape[0] // 2

        for trk in tracks:
            cx, cy = trk.footpoint
            tx = round(cx * self._heat_scale)
            ty = round((0.35 * trk.center[1] + 0.65 * cy) * self._heat_scale)
            if tx < 0 or tx >= sw or ty < 0 or ty >= sh:
                continue

            x1 = max(0, tx - kr)
            y1 = max(0, ty - kr)
            x2 = min(sw, tx + kr + 1)
            y2 = min(sh, ty + kr + 1)

            kx1 = x1 - (tx - kr)
            ky1 = y1 - (ty - kr)
            kx2 = kx1 + (x2 - x1)
            ky2 = ky1 + (y2 - y1)

            instant[y1:y2, x1:x2] += self._kernel[ky1:ky2, kx1:kx2]

        decay = self.config.temporal_decay
        self._accum_buffer = decay * self._accum_buffer + (1.0 - decay) * instant
        return self._accum_buffer

    def render(
        self,
        frame: np.ndarray,
        tracks: List[Track],
        zones: List[ZoneMetrics],
        motion: Optional[MotionMetrics] = None,
        risk_score: float = 0.0,
        risk_level: str = "LOW",
        options_override: Optional[OverlayOptions] = None,
    ) -> np.ndarray:
        opts = options_override or self.options
        canvas = frame.copy()
        h, w = canvas.shape[:2]

        # 1. Gaussian Crowd Density Heatmap Overlay (quarter-res splat + fast C++ linear blend)
        surface = self._update_density_surface(h, w, tracks)
        if opts.draw_heatmap and float(np.max(surface)) > 0.05:
            norm_small = np.clip(surface / 2.2, 0.0, 1.0)
            heat_u8_small = (norm_small * 255.0).astype(np.uint8)
            cmap = _COLORMAPS.get(self.config.colormap, cv2.COLORMAP_TURBO)
            colored_small = cv2.applyColorMap(heat_u8_small, cmap)
            colored = cv2.resize(colored_small, (w, h), interpolation=cv2.INTER_LINEAR)

            weight_small = np.power(norm_small, 0.75) * np.float32(self.config.alpha)
            weight_full = cv2.resize(weight_small, (w, h), interpolation=cv2.INTER_LINEAR)
            if hasattr(cv2, "blendLinear"):
                canvas = cv2.blendLinear(canvas, colored, 1.0 - weight_full, weight_full)
            else:
                w3 = weight_full[..., None]
                canvas = cv2.convertScaleAbs(canvas * (1.0 - w3) + colored * w3)

        # 2. Polygon Zone Overlays
        if opts.draw_zones and zones:
            overlay = canvas.copy()
            for zm in zones:
                if not zm.polygon_px:
                    continue
                pts = np.asarray(zm.polygon_px, dtype=np.int32).reshape((-1, 1, 2))
                color = _ZONE_COLORS.get(zm.status, (180, 180, 180))
                cv2.fillPoly(overlay, [pts], color)
            canvas = cv2.addWeighted(overlay, 0.14, canvas, 0.86, 0)

            for zm in zones:
                if not zm.polygon_px:
                    continue
                pts = np.asarray(zm.polygon_px, dtype=np.int32).reshape((-1, 1, 2))
                color = _ZONE_COLORS.get(zm.status, (180, 180, 180))
                cv2.polylines(canvas, [pts], True, color, 2, cv2.LINE_AA)

                lx = int(np.min(pts[:, 0, 0])) + 6
                ly = max(22, int(np.min(pts[:, 0, 1])) + 20)
                tag = f"{zm.name} | {zm.person_count} pax ({zm.density_ppm2:.1f}/m2 LOS-{zm.los_grade})"
                (tw, th), _ = cv2.getTextSize(tag, cv2.FONT_HERSHEY_SIMPLEX, 0.43, 1)
                cv2.rectangle(canvas, (lx - 4, ly - th - 5), (lx + tw + 6, ly + 4), (10, 14, 20), -1)
                cv2.putText(canvas, tag, (lx, ly), cv2.FONT_HERSHEY_SIMPLEX, 0.43, color, 1, cv2.LINE_AA)

        # 3. Optical Flow Motion Vectors (vectorized active grid lookup)
        if opts.draw_flow_vectors and motion is not None and motion.flow_field is not None:
            flow = motion.flow_field
            fh, fw = flow.shape[:2]
            sx = w / max(1, fw)
            sy = h / max(1, fh)
            step = max(6, int(round(self.config.vector_step * (fw / max(1, w)))))
            offset = step // 2

            sub = flow[offset::step, offset::step]
            mags = np.hypot(sub[..., 0], sub[..., 1])
            ys, xs = np.where(mags >= 0.7)
            for iy, ix in zip(ys, xs):
                dx = float(sub[iy, ix, 0])
                dy = float(sub[iy, ix, 1])
                mag = float(mags[iy, ix])
                px = int((offset + ix * step) * sx)
                py = int((offset + iy * step) * sy)
                ex = int(px + dx * sx * 2.4)
                ey = int(py + dy * sy * 2.4)
                vec_col = (60, 75, 255) if mag > 4.0 else (55, 200, 255) if mag > 2.0 else (240, 215, 70)
                cv2.arrowedLine(canvas, (px, py), (ex, ey), vec_col, 1, cv2.LINE_AA, tipLength=0.35)

        # 4. ByteTrack Person Bounding Boxes + Trajectory Trails + PERSON DOWN Medical Alert
        for trk in tracks:
            if not opts.draw_tracks and not trk.is_fallen:
                continue

            x1, y1, x2, y2 = [round(v) for v in trk.bbox]
            x1, y1 = max(0, x1), max(0, y1)
            x2, y2 = min(w - 1, x2), min(h - 1, y2)

            if trk.is_fallen:
                mag_col = (210, 45, 255)
                cv2.rectangle(canvas, (max(0, x1 - 3), max(0, y1 - 3)), (min(w - 1, x2 + 3), min(h - 1, y2 + 3)), (40, 30, 255), 2)
                cv2.rectangle(canvas, (x1, y1), (x2, y2), mag_col, 3)
                alert_tag = f"PERSON DOWN #{trk.track_id} ({trk.fallen_duration_sec:.1f}s)"
                (tw, th), _ = cv2.getTextSize(alert_tag, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
                tag_y = max(th + 8, y1 - 6)
                cv2.rectangle(canvas, (x1, tag_y - th - 6), (min(w - 1, x1 + tw + 10), tag_y + 4), (45, 10, 120), -1)
                cv2.putText(canvas, alert_tag, (x1 + 5, tag_y - 1), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 220, 255), 1, cv2.LINE_AA)
                continue

            # Color track box by speed intensity
            box_col = (80, 230, 165) if trk.speed_px < 45 else (55, 190, 255) if trk.speed_px < 90 else (75, 75, 255)
            clen = max(5, min(12, (x2 - x1) // 3))

            # Sleek corner brackets instead of bulky full rectangles
            cv2.line(canvas, (x1, y1), (x1 + clen, y1), box_col, 2)
            cv2.line(canvas, (x1, y1), (x1, y1 + clen), box_col, 2)
            cv2.line(canvas, (x2, y1), (x2 - clen, y1), box_col, 2)
            cv2.line(canvas, (x2, y1), (x2, y1 + clen), box_col, 2)
            cv2.line(canvas, (x1, y2), (x1 + clen, y2), box_col, 2)
            cv2.line(canvas, (x1, y2), (x1, y2 - clen), box_col, 2)
            cv2.line(canvas, (x2, y2), (x2 - clen, y2), box_col, 2)
            cv2.line(canvas, (x2, y2), (x2, y2 - clen), box_col, 2)

            cv2.putText(
                canvas,
                f"#{trk.track_id}",
                (x1, max(12, y1 - 4)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.38,
                box_col,
                1,
                cv2.LINE_AA,
            )

            if len(trk.trajectory) >= 2:
                pts = np.asarray(trk.trajectory, dtype=np.int32).reshape((-1, 1, 2))
                cv2.polylines(canvas, [pts], False, box_col, 1, cv2.LINE_AA)

        # 5. Optional On-Frame HUD (used when exporting alert snapshots)
        if opts.draw_hud:
            banner_col = (35, 42, 55)
            if risk_level == "CRITICAL":
                banner_col = (35, 30, 145)
            elif risk_level == "HIGH":
                banner_col = (25, 75, 165)
            cv2.rectangle(canvas, (0, 0), (w, 34), banner_col, -1)
            hud_text = (
                f"CROWDSHIELD AI  |  RISK: {risk_score:.1f}% ({risk_level})  |  "
                f"PAX: {len(tracks)}  |  ENTROPY: {(motion.angular_entropy if motion else 0.0):.2f}"
            )
            cv2.putText(canvas, hud_text, (14, 23), cv2.FONT_HERSHEY_SIMPLEX, 0.54, (240, 246, 252), 1, cv2.LINE_AA)

        return canvas
