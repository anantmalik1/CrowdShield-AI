"""YOLOv11 + ByteTrack person detection and multi-object tracking with ONNX support."""

from __future__ import annotations

import logging
import math
import os
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Deque, List, Optional, Protocol, Tuple

import cv2
import numpy as np
from scipy.optimize import linear_sum_assignment  # pyrefly: ignore[untyped-import]

from src.config import DetectorConfig, TrackerConfig, get_project_root

logger = logging.getLogger(__name__)


@dataclass
class Detection:
    """Single person detection output in pixel xyxy format."""

    bbox: Tuple[float, float, float, float]
    confidence: float
    class_id: int = 0


@dataclass
class Track:
    """Active tracked pedestrian with Kalman velocity and trajectory trail."""

    track_id: int
    bbox: Tuple[float, float, float, float]
    confidence: float
    center: Tuple[float, float]
    footpoint: Tuple[float, float]
    velocity: Tuple[float, float]
    speed_px: float
    age: int
    hits: int
    time_since_update: int
    trajectory: List[Tuple[float, float]] = field(default_factory=list)
    is_fallen: bool = False
    fallen_duration_sec: float = 0.0
    aspect_ratio: float = 0.0


def _xyxy_to_xyah(bbox: np.ndarray) -> np.ndarray:
    w = max(1.0, bbox[2] - bbox[0])
    h = max(1.0, bbox[3] - bbox[1])
    cx = bbox[0] + 0.5 * w
    cy = bbox[1] + 0.5 * h
    a = w / h
    return np.array([cx, cy, a, h], dtype=np.float32)


def _xyah_to_xyxy(xyah: np.ndarray) -> Tuple[float, float, float, float]:
    cx, cy, a, h = float(xyah[0]), float(xyah[1]), float(xyah[2]), max(4.0, float(xyah[3]))
    w = max(4.0, a * h)
    return (cx - 0.5 * w, cy - 0.5 * h, cx + 0.5 * w, cy + 0.5 * h)


def _iou_batch(boxes_a: np.ndarray, boxes_b: np.ndarray) -> np.ndarray:
    """Compute vectorized pairwise IoU matrix of shape (len(a), len(b))."""
    if len(boxes_a) == 0 or len(boxes_b) == 0:
        return np.zeros((len(boxes_a), len(boxes_b)), dtype=np.float32)

    a = boxes_a[:, None, :]
    b = boxes_b[None, :, :]

    xx1 = np.maximum(a[..., 0], b[..., 0])
    yy1 = np.maximum(a[..., 1], b[..., 1])
    xx2 = np.minimum(a[..., 2], b[..., 2])
    yy2 = np.minimum(a[..., 3], b[..., 3])

    inter_w = np.maximum(0.0, xx2 - xx1)
    inter_h = np.maximum(0.0, yy2 - yy1)
    inter = inter_w * inter_h

    area_a = np.maximum(0.0, (a[..., 2] - a[..., 0]) * (a[..., 3] - a[..., 1]))
    area_b = np.maximum(0.0, (b[..., 2] - b[..., 0]) * (b[..., 3] - b[..., 1]))
    union = area_a + area_b - inter + 1e-6
    return (inter / union).astype(np.float32)


class _HOGDescriptor(Protocol):
    """Structural interface for optional OpenCV HOG person detector."""

    def setSVMDetector(self, svmdetector: Any) -> None: ...

    def detectMultiScale(
        self,
        img: np.ndarray,
        winStride: Tuple[int, int] = ...,
        padding: Tuple[int, int] = ...,
        scale: float = ...,
    ) -> Tuple[Any, Any]: ...


class _KalmanBoxTrack:
    """8-state constant-velocity Kalman filter for bounding-box tracking."""

    _next_id = 1

    def __init__(self, bbox: np.ndarray, confidence: float, max_trajectory_len: int = 24) -> None:
        self.track_id = _KalmanBoxTrack._next_id
        _KalmanBoxTrack._next_id += 1

        self.confidence = float(confidence)
        self.age = 1
        self.hits = 1
        self.time_since_update = 0
        self.is_activated = True

        # State: [cx, cy, a, h, vx, vy, va, vh]
        self.x: np.ndarray = np.zeros((8, 1), dtype=np.float32)
        self.x[:4, 0] = _xyxy_to_xyah(bbox)

        self.F: np.ndarray = np.eye(8, dtype=np.float32)
        for i in range(4):
            self.F[i, i + 4] = 1.0

        self.H: np.ndarray = np.zeros((4, 8), dtype=np.float32)
        for i in range(4):
            self.H[i, i] = 1.0

        self.P: np.ndarray = np.diag([10.0, 10.0, 1.0, 10.0, 100.0, 100.0, 10.0, 100.0]).astype(np.float32)
        self.Q: np.ndarray = np.diag([1.0, 1.0, 0.05, 1.0, 0.25, 0.25, 0.01, 0.25]).astype(np.float32)
        self.R: np.ndarray = np.diag([2.5, 2.5, 0.25, 2.5]).astype(np.float32)

        cx, cy = float(self.x[0, 0]), float(self.x[1, 0])
        h = float(self.x[3, 0])
        self.trajectory: Deque[Tuple[float, float]] = deque(maxlen=max_trajectory_len)
        self.trajectory.append((cx, cy + 0.5 * h))

        init_w = max(1.0, float(bbox[2] - bbox[0]))
        init_h = max(1.0, float(bbox[3] - bbox[1]))
        self._last_aspect: float = init_w / init_h
        self._upright_seen: bool = init_h > init_w * 1.1
        self._horizontal_elapsed: float = 0.0
        self.is_fallen: bool = False

    def predict(self) -> Tuple[float, float, float, float]:
        if self.x[3, 0] + self.x[7, 0] <= 0:
            self.x[7, 0] = 0.0
        self.x = self.F @ self.x
        self.P = self.F @ self.P @ self.F.T + self.Q
        self.age += 1
        self.time_since_update += 1
        return _xyah_to_xyxy(self.x[:4, 0])

    def predict_step(self) -> None:
        """Advance state smoothly on skipped frames without marking the track lost."""
        if self.x[3, 0] + self.x[7, 0] <= 0:
            self.x[7, 0] = 0.0
        self.x = self.F @ self.x
        self.P = self.F @ self.P @ self.F.T + self.Q

    def update(self, bbox: np.ndarray, confidence: float, dt: float = 0.05) -> None:
        prev_cx, prev_cy = float(self.x[0, 0]), float(self.x[1, 0])
        z = _xyxy_to_xyah(bbox).reshape(4, 1)
        y = z - self.H @ self.x
        S = self.H @ self.P @ self.H.T + self.R
        K = self.P @ self.H.T @ np.linalg.inv(S)
        self.x = self.x + K @ y
        I = np.eye(8, dtype=np.float32)
        self.P = (I - K @ self.H) @ self.P

        self.confidence = float(confidence)
        self.hits += 1
        self.time_since_update = 0
        self.is_activated = True

        cx, cy = float(self.x[0, 0]), float(self.x[1, 0])
        h = max(4.0, float(self.x[3, 0]))
        self.trajectory.append((cx, cy + 0.5 * h))

        bw = max(1.0, float(bbox[2] - bbox[0]))
        bh = max(1.0, float(bbox[3] - bbox[1]))
        aspect = bw / bh
        self._last_aspect = aspect
        move_px = math.hypot(float(z[0, 0]) - prev_cx, float(z[1, 0]) - prev_cy) / max(dt, 1e-3)

        if bh > bw * 1.1:
            self._upright_seen = True
            self._horizontal_elapsed = 0.0
            self.is_fallen = False
        elif self._upright_seen and aspect >= 1.35:
            if move_px < 30.0:
                self._horizontal_elapsed += max(0.0, dt)
                if self._horizontal_elapsed >= 3.0:
                    self.is_fallen = True
            elif move_px >= 60.0:
                self._horizontal_elapsed = 0.0
                self.is_fallen = False
        elif move_px >= 60.0:
            self._horizontal_elapsed = 0.0
            self.is_fallen = False

    @property
    def bbox(self) -> Tuple[float, float, float, float]:
        return _xyah_to_xyxy(self.x[:4, 0])

    def to_track(self, dt: float) -> Track:
        x1, y1, x2, y2 = self.bbox
        cx = 0.5 * (x1 + x2)
        cy = 0.5 * (y1 + y2)
        vx = float(self.x[4, 0]) / max(dt, 1e-3)
        vy = float(self.x[5, 0]) / max(dt, 1e-3)
        speed = float(np.hypot(vx, vy))
        return Track(
            track_id=self.track_id,
            bbox=(x1, y1, x2, y2),
            confidence=self.confidence,
            center=(cx, cy),
            footpoint=(cx, y2),
            velocity=(vx, vy),
            speed_px=speed,
            age=self.age,
            hits=self.hits,
            time_since_update=self.time_since_update,
            trajectory=list(self.trajectory),
            is_fallen=self.is_fallen,
            fallen_duration_sec=round(self._horizontal_elapsed, 2),
            aspect_ratio=round(self._last_aspect, 3),
        )


class ByteTracker:
    """Two-stage ByteTrack multi-object tracker working uniformly across PyTorch, ONNX, and HOG."""

    def __init__(self, config: TrackerConfig) -> None:
        self.config = config
        self._tracks: List[_KalmanBoxTrack] = []

    def reset(self) -> None:
        self._tracks.clear()

    @staticmethod
    def _associate(
        tracks: List[_KalmanBoxTrack],
        detections: List[Detection],
        max_cost: float,
    ) -> Tuple[List[Tuple[int, int]], List[int], List[int]]:
        if not tracks or not detections:
            return [], list(range(len(tracks))), list(range(len(detections)))

        t_boxes = np.array([t.bbox for t in tracks], dtype=np.float32)
        d_boxes = np.array([d.bbox for d in detections], dtype=np.float32)
        iou_mat = _iou_batch(t_boxes, d_boxes)
        cost_mat = 1.0 - iou_mat

        row_idx, col_idx = linear_sum_assignment(cost_mat)
        matches: List[Tuple[int, int]] = []
        matched_t = set()
        matched_d = set()

        for r, c in zip(row_idx, col_idx):
            if cost_mat[r, c] <= max_cost:
                matches.append((int(r), int(c)))
                matched_t.add(int(r))
                matched_d.add(int(c))

        unmatched_t = [i for i in range(len(tracks)) if i not in matched_t]
        unmatched_d = [j for j in range(len(detections)) if j not in matched_d]
        return matches, unmatched_t, unmatched_d

    def update(self, detections: List[Detection], dt: float = 0.05) -> List[Track]:
        for trk in self._tracks:
            trk.predict()

        high_dets = [d for d in detections if d.confidence >= self.config.track_high_thresh]
        low_dets = [
            d
            for d in detections
            if self.config.track_low_thresh <= d.confidence < self.config.track_high_thresh
        ]

        # Stage 1: match confirmed/active tracks with high-confidence detections
        confirmed = [t for t in self._tracks if t.hits >= 2 or t.time_since_update == 1]
        tentative = [t for t in self._tracks if t not in confirmed]

        matches_1, unmatched_t1, unmatched_d1 = self._associate(
            confirmed, high_dets, max_cost=self.config.match_thresh
        )
        for ti, di in matches_1:
            confirmed[ti].update(np.array(high_dets[di].bbox, dtype=np.float32), high_dets[di].confidence, dt=dt)

        # Stage 2: recover occluded tracks using low-confidence detections
        rem_confirmed = [confirmed[i] for i in unmatched_t1 if confirmed[i].time_since_update <= 3]
        matches_2, _, _ = self._associate(rem_confirmed, low_dets, max_cost=0.55)
        for ti, di in matches_2:
            rem_confirmed[ti].update(np.array(low_dets[di].bbox, dtype=np.float32), low_dets[di].confidence, dt=dt)

        # Stage 3: associate tentative tracks with remaining high detections
        rem_high = [high_dets[i] for i in unmatched_d1]
        matches_3, _, unmatched_d3 = self._associate(tentative, rem_high, max_cost=0.75)
        for ti, di in matches_3:
            tentative[ti].update(np.array(rem_high[di].bbox, dtype=np.float32), rem_high[di].confidence, dt=dt)

        # Initialize new tracks for remaining high-confidence detections
        for di in unmatched_d3:
            det = rem_high[di]
            if det.confidence >= self.config.new_track_thresh:
                self._tracks.append(
                    _KalmanBoxTrack(
                        np.array(det.bbox, dtype=np.float32),
                        det.confidence,
                        max_trajectory_len=self.config.max_trajectory_len,
                    )
                )

        # Prune stale lost tracks
        self._tracks = [t for t in self._tracks if t.time_since_update <= self.config.track_buffer]

        active_tracks = [
            t.to_track(dt)
            for t in self._tracks
            if t.time_since_update == 0 and (t.hits >= 2 or t.age <= 2)
        ]
        return active_tracks

    def predict_step(self, dt: float = 0.05) -> List[Track]:
        """Advance active tracks via Kalman prediction on skipped inference frames."""
        for trk in self._tracks:
            if trk.time_since_update == 0:
                trk.predict_step()
        return [
            t.to_track(dt)
            for t in self._tracks
            if t.time_since_update == 0 and (t.hits >= 2 or t.age <= 2)
        ]


class PersonDetector:
    """Unified YOLOv11 (ONNX Runtime / Ultralytics PyTorch) + fallback MOG2/HOG person detector."""

    def __init__(
        self,
        config: DetectorConfig,
        tracker_config: Optional[TrackerConfig] = None,
        shared_backend: Optional[PersonDetector] = None,
    ) -> None:
        self.config = config
        self.tracker = ByteTracker(tracker_config or TrackerConfig())
        self.active_backend: str = "initializing"

        self._ort_session = None
        self._ort_input_name: Optional[str] = None
        self._ort_expected_imgsz: Optional[int] = None
        self._yolo_model = None
        self._hog: Optional[_HOGDescriptor] = None
        self._mog2: Optional[cv2.BackgroundSubtractorMOG2] = None
        self._infer_lock: threading.Lock = (
            shared_backend._infer_lock if shared_backend is not None else threading.Lock()
        )
        self._frame_counter: int = 0
        self._last_tracks: List[Track] = []

        if shared_backend is not None:
            self._ort_session = shared_backend._ort_session
            self._ort_input_name = shared_backend._ort_input_name
            self._ort_expected_imgsz = shared_backend._ort_expected_imgsz
            self._yolo_model = shared_backend._yolo_model
            self.active_backend = shared_backend.active_backend
            if self._ort_session is None and self._yolo_model is None:
                self._init_mog2_hog()
        else:
            self._initialize_backend()

    def _resolve_path(self, rel_or_abs: str) -> Path:
        p = Path(rel_or_abs)
        if not p.is_absolute():
            p = get_project_root() / p
        return p

    def _initialize_backend(self) -> None:
        backend = self.config.backend
        onnx_path = self._resolve_path(self.config.onnx_path)
        weights_path = self._resolve_path(self.config.weights_path)

        if backend in ("auto", "onnx") and onnx_path.exists():
            if self._init_onnx(onnx_path):
                return

        if backend in ("auto", "ultralytics") and weights_path.exists():
            if self._init_ultralytics(weights_path):
                return

        if backend == "ultralytics":
            # Explicit request to load ultralytics even if weights need download
            if self._init_ultralytics(weights_path):
                return

        self._init_mog2_hog()

    def _init_onnx(self, onnx_path: Path) -> bool:
        try:
            import onnxruntime as ort

            providers = ort.get_available_providers()
            preferred = [p for p in ("CUDAExecutionProvider", "CPUExecutionProvider") if p in providers]
            if not preferred:
                preferred = ["CPUExecutionProvider"]

            sess_opts = ort.SessionOptions()
            sess_opts.intra_op_num_threads = min(4, max(1, os.cpu_count() or 4))
            sess_opts.inter_op_num_threads = 1
            sess_opts.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
            sess_opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL

            self._ort_session = ort.InferenceSession(
                str(onnx_path),
                sess_options=sess_opts,
                providers=preferred,
            )
            inp = self._ort_session.get_inputs()[0]
            self._ort_input_name = inp.name
            shape = getattr(inp, "shape", None)
            if (
                isinstance(shape, (list, tuple))
                and len(shape) == 4
                and isinstance(shape[2], int)
                and isinstance(shape[3], int)
                and shape[2] == shape[3]
                and shape[2] > 0
            ):
                self._ort_expected_imgsz = shape[2]
            self.active_backend = f"onnx ({preferred[0].replace('ExecutionProvider', '')})"
            logger.info("PersonDetector loaded ONNX model from %s (%s)", onnx_path, self.active_backend)
            return True
        except Exception as exc:
            logger.warning("Failed to initialize ONNX backend (%s): %s", onnx_path, exc)
            self._ort_session = None
            return False

    def _init_ultralytics(self, weights_path: Path) -> bool:
        try:
            from ultralytics import YOLO

            model_ref = str(weights_path) if weights_path.exists() else weights_path.name
            self._yolo_model = YOLO(model_ref)
            self.active_backend = "ultralytics-yolo11"
            logger.info("PersonDetector loaded Ultralytics YOLOv11 (%s)", model_ref)
            return True
        except Exception as exc:
            logger.warning("Failed to initialize Ultralytics YOLOv11 backend: %s", exc)
            self._yolo_model = None
            return False

    def _init_mog2_hog(self) -> None:
        hog_cls = getattr(cv2, "HOGDescriptor", None)
        hog_detector_fn = getattr(cv2, "HOGDescriptor_getDefaultPeopleDetector", None)
        if hog_cls is not None and hog_detector_fn is not None:
            hog = hog_cls()
            hog.setSVMDetector(hog_detector_fn())
            self._hog = hog
        else:
            self._hog = None
        self._mog2 = cv2.createBackgroundSubtractorMOG2(history=300, varThreshold=28, detectShadows=True)
        self.active_backend = "mog2-hog-fallback" if self._hog is not None else "mog2-crowd-fallback"
        logger.info("PersonDetector active using %s (no .onnx/.pt weights found).", self.active_backend)

    def _letterbox(self, image: np.ndarray, new_size: int) -> Tuple[np.ndarray, float, Tuple[float, float]]:
        h, w = image.shape[:2]
        scale = min(new_size / h, new_size / w)
        nw, nh = int(round(w * scale)), int(round(h * scale))
        resized = cv2.resize(image, (nw, nh), interpolation=cv2.INTER_LINEAR)
        pad_w = (new_size - nw) / 2.0
        pad_h = (new_size - nh) / 2.0

        canvas = np.full((new_size, new_size, 3), 114, dtype=np.uint8)
        top = round(pad_h - 0.1)
        left = round(pad_w - 0.1)
        canvas[top : top + nh, left : left + nw] = resized
        return canvas, scale, (pad_w, pad_h)

    def _detect_onnx(self, frame: np.ndarray) -> List[Detection]:
        assert self._ort_session is not None and self._ort_input_name is not None
        imgsz = self._ort_expected_imgsz or self.config.imgsz
        lb_img, scale, (pad_w, pad_h) = self._letterbox(frame, imgsz)

        blob = cv2.cvtColor(lb_img, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
        blob = np.transpose(blob, (2, 0, 1))[None, ...]

        with self._infer_lock:
            outputs = self._ort_session.run(None, {self._ort_input_name: blob})
        preds = np.squeeze(outputs[0])
        if preds.ndim == 2 and preds.shape[0] < preds.shape[1]:
            preds = preds.T  # (N, 4 + num_classes)

        if preds.ndim != 2 or preds.shape[1] < 5:
            return []

        boxes_cxcywh = preds[:, :4]
        class_scores = preds[:, 4:]
        person_scores = class_scores[:, self.config.person_class_id]
        mask = person_scores >= min(self.config.confidence_threshold, 0.15)
        if not np.any(mask):
            return []

        boxes_cxcywh = boxes_cxcywh[mask]
        scores = person_scores[mask]

        # Convert cx, cy, w, h -> x1, y1, w, h for cv2.dnn.NMSBoxes
        x1 = boxes_cxcywh[:, 0] - 0.5 * boxes_cxcywh[:, 2]
        y1 = boxes_cxcywh[:, 1] - 0.5 * boxes_cxcywh[:, 3]
        w = boxes_cxcywh[:, 2]
        h = boxes_cxcywh[:, 3]

        nms_boxes = np.stack([x1, y1, w, h], axis=1).tolist()
        indices = cv2.dnn.NMSBoxes(
            nms_boxes,
            scores.tolist(),
            score_threshold=0.15,
            nms_threshold=self.config.iou_threshold,
        )
        if len(indices) == 0:
            return []

        fh, fw = frame.shape[:2]
        detections: List[Detection] = []
        for idx in np.array(indices).flatten():
            bx1 = float(np.clip((x1[idx] - pad_w) / scale, 0, fw - 1))
            by1 = float(np.clip((y1[idx] - pad_h) / scale, 0, fh - 1))
            bx2 = float(np.clip((x1[idx] + w[idx] - pad_w) / scale, 0, fw - 1))
            by2 = float(np.clip((y1[idx] + h[idx] - pad_h) / scale, 0, fh - 1))
            if bx2 - bx1 > 4 and by2 - by1 > 6:
                detections.append(Detection(bbox=(bx1, by1, bx2, by2), confidence=float(scores[idx])))
        return detections

    def _detect_ultralytics(self, frame: np.ndarray) -> List[Detection]:
        assert self._yolo_model is not None
        device_arg = None if self.config.device == "auto" else self.config.device
        results = self._yolo_model.predict(
            source=frame,
            imgsz=self.config.imgsz,
            conf=0.15,
            iou=self.config.iou_threshold,
            classes=[self.config.person_class_id],
            device=device_arg,
            verbose=False,
        )
        detections: List[Detection] = []
        if not results:
            return detections
        boxes = results[0].boxes
        if boxes is None:
            return detections
        for box in boxes:
            xyxy = box.xyxy[0].cpu().numpy()
            conf = float(box.conf[0].cpu().item())
            detections.append(
                Detection(
                    bbox=(float(xyxy[0]), float(xyxy[1]), float(xyxy[2]), float(xyxy[3])),
                    confidence=conf,
                )
            )
        return detections

    def _detect_mog2_hog(self, frame: np.ndarray) -> List[Detection]:
        """Lightweight CPU detector combining MOG2 foreground blobs and HOG verification."""
        assert self._mog2 is not None
        h, w = frame.shape[:2]
        fg_mask = self._mog2.apply(frame, learningRate=0.008)
        # Keep strictly foreground (255), drop shadows (127)
        _, fg_bin = cv2.threshold(fg_mask, 200, 255, cv2.THRESH_BINARY)
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
        fg_bin = cv2.morphologyEx(fg_bin, cv2.MORPH_OPEN, kernel, iterations=1)
        fg_bin = cv2.morphologyEx(fg_bin, cv2.MORPH_CLOSE, kernel, iterations=2)

        contours, _ = cv2.findContours(fg_bin, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        raw_boxes: List[List[float]] = []
        scores: List[float] = []

        for cnt in contours:
            area = cv2.contourArea(cnt)
            if area < 120 or area > (h * w * 0.25):
                continue
            x, y, bw, bh = cv2.boundingRect(cnt)
            if bh < 18 or bw < 8:
                continue

            # Split horizontally merged crowd clusters into individual person widths
            est_width = max(14.0, bh * 0.44)
            num_people = max(1, min(6, round(bw / est_width)))
            slice_w = bw / num_people
            for i in range(num_people):
                sx1 = float(x + i * slice_w)
                sx2 = float(x + (i + 1) * slice_w)
                sy1 = float(y)
                sy2 = float(y + bh)
                aspect = bh / max(1.0, sx2 - sx1)
                if 1.1 <= aspect <= 4.5:
                    conf = min(0.92, 0.52 + 0.15 * min(1.0, area / 600.0))
                    raw_boxes.append([sx1, sy1, sx2 - sx1, sy2 - sy1])
                    scores.append(conf)

        # Also run HOG on lower-density frames to capture stationary individuals
        if len(raw_boxes) < 4 and self._hog is not None:
            scale = 0.65 if w > 720 else 1.0
            resized = cv2.resize(frame, (int(w * scale), int(h * scale)))
            rects, weights = self._hog.detectMultiScale(
                resized, winStride=(8, 8), padding=(8, 8), scale=1.08
            )
            for (rx, ry, rw, rh), wt in zip(rects, weights):
                conf = float(1.0 / (1.0 + np.exp(-float(wt))))
                if conf >= 0.45:
                    raw_boxes.append([rx / scale, ry / scale, rw / scale, rh / scale])
                    scores.append(conf)

        if not raw_boxes:
            return []

        indices = cv2.dnn.NMSBoxes(raw_boxes, scores, score_threshold=0.25, nms_threshold=0.45)
        detections: List[Detection] = []
        for idx in np.array(indices).flatten():
            x, y, bw, bh = raw_boxes[idx]
            detections.append(
                Detection(
                    bbox=(float(x), float(y), float(x + bw), float(y + bh)),
                    confidence=float(scores[idx]),
                )
            )
        return detections

    def detect(self, frame: np.ndarray) -> List[Detection]:
        if self._ort_session is not None:
            return self._detect_onnx(frame)
        if self._yolo_model is not None:
            return self._detect_ultralytics(frame)
        return self._detect_mog2_hog(frame)

    def detect_and_track(
        self, frame: np.ndarray, dt: float = 0.05, force_infer: bool = False
    ) -> Tuple[List[Track], float]:
        t0 = time.perf_counter()
        skip = max(1, self.config.frame_skip)
        should_skip = (not force_infer) and skip > 1 and (self._frame_counter % skip != 0) and bool(self._last_tracks)
        self._frame_counter += 1

        if should_skip:
            tracks = self.tracker.predict_step(dt=dt)
            self._last_tracks = tracks
            return tracks, round((time.perf_counter() - t0) * 1000.0, 2)

        detections = self.detect(frame)
        tracks = self.tracker.update(detections, dt=dt)
        self._last_tracks = tracks
        latency_ms = (time.perf_counter() - t0) * 1000.0
        return tracks, latency_ms

    def detect_crowd_fallback(self, frame: np.ndarray, dt: float = 0.05) -> Tuple[List[Track], float]:
        """Fallback MOG2 foreground cluster tracker when primary weights yield 0 detections on stylized/demo streams."""
        t0 = time.perf_counter()
        if self._mog2 is None:
            self._mog2 = cv2.createBackgroundSubtractorMOG2(history=300, varThreshold=28, detectShadows=True)
        detections = self._detect_mog2_hog(frame)
        tracks = self.tracker.update(detections, dt=dt)
        self._last_tracks = tracks
        latency_ms = (time.perf_counter() - t0) * 1000.0
        return tracks, latency_ms
