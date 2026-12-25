"""ROADGUARD AI - FastAPI Application Entrypoint.

Run locally:
    uvicorn backend.main:app --host 0.0.0.0 --port 8000 --reload
"""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from backend.api import analytics, auth, detection, hazards, reports, sessions, sync, system
from backend.config import APP_NAME, APP_TAGLINE, APP_VERSION, FRONTEND_DIST_DIR
from backend.database import init_db


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


app = FastAPI(
    title=APP_NAME,
    description=APP_TAGLINE,
    version=APP_VERSION,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(system.router)
app.include_router(auth.router)
app.include_router(sessions.router)
app.include_router(hazards.router)
app.include_router(detection.router)
app.include_router(analytics.router)
app.include_router(reports.router)
app.include_router(sync.router)

# Serve built React frontend if available
if FRONTEND_DIST_DIR.exists():
    assets_dir = FRONTEND_DIST_DIR / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/{full_path:path}")
    def serve_spa(full_path: str):
        candidate = (FRONTEND_DIST_DIR / full_path).resolve()
        if full_path and candidate.exists() and candidate.is_file():
            try:
                candidate.relative_to(FRONTEND_DIST_DIR.resolve())
                return FileResponse(str(candidate))
            except ValueError:
                pass
        return FileResponse(str(FRONTEND_DIST_DIR / "index.html"))
