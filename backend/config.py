"""Configuration for ROADGUARD AI backend.

All secrets and environment-specific settings are read from environment variables.
Never hardcode production secrets or expose them to the frontend.
"""

from __future__ import annotations

import os
import secrets
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
DB_PATH = Path(os.getenv("ROADGUARD_DB_PATH", str(DATA_DIR / "roadguard.db")))
EVIDENCE_DIR = Path(os.getenv("ROADGUARD_EVIDENCE_DIR", str(DATA_DIR / "evidence")))
MODELS_DIR = Path(os.getenv("ROADGUARD_MODELS_DIR", str(ROOT_DIR / "models")))
RUNS_DIR = ROOT_DIR / "runs"
RESULTS_DIR = ROOT_DIR / "results"
WEB_SAMPLES_DIR = ROOT_DIR / "web" / "samples"
WEB_MODELS_DIR = ROOT_DIR / "web" / "models"
AUTHORITIES_PATH = ROOT_DIR / "web" / "authorities.json"
FRONTEND_DIST_DIR = ROOT_DIR / "frontend" / "dist"

# Security settings
SECRET_KEY = os.getenv("ROADGUARD_SECRET_KEY", "") or secrets.token_hex(32)
TOKEN_TTL_HOURS = int(os.getenv("ROADGUARD_TOKEN_TTL_HOURS", "168"))  # 7 days
MAX_UPLOAD_IMAGE_MB = int(os.getenv("ROADGUARD_MAX_IMAGE_MB", "25"))
MAX_UPLOAD_VIDEO_MB = int(os.getenv("ROADGUARD_MAX_VIDEO_MB", "200"))

# Detection defaults
DEFAULT_CONF_THRESHOLD = float(os.getenv("ROADGUARD_DEFAULT_CONF", "0.25"))
DUPLICATE_GPS_RADIUS_M = float(os.getenv("ROADGUARD_DUP_RADIUS_M", "12.0"))
DUPLICATE_TIME_WINDOW_S = int(os.getenv("ROADGUARD_DUP_WINDOW_S", "300"))

ALLOWED_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
ALLOWED_VIDEO_EXTENSIONS = {".mp4", ".mov", ".avi", ".mkv", ".webm"}

# Optional default admin bootstrap via environment only
BOOTSTRAP_ADMIN_USER = os.getenv("ROADGUARD_ADMIN_USER", "admin")
BOOTSTRAP_ADMIN_EMAIL = os.getenv("ROADGUARD_ADMIN_EMAIL", "admin@roadguard.local")
BOOTSTRAP_ADMIN_PASSWORD = os.getenv("ROADGUARD_ADMIN_PASSWORD", "RoadGuard@2026")

# Platform metadata
APP_NAME = "ROADGUARD AI"
APP_TAGLINE = "Intelligent Road Safety and Hazard Intelligence System"
APP_VERSION = "2.0.0"

# Ensure required runtime directories exist
DATA_DIR.mkdir(parents=True, exist_ok=True)
EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
MODELS_DIR.mkdir(parents=True, exist_ok=True)
