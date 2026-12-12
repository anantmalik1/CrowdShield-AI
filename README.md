---
title: CrowdShield AI
emoji: 🛡️
colorFrom: blue
colorTo: red
sdk: gradio
sdk_version: 6.33.0
app_file: app.py
pinned: false
---

# CrowdShield AI: Real-Time Crowd Dynamics, Stampede Early-Warning & Automated Alert System

<div align="center">

**Predictive Computer Vision Safety Engine for Railway Stations, Stadiums & Mass Gatherings**

*Analyzes spatial crowd density, Farneback dense optical flow velocity spikes, directional Shannon entropy (turbulence), and radial compression divergence to predict stampede hazards **2–5 minutes ahead** and dispatch annotated multi-channel alerts automatically.*

</div>

---

## Key Capabilities

- **Multi-Stream Concurrent Ingestion (`src/ingestion/stream_reader.py`)**: Multi-threaded RTSP / local MP4 / webcam / synthetic concourse reader with drop-oldest bounded queues (`maxsize=2`), automatic exponential-backoff RTSP reconnection, and zero-stall pacing.
- **YOLOv11 + ByteTrack Multi-Object Tracking (`src/vision/detector.py`)**:
  - Automatic backend selection: **ONNX Runtime** (`yolo11n.onnx` with CUDA/CPU execution providers) → **Ultralytics YOLOv11** (`yolo11n.pt`) → **MOG2 + HOG CPU fallback** when weights are not yet present.
  - Built-in two-stage **Kalman Filter + Hungarian ByteTrack** implementation recovering occluded pedestrians across low-confidence detection bands and tracking individual velocity & trajectory trails.
- **Dense Optical Flow & Turbulence Physics (`src/vision/motion_analyzer.py`)**:
  - **Farneback Dense Optical Flow** calibrated to meters/second (`pixels_per_meter`).
  - **Directional Angular Entropy ($H \in [0, 1]$)**: Normalized 16-bin Shannon entropy distinguishing laminar transit from multi-directional panic turbulence.
  - **Counter-Flow Shear Index**: Antipodal angular momentum overlap detecting colliding crowd streams.
  - **Spatial Convergence / Compression ($\nabla \cdot \mathbf{v} < 0$)**: Negative flow divergence identifying inward crush into bottlenecks.
  - **Camera-Shake Filter**: Rejects uniform global frame translation caused by wind/pole vibration.
- **Polygon Zone Density & Fruin LOS (`src/vision/zone_monitor.py`)**: Footpoint polygon containment (`people/m²`), capacity saturation, per-zone flow sampling, and **Fruin Level-of-Service (LOS A–F)** grading.
- **Real-Time Gaussian Heatmap & Tactical Overlays (`src/vision/heatmap.py`)**: Temporally smoothed Gaussian kernel splatting (`TURBO`/`INFERNO`/`JET`), color-coded optical flow arrows, zone boundaries, and ByteTrack corner-bracket HUD.
- **Sliding-Window Predictive Risk Engine (`src/engine/risk_scorer.py`)**:
  - Weighted physics fusion + high-density turbulence synergy multiplier.
  - **False-Positive Suppression**: Camera-shake gating, minimum-crowd turbulence gating, hysteresis state bands, and temporal persistence verification (`min_persistence_frames` + `min_persistence_seconds`).
  - **2–5 Minute Lead Forecasting**: Weighted least-squares escalation slope (`%/min`), projected `+3m` risk, and **Time-to-Critical (TTC)** early warning.
- **Async Automated Alerting & Forensics (`src/alerts/notifier.py` & `src/database/db.py`)**:
  - Non-blocking `httpx` dispatch to **Telegram Bot API (`sendPhoto`)** and **Twilio WhatsApp / SMS** with high-res annotated evidence snapshots and per-camera cooldown + severity escalation bypass.
  - WAL-mode **SQLite** audit trail for incidents, time-series telemetry, and delivery logs.
- **SOC Dark-Mode Command Dashboard (`frontend/`)**: React + Vite + Tailwind CSS live control room with WebSocket video streaming, interactive layer toggles, scenario simulator, video upload, multi-series SVG telemetry charts, and incident snapshot inspection.

---

## System Architecture

```mermaid
flowchart LR
    CAM["RTSP / MP4 / Webcam / Simulator"] --> SR["StreamReader<br/>(Threaded Drop-Oldest Queue)"]
    SR --> DET["PersonDetector + ByteTrack<br/>(YOLOv11 ONNX / PyTorch / Fallback)"]
    SR --> MOT["MotionAnalyzer<br/>(Farneback Flow, Entropy, Divergence)"]
    DET --> ZM["ZoneMonitor<br/>(Polygon Density & Fruin LOS)"]
    MOT --> ZM
    DET --> HM["HeatmapRenderer<br/>(Gaussian Splat + Vector Overlay)"]
    MOT --> HM
    ZM --> HM
    MOT --> RS["RiskScorer<br/>(15s Window, FP Suppression, TTC Forecast)"]
    ZM --> RS
    RS -->|Verified HIGH/CRITICAL| AN["AlertNotifier<br/>(Async Telegram & Twilio + Cooldown)"]
    HM -->|Annotated Snapshot| AN
    RS --> DB["SQLite WAL Database<br/>(Incidents, Telemetry, Alert Logs)"]
    AN --> DB
    HM --> API["FastAPI REST + WebSocket Server"]
    RS --> API
    DB --> API
    API -->|WS /ws/stream & REST| UI["React + Tailwind SOC Dashboard"]
```

---

## Repository Structure

```text
crowdshield_ai/
├── configs/
│   └── config.yaml              # Camera sources, polygon zones, risk thresholds, alert cooldowns
├── src/
│   ├── config.py                # Typed Pydantic YAML & .env configuration loader
│   ├── ingestion/
│   │   └── stream_reader.py     # Multi-threaded RTSP / MP4 / webcam / synthetic stream reader
│   ├── vision/
│   │   ├── detector.py          # YOLOv11 (ONNX/PyTorch/HOG) + 2-stage Kalman ByteTrack
│   │   ├── motion_analyzer.py   # Farneback optical flow, velocity spikes, angular entropy, divergence
│   │   ├── zone_monitor.py      # Polygon zone crowd density (p/m2) & Fruin LOS A-F estimator
│   │   └── heatmap.py           # Temporal Gaussian density heatmap & flow vector renderer
│   ├── engine/
│   │   ├── risk_scorer.py       # Sliding-window Risk Scorer (0-100%), FP filters & TTC forecast
│   │   └── pipeline.py          # Multi-camera worker orchestration & async alert scheduling
│   ├── alerts/
│   │   └── notifier.py          # Async Telegram Bot API + Twilio WhatsApp/SMS dispatcher
│   ├── database/
│   │   └── db.py                # SQLite WAL persistence for incidents, telemetry & alert logs
│   └── api/
│       └── main.py              # FastAPI REST endpoints & WebSocket live frame/telemetry streams
├── frontend/                    # React + Tailwind CSS Dark-Mode Security Control Room Dashboard
├── scripts/
│   └── export_onnx.py           # YOLOv11 -> ONNX export & ONNX Runtime latency benchmark
├── sample_data/
│   ├── generate_sample_video.py # Multi-phase crowd demo MP4 generator
│   └── README.md                # Webcam, RTSP & public dataset instructions
├── tests/
│   └── test_crowdshield.py      # End-to-end unit & FastAPI lifecycle integration tests
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
└── .env.example
```

---

## Quickstart (Local Development)

### 1. Python Backend Setup

```bash
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# Linux/macOS:
# source .venv/bin/activate

pip install -r requirements.txt
cp .env.example .env
```

Generate the multi-phase demo crowd video (optional — the system also supports real-time synthetic fallback if the MP4 is absent):

```bash
python sample_data/generate_sample_video.py
```

Start the FastAPI backend:

```bash
uvicorn src.api.main:app --host 0.0.0.0 --port 8000 --reload
```

### 2. React Control Room Dashboard Setup

In a second terminal:

```bash
cd frontend
npm install
npm run dev
```

Open **http://localhost:5173** in your browser. Vite automatically proxies `/api` and `/ws` calls to FastAPI on port `8000`.

For single-port production serving (FastAPI serves `frontend/dist` directly):

```bash
cd frontend && npm run build && cd ..
uvicorn src.api.main:app --host 0.0.0.0 --port 8000
```

---

## Exporting YOLOv11 to ONNX for High-FPS Inference

Export `yolo11n.pt` (auto-downloaded by Ultralytics or local weights) to static `640x640` ONNX and benchmark latency:

```bash
python scripts/export_onnx.py --weights models/yolo11n.pt --output models/yolo11n.onnx --imgsz 640
```

Once `models/yolo11n.onnx` exists, `PersonDetector` (`backend: "auto"`) automatically switches to **ONNX Runtime** (`CUDAExecutionProvider` if available, else `CPUExecutionProvider`).

---

## Automated Alerting Setup (Telegram & Twilio)

Configure credentials in `.env`:

1. **Telegram Bot API**:
   - Create a bot via `@BotFather` to obtain `TELEGRAM_BOT_TOKEN`.
   - Set `TELEGRAM_CHAT_ID` to your security operations group/channel ID.
   - Alerts attach the annotated JPEG incident snapshot via `sendPhoto`.
2. **Twilio WhatsApp / SMS**:
   - Set `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_FROM_NUMBER`, and comma-separated `TWILIO_TO_NUMBERS`.
   - Set `alerts.twilio.channel` in `configs/config.yaml` to `"whatsapp"` or `"sms"`.
   - Optionally set `PUBLIC_MEDIA_BASE_URL` if your server is externally reachable to attach `MediaUrl` snapshots.

If credentials are unset, alerts operate in safe **`DRY_RUN`** mode — saving annotated JPEG snapshots under `data/snapshots/` and recording audit entries in SQLite without failing.

---

## Docker Deployment

```bash
cp .env.example .env
docker compose up --build -d
```

Then visit **http://localhost:8000**.

---

## Key API & WebSocket Endpoints

| Endpoint | Method | Purpose |
| :--- | :--- | :--- |
| `/api/health` | `GET` | Service status, active cameras, FPS & detector backend |
| `/api/telemetry/latest` | `GET` | Live crowd metrics across all active cameras |
| `/api/telemetry/history` | `GET` | Historical SQLite time-series telemetry |
| `/api/incidents` | `GET` | Paginated incident audit log with snapshot filenames |
| `/api/incidents/{id}/acknowledge` | `POST` | Acknowledge an incident as SOC operator |
| `/api/alerts/test` | `POST` | Trigger diagnostic alert & annotated snapshot |
| `/api/simulation/scenario` | `POST` | Switch scenario (`auto_cycle`, `normal`, `surge`, `counterflow`, `crush`) |
| `/api/videos/upload` | `POST` | Upload `.mp4`/`.avi` video to stream live into pipeline |
| `/api/cameras/{id}/zones` | `PUT` | Update polygon zones dynamically |
| `/ws/stream/{camera_id}` | `WS` | Live base64 JPEG frames + telemetry + overlay toggles |
| `/ws/telemetry` | `WS` | Multi-camera lightweight JSON telemetry stream |

---

## Mathematical Risk Formulation

CrowdShield AI combines spatial crowding and fluid-like crowd turbulence indicators:

1. **Directional Angular Entropy ($H$)**: Active Farneback optical flow angles $\theta \in [0, 2\pi)$ are binned ($N = 16$) weighted by speed magnitude:
   $$H = -\frac{1}{\ln N} \sum_{k=1}^{N} p_k \ln p_k \in [0, 1]$$
2. **Counter-Flow Index ($C_{\text{opp}}$)**: Measures colliding pedestrian streams via antipodal bin overlap:
   $$C_{\text{opp}} = 200 \sum_{k=1}^{N/2} \sqrt{p_k \, p_{k + N/2}}$$
3. **Bottleneck Compression ($\nabla \cdot \mathbf{v} < 0$)**: Negative 2D spatial divergence captures inward radial mass compression toward choke points.
4. **Composite Score & Predictive Lead**:
   $$R_{\text{raw}} = \sum_i w_i S_i + 0.24 \left(\frac{S_{\text{density}}}{100}\right) S_{\text{turbulence}}$$
   Smoothed over a 15s sliding window with EMA + median filtering, gated by minimum crowd count, camera-shake detection, hysteresis bands, and temporal persistence (`min_persistence_seconds`), while weighted linear regression estimates **Time-to-Critical (TTC)** 2–5 minutes ahead.

---

## Measured Pipeline Benchmark Metrics

Measured locally across 115 frames of `sample_data/demo_crowd.mp4` (`960×540` BGR, `flow_scale: 0.35`, CPU execution):

| Pipeline Stage | Mean Latency (ms) | Notes |
| :--- | :---: | :--- |
| **Person Detection + ByteTrack** (`mog2-crowd-fallback`) | 21.87 ms | 2-stage Kalman + Hungarian association |
| **Farneback Optical Flow + Crowd Physics** | 38.74 ms | Velocity spikes, 16-bin angular entropy, divergence |
| **Polygon Zone Monitor & Fruin LOS** | 3.48 ms | 3 calibrated polygon zones + per-zone flow |
| **Sliding-Window Risk Scorer & TTC Forecast** | 0.40 ms | 15s window, EMA, hysteresis, FP suppression |
| **Gaussian Heatmap & Overlay Renderer** | 21.03 ms | Quarter-res Gaussian splat, flow arrows, HUD |
| **JPEG Stream Encoding** (`quality=82`) | 2.97 ms | Ready for WebSocket broadcast |
| **Total End-to-End Frame Pipeline** | **88.49 ms (11.3 FPS)** | **P95: 110.02 ms** on CPU (no GPU required) |

> **ONNX / GPU Acceleration**: Exporting YOLOv11 via `scripts/export_onnx.py` enables `CUDAExecutionProvider` (or optimized CPU `ONNXRuntime`) automatically when `models/yolo11n.onnx` is present.

---

## Running Tests

```bash
pytest -v
```
