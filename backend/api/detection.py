"""Real-time image, live camera frame, and video detection endpoints."""

from __future__ import annotations

import base64
import tempfile
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse

from backend.api.helpers import get_active_calibration, persist_detection_record
from backend.config import (
    ALLOWED_VIDEO_EXTENSIONS,
    DEFAULT_CONF_THRESHOLD,
    EVIDENCE_DIR,
    MAX_UPLOAD_VIDEO_MB,
    WEB_SAMPLES_DIR,
)
from backend.database import db_session, log_error
from backend.detector import detector
from backend.evidence import compute_visibility_score, draw_detections
from backend.measurement import classify_severity, estimate_dimensions
from backend.security import get_optional_user, validate_image_upload
from backend.tracker import HazardTracker

router = APIRouter(prefix="/api/v1/detect", tags=["Detection"])

# Per-session in-memory trackers for live camera streaming
_session_trackers: dict[str, HazardTracker] = {}


def _get_tracker(key: str) -> HazardTracker:
    if key not in _session_trackers:
        _session_trackers[key] = HazardTracker()
    return _session_trackers[key]


def _encode_jpg_b64(frame_bgr: np.ndarray, quality: int = 82) -> str:
    ok, buf = cv2.imencode(".jpg", frame_bgr, [int(cv2.IMWRITE_JPEG_QUALITY), quality])
    if not ok:
        return ""
    return "data:image/jpeg;base64," + base64.b64encode(buf.tobytes()).decode("ascii")


@router.get("/samples")
def list_samples():
    """List real RDD2022 India sample road images bundled in `web/samples/`."""
    if not WEB_SAMPLES_DIR.exists():
        return {"samples": []}
    files = sorted(WEB_SAMPLES_DIR.glob("*.jpg"))
    return {
        "samples": [
            {"filename": f.name, "url": f"/api/v1/detect/samples/{f.name}"}
            for f in files
        ]
    }


@router.get("/samples/{filename}")
def get_sample(filename: str):
    if "/" in filename or "\\" in filename or ".." in filename:
        raise HTTPException(status_code=400, detail="Invalid filename.")
    path = (WEB_SAMPLES_DIR / filename).resolve()
    try:
        path.relative_to(WEB_SAMPLES_DIR.resolve())
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid filename.")
    if not path.exists():
        raise HTTPException(status_code=404, detail="Sample not found.")
    return FileResponse(str(path), media_type="image/jpeg")


@router.post("/image")
async def detect_image(
    file: UploadFile = File(...),
    conf: float = Form(DEFAULT_CONF_THRESHOLD),
    save_records: bool = Form(True),
    session_id: int | None = Form(None),
    vehicle_profile: str = Form("suv"),
    latitude: float | None = Form(None),
    longitude: float | None = Form(None),
    gps_accuracy_m: float | None = Form(None),
    speed_kmh: float | None = Form(None),
    road_name: str = Form(""),
    nearest_location: str = Form(""),
    user: dict | None = Depends(get_optional_user),
):
    content = await file.read()
    pil_img, w, h = validate_image_upload(file.filename or "upload.jpg", content)
    frame_bgr = cv2.cvtColor(np.array(pil_img), cv2.COLOR_RGB2BGR)
    visibility = compute_visibility_score(frame_bgr)

    pred = detector.predict(frame_bgr, conf=max(0.05, min(0.95, conf)))
    detections = pred["detections"]

    with db_session() as conn:
        calibration = get_active_calibration(conn)
        enriched: list[dict[str, Any]] = []
        saved_hazards: list[dict[str, Any]] = []
        codes: list[str] = []

        for det in detections:
            dims = estimate_dimensions(det["bbox"], w, h, calibration)
            sev = classify_severity(
                det["class_name"],
                det["confidence"],
                dims["frame_area_pct"],
                est_width_cm=dims["est_width_cm"],
                est_length_cm=dims["est_length_cm"],
            )
            det_full = {**det, "severity": sev, "dimensions": dims}
            if save_records and pred["model_status"] == "ready":
                rec = persist_detection_record(
                    conn,
                    frame_bgr=frame_bgr,
                    det=det,
                    img_width=w,
                    img_height=h,
                    calibration=calibration,
                    session_id=session_id,
                    user_id=user["id"] if user else None,
                    vehicle_profile=vehicle_profile,
                    latitude=latitude,
                    longitude=longitude,
                    gps_accuracy_m=gps_accuracy_m,
                    speed_kmh=speed_kmh,
                    road_name=road_name,
                    nearest_location=nearest_location,
                    detection_source="image_upload",
                    visibility_score=visibility,
                )
                saved_hazards.append(rec)
                det_full["hazard_id"] = rec["id"]
                det_full["hazard_code"] = rec["hazard_code"]
                codes.append(rec["hazard_code"])
            else:
                codes.append("")
            enriched.append(det_full)

    annotated = draw_detections(frame_bgr, enriched, codes)
    return {
        "model_status": pred["model_status"],
        "model_message": pred["model_message"],
        "inference_ms": pred["inference_ms"],
        "device": pred["device"],
        "backend": pred["backend"],
        "image_width": w,
        "image_height": h,
        "visibility_score": visibility,
        "is_calibrated": bool(calibration),
        "detections": enriched,
        "saved_hazards": saved_hazards,
        "annotated_image": _encode_jpg_b64(annotated, quality=88),
    }


@router.post("/frame")
async def detect_live_frame(
    file: UploadFile = File(...),
    conf: float = Form(DEFAULT_CONF_THRESHOLD),
    tracker_key: str = Form("default"),
    session_id: int | None = Form(None),
    vehicle_profile: str = Form("suv"),
    save_new_tracks: bool = Form(True),
    latitude: float | None = Form(None),
    longitude: float | None = Form(None),
    gps_accuracy_m: float | None = Form(None),
    speed_kmh: float | None = Form(None),
    detection_source: str = Form("webcam"),
    user: dict | None = Depends(get_optional_user),
):
    """Process a single live camera frame with IoU tracking & duplicate prevention."""
    content = await file.read()
    arr = np.frombuffer(content, dtype=np.uint8)
    frame_bgr = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if frame_bgr is None:
        raise HTTPException(status_code=400, detail="Could not decode camera frame.")

    h, w = frame_bgr.shape[:2]
    visibility = compute_visibility_score(frame_bgr)
    pred = detector.predict(frame_bgr, conf=max(0.05, min(0.95, conf)))

    tracker = _get_tracker(tracker_key)
    tracked = tracker.update(pred["detections"])

    enriched: list[dict[str, Any]] = []
    newly_saved: list[dict[str, Any]] = []

    with db_session() as conn:
        calibration = get_active_calibration(conn)
        for det in tracked:
            dims = estimate_dimensions(det["bbox"], w, h, calibration)
            sev = classify_severity(
                det["class_name"],
                det["confidence"],
                dims["frame_area_pct"],
                est_width_cm=dims["est_width_cm"],
                est_length_cm=dims["est_length_cm"],
            )
            det_full = {**det, "severity": sev, "dimensions": dims}
            if save_new_tracks and det.get("is_new_track") and pred["model_status"] == "ready":
                rec = persist_detection_record(
                    conn,
                    frame_bgr=frame_bgr,
                    det=det,
                    img_width=w,
                    img_height=h,
                    calibration=calibration,
                    session_id=session_id,
                    user_id=user["id"] if user else None,
                    vehicle_profile=vehicle_profile,
                    latitude=latitude,
                    longitude=longitude,
                    gps_accuracy_m=gps_accuracy_m,
                    speed_kmh=speed_kmh,
                    detection_source=detection_source,
                    visibility_score=visibility,
                )
                det_full["hazard_code"] = rec["hazard_code"]
                det_full["hazard_id"] = rec["id"]
                det_full["is_duplicate"] = rec["is_duplicate"]
                newly_saved.append(rec)
            enriched.append(det_full)

    return {
        "model_status": pred["model_status"],
        "model_message": pred["model_message"],
        "inference_ms": pred["inference_ms"],
        "frame_width": w,
        "frame_height": h,
        "visibility_score": visibility,
        "detections": enriched,
        "unique_tracks": tracker.unique_tracks_count,
        "newly_saved_count": len(newly_saved),
        "newly_saved": newly_saved,
    }


@router.post("/tracker/reset")
def reset_tracker(tracker_key: str = Form("default")):
    if tracker_key in _session_trackers:
        _session_trackers[tracker_key].reset()
    return {"ok": True, "tracker_key": tracker_key}


@router.post("/video")
async def detect_video(
    file: UploadFile = File(...),
    conf: float = Form(DEFAULT_CONF_THRESHOLD),
    frame_skip: int = Form(2),
    session_id: int | None = Form(None),
    vehicle_profile: str = Form("suv"),
    save_records: bool = Form(True),
    user: dict | None = Depends(get_optional_user),
):
    """Analyze an uploaded road video with OpenCV, YOLO11, tracking, and evidence capture."""
    ext = Path(file.filename or "clip.mp4").suffix.lower()
    if ext not in ALLOWED_VIDEO_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported video format '{ext}'. Allowed: {', '.join(sorted(ALLOWED_VIDEO_EXTENSIONS))}.",
        )
    content = await file.read()
    if len(content) > MAX_UPLOAD_VIDEO_MB * 1024 * 1024:
        raise HTTPException(status_code=400, detail=f"Video exceeds {MAX_UPLOAD_VIDEO_MB} MB limit.")

    if detector.status != "ready":
        return {
            "model_status": detector.status,
            "model_message": detector.status_message,
            "frames_processed": 0,
            "total_frames": 0,
            "unique_hazards": 0,
            "saved_hazards": [],
            "annotated_video_url": None,
        }

    tmp_dir = Path(tempfile.mkdtemp(prefix="rg_vid_"))
    in_path = tmp_dir / f"input{ext}"
    in_path.write_bytes(content)

    cap = cv2.VideoCapture(str(in_path))
    if not cap.isOpened():
        raise HTTPException(status_code=400, detail="Could not open uploaded video file.")

    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    skip = max(1, min(15, int(frame_skip)))

    out_dir = EVIDENCE_DIR / "videos"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_name = f"annotated_{session_id or 'clip'}_{int(cap.get(cv2.CAP_PROP_FRAME_COUNT))}.mp4"
    out_path = out_dir / out_name
    writer = cv2.VideoWriter(str(out_path), cv2.VideoWriter_fourcc(*"mp4v"), max(1.0, fps / skip), (w, h))

    tracker = HazardTracker()
    saved_hazards: list[dict[str, Any]] = []
    frames_processed = 0
    total_detections = 0
    idx = 0
    max_frames_cap = 1800  # safety cap for synchronous processing

    try:
        with db_session() as conn:
            calibration = get_active_calibration(conn)
            while idx < max_frames_cap:
                ok, frame = cap.read()
                if not ok:
                    break
                if idx % skip == 0:
                    pred = detector.predict(frame, conf=max(0.05, min(0.95, conf)))
                    tracked = tracker.update(pred["detections"])
                    total_detections += len(tracked)
                    vis = compute_visibility_score(frame)

                    enriched_for_draw = []
                    for det in tracked:
                        dims = estimate_dimensions(det["bbox"], w, h, calibration)
                        sev = classify_severity(
                            det["class_name"],
                            det["confidence"],
                            dims["frame_area_pct"],
                            est_width_cm=dims["est_width_cm"],
                            est_length_cm=dims["est_length_cm"],
                        )
                        d_draw = {**det, "severity": sev}
                        if save_records and det.get("is_new_track"):
                            rec = persist_detection_record(
                                conn,
                                frame_bgr=frame,
                                det=det,
                                img_width=w,
                                img_height=h,
                                calibration=calibration,
                                session_id=session_id,
                                user_id=user["id"] if user else None,
                                vehicle_profile=vehicle_profile,
                                detection_source="video_upload",
                                visibility_score=vis,
                                check_gps_dup=False,
                            )
                            d_draw["hazard_code"] = rec["hazard_code"]
                            saved_hazards.append(rec)
                        enriched_for_draw.append(d_draw)
                    writer.write(draw_detections(frame, enriched_for_draw))
                    frames_processed += 1
                idx += 1
    except Exception as exc:
        log_error("video_detection", str(exc))
        raise HTTPException(status_code=500, detail=f"Video processing failed: {exc}") from exc
    finally:
        cap.release()
        writer.release()

    return {
        "model_status": detector.status,
        "model_message": detector.status_message,
        "frames_processed": frames_processed,
        "total_frames": total_frames,
        "total_detections": total_detections,
        "unique_hazards": tracker.unique_tracks_count,
        "saved_hazards": saved_hazards,
        "annotated_video_url": f"/api/v1/detect/video/{out_name}" if out_path.exists() else None,
    }


@router.get("/video/{filename}")
def get_annotated_video(filename: str):
    if "/" in filename or "\\" in filename or ".." in filename:
        raise HTTPException(status_code=400, detail="Invalid filename.")
    path = (EVIDENCE_DIR / "videos" / filename).resolve()
    try:
        path.relative_to((EVIDENCE_DIR / "videos").resolve())
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid filename.")
    if not path.exists():
        raise HTTPException(status_code=404, detail="Video not found.")
    return FileResponse(str(path), media_type="video/mp4")
