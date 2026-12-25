"""SQLite database layer for ROADGUARD AI (PostgreSQL/PostGIS-ready schema).

Uses WAL mode for reliable concurrent reads/writes during live monitoring.
"""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator

from backend.config import DB_PATH


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def get_connection(db_path: Path | None = None) -> sqlite3.Connection:
    target = db_path or DB_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(target), check_same_thread=False, timeout=30.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    conn.execute("PRAGMA busy_timeout=10000;")
    return conn


@contextmanager
def db_session(db_path: Path | None = None) -> Iterator[sqlite3.Connection]:
    conn = get_connection(db_path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,
    email TEXT NOT NULL UNIQUE,
    full_name TEXT NOT NULL DEFAULT '',
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'operator' CHECK (role IN ('admin', 'operator', 'analyst', 'viewer')),
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS auth_tokens (
    token_hash TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL,
    expires_at TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS monitoring_sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_code TEXT NOT NULL UNIQUE,
    user_id INTEGER,
    name TEXT NOT NULL,
    mode TEXT NOT NULL DEFAULT 'standard' CHECK (mode IN ('standard', 'mountain', 'remote')),
    vehicle_profile TEXT NOT NULL DEFAULT 'suv',
    detection_source TEXT NOT NULL DEFAULT 'webcam',
    region_label TEXT DEFAULT '',
    started_at TEXT NOT NULL,
    ended_at TEXT,
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'paused', 'completed')),
    distance_m REAL NOT NULL DEFAULT 0.0,
    total_detections INTEGER NOT NULL DEFAULT 0,
    unique_hazards INTEGER NOT NULL DEFAULT 0,
    pothole_count INTEGER NOT NULL DEFAULT 0,
    critical_count INTEGER NOT NULL DEFAULT 0,
    avg_risk_score REAL,
    notes TEXT DEFAULT '',
    offline_client_id TEXT UNIQUE,
    created_at TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS hazards (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    hazard_code TEXT NOT NULL UNIQUE,
    session_id INTEGER,
    user_id INTEGER,
    class_id INTEGER NOT NULL,
    class_name TEXT NOT NULL,
    display_name TEXT NOT NULL,
    severity TEXT NOT NULL CHECK (severity IN ('Low', 'Moderate', 'High', 'Critical')),
    confidence REAL NOT NULL,
    bbox_json TEXT NOT NULL,
    image_width INTEGER,
    image_height INTEGER,
    est_width_cm REAL,
    est_length_cm REAL,
    est_area_cm2 REAL,
    measurement_method TEXT NOT NULL DEFAULT 'pixel_only_uncalibrated',
    measurement_confidence REAL NOT NULL DEFAULT 0.0,
    is_calibrated INTEGER NOT NULL DEFAULT 0,
    latitude REAL,
    longitude REAL,
    gps_accuracy_m REAL,
    location_status TEXT NOT NULL DEFAULT 'unavailable' CHECK (location_status IN ('available', 'unavailable', 'exif')),
    road_name TEXT DEFAULT '',
    nearest_location TEXT DEFAULT '',
    speed_kmh REAL,
    detection_source TEXT NOT NULL DEFAULT 'image_upload',
    captured_at TEXT NOT NULL,
    original_image_path TEXT,
    annotated_image_path TEXT,
    video_clip_path TEXT,
    track_id INTEGER,
    is_duplicate INTEGER NOT NULL DEFAULT 0,
    duplicate_of_id INTEGER,
    vehicle_damage_risk_json TEXT,
    terrain_tags_json TEXT,
    visibility_score REAL,
    notes TEXT DEFAULT '',
    verified INTEGER NOT NULL DEFAULT 0,
    offline_client_id TEXT UNIQUE,
    synced_at TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY (session_id) REFERENCES monitoring_sessions(id) ON DELETE SET NULL,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL,
    FOREIGN KEY (duplicate_of_id) REFERENCES hazards(id) ON DELETE SET NULL
);

CREATE INDEX IF NOT EXISTS idx_hazards_session ON hazards(session_id);
CREATE INDEX IF NOT EXISTS idx_hazards_severity ON hazards(severity);
CREATE INDEX IF NOT EXISTS idx_hazards_class ON hazards(class_name);
CREATE INDEX IF NOT EXISTS idx_hazards_latlon ON hazards(latitude, longitude);
CREATE INDEX IF NOT EXISTS idx_hazards_captured_at ON hazards(captured_at);
CREATE INDEX IF NOT EXISTS idx_hazards_duplicate ON hazards(is_duplicate);

CREATE TABLE IF NOT EXISTS route_points (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id INTEGER NOT NULL,
    latitude REAL NOT NULL,
    longitude REAL NOT NULL,
    accuracy_m REAL,
    speed_kmh REAL,
    heading REAL,
    recorded_at TEXT NOT NULL,
    FOREIGN KEY (session_id) REFERENCES monitoring_sessions(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_route_points_session ON route_points(session_id, recorded_at);

CREATE TABLE IF NOT EXISTS camera_calibrations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    camera_height_cm REAL NOT NULL DEFAULT 120.0,
    tilt_deg REAL NOT NULL DEFAULT 15.0,
    fov_h_deg REAL NOT NULL DEFAULT 70.0,
    fov_v_deg REAL NOT NULL DEFAULT 43.0,
    ref_object_width_cm REAL,
    ref_pixel_width REAL,
    img_width INTEGER NOT NULL DEFAULT 1280,
    img_height INTEGER NOT NULL DEFAULT 720,
    is_active INTEGER NOT NULL DEFAULT 0,
    notes TEXT DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS vehicle_inspections (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    hazard_id INTEGER,
    user_id INTEGER,
    vehicle_category TEXT NOT NULL,
    speed_kmh REAL,
    actual_damage INTEGER NOT NULL DEFAULT 0,
    affected_components_json TEXT DEFAULT '[]',
    repair_cost_inr REAL,
    notes TEXT DEFAULT '',
    created_at TEXT NOT NULL,
    FOREIGN KEY (hazard_id) REFERENCES hazards(id) ON DELETE SET NULL,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS audit_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    action TEXT NOT NULL,
    details TEXT DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS error_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    level TEXT NOT NULL DEFAULT 'ERROR',
    component TEXT NOT NULL,
    message TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""


def init_db(db_path: Path | None = None) -> None:
    """Create tables and bootstrap default admin account if none exists."""
    from backend.config import (
        BOOTSTRAP_ADMIN_EMAIL,
        BOOTSTRAP_ADMIN_PASSWORD,
        BOOTSTRAP_ADMIN_USER,
    )
    from backend.security import hash_password

    with db_session(db_path) as conn:
        conn.executescript(SCHEMA_SQL)

        existing = conn.execute("SELECT id FROM users LIMIT 1").fetchone()
        if not existing:
            conn.execute(
                """INSERT INTO users (username, email, full_name, password_hash, role, is_active, created_at)
                   VALUES (?, ?, ?, ?, 'admin', 1, ?)""",
                (
                    BOOTSTRAP_ADMIN_USER,
                    BOOTSTRAP_ADMIN_EMAIL,
                    "ROADGUARD Administrator",
                    hash_password(BOOTSTRAP_ADMIN_PASSWORD),
                    utc_now_iso(),
                ),
            )


def log_audit(user_id: int | None, action: str, details: str = "") -> None:
    try:
        with db_session() as conn:
            conn.execute(
                "INSERT INTO audit_logs (user_id, action, details, created_at) VALUES (?, ?, ?, ?)",
                (user_id, action, details[:2000], utc_now_iso()),
            )
    except Exception:
        pass


def log_error(component: str, message: str, level: str = "ERROR") -> None:
    try:
        with db_session() as conn:
            conn.execute(
                "INSERT INTO error_logs (level, component, message, created_at) VALUES (?, ?, ?, ?)",
                (level, component, message[:4000], utc_now_iso()),
            )
    except Exception:
        pass


def next_hazard_code(conn: sqlite3.Connection) -> str:
    year = datetime.now(timezone.utc).year
    row = conn.execute("SELECT COALESCE(MAX(id), 0) + 1 AS next_id FROM hazards").fetchone()
    return f"RG-{year}-{int(row['next_id']):05d}"


def next_session_code(conn: sqlite3.Connection) -> str:
    year = datetime.now(timezone.utc).year
    row = conn.execute("SELECT COALESCE(MAX(id), 0) + 1 AS next_id FROM monitoring_sessions").fetchone()
    return f"SES-{year}-{int(row['next_id']):04d}"


def recalc_session_stats(conn: sqlite3.Connection, session_id: int) -> None:
    rows = conn.execute(
        """SELECT class_name, severity, is_duplicate, vehicle_damage_risk_json
           FROM hazards WHERE session_id = ?""",
        (session_id,),
    ).fetchall()
    total = len(rows)
    unique_rows = [r for r in rows if not r["is_duplicate"]]
    unique_count = len(unique_rows)
    potholes = sum(1 for r in unique_rows if r["class_name"] == "pothole")
    critical = sum(1 for r in unique_rows if r["severity"] == "Critical")
    scores = []
    for r in unique_rows:
        if r["vehicle_damage_risk_json"]:
            try:
                parsed = json.loads(r["vehicle_damage_risk_json"])
                if isinstance(parsed.get("risk_score"), (int, float)):
                    scores.append(float(parsed["risk_score"]))
            except Exception:
                pass
    avg_risk = round(sum(scores) / len(scores), 1) if scores else None
    conn.execute(
        """UPDATE monitoring_sessions
           SET total_detections = ?, unique_hazards = ?, pothole_count = ?,
               critical_count = ?, avg_risk_score = ?
           WHERE id = ?""",
        (total, unique_count, potholes, critical, avg_risk, session_id),
    )


def backup_database(dest_dir: Path | None = None) -> Path:
    """Create a consistent hot backup of the SQLite database."""
    target_dir = dest_dir or (DB_PATH.parent / "backups")
    target_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    backup_path = target_dir / f"roadguard_backup_{stamp}.db"
    src = get_connection()
    dst = sqlite3.connect(str(backup_path))
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()
    return backup_path
