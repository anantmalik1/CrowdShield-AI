# Sample Data & Testing Guide

CrowdShield AI supports **four input modes** out of the box:

## 1. Built-in Demo Video Generator (Zero Setup)
Generate a multi-phase `.mp4` test sequence (Normal Transit → Bottleneck Surge → Stampede Crush → Dispersal):

```bash
python sample_data/generate_sample_video.py --output sample_data/demo_crowd.mp4 --duration 36 --fps 18
```

`configs/config.yaml` points `cam_01` to `sample_data/demo_crowd.mp4` by default (and seamlessly falls back to the real-time synthetic crowd generator if the MP4 has not been generated yet).

## 2. Live Webcam Feed
In `configs/config.yaml`, set `source: 0` (or switch via the dashboard **"Feed / Scenario"** modal by entering `0`).

## 3. RTSP CCTV Camera Stream
Set `source: "rtsp://username:password@camera-ip:554/stream1"` in `configs/config.yaml` or via `POST /api/cameras/cam_01/source`.

## 4. Public Crowd Research Datasets
You can test CrowdShield AI with real surveillance benchmarks:
- **PETS 2009** (`S1.L1` / `S3.MF` crowd density & evacuation sequences)
- **UMN Crowd Activity Dataset** (normal walking transitioning into sudden multi-directional panic dispersal)
- **UCF Crowd Counting / ShanghaiTech** video sequences

Upload any `.mp4` / `.avi` directly inside the dashboard via **Feed / Scenario → Upload Crowd Video**.
