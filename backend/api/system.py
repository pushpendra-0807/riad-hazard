"""System health, backup, logs, and civic authorities endpoints."""

from __future__ import annotations

import json

from fastapi import APIRouter, Depends

from backend.config import APP_NAME, APP_TAGLINE, APP_VERSION, AUTHORITIES_PATH
from backend.database import backup_database, db_session, log_audit
from backend.detector import detector
from backend.security import require_role

router = APIRouter(prefix="/api/v1/system", tags=["System"])


@router.get("/health")
def health():
    return {
        "status": "ok",
        "app": APP_NAME,
        "tagline": APP_TAGLINE,
        "version": APP_VERSION,
        "model_status": detector.status,
        "model_backend": detector.backend,
        "model_device": detector.device,
    }


@router.get("/authorities")
def get_authorities():
    if not AUTHORITIES_PATH.exists():
        return {"cities": [], "national_highways": [], "hashtags": []}
    return json.loads(AUTHORITIES_PATH.read_text(encoding="utf-8"))


@router.post("/backup")
def create_backup(user: dict = Depends(require_role("admin"))):
    path = backup_database()
    log_audit(user["id"], "system.backup", f"Created DB backup {path.name}")
    return {"ok": True, "backup_file": path.name, "size_bytes": path.stat().st_size}


@router.get("/logs")
def get_logs(user: dict = Depends(require_role("admin"))):
    with db_session() as conn:
        audit = conn.execute("SELECT * FROM audit_logs ORDER BY id DESC LIMIT 100").fetchall()
        errors = conn.execute("SELECT * FROM error_logs ORDER BY id DESC LIMIT 100").fetchall()
    return {
        "audit_logs": [dict(r) for r in audit],
        "error_logs": [dict(r) for r in errors],
    }
