"""Overview KPIs, Vehicle Damage Risk Analyzer, Camera Calibration, and Model Info endpoints."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from backend.api.helpers import serialize_hazard, serialize_session
from backend.database import db_session, utc_now_iso
from backend.detector import detector
from backend.risk_engine import estimate_vehicle_damage_risk, get_vehicle_profiles

router = APIRouter(prefix="/api/v1", tags=["Analytics"])


class VehicleRiskRequest(BaseModel):
    severity: str = Field("Moderate", pattern="^(Low|Moderate|High|Critical)$")
    class_name: str = "pothole"
    vehicle_category: str = "suv"
    speed_kmh: float | None = Field(None, ge=0, le=250)
    est_width_cm: float | None = Field(None, ge=0, le=1000)
    est_length_cm: float | None = Field(None, ge=0, le=1000)
    est_depth_cm: float | None = Field(None, ge=0, le=200)


class CalibrationBody(BaseModel):
    name: str = Field("Default Camera Calibration", max_length=120)
    camera_height_cm: float = Field(120.0, ge=20, le=500)
    tilt_deg: float = Field(15.0, ge=2, le=85)
    fov_h_deg: float = Field(70.0, ge=15, le=160)
    fov_v_deg: float = Field(43.0, ge=10, le=130)
    ref_object_width_cm: float | None = Field(None, ge=1, le=500)
    ref_pixel_width: float | None = Field(None, ge=1, le=8000)
    img_width: int = Field(1280, ge=160, le=8000)
    img_height: int = Field(720, ge=120, le=8000)
    is_active: bool = True
    notes: str = ""


@router.get("/overview")
def get_overview():
    with db_session() as conn:
        totals = conn.execute(
            """SELECT
                COUNT(*) AS total_hazards,
                SUM(CASE WHEN class_name = 'pothole' THEN 1 ELSE 0 END) AS total_potholes,
                SUM(CASE WHEN severity = 'Critical' THEN 1 ELSE 0 END) AS critical_hazards,
                SUM(CASE WHEN severity = 'High' THEN 1 ELSE 0 END) AS high_hazards,
                SUM(CASE WHEN latitude IS NOT NULL AND longitude IS NOT NULL THEN 1 ELSE 0 END) AS geotagged_hazards
               FROM hazards WHERE is_duplicate = 0"""
        ).fetchone()
        session_stats = conn.execute(
            """SELECT
                COUNT(*) AS total_sessions,
                COALESCE(SUM(distance_m), 0) AS total_distance_m,
                SUM(CASE WHEN mode IN ('mountain', 'remote') THEN 1 ELSE 0 END) AS terrain_sessions,
                SUM(CASE WHEN critical_count > 0 THEN 1 ELSE 0 END) AS high_risk_routes
               FROM monitoring_sessions"""
        ).fetchone()
        by_class = conn.execute(
            """SELECT class_name, display_name, COUNT(*) AS count
               FROM hazards WHERE is_duplicate = 0
               GROUP BY class_name, display_name
               ORDER BY count DESC"""
        ).fetchall()
        by_severity = conn.execute(
            """SELECT severity, COUNT(*) AS count
               FROM hazards WHERE is_duplicate = 0
               GROUP BY severity"""
        ).fetchall()
        recent_hazards = conn.execute(
            "SELECT * FROM hazards WHERE is_duplicate = 0 ORDER BY id DESC LIMIT 8"
        ).fetchall()
        recent_sessions = conn.execute(
            "SELECT * FROM monitoring_sessions ORDER BY id DESC LIMIT 5"
        ).fetchall()
        inspections_count = conn.execute("SELECT COUNT(*) AS c FROM vehicle_inspections").fetchone()["c"]

    sev_map = {"Low": 0, "Moderate": 0, "High": 0, "Critical": 0}
    for r in by_severity:
        sev_map[r["severity"]] = r["count"]

    return {
        "kpis": {
            "total_potholes": int(totals["total_potholes"] or 0),
            "total_hazards": int(totals["total_hazards"] or 0),
            "critical_hazards": int(totals["critical_hazards"] or 0),
            "high_hazards": int(totals["high_hazards"] or 0),
            "geotagged_hazards": int(totals["geotagged_hazards"] or 0),
            "total_sessions": int(session_stats["total_sessions"] or 0),
            "high_risk_routes": int(session_stats["high_risk_routes"] or 0),
            "terrain_sessions": int(session_stats["terrain_sessions"] or 0),
            "total_distance_km": round(float(session_stats["total_distance_m"] or 0) / 1000.0, 2),
            "vehicle_inspections": int(inspections_count or 0),
        },
        "by_class": [dict(r) for r in by_class],
        "by_severity": [{"severity": k, "count": v} for k, v in sev_map.items()],
        "recent_hazards": [serialize_hazard(r) for r in recent_hazards],
        "recent_sessions": [serialize_session(r) for r in recent_sessions],
        "model": {
            "status": detector.status,
            "status_message": detector.status_message,
            "backend": detector.backend,
            "device": detector.device,
            "model_file": detector.model_path.name if detector.model_path else None,
        },
    }


@router.get("/vehicle-profiles")
def list_vehicle_profiles():
    return {"profiles": get_vehicle_profiles()}


@router.post("/vehicle-risk")
def compute_vehicle_risk(body: VehicleRiskRequest):
    return estimate_vehicle_damage_risk(
        severity=body.severity,
        class_name=body.class_name,
        vehicle_category=body.vehicle_category,
        speed_kmh=body.speed_kmh,
        est_width_cm=body.est_width_cm,
        est_length_cm=body.est_length_cm,
        est_depth_cm=body.est_depth_cm,
    )


@router.get("/calibration")
def get_calibrations():
    with db_session() as conn:
        rows = conn.execute("SELECT * FROM camera_calibrations ORDER BY is_active DESC, id DESC").fetchall()
    return {
        "calibrations": [dict(r) for r in rows],
        "active": dict(rows[0]) if rows and rows[0]["is_active"] else None,
    }


@router.post("/calibration", status_code=201)
def save_calibration(body: CalibrationBody):
    with db_session() as conn:
        if body.is_active:
            conn.execute("UPDATE camera_calibrations SET is_active = 0")
        cur = conn.execute(
            """INSERT INTO camera_calibrations (
                name, camera_height_cm, tilt_deg, fov_h_deg, fov_v_deg,
                ref_object_width_cm, ref_pixel_width, img_width, img_height,
                is_active, notes, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                body.name.strip(),
                body.camera_height_cm,
                body.tilt_deg,
                body.fov_h_deg,
                body.fov_v_deg,
                body.ref_object_width_cm,
                body.ref_pixel_width,
                body.img_width,
                body.img_height,
                1 if body.is_active else 0,
                body.notes.strip(),
                utc_now_iso(),
            ),
        )
        row = conn.execute("SELECT * FROM camera_calibrations WHERE id = ?", (cur.lastrowid,)).fetchone()
    return {"calibration": dict(row)}


@router.delete("/calibration/{cal_id}")
def delete_calibration(cal_id: int):
    with db_session() as conn:
        cur = conn.execute("DELETE FROM camera_calibrations WHERE id = ?", (cal_id,))
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Calibration profile not found.")
    return {"ok": True}


@router.get("/model/info")
def get_model_info():
    return detector.info()
