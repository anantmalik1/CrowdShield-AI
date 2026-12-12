"""Executive PDF Safety & Incident Audit Report generator using fpdf2."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

from fpdf import FPDF

from src.config import get_project_root


def _latin1(text: Any) -> str:
    s = str(text if text is not None else "")
    s = (
        s.replace("\u2022", "|")
        .replace("\u2014", "-")
        .replace("\u2013", "-")
        .replace("\u00b2", "2")
        .replace("\u2192", "->")
    )
    return s.encode("latin-1", "replace").decode("latin-1")


class _AuditPDF(FPDF):
    def header(self) -> None:
        self.set_fill_color(10, 18, 36)
        self.rect(0, 0, 210, 22, style="F")
        self.set_text_color(34, 211, 238)
        self.set_font("Helvetica", "B", 13)
        self.set_xy(10, 5)
        self.cell(0, 6, "CROWDSHIELD AI  |  SAFETY & INCIDENT SHIFT AUDIT REPORT")
        self.set_text_color(203, 213, 225)
        self.set_font("Helvetica", "", 8.5)
        self.set_xy(10, 12.5)
        stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
        self.cell(0, 5, f"Generated: {stamp}  |  Predictive Crowd Dynamics & Emergency Command")
        self.set_y(26)

    def footer(self) -> None:
        self.set_y(-12)
        self.set_font("Helvetica", "I", 8)
        self.set_text_color(100, 116, 139)
        self.cell(0, 8, f"CrowdShield AI Automated Audit  |  Page {self.page_no()}", align="C")


def generate_audit_pdf_bytes(
    *,
    system_name: str,
    system_version: str,
    uptime_sec: float,
    stats: Dict[str, Any],
    cameras_telemetry: List[Dict[str, Any]],
    incidents: List[Dict[str, Any]],
) -> bytes:
    pdf = _AuditPDF(orientation="P", unit="mm", format="A4")
    pdf.set_auto_page_break(auto=True, margin=16)
    pdf.add_page()

    # 1. Session Summary Box
    pdf.set_text_color(15, 23, 42)
    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(0, 7, "1. SHIFT & TELEMETRY EXECUTIVE SUMMARY", new_x="LMARGIN", new_y="NEXT")

    peak_density = max([float(t.get("max_density_ppm2", 0.0) or 0.0) for t in cameras_telemetry] + [0.0])
    peak_risk_live = max([float(t.get("risk_score", 0.0) or 0.0) for t in cameras_telemetry] + [0.0])
    total_pax_live = sum(int(t.get("person_count", 0) or 0) for t in cameras_telemetry)

    summary_rows = [
        ("System / Version", f"{system_name} v{system_version}"),
        ("Pipeline Uptime", f"{uptime_sec:.1f} sec ({len(cameras_telemetry)} active camera slots)"),
        ("Live Crowd / Peak Density", f"{total_pax_live} pax across slots | Peak Zone Density: {peak_density:.2f} p/m2"),
        ("Peak Risk (Live / 24h)", f"{peak_risk_live:.1f}% live | {float(stats.get('peak_risk_24h', 0.0)):.1f}% (24h)"),
        (
            "Incidents (24h)",
            f"Total: {stats.get('total_incidents_24h', 0)} | Critical: {stats.get('critical_incidents_24h', 0)} | Unacknowledged: {stats.get('unacknowledged_incidents', 0)}",
        ),
    ]
    pdf.set_font("Helvetica", "", 9.5)
    for k, v in summary_rows:
        pdf.set_fill_color(241, 245, 249)
        pdf.set_font("Helvetica", "B", 9)
        pdf.cell(55, 6.5, _latin1(k), border=1, fill=True)
        pdf.set_font("Helvetica", "", 9)
        pdf.cell(135, 6.5, _latin1(v), border=1, new_x="LMARGIN", new_y="NEXT")

    pdf.ln(5)

    # 2. Camera & Zone-Wise Breakdown Table
    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(0, 7, "2. CAMERA & ZONE-WISE DENSITY BREAKDOWN", new_x="LMARGIN", new_y="NEXT")

    col_w = [38, 48, 20, 24, 20, 40]
    headers = ["Camera", "Zone Name", "Pax", "Density", "LOS", "Status / Risk"]
    pdf.set_fill_color(15, 23, 42)
    pdf.set_text_color(255, 255, 255)
    pdf.set_font("Helvetica", "B", 8.5)
    for w, h in zip(col_w, headers):
        pdf.cell(w, 6.5, h, border=1, fill=True)
    pdf.ln()

    pdf.set_text_color(15, 23, 42)
    pdf.set_font("Helvetica", "", 8.5)
    has_zone_rows = False
    for cam in cameras_telemetry:
        cam_label = str(cam.get("camera_name") or cam.get("camera_id") or "Camera")[:22]
        risk_str = f"{float(cam.get('risk_score', 0.0)):.1f}% {cam.get('risk_level', 'LOW')}"
        zones = cam.get("zones") or []
        if not zones:
            has_zone_rows = True
            vals = [
                cam_label,
                "Primary Concourse",
                str(cam.get("person_count", 0)),
                f"{float(cam.get('max_density_ppm2', 0.0)):.2f} p/m2",
                "-",
                risk_str,
            ]
            for w, val in zip(col_w, vals):
                pdf.cell(w, 6, _latin1(val), border=1)
            pdf.ln()
            continue

        for z in zones:
            has_zone_rows = True
            vals = [
                cam_label,
                str(z.get("name", "Zone"))[:26],
                f"{z.get('person_count', 0)}/{z.get('capacity', 0)}",
                f"{float(z.get('density_ppm2', 0.0)):.2f} p/m2",
                f"LOS-{z.get('los_grade', 'A')}",
                f"{z.get('status', 'NORMAL')} ({risk_str})",
            ]
            for w, val in zip(col_w, vals):
                pdf.cell(w, 6, _latin1(val), border=1)
            pdf.ln()

    if not has_zone_rows:
        pdf.cell(190, 6.5, "No active camera telemetry recorded.", border=1, new_x="LMARGIN", new_y="NEXT")

    pdf.ln(5)

    # 3. Logged Critical & High Incidents with Snapshot Thumbnails
    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(0, 7, f"3. LOGGED INCIDENTS & FORENSIC SNAPSHOTS ({len(incidents)} RECORDS)", new_x="LMARGIN", new_y="NEXT")

    if not incidents:
        pdf.set_font("Helvetica", "I", 9.5)
        pdf.cell(0, 7, "No high-risk or critical incidents logged in the current audit window.", new_x="LMARGIN", new_y="NEXT")
    else:
        root = get_project_root()
        for inc in incidents[:15]:
            if pdf.get_y() > 235:
                pdf.add_page()
            ts_val = float(inc.get("timestamp", 0.0) or 0.0)
            ts_str = datetime.fromtimestamp(ts_val, tz=timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC") if ts_val else "--"
            ack_str = f"ACK by {inc.get('acknowledged_by')}" if inc.get("acknowledged") else "PENDING REVIEW"

            pdf.set_fill_color(248, 250, 252)
            pdf.set_font("Helvetica", "B", 9.5)
            title = (
                f"#{inc.get('id', '?')} | {inc.get('risk_level', 'HIGH')} ({float(inc.get('risk_score', 0.0)):.1f}%) | "
                f"{inc.get('camera_name', inc.get('camera_id', ''))} - {inc.get('dominant_zone') or 'Concourse'}"
            )
            pdf.cell(0, 6.5, _latin1(title), border=1, fill=True, new_x="LMARGIN", new_y="NEXT")

            pdf.set_font("Helvetica", "", 8.5)
            meta = (
                f"Time: {ts_str} | Pax: {inc.get('person_count', 0)} | "
                f"Density: {float(inc.get('max_density_ppm2', 0.0)):.2f} p/m2 | Status: {ack_str} | Dispatch: {inc.get('alert_status', 'LOCAL')}"
            )
            pdf.cell(0, 5.5, _latin1(meta), border="LR", new_x="LMARGIN", new_y="NEXT")

            advisory = str(inc.get("advisory_message") or "No tactical advisory recorded.")
            pdf.multi_cell(0, 5, _latin1(f"Tactical Action: {advisory}"), border="LRB")

            snap_rel = inc.get("snapshot_path")
            snap_name = inc.get("snapshot_filename")
            snap_file = None
            if snap_rel:
                p = Path(str(snap_rel))
                if not p.is_absolute():
                    p = root / p
                if p.exists():
                    snap_file = p
            if snap_file is None and snap_name:
                p2 = root / "data" / "snapshots" / Path(str(snap_name)).name
                if p2.exists():
                    snap_file = p2

            if snap_file is not None:
                try:
                    if pdf.get_y() > 225:
                        pdf.add_page()
                    pdf.image(str(snap_file), x=14, y=pdf.get_y() + 1.5, w=88)
                    pdf.ln(52)
                except Exception:
                    pdf.ln(2)
            else:
                pdf.ln(2)

    raw_out = pdf.output()
    return bytes(raw_out)
