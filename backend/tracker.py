"""Multi-frame IoU hazard tracker & GPS spatial proximity deduplication."""

from __future__ import annotations

import math
import time
from dataclasses import dataclass, field
from typing import Any

from backend.config import DUPLICATE_GPS_RADIUS_M, DUPLICATE_TIME_WINDOW_S


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance in metres between two WGS84 coordinates."""
    r = 6_371_000.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2.0) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dl / 2.0) ** 2
    return 2.0 * r * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))


def bbox_iou(a: list[float], b: list[float]) -> float:
    x1 = max(a[0], b[0])
    y1 = max(a[1], b[1])
    x2 = min(a[2], b[2])
    y2 = min(a[3], b[3])
    inter = max(0.0, x2 - x1) * max(0.0, y2 - y1)
    if inter <= 0:
        return 0.0
    area_a = max(1.0, (a[2] - a[0]) * (a[3] - a[1]))
    area_b = max(1.0, (b[2] - b[0]) * (b[3] - b[1]))
    return inter / (area_a + area_b - inter)


@dataclass
class TrackState:
    track_id: int
    class_name: str
    bbox: list[float]
    confidence: float
    first_seen: float
    last_seen: float
    hits: int = 1
    recorded_hazard_id: int | None = None


@dataclass
class HazardTracker:
    """Lightweight IoU + centroid proximity tracker to prevent duplicate counting across video frames."""

    iou_threshold: float = 0.25
    max_age_frames: int = 18
    max_age_seconds: float = 4.0
    min_hits_to_confirm: int = 1
    _next_id: int = 1
    _tracks: dict[int, TrackState] = field(default_factory=dict)
    _frame_index: int = 0

    def reset(self) -> None:
        self._next_id = 1
        self._tracks.clear()
        self._frame_index = 0

    def update(self, detections: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Assign `track_id` and `is_new_track` to each detection."""
        now = time.monotonic()
        self._frame_index += 1

        # Drop stale tracks
        stale = [
            tid for tid, t in self._tracks.items()
            if (now - t.last_seen) > self.max_age_seconds
        ]
        for tid in stale:
            del self._tracks[tid]

        matched_tracks: set[int] = set()
        enriched: list[dict[str, Any]] = []

        for det in detections:
            bbox = det["bbox"]
            cls = det["class_name"]
            best_tid = None
            best_score = 0.0

            cx = (bbox[0] + bbox[2]) / 2.0
            cy = (bbox[1] + bbox[3]) / 2.0
            diag = max(30.0, math.hypot(bbox[2] - bbox[0], bbox[3] - bbox[1]))

            for tid, tr in self._tracks.items():
                if tid in matched_tracks or tr.class_name != cls:
                    continue
                iou = bbox_iou(bbox, tr.bbox)
                tcx = (tr.bbox[0] + tr.bbox[2]) / 2.0
                tcy = (tr.bbox[1] + tr.bbox[3]) / 2.0
                dist = math.hypot(cx - tcx, cy - tcy)
                centroid_sim = max(0.0, 1.0 - dist / (diag * 1.4))
                score = max(iou, centroid_sim * 0.55)
                if score >= self.iou_threshold and score > best_score:
                    best_score = score
                    best_tid = tid

            is_new = False
            if best_tid is not None:
                tr = self._tracks[best_tid]
                tr.bbox = bbox
                tr.confidence = max(tr.confidence, det["confidence"])
                tr.last_seen = now
                tr.hits += 1
                matched_tracks.add(best_tid)
                track_id = best_tid
            else:
                track_id = self._next_id
                self._next_id += 1
                self._tracks[track_id] = TrackState(
                    track_id=track_id,
                    class_name=cls,
                    bbox=bbox,
                    confidence=det["confidence"],
                    first_seen=now,
                    last_seen=now,
                )
                matched_tracks.add(track_id)
                is_new = True

            enriched.append({
                **det,
                "track_id": track_id,
                "is_new_track": is_new,
                "track_hits": self._tracks[track_id].hits,
            })

        return enriched

    @property
    def unique_tracks_count(self) -> int:
        return self._next_id - 1


def find_gps_duplicate(
    conn,
    *,
    class_name: str,
    latitude: float | None,
    longitude: float | None,
    session_id: int | None = None,
    radius_m: float = DUPLICATE_GPS_RADIUS_M,
    window_seconds: int = DUPLICATE_TIME_WINDOW_S,
) -> int | None:
    """Return existing hazard id if a matching hazard lies within GPS radius and time window."""
    if latitude is None or longitude is None:
        return None
    # Bounding box pre-filter (~0.00018 deg ≈ 20 m)
    lat_delta = max(0.0002, radius_m / 111_000.0 * 1.5)
    lon_delta = max(0.0002, radius_m / (111_000.0 * max(0.2, abs(math.cos(math.radians(latitude))))) * 1.5)

    query = """
        SELECT id, latitude, longitude, captured_at
        FROM hazards
        WHERE is_duplicate = 0
          AND class_name = ?
          AND latitude BETWEEN ? AND ?
          AND longitude BETWEEN ? AND ?
    """
    params: list[Any] = [
        class_name,
        latitude - lat_delta,
        latitude + lat_delta,
        longitude - lon_delta,
        longitude + lon_delta,
    ]
    if session_id is not None:
        query += " AND session_id = ?"
        params.append(session_id)
    query += " ORDER BY id DESC LIMIT 25"

    rows = conn.execute(query, params).fetchall()
    for r in rows:
        d = haversine_m(latitude, longitude, r["latitude"], r["longitude"])
        if d <= radius_m:
            return int(r["id"])
    return None
