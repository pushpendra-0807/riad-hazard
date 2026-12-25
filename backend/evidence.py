"""Evidence image capture, OpenCV annotation, and frame quality diagnostics."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import cv2
import numpy as np

from backend.config import EVIDENCE_DIR

CLASS_COLORS_BGR: dict[str, tuple[int, int, int]] = {
    "longitudinal_crack": (248, 189, 56),   # #38bdf8 sky
    "transverse_crack": (252, 132, 192),    # #c084fc purple
    "alligator_crack": (128, 222, 74),      # #4ade80 green
    "pothole": (68, 68, 239),               # #ef4444 red
    "landslide_debris": (22, 115, 249),     # #f97316 orange
    "fallen_rocks": (22, 115, 249),
    "road_edge_deterioration": (8, 179, 234),  # #eab308 yellow
    "road_obstruction": (68, 68, 239),
}

SEVERITY_COLORS_BGR: dict[str, tuple[int, int, int]] = {
    "Low": (129, 185, 16),       # green
    "Moderate": (11, 158, 245),  # amber
    "High": (22, 115, 249),      # orange
    "Critical": (68, 68, 239),   # red
}


def compute_visibility_score(frame_bgr: np.ndarray) -> float:
    """Heuristic OpenCV frame visibility/contrast indicator (0–100).

    Combines Laplacian sharpness, grayscale contrast (std dev), and exposure balance.
    Explicitly a visual quality heuristic — NOT a certified weather/visibility sensor.
    """
    try:
        gray = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2GRAY)
        small = cv2.resize(gray, (320, 180)) if gray.shape[1] > 320 else gray
        contrast = float(np.std(small))
        sharpness = float(cv2.Laplacian(small, cv2.CV_64F).var())
        mean_lum = float(np.mean(small))

        contrast_score = min(1.0, contrast / 55.0) * 40.0
        sharp_score = min(1.0, sharpness / 250.0) * 35.0
        # Penalise very dark (<40) or washed-out (>215) frames
        if 65 <= mean_lum <= 185:
            exp_score = 25.0
        elif mean_lum < 65:
            exp_score = max(0.0, (mean_lum / 65.0) * 25.0)
        else:
            exp_score = max(0.0, ((255.0 - mean_lum) / 70.0) * 25.0)
        return round(min(100.0, max(0.0, contrast_score + sharp_score + exp_score)), 1)
    except Exception:
        return 50.0


def draw_detections(
    frame_bgr: np.ndarray,
    detections: list[dict[str, Any]],
    hazard_codes: list[str] | None = None,
) -> np.ndarray:
    """Draw clean, high-contrast bounding boxes, hazard IDs, and confidence labels."""
    canvas = frame_bgr.copy()
    h, w = canvas.shape[:2]
    thickness = max(2, int(round(min(h, w) / 360)))
    font_scale = max(0.48, min(0.85, min(h, w) / 900))

    for i, det in enumerate(detections):
        x1, y1, x2, y2 = [int(round(v)) for v in det["bbox"]]
        x1, y1 = max(0, x1), max(0, y1)
        x2, y2 = min(w - 1, x2), min(h - 1, y2)

        cls_name = det.get("class_name", "pothole")
        sev = det.get("severity", "Moderate")
        color = SEVERITY_COLORS_BGR.get(sev, CLASS_COLORS_BGR.get(cls_name, (0, 204, 250)))

        cv2.rectangle(canvas, (x1, y1), (x2, y2), color, thickness)

        # Corner accents
        cl = max(8, min(22, int(min(x2 - x1, y2 - y1) * 0.25)))
        ct = thickness + 1
        cv2.line(canvas, (x1, y1), (x1 + cl, y1), color, ct)
        cv2.line(canvas, (x1, y1), (x1, y1 + cl), color, ct)
        cv2.line(canvas, (x2, y1), (x2 - cl, y1), color, ct)
        cv2.line(canvas, (x2, y1), (x2, y1 + cl), color, ct)
        cv2.line(canvas, (x1, y2), (x1 + cl, y2), color, ct)
        cv2.line(canvas, (x1, y2), (x1, y2 - cl), color, ct)
        cv2.line(canvas, (x2, y2), (x2 - cl, y2), color, ct)
        cv2.line(canvas, (x2, y2), (x2, y2 - cl), color, ct)

        code = (hazard_codes[i] if hazard_codes and i < len(hazard_codes) else None) or det.get("hazard_code")
        tid = det.get("track_id")
        label_name = det.get("display_name") or cls_name.replace("_", " ").title()
        conf_pct = int(round(float(det.get("confidence", 0)) * 100))
        prefix = f"{code} " if code else (f"#{tid} " if tid is not None else "")
        label = f"{prefix}{label_name} {conf_pct}%"

        (tw, th), baseline = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, font_scale, 1)
        ty = y1 - 6 if y1 - th - 10 > 0 else y1 + th + 8
        cv2.rectangle(canvas, (x1, ty - th - 4), (min(w - 1, x1 + tw + 10), ty + baseline + 2), color, -1)
        text_color = (15, 15, 15) if sev in ("Moderate",) else (255, 255, 255)
        cv2.putText(canvas, label, (x1 + 5, ty - 1), cv2.FONT_HERSHEY_SIMPLEX, font_scale, text_color, 1, cv2.LINE_AA)

    return canvas


def save_evidence_pair(
    frame_bgr: np.ndarray,
    annotated_bgr: np.ndarray,
    hazard_code: str,
    session_id: int | None = None,
) -> tuple[str, str]:
    """Save original and annotated JPEG evidence images; return relative paths."""
    bucket = f"session_{session_id}" if session_id else "unassigned"
    target_dir = EVIDENCE_DIR / bucket
    target_dir.mkdir(parents=True, exist_ok=True)

    orig_path = target_dir / f"{hazard_code}_orig.jpg"
    ann_path = target_dir / f"{hazard_code}_ann.jpg"

    cv2.imwrite(str(orig_path), frame_bgr, [int(cv2.IMWRITE_JPEG_QUALITY), 90])
    cv2.imwrite(str(ann_path), annotated_bgr, [int(cv2.IMWRITE_JPEG_QUALITY), 92])

    return (
        str(orig_path.relative_to(EVIDENCE_DIR)).replace("\\", "/"),
        str(ann_path.relative_to(EVIDENCE_DIR)).replace("\\", "/"),
    )


def resolve_evidence_path(rel_path: str | None) -> Path | None:
    if not rel_path:
        return None
    full = (EVIDENCE_DIR / rel_path).resolve()
    try:
        full.relative_to(EVIDENCE_DIR.resolve())
    except ValueError:
        return None
    return full if full.exists() else None
