"""Typed YAML configuration loader and validator for CrowdShield AI."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional, Tuple, Union

import yaml  # pyrefly: ignore[untyped-import]
from dotenv import load_dotenv
from pydantic import BaseModel, Field, field_validator


class SystemConfig(BaseModel):
    name: str = "CrowdShield AI"
    version: str = "1.0.0"
    environment: str = "production"
    log_level: str = "INFO"


class ZoneConfig(BaseModel):
    id: str
    name: str
    mode: Literal["normalized", "pixel"] = "normalized"
    polygon: List[List[float]]
    area_sqm: float = Field(gt=0.0, default=20.0)
    capacity: int = Field(gt=0, default=50)
    warning_density: float = Field(gt=0.0, default=2.0)
    critical_density: float = Field(gt=0.0, default=3.8)

    @field_validator("polygon")
    @classmethod
    def _validate_polygon(cls, value: List[List[float]]) -> List[List[float]]:
        if len(value) < 3:
            raise ValueError("Zone polygon must contain at least 3 points")
        for pt in value:
            if len(pt) != 2:
                raise ValueError("Each polygon point must be [x, y]")
        return value


class CameraConfig(BaseModel):
    id: str
    name: str
    location: str = "Unassigned Sector"
    source: Union[str, int] = "synthetic://station_concourse"
    fallback_synthetic: bool = True
    enabled: bool = True
    loop: bool = True
    fps_target: int = Field(ge=1, le=60, default=18)
    resolution: Tuple[int, int] = (960, 540)
    pixels_per_meter: float = Field(gt=1.0, default=25.0)
    zones: List[ZoneConfig] = Field(default_factory=list)


class DetectorConfig(BaseModel):
    backend: Literal["auto", "onnx", "ultralytics", "hog"] = "auto"
    weights_path: str = "models/yolo11n.pt"
    onnx_path: str = "models/yolo11n.onnx"
    confidence_threshold: float = Field(ge=0.05, le=0.99, default=0.35)
    iou_threshold: float = Field(ge=0.05, le=0.99, default=0.45)
    imgsz: int = Field(ge=160, le=1920, default=416)
    frame_skip: int = Field(ge=1, le=6, default=2)
    device: str = "auto"
    person_class_id: int = 0


class TrackerConfig(BaseModel):
    track_high_thresh: float = 0.45
    track_low_thresh: float = 0.15
    new_track_thresh: float = 0.45
    track_buffer: int = 30
    match_thresh: float = 0.78
    max_trajectory_len: int = 24


class MotionConfig(BaseModel):
    flow_scale: float = Field(gt=0.1, le=1.0, default=0.5)
    pyr_scale: float = 0.5
    levels: int = 3
    winsize: int = 15
    iterations: int = 3
    poly_n: int = 5
    poly_sigma: float = 1.2
    min_flow_magnitude: float = 0.45
    entropy_bins: int = Field(ge=4, le=72, default=16)
    baseline_window: int = 60
    velocity_spike_sigma: float = 2.2
    camera_shake_uniformity: float = 0.88
    camera_shake_min_mag: float = 2.5


class HeatmapConfig(BaseModel):
    gaussian_sigma: float = 24.0
    temporal_decay: float = Field(ge=0.0, le=0.98, default=0.72)
    alpha: float = Field(ge=0.05, le=0.95, default=0.52)
    colormap: Literal["turbo", "inferno", "jet"] = "turbo"
    draw_heatmap: bool = True
    draw_flow_vectors: bool = True
    vector_step: int = Field(ge=8, le=80, default=26)
    draw_tracks: bool = True
    draw_zones: bool = True
    draw_hud: bool = False


class VisionConfig(BaseModel):
    detector: DetectorConfig = Field(default_factory=DetectorConfig)
    tracker: TrackerConfig = Field(default_factory=TrackerConfig)
    motion: MotionConfig = Field(default_factory=MotionConfig)
    heatmap: HeatmapConfig = Field(default_factory=HeatmapConfig)


class RiskWeightsConfig(BaseModel):
    density: float = 0.30
    entropy: float = 0.25
    velocity_spike: float = 0.20
    compression: float = 0.15
    zone_pressure: float = 0.10


class RiskThresholdsConfig(BaseModel):
    low: float = 25.0
    elevated: float = 50.0
    high: float = 70.0
    critical: float = 85.0


class SuppressionConfig(BaseModel):
    min_persistence_frames: int = 6
    min_persistence_seconds: float = 2.0
    min_people_for_turbulence: int = 5
    hysteresis_drop: float = 6.0
    suppress_camera_shake: bool = True


class ForecastConfig(BaseModel):
    trend_window_seconds: float = 30.0
    horizon_minutes: float = 3.0
    early_warning_ttc_minutes: float = 5.0


class RiskEngineConfig(BaseModel):
    window_seconds: float = 15.0
    ema_alpha: float = 0.35
    weights: RiskWeightsConfig = Field(default_factory=RiskWeightsConfig)
    thresholds: RiskThresholdsConfig = Field(default_factory=RiskThresholdsConfig)
    suppression: SuppressionConfig = Field(default_factory=SuppressionConfig)
    forecast: ForecastConfig = Field(default_factory=ForecastConfig)


class TelegramAlertConfig(BaseModel):
    enabled: bool = True
    bot_token_env: str = "TELEGRAM_BOT_TOKEN"
    chat_id_env: str = "TELEGRAM_CHAT_ID"


class TwilioAlertConfig(BaseModel):
    enabled: bool = True
    channel: Literal["whatsapp", "sms"] = "whatsapp"
    account_sid_env: str = "TWILIO_ACCOUNT_SID"
    auth_token_env: str = "TWILIO_AUTH_TOKEN"
    from_number_env: str = "TWILIO_FROM_NUMBER"
    to_numbers_env: str = "TWILIO_TO_NUMBERS"
    public_media_base_url_env: str = "PUBLIC_MEDIA_BASE_URL"


class AlertsConfig(BaseModel):
    enabled: bool = True
    min_severity: Literal["ELEVATED", "HIGH", "CRITICAL"] = "HIGH"
    cooldown_seconds: int = 120
    escalation_cooldown_seconds: int = 30
    snapshot_dir: str = "data/snapshots"
    telegram: TelegramAlertConfig = Field(default_factory=TelegramAlertConfig)
    twilio: TwilioAlertConfig = Field(default_factory=TwilioAlertConfig)


class DatabaseConfig(BaseModel):
    path: str = "data/crowdshield.db"
    telemetry_interval_seconds: float = 1.0
    retention_days: int = 30


class ServerConfig(BaseModel):
    host: str = "0.0.0.0"
    port: int = 8000
    ws_fps: int = 15
    jpeg_quality: int = 82
    cors_origins: List[str] = Field(default_factory=lambda: ["*"])


class AppConfig(BaseModel):
    system: SystemConfig = Field(default_factory=SystemConfig)
    cameras: List[CameraConfig] = Field(default_factory=list)
    vision: VisionConfig = Field(default_factory=VisionConfig)
    risk_engine: RiskEngineConfig = Field(default_factory=RiskEngineConfig)
    alerts: AlertsConfig = Field(default_factory=AlertsConfig)
    database: DatabaseConfig = Field(default_factory=DatabaseConfig)
    server: ServerConfig = Field(default_factory=ServerConfig)


def get_project_root() -> Path:
    """Resolve the repository root directory."""
    return Path(__file__).resolve().parent.parent


def load_config(config_path: Optional[Union[str, Path]] = None) -> AppConfig:
    """Load YAML configuration and environment variables into an AppConfig instance."""
    root = get_project_root()
    load_dotenv(root / ".env", override=False)

    env_path = os.getenv("CROWDSHIELD_CONFIG")
    resolved = Path(config_path or env_path or (root / "configs" / "config.yaml"))
    if not resolved.is_absolute():
        resolved = root / resolved

    raw: Dict[str, Any] = {}
    if resolved.exists():
        with resolved.open("r", encoding="utf-8") as handle:
            raw = yaml.safe_load(handle) or {}

    return AppConfig.model_validate(raw)
