"""Honest camera-calibration based pothole / hazard dimension estimator.

IMPORTANT:
A raw YOLO bounding box only gives pixel dimensions. Without camera calibration
(height, tilt angle, FOV) or a known reference object in the same road plane,
physical centimetre dimensions CANNOT be determined accurately.

When uncalibrated, this module explicitly returns `is_calibrated = False` and
`None` for centimetre fields rather than inventing fake physical measurements.
"""

from __future__ import annotations

import math
from typing import Any


def estimate_dimensions(
    bbox: list[float],
    img_width: int,
    img_height: int,
    calibration: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Estimate hazard dimensions from bbox `[x1, y1, x2, y2]` in pixels.

    Supports two honest modes:
    1. `reference_object_scale`: user supplies a reference object width (cm) and its
       measured pixel width in the same plane.
    2. `ground_plane_pinhole`: approximate pinhole ground-plane projection using
       camera mounting height (cm), downward tilt angle (deg), and horizontal/vertical FOV.
    3. `pixel_only_uncalibrated`: no calibration available -> returns pixel metrics only.
    """
    x1, y1, x2, y2 = bbox
    pw = max(1.0, float(x2 - x1))
    ph = max(1.0, float(y2 - y1))
    img_w = max(1, int(img_width))
    img_h = max(1, int(img_height))
    area_px = pw * ph
    area_pct = round((area_px / (img_w * img_h)) * 100.0, 2)

    base: dict[str, Any] = {
        "pixel_width": round(pw, 1),
        "pixel_height": round(ph, 1),
        "bbox_area_px": round(area_px, 1),
        "frame_area_pct": area_pct,
        "est_width_cm": None,
        "est_length_cm": None,
        "est_area_cm2": None,
        "measurement_method": "pixel_only_uncalibrated",
        "measurement_confidence": 0.0,
        "is_calibrated": False,
        "is_estimate": True,
        "note": (
            "Camera is uncalibrated. Only pixel dimensions are reported; "
            "configure camera height/tilt/FOV or a reference object in Settings "
            "to enable approximate centimetre estimates."
        ),
    }

    if not calibration:
        return base

    # Mode 1: Reference object scaling (higher confidence when in same plane)
    ref_cm = calibration.get("ref_object_width_cm")
    ref_px = calibration.get("ref_pixel_width")
    if ref_cm and ref_px and float(ref_cm) > 0 and float(ref_px) > 0:
        cm_per_px = float(ref_cm) / float(ref_px)
        width_cm = round(pw * cm_per_px, 1)
        length_cm = round(ph * cm_per_px, 1)
        area_cm2 = round(width_cm * length_cm * 0.785, 1)  # elliptical approximation
        return {
            **base,
            "est_width_cm": width_cm,
            "est_length_cm": length_cm,
            "est_area_cm2": area_cm2,
            "measurement_method": "reference_object_scale",
            "measurement_confidence": 0.72,
            "is_calibrated": True,
            "is_estimate": True,
            "note": (
                "Estimated using user-supplied reference object scale (elliptical area factor 0.785). "
                "Accuracy decreases if the hazard is at a different distance or slope than the reference."
            ),
        }

    # Mode 2: Ground-plane pinhole projection
    cam_h = float(calibration.get("camera_height_cm") or 0)
    tilt_deg = float(calibration.get("tilt_deg") or 0)
    fov_h_deg = float(calibration.get("fov_h_deg") or 0)
    fov_v_deg = float(calibration.get("fov_v_deg") or 0)
    if cam_h <= 10 or fov_h_deg <= 5 or fov_v_deg <= 5 or tilt_deg <= 1:
        return base

    try:
        cy = img_h / 2.0
        half_vfov = math.radians(fov_v_deg / 2.0)
        half_hfov = math.radians(fov_h_deg / 2.0)
        tilt_rad = math.radians(tilt_deg)

        def ground_distance_cm(y_px: float) -> float | None:
            # Normalized offset below optical axis (+ is downward)
            ny = (y_px - cy) / cy
            ray_angle = tilt_rad + math.atan(ny * math.tan(half_vfov))
            if ray_angle <= math.radians(2.0) or ray_angle >= math.radians(88.0):
                return None
            return cam_h / math.tan(ray_angle)

        d_near = ground_distance_cm(y2)
        d_far = ground_distance_cm(y1)
        if d_near is None or d_far is None or d_far <= d_near:
            return {
                **base,
                "note": (
                    "Bounding box lies near or above the estimated horizon for current camera calibration; "
                    "cannot project reliably onto ground plane."
                ),
            }

        length_cm = max(1.0, d_far - d_near)
        # Clamp extreme far-horizon noise
        if length_cm > 800 or d_near > 5000:
            return {
                **base,
                "note": (
                    "Hazard is too far from the camera for reliable ground-plane estimation. "
                    "Only pixel dimensions are shown."
                ),
            }

        d_mid = (d_near + d_far) / 2.0
        row_width_cm = 2.0 * d_mid * math.tan(half_hfov)
        width_cm = max(1.0, (pw / img_w) * row_width_cm)
        area_cm2 = width_cm * length_cm * 0.785

        # Lower confidence at farther distances or steeper slopes
        dist_penalty = min(0.35, (d_mid / 1500.0) * 0.35)
        conf = round(max(0.20, 0.58 - dist_penalty), 2)

        return {
            **base,
            "est_width_cm": round(width_cm, 1),
            "est_length_cm": round(length_cm, 1),
            "est_area_cm2": round(area_cm2, 1),
            "measurement_method": "ground_plane_pinhole_estimate",
            "measurement_confidence": conf,
            "is_calibrated": True,
            "is_estimate": True,
            "note": (
                f"Approximate ground-plane projection (camera height {cam_h:.0f} cm, "
                f"tilt {tilt_deg:.1f}°, FOV {fov_h_deg:.0f}°×{fov_v_deg:.0f}°). "
                "Assumes flat road surface; treat as an estimate, not a survey measurement."
            ),
        }
    except Exception:
        return base


def classify_severity(
    class_name: str,
    confidence: float,
    frame_area_pct: float,
    est_width_cm: float | None = None,
    est_length_cm: float | None = None,
) -> str:
    """Assign transparent severity classification based on class, calibrated size (if available), and bbox footprint."""
    base_score = 1
    if class_name == "pothole":
        base_score = 2
    elif class_name == "alligator_crack":
        base_score = 2
    elif class_name in ("landslide_debris", "fallen_rocks", "road_edge_deterioration", "road_obstruction"):
        base_score = 3
    elif class_name in ("longitudinal_crack", "transverse_crack"):
        base_score = 1

    # Calibrated physical dimension adjustment when available
    if est_width_cm is not None and est_length_cm is not None:
        max_dim = max(est_width_cm, est_length_cm)
        if max_dim >= 60:
            base_score += 2
        elif max_dim >= 35:
            base_score += 1
    else:
        # Fallback to image area percentage heuristic
        if frame_area_pct >= 8.0:
            base_score += 2
        elif frame_area_pct >= 2.5:
            base_score += 1

    if confidence >= 0.70 and class_name == "pothole":
        base_score += 0

    if base_score >= 4:
        return "Critical"
    if base_score == 3:
        return "High"
    if base_score == 2:
        return "Moderate"
    return "Low"
