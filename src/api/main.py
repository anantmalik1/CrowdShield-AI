"""FastAPI server exposing REST control endpoints, incident forensics, and live WebSocket streams."""

from __future__ import annotations

import asyncio
import base64
import logging
import os
import re
import shutil
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional

from fastapi import FastAPI, File, HTTPException, Query, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from src.config import ZoneConfig, get_project_root, load_config
from src.engine.pdf_report import generate_audit_pdf_bytes
from src.engine.pipeline import CrowdShieldPipeline
from src.ingestion.stream_reader import ScenarioType

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
)
logger = logging.getLogger(__name__)

_config = load_config()
_pipeline: Optional[CrowdShieldPipeline] = None


def get_pipeline() -> CrowdShieldPipeline:
    if _pipeline is None:
        raise HTTPException(status_code=503, detail="CrowdShield pipeline is not initialized")
    return _pipeline


@asynccontextmanager
async def lifespan(app: FastAPI):
    global _pipeline
    loop = asyncio.get_running_loop()
    _pipeline = CrowdShieldPipeline(_config)
    _pipeline.start(loop=loop)
    try:
        yield
    finally:
        if _pipeline is not None:
            _pipeline.stop()
            _pipeline = None


app = FastAPI(
    title="CrowdShield AI API",
    description="Real-Time Crowd Dynamics, Stampede Early-Warning & Automated Alert System",
    version=_config.system.version,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=_config.server.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class OverlayUpdateRequest(BaseModel):
    draw_heatmap: Optional[bool] = None
    draw_flow_vectors: Optional[bool] = None
    draw_tracks: Optional[bool] = None
    draw_zones: Optional[bool] = None
    draw_hud: Optional[bool] = None


class SourceSwitchRequest(BaseModel):
    source: str = Field(..., min_length=1)


class ScenarioSwitchRequest(BaseModel):
    camera_id: str = "cam_01"
    scenario: ScenarioType


class AcknowledgeRequest(BaseModel):
    operator: str = "SOC Duty Officer"


class TestAlertRequest(BaseModel):
    camera_id: str = "cam_01"


class AlertSettingsUpdateRequest(BaseModel):
    guard_name: Optional[str] = None
    guard_phone: Optional[str] = None
    telegram_bot_token: Optional[str] = None
    telegram_chat_id: Optional[str] = None
    clear_telegram: bool = False
    cooldown_seconds: Optional[int] = Field(default=None, ge=5, le=3600)
    critical_threshold: Optional[float] = Field(default=None, ge=40.0, le=99.0)


def _mask_secret(value: str) -> str:
    if not value:
        return ""
    if len(value) <= 8:
        return "••••"
    return f"{value[:4]}••••{value[-4:]}"


def _upsert_env_vars(updates: Dict[str, str]) -> None:
    env_path = get_project_root() / ".env"
    lines: List[str] = []
    if env_path.exists():
        lines = env_path.read_text(encoding="utf-8").splitlines()

    remaining = {k: v.replace("\r", "").replace("\n", "") for k, v in updates.items()}
    new_lines: List[str] = []
    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in line:
            new_lines.append(line)
            continue
        key = line.split("=", 1)[0].strip()
        if key in remaining:
            new_lines.append(f"{key}={remaining.pop(key)}")
        else:
            new_lines.append(line)

    for key, val in remaining.items():
        new_lines.append(f"{key}={val}")

    env_path.write_text("\n".join(new_lines) + "\n", encoding="utf-8")


def _compute_alert_settings_snapshot() -> Dict[str, Any]:
    tg = _config.alerts.telegram
    tw = _config.alerts.twilio
    tg_token = os.getenv(tg.bot_token_env, "").strip()
    tg_chat = os.getenv(tg.chat_id_env, "").strip()
    tg_ready = bool(tg.enabled and tg_token and tg_chat)

    tw_sid = os.getenv(tw.account_sid_env, "").strip()
    tw_auth = os.getenv(tw.auth_token_env, "").strip()
    tw_from = os.getenv(tw.from_number_env, "").strip()
    tw_to = os.getenv(tw.to_numbers_env, "").strip()
    tw_ready = bool(tw.enabled and tw_sid and tw_auth and tw_from and tw_to)

    return {
        "guard_name": os.getenv("GUARD_NAME", "Control Room Guard"),
        "guard_phone": tw_to,
        "telegram_bot_token_masked": _mask_secret(tg_token),
        "telegram_chat_id": tg_chat,
        "telegram_configured": tg_ready,
        "twilio_configured": tw_ready,
        "twilio_channel": tw.channel,
        "cooldown_seconds": _config.alerts.cooldown_seconds,
        "critical_threshold": _config.risk_engine.thresholds.critical,
        "dispatch_mode": "LIVE DISPATCH" if (tg_ready or tw_ready) else "DRY_RUN",
    }


@app.get("/api/health")
def health_check() -> Dict[str, Any]:
    pipe = get_pipeline()
    cameras = []
    for cam_id, worker in pipe.workers.items():
        st = worker.reader.get_status()
        cameras.append(
            {
                "camera_id": cam_id,
                "name": worker.cam_config.name,
                "connected": st.connected,
                "is_synthetic": st.is_synthetic,
                "scenario": st.scenario,
                "actual_fps": st.actual_fps,
                "detector_backend": worker.detector.active_backend,
            }
        )
    return {
        "status": "ok",
        "system": _config.system.name,
        "version": _config.system.version,
        "uptime_sec": round(time.time() - pipe.start_time, 1),
        "cameras": cameras,
    }


@app.get("/api/config")
def get_sanitized_config() -> Dict[str, Any]:
    snap = _compute_alert_settings_snapshot()
    return {
        "system": _config.system.model_dump(),
        "cameras": [cam.model_dump() for cam in _config.cameras if cam.enabled],
        "risk_engine": _config.risk_engine.model_dump(),
        "alerts": {
            "enabled": _config.alerts.enabled,
            "min_severity": _config.alerts.min_severity,
            "cooldown_seconds": _config.alerts.cooldown_seconds,
            "telegram_enabled": _config.alerts.telegram.enabled,
            "telegram_configured": snap["telegram_configured"],
            "twilio_configured": snap["twilio_configured"],
            "dispatch_mode": snap["dispatch_mode"],
            "twilio_channel": _config.alerts.twilio.channel,
        },
        "server": {"ws_fps": _config.server.ws_fps},
    }


@app.get("/api/cameras")
def list_cameras() -> List[Dict[str, Any]]:
    pipe = get_pipeline()
    out: List[Dict[str, Any]] = []
    for cam_id, worker in pipe.workers.items():
        _, tel, _ = worker.get_latest_packet()
        out.append(
            {
                "camera_id": cam_id,
                "name": worker.cam_config.name,
                "location": worker.cam_config.location,
                "zones": [z.model_dump() for z in worker.cam_config.zones],
                "telemetry": tel,
            }
        )
    return out


@app.post("/api/cameras/{camera_id}/activate")
def activate_camera_inference(camera_id: str) -> Dict[str, Any]:
    pipe = get_pipeline()
    if not pipe.set_active_camera(camera_id):
        raise HTTPException(status_code=404, detail=f"Camera '{camera_id}' not found")
    return {"active_camera_id": camera_id, "status": "active"}


@app.put("/api/cameras/{camera_id}/zones")
def update_camera_zones(camera_id: str, zones: List[ZoneConfig]) -> Dict[str, Any]:
    pipe = get_pipeline()
    worker = pipe.get_worker(camera_id)
    if worker is None:
        raise HTTPException(status_code=404, detail=f"Camera '{camera_id}' not found")
    worker.update_zones(zones)
    return {"camera_id": camera_id, "zones_count": len(zones), "status": "updated"}


@app.post("/api/cameras/{camera_id}/source")
def switch_camera_source(camera_id: str, req: SourceSwitchRequest) -> Dict[str, Any]:
    pipe = get_pipeline()
    if not pipe.switch_source(camera_id, req.source):
        raise HTTPException(status_code=404, detail=f"Camera '{camera_id}' not found")
    return {"camera_id": camera_id, "source": req.source, "status": "switched"}


@app.post("/api/cameras/{camera_id}/overlays")
def update_camera_overlays(camera_id: str, req: OverlayUpdateRequest) -> Dict[str, Any]:
    pipe = get_pipeline()
    worker = pipe.get_worker(camera_id)
    if worker is None:
        raise HTTPException(status_code=404, detail=f"Camera '{camera_id}' not found")
    updates = {k: v for k, v in req.model_dump().items() if v is not None}
    current = worker.set_overlays(**updates)
    return {"camera_id": camera_id, "overlays": current}


@app.post("/api/simulation/scenario")
def set_simulation_scenario(req: ScenarioSwitchRequest) -> Dict[str, Any]:
    pipe = get_pipeline()
    if not pipe.set_scenario(req.camera_id, req.scenario):
        raise HTTPException(status_code=404, detail=f"Camera '{req.camera_id}' not found")
    return {"camera_id": req.camera_id, "scenario": req.scenario, "status": "active"}


@app.get("/api/videos/library")
def list_video_library() -> Dict[str, Any]:
    root = get_project_root()
    allowed_exts = {".mp4", ".avi", ".mov", ".mkv", ".webm"}
    sources = [
        ("uploaded", root / "data" / "uploads"),
        ("sample", root / "sample_data"),
    ]
    videos: List[Dict[str, Any]] = []
    for source_type, folder in sources:
        if not folder.exists():
            continue
        for item in folder.iterdir():
            if not item.is_file() or item.suffix.lower() not in allowed_exts:
                continue
            stat = item.stat()
            rel_path = item.relative_to(root).as_posix()
            videos.append(
                {
                    "id": f"{source_type}:{item.name}",
                    "filename": item.name,
                    "path": rel_path,
                    "source_type": source_type,
                    "size_mb": round(stat.st_size / (1024.0 * 1024.0), 2),
                    "modified_ts": stat.st_mtime,
                }
            )
    videos.sort(key=lambda v: (0 if v["source_type"] == "uploaded" else 1, -float(v["modified_ts"])))
    return {"count": len(videos), "videos": videos}


@app.post("/api/videos/upload")
async def upload_video_source(
    camera_id: Optional[str] = Query(default=None),
    auto_assign: bool = Query(default=True),
    files: Optional[List[UploadFile]] = File(default=None),
    file: Optional[UploadFile] = File(default=None),
) -> Dict[str, Any]:
    pipe = get_pipeline()
    if camera_id is not None and pipe.get_worker(camera_id) is None:
        raise HTTPException(status_code=404, detail=f"Camera '{camera_id}' not found")

    incoming: List[UploadFile] = []
    if files:
        incoming.extend(files)
    if file is not None:
        incoming.append(file)
    if not incoming:
        raise HTTPException(status_code=400, detail="No video files provided")

    allowed_exts = {".mp4", ".avi", ".mov", ".mkv", ".webm"}
    root = get_project_root()
    uploads_dir = root / "data" / "uploads"
    uploads_dir.mkdir(parents=True, exist_ok=True)

    saved_items: List[Dict[str, Any]] = []
    stamp = int(time.time())
    for idx, upload in enumerate(incoming):
        orig_name = upload.filename or f"upload_{idx}.mp4"
        ext = Path(orig_name).suffix.lower()
        if ext not in allowed_exts:
            raise HTTPException(status_code=400, detail=f"Unsupported video extension for '{orig_name}'")

        raw_stem = re.sub(r"[^A-Za-z0-9._-]+", "_", Path(orig_name).stem).strip("._") or f"video_{idx}"
        suffix = f"_{idx}" if len(incoming) > 1 else ""
        safe_name = f"{raw_stem}_{stamp}{suffix}{ext}"
        dest = uploads_dir / safe_name

        with dest.open("wb") as out_f:
            shutil.copyfileobj(upload.file, out_f)

        rel_path = dest.relative_to(root).as_posix()
        saved_items.append(
            {
                "filename": safe_name,
                "original_name": orig_name,
                "path": rel_path,
                "size_mb": round(dest.stat().st_size / (1024.0 * 1024.0), 2),
            }
        )

    assigned = False
    if camera_id is not None and auto_assign and saved_items:
        pipe.switch_source(camera_id, saved_items[0]["path"])
        assigned = True

    first = saved_items[0]
    return {
        "camera_id": camera_id,
        "filename": first["filename"],
        "path": first["path"],
        "uploaded": saved_items,
        "count": len(saved_items),
        "status": "streaming" if assigned else "saved",
    }


@app.get("/api/telemetry/latest")
def get_latest_telemetry() -> Dict[str, Any]:
    return get_pipeline().get_all_telemetry()


@app.get("/api/telemetry/history")
def get_telemetry_history(
    camera_id: str = Query("cam_01"),
    minutes: int = Query(15, ge=1, le=1440),
    limit: int = Query(240, ge=10, le=2000),
) -> Dict[str, Any]:
    pipe = get_pipeline()
    rows = pipe.db.get_telemetry_series(camera_id=camera_id, minutes=minutes, limit=limit)
    return {"camera_id": camera_id, "count": len(rows), "series": rows}


@app.get("/api/incidents")
def list_incidents(
    camera_id: Optional[str] = None,
    risk_level: Optional[Literal["LOW", "ELEVATED", "HIGH", "CRITICAL"]] = None,
    acknowledged: Optional[bool] = None,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
) -> Dict[str, Any]:
    pipe = get_pipeline()
    items = pipe.db.get_incidents(
        camera_id=camera_id,
        risk_level=risk_level,
        acknowledged=acknowledged,
        limit=limit,
        offset=offset,
    )
    return {"count": len(items), "incidents": items, "stats": pipe.db.get_summary_stats()}


@app.post("/api/incidents/{incident_id}/acknowledge")
def acknowledge_incident(incident_id: int, req: AcknowledgeRequest) -> Dict[str, Any]:
    pipe = get_pipeline()
    ok = pipe.db.acknowledge_incident(incident_id, operator=req.operator)
    if not ok:
        raise HTTPException(status_code=404, detail=f"Incident {incident_id} not found")
    return {"incident_id": incident_id, "acknowledged": True, "acknowledged_by": req.operator}


@app.get("/api/alerts/logs")
def get_alert_logs(limit: int = Query(40, ge=1, le=200)) -> Dict[str, Any]:
    pipe = get_pipeline()
    return {
        "logs": pipe.db.get_alert_logs(limit=limit),
        "cooldowns": pipe.notifier.get_all_cooldowns(),
        "dispatch_status": pipe.notifier.get_dispatch_status(),
    }


@app.get("/api/settings/alerts")
def get_alert_settings() -> Dict[str, Any]:
    return _compute_alert_settings_snapshot()


@app.post("/api/settings/alerts")
def update_alert_settings(req: AlertSettingsUpdateRequest) -> Dict[str, Any]:
    env_updates: Dict[str, str] = {}
    tg_token_env = _config.alerts.telegram.bot_token_env
    tg_chat_env = _config.alerts.telegram.chat_id_env
    tw_to_env = _config.alerts.twilio.to_numbers_env

    if req.guard_name is not None:
        val = req.guard_name.strip()
        os.environ["GUARD_NAME"] = val
        env_updates["GUARD_NAME"] = val

    if req.guard_phone is not None:
        val = req.guard_phone.strip()
        os.environ[tw_to_env] = val
        env_updates[tw_to_env] = val

    if req.clear_telegram:
        os.environ[tg_token_env] = ""
        os.environ[tg_chat_env] = ""
        env_updates[tg_token_env] = ""
        env_updates[tg_chat_env] = ""
    else:
        if req.telegram_bot_token is not None and req.telegram_bot_token.strip():
            val = req.telegram_bot_token.strip()
            os.environ[tg_token_env] = val
            env_updates[tg_token_env] = val
        if req.telegram_chat_id is not None:
            val = req.telegram_chat_id.strip()
            os.environ[tg_chat_env] = val
            env_updates[tg_chat_env] = val

    if env_updates:
        _upsert_env_vars(env_updates)

    if req.cooldown_seconds is not None:
        _config.alerts.cooldown_seconds = req.cooldown_seconds
        if _pipeline is not None:
            _pipeline.notifier.config.cooldown_seconds = req.cooldown_seconds

    if req.critical_threshold is not None:
        crit = float(req.critical_threshold)
        _config.risk_engine.thresholds.critical = crit
        if _config.risk_engine.thresholds.high >= crit:
            _config.risk_engine.thresholds.high = max(25.0, crit - 5.0)
        if _pipeline is not None:
            for worker in _pipeline.workers.values():
                worker.risk_scorer.config.thresholds.critical = crit
                worker.risk_scorer.config.thresholds.high = _config.risk_engine.thresholds.high

    return {
        "status": "updated",
        **_compute_alert_settings_snapshot(),
    }


@app.post("/api/alerts/test")
async def trigger_test_alert(req: TestAlertRequest) -> Dict[str, Any]:
    pipe = get_pipeline()
    try:
        result = await pipe.trigger_test_alert(req.camera_id)
        return {"status": "dispatched", **result}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.get("/api/reports/export-pdf")
def export_audit_pdf_report() -> Response:
    pipe = get_pipeline()
    cameras_tel: List[Dict[str, Any]] = []
    for worker in pipe.workers.values():
        _, tel, _ = worker.get_latest_packet()
        cameras_tel.append(tel)
    incidents = pipe.db.get_incidents(limit=20)
    stats = pipe.db.get_summary_stats()
    pdf_bytes = generate_audit_pdf_bytes(
        system_name=_config.system.name,
        system_version=_config.system.version,
        uptime_sec=round(time.time() - pipe.start_time, 1),
        stats=stats,
        cameras_telemetry=cameras_tel,
        incidents=incidents,
    )
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="crowdshield_audit_report.pdf"'},
    )


@app.get("/api/snapshots/{filename}")
def get_snapshot_file(filename: str) -> FileResponse:
    pipe = get_pipeline()
    safe_name = Path(filename).name
    target = pipe.notifier.snapshot_dir / safe_name
    if not target.exists():
        raise HTTPException(status_code=404, detail="Snapshot not found")
    return FileResponse(path=str(target), media_type="image/jpeg")


@app.get("/api/streams/{camera_id}/snapshot")
def get_live_camera_snapshot(camera_id: str) -> Response:
    pipe = get_pipeline()
    worker = pipe.get_worker(camera_id)
    if worker is None:
        raise HTTPException(status_code=404, detail=f"Camera '{camera_id}' not found")
    jpeg_bytes, _, _ = worker.get_latest_packet()
    if jpeg_bytes is None:
        raise HTTPException(status_code=503, detail="No frame available yet")
    return Response(content=jpeg_bytes, media_type="image/jpeg")


@app.websocket("/ws/stream/{camera_id}")
async def websocket_camera_stream(websocket: WebSocket, camera_id: str) -> None:
    pipe = get_pipeline()
    worker = pipe.get_worker(camera_id)
    if worker is None:
        await websocket.close(code=1008, reason=f"Camera '{camera_id}' not found")
        return

    pipe.set_active_camera(camera_id)
    await websocket.accept()
    interval = 1.0 / max(1, _config.server.ws_fps)
    last_seq = -1

    async def _receive_commands() -> None:
        try:
            while True:
                msg = await websocket.receive_json()
                action = msg.get("action")
                if action == "set_overlays":
                    opts = {
                        k: v
                        for k, v in msg.items()
                        if k in {"draw_heatmap", "draw_flow_vectors", "draw_tracks", "draw_zones", "draw_hud"}
                        and isinstance(v, bool)
                    }
                    if opts:
                        worker.set_overlays(**opts)
                elif action == "set_scenario":
                    scen = msg.get("scenario")
                    if scen in {"auto_cycle", "normal", "surge", "counterflow", "crush"}:
                        pipe.set_scenario(camera_id, scen)
        except (WebSocketDisconnect, Exception):
            pass

    cmd_task = asyncio.create_task(_receive_commands())
    try:
        while True:
            t0 = time.monotonic()
            jpeg_bytes, telemetry, seq = worker.get_latest_packet()
            if jpeg_bytes is not None and seq != last_seq:
                last_seq = seq
                frame_b64 = base64.b64encode(jpeg_bytes).decode("ascii")
                await websocket.send_json(
                    {
                        "type": "frame",
                        "camera_id": camera_id,
                        "seq": seq,
                        "frame_b64": frame_b64,
                        "telemetry": telemetry,
                    }
                )
            else:
                await websocket.send_json(
                    {
                        "type": "telemetry",
                        "camera_id": camera_id,
                        "seq": seq,
                        "telemetry": telemetry,
                    }
                )
            elapsed = time.monotonic() - t0
            await asyncio.sleep(max(0.02, interval - elapsed))
    except WebSocketDisconnect:
        logger.debug("WebSocket disconnected for camera %s", camera_id)
    finally:
        cmd_task.cancel()


@app.websocket("/ws/telemetry")
async def websocket_global_telemetry(websocket: WebSocket) -> None:
    pipe = get_pipeline()
    await websocket.accept()
    try:
        while True:
            await websocket.send_json({"type": "global_telemetry", "data": pipe.get_all_telemetry()})
            await asyncio.sleep(0.75)
    except WebSocketDisconnect:
        pass


# Serve built production React dashboard when available (single-container & HF Spaces)
_frontend_dist = (get_project_root() / "frontend" / "dist").resolve()
_index_html = _frontend_dist / "index.html"
if _frontend_dist.exists() and _index_html.is_file():
    _assets_dir = _frontend_dist / "assets"
    if _assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=str(_assets_dir)), name="frontend_assets")

    @app.get("/", include_in_schema=False)
    def serve_spa_root() -> FileResponse:
        return FileResponse(str(_index_html), media_type="text/html")

    @app.get("/{full_path:path}", include_in_schema=False)
    def serve_spa(full_path: str) -> FileResponse:
        if full_path in {"api", "ws", "gradio"} or full_path.startswith(("api/", "ws/", "gradio/")):
            raise HTTPException(status_code=404, detail="Endpoint not found")
        if full_path:
            candidate = (_frontend_dist / full_path).resolve()
            if candidate.is_relative_to(_frontend_dist) and candidate.is_file():
                return FileResponse(str(candidate))
        return FileResponse(str(_index_html), media_type="text/html")
