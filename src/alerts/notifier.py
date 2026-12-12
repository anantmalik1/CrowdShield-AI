"""Asynchronous Telegram Bot API & Twilio WhatsApp/SMS alert dispatcher with snapshot & cooldown timer."""

from __future__ import annotations

import logging
import os
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import cv2
import httpx
import numpy as np

from src.config import AlertsConfig, get_project_root

logger = logging.getLogger(__name__)

_SEVERITY_ORDER: Dict[str, int] = {
    "LOW": 0,
    "ELEVATED": 1,
    "HIGH": 2,
    "CRITICAL": 3,
}


@dataclass
class AlertPayload:
    """Structured incident details passed to the alert dispatcher."""

    camera_id: str
    camera_name: str
    location: str
    risk_score: float
    risk_level: str
    person_count: int
    max_density_ppm2: float
    angular_entropy: float
    velocity_spike_score: float
    compression_score: float
    predicted_ttc_min: Optional[float]
    dominant_zone: Optional[str]
    advisory_message: str
    tactical_recommendation: Optional[str] = None
    annotated_frame: Optional[np.ndarray] = None
    is_test: bool = False


@dataclass
class ChannelDispatchOutcome:
    """Delivery result for a single notification channel."""

    channel: str
    recipient: str
    status: str  # SENT | DRY_RUN | FAILED | SKIPPED
    error_message: Optional[str] = None


@dataclass
class AlertDispatchResult:
    """Aggregated outcome across snapshot storage and notification channels."""

    dispatched: bool
    suppressed_by_cooldown: bool
    cooldown_remaining_sec: float
    snapshot_path: Optional[str]
    snapshot_filename: Optional[str]
    outcomes: List[ChannelDispatchOutcome] = field(default_factory=list)


class AlertNotifier:
    """Async multi-channel incident dispatcher with cooldown & severity escalation."""

    def __init__(self, config: AlertsConfig) -> None:
        self.config = config
        self._last_sent_ts: Dict[str, float] = {}
        self._last_sent_level: Dict[str, str] = {}

        snap_dir = Path(config.snapshot_dir)
        if not snap_dir.is_absolute():
            snap_dir = get_project_root() / snap_dir
        self.snapshot_dir = snap_dir
        self.snapshot_dir.mkdir(parents=True, exist_ok=True)

    def cooldown_remaining(self, camera_id: str, risk_level: str) -> float:
        last_ts = self._last_sent_ts.get(camera_id)
        if last_ts is None:
            return 0.0
        elapsed = time.time() - last_ts
        prev_level = self._last_sent_level.get(camera_id, "LOW")
        is_escalation = _SEVERITY_ORDER.get(risk_level, 0) > _SEVERITY_ORDER.get(prev_level, 0)
        required = self.config.escalation_cooldown_seconds if is_escalation else self.config.cooldown_seconds
        return max(0.0, required - elapsed)

    def get_all_cooldowns(self) -> Dict[str, float]:
        now = time.time()
        out: Dict[str, float] = {}
        for cam_id, ts in self._last_sent_ts.items():
            rem = max(0.0, self.config.cooldown_seconds - (now - ts))
            if rem > 0:
                out[cam_id] = round(rem, 1)
        return out

    def _save_snapshot(self, payload: AlertPayload) -> Tuple[Optional[str], Optional[str]]:
        if payload.annotated_frame is None:
            return None, None
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_%f")[:-3]
        safe_cam = "".join(c if c.isalnum() or c in ("-", "_") else "_" for c in payload.camera_id)
        filename = f"{safe_cam}_{stamp}_{payload.risk_level}.jpg"
        full_path = self.snapshot_dir / filename

        img = payload.annotated_frame.copy()
        h, w = img.shape[:2]
        banner_col = (30, 30, 155) if payload.risk_level == "CRITICAL" else (25, 85, 175)
        cv2.rectangle(img, (0, 0), (w, 40), banner_col, -1)
        ttc_str = f"TTC: {payload.predicted_ttc_min:.1f}m" if payload.predicted_ttc_min else "LIVE ALERT"
        header = (
            f"CROWDSHIELD AI | {payload.camera_id.upper()} | RISK {payload.risk_score:.1f}% "
            f"({payload.risk_level}) | {ttc_str}"
        )
        cv2.putText(img, header, (12, 26), cv2.FONT_HERSHEY_SIMPLEX, 0.54, (255, 255, 255), 1, cv2.LINE_AA)
        cv2.imwrite(str(full_path), img, [cv2.IMWRITE_JPEG_QUALITY, 90])

        rel = f"data/snapshots/{filename}"
        return rel, filename

    def get_dispatch_status(self) -> Dict[str, object]:
        tg_token = os.getenv(self.config.telegram.bot_token_env, "").strip()
        tg_chat = os.getenv(self.config.telegram.chat_id_env, "").strip()
        tg_ready = bool(self.config.telegram.enabled and tg_token and tg_chat)

        tw_sid = os.getenv(self.config.twilio.account_sid_env, "").strip()
        tw_auth = os.getenv(self.config.twilio.auth_token_env, "").strip()
        tw_from = os.getenv(self.config.twilio.from_number_env, "").strip()
        tw_to = os.getenv(self.config.twilio.to_numbers_env, "").strip()
        tw_ready = bool(self.config.twilio.enabled and tw_sid and tw_auth and tw_from and tw_to)

        return {
            "telegram_configured": tg_ready,
            "twilio_configured": tw_ready,
            "dispatch_mode": "LIVE DISPATCH" if (tg_ready or tw_ready) else "DRY_RUN",
        }

    @staticmethod
    def _format_message(payload: AlertPayload) -> str:
        prefix = "[TEST ALERT] " if payload.is_test else ""
        guard_name = os.getenv("GUARD_NAME", "").strip()
        guard_line = f"Assigned Guard: {guard_name}\n" if guard_name else ""
        ttc_line = (
            f"Predicted Critical TTC: {payload.predicted_ttc_min:.1f} min\n"
            if payload.predicted_ttc_min is not None
            else ""
        )
        tactical_line = (
            f"Tactical Plan: {payload.tactical_recommendation}\n"
            if payload.tactical_recommendation
            else ""
        )
        return (
            f"{prefix}CROWDSHIELD AI — {payload.risk_level} CROWD ALERT\n"
            f"{guard_line}"
            f"Camera: {payload.camera_name} ({payload.camera_id})\n"
            f"Location: {payload.location}\n"
            f"Zone: {payload.dominant_zone or 'Primary Concourse'}\n"
            f"Risk Score: {payload.risk_score:.1f}% | Pax: {payload.person_count}\n"
            f"Peak Density: {payload.max_density_ppm2:.2f} p/m2\n"
            f"Angular Entropy: {payload.angular_entropy:.3f} | Compression: {payload.compression_score:.1f}%\n"
            f"{ttc_line}"
            f"Action: {payload.advisory_message}\n"
            f"{tactical_line}".rstrip()
        )

    async def _send_telegram(
        self,
        client: httpx.AsyncClient,
        message: str,
        snapshot_full_path: Optional[Path],
    ) -> ChannelDispatchOutcome:
        tg = self.config.telegram
        if not tg.enabled:
            return ChannelDispatchOutcome(channel="telegram", recipient="disabled", status="SKIPPED")

        token = os.getenv(tg.bot_token_env, "").strip()
        chat_id = os.getenv(tg.chat_id_env, "").strip()
        if not token or not chat_id:
            return ChannelDispatchOutcome(
                channel="telegram",
                recipient="unconfigured",
                status="DRY_RUN",
                error_message="TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID not configured; logged locally.",
            )

        try:
            if snapshot_full_path and snapshot_full_path.exists():
                url = f"https://api.telegram.org/bot{token}/sendPhoto"
                with snapshot_full_path.open("rb") as fh:
                    files = {"photo": (snapshot_full_path.name, fh, "image/jpeg")}
                    data = {"chat_id": chat_id, "caption": message[:1024]}
                    resp = await client.post(url, data=data, files=files)
            else:
                url = f"https://api.telegram.org/bot{token}/sendMessage"
                resp = await client.post(url, data={"chat_id": chat_id, "text": message})

            if resp.status_code == 200:
                return ChannelDispatchOutcome(channel="telegram", recipient=chat_id, status="SENT")
            return ChannelDispatchOutcome(
                channel="telegram",
                recipient=chat_id,
                status="FAILED",
                error_message=f"HTTP {resp.status_code}: {resp.text[:180]}",
            )
        except Exception as exc:
            return ChannelDispatchOutcome(
                channel="telegram",
                recipient=chat_id,
                status="FAILED",
                error_message=str(exc),
            )

    async def _send_twilio(
        self,
        client: httpx.AsyncClient,
        message: str,
        snapshot_filename: Optional[str],
    ) -> List[ChannelDispatchOutcome]:
        tw = self.config.twilio
        if not tw.enabled:
            return [ChannelDispatchOutcome(channel=f"twilio_{tw.channel}", recipient="disabled", status="SKIPPED")]

        sid = os.getenv(tw.account_sid_env, "").strip()
        token = os.getenv(tw.auth_token_env, "").strip()
        from_num = os.getenv(tw.from_number_env, "").strip()
        to_raw = os.getenv(tw.to_numbers_env, "").strip()
        public_base = os.getenv(tw.public_media_base_url_env, "").strip().rstrip("/")

        if not sid or not token or not from_num or not to_raw:
            return [
                ChannelDispatchOutcome(
                    channel=f"twilio_{tw.channel}",
                    recipient="unconfigured",
                    status="DRY_RUN",
                    error_message="Twilio credentials not configured; logged locally.",
                )
            ]

        recipients = [r.strip() for r in to_raw.split(",") if r.strip()]
        outcomes: List[ChannelDispatchOutcome] = []
        url = f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json"

        for to_num in recipients:
            if tw.channel == "whatsapp" and not to_num.startswith("whatsapp:"):
                to_num_fmt = f"whatsapp:{to_num}"
            else:
                to_num_fmt = to_num

            if tw.channel == "whatsapp" and not from_num.startswith("whatsapp:"):
                from_fmt = f"whatsapp:{from_num}"
            else:
                from_fmt = from_num

            form_data = {"From": from_fmt, "To": to_num_fmt, "Body": message}
            if public_base and snapshot_filename:
                form_data["MediaUrl"] = f"{public_base}/api/snapshots/{snapshot_filename}"

            try:
                resp = await client.post(url, data=form_data, auth=(sid, token))
                if 200 <= resp.status_code < 300:
                    outcomes.append(
                        ChannelDispatchOutcome(channel=f"twilio_{tw.channel}", recipient=to_num_fmt, status="SENT")
                    )
                else:
                    outcomes.append(
                        ChannelDispatchOutcome(
                            channel=f"twilio_{tw.channel}",
                            recipient=to_num_fmt,
                            status="FAILED",
                            error_message=f"HTTP {resp.status_code}: {resp.text[:180]}",
                        )
                    )
            except Exception as exc:
                outcomes.append(
                    ChannelDispatchOutcome(
                        channel=f"twilio_{tw.channel}",
                        recipient=to_num_fmt,
                        status="FAILED",
                        error_message=str(exc),
                    )
                )
        return outcomes

    async def dispatch(self, payload: AlertPayload, bypass_cooldown: bool = False) -> AlertDispatchResult:
        if not self.config.enabled and not payload.is_test:
            return AlertDispatchResult(
                dispatched=False,
                suppressed_by_cooldown=False,
                cooldown_remaining_sec=0.0,
                snapshot_path=None,
                snapshot_filename=None,
            )

        if not payload.is_test:
            min_ord = _SEVERITY_ORDER.get(self.config.min_severity, 2)
            cur_ord = _SEVERITY_ORDER.get(payload.risk_level, 0)
            if cur_ord < min_ord:
                return AlertDispatchResult(
                    dispatched=False,
                    suppressed_by_cooldown=False,
                    cooldown_remaining_sec=0.0,
                    snapshot_path=None,
                    snapshot_filename=None,
                )

        if not bypass_cooldown and not payload.is_test:
            rem = self.cooldown_remaining(payload.camera_id, payload.risk_level)
            if rem > 0.0:
                return AlertDispatchResult(
                    dispatched=False,
                    suppressed_by_cooldown=True,
                    cooldown_remaining_sec=round(rem, 1),
                    snapshot_path=None,
                    snapshot_filename=None,
                )

        rel_snap, snap_name = self._save_snapshot(payload)
        full_snap = (self.snapshot_dir / snap_name) if snap_name else None
        message = self._format_message(payload)

        if not payload.is_test:
            self._last_sent_ts[payload.camera_id] = time.time()
            self._last_sent_level[payload.camera_id] = payload.risk_level

        outcomes: List[ChannelDispatchOutcome] = []
        async with httpx.AsyncClient(timeout=12.0) as client:
            tg_outcome = await self._send_telegram(client, message, full_snap)
            outcomes.append(tg_outcome)
            tw_outcomes = await self._send_twilio(client, message, snap_name)
            outcomes.extend(tw_outcomes)

        logger.info(
            "Alert dispatched for %s [%s risk=%.1f%%]: %s",
            payload.camera_id,
            payload.risk_level,
            payload.risk_score,
            [(o.channel, o.status) for o in outcomes],
        )

        return AlertDispatchResult(
            dispatched=True,
            suppressed_by_cooldown=False,
            cooldown_remaining_sec=0.0,
            snapshot_path=rel_snap,
            snapshot_filename=snap_name,
            outcomes=outcomes,
        )
