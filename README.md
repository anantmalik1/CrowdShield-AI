<div align="center">

<img src="https://capsule-render.vercel.app/api?type=waving&color=0:050811,50:0891b2,100:dc2626&height=230&section=header&text=CrowdShield%20AI&fontSize=56&fontColor=f8fafc&animation=fadeIn&fontAlignY=36&desc=3D%20Spatial%20Digital%20Twin%20%26%20Stampede%20Command%20Center&descAlignY=58&descSize=20" width="100%" alt="CrowdShield AI — 3D Spatial Digital Twin & Stampede Command Center" />

<a href="https://github.com/anantmalik1/CrowdShield-AI">
  <img src="https://readme-typing-svg.demolab.com?font=JetBrains+Mono&weight=700&size=20&duration=3200&pause=900&color=22D3EE&center=true&vCenter=true&width=760&height=44&lines=Real-Time+YOLOv11+(ONNX)+Multi-Camera+Crowd+Detection;2-5+Min+Predictive+Stampede+Early-Warning+%26+TTC+Engine;Interactive+Three.js+3D+Holographic+Digital+Twin+HUD;Automated+Telegram+%26+Incident+PDF+Tactical+Dispatch" alt="CrowdShield AI Capabilities" />
</a>

<br/>

![Python 3.11](https://img.shields.io/badge/Python-3.11-3776AB?style=for-the-badge&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white)
![YOLOv11 ONNX](https://img.shields.io/badge/YOLOv11-ONNX_Runtime-005CED?style=for-the-badge&logo=onnx&logoColor=white)
![OpenCV](https://img.shields.io/badge/OpenCV-5C3EE8?style=for-the-badge&logo=opencv&logoColor=white)
![React](https://img.shields.io/badge/React-18-61DAFB?style=for-the-badge&logo=react&logoColor=050811)
![Three.js](https://img.shields.io/badge/Three.js-R3F_3D_HUD-000000?style=for-the-badge&logo=threedotjs&logoColor=white)
![WebSockets](https://img.shields.io/badge/WebSockets-Live_Stream-06B6D4?style=for-the-badge&logo=socketdotio&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-WAL_Audit-003B57?style=for-the-badge&logo=sqlite&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-7860_Container-2496ED?style=for-the-badge&logo=docker&logoColor=white)
![Telegram Bot API](https://img.shields.io/badge/Telegram-Bot_API-26A5E4?style=for-the-badge&logo=telegram&logoColor=white)

<p align="center">
  <strong>Predictive Spatial Crowd Intelligence for Railway Concourses, Stadiums &amp; High-Density Transit Chokepoints</strong><br/>
  Fuses shared CPU-optimized YOLOv11n ONNX + ByteTrack tracking, Farneback dense optical flow physics, fallen-person collapse detection, a Three.js holographic 3D Digital Twin, AI tactical recommendations, and automated multi-channel alerting into one real-time Security Command Center.
</p>

</div>

---

## 🎥 Live System Walkthrough

<div align="center">
  <video src="docs/demo_walkthrough.mp4" controls width="100%"></video>
</div>

> Full live showcase of the 4-camera switcher (`cam_01`–`cam_04`), interactive Three.js 3D Spatial Twin, split-screen YOLOv11 + Optical Flow vision HUD, real-time kinetic risk forecasting, Web Audio emergency siren, Telegram alert dispatch, and 1-click PDF audit generation.

---

## 🖥️ 3D Spatial Command Center Showcase

### 1. 3D Digital Twin & Predictive Risk Engine

<p align="center">
  <img src="docs/hud_3d_twin.png" alt="CrowdShield AI 3D Digital Twin and Predictive Risk Engine" width="100%" />
</p>

- **3D Digital Twin & Predictive Risk Engine:** Interactive React Three Fiber / Three.js venue stage with holographic polygon zones (`West Entry Corridor`, `Platform Turnstile Bottleneck`, `East Escalator Approach`), live dynamic agent markers, glowing severity transitions, 15s sliding window synergy risk gauge, `2–5 min` projected risk, **Time-to-Crush (TTC)** lead indicator, and the **AI Tactical Action Advisor** banner.

---

### 2. Live Incident Alert Feed, Telegram Dispatch & Fruin LOS Matrix

<p align="center">
  <img src="docs/hud_alerts_zones.png" alt="Live Incident Alert Feed, Telegram Dispatch and Fruin LOS Matrix" width="100%" />
</p>

- **Live Incident Alert Feed, Telegram Dispatch & Fruin LOS Matrix:** Picture-in-picture / split **Live AI Vision** feed with toggleable ByteTrack bounding boxes (`Boxes`), temporally smoothed Gaussian heatmaps (`Heat`), optical flow vectors (`Flow`), and polygon zone overlays (`Zones`), counterflow shear readouts, high-res incident snapshots (`telegram:SENT`, `Acknowledge`), medical `PERSON DOWN` escalation, and real-time polygon zone capacity (`LOS-A` through `LOS-F`).

---

### 3. Kinetic Velocity & Entropy Waveforms

<p align="center">
  <img src="docs/hud_waveforms.png" alt="Kinetic Velocity and Entropy Waveforms" width="100%" />
</p>

- **Kinetic Velocity & Entropy Waveforms:** Smooth 90-sample rolling SVG telemetry chart tracking **Risk %**, **Flow Velocity (/5 m/s)**, **Angular Entropy %**, **Crowd Density (p/m²)**, and **Radial Compression %** against calibrated `HIGH (70%)` and `CRITICAL (85%)` escalation thresholds.

---

## ⚙️ System Architecture & Predictive Engine

```mermaid
flowchart LR
    INGEST["4-Camera RTSP/Video Ingestion<br/>(cam_01..cam_04 • Active + 0.5Hz Standby)"] --> VISION["YOLOv11n ONNX + Optical Flow<br/>(Shared Session • ByteTrack • Collapse • Entropy)"]
    VISION --> RISK["5-Factor Synergy Risk Engine<br/>(15s Window • FP Filter • 2-5m TTC + Advisor)"]
    RISK --> API["FastAPI WebSocket Telemetry<br/>(REST Control • SQLite WAL • fpdf2 Audit)"]
    API --> HUD["React/Three.js 3D HUD + Telegram/PDF Dispatch<br/>(3D Twin • Waveforms • Siren • Bot Alerts)"]
```

### 5-Factor Weighted Risk Synergy Model

| Factor | Weight | Physical Signal & Hazard Semantics |
| :--- | :---: | :--- |
| **Crowd Density** | `0.30` | Spatial crowd load across calibrated floor areas ($\text{pax/m}^2$ vs. critical threshold) |
| **Directional Entropy** | `0.25` | 16-bin Shannon angular entropy ($H \in [0, 1]$) capturing chaotic panic vs. laminar flow |
| **Velocity Spike** | `0.20` | Sudden crowd surge speed excursions ($\sigma$ deviation above rolling flow baseline) |
| **Radial Compression** | `0.15` | Negative 2D spatial divergence ($\nabla \cdot \mathbf{v} < 0$) detecting inward mass crush |
| **Zone Saturation** | `0.10` | Peak bottleneck polygon utilization and Fruin **Level-of-Service (`LOS-A`–`LOS-F`)** pressure |

> **Synergy Multiplier & False-Positive Gating:** When elevated density coincides with turbulent multi-directional shear or compression, a nonlinear density–turbulence synergy term amplifies score escalation, while camera-shake filtering, minimum-crowd gating (`min_people_for_turbulence`), hysteresis bands, and temporal persistence verification prevent transient false alarms.

---

## 🛠️ Core Capabilities

- **Hardware-Aware CPU Multi-Camera Engine:** Shares a single thread-locked ONNX Runtime session (`imgsz=416`, `frame_skip=2`, `ORT_SEQUENTIAL`) across 4 camera feeds, running full inference on the active camera while throttling standby cameras to `0.5 Hz`.
- **Fallen Person / Medical Emergency (`PERSON DOWN`):** Zero-extra-RAM posture transition detector flags stationary vertical-to-horizontal collapses (`width >= 1.35 * height` for `>= 3.0s`), renders pulsing 3D medical beacons, triggers the Web Audio alarm siren, and logs dedicated medical alerts.
- **Zero-Latency AI Tactical Advisor + 1-Click PDF Shift Audit:** Produces immediate crowd-diversion guidance on `ELEVATED`–`CRITICAL` events (with optional `GROQ_API_KEY` / `OPENAI_API_KEY` enrichment) and exports executive incident & zone audit PDFs (`GET /api/reports/export-pdf`).
- **In-App Guard Alert Configuration:** Configure Telegram Bot credentials, Twilio WhatsApp/SMS numbers, cooldowns, and critical risk thresholds live via the **Guard Alert Setup** modal (`/api/settings/alerts`).

---

## 🚀 Quickstart

### Option A: Docker Compose (`Port 7860`)

```bash
cp .env.example .env
docker-compose up --build
```

Open **http://localhost:7860** to access the single-container 3D Tactical HUD, REST API, and WebSockets.

### Option B: Local Python Backend + React Vite Dashboard

**1. Start FastAPI Backend (`port 8000`):**

```bash
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# Linux/macOS:
# source .venv/bin/activate

pip install -r requirements.txt
cp .env.example .env
python scripts/export_onnx.py --weights models/yolo11n.pt --output models/yolo11n.onnx --imgsz 416 --dynamic
uvicorn src.api.main:app --host 0.0.0.0 --port 8000
```

**2. Start React + Three.js Vite Frontend (`port 5173`):**

```bash
npm --prefix frontend install
npm --prefix frontend run dev
```

Visit **http://localhost:5173** for local development with live HMR, or run `python app.py` to launch the production single-port server (`http://localhost:7860/` + Gradio console at `http://localhost:7860/gradio`).

---

## 📂 Project Structure

```text
crowdshield_ai/
├── app.py                              # Unified Hugging Face Spaces / Gradio + FastAPI entry point (port 7860)
├── configs/
│   └── config.yaml                     # 4-camera config, polygon zones, risk weights & alert thresholds
├── docs/                               # Showcase walkthrough video & 3D HUD screenshots
│   ├── demo_walkthrough.mp4
│   ├── hud_3d_twin.png
│   ├── hud_alerts_zones.png
│   └── hud_waveforms.png
├── frontend/
│   ├── dist/                           # Pre-built production React 3D HUD bundle served by FastAPI
│   └── src/
│       ├── App.jsx                     # 4-camera command center, WebSockets, PDF export & alarm state
│       ├── config/api.js               # Dynamic origin / WS URL resolver (prod & Vite dev)
│       ├── hooks/useAlertSiren.js      # Web Audio two-tone emergency siren synth
│       └── components/
│           ├── SpatialCrowdTwin.jsx    # Three.js / R3F 3D Digital Twin stage & medical beacons
│           ├── RiskGauge.jsx           # Kinetic radial risk meter, TTC forecast & AI Tactical Advisor
│           ├── TelemetryCharts.jsx     # 90-sample kinetic velocity, entropy & density SVG waveforms
│           ├── ZoneMatrix.jsx          # Polygon zone capacity saturation & Fruin LOS matrix
│           ├── IncidentPanel.jsx       # Live incident alert feed, Telegram status & snapshot modal
│           ├── GuardSettingsModal.jsx  # In-app Telegram / Twilio guard credential configuration
│           ├── SourceModal.jsx         # Multi-video upload library, RTSP/webcam & scenario switcher
│           ├── HudPrimitives.jsx       # Tactical corner brackets & frosted-glass HUD containers
│           └── ErrorBoundary.jsx       # Defensive render recovery boundary
├── models/
│   └── yolo11n.onnx                    # CPU-optimized 416x416 dynamic YOLOv11n ONNX weights
├── sample_data/
│   ├── generate_sample_video.py        # Multi-phase crowd demo generator
│   └── README.md
├── scripts/
│   └── export_onnx.py                  # YOLOv11 -> ONNX exporter & CPU/CUDA latency benchmark
├── src/
│   ├── config.py                       # Pydantic YAML & .env configuration models
│   ├── ingestion/stream_reader.py      # Threaded RTSP/MP4/webcam/synthetic reader + 0.5Hz standby throttle
│   ├── vision/
│   │   ├── detector.py                 # Shared-session ONNX/YOLO/HOG + ByteTrack + fallen-person detector
│   │   ├── motion_analyzer.py          # Farneback optical flow, angular entropy, counterflow & divergence
│   │   ├── zone_monitor.py             # Polygon density (p/m²) & Fruin LOS A–F classifier
│   │   └── heatmap.py                  # Gaussian splat heatmap, flow vectors & PERSON DOWN overlays
│   ├── engine/
│   │   ├── risk_scorer.py              # 5-factor synergy risk scorer, FP filters & 2–5m TTC forecast
│   │   ├── tactical_advisor.py         # Hybrid offline rule + optional LLM tactical action engine
│   │   ├── pdf_report.py               # fpdf2 executive shift audit PDF report generator
│   │   └── pipeline.py                 # 4-camera active/standby orchestration & async alerting
│   ├── alerts/notifier.py              # Non-blocking Telegram sendPhoto & Twilio WhatsApp/SMS dispatcher
│   ├── database/db.py                  # SQLite WAL persistence for telemetry, incidents & dispatch logs
│   └── api/main.py                     # FastAPI REST endpoints, WebSocket streams & static SPA serving
├── tests/
│   └── test_crowdshield.py             # Unit & end-to-end API/WebSocket/PDF/Gradio test suite
├── Dockerfile                          # Production Python 3.11 + Node 20 single-container build (port 7860)
├── docker-compose.yml                  # One-command container orchestration
└── requirements.txt                    # Python backend dependencies
```

---

<div align="center">

<img src="https://capsule-render.vercel.app/api?type=waving&color=0:dc2626,50:0891b2,100:050811&height=130&section=footer&text=Built%20by%20Anant%20Raj%20Malik&fontSize=24&fontColor=f8fafc&fontAlignY=68&desc=github.com%2Fanantmalik1%20%E2%80%A2%20CrowdShield%20AI&descAlignY=86&descSize=14" width="100%" alt="Built by Anant Raj Malik" />

**Crafted by [Anant Raj Malik](https://github.com/anantmalik1)**

</div>
