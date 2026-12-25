"""Idempotent offline-to-online batch synchronization endpoint."""

from __future__ import annotations

import base64
from typing import Any

import cv2
import numpy as np
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from backend.api.helpers import get_active_calibration, persist_detection_record
from backend.database import db_session, log_audit, next_session_code, recalc_session_stats, utc_now_iso
from backend.security import get_optional_user
from backend.tracker import haversine_m

router = APIRouter(prefix="/api/v1/sync", tags=["Offline Sync"])


class OfflineSessionItem(BaseModel):
    offline_client_id: str
    name: str
    mode: str = "remote"
    vehicle_profile: str = "military_transport"
    detection_source: str = "webcam"
    region_label: str = ""
    started_at: str | None = None
    notes: str = ""


class OfflineRoutePointItem(BaseModel):
    session_offline_id: str | None = None
    session_id: int | None = None
    latitude: float
    longitude: float
    accuracy_m: float | None = None
    speed_kmh: float | None = None
    recorded_at: str | None = None


class OfflineHazardItem(BaseModel):
    offline_client_id: str
    session_offline_id: str | None = None
    session_id: int | None = None
    class_id: int = 3
    class_name: str = "pothole"
    display_name: str | None = None
    confidence: float = 0.5
    bbox: list[float] = Field(default_factory=lambda: [0, 0, 100, 100])
    image_width: int = 640
    image_height: int = 480
    latitude: float | None = None
    longitude: float | None = None
    gps_accuracy_m: float | None = None
    speed_kmh: float | None = None
    road_name: str = ""
    nearest_location: str = ""
    detection_source: str = "offline_webcam"
    vehicle_profile: str = "suv"
    captured_at: str | None = None
    notes: str = ""
    image_base64: str | None = None


class SyncBatchBody(BaseModel):
    sessions: list[OfflineSessionItem] = Field(default_factory=list)
    route_points: list[OfflineRoutePointItem] = Field(default_factory=list)
    hazards: list[OfflineHazardItem] = Field(default_factory=list)


def _decode_b64_image(data: str | None):
    if not data:
        return None
    try:
        raw = data.split(",", 1)[1] if "," in data else data
        buf = base64.b64decode(raw)
        arr = np.frombuffer(buf, dtype=np.uint8)
        return cv2.imdecode(arr, cv2.IMREAD_COLOR)
    except Exception:
        return None


@router.post("/batch")
def sync_offline_batch(body: SyncBatchBody, user: dict | None = Depends(get_optional_user)):
    session_map: dict[str, int] = {}
    synced_sessions = 0
    synced_points = 0
    synced_hazards = 0
    skipped_duplicates = 0

    with db_session() as conn:
        calibration = get_active_calibration(conn)

        for s in body.sessions:
            existing = conn.execute(
                "SELECT id FROM monitoring_sessions WHERE offline_client_id = ?",
                (s.offline_client_id,),
            ).fetchone()
            if existing:
                session_map[s.offline_client_id] = int(existing["id"])
                continue
            now = utc_now_iso()
            cur = conn.execute(
                """INSERT INTO monitoring_sessions (
                    session_code, user_id, name, mode, vehicle_profile,
                    detection_source, region_label, started_at, status,
                    notes, offline_client_id, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'active', ?, ?, ?)""",
                (
                    next_session_code(conn),
                    user["id"] if user else None,
                    s.name,
                    s.mode if s.mode in ("standard", "mountain", "remote") else "remote",
                    s.vehicle_profile,
                    s.detection_source,
                    s.region_label,
                    s.started_at or now,
                    s.notes,
                    s.offline_client_id,
                    now,
                ),
            )
            session_map[s.offline_client_id] = int(cur.lastrowid)
            synced_sessions += 1

        for p in body.route_points:
            sid = p.session_id or (session_map.get(p.session_offline_id) if p.session_offline_id else None)
            if not sid:
                continue
            prev = conn.execute(
                "SELECT latitude, longitude FROM route_points WHERE session_id = ? ORDER BY id DESC LIMIT 1",
                (sid,),
            ).fetchone()
            added = 0.0
            if prev:
                d = haversine_m(prev["latitude"], prev["longitude"], p.latitude, p.longitude)
                if 1.5 <= d <= 2000.0:
                    added = d
            conn.execute(
                """INSERT INTO route_points (session_id, latitude, longitude, accuracy_m, speed_kmh, recorded_at)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (sid, p.latitude, p.longitude, p.accuracy_m, p.speed_kmh, p.recorded_at or utc_now_iso()),
            )
            conn.execute("UPDATE monitoring_sessions SET distance_m = distance_m + ? WHERE id = ?", (round(added, 2), sid))
            synced_points += 1

        affected_sids: set[int] = set(session_map.values())
        for h in body.hazards:
            exists = conn.execute(
                "SELECT id FROM hazards WHERE offline_client_id = ?",
                (h.offline_client_id,),
            ).fetchone()
            if exists:
                skipped_duplicates += 1
                continue
            sid = h.session_id or (session_map.get(h.session_offline_id) if h.session_offline_id else None)
            if sid:
                affected_sids.add(sid)
            frame = _decode_b64_image(h.image_base64)
            persist_detection_record(
                conn,
                frame_bgr=frame,
                det={
                    "class_id": h.class_id,
                    "class_name": h.class_name,
                    "display_name": h.display_name or h.class_name.replace("_", " ").title(),
                    "confidence": h.confidence,
                    "bbox": h.bbox,
                },
                img_width=frame.shape[1] if frame is not None else h.image_width,
                img_height=frame.shape[0] if frame is not None else h.image_height,
                calibration=calibration,
                session_id=sid,
                user_id=user["id"] if user else None,
                vehicle_profile=h.vehicle_profile,
                latitude=h.latitude,
                longitude=h.longitude,
                gps_accuracy_m=h.gps_accuracy_m,
                speed_kmh=h.speed_kmh,
                road_name=h.road_name,
                nearest_location=h.nearest_location,
                detection_source=h.detection_source,
                captured_at=h.captured_at,
                offline_client_id=h.offline_client_id,
                notes=h.notes,
            )
            synced_hazards += 1

        for sid in affected_sids:
            recalc_session_stats(conn, sid)

    log_audit(
        user["id"] if user else None,
        "sync.batch",
        f"sessions={synced_sessions}, points={synced_points}, hazards={synced_hazards}, skipped={skipped_duplicates}",
    )
    return {
        "ok": True,
        "synced_sessions": synced_sessions,
        "synced_route_points": synced_points,
        "synced_hazards": synced_hazards,
        "skipped_duplicates": skipped_duplicates,
        "session_map": session_map,
    }
