"""Monitoring sessions, GPS route tracking, and terrain summary endpoints."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from backend.api.helpers import serialize_hazard, serialize_session
from backend.database import db_session, log_audit, next_session_code, recalc_session_stats, utc_now_iso
from backend.risk_engine import evaluate_terrain_summary
from backend.security import get_optional_user
from backend.tracker import haversine_m

router = APIRouter(prefix="/api/v1/sessions", tags=["Sessions"])


class SessionCreateBody(BaseModel):
    name: str = Field(..., min_length=2, max_length=140)
    mode: str = Field("standard", pattern="^(standard|mountain|remote)$")
    vehicle_profile: str = Field("suv", max_length=40)
    detection_source: str = Field("webcam", max_length=40)
    region_label: str = Field("", max_length=120)
    notes: str = Field("", max_length=1000)
    offline_client_id: str | None = None


class RoutePointBody(BaseModel):
    latitude: float = Field(..., ge=-90, le=90)
    longitude: float = Field(..., ge=-180, le=180)
    accuracy_m: float | None = None
    speed_kmh: float | None = None
    heading: float | None = None
    recorded_at: str | None = None


class SessionUpdateBody(BaseModel):
    status: str | None = Field(None, pattern="^(active|paused|completed)$")
    notes: str | None = None
    region_label: str | None = None


@router.get("")
def list_sessions(limit: int = Query(50, ge=1, le=200)):
    with db_session() as conn:
        rows = conn.execute(
            "SELECT * FROM monitoring_sessions ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return {"sessions": [serialize_session(r) for r in rows]}


@router.post("", status_code=201)
def create_session(body: SessionCreateBody, user: dict | None = Depends(get_optional_user)):
    with db_session() as conn:
        if body.offline_client_id:
            existing = conn.execute(
                "SELECT * FROM monitoring_sessions WHERE offline_client_id = ?",
                (body.offline_client_id,),
            ).fetchone()
            if existing:
                return {"session": serialize_session(existing)}

        code = next_session_code(conn)
        now = utc_now_iso()
        cur = conn.execute(
            """INSERT INTO monitoring_sessions (
                session_code, user_id, name, mode, vehicle_profile,
                detection_source, region_label, started_at, status,
                notes, offline_client_id, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'active', ?, ?, ?)""",
            (
                code,
                user["id"] if user else None,
                body.name.strip(),
                body.mode,
                body.vehicle_profile,
                body.detection_source,
                body.region_label.strip(),
                now,
                body.notes.strip(),
                body.offline_client_id,
                now,
            ),
        )
        row = conn.execute("SELECT * FROM monitoring_sessions WHERE id = ?", (cur.lastrowid,)).fetchone()
    log_audit(user["id"] if user else None, "session.create", f"Created session {code} ({body.mode})")
    return {"session": serialize_session(row)}


@router.get("/{session_id}")
def get_session(session_id: int):
    with db_session() as conn:
        row = conn.execute("SELECT * FROM monitoring_sessions WHERE id = ?", (session_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Monitoring session not found.")
        hazards = conn.execute(
            "SELECT * FROM hazards WHERE session_id = ? ORDER BY id DESC",
            (session_id,),
        ).fetchall()
        points = conn.execute(
            "SELECT * FROM route_points WHERE session_id = ? ORDER BY recorded_at ASC, id ASC",
            (session_id,),
        ).fetchall()
    return {
        "session": serialize_session(row),
        "hazards": [serialize_hazard(h) for h in hazards],
        "route_points": [dict(p) for p in points],
    }


@router.patch("/{session_id}")
def update_session(session_id: int, body: SessionUpdateBody):
    with db_session() as conn:
        row = conn.execute("SELECT * FROM monitoring_sessions WHERE id = ?", (session_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Monitoring session not found.")
        updates: list[str] = []
        params: list[Any] = []
        if body.status is not None:
            updates.append("status = ?")
            params.append(body.status)
            if body.status == "completed" and not row["ended_at"]:
                updates.append("ended_at = ?")
                params.append(utc_now_iso())
        if body.notes is not None:
            updates.append("notes = ?")
            params.append(body.notes)
        if body.region_label is not None:
            updates.append("region_label = ?")
            params.append(body.region_label)
        if updates:
            params.append(session_id)
            conn.execute(f"UPDATE monitoring_sessions SET {', '.join(updates)} WHERE id = ?", params)
        recalc_session_stats(conn, session_id)
        updated = conn.execute("SELECT * FROM monitoring_sessions WHERE id = ?", (session_id,)).fetchone()
    return {"session": serialize_session(updated)}


@router.post("/{session_id}/route-points")
def add_route_point(session_id: int, body: RoutePointBody):
    with db_session() as conn:
        session = conn.execute("SELECT id, distance_m FROM monitoring_sessions WHERE id = ?", (session_id,)).fetchone()
        if not session:
            raise HTTPException(status_code=404, detail="Monitoring session not found.")
        prev = conn.execute(
            "SELECT latitude, longitude FROM route_points WHERE session_id = ? ORDER BY id DESC LIMIT 1",
            (session_id,),
        ).fetchone()
        added_dist = 0.0
        if prev:
            d = haversine_m(prev["latitude"], prev["longitude"], body.latitude, body.longitude)
            # Filter noisy stationary GPS drift > 1.5m and unrealistic jumps < 2000m
            if 1.5 <= d <= 2000.0:
                added_dist = d
        conn.execute(
            """INSERT INTO route_points (session_id, latitude, longitude, accuracy_m, speed_kmh, heading, recorded_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (
                session_id,
                body.latitude,
                body.longitude,
                body.accuracy_m,
                body.speed_kmh,
                body.heading,
                body.recorded_at or utc_now_iso(),
            ),
        )
        new_dist = float(session["distance_m"] or 0.0) + added_dist
        conn.execute("UPDATE monitoring_sessions SET distance_m = ? WHERE id = ?", (round(new_dist, 2), session_id))
    return {"ok": True, "added_distance_m": round(added_dist, 2), "total_distance_m": round(new_dist, 2)}


@router.get("/{session_id}/terrain-summary")
def get_terrain_summary(session_id: int):
    with db_session() as conn:
        session = conn.execute("SELECT * FROM monitoring_sessions WHERE id = ?", (session_id,)).fetchone()
        if not session:
            raise HTTPException(status_code=404, detail="Monitoring session not found.")
        hazards = [
            serialize_hazard(h)
            for h in conn.execute("SELECT * FROM hazards WHERE session_id = ?", (session_id,)).fetchall()
        ]
    vis_scores = [float(h["visibility_score"]) for h in hazards if h.get("visibility_score") is not None]
    avg_vis = sum(vis_scores) / len(vis_scores) if vis_scores else None
    summary = evaluate_terrain_summary(
        hazards,
        distance_m=float(session["distance_m"] or 0.0),
        mode=session["mode"],
        avg_visibility_score=avg_vis,
    )
    return {"session": serialize_session(session), "terrain": summary}


@router.delete("/{session_id}")
def delete_session(session_id: int):
    with db_session() as conn:
        existing = conn.execute("SELECT id FROM monitoring_sessions WHERE id = ?", (session_id,)).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Monitoring session not found.")
        conn.execute("DELETE FROM monitoring_sessions WHERE id = ?", (session_id,))
    return {"ok": True}
