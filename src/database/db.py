"""SQLite persistence layer for historical incidents, telemetry series, and alert delivery logs."""

from __future__ import annotations

import sqlite3
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from src.config import DatabaseConfig, get_project_root


class CrowdDatabase:
    """Thread-safe SQLite storage using WAL mode for concurrent ingestion and API reads."""

    def __init__(self, config: DatabaseConfig) -> None:
        self.config = config
        db_path = Path(config.path)
        if not db_path.is_absolute():
            db_path = get_project_root() / db_path
        db_path.parent.mkdir(parents=True, exist_ok=True)
        self.db_path = db_path

        self._lock = threading.Lock()
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        with self._lock:
            cur = self._conn.cursor()
            cur.execute("PRAGMA journal_mode=WAL;")
            cur.execute("PRAGMA synchronous=NORMAL;")

            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS incidents (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    camera_id TEXT NOT NULL,
                    camera_name TEXT NOT NULL,
                    timestamp REAL NOT NULL,
                    risk_score REAL NOT NULL,
                    risk_level TEXT NOT NULL,
                    person_count INTEGER NOT NULL,
                    max_density_ppm2 REAL NOT NULL,
                    angular_entropy REAL NOT NULL,
                    velocity_spike REAL NOT NULL,
                    compression_score REAL NOT NULL,
                    predicted_ttc_min REAL,
                    dominant_zone TEXT,
                    advisory_message TEXT,
                    snapshot_path TEXT,
                    snapshot_filename TEXT,
                    alert_channels TEXT,
                    alert_status TEXT,
                    acknowledged INTEGER NOT NULL DEFAULT 0,
                    acknowledged_by TEXT,
                    acknowledged_at REAL
                );
                """
            )
            cur.execute(
                "CREATE INDEX IF NOT EXISTS idx_incidents_ts ON incidents (timestamp DESC);"
            )
            cur.execute(
                "CREATE INDEX IF NOT EXISTS idx_incidents_cam ON incidents (camera_id, timestamp DESC);"
            )

            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS telemetry_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    camera_id TEXT NOT NULL,
                    timestamp REAL NOT NULL,
                    risk_score REAL NOT NULL,
                    person_count INTEGER NOT NULL,
                    density_ppm2 REAL NOT NULL,
                    mean_speed_mps REAL NOT NULL,
                    angular_entropy REAL NOT NULL,
                    compression_score REAL NOT NULL,
                    fps REAL NOT NULL
                );
                """
            )
            cur.execute(
                "CREATE INDEX IF NOT EXISTS idx_telemetry_cam_ts ON telemetry_history (camera_id, timestamp DESC);"
            )

            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS alert_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    incident_id INTEGER,
                    camera_id TEXT NOT NULL,
                    channel TEXT NOT NULL,
                    recipient TEXT NOT NULL,
                    status TEXT NOT NULL,
                    error_message TEXT,
                    sent_at REAL NOT NULL,
                    FOREIGN KEY (incident_id) REFERENCES incidents (id)
                );
                """
            )
            self._conn.commit()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def log_incident(
        self,
        *,
        camera_id: str,
        camera_name: str,
        timestamp: float,
        risk_score: float,
        risk_level: str,
        person_count: int,
        max_density_ppm2: float,
        angular_entropy: float,
        velocity_spike: float,
        compression_score: float,
        predicted_ttc_min: Optional[float],
        dominant_zone: Optional[str],
        advisory_message: str,
        snapshot_path: Optional[str],
        snapshot_filename: Optional[str],
        alert_channels: str,
        alert_status: str,
    ) -> int:
        with self._lock:
            cur = self._conn.cursor()
            cur.execute(
                """
                INSERT INTO incidents (
                    camera_id, camera_name, timestamp, risk_score, risk_level,
                    person_count, max_density_ppm2, angular_entropy, velocity_spike,
                    compression_score, predicted_ttc_min, dominant_zone, advisory_message,
                    snapshot_path, snapshot_filename, alert_channels, alert_status
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    camera_id,
                    camera_name,
                    timestamp,
                    risk_score,
                    risk_level,
                    person_count,
                    max_density_ppm2,
                    angular_entropy,
                    velocity_spike,
                    compression_score,
                    predicted_ttc_min,
                    dominant_zone,
                    advisory_message,
                    snapshot_path,
                    snapshot_filename,
                    alert_channels,
                    alert_status,
                ),
            )
            self._conn.commit()
            row_id = cur.lastrowid
            if row_id is None:
                raise RuntimeError("SQLite insert did not return a row ID")
            return row_id

    def log_alert_dispatch(
        self,
        *,
        incident_id: Optional[int],
        camera_id: str,
        channel: str,
        recipient: str,
        status: str,
        error_message: Optional[str] = None,
    ) -> int:
        with self._lock:
            cur = self._conn.cursor()
            cur.execute(
                """
                INSERT INTO alert_logs (incident_id, camera_id, channel, recipient, status, error_message, sent_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (incident_id, camera_id, channel, recipient, status, error_message, time.time()),
            )
            self._conn.commit()
            row_id = cur.lastrowid
            if row_id is None:
                raise RuntimeError("SQLite insert did not return a row ID")
            return row_id

    def log_telemetry(
        self,
        *,
        camera_id: str,
        timestamp: float,
        risk_score: float,
        person_count: int,
        density_ppm2: float,
        mean_speed_mps: float,
        angular_entropy: float,
        compression_score: float,
        fps: float,
    ) -> None:
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO telemetry_history (
                    camera_id, timestamp, risk_score, person_count,
                    density_ppm2, mean_speed_mps, angular_entropy, compression_score, fps
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    camera_id,
                    timestamp,
                    risk_score,
                    person_count,
                    density_ppm2,
                    mean_speed_mps,
                    angular_entropy,
                    compression_score,
                    fps,
                ),
            )
            self._conn.commit()

    def get_incidents(
        self,
        *,
        camera_id: Optional[str] = None,
        risk_level: Optional[str] = None,
        acknowledged: Optional[bool] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> List[Dict[str, Any]]:
        clauses: List[str] = []
        params: List[Any] = []
        if camera_id:
            clauses.append("camera_id = ?")
            params.append(camera_id)
        if risk_level:
            clauses.append("risk_level = ?")
            params.append(risk_level)
        if acknowledged is not None:
            clauses.append("acknowledged = ?")
            params.append(1 if acknowledged else 0)

        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = f"SELECT * FROM incidents {where} ORDER BY timestamp DESC LIMIT ? OFFSET ?"
        params.extend([limit, offset])

        with self._lock:
            rows = self._conn.execute(sql, params).fetchall()
            return [dict(r) for r in rows]

    def get_incident_by_id(self, incident_id: int) -> Optional[Dict[str, Any]]:
        with self._lock:
            row = self._conn.execute("SELECT * FROM incidents WHERE id = ?", (incident_id,)).fetchone()
            return dict(row) if row else None

    def acknowledge_incident(self, incident_id: int, operator: str = "SOC Operator") -> bool:
        with self._lock:
            cur = self._conn.execute(
                """
                UPDATE incidents
                SET acknowledged = 1, acknowledged_by = ?, acknowledged_at = ?
                WHERE id = ?
                """,
                (operator, time.time(), incident_id),
            )
            self._conn.commit()
            return cur.rowcount > 0

    def get_telemetry_series(
        self,
        camera_id: str,
        minutes: int = 15,
        limit: int = 360,
    ) -> List[Dict[str, Any]]:
        cutoff = time.time() - minutes * 60.0
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT camera_id, timestamp, risk_score, person_count,
                       density_ppm2, mean_speed_mps, angular_entropy, compression_score, fps
                FROM telemetry_history
                WHERE camera_id = ? AND timestamp >= ?
                ORDER BY timestamp DESC
                LIMIT ?
                """,
                (camera_id, cutoff, limit),
            ).fetchall()
            items = [dict(r) for r in rows]
            items.reverse()
            return items

    def get_alert_logs(self, limit: int = 40) -> List[Dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM alert_logs ORDER BY sent_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
            return [dict(r) for r in rows]

    def get_summary_stats(self) -> Dict[str, Any]:
        since_24h = time.time() - 86400.0
        with self._lock:
            row = self._conn.execute(
                """
                SELECT
                    COUNT(*) AS total_incidents,
                    SUM(CASE WHEN acknowledged = 0 THEN 1 ELSE 0 END) AS unacknowledged_count,
                    SUM(CASE WHEN risk_level = 'CRITICAL' THEN 1 ELSE 0 END) AS critical_count,
                    MAX(risk_score) AS peak_risk_24h
                FROM incidents
                WHERE timestamp >= ?
                """,
                (since_24h,),
            ).fetchone()
            return {
                "total_incidents_24h": int(row["total_incidents"] or 0),
                "unacknowledged_incidents": int(row["unacknowledged_count"] or 0),
                "critical_incidents_24h": int(row["critical_count"] or 0),
                "peak_risk_24h": round(float(row["peak_risk_24h"] or 0.0), 1),
            }

    def cleanup_old_records(self) -> int:
        cutoff = time.time() - self.config.retention_days * 86400.0
        with self._lock:
            cur = self._conn.execute("DELETE FROM telemetry_history WHERE timestamp < ?", (cutoff,))
            self._conn.commit()
            return cur.rowcount
