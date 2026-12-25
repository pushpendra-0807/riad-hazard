"""Authentication & user profile endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel, Field

from backend.database import db_session, log_audit, utc_now_iso
from backend.security import (
    bearer_scheme,
    create_auth_token,
    hash_password,
    require_user,
    revoke_auth_token,
    verify_password,
)

router = APIRouter(prefix="/api/v1/auth", tags=["Auth"])


class RegisterBody(BaseModel):
    username: str = Field(..., min_length=3, max_length=40)
    email: str = Field(..., min_length=5, max_length=120)
    full_name: str = Field("", max_length=100)
    password: str = Field(..., min_length=6, max_length=128)


class LoginBody(BaseModel):
    username: str
    password: str


@router.post("/register", status_code=status.HTTP_201_CREATED)
def register(body: RegisterBody):
    uname = body.username.strip().lower()
    email = body.email.strip().lower()
    with db_session() as conn:
        exists = conn.execute(
            "SELECT id FROM users WHERE LOWER(username) = ? OR LOWER(email) = ?",
            (uname, email),
        ).fetchone()
        if exists:
            raise HTTPException(status_code=409, detail="Username or email already registered.")
        cur = conn.execute(
            """INSERT INTO users (username, email, full_name, password_hash, role, is_active, created_at)
               VALUES (?, ?, ?, ?, 'operator', 1, ?)""",
            (uname, email, body.full_name.strip() or uname, hash_password(body.password), utc_now_iso()),
        )
        user_id = cur.lastrowid
        user = {
            "id": user_id,
            "username": uname,
            "email": email,
            "full_name": body.full_name.strip() or uname,
            "role": "operator",
        }
    token, expires_at = create_auth_token(user_id)
    log_audit(user_id, "user.register", f"Registered operator {uname}")
    return {"token": token, "expires_at": expires_at, "user": user}


@router.post("/login")
def login(body: LoginBody):
    ident = body.username.strip().lower()
    with db_session() as conn:
        row = conn.execute(
            """SELECT id, username, email, full_name, password_hash, role, is_active
               FROM users WHERE LOWER(username) = ? OR LOWER(email) = ?""",
            (ident, ident),
        ).fetchone()
    if not row or not row["is_active"] or not verify_password(body.password, row["password_hash"]):
        raise HTTPException(status_code=401, detail="Invalid username or password.")
    token, expires_at = create_auth_token(row["id"])
    log_audit(row["id"], "user.login", f"Signed in as {row['username']}")
    return {
        "token": token,
        "expires_at": expires_at,
        "user": {
            "id": row["id"],
            "username": row["username"],
            "email": row["email"],
            "full_name": row["full_name"],
            "role": row["role"],
        },
    }


@router.post("/logout")
def logout(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    user: dict = Depends(require_user),
):
    if credentials:
        revoke_auth_token(credentials.credentials)
    log_audit(user["id"], "user.logout", f"Signed out {user['username']}")
    return {"ok": True}


@router.get("/me")
def me(user: dict = Depends(require_user)):
    return {"user": user}
