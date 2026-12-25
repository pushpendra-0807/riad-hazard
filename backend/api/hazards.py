"""Hazard records CRUD, evidence serving, duplicate merging, and vehicle inspection feedback."""

from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from backend.api.helpers import serialize_hazard
from backend.database import db_session, log_audit, recalc_session_stats, utc_now_iso
from backend.evidence import resolve_evidence_path
from backend.security import get_optional_user

router = APIRouter(prefix="/api/v1/hazards", tags=["Hazards"])


class HazardUpdateBody(BaseModel):
    severity: str | None = Field(None, pattern="^(Low|Moderate|High|Critical)$")
    verified: bool | None = None
    road_name: str | None = None
    nearest_location: str | None = None
    notes: str | None = None


class MergeDuplicatesBody(BaseModel):
    primary_hazard_id: int
    duplicate_hazard_ids: list[int] = Field(..., min_length=1)


class InspectionBody(BaseModel):
    hazard_id: int | None = None
    vehicle_category: str
    speed_kmh: float | None = None
    actual_damage: bool
    affected_components: list[str] = Field(default_factory=list)
    repair_cost_inr: float | None = None
    notes: str = ""


@router.get("")
def list_hazards(
    class_name: str | None = None,
    severity: str | None = None,
    session_id: int | None = None,
    include_duplicates: bool = False,
    date_from: str | None = None,
    date_to: str | None = None,
    search: str | None = None,
    has_gps: bool | None = None,
    limit: int = Query(200, ge=1, le=1000),
):
    clauses: list[str] = []
    params: list[Any] = []
    if not include_duplicates:
        clauses.append("is_duplicate = 0")
    if class_name:
        clauses.append("class_name = ?")
        params.append(class_name)
    if severity:
        clauses.append("severity = ?")
        params.append(severity)
    if session_id is not None:
        clauses.append("session_id = ?")
        params.append(session_id)
    if date_from:
        clauses.append("captured_at >= ?")
        params.append(date_from)
    if date_to:
        clauses.append("captured_at <= ?")
        params.append(date_to + "T23:59:59Z" if len(date_to) == 10 else date_to)
    if has_gps is True:
        clauses.append("latitude IS NOT NULL AND longitude IS NOT NULL")
    elif has_gps is False:
        clauses.append("(latitude IS NULL OR longitude IS NULL)")
    if search:
        like = f"%{search.strip()}%"
        clauses.append("(hazard_code LIKE ? OR road_name LIKE ? OR nearest_location LIKE ? OR notes LIKE ? OR display_name LIKE ?)")
        params.extend([like, like, like, like, like])

    where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    with db_session() as conn:
        rows = conn.execute(
            f"SELECT * FROM hazards {where} ORDER BY id DESC LIMIT ?",
            [*params, limit],
        ).fetchall()
    return {"hazards": [serialize_hazard(r) for r in rows], "count": len(rows)}


@router.get("/inspections/list")
def list_inspections(limit: int = Query(100, ge=1, le=500)):
    with db_session() as conn:
        rows = conn.execute(
            "SELECT * FROM vehicle_inspections ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
    items = []
    for r in rows:
        d = dict(r)
        d["actual_damage"] = bool(d["actual_damage"])
        d["affected_components"] = json.loads(d["affected_components_json"] or "[]")
        items.append(d)
    return {"inspections": items}


@router.post("/inspections", status_code=201)
def create_inspection(body: InspectionBody, user: dict | None = Depends(get_optional_user)):
    with db_session() as conn:
        cur = conn.execute(
            """INSERT INTO vehicle_inspections (
                hazard_id, user_id, vehicle_category, speed_kmh, actual_damage,
                affected_components_json, repair_cost_inr, notes, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                body.hazard_id,
                user["id"] if user else None,
                body.vehicle_category,
                body.speed_kmh,
                1 if body.actual_damage else 0,
                json.dumps(body.affected_components),
                body.repair_cost_inr,
                body.notes.strip(),
                utc_now_iso(),
            ),
        )
        row = conn.execute("SELECT * FROM vehicle_inspections WHERE id = ?", (cur.lastrowid,)).fetchone()
    d = dict(row)
    d["actual_damage"] = bool(d["actual_damage"])
    d["affected_components"] = json.loads(d["affected_components_json"] or "[]")
    return {"inspection": d}


@router.post("/merge-duplicates")
def merge_duplicates(body: MergeDuplicatesBody, user: dict | None = Depends(get_optional_user)):
    with db_session() as conn:
        primary = conn.execute("SELECT id, session_id FROM hazards WHERE id = ?", (body.primary_hazard_id,)).fetchone()
        if not primary:
            raise HTTPException(status_code=404, detail="Primary hazard record not found.")
        affected_sessions = {primary["session_id"]} if primary["session_id"] else set()
        merged = 0
        for dup_id in body.duplicate_hazard_ids:
            if dup_id == body.primary_hazard_id:
                continue
            r = conn.execute("SELECT id, session_id FROM hazards WHERE id = ?", (dup_id,)).fetchone()
            if r:
                conn.execute(
                    "UPDATE hazards SET is_duplicate = 1, duplicate_of_id = ? WHERE id = ?",
                    (body.primary_hazard_id, dup_id),
                )
                if r["session_id"]:
                    affected_sessions.add(r["session_id"])
                merged += 1
        for sid in affected_sessions:
            recalc_session_stats(conn, sid)
    log_audit(user["id"] if user else None, "hazard.merge_duplicates", f"Merged {merged} into #{body.primary_hazard_id}")
    return {"ok": True, "merged_count": merged, "primary_hazard_id": body.primary_hazard_id}


@router.get("/{hazard_id}")
def get_hazard(hazard_id: int):
    with db_session() as conn:
        row = conn.execute("SELECT * FROM hazards WHERE id = ?", (hazard_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Hazard record not found.")
    return {"hazard": serialize_hazard(row)}


@router.patch("/{hazard_id}")
def update_hazard(hazard_id: int, body: HazardUpdateBody):
    with db_session() as conn:
        row = conn.execute("SELECT * FROM hazards WHERE id = ?", (hazard_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Hazard record not found.")
        updates: list[str] = []
        params: list[Any] = []
        if body.severity is not None:
            updates.append("severity = ?")
            params.append(body.severity)
        if body.verified is not None:
            updates.append("verified = ?")
            params.append(1 if body.verified else 0)
        if body.road_name is not None:
            updates.append("road_name = ?")
            params.append(body.road_name)
        if body.nearest_location is not None:
            updates.append("nearest_location = ?")
            params.append(body.nearest_location)
        if body.notes is not None:
            updates.append("notes = ?")
            params.append(body.notes)
        if updates:
            params.append(hazard_id)
            conn.execute(f"UPDATE hazards SET {', '.join(updates)} WHERE id = ?", params)
        if row["session_id"]:
            recalc_session_stats(conn, row["session_id"])
        updated = conn.execute("SELECT * FROM hazards WHERE id = ?", (hazard_id,)).fetchone()
    return {"hazard": serialize_hazard(updated)}


@router.delete("/{hazard_id}")
def delete_hazard(hazard_id: int):
    with db_session() as conn:
        row = conn.execute("SELECT id, session_id FROM hazards WHERE id = ?", (hazard_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Hazard record not found.")
        conn.execute("DELETE FROM hazards WHERE id = ?", (hazard_id,))
        if row["session_id"]:
            recalc_session_stats(conn, row["session_id"])
    return {"ok": True}


@router.get("/{hazard_id}/evidence/{variant}")
def get_evidence_image(hazard_id: int, variant: str):
    if variant not in ("original", "annotated"):
        raise HTTPException(status_code=400, detail="Variant must be 'original' or 'annotated'.")
    with db_session() as conn:
        row = conn.execute(
            "SELECT original_image_path, annotated_image_path, hazard_code FROM hazards WHERE id = ?",
            (hazard_id,),
        ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Hazard record not found.")
    rel = row["original_image_path"] if variant == "original" else row["annotated_image_path"]
    full = resolve_evidence_path(rel)
    if not full:
        raise HTTPException(status_code=404, detail="Evidence image file not found.")
    return FileResponse(str(full), media_type="image/jpeg", filename=f"{row['hazard_code']}_{variant}.jpg")
