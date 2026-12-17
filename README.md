<div align="center">

<img src="docs/svg/hero_3d_hud.svg" width="100%" alt="CrowdShield AI — 3D Spatial Digital Twin & Predictive Stampede Command Center" />

<br/>

<a href="https://github.com/anantmalik1/CrowdShield-AI">
  <img src="https://readme-typing-svg.demolab.com?font=JetBrains+Mono&weight=700&size=20&duration=3100&pause=900&color=22D3EE&center=true&vCenter=true&width=720&height=44&lines=Real-Time+YOLOv11+ONNX+Detection;2%E2%80%935+Min+Predictive+Stampede+Warning;Three.js+3D+Digital+Twin+HUD;Automated+Telegram+%26+PDF+Dispatch" alt="CrowdShield AI Capabilities" />
</a>

<br/>

![Live Telemetry](https://img.shields.io/badge/Live_Telemetry-4_Cameras_WS-06B6D4?style=for-the-badge&logo=socketdotio&logoColor=white)
![CPU Optimized ONNX](https://img.shields.io/badge/CPU_Optimized-YOLOv11n_ONNX_416px-10B981?style=for-the-badge&logo=onnx&logoColor=white)
![Zero-Latency WebSockets](https://img.shields.io/badge/Zero--Latency-FastAPI_WebSockets-F59E0B?style=for-the-badge&logo=fastapi&logoColor=white)
![MIT License](https://img.shields.io/badge/License-MIT-EF4444?style=for-the-badge&logo=opensourceinitiative&logoColor=white)

<p align="center">
  <strong>Next-Generation Crowd Safety Intelligence for Railway Terminals, Stadiums &amp; High-Density Transit Chokepoints</strong><br/>
  Combining shared-session YOLOv11n ONNX + ByteTrack tracking, Farneback dense optical flow physics, collapse detection, a React Three Fiber holographic 3D Twin, AI tactical recommendations, and multi-channel incident alerting.
</p>

</div>

---

## 🧊 3D Isometric System Architecture

<div align="center">
  <img src="docs/svg/architecture_3d.svg" width="100%" alt="3D Isometric System Architecture" />
</div>

- **Tier 01 — 4× RTSP / Video Feeds:** Concurrent multi-camera reader (`cam_01`–`cam_04`) with drop-oldest bounded queues, active full-FPS processing, `0.5 Hz` background standby throttling, and synthetic crowd simulation.
- **Tier 02 — YOLOv11n ONNX + Optical Flow:** Single shared thread-locked `onnxruntime` session (`416×416`, `frame_skip = 2`), two-stage Kalman ByteTrack IDs, stationary `PERSON DOWN` collapse tracking, and Farneback velocity/entropy physics.
- **Tier 03 — 5-Factor Synergy Risk Engine:** 15-second sliding window risk fusion, Fruin LOS spatial zone grading, global camera-shake rejection, hysteresis persistence gating, `2–5 min` Time-to-Crush (`TTC`) forecasting, and hybrid AI tactical guidance.
- **Tier 04 — FastAPI WebSocket Stream:** Low-latency `/ws/stream/{camera_id}` & `/ws/telemetry` push pipelines, SQLite WAL audit trails, live Guard Settings API, built-in SPA asset serving, and `fpdf2` PDF shift report generation.
- **Tier 05 — React / Three.js 3D HUD + Telegram/PDF:** Interactive 3D Digital Twin with dynamic agent beacons, picture-in-picture CV vision overlays, Web Audio emergency siren, Telegram `sendPhoto` alerting, and 1-click PDF export.

---

## 🖥️ 3D Spatial Command Center Showcase

<!-- Video walkthrough will be added here later -->

### 3D Digital Twin, Forecast Banner & AI Tactical Action Advisor

<div align="center">
  <img src="docs/hud_3d_twin.png" width="100%" alt="3D Digital Twin and Predictive Risk Engine" />
</div>

> **Live Spatial Digital Twin:** Real-time Three.js venue grid (`West Entry Corridor`, `Platform Turnstile Bottleneck`, `East Escalator Approach`) paired with the kinetic radial risk meter, `2–5 min` projected hazard trajectory, estimated `TTC`, and instant crowd-diversion advice.

### Live Incident Alert Feed, Vision Overlays & Fruin LOS Matrix

<div align="center">
  <img src="docs/hud_alerts_zones.png" width="100%" alt="Live Incident Alert Feed, Telegram Dispatch and Fruin LOS Matrix" />
</div>

> **Annotated AI Vision & Automated Dispatch:** Toggleable `Boxes`, `Heat`, `Flow`, and `Zones` layers (`COUNTERFLOW` & `PERSON DOWN` detection), verified Telegram delivery logs (`telegram:SENT`), interactive snapshot modal inspection, and polygon `LOS-A`–`LOS-F` saturation meters.

### Kinetic Velocity & Entropy Waveforms

<div align="center">
  <img src="docs/hud_waveforms.png" width="100%" alt="Kinetic Velocity and Entropy Waveforms" />
</div>

> **Multi-Channel Rolling Telemetry:** Smooth 90-sample timeline plotting **Risk %**, **Velocity (/5 m/s)**, **Entropy %**, **Density**, and **Compression %** against calibrated `HIGH (70%)` and `CRITICAL (85%)` escalation thresholds.

---

## ⚡ 5-Factor Predictive Risk Synergy Engine

<div align="center">
  <img src="docs/svg/risk_engine_3d.svg" width="100%" alt="5-Factor Predictive Risk Synergy Engine" />
</div>

<details>
<summary><strong>📐 Expand Mathematical Formulation, Fruin LOS Scale &amp; TTC Lead Calculation</strong></summary>

1. **Directional Shannon Angular Entropy ($H \in [0, 1]$):** Optical flow vectors above `min_flow_magnitude` are binned into $N = 16$ orientation sectors weighted by magnitude:
   $$H = -\frac{1}{\ln N} \sum_{k=1}^{N} p_k \ln p_k$$
2. **Synergy Risk Fusion ($R_{\text{raw}}$):** Combines the weighted 5-factor score with a nonlinear density–turbulence interaction multiplier:
   $$R_{\text{raw}} = 0.30 S_{\text{density}} + 0.25 S_{\text{entropy}} + 0.20 S_{\text{velocity}} + 0.15 S_{\text{compression}} + 0.10 S_{\text{zone}} + 0.24 \left(\frac{S_{\text{density}}}{100}\right) S_{\text{turbulence}}$$
3. **Fruin Level-of-Service (`LOS-A` to `LOS-F`):** Polygon footpoint density ($\text{pax/m}^2$) classifies every monitored bottleneck from **LOS-A** (`< 0.35 p/m²`, free flow) through **LOS-E/F** (`> 2.17–3.5+ p/m²`, breakdown & crush risk).
4. **Time-to-Crush (`TTC`) Lead Forecasting:** Recency-weighted linear regression over the 30-second risk slope ($\text{d}R / \text{d}t > 0$) projects $+3\text{ min}$ risk and estimates minutes remaining until `critical` threshold crossing (`85%`), gating alerts with camera-shake rejection and temporal persistence (`>= 2.0s`).

</details>

---

## 🛠️ 3D Holographic Tech Stack

<div align="center">
  <img src="docs/svg/tech_stack_3d.svg" width="100%" alt="CrowdShield AI 3D Holographic Tech Stack" />
</div>

| Layer | Core Technologies | Key Role in Pipeline |
| :--- | :--- | :--- |
| **AI & Computer Vision** | **Python 3.11**, **YOLOv11 ONNX**, **OpenCV** | Shared `416×416` ONNX Runtime CPU inference (`ORT_SEQUENTIAL`), Kalman ByteTrack, `PERSON DOWN` collapse tracking, Farneback optical flow, and Gaussian heatmaps |
| **Backend & Streaming** | **FastAPI**, **WebSockets**, **SQLite**, **Gradio** | Async multi-camera orchestration (`pipeline.py`), `/ws/stream` & `/ws/telemetry` push, WAL forensic DB, SPA static serving, and mounted `/gradio` console |
| **3D Spatial Frontend** | **React 18**, **Three.js / Vite**, **Tailwind CSS** | Dynamic-origin SPA (`api.js`), instanced low-poly R3F 3D Digital Twin (`dpr={[1, 1.5]}`), Web Audio siren synth, and tactical glassmorphic HUD |
| **Alerts & Deployment** | **Docker**, **Telegram Bot API**, **fpdf2**, **Twilio** | Single-container `python:3.11-slim` + Node 20 runtime on port `7860`, annotated `sendPhoto` bot alerts, guard setup modal, and 1-click PDF shift audits |

---

## 🗂️ 3D Project Structure

<div align="center">
  <img src="docs/svg/project_structure_3d.svg" width="100%" alt="CrowdShield AI 3D Repository Blueprint" />
</div>

---

## 🚀 Quickstart

### Option 1: Docker Compose (Single Container • Port `7860`)

```bash
cp .env.example .env
docker-compose up --build
```

Open **http://localhost:7860** to access the full 3D Spatial Command Center HUD, REST API, and WebSocket feeds.

### Option 2: Local Python Backend + React Vite Dev

```bash
# 1. Configure Python backend
python -m venv .venv
# Windows PowerShell: .venv\Scripts\Activate.ps1
# Linux/macOS:        source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env

# 2. Export CPU-optimized YOLOv11n ONNX weights (optional; auto-fallbacks to MOG2+HOG if absent)
python scripts/export_onnx.py --weights models/yolo11n.pt --output models/yolo11n.onnx --imgsz 416 --dynamic

# 3. Launch FastAPI server (port 8000)
uvicorn src.api.main:app --host 0.0.0.0 --port 8000
```

In a second terminal, start the React + Three.js Vite dev server (`port 5173`):

```bash
npm --prefix frontend install
npm --prefix frontend run dev
```

Visit **http://localhost:5173** for local development, or run `python app.py` to launch the unified server on **http://localhost:7860** (`/` for the 3D HUD and `/gradio` for the Gradio control mount).

---

<div align="center">

<img src="https://capsule-render.vercel.app/api?type=waving&color=0:ef4444,50:0891b2,100:050811&height=130&section=footer&text=Built%20by%20Anant%20Raj%20Malik&fontSize=24&fontColor=f8fafc&fontAlignY=68&desc=github.com%2Fanantmalik1%20%E2%80%A2%20CrowdShield%20AI&descAlignY=86&descSize=14" width="100%" alt="Built by Anant Raj Malik" />

**Crafted by [Anant Raj Malik](https://github.com/anantmalik1)**

</div>
