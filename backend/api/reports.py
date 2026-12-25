"""PDF & CSV report export endpoints built from real persistent database records."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import Response

from backend.api.helpers import serialize_hazard, serialize_session
from backend.database import db_session
from backend.reports import generate_hazards_csv, generate_session_pdf

router = APIRouter(prefix="/api/v1/reports", tags=["Reports"])


@router.get("/session/{session_id}/pdf")
def export_session_pdf(session_id: int):
    with db_session() as conn:
        session_row = conn.execute("SELECT * FROM monitoring_sessions WHERE id = ?", (session_id,)).fetchone()
        if not session_row:
            raise HTTPException(status_code=404, detail="Monitoring session not found.")
        hazards_rows = conn.execute(
            "SELECT * FROM hazards WHERE session_id = ? ORDER BY id ASC",
            (session_id,),
        ).fetchall()
    session = serialize_session(session_row)
    hazards = [serialize_hazard(h) for h in hazards_rows]
    pdf_bytes = generate_session_pdf(session, hazards)
    filename = f"ROADGUARD_{session['session_code']}_report.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/session/{session_id}/csv")
def export_session_csv(session_id: int):
    with db_session() as conn:
        session_row = conn.execute("SELECT * FROM monitoring_sessions WHERE id = ?", (session_id,)).fetchone()
        if not session_row:
            raise HTTPException(status_code=404, detail="Monitoring session not found.")
        hazards_rows = conn.execute(
            "SELECT * FROM hazards WHERE session_id = ? ORDER BY id ASC",
            (session_id,),
        ).fetchall()
    csv_text = generate_hazards_csv([serialize_hazard(h) for h in hazards_rows])
    filename = f"ROADGUARD_{session_row['session_code']}_hazards.csv"
    return Response(
        content=csv_text,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/hazards/csv")
def export_all_hazards_csv(
    severity: str | None = None,
    class_name: str | None = None,
    include_duplicates: bool = Query(False),
):
    clauses = []
    params = []
    if not include_duplicates:
        clauses.append("is_duplicate = 0")
    if severity:
        clauses.append("severity = ?")
        params.append(severity)
    if class_name:
        clauses.append("class_name = ?")
        params.append(class_name)
    where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    with db_session() as conn:
        rows = conn.execute(f"SELECT * FROM hazards {where} ORDER BY id DESC", params).fetchall()
    csv_text = generate_hazards_csv([serialize_hazard(r) for r in rows])
    return Response(
        content=csv_text,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="ROADGUARD_hazards_export.csv"'},
    )
