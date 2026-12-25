"""Authentication, password hashing, RBAC, and upload validation for ROADGUARD AI."""

from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone
from io import BytesIO
from pathlib import Path
from typing import Any

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from PIL import Image

from backend.config import (
    ALLOWED_IMAGE_EXTENSIONS,
    MAX_UPLOAD_IMAGE_MB,
    TOKEN_TTL_HOURS,
)
from backend.database import db_session, utc_now_iso

bearer_scheme = HTTPBearer(auto_error=False)

PBKDF2_ITERATIONS = 260_000


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt}${digest.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        algo, iter_str, salt, expected_hex = stored_hash.split("$", 3)
        if algo != "pbkdf2_sha256":
            return False
        digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), int(iter_str))
        return hmac.compare_digest(digest.hex(), expected_hex)
    except Exception:
        return False


def _hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def create_auth_token(user_id: int) -> tuple[str, str]:
    raw_token = secrets.token_urlsafe(32)
    expires_at = (datetime.now(timezone.utc) + timedelta(hours=TOKEN_TTL_HOURS)).isoformat()
    with db_session() as conn:
        conn.execute(
            "INSERT INTO auth_tokens (token_hash, user_id, expires_at, created_at) VALUES (?, ?, ?, ?)",
            (_hash_token(raw_token), user_id, expires_at, utc_now_iso()),
        )
    return raw_token, expires_at


def revoke_auth_token(raw_token: str) -> None:
    with db_session() as conn:
        conn.execute("DELETE FROM auth_tokens WHERE token_hash = ?", (_hash_token(raw_token),))


def _resolve_user_from_token(raw_token: str) -> dict[str, Any] | None:
    token_h = _hash_token(raw_token)
    with db_session() as conn:
        row = conn.execute(
            """SELECT u.id, u.username, u.email, u.full_name, u.role, u.is_active, t.expires_at
               FROM auth_tokens t
               JOIN users u ON u.id = t.user_id
               WHERE t.token_hash = ?""",
            (token_h,),
        ).fetchone()
    if not row or not row["is_active"]:
        return None
    if datetime.fromisoformat(row["expires_at"]) < datetime.now(timezone.utc):
        revoke_auth_token(raw_token)
        return None
    return {
        "id": row["id"],
        "username": row["username"],
        "email": row["email"],
        "full_name": row["full_name"],
        "role": row["role"],
    }


def get_optional_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> dict[str, Any] | None:
    raw = credentials.credentials if credentials else request.query_params.get("token")
    if not raw:
        return None
    return _resolve_user_from_token(raw)


def require_user(
    user: dict[str, Any] | None = Depends(get_optional_user),
) -> dict[str, Any]:
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Please sign in to ROADGUARD AI.",
        )
    return user


def require_role(*allowed_roles: str):
    def _checker(user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
        if user["role"] not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Insufficient permissions. Required role: {', '.join(allowed_roles)}.",
            )
        return user

    return _checker


def validate_image_upload(filename: str, content: bytes) -> tuple[Image.Image, int, int]:
    ext = Path(filename or "upload.jpg").suffix.lower()
    if ext not in ALLOWED_IMAGE_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported image format '{ext}'. Allowed: {', '.join(sorted(ALLOWED_IMAGE_EXTENSIONS))}.",
        )
    max_bytes = MAX_UPLOAD_IMAGE_MB * 1024 * 1024
    if len(content) > max_bytes:
        raise HTTPException(status_code=400, detail=f"Image exceeds {MAX_UPLOAD_IMAGE_MB} MB limit.")
    if not content:
        raise HTTPException(status_code=400, detail="Uploaded image is empty.")
    try:
        img = Image.open(BytesIO(content))
        img.load()
        rgb = img.convert("RGB")
        return rgb, rgb.width, rgb.height
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Invalid or corrupted image file: {exc}") from exc
