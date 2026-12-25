"""Shared serialization and persistence helpers for API routes."""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from backend.database import next_hazard_code, recalc_session_stats, utc_now_iso
from backend.evidence import draw_detections, save_evidence_pair
from backend.measurement import classify_severity, estimate_dimensions
from backend.risk_engine import estimate_vehicle_damage_risk
from backend.tracker import find_gps_duplicate


def get_active_calibration(conn: sqlite3.Connection) -> dict[str, Any] | None:
    row = conn.execute(
        "SELECT * FROM camera_calibrations WHERE is_active = 1 ORDER BY id DESC LIMIT 1"
    ).fetchone()
    return dict(row) if row else None


def serialize_hazard(row: sqlite3.Row | dict[str, Any]) -> dict[str, Any]:
    d = dict(row)
    d["bbox"] = json.loads(d["bbox_json"]) if d.get("bbox_json") else []
    d["is_calibrated"] = bool(d.get("is_calibrated"))
    d["is_duplicate"] = bool(d.get("is_duplicate"))
    d["verified"] = bool(d.get("verified"))
    d["vehicle_damage_risk"] = (
        json.loads(d["vehicle_damage_risk_json"]) if d.get("vehicle_damage_risk_json") else None
    )
    d["terrain_tags"] = json.loads(d["terrain_tags_json"]) if d.get("terrain_tags_json") else []
    d["original_image_url"] = f"/api/v1/hazards/{d['id']}/evidence/original" if d.get("original_image_path") else None
    d["annotated_image_url"] = f"/api/v1/hazards/{d['id']}/evidence/annotated" if d.get("annotated_image_path") else None
    return d


def serialize_session(row: sqlite3.Row | dict[str, Any]) -> dict[str, Any]:
    d = dict(row)
    d["distance_km"] = round(float(d.get("distance_m") or 0) / 1000.0, 3)
    return d


def persist_detection_record(
    conn: sqlite3.Connection,
    *,
    frame_bgr,
    det: dict[str, Any],
    img_width: int,
    img_height: int,
    calibration: dict[str, Any] | None,
    session_id: int | None = None,
    user_id: int | None = None,
    vehicle_profile: str = "suv",
    latitude: float | None = None,
    longitude: float | None = None,
    gps_accuracy_m: float | None = None,
    speed_kmh: float | None = None,
    road_name: str = "",
    nearest_location: str = "",
    detection_source: str = "image_upload",
    captured_at: str | None = None,
    visibility_score: float | None = None,
    terrain_tags: list[str] | None = None,
    offline_client_id: str | None = None,
    check_gps_dup: bool = True,
    notes: str = "",
) -> dict[str, Any]:
    """Save a real detected hazard, annotated evidence image, dimensions, and risk score."""
    dims = estimate_dimensions(det["bbox"], img_width, img_height, calibration)
    severity = classify_severity(
        det["class_name"],
        float(det["confidence"]),
        dims["frame_area_pct"],
        est_width_cm=dims["est_width_cm"],
        est_length_cm=dims["est_length_cm"],
    )
    risk = estimate_vehicle_damage_risk(
        severity=severity,
        class_name=det["class_name"],
        vehicle_category=vehicle_profile,
        speed_kmh=speed_kmh,
        est_width_cm=dims["est_width_cm"],
        est_length_cm=dims["est_length_cm"],
    )

    dup_of = None
    is_dup = 0
    if check_gps_dup and latitude is not None and longitude is not None:
        dup_of = find_gps_duplicate(
            conn,
            class_name=det["class_name"],
            latitude=latitude,
            longitude=longitude,
            session_id=session_id,
        )
        if dup_of is not None:
            is_dup = 1

    hazard_code = next_hazard_code(conn)
    loc_status = "unavailable"
    if latitude is not None and longitude is not None:
        loc_status = "exif" if detection_source == "image_upload" else "available"

    orig_rel, ann_rel = (None, None)
    if frame_bgr is not None:
        det_with_sev = {**det, "severity": severity, "hazard_code": hazard_code}
        annotated = draw_detections(frame_bgr, [det_with_sev], [hazard_code])
        orig_rel, ann_rel = save_evidence_pair(frame_bgr, annotated, hazard_code, session_id=session_id)

    ts = captured_at or utc_now_iso()
    now = utc_now_iso()
    cur = conn.execute(
        """INSERT INTO hazards (
            hazard_code, session_id, user_id, class_id, class_name, display_name,
            severity, confidence, bbox_json, image_width, image_height,
            est_width_cm, est_length_cm, est_area_cm2, measurement_method,
            measurement_confidence, is_calibrated, latitude, longitude,
            gps_accuracy_m, location_status, road_name, nearest_location,
            speed_kmh, detection_source, captured_at, original_image_path,
            annotated_image_path, track_id, is_duplicate, duplicate_of_id,
            vehicle_damage_risk_json, terrain_tags_json, visibility_score,
            notes, offline_client_id, synced_at, created_at
        ) VALUES (
            ?, ?, ?, ?, ?, ?,
            ?, ?, ?, ?, ?,
            ?, ?, ?, ?,
            ?, ?, ?, ?,
            ?, ?, ?, ?,
            ?, ?, ?, ?,
            ?, ?, ?, ?,
            ?, ?, ?,
            ?, ?, ?, ?
        )""",
        (
            hazard_code,
            session_id,
            user_id,
            int(det.get("class_id", 3)),
            det["class_name"],
            det.get("display_name") or det["class_name"].replace("_", " ").title(),
            severity,
            float(det["confidence"]),
            json.dumps(det["bbox"]),
            img_width,
            img_height,
            dims["est_width_cm"],
            dims["est_length_cm"],
            dims["est_area_cm2"],
            dims["measurement_method"],
            dims["measurement_confidence"],
            1 if dims["is_calibrated"] else 0,
            latitude,
            longitude,
            gps_accuracy_m,
            loc_status,
            road_name,
            nearest_location,
            speed_kmh,
            detection_source,
            ts,
            orig_rel,
            ann_rel,
            det.get("track_id"),
            is_dup,
            dup_of,
            json.dumps(risk),
            json.dumps(terrain_tags or []),
            visibility_score,
            notes,
            offline_client_id,
            now if offline_client_id else None,
            now,
        ),
    )
    if session_id:
        recalc_session_stats(conn, session_id)

    row = conn.execute("SELECT * FROM hazards WHERE id = ?", (cur.lastrowid,)).fetchone()
    return serialize_hazard(row)
